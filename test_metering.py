"""Offline tests for local Luna usage and tenant budgets."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import metering


class MeteringTest(unittest.TestCase):
    def test_usage_reduces_the_tenant_budget(self):
        con = metering.open_db(":memory:")
        self.addCleanup(con.close)
        metering.setup_tenant(con, "intern", "Intern", 0.01)
        metering.setup_tenant(con, "other", "Other", 0.02)

        usage = SimpleNamespace(input_tokens=1000, output_tokens=100)
        self.assertEqual(metering.cost_micro_usd(usage), 1600)
        self.assertEqual(metering.record_usage(con, "intern", "task-1", usage, "gpt-5.6-luna"), 1760)
        self.assertEqual(metering.remaining_micro_usd(con, "intern"), 8240)
        self.assertEqual(metering.remaining_micro_usd(con, "other"), 20000)
        event = con.execute("SELECT * FROM usage_events").fetchone()
        self.assertEqual((event["task_id"], event["model"], event["input_tokens"], event["output_tokens"]),
                         ("task-1", "gpt-5.6-luna", 1000, 100))

        metering.setup_tenant(con, "intern", "Intern", 1)
        self.assertEqual(metering.remaining_micro_usd(con, "intern"), 8240)

    def test_existing_budgets_and_usage_survive_the_schema_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "metering.sqlite")
            con = sqlite3.connect(path)
            con.executescript("""
                CREATE TABLE tenants (
                    tenant_id TEXT PRIMARY KEY, name TEXT, routing_label TEXT UNIQUE,
                    budget_micro_usd INTEGER, created_at INTEGER
                );
                CREATE TABLE usage_events (
                    id TEXT PRIMARY KEY, tenant_id TEXT REFERENCES tenants(tenant_id), task_id TEXT,
                    created_at INTEGER, model TEXT, request_id TEXT, input_tokens INTEGER,
                    output_tokens INTEGER, cache_creation_input_tokens INTEGER, cache_read_input_tokens INTEGER,
                    cost_micro_usd INTEGER
                );
                CREATE INDEX usage_events_by_tenant ON usage_events (tenant_id, created_at);
                INSERT INTO tenants VALUES ('intern', 'Intern', 'old', 10000, 1);
                INSERT INTO usage_events VALUES ('event-1', 'intern', 'task-1', 2, 'gpt-5.6-luna',
                                                  NULL, 1000, 100, 25, 30, 1760);
            """)
            con.close()

            for _ in range(2):
                con = metering.open_db(path)
                try:
                    self.assertEqual(metering.remaining_micro_usd(con, "intern"), 8240)
                    event = con.execute("SELECT * FROM usage_events").fetchone()
                    self.assertEqual((event["id"], event["input_tokens"]), ("event-1", 1055))
                    self.assertEqual(len(event), 8)
                    self.assertEqual(len(metering.get_tenant(con, "intern")), 4)
                finally:
                    con.close()


if __name__ == "__main__":
    unittest.main()
