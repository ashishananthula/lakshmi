-- Module 1 (security), Module 9 (audit, governance) and runtime settings
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  pw_hash TEXT NOT NULL,
  role TEXT NOT NULL,
  mfa_secret_enc TEXT,
  mfa_enabled INTEGER NOT NULL DEFAULT 0,
  failed_count INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  must_change_pw INTEGER NOT NULL DEFAULT 0,
  disabled INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  last_login_at TEXT,
  last_login_ip TEXT
);

CREATE TABLE sessions (
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  refresh_hash TEXT NOT NULL,
  prev_refresh_hash TEXT,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  ip TEXT, user_agent TEXT,
  revoked_at TEXT, revoke_reason TEXT
);
CREATE INDEX ix_sessions_user ON sessions(user_id, revoked_at);

CREATE TABLE security_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, user_id INTEGER, username TEXT, ip TEXT,
  kind TEXT NOT NULL, severity TEXT NOT NULL, detail TEXT
);
CREATE INDEX ix_secev_ts ON security_events(ts);
CREATE INDEX ix_secev_kind ON security_events(kind, ts);

CREATE TABLE api_access (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, user_id INTEGER, username TEXT, method TEXT, path TEXT, route TEXT,
  status INTEGER, ms REAL, ip TEXT
);
CREATE INDEX ix_access_ts ON api_access(ts);
CREATE INDEX ix_access_user ON api_access(user_id, ts);

CREATE TABLE credentials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_user_id INTEGER REFERENCES users(id),
  name TEXT NOT NULL, provider TEXT NOT NULL,
  secret_enc TEXT NOT NULL, masked TEXT NOT NULL,
  created_at TEXT NOT NULL, rotated_at TEXT,
  UNIQUE(provider, name)
);

CREATE TABLE ip_whitelist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cidr TEXT NOT NULL UNIQUE, note TEXT, created_by TEXT, created_at TEXT NOT NULL
);

CREATE TABLE settings (
  key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT
);

-- tamper-evident: each row stores sha256(prev_hash || canonical row)
CREATE TABLE audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  entity TEXT, entity_id TEXT, detail TEXT,
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE
);
CREATE INDEX ix_audit_ts ON audit_events(ts);
CREATE INDEX ix_audit_entity ON audit_events(entity, entity_id);
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

CREATE TABLE approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'PENDING',          -- PENDING | APPROVED | REJECTED | EXECUTED | FAILED | EXPIRED
  requested_by TEXT NOT NULL, requested_at TEXT NOT NULL,
  decided_by TEXT, decided_at TEXT, reason TEXT,
  executed_at TEXT, result TEXT, expires_at TEXT
);
CREATE INDEX ix_appr_status ON approvals(status, requested_at);
