-- Broker-style terminal: order types (SL / SL-M / IOC), watchlists, trading PIN.
ALTER TABLE orders ADD COLUMN trigger_price REAL;
ALTER TABLE orders ADD COLUMN validity TEXT NOT NULL DEFAULT 'DAY';
ALTER TABLE orders ADD COLUMN product TEXT NOT NULL DEFAULT 'intraday';
ALTER TABLE users ADD COLUMN pin_hash TEXT;
ALTER TABLE users ADD COLUMN pin_failed INTEGER NOT NULL DEFAULT 0;
CREATE TABLE watchlists (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, name TEXT NOT NULL, symbols TEXT NOT NULL DEFAULT '[]', updated_at TEXT NOT NULL,
  UNIQUE(user_id, position)
);
