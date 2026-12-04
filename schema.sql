-- Local metering for Azure. Customer credit is managed by hausverwalter.ai.

CREATE TABLE IF NOT EXISTS tenants (
  tenant_id          TEXT PRIMARY KEY,
  name               TEXT NOT NULL,
  budget_micro_usd   INTEGER NOT NULL,
  created_at         INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_events (
  id                TEXT PRIMARY KEY,
  tenant_id         TEXT NOT NULL REFERENCES tenants(tenant_id),
  task_id           TEXT NOT NULL,
  created_at        INTEGER NOT NULL,
  model             TEXT NOT NULL,
  input_tokens      INTEGER NOT NULL,
  output_tokens     INTEGER NOT NULL,
  cost_micro_usd    INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS usage_events_by_tenant ON usage_events (tenant_id, created_at);
