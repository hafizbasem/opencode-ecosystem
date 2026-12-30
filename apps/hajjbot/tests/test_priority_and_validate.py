# -*- coding: utf-8 -*-
"""Kuyruk onceliklendirme (priority.py), HTTP dogrulama retry/alarm (validate.py) ve on-dedupe (ingest.py) testleri."""

import io
import unittest
import urllib.error
from datetime import timedelta
from unittest import mock

from tests._helpers import IsolatedHajjBotTest


class _FakeResp:
    def __init__(self, html: str, status: int = 200):
        self._data = html.encode("utf-8")
        self.status = status

    def read(self, n=-1):
        return self._data[:n] if n > 0 else self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestPriorityAndValidate(IsolatedHajjBotTest):
    def test_priority_scoring_freshness_relevance_and_diversity(self):
        from hajjbot import config, core

        now = config.now()
        old_ts = (now - timedelta(days=30)).isoformat(timespec="seconds")
        fresh_ts = (now - timedelta(hours=2)).isoformat(timespec="seconds")

        # 5 adet taze TR grubu + 1 taze AR + 1 alakasiz eski grup
        for i in range(5):
            self.add_group(
                f"TrFreshCode0000000000{i}",
                name=f"Hac Umre Turkiye {i}",
                lang="tr",
                found_at=fresh_ts,
            )
        self.add_group(
            "ArFreshCode00000000001",
            name="حملة حج وعمرة 2027",
            lang="ar",
            found_at=fresh_ts,
        )
        self.add_group(
            "PromoOldCode0000000001",
            name="Crypto Signals Channel",
            lang="en",
            found_at=old_ts,
        )

        # Ilk 4 adayda TR 3 ile sinirlanip AR one gelmeli (diversity cap = 3)
        cands = core.next_candidates(self.conn, limit=4, include_score=True)
        self.assertEqual(len(cands), 4)
        langs = [c["lang"] for c in cands]
        self.assertLessEqual(langs.count("tr"), 3)
        self.assertIn("ar", langs)
        self.assertNotIn("PromoOldCode0000000001", [c["code"] for c in cands])
        self.assertIn("priority_score", cands[0])

    def test_validate_transient_429_does_not_freeze_and_triggers_alarm(self):
        from hajjbot import db, validate

        codes = [f"ValCode00000000000000{i}" for i in range(6)]
        for c in codes:
            self.add_group(c, status="unchecked", name="")

        def fake_urlopen(req, timeout=12):
            url = req.full_url
            if url.endswith(codes[0]):
                return _FakeResp(
                    '<meta property="og:title" content="Umre 2027 Rehber Grubu" />'
                )
            if url.endswith(codes[1]):
                raise urllib.error.HTTPError(
                    url, 404, "Not Found", {}, io.BytesIO(b"")
                )
            # Diger 4 kod HTTP 429 gecici hata versin
            raise urllib.error.HTTPError(
                url, 429, "Too Many Requests", {"Retry-After": "120"}, io.BytesIO(b"")
            )

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = validate.validate_and_apply(self.conn, all_unchecked=True, quiet=True)

        self.assertEqual(res["valid"], 1)
        self.assertEqual(res["promoted"], 1)
        self.assertEqual(res["invalid"], 1)
        self.assertEqual(res["transient"], 4)
        self.assertEqual(res["rate_429"], 4)
        self.assertTrue(res["alarm"]["active"])

        # Gecerli kod pending_check olmali
        r0 = self.conn.execute(
            "SELECT status, name, validated_at FROM groups WHERE code=?", (codes[0],)
        ).fetchone()
        self.assertEqual(r0["status"], "pending_check")
        self.assertEqual(r0["name"], "Umre 2027 Rehber Grubu")
        self.assertTrue(r0["validated_at"])

        # 404 kalici invalid -> validated_at dolu olmali
        r1 = self.conn.execute(
            "SELECT status, validated_at FROM groups WHERE code=?", (codes[1],)
        ).fetchone()
        self.assertEqual(r1["status"], "unchecked")
        self.assertTrue(r1["validated_at"])

        # 429 gecici hata -> validated_at NULL KALMALI (kalici donma YOK!) + retry backoff kayitli
        r2 = self.conn.execute(
            "SELECT status, validated_at, validation_note FROM groups WHERE code=?",
            (codes[2],),
        ).fetchone()
        self.assertEqual(r2["status"], "unchecked")
        self.assertIsNone(r2["validated_at"])
        self.assertIn("transient", r2["validation_note"])

        retry_state = db.get_state(self.conn, "validate_retry_state", {})
        self.assertIn(codes[2], retry_state)
        self.assertEqual(retry_state[codes[2]]["attempts"], 1)

        # Hemen ardindan --all cagirilirsa backoff'taki kodlar atlanmali (0 kod)
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res2 = validate.validate_and_apply(
                self.conn, all_unchecked=True, quiet=True
            )
        self.assertEqual(res2["total"], 0)
        self.assertEqual(res2["skipped_backoff"], 4)

    def test_pre_dedupe_and_research_yield_tracking(self):
        from hajjbot import db, ingest

        self.add_group("KnownCode0000000000001", status="pending_check")
        chk = ingest.check_known_codes(
            self.conn,
            ["KnownCode0000000000001", "BrandNewCode0000000002", "too_short"],
        )
        self.assertEqual(chk["known_count"], 1)
        self.assertEqual(chk["new_count"], 1)
        self.assertEqual(chk["invalid"], ["too_short"])
        self.assertEqual(chk["dupe_rate"], 0.5)

        # Outbox dosyasi ice alma (5 bilinen + 1 yeni -> high_dupe_rate olayi + yield)
        for i in range(5):
            self.add_group(f"DupePackCode000000000{i}", status="pending_check")
        out_f = self.tmpdir / "inbox" / "outbox" / "research-social-radar__99.txt"
        codes_csv = ",".join(
            [f"DupePackCode000000000{i}" for i in range(5)] + ["FreshRadarCode00000001"]
        )
        out_f.write_text(
            f"tr|social|TR|umre|20261221-180000|{codes_csv}\n", encoding="utf-8"
        )
        r = ingest.ingest_file(self.conn, str(out_f), do_validate=False, quiet=True)
        self.assertEqual(r["added"], 1)
        self.assertEqual(r["dupes"], 5)

        # ingest_file outbox dosya adindan otomatik pack yield kaydetmis olmali
        ymap = db.get_state(self.conn, "research_yield", {})
        self.assertIn("social-radar", ymap)
        self.assertGreaterEqual(ymap["social-radar"]["dupe_rate"], 0.8)


if __name__ == "__main__":
    unittest.main()
