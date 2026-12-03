-- Module 4 (execution), Module 7 (portfolio), Module 8 (strategy lab), Module 9 (decision chain), Module 10 (ops)
CREATE TABLE orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  client_order_id TEXT NOT NULL UNIQUE,          -- idempotency key
  request_hash TEXT NOT NULL,
  trace_id TEXT, ts TEXT NOT NULL, trade_date INTEGER,
  symbol TEXT NOT NULL, side TEXT NOT NULL, qty INTEGER NOT NULL,
  order_type TEXT NOT NULL, algo TEXT NOT NULL, limit_price REAL,
  mode TEXT NOT NULL,                              -- paper | shadow | live
  strategy TEXT, venue TEXT,
  status TEXT NOT NULL,                            -- NEW, RISK_REJECTED, GUARDRAIL_REJECTED, SUBMITTED, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED
  filled_qty INTEGER NOT NULL DEFAULT 0, avg_price REAL,
  arrival_price REAL, expected_price REAL, estimate TEXT,
  reject_reason TEXT, created_by TEXT, updated_at TEXT NOT NULL, latency_ms REAL
);
CREATE INDEX ix_orders_ts ON orders(ts);
CREATE INDEX ix_orders_status ON orders(status);
CREATE INDEX ix_orders_mode ON orders(mode, trade_date);

CREATE TABLE order_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id), ts TEXT NOT NULL, status TEXT NOT NULL, detail TEXT
);
CREATE INDEX ix_oev_order ON order_events(order_id);

CREATE TABLE fills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id), ts TEXT NOT NULL, bar_time TEXT,
  qty INTEGER NOT NULL, price REAL NOT NULL, slice_no INTEGER, venue TEXT, charges REAL
);
CREATE INDEX ix_fills_order ON fills(order_id);

CREATE TABLE positions (
  mode TEXT NOT NULL, strategy TEXT NOT NULL, symbol TEXT NOT NULL,
  qty INTEGER NOT NULL, avg_price REAL NOT NULL, realized_pnl REAL NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
  PRIMARY KEY (mode, strategy, symbol)
);

CREATE TABLE ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, trade_date INTEGER, mode TEXT NOT NULL, strategy TEXT, kind TEXT NOT NULL,
  amount REAL NOT NULL, ref TEXT
);
CREATE INDEX ix_ledger ON ledger(mode, trade_date);

CREATE TABLE decision_chain (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  trace_id TEXT NOT NULL, seq INTEGER NOT NULL, stage TEXT NOT NULL, ts TEXT NOT NULL,
  status TEXT NOT NULL, detail TEXT, prev_hash TEXT NOT NULL, hash TEXT NOT NULL,
  UNIQUE(trace_id, seq)
);
CREATE INDEX ix_chain_trace ON decision_chain(trace_id);

CREATE TABLE trade_cycles (
  trace_id TEXT PRIMARY KEY, ts TEXT NOT NULL, trade_date INTEGER, mode TEXT NOT NULL, strategy TEXT NOT NULL,
  status TEXT NOT NULL, requested_by TEXT, summary TEXT
);

CREATE TABLE strategies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE, name TEXT NOT NULL, description TEXT,
  status TEXT NOT NULL,                            -- RESEARCH | SHADOW | PAPER | LIVE | RETIRED
  active_version INTEGER, created_at TEXT NOT NULL
);

CREATE TABLE strategy_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  strategy_id INTEGER NOT NULL REFERENCES strategies(id), version INTEGER NOT NULL,
  params TEXT NOT NULL, note TEXT, metrics TEXT, created_at TEXT NOT NULL, created_by TEXT,
  UNIQUE(strategy_id, version)
);

CREATE TABLE journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, author TEXT NOT NULL, strategy TEXT, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT, ref TEXT
);
CREATE INDEX ix_journal_ts ON journal(ts);

CREATE TABLE allocations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, method TEXT NOT NULL, weights TEXT NOT NULL,
  metrics TEXT, created_by TEXT, status TEXT NOT NULL DEFAULT 'PROPOSED'
);

CREATE TABLE health_checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, service TEXT NOT NULL, status TEXT NOT NULL,
  latency_ms REAL, detail TEXT
);
CREATE INDEX ix_health_ts ON health_checks(service, ts);

CREATE TABLE job_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL, duration_ms REAL, detail TEXT
);
CREATE INDEX ix_jobs ON job_runs(job, started_at);

CREATE TABLE backups (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL, path TEXT, bytes INTEGER,
  sha256 TEXT, integrity TEXT, duration_ms REAL, detail TEXT
);
