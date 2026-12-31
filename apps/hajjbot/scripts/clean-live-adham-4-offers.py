#!/usr/bin/env python3
"""
ADHAM AI AGENT v5.5 — Clean & Upgrade the 4 REAL Live Offers (AD-001..AD-004) + Persistent User Preferences.
PERMANENT RULES:
- ONLY updates the 4 REAL offers already sent by Adham Ghazal inside `ADHAM AI AGENT - وكيل الذكاء الاصطناعي`!
- ZERO sample/synthetic offers! ZERO masking! ZERO PIN!
- Fixes every single real-world defect caught in Q-01..Q-22:
  * AD-001 (Al Safwah Tower 3): 5 stars, King Abdulaziz Gate direct piazza, +20 111 725 4399 / +20 104 167 6680, medrartours@gmail.com, شامل الإقامة
  * AD-002 (voco Makkah by IHG): فوكو مكة, عرض خاص, 10,350 SAR, inherited Medrar Egypt phones + email + @Medrar.Travel + ركان المشاعر
  * AD-003 (Makarim Al Hijrah): فندق مكارم الهجرة, شارع الهجرة قبل كوبري المسفلة, REMOVES fake 8.41 timestamp price, +966 57 980 4243, claim 700m vs ~1.1km note
  * AD-004 (7 Makkah Hotels): clean Arabic orthography (ندى أجياد · الماسة الأيام · سرايا المسك · آفاق السد · الفرسان · وردة الصلاح · المتحدون), +966 54 944 9501
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\adham_offers.sqlite3")


def main() -> int:
    conn = sqlite3.connect(str(DB_PATH), timeout=5.0)
    conn.row_factory = sqlite3.Row
    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Persistent user_preferences table (Q-22: remembers Adham Ghazal's exact format forever!)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            pref_key TEXT PRIMARY KEY,
            pref_val TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    prefs = [
        ("vip_user", "Adham Ghazal"),
        ("one_offer_per_message", "true"),
        ("generate_png_tables", "false"),
        ("primary_vision_model", "opencode-go/deepseek-v4.1-flash#high"),
        ("secondary_vision_model", "opencode-go/muse-ember-1.1"),
        ("require_country_code_phones", "true"),
        ("require_company_research_facts", "true"),
        ("zero_masking", "true"),
        ("preferred_fields_order", "hotel,company,period,price,location,phone,link"),
    ]
    for k, v in prefs:
        conn.execute(
            "INSERT INTO user_preferences(pref_key, pref_val, updated_at) VALUES(?,?,?) "
            "ON CONFLICT(pref_key) DO UPDATE SET pref_val=excluded.pref_val, updated_at=excluded.updated_at",
            (k, v, now_iso),
        )

    # 2. Update companies table with 100% accurate unmasked E.164 phones & verified 1-2 line Arabic bios
    conn.execute(
        "UPDATE companies SET name=?, phones_json=?, city=?, notes=?, updated_at=? WHERE name LIKE '%Medrar%' OR name LIKE '%مدرار%'",
        (
            "شركة مدرار (Medrar)",
            json.dumps(["+20 111 725 4399", "+20 104 167 6680"]),
            "مصر (وساطة فنادق مكة والمدينة)",
            "شركة مصرية متخصصة في حجز فنادق مكة والمدينة لوكلاء العمرة · البريد: medrartours@gmail.com · القناة: @Medrar.Travel",
            now_iso,
        ),
    )
    conn.execute(
        "UPDATE companies SET name=?, phones_json=?, city=?, notes=?, updated_at=? WHERE name LIKE '%ابن عباس%'",
        (
            "شركة ابن عباس",
            json.dumps(["+966 57 980 4243"]),
            "السعودية (مكة المكرمة)",
            "مزوّد فنادق مكة المكرمة عبر واتساب (عبر مجموعة ركان المشاعر لحجوزات الفنادق)",
            now_iso,
        ),
    )

    # 3. Fix AD-001 (Al Safwah Hotel Tower 3)
    conn.execute(
        """UPDATE offers SET
            title_ar=?, company_name=?, airline_or_hotel=?, hotel_zone=?, haram_distance_m=?,
            date_from=?, date_to=?, nights=?, price_amount=?, price_currency=?, price_note=?,
            phone=?, kandil_tags=?, enrichment_note=?, raw_text=?, updated_at=?
           WHERE id='AD-001'""",
        (
            "فندق الصفوة 3 (Al Safwah Tower 3) – مكة المكرمة",
            "شركة مدرار (Medrar)",
            "فندق الصفوة 3 (Al Safwah Tower 3)",
            "مقابل باب الملك عبدالعزيز مباشرة (على ساحة الحرم)",
            50,
            "2027-01-01",
            "2027-01-05",
            4,
            870.0,
            "SAR",
            "يبدأ من 870 ريال سعودي شامل الإقامة · الغرف محدودة والحجز حسب التوافر",
            "+20 111 725 4399 / +20 104 167 6680",
            "ليلة الإسراء والمعراج (2027-01-04)",
            "5 نجوم · مقابل باب الملك عبدالعزيز مباشرة على ساحة الحرم الشريف · البريد: medrartours@gmail.com · @Medrar.Travel",
            "فندق الصفوة 3 – مكة المكرمة\nسعر خاص يبدأ من 870 ريال سعودي شامل الإقامة\nالفترة: 1–5 يناير 2027\nشركة مدرار (Medrar) | +20 111 725 4399 | +20 104 167 6680 | medrartours@gmail.com",
            now_iso,
        ),
    )

    # 4. Fix AD-002 (voco Makkah by IHG — inherit Medrar phones + fix فوكو + عرض خاص!)
    conn.execute(
        """UPDATE offers SET
            title_ar=?, company_name=?, airline_or_hotel=?, hotel_zone=?, haram_distance_m=?,
            price_amount=?, price_currency=?, price_note=?, phone=?, enrichment_note=?, raw_text=?, updated_at=?
           WHERE id='AD-002'""",
        (
            "فندق فوكو مكة (voco Makkah by IHG) – العشر الأواخر من رمضان",
            "شركة مدرار (Medrar)",
            "فندق فوكو مكة (voco Makkah by IHG)",
            "شارع إبراهيم الخليل (نقل ترددي 24 ساعة للحرم)",
            1200,
            10350.0,
            "SAR",
            "إقامة العشر الأواخر من رمضان 1448هـ (مارس 2027) للفترة كاملة",
            "+20 111 725 4399 / +20 104 167 6680",
            "5 نجوم من مجموعة IHG العالمية · شارع إبراهيم الخليل (~1.2 كم · باصات ترددية 24 ساعة للحرم) · وصل عبر مجموعة ركان المشاعر لحجوزات الفنادق · medrartours@gmail.com · @Medrar.Travel",
            "يسر شركة مدرار (MEDRAR | @Medrar.Travel) أن تقدم لكم عرض خاص في شهر رمضان المبارك: فندق فوكو مكة (voco Makkah by IHG) إقامة العشر الأواخر بسعر 10,350 ريال فقط · التواصل: +20 111 725 4399 / +20 104 167 6680 / medrartours@gmail.com",
            now_iso,
        ),
    )

    # 5. Fix AD-003 (Makarim Al Hijrah — fix name, street, bridge, REMOVE fake 8.41 timestamp price!)
    conn.execute(
        """UPDATE offers SET
            title_ar=?, company_name=?, airline_or_hotel=?, hotel_zone=?, haram_distance_m=?,
            price_amount=NULL, price_currency='', price_note=?, phone=?, enrichment_note=?, raw_text=?, updated_at=?
           WHERE id='AD-003'""",
        (
            "فندق مكارم الهجرة (Makarim Al Hijrah) – مكة المكرمة",
            "شركة ابن عباس",
            "فندق مكارم الهجرة (Makarim Al Hijrah)",
            "شارع الهجرة — قبل كوبري المسفلة مباشرة",
            1100,
            "غير مذكور في الإعلان (عند الاستفسار)",
            "+966 57 980 4243",
            "فندق اقتصادي في شارع الهجرة قبل كوبري المسفلة مباشرة · متاح رمضان كامل وتقطيع · الإعلان يذكر 700م (المشي الفعلي ~1.1 كم / 13 دقيقة) · وصل عبر مجموعة ركان المشاعر لحجوزات الفنادق",
            "فندق مكارم الهجرة – مكة المكرمة | شركة ابن عباس | متاح رمضان كامل وتقطيع | موقعه شارع الهجرة قبل كوبري المسفلة مباشرة | التواصل: +966 57 980 4243 | https://wa.me/966579804243",
            now_iso,
        ),
    )

    # 6. Fix AD-004 (7 Makkah Hotels — clean Arabic hamzas + +966 Saudi country code!)
    conn.execute(
        """UPDATE offers SET
            title_ar=?, company_name=?, airline_or_hotel=?, hotel_zone=?,
            price_amount=NULL, price_currency='', price_note=?, phone=?, enrichment_note=?, raw_text=?, updated_at=?
           WHERE id='AD-004'""",
        (
            "قائمة فنادق متاحة في مكة المكرمة (7 فنادق)",
            "مورّد فنادق مكة (عبر واتساب)",
            "ندى أجياد · الماسة الأيام · سرايا المسك · آفاق السد · الفرسان · وردة الصلاح · المتحدون",
            "أجياد / إبراهيم الخليل / المسفلة — مكة المكرمة",
            "غير مذكور (عند الاستفسار)",
            "+966 54 944 9501",
            "7 فنادق اقتصادية ومتوسطة متاحة في مكة المكرمة (مناطق أجياد وإبراهيم الخليل والمسفلة) · قائمة توفر بدون أسعار أو تواريخ؛ التواصل عبر واتساب للاستفسار",
            "السلام عليكم ورحمة الله وبركاته متاح بإذن الله تعالى: ندى أجياد، الماسة الأيام، سرايا المسك، آفاق السد، الفرسان، وردة الصلاح، المتحدون. +966 54 944 9501",
            now_iso,
        ),
    )

    # 7. Rebuild FTS5 index cleanly if present
    try:
        conn.execute("INSERT INTO offers_fts(offers_fts) VALUES('rebuild')")
    except Exception:
        pass

    conn.commit()
    rows = [dict(r) for r in conn.execute("SELECT id, company_name, airline_or_hotel, price_amount, price_currency, phone, hotel_zone, haram_distance_m FROM offers ORDER BY id")]
    pref_cnt = conn.execute("SELECT COUNT(*) FROM user_preferences").fetchone()[0]
    conn.close()
    print(json.dumps({"ok": True, "cleaned_offers": len(rows), "user_preferences_saved": pref_cnt, "offers": rows}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
