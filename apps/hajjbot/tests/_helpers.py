# -*- coding: utf-8 -*-
"""Testler icin izole gecici HajjBot ortami (canli DB'ye ASLA dokunmaz)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PROJ_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJ_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class IsolatedHajjBotTest(unittest.TestCase):
    """Her test icin gecici kok + temiz SQLite DB kurar; cikista tamamen temizler."""

    def setUp(self):
        from hajjbot import config, db, agents

        self._orig_root = config.ROOT
        self._orig_cfg_path = config.CONFIG_PATH
        self._orig_cfg = json.loads(json.dumps(config.CONFIG))
        self._orig_pace = dict(config.PACE)
        self._orig_paths = dict(config.PATHS)

        self.tmpdir = Path(tempfile.mkdtemp(prefix="hajjbot-test-"))
        (self.tmpdir / "data").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "logs").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "inbox" / "archive").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "reports").mkdir(parents=True, exist_ok=True)

        cfg = json.loads((PROJ_ROOT / "config.json").read_text(encoding="utf-8"))
        # Testlerde harici OpenCode DB/relay etkisini kontrol altinda tutmak icin temiz config kopyasi;
        # eski cok-dilli birim testleri varsayilan olarak tr_only_join=False ile izole calisir.
        cfg.setdefault("queue_priority", {})["tr_only_join"] = False
        (self.tmpdir / "config.json").write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        config.ROOT = self.tmpdir
        config.CONFIG_PATH = self.tmpdir / "config.json"
        config.reload_if_changed(force=True)
        db._INITIALIZED_DBS.clear()
        agents._ENSURED_DBS.clear()

        self.conn = db.connect()
        db.init_db(self.conn, force=True)
        agents.ensure_agents(self.conn)

    def tearDown(self):
        from hajjbot import config, db, agents

        try:
            self.conn.close()
        except Exception:
            pass
        config.ROOT = self._orig_root
        config.CONFIG_PATH = self._orig_cfg_path
        config.CONFIG = self._orig_cfg
        config.PACE = self._orig_pace
        config.PATHS = self._orig_paths
        config._CONFIG_MTIME = None
        db._INITIALIZED_DBS.clear()
        agents._ENSURED_DBS.clear()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def add_group(
        self,
        code,
        status="pending_check",
        name="Hajj Umrah Group",
        lang="tr",
        region="TR",
        source="websearch",
        hint="",
        note="",
        found_at=None,
        validated_at=None,
    ):
        from hajjbot import config

        now_s = config.now_iso()
        self.conn.execute(
            """INSERT INTO groups(code, url, name, status, lang, region, source, hint, note,
                                  found_at, validated_at, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                code,
                f"https://chat.whatsapp.com/{code}",
                name,
                status,
                lang,
                region,
                source,
                hint,
                note,
                found_at or now_s,
                validated_at,
                now_s,
                now_s,
            ),
        )
        self.conn.commit()
