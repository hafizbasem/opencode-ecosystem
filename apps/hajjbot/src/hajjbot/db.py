# -*- coding: utf-8 -*-
"""SQLite baglanti + state (kv) yardimcilari."""

import json
import sqlite3
from pathlib import Path
from . import config


def connect():
    p = config.rel_path("db")
    conn = sqlite3.connect(str(p), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-32768")
    conn.execute("PRAGMA mmap_size=67108864")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def data_version(conn):
    """SQLite PRAGMA data_version + total_changes birlesik surumu (0 bayat veri riskiyle okuma onbellegi icin, R19-E2)."""
    try:
        dv = conn.execute("PRAGMA data_version").fetchone()[0]
        return (int(dv), int(conn.total_changes))
    except Exception:
        return (0, 0)


_INITIALIZED_DBS = set()


def _db_key(conn):
    try:
        r = conn.execute("PRAGMA database_list").fetchone()
        return str(r[2] or "") if r else ""
    except Exception:
        return ""


def _ensure_migrations(conn):
    """Round 4 E1/E3: Mevcut SQLite veritabanlarina geriye uyumlu guvenli kolon eklemeleri (veri kaybi YOK)."""
    g_cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    g_adds = [
        ("topic", "TEXT NOT NULL DEFAULT 'hac-umre'"),
        ("member_count", "INTEGER"),
        ("last_message_at", "TEXT"),
        ("activity_score", "REAL"),
    ]
    for col, ddl in g_adds:
        if col not in g_cols:
            conn.execute(f"ALTER TABLE groups ADD COLUMN {col} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_groups_topic_status ON groups(topic, status)")

    r_cols = {r[1] for r in conn.execute("PRAGMA table_info(research_recipes)").fetchall()}
    if "topic" not in r_cols:
        conn.execute("ALTER TABLE research_recipes ADD COLUMN topic TEXT NOT NULL DEFAULT 'hac-umre'")


def init_db(conn=None, force=False):
    own = conn is None
    conn = conn or connect()
    key = _db_key(conn)
    if not force and key and key in _INITIALIZED_DBS:
        if own:
            conn.close()
        return
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    _ensure_migrations(conn)
    conn.commit()
    if key:
        _INITIALIZED_DBS.add(key)
    if own:
        conn.close()


def connect_autocommit():
    """Explicit transaction kontrolu icin (BEGIN IMMEDIATE / COMMIT) otomatik commit kapali baglanti."""
    p = config.rel_path("db")
    conn = sqlite3.connect(str(p), timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-32768")
    conn.execute("PRAGMA mmap_size=67108864")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def get_state(conn, key, default=None):
    row = conn.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except Exception:
        return row["value"]


def set_state(conn, key, value):
    conn.execute(
        "INSERT INTO state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def set_state_atomic(key, value):
    """Tek basina atomik state yazimi (BEGIN IMMEDIATE .. COMMIT)."""
    ac = connect_autocommit()
    try:
        ac.execute("BEGIN IMMEDIATE")
        ac.execute(
            "INSERT INTO state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )
        ac.execute("COMMIT")
    except Exception:
        try:
            ac.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        ac.close()


def write_json_atomic(path, data):
    """JSON dosyalarini gecici dosya + os.replace ile yarim-yazma olmadan atomik kaydeder."""
    import os

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))
