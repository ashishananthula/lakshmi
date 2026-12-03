-- Module 2 (risk), Module 5 (data quality), Module 3 (AI operations)
CREATE TABLE risk_limits (
  key TEXT PRIMARY KEY, value REAL NOT NULL, description TEXT, updated_at TEXT NOT NULL, updated_by TEXT
);

CREATE TABLE kill_switch (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  active INTEGER NOT NULL DEFAULT 0,
  reason TEXT, activated_by TEXT, activated_at TEXT,
  recovered_by TEXT, recovered_at TEXT, recovery_approval_id INTEGER,
  cancelled_orders INTEGER DEFAULT 0
);
INSERT INTO kill_switch (id, active) VALUES (1, 0);

CREATE TABLE risk_decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, trace_id TEXT, symbol TEXT, side TEXT, strategy TEXT, mode TEXT,
  requested_qty INTEGER, approved_qty INTEGER, decision TEXT NOT NULL,
  reasons TEXT, metrics TEXT
);
CREATE INDEX ix_riskdec_ts ON risk_decisions(ts);

CREATE TABLE stress_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL, scenario TEXT NOT NULL, result TEXT NOT NULL
);

CREATE TABLE dq_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, scope TEXT NOT NULL, as_of TEXT, score REAL NOT NULL,
  components TEXT NOT NULL, issues TEXT NOT NULL, symbol_scores TEXT,
  status TEXT NOT NULL, data_version TEXT, duration_ms REAL
);
CREATE INDEX ix_dq_scope ON dq_reports(scope, ts);

CREATE TABLE data_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, source TEXT NOT NULL, fingerprint TEXT NOT NULL,
  files INTEGER, bytes INTEGER, newest_mtime TEXT, detail TEXT,
  UNIQUE(source, fingerprint)
);

CREATE TABLE model_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, version TEXT NOT NULL, sha256 TEXT NOT NULL, path TEXT NOT NULL, store_path TEXT,
  metrics TEXT, status TEXT NOT NULL,              -- ACTIVE | CANDIDATE | ARCHIVED
  created_at TEXT NOT NULL, promoted_at TEXT, promoted_by TEXT, notes TEXT,
  UNIQUE(name, sha256)
);

CREATE TABLE model_predictions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, trace_id TEXT, day INTEGER, symbol TEXT, model TEXT, model_version TEXT,
  score REAL, confidence REAL, regime TEXT, signal TEXT, ood REAL,
  top_features TEXT, explanation TEXT, risk TEXT
);
CREATE INDEX ix_pred_day ON model_predictions(day, symbol);
CREATE INDEX ix_pred_ts ON model_predictions(ts);

CREATE TABLE drift_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, subject TEXT NOT NULL, kind TEXT NOT NULL, metric TEXT, value REAL, threshold REAL,
  severity TEXT NOT NULL, detail TEXT, acknowledged_by TEXT
);
CREATE INDEX ix_drift_ts ON drift_events(ts);
