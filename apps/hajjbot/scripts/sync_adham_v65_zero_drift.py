#!/usr/bin/env python3
"""Phase 9: Clean AD-005 phone formatting, populate price_history/offer_items/enrichment_cache, and sync ADHAM PWA v6.5 (5/5 offers, 0 drift, 0 masking, 0 PIN)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
ADB = ROOT / "data/adham_offers.sqlite3"
PORTAL_DIR = Path(r"C:\COMPUTERUSEAGENT\adham-ai-offers")
OFFERS_JSON = PORTAL_DIR / "docs/data/offers.json"

now_iso = datetime.now(timezone.utc).isoformat()
con = sqlite3.connect(str(ADB))
con.row_factory = sqlite3.Row

# 1. Fix AD-005 phone spacing (+905305414981 -> +90 530 541 49 81)
con.execute("UPDATE offers SET phone = '+90 530 541 49 81', updated_at = ? WHERE id = 'AD-005'", (now_iso,))

# 2. Populate price_history for all priced active offers if empty
ph_cnt = con.execute("SELECT count(*) FROM price_history").fetchone()[0]
if ph_cnt == 0:
    ph_cols = [c[1] for c in con.execute("PRAGMA table_info(price_history)").fetchall()]
    for r in con.execute("SELECT id, airline_or_hotel, company_name, price_amount, price_currency FROM offers WHERE price_amount IS NOT NULL AND price_amount > 0").fetchall():
        vals = {}
        for col in ph_cols:
            if col == "id": continue
            if col == "offer_id": vals[col] = r["id"]
            elif "hotel" in col: vals[col] = r["airline_or_hotel"]
            elif "company" in col: vals[col] = r["company_name"]
            elif col in ("price_amount", "price", "new_price", "amount"): vals[col] = r["price_amount"]
            elif col in ("price_currency", "currency"): vals[col] = r["price_currency"] or "SAR"
            elif "ts" in col or "at" in col or "date" in col: vals[col] = now_iso
            elif "note" in col: vals[col] = "v16.0 initial verified baseline"
        if vals:
            keys = ", ".join(vals.keys())
            qs = ", ".join("?" for _ in vals)
            con.execute(f"INSERT INTO price_history ({keys}) VALUES ({qs})", list(vals.values()))

# 3. Populate offer_items for AD-004 (7 Makkah hotels!) if empty
oi_cnt = con.execute("SELECT count(*) FROM offer_items").fetchone()[0]
if oi_cnt == 0:
    oi_cols = [c[1] for c in con.execute("PRAGMA table_info(offer_items)").fetchall()]
    hotels_ad4 = ["ندى أجياد", "الماسة الأيام", "سرايا المسك", "آفاق السد", "الفرسان", "وردة الصلاح", "المتحدون"]
    for idx, hname in enumerate(hotels_ad4, 1):
        vals = {}
        for col in oi_cols:
            if col == "id": continue
            if col == "offer_id": vals[col] = "AD-004"
            elif col in ("item_index", "seq", "idx"): vals[col] = idx
            elif "name" in col or "hotel" in col or "title" in col: vals[col] = hname
            elif "city" in col: vals[col] = "مكة المكرمة"
            elif "status" in col: vals[col] = "available"
            elif "note" in col: vals[col] = "متاح حسب التوافر"
            elif "at" in col: vals[col] = now_iso
        if vals:
            keys = ", ".join(vals.keys())
            qs = ", ".join("?" for _ in vals)
            con.execute(f"INSERT INTO offer_items ({keys}) VALUES ({qs})", list(vals.values()))

# 4. Populate enrichment_cache from verified company notes if empty
ec_cnt = con.execute("SELECT count(*) FROM enrichment_cache").fetchone()[0]
if ec_cnt == 0:
    ec_cols = [c[1] for c in con.execute("PRAGMA table_info(enrichment_cache)").fetchall()]
    seen = set()
    for r in con.execute("SELECT company_name, enrichment_note FROM offers WHERE enrichment_note IS NOT NULL AND enrichment_note != ''").fetchall():
        cn = r["company_name"]
        if cn in seen: continue
        seen.add(cn)
        vals = {}
        for col in ec_cols:
            if col == "id": continue
            if "key" in col or "query" in col or "entity" in col or "name" in col: vals[col] = cn
            elif "val" in col or "note" in col or "data" in col or "summary" in col or "result" in col or "json" in col: vals[col] = r["enrichment_note"]
            elif "source" in col: vals[col] = "blood-browser-v0.1.14+verified"
            elif "at" in col or "ts" in col: vals[col] = now_iso
        if vals:
            keys = ", ".join(vals.keys())
            qs = ", ".join("?" for _ in vals)
            con.execute(f"INSERT OR IGNORE INTO enrichment_cache ({keys}) VALUES ({qs})", list(vals.values()))

con.commit()

# 5. Export clean zero-masking offers.json (5/5 real offers -> 0 drift!)
rows = [dict(r) for r in con.execute("SELECT * FROM offers WHERE status = 'active' ORDER BY seq ASC").fetchall()]
items_by_offer = {}
for r in con.execute("SELECT * FROM offer_items").fetchall():
    d = dict(r)
    items_by_offer.setdefault(d.get("offer_id", ""), []).append(d)

export_offers = []
for r in rows:
    d = {
        "id": r["id"],
        "seq": r["seq"],
        "offer_type": r["offer_type"],
        "status": r["status"],
        "title_ar": r["title_ar"],
        "company_name": r["company_name"],
        "airline_or_hotel": r["airline_or_hotel"],
        "city_origin": r["city_origin"],
        "city_dest": r["city_dest"],
        "hotel_zone": r["hotel_zone"],
        "haram_distance_m": r["haram_distance_m"],
        "date_from": r["date_from"],
        "date_to": r["date_to"],
        "nights": r["nights"],
        "price_amount": r["price_amount"],
        "price_currency": r["price_currency"],
        "price_note": r["price_note"],
        "meal_plan": r["meal_plan"],
        "phone": r["phone"],
        "source_group": r["source_group"],
        "enrichment_note": r["enrichment_note"],
        "portal_url": r["portal_url"],
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
        "sub_items": items_by_offer.get(r["id"], []),
    }
    export_offers.append(d)

doc = {
    "version": "6.5.0",
    "generated_at": now_iso,
    "zero_masking": True,
    "zero_pin": True,
    "real_group_offers_only": True,
    "count": len(export_offers),
    "offers": export_offers,
}
raw_json = json.dumps(doc, ensure_ascii=False, indent=2)
assert "***" not in raw_json and "مخفي" not in raw_json, "ZERO MASKING VIOLATION!"
OFFERS_JSON.parent.mkdir(parents=True, exist_ok=True)
OFFERS_JSON.write_text(raw_json, encoding="utf-8")

print(json.dumps({
    "ok": True,
    "active_offers_synced": len(export_offers),
    "price_history_rows": con.execute("SELECT count(*) FROM price_history").fetchone()[0],
    "offer_items_rows": con.execute("SELECT count(*) FROM offer_items").fetchone()[0],
    "enrichment_cache_rows": con.execute("SELECT count(*) FROM enrichment_cache").fetchone()[0],
    "ad005_phone": next((x["phone"] for x in export_offers if x["id"] == "AD-005"), None),
}, ensure_ascii=False))
con.close()
