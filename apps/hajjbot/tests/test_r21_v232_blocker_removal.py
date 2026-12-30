# -*- coding: utf-8 -*-
"""Round-21 (v2.32.0) Tam Engel Kaldirma & Canli Tam Uretim Test Suitesi:
- E1: QuickJS Code-Mode setTimeout/clearTimeout guvenligi (comptia_bridge_code.js, join_flow.js, tab_wake.js, wa_fast_ops.js + 13/13 Node harness)
- E2: fast_win32.chrome_wa_attachment_audit active_targets=None->0 sahte detached alarmi onarimi
- E3: comptia.coalesce_redundant_outbox (opencode hourly + tekrarli DENETCI alarmi) sifir-kayip (lost=0) & benzersiz alarm/Antigravity korumasi
- E4: priority.py + efficiency.py Turkce/Turkiye Islami + Umre + Hac genisletmesi + sohbete-acik oncelik bonusu (+12) + off-topic reddi
- E7: efficiency.research_backpressure_status kademeli salinim egrisi (release_tiers)
- E8: maintenance.diagnose_stuck_unchecked salt-okunur dry-run raporu
- E11: fast_win32 stray cli.py/conhost/powershell pencere tespiti (chrome-wa asla kucultulmez!)
- E12: Surum 2.32.0 ve tum degismez kalkanlar (r16-strict-v1 10/10, 0 navigate, 300s/100-cap, FALLBACK_DIRECT=false)
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (  # noqa: E402
    __version__,
    automations_plan,
    comm_v2,
    comptia,
    config,
    db,
    efficiency,
    execution_plane,
    fast_win32,
    identities,
    maintenance,
    priority,
)


class TestR21V232BlockerRemoval(unittest.TestCase):
    def test_01_version_232_and_permanent_invariants(self):
        v_tuple = tuple(int(x) for x in __version__.split(".")[:3])
        self.assertGreaterEqual(v_tuple, (2, 32, 0))
        self.assertEqual(config.CONFIG.get("version"), __version__)
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        self.assertEqual(len(comm_v2.CANONICAL_14_ROLES), 14)
        self.assertEqual(len(identities.FLEET_20_ROLES), 20)
        surf = execution_plane.audit_direct_execution_surfaces()
        self.assertTrue(surf["ok"])
        self.assertEqual(surf["protected_count"], 10)
        self.assertEqual(config.CONFIG["pace"]["min_interval_seconds"], 300)
        self.assertEqual(config.CONFIG["pace"]["daily_cap"], 100)
        self.assertFalse(config.CONFIG["staging"]["fallback_direct"])

    def test_02_e1_js_quickjs_settimeout_guard_and_node_harness_13(self):
        for rel in (
            "scripts/comptia_bridge_code.js",
            "browser/join_flow.js",
            "browser/tab_wake.js",
            "browser/wa_fast_ops.js",
        ):
            txt = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('typeof setTimeout === "function"', txt, rel)
            self.assertIn('typeof clearTimeout === "function"', txt, rel)
            self.assertNotIn("tools.browse.navigate", txt, rel)
        r = subprocess.run(
            ["node", str(ROOT / "browser" / "wa_flow_harness.js")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
        self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
        data = json.loads(r.stdout)
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(data["passed"], 13)

    def test_03_e2_chrome_wa_audit_never_coerces_none_to_zero(self):
        fake_wins = [
            {"hwnd": 101, "process": "chrome", "title": "(189) WhatsApp - Google Chrome", "iconic": False, "left": 1070, "top": 0, "width": 850, "height": 1030}
        ]
        fake_bh_nocli = {
            "ok": True,
            "state": "healthy",
            "port_open": True,
            "extension_connected": None,
            "active_targets": None,
            "log": {"last_connected_at": "2026-12-24T10:00:00Z", "extension_disconnected_long": False, "zombie_half_open": False, "disconnects_30m": 0},
        }
        fake_bh_cli = dict(fake_bh_nocli, extension_connected=True, active_targets=1)
        old_cache = dict(fast_win32._WA_TARGETS_CACHE)
        try:
            fast_win32._WA_TARGETS_CACHE.update({"ts": 0.0, "active_targets": None, "ext_connected": None})
            with mock.patch.object(fast_win32, "list_windows", return_value=fake_wins), \
                 mock.patch.object(fast_win32.browse_health, "check_relay_health", side_effect=[fake_bh_nocli, fake_bh_cli]), \
                 mock.patch.object(fast_win32.browse_health, "_RELAY_HEALTH_CACHE", {}):
                res = fast_win32.chrome_wa_attachment_audit(run_cli_status=False)
            self.assertTrue(res["ok"], str(res))
            self.assertEqual(res["diagnosis"], "attached_and_healthy")
            self.assertEqual(res["active_targets"], 1)
            self.assertEqual(res["chrome_health_score"], 100)
            self.assertFalse(res["wa_visible_detached"])
        finally:
            fast_win32._WA_TARGETS_CACHE.update(old_cache)

    def test_04_e3_coalesce_outbox_zero_loss_preserves_unique_alerts(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            out_p = td_p / "comptia_outbox.json"
            led_p = td_p / "outbox-delivery-ledger.jsonl"
            dl_p = td_p / "comptia_deadletter.json"
            sample = [
                {"id": "op1", "channel": "opencode", "kind": "status", "created_at": "2026-12-24T01:00:00+03:00", "text": "OpenCode ozet 1"},
                {"id": "op2", "channel": "opencode", "kind": "status", "created_at": "2026-12-24T02:00:00+03:00", "text": "OpenCode ozet 2"},
                {"id": "op3", "channel": "opencode", "kind": "status", "created_at": "2026-12-24T03:00:00+03:00", "text": "OpenCode ozet 3 (son)"},
                {"id": "al_ag", "channel": "alerts", "kind": "alert", "created_at": "2026-12-24T01:30:00+03:00", "text": "✅ Antigravity Round 20 bitti"},
                {"id": "al_d1", "channel": "alerts", "kind": "alert", "created_at": "2026-12-24T02:00:00+03:00", "text": "[DENETCI #CCxItY] ALARM (v2.29 tekrar-1): watchdog critical"},
                {"id": "al_d2", "channel": "alerts", "kind": "alert", "created_at": "2026-12-24T02:15:00+03:00", "text": "[DENETCI #CCxItY] ALARM (v2.29 tekrar-2): watchdog critical"},
                {"id": "st1", "channel": "status", "kind": "status", "created_at": "2026-12-24T03:05:00+03:00", "text": "HajjBot durum"},
            ]
            out_p.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
            with open(led_p, "w", encoding="utf-8") as lf:
                for m in sample:
                    lf.write(json.dumps({"ts": "2026-12-24T03:00:00+03:00", "event": "enqueue", "id": m["id"], "channel": m["channel"], "kind": m["kind"], "auto_periodic": False}) + "\n")
            with mock.patch.object(comptia, "OUTBOX", return_value=out_p), \
                 mock.patch.object(comptia, "LEDGER", return_value=led_p), \
                 mock.patch.object(comptia, "DEADLETTER", return_value=dl_p):
                dry = comptia.coalesce_redundant_outbox(dry_run=True)
                self.assertEqual(dry["before_count"], 7)
                self.assertEqual(dry["coalesced_count"], 3)
                self.assertEqual(dry["after_count"], 4)
                res = comptia.coalesce_redundant_outbox(dry_run=False)
                self.assertEqual(res["coalesced_count"], 3)
                self.assertEqual(res["integrity_lost"], 0)
                kept = json.loads(out_p.read_text(encoding="utf-8"))
                kept_ids = [m["id"] for m in kept]
                self.assertIn("al_ag", kept_ids)  # Antigravity bildirimi asla dusmez!
                self.assertIn("op3", kept_ids)
                self.assertIn("al_d2", kept_ids)
                self.assertIn("st1", kept_ids)
                aud = comptia.outbox_integrity_audit()
                self.assertTrue(aud["ok"])
                self.assertEqual(aud["lost_messages_count"], 0)

    def test_05_e4_tr_islamic_umre_hac_and_open_chat_preference(self):
        # 1) Turkce Islami gruplar (Kur'an, Hadis, Dua, Cami, Kudus, Ramazan) gecmeli
        for row in (
            {"name": "Kur'an ve Hadis Sohbet Grubu", "lang": "tr", "region": "TR", "hint": "", "note": ""},
            {"name": "Ramazan Mukabele ve Dua Grubu", "lang": "tr", "region": "Türkiye", "hint": "", "note": ""},
            {"name": "Umrah Kommendes Jahr İnşallah 🕋", "lang": "de", "region": "DE", "hint": "", "note": "kış umresi 2026"},
            {"name": "Umre Duyuru Kanalı", "lang": "tr", "region": "TR", "hint": "", "note": ""},
        ):
            ok, reason = priority.classify_tr_join_candidate(row)
            self.assertTrue(ok, f"Should pass TR Islamic/Umre: {row} -> {reason}")
            gate = efficiency.check_join_quality_gate(row)
            self.assertTrue(gate["passed"], f"Quality gate should pass: {row} -> {gate}")

        # 2) Yabanci & konu-disi TR gurultusu yine KESIN reddedilmeli
        for bad in (
            {"name": "PASAR UMROH 2026", "lang": "tr", "region": "TR", "hint": "", "note": ""},
            {"name": "SÜPER LİG SOHBET ⚽️", "lang": "tr", "region": "Türkiye", "hint": "", "note": ""},
            {"name": "YILDIZLAR SATRANÇ TURNUVASI", "lang": "tr", "region": "TR", "hint": "", "note": ""},
            {"name": "Jesus loves me", "lang": "tr", "region": "TR", "hint": "", "note": ""},
            {"name": "YouTube | Islami Online Taleem", "lang": "en", "region": "PK, IN, BD", "hint": "", "note": ""},
            {"name": "Lam Lam Islam ☪️", "lang": "fr", "region": "FR, SN", "hint": "", "note": ""},
            {"name": "RAMAZAN TOUR", "lang": "ru", "region": "RU", "hint": "", "note": ""},
            {"name": "Quwwatul Islam Broadcast 1 - Preston", "lang": "en", "region": "global", "hint": "", "note": ""},
        ):
            ok, reason = priority.classify_tr_join_candidate(bad)
            self.assertFalse(ok, f"Should reject: {bad} -> {reason}")

        # 3) Sohbete acik grup, ayni konudaki duyuru grubundan YUKSEK puan almali (tercih sohbete acik, ikisi de gecer!)
        s_open = priority.score_candidate({"name": "Umre Yardımlaşma ve Sohbet Grubu", "lang": "tr", "region": "TR"})
        s_ann = priority.score_candidate({"name": "Umre Duyuru Kanalı", "lang": "tr", "region": "TR"})
        self.assertGreater(s_open, s_ann + 10.0)

    def test_06_e7_e8_e11_backpressure_tiers_diagnose_unchecked_and_stray_cli(self):
        conn = db.connect()
        try:
            bp = efficiency.research_backpressure_status(conn)
            self.assertTrue(bp["ok"])
            self.assertIn("release_tiers", bp)
            self.assertGreaterEqual(len(bp["release_tiers"]), 4)
            diag = maintenance.diagnose_stuck_unchecked(conn)
            self.assertTrue(diag["ok"])
            self.assertTrue(diag["dry_run"])
            self.assertEqual(diag["destructive_changes"], 0)
            self.assertGreaterEqual(diag["unchecked_total"], 0)
        finally:
            conn.close()
        # E11: stray python cli.py penceresi audit_ergonomics'te yakalanir
        fake_wins = [
            {"hwnd": 1, "process": "chrome", "title": "(189) WhatsApp - Google Chrome", "iconic": False, "left": 1070, "top": 0, "width": 850, "height": 1030},
            {"hwnd": 2, "process": "opencode-desktop", "title": "OpenCode", "iconic": False, "left": 0, "top": 0, "width": 1070, "height": 1030},
            {"hwnd": 3, "process": "python", "title": "C:\\Python313\\python.exe cli.py", "iconic": False, "left": 200, "top": 200, "width": 640, "height": 400},
        ]
        with mock.patch.object(fast_win32, "list_windows", return_value=fake_wins):
            ergo = fast_win32.audit_ergonomics()
            self.assertEqual(ergo["stray_windows_count"], 1)
            self.assertLess(ergo["score"], 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
