"""Offline tests: agent loop against fake hausverwalter.ai and Azure endpoints, Stopp/Pause,
history compaction, key mapping without key presses. Nothing moves the mouse, types or calls a paid API.

Run: PYTHONPATH=.. .venv/bin/python -m unittest test_agent.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path
import threading
import time
import unittest
from types import ModuleType, SimpleNamespace
from unittest import mock

import httpx2

import agent  # noqa: E402
import metering  # noqa: E402
import mac_control  # noqa: E402


def _wire_response(response_id, output, status="completed"):
    return {
        "id": response_id, "object": "response", "model": agent.AZURE_MODEL, "status": status,
        "output": output, "usage": {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100},
    }


def _wire_call(*actions):
    return {"type": "computer_call", "id": "item_1", "call_id": "call_1", "actions": actions,
            "pending_safety_checks": [], "status": "completed"}


CLICK_ACTION = {"type": "click", "button": "left", "x": 100, "y": 50}
CLICK = _wire_response("resp_1", [_wire_call(CLICK_ACTION)])
DONE = _wire_response("resp_2", [
    {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
     "content": [{"type": "output_text", "text": "Fertig.", "annotations": []}]},
])


class FakeScreen:
    width, height = 1280, 800

    def __init__(self, fail_on=()):
        self.actions = []
        self.fail_on = fail_on

    def screenshot(self):
        return "aW1n"

    def run(self, action, look=True):
        self.actions.append(action)
        self.last_look = look
        if action["action"] in self.fail_on:
            raise RuntimeError("Klick ging daneben")
        return "aW1n" if look else None

    def cursor_in_screenshot(self):
        return [1, 2]


class _Act(dict):
    """OpenAI action stand-in: a pydantic model is read via model_dump()."""

    def model_dump(self, exclude_none=False):
        return dict(self)


def _response(rid, output, inp=1000, out=100):
    return SimpleNamespace(id=rid, status="completed", output=output, usage=SimpleNamespace(input_tokens=inp, output_tokens=out))


def _computer_call(call_id, actions, checks=None):
    return SimpleNamespace(type="computer_call", call_id=call_id, actions=[_Act(a) for a in actions], pending_safety_checks=checks or [])


def _message(text):
    return SimpleNamespace(type="message", content=[SimpleNamespace(type="output_text", text=text)])


class AzureLoopTest(unittest.TestCase):
    """GPT-5.6 Luna on Azure: Responses computer tool, history on the server."""

    def _session(self, replies, screen=None):
        self.requests, replies = [], iter(replies)
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: (self.requests.append(kw), next(replies))[1]))
        self.screen, self.lines = screen or FakeScreen(), []
        con = metering.open_db(":memory:")
        self.addCleanup(con.close)
        with mock.patch.object(metering, "open_db", return_value=con):
            session = agent.Session(tenant_id=self._testMethodName, screen=self.screen, client=client, log=self.lines.append, provider="azure")
        metering.setup_tenant(session.con, session.tenant_id, session.tenant_id, 5)
        return session

    def test_actions_run_then_one_screenshot_goes_back(self):
        call = _computer_call("call_1", [
            {"type": "screenshot"},
            {"type": "click", "button": "left", "x": 100, "y": 50},
            {"type": "keypress", "keys": ["CMD", "C"]},
            {"type": "scroll", "x": 10, "y": 20, "scroll_x": 0, "scroll_y": 120},
        ])
        session = self._session([_response("resp_1", [call]), _response("resp_2", [_message("Fertig.")])])
        session.send("Kopiere das")
        self.assertEqual(self.screen.actions, [
            {"action": "left_click", "coordinate": [100, 50]},
            {"action": "key", "text": "cmd+c"},
            {"action": "scroll", "coordinate": [10, 20], "scroll_direction": "down", "scroll_amount": 2},
        ])
        first, second = self.requests
        self.assertEqual(first["tools"], [{"type": "computer"}])
        self.assertEqual(first["model"], "gpt-5.6-luna")
        self.assertNotIn("max_output_tokens", first)  # Luna reasons inside the output budget: no cap here
        self.assertIsNone(first["previous_response_id"])
        self.assertEqual(first["input"][0]["content"][1]["type"], "input_image")
        self.assertEqual(second["previous_response_id"], "resp_1")
        self.assertEqual(second["input"], [{
            "type": "computer_call_output", "call_id": "call_1",
            "output": {"type": "computer_screenshot", "image_url": "data:image/jpeg;base64,aW1n", "detail": "original"},
        }])
        self.assertIn("KI: Fertig.", self.lines)
        self.assertEqual(session.cost_micro_usd, 2 * round((1000 * 1 + 100 * 6) * 1.1))

    def test_safety_check_waits_for_user_then_acknowledges(self):
        check = _Act(id="sc_1", code="malicious_instructions", message="Die Seite enthält Anweisungen.")
        check.message = check["message"]
        call = _computer_call("call_1", [{"type": "click", "button": "left", "x": 1, "y": 2}], [check])
        session = self._session([_response("resp_1", [call]), _response("resp_2", [_message("Erledigt.")])])
        session.send("Klick da")
        self.assertEqual(self.screen.actions, [])
        self.assertIn("Sicherheitsprüfung: Die Seite enthält Anweisungen. Zum Weitermachen antworten.", self.lines)
        session.send("Ja, weiter")
        output = self.requests[1]["input"][0]
        self.assertEqual(output["call_id"], "call_1")
        self.assertEqual(output["acknowledged_safety_checks"][0]["id"], "sc_1")
        self.assertEqual(self.requests[1]["input"][1]["content"][0]["text"], "Ja, weiter")

    def test_screen_texts_follow_each_screenshot(self):
        call = _computer_call("call_1", [{"type": "click", "button": "left", "x": 1, "y": 2}])
        screen = FakeScreen()
        screen.last_texts = [("Speichern", 640, 400)]
        session = self._session([_response("resp_1", [call]), _response("resp_2", [_message("Ok.")])], screen)
        session.send("Speichern")
        first = self.requests[0]["input"][0]["content"]
        self.assertEqual([c["type"] for c in first], ["input_text", "input_image", "input_text"])
        self.assertEqual(first[2]["text"], agent.OCR_HEADER + "\nSpeichern @ 640,400")
        self.assertEqual(self.requests[1]["input"][1]["content"][0]["text"], first[2]["text"])

    def test_long_chain_restarts_with_recap(self):
        click = lambda n: _response(f"resp_{n}", [_computer_call(f"call_{n}", [{"type": "click", "button": "left", "x": n, "y": n}])])
        replies = [click(n) for n in range(1, 4)] + [_response("resp_last", [_message("Fertig.")])]
        session = self._session(replies)
        session.send("Viele Klicks")
        self.assertEqual([request["previous_response_id"] for request in self.requests], [None, "resp_1", "resp_2", None])
        restart = self.requests[3]
        recap = restart["input"][0]["content"][0]["text"]
        self.assertIn("Viele Klicks", recap)
        self.assertIn("left_click bei [3, 3]", recap)
        self.assertEqual(restart["input"][0]["content"][1]["type"], "input_image")

    def test_timing_writes_one_record_per_call_without_contents(self):
        response = _response("resp_1", [_computer_call("call_1", [CLICK_ACTION])])
        response.usage.input_tokens_details = SimpleNamespace(cached_tokens=200)
        session = self._session([response, _response("resp_2", [_message("Fertig.")])])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, "protocol")
            with mock.patch.dict(os.environ, {"HV_PROTOKOLL_DIR": str(folder)}):
                session.send("Privater Auftrag")
            protocol = (folder / "schritte.jsonl").read_text(encoding="utf-8")
        first, second = (json.loads(line) for line in protocol.splitlines())
        self.assertEqual([first["step"], second["step"]], [1, 2])
        self.assertEqual((first["task_id"], first["provider"]), (session.task_id, "azure"))
        self.assertEqual((first["images"], second["images"]), (1, 1))
        self.assertEqual((first["input_tokens"], first["output_tokens"], first["cache_read_input_tokens"]), (1000, 100, 200))
        self.assertIsInstance(first["model_ms"], int)
        self.assertIsInstance(first["action_ms"], int)
        self.assertEqual(second["action_ms"], 0)
        self.assertNotIn("Privater Auftrag", protocol)
        self.assertNotIn("aW1n", protocol)

    def test_prompt_picks_up_new_secret_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret_path = Path(tmp, "secrets.env")
            with mock.patch.dict(os.environ, {"HV_GEHEIM_DATEI": str(secret_path)}):
                session = self._session([_response("resp_1", [_message("Fertig.")])])
                self.assertNotIn("{{LATE_SECRET}}", session.system)
                secret_path.write_text("LATE_SECRET=maus-geheim\n", encoding="utf-8")
                session.send("Auftrag")
        instructions = self.requests[0]["instructions"]
        self.assertIn("{{LATE_SECRET}}", instructions)
        self.assertNotIn("maus-geheim", instructions)
        self.assertIn("höchstens zweimal", instructions)

    def test_second_message_starts_new_chain_with_image(self):
        session = self._session([_response("resp_1", [_message("Fertig.")]), _response("resp_2", [_message("Auch fertig.")])])
        session.send("Erste Aufgabe")
        session.send("Zweite Aufgabe")
        second = self.requests[1]
        self.assertIsNone(second["previous_response_id"])  # Azure rejects a user image after a previous response
        content = second["input"][0]["content"]
        self.assertIn("Erste Aufgabe / Zweite Aufgabe", content[0]["text"])
        self.assertEqual(content[1]["type"], "input_image")

    def test_user_message_rides_along(self):
        call = _computer_call("call_1", [{"type": "type", "text": "Hallo"}])
        session = self._session([_response("resp_1", [call]), _response("resp_2", [_message("Ok.")])])
        session.inbox.put("Schreib lieber Moin")
        session.send("Tipp Hallo")
        follow_up = self.requests[1]["input"]
        self.assertEqual(follow_up[0]["type"], "computer_call_output")
        self.assertEqual(follow_up[1]["content"][0]["text"], "Nachricht vom Nutzer: Schreib lieber Moin")


    def test_budget_gate_blocks_call(self):
        session = self._session([])
        session.con.execute("UPDATE tenants SET budget_micro_usd = 0")
        session.send("Irgendwas")
        self.assertEqual(self.requests, [])
        self.assertIn("Budget aufgebraucht. Zugriff gesperrt.", self.lines)
        self.assertEqual(session.fehlerart, "guthaben")

    def test_message_after_last_reply_starts_new_turn(self):
        session = self._session([_response("resp_1", [_message("Fertig.")]), _response("resp_2", [_message("Ok.")])])
        session.inbox.put("Was hast du gemacht?")
        session.send("Irgendwas")
        second = self.requests[1]
        self.assertIsNone(second["previous_response_id"])
        self.assertIn("Was hast du gemacht?", second["input"][0]["content"][0]["text"])
        self.assertEqual(second["input"][0]["content"][1]["type"], "input_image")

    def test_unknown_provider_rejected(self):
        with self.assertRaisesRegex(ValueError, "HV_PROVIDER"):
            agent.Session(tenant_id="intern", screen=FakeScreen(), provider="unknown")


class KeyMappingTest(unittest.TestCase):
    def test_glide_moves_in_steps_to_target(self):
        screen = mac_control.MacScreen.__new__(mac_control.MacScreen)
        points = []
        with (
            mock.patch.object(screen, "_cursor", return_value=(0.0, 0.0), create=True),
            mock.patch.object(screen, "_post_mouse", side_effect=lambda kind, point, *a: points.append(point), create=True),
            mock.patch.object(mac_control.time, "sleep"),
        ):
            screen._move(100, 50)
        self.assertEqual(len(points), mac_control.GLIDE_STEPS)
        self.assertEqual(points[-1], (100, 50))
        self.assertTrue(all(a[0] <= b[0] for a, b in zip(points, points[1:])))

    def test_applescript_for_shortcuts(self):
        screen = mac_control.MacScreen.__new__(mac_control.MacScreen)
        with mock.patch.object(mac_control.subprocess, "run") as run:
            screen._key("cmd+c Return ctrl+shift+Tab")
        scripts = [call.args[0][2] for call in run.call_args_list]
        self.assertEqual(
            scripts,
            [
                'tell application "System Events" to keystroke "c" using {command down}',
                'tell application "System Events" to key code 36',
                'tell application "System Events" to key code 48 using {control down, shift down}',
            ],
        )

    def test_point_mapping(self):
        screen = mac_control.MacScreen.__new__(mac_control.MacScreen)
        screen.points_w, screen.points_h, screen.width, screen.height = 1512, 982, 1280, 831
        x, y = screen._point([640, 415])
        self.assertAlmostEqual(x, 756, delta=1)
        self.assertAlmostEqual(y, 490, delta=1)


HV_KEY = "hv_test_0123456789abcdef"
BUDGET_ERROR = {"type": "error", "error": {"type": "budget_exhausted", "message": "KI-Credits aufgebraucht"}}


class HausverwalterLoopTest(unittest.TestCase):
    """Customer mode: GPT-5.6 Luna through api.hausverwalter.ai with the customer's key, the server bills."""

    def _session(self, replies, screen=None):
        self.requests, replies = [], iter(replies)

        def handler(request):
            self.requests.append(request)
            status, body = next(replies)
            return httpx2.Response(status, json=body)

        client = agent.hausverwalter_client(HV_KEY, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
        self.addCleanup(client.close)
        self.screen, self.lines = screen or FakeScreen(), []
        with mock.patch.dict(os.environ, {"HV_PROVIDER": "hausverwalter"}):
            return agent.Session(tenant_id="kunde", screen=self.screen, client=client, log=self.lines.append)

    def test_request_shape_and_headers(self):
        session = self._session([(200, CLICK), (200, DONE)])
        session.send("Öffne die Notizen-App")
        self.assertEqual(self.screen.actions, [{"action": "left_click", "coordinate": [100, 50]}])
        request = self.requests[0]
        self.assertEqual((request.url.scheme, request.url.host, request.url.path), ("https", "api.hausverwalter.ai", "/api/v1/computer-use/v1/responses"))
        self.assertEqual(request.headers["authorization"], f"Bearer {HV_KEY}")
        self.assertEqual(request.headers["x-hv-client"], f"hausverwalter-computer/{agent.VERSION}")
        self.assertEqual(request.headers["x-hv-task-id"], session.task_id)
        body = json.loads(request.content)
        self.assertEqual(body["model"], agent.AZURE_MODEL)
        self.assertEqual(body["tools"], [{"type": "computer"}])
        self.assertEqual(body["reasoning"], {"effort": agent.EFFORT})
        follow_up = self.requests[1]
        self.assertEqual(follow_up.headers["x-hv-task-id"], session.task_id)
        self.assertEqual(json.loads(follow_up.content)["previous_response_id"], "resp_1")
        self.assertIsNone(session.con)
        self.assertEqual(session.cost_micro_usd, 2 * round(1000 * 1 + 100 * 6))
        self.assertEqual((session.tokens_in, session.tokens_out), (2000, 200))
        self.assertIn("KI: Fertig.", self.lines)

    def test_budget_exhausted_stops_cleanly(self):
        session = self._session([(200, CLICK), (402, BUDGET_ERROR)])
        session.set_privacy()
        session.send("Öffne die Notizen-App")
        self.assertEqual(len(self.requests), 2)  # no retry, no further call
        self.assertEqual(self.lines[-1], agent.PROBLEM + "KI-Credits aufgebraucht")
        self.assertEqual(session.error_count, 1)
        self.assertEqual(session.fehlerart, "guthaben")
        self.assertEqual(session.notice, agent.BUDGET_EXHAUSTED)
        self.assertEqual([line for line in self.lines if line.startswith(agent.PROBLEM)], [self.lines[-1]])

    def test_failed_response_does_not_run_actions(self):
        failed = {**CLICK, "status": "failed", "usage": None}
        session = self._session([(200, failed)])
        session.send("Klick da")
        self.assertEqual(self.screen.actions, [])
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.lines, [agent.PROBLEM + agent.LUNA_FAILED])

    def test_service_errors_end_with_a_clear_line(self):
        cases = [(403, "permission_error", agent.KEY_FORBIDDEN), (429, "rate_limit_error", agent.TOO_MANY_CALLS), (500, "api_error", agent.SERVICE_DOWN)]
        for status, kind, line in cases:
            with self.subTest(status=status):
                error = (status, {"type": "error", "error": {"type": kind, "message": "egal"}})
                session = self._session([error])
                session.send("Irgendwas")
                self.assertEqual(self.lines[-1], agent.PROBLEM + line)

    def test_invalid_key(self):
        session = self._session([(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid key"}})])
        session.send("Irgendwas")
        self.assertEqual(self.lines[-1], agent.PROBLEM + agent.KEY_INVALID)
        self.assertNotIn(HV_KEY, "\n".join(self.lines))

    def test_key_comes_from_the_os_key_store(self):
        store = {}
        fake = ModuleType("keyring")
        fake.get_password = lambda service, account: store.get((service, account))
        with mock.patch.dict(sys.modules, {"keyring": fake}), mock.patch.dict(os.environ, {"HV_PROVIDER": "hausverwalter"}):
            with self.assertRaises(agent.MissingKey):
                agent.Session(tenant_id="kunde", screen=FakeScreen())
            store[("hausverwalter-computer", "api-key")] = HV_KEY
            session = agent.Session(tenant_id="kunde", screen=FakeScreen())
        self.assertEqual(session.client.api_key, HV_KEY)
        self.assertEqual(str(session.client.base_url).rstrip("/"), agent.HV_API_BASE.rstrip("/") + "/v1")


class _Blocking:
    """Fake model endpoint whose answers wait until release(): a model call that is still running."""

    def __init__(self, replies):
        self.replies, self.entered, self.released, self.bodies = iter(replies), threading.Event(), threading.Event(), []

    def __call__(self, request):
        self.bodies.append(json.loads(request.content))
        self.entered.set()
        self.released.wait(5)
        return httpx2.Response(200, json=next(self.replies))


class StopAndPauseTest(unittest.TestCase):
    """Stopp acts at once (the model call in flight is dropped), Pause holds the next action."""

    def _session(self, handler, screen=None):
        client = agent.hausverwalter_client(HV_KEY, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
        self.addCleanup(client.close)
        self.screen, self.lines = screen or FakeScreen(), []
        return agent.Session(tenant_id=self._testMethodName, screen=self.screen, client=client, log=self.lines.append,
                             provider="hausverwalter")

    def test_stop_drops_the_running_model_call(self):
        endpoint = _Blocking([CLICK])
        self.addCleanup(endpoint.released.set)
        session = self._session(endpoint)
        worker = threading.Thread(target=session.send, args=("Öffne die Notizen-App",))
        worker.start()
        self.assertTrue(endpoint.entered.wait(2))
        started = time.time()
        session.stop()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertLess(time.time() - started, 0.5)
        endpoint.released.set()  # the answer (a click) arrives late
        time.sleep(0.1)
        self.assertEqual(self.screen.actions, [])
        self.assertEqual(self.lines.count("Gestoppt."), 1)

    def test_stop_during_an_action_skips_the_rest_and_next_message_continues(self):
        two = _wire_response("resp_1", [_wire_call(CLICK_ACTION, {"type": "type", "text": "x"})])
        endpoint = _Blocking([two, DONE])
        endpoint.released.set()
        screen = FakeScreen()
        session = self._session(endpoint, screen)
        original = screen.run
        screen.run = lambda action, look=True: (session.stop(), original(action, look))[1]
        session.send("Öffne die Notizen-App")
        self.assertEqual([a["action"] for a in screen.actions], ["left_click"])  # type never ran
        self.assertEqual(len(endpoint.bodies), 1)
        screen.run = original
        session.send("Mach weiter")
        request = endpoint.bodies[1]
        self.assertEqual(request["previous_response_id"], "resp_1")
        output, message = request["input"]
        self.assertEqual(output["type"], "computer_call_output")
        self.assertEqual(output["call_id"], "call_1")
        self.assertEqual(message["content"][0]["text"], "Mach weiter")

    def test_pause_holds_the_next_action(self):
        two = _wire_response("resp_1", [_wire_call(CLICK_ACTION, {"type": "type", "text": "x"})])
        endpoint = _Blocking([two, DONE])
        endpoint.released.set()
        screen = FakeScreen()
        session = self._session(endpoint, screen)
        original, seen = screen.run, []

        def run(action, look=True):
            if action["action"] == "left_click":
                session.pause()
                threading.Timer(0.3, lambda: (seen.append(list(screen.actions)), session.resume())).start()
            return original(action, look)

        screen.run = run
        session.send("Öffne die Notizen-App")
        self.assertEqual(seen, [[{"action": "left_click", "coordinate": [100, 50]}]])  # type waited for Weiter
        self.assertEqual([a["action"] for a in screen.actions], ["left_click", "type"])

    def test_typing_ends_mid_way_on_stop(self):
        screen = mac_control.MacScreen.__new__(mac_control.MacScreen)
        screen.stop_event = threading.Event()
        typed = []

        def post(*args):
            typed.append(args)
            if len(typed) == 6:  # three characters (down + up each)
                screen.stop_event.set()

        fake_quartz = mock.MagicMock()
        fake_quartz.CGEventPost.side_effect = post
        with mock.patch.object(mac_control, "Quartz", fake_quartz), mock.patch.object(mac_control.time, "sleep"):
            with self.assertRaises(mac_control.Interrupted):
                screen._type("Sehr langer Text")
        self.assertEqual(len(typed), 6)


class CompactionTest(unittest.TestCase):
    def test_recap_keeps_first_task_and_newest_messages(self):
        session = agent.Session(tenant_id="recap", screen=FakeScreen(), provider="hausverwalter", client=object(), log=[].append)
        session.asked = [f"Nachricht {n}" for n in range(40)]
        session.done = [f"klick {n}" for n in range(100)]
        recap = session._recap()
        self.assertIn("Nachricht 0 / … / Nachricht 20", recap)
        self.assertIn("klick 70; ", recap)
        self.assertNotIn("klick 69;", recap)


class SystemPromptTest(unittest.TestCase):
    def test_os_specific_shortcuts_and_shared_rules(self):
        mac, win = agent.system_prompt("darwin"), agent.system_prompt("win32")
        self.assertIn("cmd statt ctrl", mac)
        self.assertIn("Windows-PC", win)
        self.assertIn("„win“ allein öffnet das Startmenü", win)
        self.assertIn("Remotedesktop", win)
        self.assertNotIn("cmd statt ctrl", win)
        for prompt in (mac, win):
            self.assertIn("selbstständig, bis der Auftrag ganz erledigt ist", prompt)
            self.assertIn("hörst du sofort auf und berichtest genau", prompt)

    def test_session_follows_the_screen(self):
        screen = FakeScreen()
        screen.platform = "win32"
        session = agent.Session(tenant_id="os", screen=screen, provider="hausverwalter", client=object(), log=[].append)
        self.assertEqual(session.system, agent.system_prompt("win32"))

    def test_long_run_defaults(self):
        if "HV_MAX_STEPS" not in os.environ:
            self.assertEqual(agent.MAX_STEPS, 400)
        self.assertEqual(agent.AZURE_CHAIN_CALLS, 8)


class ErrorCounterTest(unittest.TestCase):
    def test_failed_actions_are_counted(self):
        session = agent.Session(tenant_id="errors", screen=FakeScreen(fail_on={"left_click"}), client=object(), log=[].append)
        call = _computer_call("call_1", [CLICK_ACTION])
        self.assertEqual(session._run_actions(call), ["Klick ging daneben"])
        self.assertEqual(session.error_count, 1)
        session.stop()
        self.assertEqual(session._run_actions(call), [])
        self.assertEqual(session.error_count, 1)  # Stopp is no error


class PrivacyTest(unittest.TestCase):
    def _session(self, client=None):
        session = agent.Session(tenant_id="privacy", screen=FakeScreen(), provider="hausverwalter", client=client or object(), log=[].append)
        return session

    def test_env_forces_the_mode(self):
        with mock.patch.dict(os.environ, {"HV_DATENSCHUTZ": "1"}):
            session = self._session()
            self.assertTrue(session.datenschutz_aktiv())
            session.privacy = False
            self.assertTrue(session.datenschutz_aktiv())
            self.assertIn(agent.PRIVACY_RULE, session.system)

    def test_result_line_becomes_a_fixed_sentence(self):
        calls = []

        def create(**kwargs):
            calls.append(kwargs)

        session = self._session(client=SimpleNamespace(responses=SimpleNamespace(create=create)))
        session.set_privacy()
        self.assertIn("ERGEBNIS:", session.system)
        session.said = ["Erika Mustermann 1250 Euro\nERGEBNIS: stand=teilweise; anzahl=12; grund=rueckfrage"]
        session._seal_notice()
        ok = "Teilweise erledigt, 12 Stück. Grund: Rückfrage – bitte in der Fernansicht nachsehen."
        self.assertEqual(session.notice, ok)
        self.assertNotIn("Erika", session.notice)
        self.assertEqual(calls, [])
        self.assertIn("letzte Zeile", session.system)
        self.assertIn("ohne Formatierung", session.system)
        wrapped = [
            "ERGEBNIS: stand=teilweise; anzahl=12; grund=rueckfrage.",
            "**ERGEBNIS: stand=teilweise; anzahl=12; grund=rueckfrage**",
            "`ERGEBNIS: stand=teilweise; anzahl=12; grund=rueckfrage`",
            "Zusammenfassung ERGEBNIS: stand=teilweise; anzahl=12; grund=rueckfrage",
            "ERGEBNIS: stand = teilweise ; anzahl = 12 ; grund = rueckfrage",
            "ergebnis: stand=teilweise; anzahl=12; grund=rueckfrage",
            "ERGEBNIS: stand=erledigt; anzahl=1; grund=keine\nERGEBNIS: stand=teilweise; anzahl=12; grund=rueckfrage Erika Mustermann",
        ]
        for text in wrapped:
            session.said = [text]
            session._seal_notice()
            self.assertEqual(session.notice, ok, text)
            self.assertNotIn("Erika", session.notice)
            self.assertNotIn("Mustermann", session.notice)
        session.said = ["ERGEBNIS: stand=fertig; anzahl=12; grund=rueckfrage Erika Mustermann"]
        session._seal_notice()
        self.assertEqual(session.notice, agent.UNCLEAR)
        self.assertNotIn("Erika", session.notice)
        session.said = ["Erika Mustermann"]
        session._seal_notice()
        self.assertEqual(session.notice, agent.UNCLEAR)
        self.assertNotIn("Erika", session.notice)


class PlaceholderTest(unittest.TestCase):
    def test_value_is_typed_and_stays_out_of_history(self):
        secret = "s3cret-value-Xy9"
        with tempfile.TemporaryDirectory() as tmp:
            secret_path = Path(tmp, "geheim.env")
            secret_path.write_text(f"TV_PASS={secret}\n", encoding="utf-8")
            protocol = Path(tmp, "protokoll")
            lines = []

            def log(line):
                lines.append(line)
                agent.write_protocol(line)

            screen = FakeScreen()
            env = {"HV_GEHEIM_DATEI": str(secret_path), "HV_PROTOKOLL_DIR": str(protocol)}
            with mock.patch.dict(os.environ, env):
                session = agent.Session(tenant_id="secret", screen=screen, provider="hausverwalter", client=object(), log=log)
                self.assertIn("{{TV_PASS}}", session.system)
                self.assertNotIn(secret, session.system)
                call = _computer_call("call_1", [{"type": "type", "text": "login {{TV_PASS}}"}])
                errors = session._run_actions(call)
                blob = "\n".join(lines) + json.dumps(call.actions) + session._recap()
                blob += (protocol / "protokoll.log").read_text(encoding="utf-8")
            self.assertEqual(errors, [])
            self.assertEqual(screen.actions[-1]["text"], f"login {secret}")
            self.assertTrue(screen.actions[-1]["secret"])
            self.assertFalse(screen.last_look)
            self.assertEqual(call.actions[0]["text"], "login {{TV_PASS}}")
            self.assertNotIn(secret, blob)
            self.assertIn("{{TV_PASS}}", blob)

    def test_unknown_name_types_nothing(self):
        screen = FakeScreen()
        session = agent.Session(tenant_id="secret", screen=screen, provider="hausverwalter", client=object(), log=[].append)
        call = _computer_call("call_1", [{"type": "type", "text": "{{NOPE}}"}])
        errors = session._run_actions(call)
        self.assertEqual(screen.actions, [])
        self.assertIn("{{NOPE}}", errors[0])

    def test_later_picture_hides_the_secret(self):
        import base64
        import io
        from PIL import Image

        def drop_pillow():
            for name in list(sys.modules):
                if name == "PIL" or name.startswith("PIL."):
                    del sys.modules[name]

        self.addCleanup(drop_pillow)
        secret = "s3cret-value"
        image = Image.new("RGB", (40, 40), (255, 255, 255))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=95)
        raw = base64.b64encode(buffer.getvalue()).decode()

        class Shot(FakeScreen):
            def screenshot(self):
                self.last_texts = [("login s3cret-value", 20, 20), ("s3cr", 5, 5)]
                return raw

        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "geheim.env").write_text(f"TV_PASS={secret}\n", encoding="utf-8")
            screen = Shot()
            with mock.patch.dict(os.environ, {"HV_GEHEIM_DATEI": str(Path(tmp, "geheim.env"))}):
                session = agent.Session(tenant_id="redact", screen=screen, provider="hausverwalter", client=object(), log=[].append)
                session.hide_secrets = True
                shot = session._grab()
                picture = Image.open(io.BytesIO(base64.b64decode(shot))).convert("RGB")
                texts = " ".join(item[0] for item in screen.last_texts)
        self.assertNotIn(secret, texts)
        self.assertNotIn("s3cr", texts)
        self.assertEqual(texts.count("{{TV_PASS}}"), 2)
        self.assertLess(max(picture.getpixel((20, 20))), 30)
        self.assertLess(max(picture.getpixel((5, 5))), 30)


class SuffixTest(unittest.TestCase):
    def test_odd_suffix_counts_as_andere(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "bericht.Müller").write_bytes(b"ab")
            Path(tmp, "a.pdf").write_bytes(b"c")
            with mock.patch.dict(os.environ, {"HV_EXPORT_DIR": tmp}):
                info = agent.export_info()
        self.assertEqual(info["anzahl"], 2)
        self.assertEqual(info["endungen"], [".andere", ".pdf"])
        self.assertNotIn("müller", "".join(info["endungen"]))


if __name__ == "__main__":
    unittest.main()
