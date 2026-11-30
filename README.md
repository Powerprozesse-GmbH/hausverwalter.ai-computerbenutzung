# hausverwalter.ai Computerbenutzung

Die KI bedient Ihren Computer. Sie schreiben, was erledigt werden soll, zum Beispiel „Buche die Rechnung von Firma Müller in PowerHaus“, und der Assistent klickt und tippt selbst. Das klappt auch in Programmen auf dem Terminalserver (Remotedesktop, Citrix), denn er arbeitet mit dem, was auf dem Bildschirm zu sehen ist.

Sie sehen jeden Schritt: Ein roter Rahmen leuchtet am Bildschirmrand, oben steht, was er gerade tut, und Sie können jederzeit **Pause** oder **Stopp** drücken.

Für Mac und Windows. Teil von [hausverwalter.ai](https://hausverwalter.ai).
## Was er macht

- Er macht ein Bildschirmfoto. GPT-5.6 Luna entscheidet über den Server von hausverwalter.ai den nächsten Schritt. Bei einer technischen Störung übernimmt Claude Sonnet den laufenden Auftrag. Der Assistent bewegt Maus und Tastatur.
- Texte auf dem Bildschirm erkennt er direkt auf Ihrem Computer (Apple Vision bzw. Windows-Texterkennung), damit jeder Klick genau sitzt.
- Er arbeitet selbstständig, auch an langen Aufgaben über Stunden. Er fragt nur vor Schritten, die sich nicht rückgängig machen lassen (senden, löschen, bezahlen, abschicken, überschreiben), und wenn Zugangsdaten fehlen.
- Passwörter, PINs und Bankdaten gibt er nie selbst ein.
- Geht etwas schief, das Schaden anrichten kann, hört er sofort auf und sagt genau, was passiert ist.

## Datenschutz (DSGVO)

- **Wohin gehen die Bildschirmfotos?** Über hausverwalter.ai zu GPT-5.6 Luna auf Azure OpenAI in der EU. Bei einem Wechsel zu Claude Sonnet verarbeitet AWS Bedrock die Bilder in der EU.
- **Was speichert das Programm?** Bildschirmfotos und erkannte Texte liegen auf Ihrem Computer nur im Arbeitsspeicher. Auf dem Mac landet das Bildschirmfoto kurz in einer temporären Datei, die sofort gelöscht wird.
- **Ihr API-Schlüssel** liegt im Schlüsselspeicher des Betriebssystems (Mac: Schlüsselbund, Windows: Anmeldeinformationsverwaltung), nie in einer Datei.
- **Das Bedienfenster** ist nur auf diesem Computer erreichbar (127.0.0.1) und bei jedem Start mit einem neuen Zugangscode geschützt, den nur Ihr Benutzerkonto lesen kann. Webseiten und andere Benutzer können den Assistenten nicht steuern.
- **Kein Tracking:** Mitgeschickt werden nur die Programmversion und eine zufällige Auftragsnummer. Auf Ihrem Computer zählt er nur, wie viele Fehler es gab, ohne Inhalt.

## Was Sie brauchen

- Ein hausverwalter.ai-Konto mit KI-Guthaben und einen API-Schlüssel: hausverwalter.ai › Einstellungen › API-Schlüssel & MCP.
- Einen Mac mit aktuellem macOS oder einen PC mit Windows 10 (ab Version 2004) oder Windows 11.
- Keine Administratorrechte.

## Installieren

Am einfachsten bitten Sie Ihren KI-Agenten (zum Beispiel OpenCode oder Hermes), diesen Befehl auszuführen. Oder Sie kopieren ihn selbst in das Programm „Terminal“ (Mac) bzw. „PowerShell“ (Windows).

**Mac:**

```bash
curl -fsSL https://raw.githubusercontent.com/Powerprozesse-GmbH/hausverwalter.ai-computerbenutzung/main/install.sh | bash
```

**Windows:**

```powershell
irm https://raw.githubusercontent.com/Powerprozesse-GmbH/hausverwalter.ai-computerbenutzung/main/install.ps1 | iex
```

Was dabei passiert:

1. Python wird in Ihren Benutzerordner geladen (über das Werkzeug „uv“), ohne Administratorrechte und ohne Ihr System zu verändern.
2. Das Programm kommt nach `~/Library/Application Support/hausverwalter-computer` (Mac) bzw. `%LOCALAPPDATA%\hausverwalter-computer` (Windows).
3. Ein kleines Fenster fragt nach Ihrem API-Schlüssel. Die Eingabe ist verdeckt, auch Ihr KI-Agent sieht den Schlüssel nicht.
4. Es entsteht das Programm „hausverwalter.ai Computerbenutzung“ (Mac: Ordner „Programme“ in Ihrem Benutzerordner, Windows: Startmenü). Es läuft ohne eigenes Fenster.
5. Ihr KI-Agent wird eingetragen (OpenCode, Claude-App, Claude Code, falls vorhanden), und der Assistent startet.
6. Nur Mac: Der Assistent öffnet nacheinander **Bildschirmaufnahme** und **Bedienungshilfen** und sagt Ihnen, welchen Schalter Sie einschalten. Danach macht er von selbst weiter.

Zum Aktualisieren den Befehl einfach noch einmal ausführen. Der Schlüssel bleibt gespeichert.

## Starten und bedienen

1. Starten: Doppelklick auf **hausverwalter.ai Computerbenutzung** (Mac) bzw. Startmenü › **hausverwalter.ai Computerbenutzung** (Windows). Ihr KI-Agent startet es sonst von selbst.
2. Sie sprechen nur mit Ihrem KI-Agenten: Er gibt dem Assistenten die Aufträge.
3. Während er arbeitet, können Sie Ihrem KI-Agenten weiter schreiben: Korrekturen („nimm die andere Rechnung“) oder Fragen („was machst du gerade?“).
4. Oben auf dem Bildschirm sehen Sie die Leiste:
   - **Pause**: Er hält vor dem nächsten Schritt an, der Rahmen wird gelb. **Weiter** macht weiter.
   - **Stopp**: Er bricht sofort ab und macht keinen Schritt mehr.
5. Notfall: **Stopp** drücken.

## Kosten

- hausverwalter.ai rechnet die Computer-Bedienung über Ihr KI-Guthaben ab.
- Im Bedienfenster sehen Sie eine Schätzung (Tokens und ungefähre Kosten). Maßgeblich ist die Abrechnung in hausverwalter.ai.
- Ist das Guthaben leer, meldet er „KI-Guthaben aufgebraucht – in hausverwalter.ai aufladen.“ und hält an.

Ein neuer Auftrag startet wieder mit GPT-5.6 Luna. Mit `HV_CLOUD_ENGINE=sonnet` startet der Kundenmodus direkt mit Claude Sonnet.

## Für KI-Agenten (MCP)

Der Assistent ist auch ein MCP-Server namens `computer`. So kann Ihr KI-Agent ihm Aufträge geben, während Sie ganz normal mit Ihrem Agenten sprechen. Werkzeuge:

| Werkzeug | Zweck |
| --- | --- |
| `computer_auftrag` | Auftrag geben (läuft schon einer: Nachricht an ihn) |
| `computer_nachricht` | Korrektur, Antwort oder Frage des Nutzers weitergeben |
| `computer_status` | Bis zu 50 Sekunden auf Neues warten: Zustand, neue Schritte, letzte Nachricht |
| `computer_pause`, `computer_weiter`, `computer_stopp` | Anhalten, weitermachen, abbrechen |

Ablauf für den Agenten: `computer_auftrag` aufrufen, dann `computer_status`, bis er fertig ist oder etwas fragt. Fragen des Assistenten an den Nutzer weitergeben und die Antwort mit `computer_nachricht` zurückschicken. Der Assistent startet von selbst und fragt von selbst nach den Freigaben.

Der Installer trägt OpenCode, die Claude-App und Claude Code selbst ein. Aufbau:

**OpenCode** (`~/.config/opencode/opencode.json`):

```json
{
  "mcp": {
    "servers": {
      "computer": {
        "type": "local",
        "command": ["<Installationsordner>/venv/bin/python", "<Installationsordner>/app/desktop_agent/mcp_server.py"],
        "timeout": {"startup": 90000, "catalog": 90000, "execution": 90000}
      }
    }
  }
}
```

**Hermes** (`~/.hermes/config.yaml`):

```yaml
mcp_servers:
  computer:
    command: "<Installationsordner>/venv/bin/python"
    args: ["<Installationsordner>/app/desktop_agent/mcp_server.py"]
    timeout: 90
```

Unter Windows heißt der Python-Pfad `<Installationsordner>\venv\Scripts\python.exe`.

## Schlüssel ändern oder entfernen

- Neuer Schlüssel: Installationsbefehl erneut ausführen, vorher `HV_NEUER_SCHLUESSEL=1` setzen.
  Mac: `curl -fsSL https://raw.githubusercontent.com/Powerprozesse-GmbH/hausverwalter.ai-computerbenutzung/main/install.sh | HV_NEUER_SCHLUESSEL=1 bash`
  Windows: `$env:HV_NEUER_SCHLUESSEL = "1"; irm https://raw.githubusercontent.com/Powerprozesse-GmbH/hausverwalter.ai-computerbenutzung/main/install.ps1 | iex`
- Schlüssel löschen: `<Python> <Installationsordner>/app/desktop_agent/api_key.py loeschen`
- Deinstallieren: Schlüssel löschen, dann den Installationsordner und das Startsymbol löschen.

## Linux-Container, Datenschutz, Platzhalter, Fenster

- Linux (Container, X11 über `DISPLAY`): `LinuxScreen` macht das Bild mit mss, Maus und Tasten mit xdotool, Texterkennung mit `tesseract -l deu+eng tsv`. `key`, `keydown` und `keyup` bekommen nur einen Wert aus der festen Tastenliste oder ein einzelnes Zeichen, immer hinter `--`. Kein Leuchtrand, keine Mac-Rechte, kein Startsymbol, kein Schlüsselfenster. Liegt `HV_API_KEY_FILE`, kommt der API-Schlüssel aus dieser Datei.
- Datenschutz: `HV_DATENSCHUTZ=1` bleibt an. Sonst `datenschutz: true` im Auftrag. Die steuernde KI bekommt nur Zustand, Schritte, Kosten, Fehlerart, Dateien (Anzahl, Endungen, Größe aus `HV_EXPORT_DIR`) und eine feste Meldung. Die Bedien-KI soll die Zeile allein als letzte Zeile ohne Formatierung schreiben: `ERGEBNIS: stand=erledigt|teilweise|nicht_erledigt; anzahl=<Zahl>; grund=keine|zugang_fehlt|nicht_gefunden|programm_fehler|rueckfrage|abgebrochen|sonstiges`. Gelesen wird die letzte Fundstelle, auch mit Punkt oder Sternchen daneben. In den Satz kommen nur die drei Werte. Fehlt die Zeile: „Ergebnis unklar (Datenschutz), bitte Protokoll prüfen lassen.“ Endungen nur Punkt plus 1–8 Buchstaben oder Ziffern, sonst `.andere`. Protokoll nur in `HV_PROTOKOLL_DIR`, wenn der Ordner gesetzt ist.
- Platzhalter: `HV_GEHEIM_DATEI` mit Zeilen `NAME=WERT`. Die Bedien-KI tippt `{{NAME}}`. Der Wert wird erst beim Tippen eingesetzt, diese Aktion macht kein neues Bild. Danach werden erkannte Stellen, die den Wert oder ein Teilstück ab 4 Zeichen enthalten, im Bild geschwärzt und im Text durch `{{NAME}}` ersetzt.
- Fenster: `computer_auftrag` mit `fenster` (Fenstertitel). Mac und Windows steuern dann nur dieses Fenster.

## Für Entwickler

```bash
uv venv --python 3.12 && uv pip install -r requirements.txt
cd desktop_agent && PYTHONPATH=.. ../.venv/bin/python -m unittest test_agent.py test_mcp_server.py test_linux_control.py test_win_control.py test_server.py test_api_key.py test_install_ps1.py
```

- `desktop_agent/agent.py`: Ablauf (Modellaufrufe, Pause/Stopp, Zusammenfassung langer Verläufe)
- `desktop_agent/mac_control.py`, `win_control.py`, `linux_control.py`: Bildschirm, Maus, Tastatur, Texterkennung
- `desktop_agent/server.py`: Bedienfenster auf 127.0.0.1:8765, `overlay.py` / `overlay_win.py`: Rahmen und Leiste
- `desktop_agent/mcp_server.py`: MCP-Server für KI-Agenten, `api_key.py`: Schlüssel im Schlüsselspeicher

Die Tests laufen ohne Bildschirmzugriff und ohne KI-Aufrufe. Lizenz: MIT.
