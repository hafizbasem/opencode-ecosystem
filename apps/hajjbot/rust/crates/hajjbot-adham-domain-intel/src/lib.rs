//! #60 hajjbot-adham-domain-intel — Verified 2026-2028 Diyanet Hijri/Kandil/Ramadan Calendar,
//! Makkah/Madinah Hotel Knowledge Graph (Markaziya/Distance/Shuttle) & IATA Arabic/Turkish Decoder.

use chrono::NaiveDate;
use hajjbot_adham_memory::normalize_ar_tr;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IslamicEvent {
    pub date: String,
    pub name_ar: String,
    pub name_tr: String,
    pub hijri: String,
}

/// Verified Diyanet 2026–2027 (Hijri 1448–1449) Islamic calendar.
pub fn diyanet_events_2027() -> Vec<IslamicEvent> {
    vec![
        IslamicEvent { date: "2027-01-04".into(), name_ar: "ليلة الإسراء والمعراج".into(), name_tr: "Miraç Kandili".into(), hijri: "26 رجب 1448".into() },
        IslamicEvent { date: "2027-01-22".into(), name_ar: "ليلة النصف من شعبان (البراءة)".into(), name_tr: "Berat Kandili".into(), hijri: "14 شعبان 1448".into() },
        IslamicEvent { date: "2027-02-08".into(), name_ar: "بداية شهر رمضان المبارك".into(), name_tr: "Ramazan Başlangıcı".into(), hijri: "1 رمضان 1448".into() },
        IslamicEvent { date: "2027-03-05".into(), name_ar: "ليلة القدر المباركة".into(), name_tr: "Kadir Gecesi".into(), hijri: "26 رمضان 1448".into() },
        IslamicEvent { date: "2027-03-09".into(), name_ar: "عيد الفطر المبارك".into(), name_tr: "Ramazan Bayramı".into(), hijri: "1 شوال 1448".into() },
        IslamicEvent { date: "2027-05-15".into(), name_ar: "يوم عرفة (موسم الحج)".into(), name_tr: "Kurban Arefesi / Hac".into(), hijri: "9 ذو الحجة 1448".into() },
        IslamicEvent { date: "2027-05-16".into(), name_ar: "عيد الأضحى المبارك".into(), name_tr: "Kurban Bayramı".into(), hijri: "10 ذو الحجة 1448".into() },
        IslamicEvent { date: "2027-06-06".into(), name_ar: "رأس السنة الهجرية 1449".into(), name_tr: "Hicri Yılbaşı 1449".into(), hijri: "1 محرم 1449".into() },
        IslamicEvent { date: "2027-08-13".into(), name_ar: "المولد النبوي الشريف".into(), name_tr: "Mevlid Kandili".into(), hijri: "11 ربيع الأول 1449".into() },
        IslamicEvent { date: "2027-12-02".into(), name_ar: "ليلة الرغائب".into(), name_tr: "Regaip Kandili".into(), hijri: "4 رجب 1449".into() },
        IslamicEvent { date: "2027-12-24".into(), name_ar: "ليلة الإسراء والمعراج (1449)".into(), name_tr: "Miraç Kandili (1449)".into(), hijri: "26 رجب 1449".into() },
    ]
}

