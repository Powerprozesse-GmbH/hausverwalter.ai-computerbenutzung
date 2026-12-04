"""Local SQLite budgets and usage for GPT-5.6 Luna on Azure."""

from __future__ import annotations

import argparse
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

DB_PATH = Path(os.environ.get("HV_METERING_DB", "metering.sqlite"))
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# USD per million tokens, equivalent to micro-USD per token.
LUNA_PRICE_PER_MTOK = {"input": 1.00, "output": 6.00}
AZURE_PREMIUM = 1.10  # local estimate for EU Data Zone


def open_db(path: Path = DB_PATH) -> sqlite3.Connection:
    # The server opens the connection in one thread and runs tasks in another.
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in con.execute("PRAGMA table_info(usage_events)")}
            migrate = "cache_creation_input_tokens" in columns
            if migrate:
                con.execute("ALTER TABLE usage_events RENAME TO previous_usage_events")
                con.execute("ALTER TABLE tenants RENAME TO previous_tenants")
                con.execute("DROP INDEX IF EXISTS usage_events_by_tenant")
            for statement in schema.split(";"):
                if statement.strip():
                    con.execute(statement)
            if migrate:
                _copy_previous_usage(con)
    except Exception:
        con.close()
        raise
    return con


def _copy_previous_usage(con: sqlite3.Connection) -> None:
    """Keep existing tenant budgets and billed totals when simplifying the schema."""
    con.execute("""
        INSERT INTO tenants (tenant_id, name, budget_micro_usd, created_at)
        SELECT tenant_id, name, budget_micro_usd, created_at FROM previous_tenants
    """)
    con.execute("""
        INSERT INTO usage_events (id, tenant_id, task_id, created_at, model, input_tokens, output_tokens, cost_micro_usd)
        SELECT id, tenant_id, task_id, created_at, model,
               input_tokens + cache_creation_input_tokens + cache_read_input_tokens, output_tokens, cost_micro_usd
        FROM previous_usage_events
    """)
    con.execute("DROP TABLE previous_usage_events")
    con.execute("DROP TABLE previous_tenants")


def get_tenant(con: sqlite3.Connection, tenant_id: str) -> sqlite3.Row:
    row = con.execute("SELECT * FROM tenants WHERE tenant_id = ?", (tenant_id,)).fetchone()
    if row is None:
        raise KeyError(f"unknown tenant {tenant_id!r}, run setup-tenant first")
    return row


def remaining_micro_usd(con: sqlite3.Connection, tenant_id: str) -> int:
    tenant = get_tenant(con, tenant_id)
    (spent,) = con.execute(
        "SELECT COALESCE(SUM(cost_micro_usd), 0) FROM usage_events WHERE tenant_id = ?",
        (tenant_id,),
    ).fetchone()
    return tenant["budget_micro_usd"] - spent


def cost_micro_usd(usage: Any, premium: float = 1.0) -> int:
    return round(premium * (
        usage.input_tokens * LUNA_PRICE_PER_MTOK["input"] + usage.output_tokens * LUNA_PRICE_PER_MTOK["output"]
    ))


def record_usage(con: sqlite3.Connection, tenant_id: str, task_id: str, usage: Any, model: str) -> int:
    cost = cost_micro_usd(usage, AZURE_PREMIUM)
    with con:
        con.execute(
            """
            INSERT INTO usage_events (id, tenant_id, task_id, created_at, model, input_tokens, output_tokens, cost_micro_usd)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), tenant_id, task_id, int(time.time()), model, usage.input_tokens, usage.output_tokens, cost),
        )
    return cost


def setup_tenant(con: sqlite3.Connection, tenant_id: str, name: str, budget_usd: float) -> None:
    with con:
        con.execute(
            """
            INSERT INTO tenants (tenant_id, name, budget_micro_usd, created_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(tenant_id) DO NOTHING
            """,
            (tenant_id, name, round(budget_usd * 1_000_000), int(time.time())),
        )


def cmd_report(con: sqlite3.Connection) -> None:
    rows = con.execute(
        """
        SELECT t.tenant_id, t.budget_micro_usd, COUNT(u.id) AS calls,
               COALESCE(SUM(u.input_tokens), 0) AS input_tokens,
               COALESCE(SUM(u.output_tokens), 0) AS output_tokens,
               COALESCE(SUM(u.cost_micro_usd), 0) AS cost
        FROM tenants t LEFT JOIN usage_events u USING (tenant_id)
        GROUP BY t.tenant_id ORDER BY t.tenant_id
        """
    ).fetchall()
    for r in rows:
        print(
            f"{r['tenant_id']}: {r['calls']} Aufrufe, {r['input_tokens']} / {r['output_tokens']} Tokens, "
            f"{r['cost'] / 1_000_000:.4f} von {r['budget_micro_usd'] / 1_000_000:.2f} USD"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    setup = sub.add_parser("setup-tenant")
    setup.add_argument("--tenant", required=True)
    setup.add_argument("--name", required=True)
    setup.add_argument("--budget-usd", type=float, required=True)
    sub.add_parser("report")
    args = parser.parse_args()

    con = open_db()
    try:
        if args.command == "setup-tenant":
            setup_tenant(con, args.tenant, args.name, args.budget_usd)
        else:
            cmd_report(con)
    finally:
        con.close()


if __name__ == "__main__":
    main()
