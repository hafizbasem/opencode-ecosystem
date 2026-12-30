# -*- coding: utf-8 -*-
"""Round 7 Hedefli Paket (HajjBot v2.18.1) birim testleri:
1) Claim seviyesinde TR-only filtresi (queue_priority.tr_only_join):
   - Acikken Endonezce PASAR/JUAL BELI/UMROH/RUANG SHARING, Arapca ve ilgisiz gurultu
     DB lang='tr' olsa bile elenir; ilk gercek TR Hac/Umre adayi secilir.
   - Kapaliyken eski cok-dilli davranis birebir korunur (0 regresyon).
2) Resmi idempotent lang metadata duzeltici (maintenance.fix_mislabeled_langs + wa.ps1 fix-langs).
3) Sentinel tests alani (scripts/update-sentinel.ps1 -> BOM'suz UTF-8, tests asla null degil).
4) Watchdog join_attempt_stall filtre-farkindaligi + compact_watchdog_payload join_stall_min duzeltmesi.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tests._helpers import IsolatedHajjBotTest  # noqa: E402


class Round7TrClaimTests(IsolatedHajjBotTest):
    def _set_tr_only(self, enabled: bool):
        from hajjbot import config

        config.CONFIG.setdefault("queue_priority", {})["tr_only_join"] = bool(enabled)
        cfg_p = self.tmpdir / "config.json"
        cfg_obj = json.loads(cfg_p.read_text(encoding="utf-8"))
        cfg_obj.setdefault("queue_priority", {})["tr_only_join"] = bool(enabled)
        cfg_p.write_text(json.dumps(cfg_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        config._CONFIG_MTIME = None

    def _seed_mixed_queue(self):
        from hajjbot import config

        fresh = config.now_iso()
        # 1) Hatali lang='tr' isaretli Endonezce PASAR UMROH / BAWWABATUL / RUANG SHARING + hint bazli adaylar
        self.add_group(
            "ID_PASAR_0000000000001",
            name="PASAR UMROH - JUAL BELI & NETWORKING Bawwabatul Haramain Group",
            lang="tr",
            region="hac whatsapp",
            source="whatsapp-ici",
            hint="PASAR UMROH - JUAL BELI & NETWORKING",
            found_at=fresh,
            validated_at=fresh,
        )
        self.add_group(
            "ID_SYAHAB_000000000002",
            name="SYAHAB TRANS TRAVEL",
            lang="tr",
            region="hac whatsapp",
            source="whatsapp-ici",
            hint="PASAR UMROH - JUAL BELI & NETWORKING",
            note="PASAR UMROH - JUAL BELI & NETWORKING",
            found_at=fresh,
            validated_at=fresh,
        )
        self.add_group(
            "ID_RUANG_0000000000003",
            name="RUANG SHARING UMROH MEDITAMA",
            lang="tr",
            region="global",
            source="facebook",
            found_at=fresh,
            validated_at=fresh,
        )
        # 2) Hatali lang='tr' isaretli Arapca grup
        self.add_group(
            "AR_MISLAB_000000000004",
            name="عمرة بدون وكالة Q/A",
            lang="tr",
            region="SA, AE, KW, EG",
            source="youtube-search",
            found_at=fresh,
            validated_at=fresh,
        )
        # 3) Yabanci Ingilizce & Fransizca adaylar
        self.add_group(
            "EN_UK_0000000000000005",
            name="HAJJ 2027 Support Group - Bilal Tours UK",
            lang="en",
            region="global",
            source="websearch",
            found_at=fresh,
            validated_at=fresh,
        )
        self.add_group(
            "FR_MED_000000000000006",
            name="Sessions arabe à Medine année scolaire 2025",
            lang="fr",
            region="FR,BE,CH",
            source="websearch",
            found_at=fresh,
            validated_at=fresh,
        )
        # 4) Hac/Umre disi Turkce gurultu
        self.add_group(
            "TR_CHESS_0000000000007",
            name="YILDIZLAR (13-18) SATRANÇ KOCAELİ İL BİRİNCİLİĞİ",
            lang="tr",
            region="TR",
            source="startpage",
            found_at=fresh,
            validated_at=fresh,
        )
        # 5) Gercek TR Hac/Umre adaylari (biri tr, ikisi yanlis id/en etiketli, biri TR seyahat+umre notlu)
        self.add_group(
            "TR_REAL_00000000000008",
            name="Bireysel Umre Kafilesi 2027",
            lang="tr",
            region="Türkiye",
            source="websearch",
            found_at=fresh,
            validated_at=fresh,
        )
        self.add_group(
            "TR_RESCUE_ID_000000009",
            name="Umre Otel ve Bireysel Konaklama",
            lang="id",
            region="global",
            source="facebook",
            hint="facebook.com",
            note="chat.whatsapp.com umroh 2027",
            found_at=fresh,
            validated_at=fresh,
        )
        self.add_group(
            "TR_RESCUE_EN_000000010",
            name="Medine Rehberi",
            lang="en",
            region="global",
            source="facebook",
            found_at=fresh,
            validated_at=fresh,
        )
        self.add_group(
            "TR_TRAVEL_000000000011",
            name="Seferi alem Turizm",
            lang="tr",
            region="TR",
            source="instagram",
            note="Instagram reel - Umre yolculuğu",
            found_at=fresh,
            validated_at=fresh,
        )

    def test_1_live_config_has_tr_only_join_enabled(self):
        live_cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertTrue(live_cfg.get("queue_priority", {}).get("tr_only_join"))
        ver_parts = tuple(int(x) for x in str(live_cfg.get("version") or "0.0.0").split(".")[:3])
        self.assertGreaterEqual(ver_parts, (2, 18, 1))

    def test_2_tr_only_join_enabled_picks_only_real_tr_and_skips_pasar_umroh_and_ar(self):
        from hajjbot import cli, core, priority

        self._seed_mixed_queue()
        self._set_tr_only(True)

        # next_candidates + claim_run yalniz 4 gercek TR adayini dondurmeli!
        cands = core.next_candidates(self.conn, limit=10, include_score=True)
        codes = [c["code"] for c in cands]
        self.assertEqual(
            set(codes),
            {
                "TR_REAL_00000000000008",
                "TR_RESCUE_ID_000000009",
                "TR_RESCUE_EN_000000010",
                "TR_TRAVEL_000000000011",
            },
        )
        self.assertEqual(codes[0], "TR_REAL_00000000000008")
        for forbidden in (
            "ID_PASAR_0000000000001",
            "ID_SYAHAB_000000000002",
            "ID_RUANG_0000000000003",
            "AR_MISLAB_000000000004",
            "EN_UK_0000000000000005",
            "FR_MED_000000000000006",
            "TR_CHESS_0000000000007",
        ):
            self.assertNotIn(forbidden, codes)

        # claim_run da ayni TR-only listesini kilitlemeli!
        cl = core.claim_run(note="r7-tr-claim")
        self.assertTrue(cl["claimed"])
        cl_codes = [c["code"] for c in cl["next_codes"]]
        self.assertEqual(cl_codes[0], "TR_REAL_00000000000008")
        self.assertNotIn("ID_PASAR_0000000000001", cl_codes)
        self.assertNotIn("AR_MISLAB_000000000004", cl_codes)
        core.release_run(self.conn, note="cleanup")

        # --all-langs override gecici olarak tum dilleri dondurebilmeli
        h_all, p_all, _ = cli.execute_fast(["next", "--limit", "10", "--all-langs"])
        self.assertTrue(h_all)
        all_codes = [c["code"] for c in p_all]
        self.assertIn("EN_UK_0000000000000005", all_codes)

        # classify_tr_join_candidate gerekceleri dogru siniflamali
        ok_id, rsn_id = priority.classify_tr_join_candidate(
            {"name": "PASAR UMROH - JUAL BELI", "lang": "tr", "region": "TR"}
        )
        self.assertFalse(ok_id)
        self.assertEqual(rsn_id, "non_tr_id_ms_name")

    def test_3_tr_only_join_disabled_preserves_legacy_behavior_zero_regression(self):
        from hajjbot import core

        self._seed_mixed_queue()
        self._set_tr_only(False)

        cands = core.next_candidates(self.conn, limit=10, include_score=True)
        codes = [c["code"] for c in cands]
        # Filtre kapaliyken yabanci/Arapca/Endonezce adaylar eski davranistaki gibi secilmeye devam eder
        self.assertIn("EN_UK_0000000000000005", codes)
        self.assertIn("AR_MISLAB_000000000004", codes)
        self.assertIn("ID_PASAR_0000000000001", codes)
        self.assertIn("TR_REAL_00000000000008", codes)

    def test_4_fix_mislabeled_langs_dry_run_apply_and_idempotency(self):
        from hajjbot import cli, maintenance

        self._seed_mixed_queue()

        # Dry-run DB'ye dokunmaz
        dry = maintenance.fix_mislabeled_langs(self.conn, dry_run=True)
        self.assertTrue(dry["ok"] and dry["dry_run"])
        self.assertEqual(dry["fixed"], 0)
        self.assertEqual(dry["by_transition"].get("tr->id"), 3)
        self.assertEqual(dry["by_transition"].get("tr->ar"), 1)
        self.assertEqual(dry["by_transition"].get("id->tr"), 1)
        self.assertEqual(dry["by_transition"].get("en->tr"), 1)

        # Apply resmi degisikligi yapar ve gercek TR kayitlara dokunmaz
        ap = maintenance.fix_mislabeled_langs(self.conn, dry_run=False)
        self.assertTrue(ap["ok"] and not ap["dry_run"])
        self.assertEqual(ap["fixed"], 6)
        langs = {
            r["code"]: r["lang"]
            for r in self.conn.execute("SELECT code, lang FROM groups").fetchall()
        }
        self.assertEqual(langs["ID_PASAR_0000000000001"], "id")
        self.assertEqual(langs["ID_SYAHAB_000000000002"], "id")
        self.assertEqual(langs["ID_RUANG_0000000000003"], "id")
        self.assertEqual(langs["AR_MISLAB_000000000004"], "ar")
        self.assertEqual(langs["TR_RESCUE_ID_000000009"], "tr")
        self.assertEqual(langs["TR_RESCUE_EN_000000010"], "tr")
        self.assertEqual(langs["TR_REAL_00000000000008"], "tr")
        self.assertEqual(langs["TR_TRAVEL_000000000011"], "tr")
        self.assertEqual(langs["FR_MED_000000000000006"], "fr")

        # Idempotent: ikinci calistirma 0 satir degistirir!
        ap2 = maintenance.fix_mislabeled_langs(self.conn, dry_run=False)
        self.assertEqual(ap2["candidates"], 0)
        self.assertEqual(ap2["fixed"], 0)

        # Fast CLI + Python 3.14 argparse strict kontrolu
        parser = cli.build_parser()
        self.assertIn("fix-langs", parser.format_help())
        h_fl, p_fl, _ = cli.execute_fast(["fix-langs"])
        self.assertTrue(h_fl and p_fl["ok"] and p_fl["dry_run"])

    def test_5_watchdog_join_attempt_stall_filter_aware_and_defer_loop_diagnosis(self):
        from hajjbot import config, core, db, token_economy, watchdog

        self._set_tr_only(True)
        old_att = (config.now() - timedelta(minutes=75)).isoformat(timespec="seconds")
        db.set_state(self.conn, "last_attempt_at", old_att)
        # Yalniz Endonezce + Arapca adaylar var -> 0 uygun TR adayi!
        self.add_group(
            "ID_ONLY_00000000000001",
            name="PASAR UMROH JUAL BELI",
            lang="tr",
            region="global",
        )
        self.add_group(
            "AR_ONLY_00000000000002",
            name="حجاج الداخل",
            lang="ar",
            region="SA",
        )
        self.conn.commit()

        with mock.patch.dict(os.environ, {"HAJJBOT_DISABLE_LIVE_BROWSE_HEAL": "1"}):
            wd_empty = watchdog.check_health(self.conn)
        js_empty = wd_empty["join_stall"]
        self.assertFalse(js_empty["stalled"])
        self.assertEqual(js_empty["eligible_candidates"], 0)
        self.assertEqual(js_empty["raw_pending_check"], 2)
        self.assertEqual(js_empty["suppressed_reason"], "no_eligible_tr_candidates")
        self.assertFalse(any(i["code"] == "join_attempt_stall" for i in wd_empty["issues"]))

        # Simdi gercek bir TR adayi + 3 dk once kosmus Join turu + 3 defer ekle -> P0 defer_loop yakalamali!
        self.add_group(
            "TR_WAIT_00000000000003",
            name="2027 Ramazan Umresi İstanbul",
            lang="tr",
            region="Türkiye",
        )
        recent_ts = (config.now() - timedelta(minutes=3)).isoformat(timespec="seconds")
        self.conn.execute(
            "INSERT INTO agent_runs(agent,started_at,ended_at,status,summary) VALUES('join',?,?, 'skipped','defer')",
            (recent_ts, recent_ts),
        )
        for i in range(3):
            core.event(self.conn, "defer", f"test defer {i}", {"code": f"X{i}"})
        self.conn.commit()

        with mock.patch.dict(os.environ, {"HAJJBOT_DISABLE_LIVE_BROWSE_HEAL": "1"}):
            wd_stall = watchdog.check_health(self.conn)
        js_stall = wd_stall["join_stall"]
        self.assertTrue(js_stall["stalled"])
        self.assertEqual(js_stall["severity"], "P0")
        self.assertEqual(js_stall["stall_cause"], "defer_loop")
        self.assertEqual(js_stall["eligible_candidates"], 1)
        self.assertGreaterEqual(js_stall["recent_defers_1h"], 3)
        self.assertTrue(any(i["code"] == "join_attempt_stall" for i in wd_stall["issues"]))

        # compact_watchdog_payload join_stall_min artik null olmamali!
        comp = token_economy.compact_watchdog_payload(wd_stall)
        self.assertIsNotNone(comp["join_stall_min"])
        self.assertGreaterEqual(comp["join_stall_min"], 70.0)
        self.assertEqual(comp["join_eligible"], 1)
        self.assertTrue(comp["join_tr_only"])
        self.assertEqual(comp["join_stall_cause"], "defer_loop")

    def test_6_update_sentinel_writes_bom_free_json_with_non_null_tests(self):
        ps_script = ROOT / "scripts" / "update-sentinel.ps1"
        with tempfile.TemporaryDirectory(prefix="hajjbot-sent-") as td:
            tdp = Path(td)
            (tdp / "logs").mkdir(parents=True, exist_ok=True)
            (tdp / "data").mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / "config.json", tdp / "config.json")

            r1 = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ps_script),
                    "-Root",
                    str(tdp),
                    "-SkipLiveProbe",
                    "-Round",
                    "7",
                    "-TestsPassed",
                    "96",
                    "-TestsTotal",
                    "96",
                    "-TestsDurationSec",
                    "41.2",
                    "-Summary",
                    "Round 7 sentinel test",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            sent_p = tdp / "logs" / "antigravity-done.json"
            raw_bytes = sent_p.read_bytes()
            self.assertFalse(raw_bytes.startswith(b"\xef\xbb\xbf"), "Sentinel UTF-8 BOM icermemeli!")
            data = json.loads(raw_bytes.decode("utf-8"))
            self.assertIsNotNone(data.get("tests"))
            self.assertTrue(data["tests"]["ok"])
            self.assertEqual(data["tests"]["passed"], 96)
            self.assertEqual(data["tests"]["total"], 96)
            self.assertEqual(data["tests"]["failed"], 0)
            self.assertIn("96/96 PASS", data["tests"]["unittest"])

            # Parametresiz ikinci cagride onceki tests degeri korunmali (asla null olmamali!)
            r2 = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ps_script),
                    "-Root",
                    str(tdp),
                    "-SkipLiveProbe",
                    "-Round",
                    "7",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            data2 = json.loads(sent_p.read_text(encoding="utf-8"))
            self.assertIsNotNone(data2.get("tests"))
            self.assertEqual(data2["tests"]["total"], 96)
            self.assertEqual(data2["tests"]["source"], "preserved_prev")


if __name__ == "__main__":
    unittest.main()