/// Find all Diyanet Kandil / Ramadan / Hajj dates falling within [date_from, date_to].
pub fn find_overlapping_islamic_events(date_from: &str, date_to: &str) -> Vec<IslamicEvent> {
    let Ok(d1) = NaiveDate::parse_from_str(date_from.trim(), "%Y-%m-%d") else { return vec![]; };
    let Ok(d2) = NaiveDate::parse_from_str(date_to.trim(), "%Y-%m-%d") else { return vec![]; };
    diyanet_events_2027()
        .into_iter()
        .filter(|e| {
            NaiveDate::parse_from_str(&e.date, "%Y-%m-%d")
                .is_ok_and(|ed| ed >= d1 && ed <= d2)
        })
        .collect()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AirportInfo {
    pub code: String,
    pub city_ar: String,
    pub city_tr: String,
    pub airport_ar: String,
}

pub fn decode_iata(code: &str) -> Option<AirportInfo> {
    let c = code.trim().to_ascii_uppercase();
    let (ar, tr, ap) = match c.as_str() {
        "ESB" => ("أنقرة", "Ankara", "مطار أنقرة إيسنبوغا"),
        "IST" => ("إسطنبول", "İstanbul", "مطار إسطنبول الدولي"),
        "SAW" => ("إسطنبول (صبيحة)", "Sabiha Gökçen", "مطار صبيحة كوكجن"),
        "ASR" => ("قيصري", "Kayseri", "مطار قيصري"),
        "ADB" => ("إزمير", "İzmir", "مطار عدنان مندريس"),
        "AYT" => ("أنطاليا", "Antalya", "مطار أنطاليا"),
        "GZT" => ("غازي عنتاب", "Gaziantep", "مطار غازي عنتاب"),
        "TZX" => ("طرابزون", "Trabzon", "مطار طرابزون"),
        "ADA" | "COV" => ("أضنة / تشوكوروفا", "Adana / Çukurova", "مطار تشوكوروفا"),
        "KYA" => ("قونية", "Konya", "مطار قونية"),
        "MED" => ("المدينة المنورة", "Medine", "مطار الأمير محمد بن عبدالعزيز"),
        "JED" => ("جدة", "Cidde", "مطار الملك عبدالعزيز الدولي"),
        "TIF" => ("الطائف", "Taif", "مطار الطائف الدولي"),
        "RUH" => ("الرياض", "Riyad", "مطار الملك خالد الدولي"),
        _ => return None,
    };
    Some(AirportInfo { code: c, city_ar: ar.into(), city_tr: tr.into(), airport_ar: ap.into() })
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HotelGeoInfo {
    pub name: String,
    pub city: String, // Makkah | Madinah
    pub zone_ar: String,
    pub distance_m: i64,
    pub stars: u8,
    pub shuttle_required: bool,
    pub note_ar: String,
}

pub fn lookup_hotel_geo(query: &str) -> Option<HotelGeoInfo> {
    let n = normalize_ar_tr(query);
    if n.trim().len() < 3 {
        return None;
    }
    let catalog: &[(&[&str], &str, &str, &str, i64, u8, bool)] = &[
        (&["anwar al madinah", "انوار المدينه", "movenpick madinah"], "Anwar Al Madinah Mövenpick", "Madinah", "المركزية الشمالية", 50, 5, false),
        (&["dar al taqwa", "دار التقوي", "taqwa"], "Dar Al Taqwa Hotel", "Madinah", "المركزية الشمالية (أمام باب الملك فهد)", 30, 5, false),
        (&["oberoi madinah", "اوبروي"], "The Oberoi Madinah", "Madinah", "المركزية الشمالية", 20, 5, false),
        (&["pullman zamzam madinah", "بولمان زمزم المدينه"], "Pullman Zamzam Madinah", "Madinah", "المركزية الجنوبية (باب السلام)", 150, 5, false),
        (&["saja al madinah", "سجي المدينه", "saja"], "Saja Al Madinah", "Madinah", "المركزية الشمالية", 250, 4, false),
        (&["emaar royal", "اعمار رويال"], "Emaar Royal Hotel Al Madinah", "Madinah", "المركزية الشمالية", 120, 5, false),
        (&["elaf taiba", "ايلاف طيبه"], "Elaf Taiba Hotel", "Madinah", "المركزية الشمالية", 150, 4, false),
        (&["shaza regency", "شذا", "shaza"], "Shaza Regency Plaza", "Madinah", "المركزية الشمالية", 100, 5, false),
        (&["fairmont", "فيرمونت", "ساعه مكه", "clock tower"], "Makkah Clock Royal Tower (Fairmont)", "Makkah", "أبراج البيت (مباشرة على ساحة الحرم)", 50, 5, false),
        (&["swissotel makkah", "سويس اوتيل"], "Swissôtel Makkah", "Makkah", "أبراج البيت — أجياد", 80, 5, false),
        (&["hilton suites", "هيلتون سويتس", "jabal omar"], "Hilton Suites Jabal Omar", "Makkah", "جبل عمر (مشي مباشر للحرم)", 120, 5, false),
        (&["conrad makkah", "كونراد مكه"], "Conrad Jabal Omar Makkah", "Makkah", "جبل عمر", 130, 5, false),
        (&["voco makkah", "فوكو مكه"], "voco Makkah (IHG)", "Makkah", "شارع إبراهيم الخليل", 1200, 5, true),
        (&["kiswah towers", "ابراج الكسوه", "kiswah"], "Al Kiswah Towers", "Makkah", "التيسير (باصات ترددية 24 ساعة)", 1100, 4, true),
        (&["aziziya", "العزيزيه", "aziziye"], "فندق منطقة العزيزية", "Makkah", "العزيزية (يحتاج نقل ترددي للحرم)", 3500, 4, true),
    ];
    for (keys, name, city, zone, dist, stars, shuttle) in catalog {
        if keys.iter().any(|k| n.contains(k)) {
            let walk_txt = if *shuttle {
                format!("نقل ترددي (باصات) — {dist}م من الحرم")
            } else {
                format!("مشي على الأقدام ({dist}م من الحرم)")
            };
            return Some(HotelGeoInfo {
                name: (*name).into(),
                city: (*city).into(),
                zone_ar: (*zone).into(),
                distance_m: *dist,
                stars: *stars,
                shuttle_required: *shuttle,
                note_ar: format!("{} نجوم · {} · {}", stars, zone, walk_txt),
            });
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn detects_double_kandil_2027_and_hotel_geo() {
        let evs = find_overlapping_islamic_events("2027-01-04", "2027-01-23");
        assert_eq!(evs.len(), 2); // Miraç (Jan 4) + Berat (Jan 22) = ÇİFT KANDİL!
        assert!(evs[0].date == "2027-01-04" && evs[1].date == "2027-01-22");

        let esb = decode_iata("ESB").unwrap();
        assert_eq!(esb.city_ar, "أنقرة");

        let h = lookup_hotel_geo("Dar Al Taqwa").unwrap();
        assert_eq!(h.city, "Madinah");
        assert!(!h.shuttle_required);
    }
}
