-- HajjBot 2.0 SQLite schema
CREATE TABLE IF NOT EXISTS groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  url TEXT NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  lang TEXT NOT NULL DEFAULT '',
  region TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT '',
  hint TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'unchecked',
  found_at TEXT,
  validated_at TEXT,
  checked_at TEXT,
  validation_note TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_groups_status ON groups(status);
CREATE INDEX IF NOT EXISTS idx_groups_lang ON groups(lang);
CREATE INDEX IF NOT EXISTS idx_groups_status_validated ON groups(status, validated_at);
CREATE INDEX IF NOT EXISTS idx_groups_status_checked ON groups(status, checked_at);
CREATE INDEX IF NOT EXISTS idx_groups_source_status ON groups(source, status);

CREATE TABLE IF NOT EXISTS attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  code TEXT,
  name TEXT,
  kind TEXT NOT NULL DEFAULT 'auto',
  outcome TEXT NOT NULL,
  counted INTEGER NOT NULL DEFAULT 0,
  duration_ms INTEGER,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_attempts_ts ON attempts(ts);
CREATE INDEX IF NOT EXISTS idx_attempts_code_id ON attempts(code, id);
CREATE INDEX IF NOT EXISTS idx_attempts_outcome_ts ON attempts(outcome, ts);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  type TEXT NOT NULL,
  message TEXT NOT NULL,
  data TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_type_id ON events(type, id);

CREATE TABLE IF NOT EXISTS research_recipes (
  seq INTEGER PRIMARY KEY,
  id TEXT NOT NULL UNIQUE,
  pack TEXT NOT NULL,
  lang TEXT NOT NULL,
  hl TEXT NOT NULL,
  engine TEXT NOT NULL,
  site TEXT,
  query TEXT NOT NULL,
  params TEXT NOT NULL DEFAULT '',
  uses INTEGER NOT NULL DEFAULT 0,
  last_used_at TEXT,
  last_status TEXT,
  last_found INTEGER
);

CREATE TABLE IF NOT EXISTS state (
  key TEXT PRIMARY KEY,
  value TEXT
);

-- Cok-ajanli mimari (v2.2): ajan kayit defteri + calisma gecmisi
CREATE TABLE IF NOT EXISTS agents (
  name TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  role TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  enabled INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'idle',
  current_task TEXT,
  last_run_at TEXT,
  last_run_result TEXT,
  last_heartbeat_at TEXT,
  runs INTEGER NOT NULL DEFAULT 0,
  success INTEGER NOT NULL DEFAULT 0,
  errors INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  status TEXT NOT NULL DEFAULT 'running',
  summary TEXT,
  data TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_runs_agent ON agent_runs(agent, id);
CREATE INDEX IF NOT EXISTS idx_agent_runs_status ON agent_runs(status);
