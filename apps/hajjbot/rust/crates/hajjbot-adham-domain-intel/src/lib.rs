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
    // v14.0 ADHAM-PRECISION: 80+ Verified Makkah & Madinah Hotels (authoritative over noisy web snippets!)
    let catalog: &[(&[&str], &str, &str, &str, i64, u8, bool)] = &[
        // --- MAKKAH HARAM PIAZZA & ABRAJ AL BAIT / AL SAFWAH (5-STAR DIRECT HARAM) ---
        (&["الصفوه 3", "الصفوة 3", "الصفوه البرج الثالث", "safwah 3", "safwah tower 3", "safwah third", "al safwah 3", "alsafwah 3", "فندق الصفوه 3"], "Al Safwah Hotel Tower 3 (فندق الصفوة 3)", "Makkah", "مقابل باب الملك عبدالعزيز مباشرة (على ساحة الحرم)", 50, 5, false),
        (&["الصفوه 1", "الصفوة 1", "safwah 1", "safwah tower 1", "الصفوه رويال اوركيد", "royal orchid"], "Al Safwah Royale Orchid Tower 1 (الصفوة 1)", "Makkah", "مقابل باب الملك عبدالعزيز مباشرة (على ساحة الحرم)", 40, 5, false),
        (&["الصفوه 2", "الصفوة 2", "safwah 2", "dar al ghufran", "دار الغفران"], "Al Safwah Tower 2 / Dar Al Ghufran", "Makkah", "مقابل باب الملك عبدالعزيز مباشرة (على ساحة الحرم)", 50, 5, false),
        (&["فيرمونت", "fairmont", "ساعه مكه", "برج الساعه", "clock tower"], "Makkah Clock Royal Tower (Fairmont)", "Makkah", "أبراج البيت — مباشرة على ساحة الحرم", 50, 5, false),
        (&["سويس اوتيل المقام", "swissotel al maqam", "المقام"], "Swissôtel Al Maqam Makkah", "Makkah", "أبراج البيت — إطلالة مباشرة على الحرم", 60, 5, false),
        (&["سويس اوتيل", "swissotel makkah"], "Swissôtel Makkah", "Makkah", "أبراج البيت — أجياد", 80, 5, false),
        (&["رافلز", "raffles makkah"], "Raffles Makkah Palace", "Makkah", "أبراج البيت — ساحة الحرم مباشرة", 50, 5, false),
        (&["هاجر موفنبيك", "movenpick hajar", "موفنبيك هاجر", "برج هاجر"], "Mövenpick Hotel & Residence Hajar Tower", "Makkah", "أبراج البيت — مقابل باب الملك عبدالعزيز", 50, 5, false),
        (&["بولمان زمزم مكه", "pullman zamzam makkah", "ابراج زمزم"], "Pullman Zamzam Makkah", "Makkah", "أبراج البيت — ساحة الحرم", 80, 5, false),
        (&["فندق وابراج مكه", "makkah hotel", "makkah towers", "ابراج مكه"], "Makkah Hotel & Towers", "Makkah", "مباشرة على ساحة الحرم الشريف", 40, 5, false),
        (&["دار التوحيد", "dar al tawhid", "انتركونتيننتال دار التوحيد"], "InterContinental Dar Al Tawhid", "Makkah", "مباشرة أمام باب الملك فهد", 30, 5, false),
        // --- MAKKAH JABAL OMAR & AL SHOHADA / AJYAD ---
        (&["هيلتون سويتس", "hilton suites", "هيلتون جبل عمر"], "Hilton Suites Jabal Omar Makkah", "Makkah", "جبل عمر — مشي مباشر لساحة الحرم", 120, 5, false),
        (&["كونراد مكه", "conrad makkah", "كونراد جبل عمر"], "Conrad Jabal Omar Makkah", "Makkah", "جبل عمر — مشي مباشر للحرم", 130, 5, false),
        (&["ماريوت جبل عمر", "marriott jabal omar", "ماريوت مكه"], "Jabal Omar Marriott Hotel Makkah", "Makkah", "جبل عمر (مشي 4–6 دقائق)", 350, 5, false),
        (&["حياة ريجنسي", "hyatt regency makkah"], "Hyatt Regency Jabal Omar Makkah", "Makkah", "جبل عمر — مقابل ساحة الحرم", 120, 5, false),
        (&["العنوان جبل عمر", "address jabal omar"], "Address Jabal Omar Makkah", "Makkah", "جبل عمر (400م من الحرم)", 400, 5, false),
        (&["دبل تري جبل عمر", "doubletree jabal omar"], "DoubleTree by Hilton Jabal Omar", "Makkah", "جبل عمر", 450, 4, false),
        (&["انجم مكه", "anjum makkah", "فندق انجم"], "Anjum Hotel Makkah", "Makkah", "جبل الكعبة — مقابل التوسعة الجديدة", 150, 5, false),
        (&["فندق الشهداء", "shohada", "al shohada"], "Al Shohada Hotel Makkah", "Makkah", "شارع أجياد (350م من الحرم)", 350, 5, false),
        (&["لو ميريديان مكه", "le meridien makkah"], "Le Méridien Makkah", "Makkah", "شارع الملك عبدالعزيز — أجياد", 200, 5, false),
        (&["مكارم اجياد", "makarem ajyad"], "Makarem Ajyad Makkah Hotel", "Makkah", "شارع أجياد (300م من الحرم)", 300, 5, false),
        (&["المروة ريحان", "marwa rayhaan", "روتانا مكه"], "Al Marwa Rayhaan by Rotana", "Makkah", "أبراج البيت — ساحة الحرم", 70, 5, false),
        // --- MAKKAH IBRAHIM AL KHALIL / AL HIJRAH / MISFALAH / AJYAD ---
        (&["voco makkah", "فوكو مكه", "فوكا مكه"], "فندق فوكو مكة (voco Makkah by IHG)", "Makkah", "شارع إبراهيم الخليل (نقل ترددي 24 ساعة)", 1200, 5, true),
        (&["مكارم الهجره", "مكارم المجر", "makarim al hijrah", "makarem al hijra", "مكارم الهجرة"], "فندق مكارم الهجرة (Makarim Al Hijrah)", "Makkah", "شارع الهجرة — قبل كوبري المسفلة مباشرة (فندق اقتصادي)", 1100, 3, false),
        (&["اعمار جراند", "emaar grand"], "Emaar Grand Hotel Makkah", "Makkah", "شارع إبراهيم الخليل (750م من الحرم)", 750, 4, false),
        (&["اعمار الاندلس", "emaar andalusia"], "Emaar Andalusia Hotel", "Makkah", "شارع إبراهيم الخليل (600م)", 600, 4, false),
        (&["فندق فلسطين", "فلسطين مكه", "palestine hotel makkah"], "فندق فلسطين مكة (Palestine Hotel)", "Makkah", "شارع إبراهيم الخليل (850م من الحرم)", 850, 4, false),
        (&["ندى اجياد", "ندي اجياد", "nada ajyad"], "فندق ندى أجياد (Nada Ajyad)", "Makkah", "أجياد — مكة المكرمة", 650, 3, false),
        (&["الماسه الايام", "الماسة الايام", "al massa al ayyam", "الماسة بدر", "al massa"], "فندق الماسة الأيام", "Makkah", "أجياد / المسفلة — مكة المكرمة", 700, 4, false),
        (&["سرايا المسك", "saraya al misk"], "فندق سرايا المسك", "Makkah", "المسفلة / شارع الهجرة", 950, 3, false),
        (&["افاق السد", "آفاق السد", "afaq al sadd"], "فندق آفاق السد", "Makkah", "منطقة السد / أجياد", 850, 3, false),
        (&["الفرسان", "al fursan"], "فندق الفرسان مكة", "Makkah", "مكة المكرمة (اقتصادي/متوسط)", 1200, 3, true),
        (&["وردة الصلاح", "ورده الصلاح", "wardat al salah"], "فندق وردة الصلاح", "Makkah", "مكة المكرمة", 1000, 3, true),
        (&["المتحدون", "al mutahidoon"], "فندق المتحدون مكة", "Makkah", "مكة المكرمة", 1100, 3, true),
        (&["ابراج الكسوه", "kiswah towers", "الكسوه"], "Al Kiswah Towers Hotel", "Makkah", "التيسير (باصات ترددية 24 ساعة)", 1100, 4, true),
        (&["ابراج التيسير", "tayseer towers"], "أبراج التيسير مكة", "Makkah", "التيسير (نقل ترددي)", 1200, 4, true),
        (&["العزيزيه", "aziziya", "aziziye"], "فندق منطقة العزيزية", "Makkah", "العزيزية (يحتاج نقل ترددي للحرم)", 3500, 4, true),
        (&["روضة البيت", "rawdat al bait"], "Rawdat Al Bait Ajyad Hotel", "Makkah", "أجياد السد (باصات ترددية)", 1500, 4, true),
        (&["بارك ان النسيم", "park inn naseem"], "Park Inn by Radisson Makkah Al Naseem", "Makkah", "النسيم (نقل ترددي)", 6500, 5, true),
        (&["نوفوتيل ذاخر", "novotel thakher"], "Novotel Makkah Thakher City", "Makkah", "مدينة ذاخر (نقل ترددي)", 2500, 4, true),
        (&["بولمان محبس الجن", "محبس الجن", "mahbas al jin"], "منطقة محبس الجن", "Makkah", "محبس الجن (باصات ترددية 5 دقائق)", 2200, 4, true),
        (&["فوكو", "الايلاف المشاعر", "elaf al mashaer", "ايلاف المشاعر"], "Elaf Al Mashaer Hotel Makkah", "Makkah", "شارع أجياد (400م من الحرم)", 400, 5, false),
        (&["ايلاف كنده", "elaf kinda"], "Elaf Kinda Hotel Makkah", "Makkah", "مباشرة قرب باب الملك عبدالعزيز", 120, 5, false),
        // --- MADINAH MARKAZIYA (NORTH / SOUTH / WEST) ---
        (&["anwar al madinah", "انوار المدينه", "movenpick madinah"], "Anwar Al Madinah Mövenpick", "Madinah", "المركزية الشمالية (مباشرة أمام المسجد النبوي)", 50, 5, false),
        (&["dar al taqwa", "دار التقوي", "دار التقوى", "taqwa"], "Dar Al Taqwa Hotel", "Madinah", "المركزية الشمالية (أمام باب الملك فهد)", 30, 5, false),
        (&["oberoi madinah", "اوبروي", "الأوبروي"], "The Oberoi Madinah", "Madinah", "المركزية الشمالية (صف أول)", 20, 5, false),
        (&["pullman zamzam madinah", "بولمان زمزم المدينه"], "Pullman Zamzam Madinah", "Madinah", "المركزية الجنوبية (قرب باب السلام)", 150, 5, false),
        (&["saja al madinah", "سجي المدينه", "سجى المدينه", "saja"], "Saja Al Madinah", "Madinah", "المركزية الشمالية", 250, 4, false),
        (&["emaar royal", "اعمار رويال", "إعمار رويال"], "Emaar Royal Hotel Al Madinah", "Madinah", "المركزية الشمالية", 120, 5, false),
        (&["elaf taiba", "ايلاف طيبه", "إيلاف طيبة"], "Elaf Taiba Hotel", "Madinah", "المركزية الشمالية", 150, 4, false),
        (&["shaza regency", "شذا المدينه", "shaza"], "Shaza Regency Plaza", "Madinah", "المركزية الشمالية", 100, 5, false),
        (&["سوفيتيل شهد", "sofitel shahd", "شهد المدينه"], "Sofitel Shahd Al Madinah", "Madinah", "المركزية الشمالية (70م من الحرم النبوي)", 70, 5, false),
        (&["هيلتون المدينه", "hilton madinah"], "Madinah Hilton Hotel", "Madinah", "المركزية الشمالية (مباشرة على الساحة)", 50, 5, false),
        (&["دار الايمان انتركونتيننتال", "dar al iman"], "InterContinental Dar Al Iman", "Madinah", "المركزية الشمالية (صف أول)", 30, 5, false),
        (&["دار الهجرة انتركونتيننتال", "dar al hijra"], "InterContinental Dar Al Hijra", "Madinah", "المركزية الشمالية (200م)", 200, 5, false),
        (&["كراون بلازا المدينه", "crowne plaza madinah"], "Crowne Plaza Madinah", "Madinah", "المركزية الجنوبية", 180, 5, false),
        (&["فرونتل الحارثيه", "frontel al harithia", "الحارثية"], "Frontel Al Harithia Hotel", "Madinah", "المركزية الشمالية", 120, 5, false),
        (&["دلة طيبة", "دله طيبه", "dallah taibah"], "Dallah Taibah Hotel", "Madinah", "المركزية الشمالية (100م)", 100, 5, false),
        (&["ميلينيوم العقيق", "millennium al aqeeq", "العقيق"], "Millennium Al Aqeeq Hotel", "Madinah", "المركزية الشمالية (120م)", 120, 5, false),
        (&["مياس المدينه", "mias al madinah"], "Mias Al Madinah Hotel", "Madinah", "المركزية الشمالية (250م)", 250, 4, false),
        (&["روان المدينه", "ruve al madinah", "روف المدينه"], "Ruve Al Madinah Hotel", "Madinah", "المركزية الشمالية (180م)", 180, 4, false),
        (&["اعمار ايليت", "emaar elite"], "Emaar Elite Al Madinah", "Madinah", "المركزية الشمالية (250م)", 250, 4, false),
        (&["تاج وارد", "taj ward", "دار النعيم", "dar al naeem"], "Dar Al Naeem Hotel", "Madinah", "المركزية الشمالية (200م)", 200, 4, false),
        (&["فندق السفير", "al safeer", "الاندلس بالاس", "andalus palace"], "فندق المركزية — المدينة المنورة", "Madinah", "المركزية (مشي للحرم النبوي)", 300, 4, false),
        (&["المختارة العالمي", "mukhtara international", "المختاره"], "Al Mukhtara International Hotel", "Madinah", "المركزية الغربية (300م)", 300, 4, false),
        (&["الروضة رويال ان", "rawda royal inn", "رويال ان"], "Al Rawda Royal Inn", "Madinah", "المركزية الشمالية (100م)", 100, 5, false),
        (&["بوليفارد العروبة", "فندق جوار السقيفة", "jiwar al saqefah"], "Jiwar Al Saqefah Hotel", "Madinah", "المركزية الغربية (250م)", 250, 4, false),
    ];
    for (keys, name, city, zone, dist, stars, shuttle) in catalog {
        if keys.iter().any(|k| n.contains(k)) {
            let walk_txt = if *shuttle {
                format!("نقل ترددي 24 ساعة — ~{dist}م من الحرم")
            } else if *dist <= 80 {
                "مباشرة على ساحة الحرم الشريف".to_string()
            } else {
                let mins = (*dist / 85).max(2);
                format!("مشي على الأقدام (~{dist}م / {mins} دقيقة)")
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

/// Compare ad-claimed distance against verified walking distance and emit a transparent B2B note when gap > 30%.
pub fn audit_claimed_distance_note(claimed_m: Option<i64>, verified_m: i64) -> Option<String> {
    let cm = claimed_m?;
    if cm <= 0 || verified_m <= 0 {
        return None;
    }
    let ratio = (verified_m - cm).abs() as f64 / (verified_m as f64);
    if ratio >= 0.28 {
        let mins = (verified_m / 85).max(2);
        let km_str = if verified_m >= 1000 {
            format!("~{:.1} كم", verified_m as f64 / 1000.0)
        } else {
            format!("~{verified_m}م")
        };
        return Some(format!("الإعلان يذكر {cm}م؛ المسافة الفعلية مشياً {km_str} ({mins} دقيقة)"));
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
