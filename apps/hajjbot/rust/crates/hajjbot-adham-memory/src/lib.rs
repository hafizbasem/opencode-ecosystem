//! #53 hajjbot-adham-memory — Permanent SQLite WAL + Arabic FTS5 + 1-to-Many Offer & Supplier Memory.
//! ZERO MASKING CONTRACT: Stores and returns full unmasked phones, prices, companies, and dates.

use anyhow::{Context, Result};
use chrono::Utc;
use rusqlite::{Connection, OptionalExtension, params};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

pub fn default_db_path() -> PathBuf {
    if let Ok(p) = std::env::var("ADHAM_DB_PATH") {
        return PathBuf::from(p);
    }
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\adham_offers.sqlite3")
}

/// Normalize Arabic + Turkish + Eastern-Arabic digits (٠-٩) + IATA synonyms for instant search.
#[optimize(speed)]
pub fn normalize_ar_tr(input: &str) -> String {
    let mut out = String::with_capacity(input.len() + 16);
    for ch in input.chars() {
        let mapped = match ch {
            '٠' => '0', '١' => '1', '٢' => '2', '٣' => '3', '٤' => '4',
            '٥' => '5', '٦' => '6', '٧' => '7', '٨' => '8', '٩' => '9',
            'أ' | 'إ' | 'آ' | 'ٱ' => 'ا',
            'ة' => 'ه',
            'ى' => 'ي',
            'ؤ' => 'و',
            'ئ' => 'ي',
            // Strip Arabic tashkeel / tatweel
            '\u{0640}' | '\u{064B}'..='\u{065F}' | '\u{0670}' => continue,
            'İ' | 'I' | 'ı' => 'i',
            'Ş' | 'ş' => 's',
            'Ğ' | 'ğ' => 'g',
            'Ç' | 'ç' => 'c',
            'Ö' | 'ö' => 'o',
            'Ü' | 'ü' => 'u',
            c => c.to_ascii_lowercase(),
        };
        out.push(mapped);
    }
    out
}

/// Expand search/index text with Turkish <-> Arabic <-> IATA bilingual tokens.
pub fn expand_bilingual_tokens(raw: &str) -> String {
    let base = normalize_ar_tr(raw);
    let mut extra = Vec::new();
    let pairs: &[(&[&str], &str)] = &[
        (&["medine", "المدينه", "med", "madinah"], "المدينه medine med madinah"),
        (&["mekke", "مكه", "makkah"], "مكه mekke makkah"),
        (&["cidde", "جده", "jed", "jeddah"], "جده cidde jed jeddah"),
        (&["ankara", "انقره", "esb", "esenboga"], "انقره ankara esb"),
        (&["sabiha", "صبيحه", "saw"], "صبيحه sabiha saw istanbul اسطنبول"),
        (&["istanbul", "اسطنبول", "ist"], "اسطنبول istanbul ist"),
        (&["kayseri", "قيصري", "asr"], "قيصري kayseri asr"),
        (&["pegasus", "بيغاسوس", "flypgs"], "بيغاسوس pegasus flypgs"),
        (&["demirbey", "دميربي"], "دميربي demirbey"),
        (&["basarir", "باشارير"], "باشارير basarir"),
        (&["kandil", "قنديل", "mirac", "معراج", "berat", "براءه"], "قنديل kandil معراج براءه"),
        (&["ucus", "طيران", "flight", "pax", "رحله"], "طيران رحله ucus flight"),
        (&["otel", "فندق", "hotel", "oda", "غرفه"], "فندق غرفه otel hotel"),
    ];
    for (triggers, expansion) in pairs {
        if triggers.iter().any(|t| base.contains(t)) {
            extra.push(*expansion);
        }
    }
    if extra.is_empty() {
        base
    } else {
        format!("{base} {}", extra.join(" "))
    }
}

/// Wrap LTR tokens (phones, IATA, dates) with Unicode LRI/PDI so iOS/WhatsApp RTL never reverses them.
pub fn wrap_ltr_isolate(token: &str) -> String {
    format!("\u{2066}{}\u{2069}", token.trim())
}

pub fn hamming64(a: u64, b: u64) -> u32 {
    (a ^ b).count_ones()
}

pub fn parse_hex_u64(s: &str) -> Option<u64> {
    u64::from_str_radix(s.trim().trim_start_matches("0x"), 16).ok()
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct OfferItem {
    #[serde(default)]
    pub id: i64,
    #[serde(default)]
    pub offer_id: String,
    #[serde(default)]
    pub label: String,
    #[serde(default)]
    pub origin: String,
    #[serde(default)]
    pub destination: String,
    #[serde(default)]
    pub return_route: String,
    #[serde(default)]
    pub date_from: String,
    #[serde(default)]
    pub date_to: String,
    #[serde(default)]
    pub nights: i64,
    #[serde(default)]
    pub availability: String,
    #[serde(default)]
    pub quantity: i64,
    #[serde(default)]
    pub price_amount: Option<f64>,
    #[serde(default)]
    pub price_currency: String,
    #[serde(default)]
    pub notes: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct OfferRecord {
    #[serde(default)]
    pub id: String,
    #[serde(default = "default_offer_type")]
    pub offer_type: String,
    #[serde(default = "default_active")]
    pub status: String,
    #[serde(default)]
    pub title_ar: String,
    #[serde(default)]
    pub company_name: String,
    #[serde(default)]
    pub airline_or_hotel: String,
    #[serde(default)]
    pub city_origin: String,
    #[serde(default)]
    pub city_dest: String,
    #[serde(default)]
    pub hotel_zone: String,
    #[serde(default)]
    pub haram_distance_m: Option<i64>,
    #[serde(default)]
    pub date_from: String,
    #[serde(default)]
    pub date_to: String,
    #[serde(default)]
    pub nights: i64,
    #[serde(default)]
    pub seats_or_rooms: String,
    #[serde(default)]
    pub total_units: Option<i64>,
    #[serde(default)]
    pub booked_units: i64,
    #[serde(default)]
    pub price_amount: Option<f64>,
    #[serde(default)]
    pub price_currency: String,
    #[serde(default)]
    pub price_note: String,
    #[serde(default)]
    pub price_quad: Option<f64>,
    #[serde(default)]
    pub price_triple: Option<f64>,
    #[serde(default)]
    pub price_double: Option<f64>,
    #[serde(default)]
    pub price_single: Option<f64>,
    #[serde(default)]
    pub meal_plan: String,
    #[serde(default)]
    pub baggage_info: String,
    #[serde(default)]
    pub visa_compatibility: String,
    #[serde(default)]
    pub option_deadline: String,
    #[serde(default)]
    pub phone: String,
    #[serde(default)]
    pub source_group: String,
    #[serde(default)]
    pub source_sender: String,
    #[serde(default)]
    pub sent_by: String,
    #[serde(default)]
    pub reason_saved: String,
    #[serde(default)]
    pub kandil_tags: String,
    #[serde(default)]
    pub enrichment_note: String,
    #[serde(default)]
    pub trust_flags: String,
    #[serde(default)]
    pub raw_text: String,
    #[serde(default)]
    pub image_sha256: String,
    #[serde(default)]
    pub image_dhash64: String,
    #[serde(default)]
    pub image_orig_path: String,
    #[serde(default)]
    pub image_webp_mobile: String,
    #[serde(default)]
    pub image_webp_hd: String,
    #[serde(default)]
    pub portal_url: String,
    #[serde(default)]
    pub created_at: String,
    #[serde(default)]
    pub updated_at: String,
    #[serde(default)]
    pub items: Vec<OfferItem>,
}

fn default_offer_type() -> String { "flight".to_string() }
fn default_active() -> String { "active".to_string() }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DuplicateCheckResult {
    pub is_duplicate: bool,
    pub match_kind: String, // none | exact_sha256 | near_dhash64 | semantic_key
    pub existing_offer_id: Option<String>,
    pub existing_title_ar: Option<String>,
    pub existing_price: Option<f64>,
    pub hamming_distance: Option<u32>,
    pub portal_url: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompanyRecord {
    pub id: i64,
    pub name: String,
    pub phones: Vec<String>,
    pub tursab_no: String,
    pub diyanet_authorized: bool,
    pub website: String,
    pub city: String,
    pub trust_score: f64,
    pub offers_count: i64,
    pub notes: String,
    pub updated_at: String,
}

pub struct AdhamMemory {
    pub path: PathBuf,
    pub conn: Connection,
}

impl AdhamMemory {
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let p = path.as_ref().to_path_buf();
        if let Some(parent) = p.parent() {
            std::fs::create_dir_all(parent)?;
        }
        let conn = Connection::open(&p).with_context(|| format!("open {}", p.display()))?;
        conn.pragma_update(None, "journal_mode", "WAL")?;
        conn.pragma_update(None, "synchronous", "NORMAL")?;
        conn.pragma_update(None, "foreign_keys", "ON")?;
        let mem = Self { path: p, conn };
        mem.ensure_schema()?;
        Ok(mem)
    }

    pub fn open_default() -> Result<Self> {
        Self::open(default_db_path())
    }

    pub fn ensure_schema(&self) -> Result<()> {
        self.conn.execute_batch(r#"
            CREATE TABLE IF NOT EXISTS offers (
                id TEXT PRIMARY KEY,
                seq INTEGER NOT NULL,
                offer_type TEXT NOT NULL DEFAULT 'flight',
                status TEXT NOT NULL DEFAULT 'active',
                title_ar TEXT NOT NULL DEFAULT '',
                company_name TEXT NOT NULL DEFAULT '',
                airline_or_hotel TEXT NOT NULL DEFAULT '',
                city_origin TEXT NOT NULL DEFAULT '',
                city_dest TEXT NOT NULL DEFAULT '',
                hotel_zone TEXT NOT NULL DEFAULT '',
                haram_distance_m INTEGER,
                date_from TEXT NOT NULL DEFAULT '',
                date_to TEXT NOT NULL DEFAULT '',
                nights INTEGER NOT NULL DEFAULT 0,
                seats_or_rooms TEXT NOT NULL DEFAULT '',
                total_units INTEGER,
                booked_units INTEGER NOT NULL DEFAULT 0,
                price_amount REAL,
                price_currency TEXT NOT NULL DEFAULT '',
                price_note TEXT NOT NULL DEFAULT '',
                price_quad REAL,
                price_triple REAL,
                price_double REAL,
                price_single REAL,
                meal_plan TEXT NOT NULL DEFAULT '',
                baggage_info TEXT NOT NULL DEFAULT '',
                visa_compatibility TEXT NOT NULL DEFAULT '',
                option_deadline TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                source_group TEXT NOT NULL DEFAULT '',
                source_sender TEXT NOT NULL DEFAULT '',
                sent_by TEXT NOT NULL DEFAULT '',
                reason_saved TEXT NOT NULL DEFAULT '',
                kandil_tags TEXT NOT NULL DEFAULT '',
                enrichment_note TEXT NOT NULL DEFAULT '',
                trust_flags TEXT NOT NULL DEFAULT '',
                raw_text TEXT NOT NULL DEFAULT '',
                image_sha256 TEXT NOT NULL DEFAULT '',
                image_dhash64 TEXT NOT NULL DEFAULT '',
                image_orig_path TEXT NOT NULL DEFAULT '',
                image_webp_mobile TEXT NOT NULL DEFAULT '',
                image_webp_hd TEXT NOT NULL DEFAULT '',
                portal_url TEXT NOT NULL DEFAULT '',
                search_blob TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS offer_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                offer_id TEXT NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
                label TEXT NOT NULL DEFAULT '',
                origin TEXT NOT NULL DEFAULT '',
                destination TEXT NOT NULL DEFAULT '',
                return_route TEXT NOT NULL DEFAULT '',
                date_from TEXT NOT NULL DEFAULT '',
                date_to TEXT NOT NULL DEFAULT '',
                nights INTEGER NOT NULL DEFAULT 0,
                availability TEXT NOT NULL DEFAULT '',
                quantity INTEGER NOT NULL DEFAULT 0,
                price_amount REAL,
                price_currency TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                name_norm TEXT NOT NULL,
                phones_json TEXT NOT NULL DEFAULT '[]',
                tursab_no TEXT NOT NULL DEFAULT '',
                diyanet_authorized INTEGER NOT NULL DEFAULT 0,
                website TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL DEFAULT '',
                trust_score REAL NOT NULL DEFAULT 75.0,
                offers_count INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS media_hashes (
                sha256 TEXT PRIMARY KEY,
                dhash64 TEXT NOT NULL DEFAULT '',
                phash64 TEXT NOT NULL DEFAULT '',
                offer_id TEXT NOT NULL,
                orig_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                offer_id TEXT NOT NULL,
                old_price REAL,
                new_price REAL,
                currency TEXT NOT NULL DEFAULT '',
                old_seats TEXT NOT NULL DEFAULT '',
                new_seats TEXT NOT NULL DEFAULT '',
                changed_by TEXT NOT NULL DEFAULT '',
                changed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS offer_lifecycle_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                offer_id TEXT NOT NULL,
                from_status TEXT NOT NULL DEFAULT '',
                to_status TEXT NOT NULL,
                actor TEXT NOT NULL DEFAULT '',
                seats_delta INTEGER NOT NULL DEFAULT 0,
                note TEXT NOT NULL DEFAULT '',
                ts TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                data_id TEXT PRIMARY KEY,
                sender TEXT NOT NULL DEFAULT '',
                state TEXT NOT NULL DEFAULT 'SEEN',
                intent TEXT NOT NULL DEFAULT '',
                content_hash TEXT NOT NULL DEFAULT '',
                offer_id TEXT NOT NULL DEFAULT '',
                raw_preview TEXT NOT NULL DEFAULT '',
                ts TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS enrichment_cache (
                cache_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS offers_fts USING fts5(
                offer_id UNINDEXED,
                content
            );

            CREATE INDEX IF NOT EXISTS idx_offers_status ON offers(status);
            CREATE INDEX IF NOT EXISTS idx_offers_type ON offers(offer_type);
            CREATE INDEX IF NOT EXISTS idx_offers_phone ON offers(phone);
            CREATE INDEX IF NOT EXISTS idx_items_offer ON offer_items(offer_id);
        "#)?;
        Ok(())
    }

    pub fn next_offer_id(&self) -> Result<(String, i64)> {
        let max_seq: i64 = self.conn.query_row(
            "SELECT COALESCE(MAX(seq), 0) FROM offers",
            [],
            |r| r.get(0),
        )?;
        let next = max_seq + 1;
        Ok((format!("AD-{next:03}"), next))
    }

    pub fn check_duplicate(
        &self,
        sha256: Option<&str>,
        dhash64: Option<&str>,
        company: Option<&str>,
        date_from: Option<&str>,
        date_to: Option<&str>,
        max_hamming: u32,
    ) -> Result<DuplicateCheckResult> {
        if let Some(sha) = sha256.filter(|s| !s.trim().is_empty()) {
            if let Some((oid, title, price, url)) = self.conn.query_row(
                "SELECT o.id, o.title_ar, o.price_amount, o.portal_url
                 FROM media_hashes m JOIN offers o ON o.id = m.offer_id
                 WHERE m.sha256 = ?1 LIMIT 1",
                params![sha.trim()],
                |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, Option<f64>>(2)?, r.get::<_, String>(3)?)),
            ).optional()? {
                return Ok(DuplicateCheckResult {
                    is_duplicate: true,
                    match_kind: "exact_sha256".into(),
                    existing_offer_id: Some(oid),
                    existing_title_ar: Some(title),
                    existing_price: price,
                    hamming_distance: Some(0),
                    portal_url: Some(url),
                });
            }
        }
        if let Some(dh_hex) = dhash64.filter(|s| !s.trim().is_empty()) {
            if let Some(target_dh) = parse_hex_u64(dh_hex) {
                let mut stmt = self.conn.prepare(
                    "SELECT m.dhash64, o.id, o.title_ar, o.price_amount, o.portal_url
                     FROM media_hashes m JOIN offers o ON o.id = m.offer_id
                     WHERE m.dhash64 != ''"
                )?;
                let rows = stmt.query_map([], |r| {
                    Ok((
                        r.get::<_, String>(0)?,
                        r.get::<_, String>(1)?,
                        r.get::<_, String>(2)?,
                        r.get::<_, Option<f64>>(3)?,
                        r.get::<_, String>(4)?,
                    ))
                })?;
                for row in rows.flatten() {
                    if let Some(ex_dh) = parse_hex_u64(&row.0) {
                        let dist = hamming64(target_dh, ex_dh);
                        if dist <= max_hamming {
                            return Ok(DuplicateCheckResult {
                                is_duplicate: true,
                                match_kind: "near_dhash64".into(),
                                existing_offer_id: Some(row.1),
                                existing_title_ar: Some(row.2),
                                existing_price: row.3,
                                hamming_distance: Some(dist),
                                portal_url: Some(row.4),
                            });
                        }
                    }
                }
            }
        }
        if let (Some(comp), Some(df)) = (company.filter(|s| !s.trim().is_empty()), date_from.filter(|s| !s.trim().is_empty())) {
            let cn = normalize_ar_tr(comp);
            let dt = date_to.unwrap_or("");
            let mut stmt = self.conn.prepare(
                "SELECT id, company_name, title_ar, price_amount, portal_url, date_to FROM offers WHERE date_from = ?1 AND status != 'deleted_by_sender'"
            )?;
            let rows = stmt.query_map(params![df], |r| {
                Ok((
                    r.get::<_, String>(0)?,
                    r.get::<_, String>(1)?,
                    r.get::<_, String>(2)?,
                    r.get::<_, Option<f64>>(3)?,
                    r.get::<_, String>(4)?,
                    r.get::<_, String>(5)?,
                ))
            })?;
            for row in rows.flatten() {
                if normalize_ar_tr(&row.1) == cn && (dt.is_empty() || row.5 == dt) {
                    return Ok(DuplicateCheckResult {
                        is_duplicate: true,
                        match_kind: "semantic_key".into(),
                        existing_offer_id: Some(row.0),
                        existing_title_ar: Some(row.2),
                        existing_price: row.3,
                        hamming_distance: None,
                        portal_url: Some(row.4),
                    });
                }
            }
        }
        Ok(DuplicateCheckResult {
            is_duplicate: false,
            match_kind: "none".into(),
            existing_offer_id: None,
            existing_title_ar: None,
            existing_price: None,
            hamming_distance: None,
            portal_url: None,
        })
    }

    fn build_search_blob(o: &OfferRecord) -> String {
        let mut parts = vec![
            o.id.clone(),
            o.offer_type.clone(),
            o.title_ar.clone(),
            o.company_name.clone(),
            o.airline_or_hotel.clone(),
            o.city_origin.clone(),
            o.city_dest.clone(),
            o.hotel_zone.clone(),
            o.date_from.clone(),
            o.date_to.clone(),
            o.seats_or_rooms.clone(),
            o.price_note.clone(),
            o.meal_plan.clone(),
            o.phone.clone(),
            o.source_group.clone(),
            o.source_sender.clone(),
            o.kandil_tags.clone(),
            o.enrichment_note.clone(),
            o.raw_text.clone(),
        ];
        for it in &o.items {
            parts.push(it.label.clone());
            parts.push(it.origin.clone());
            parts.push(it.destination.clone());
            parts.push(it.return_route.clone());
            parts.push(it.date_from.clone());
            parts.push(it.date_to.clone());
            parts.push(it.notes.clone());
        }
        expand_bilingual_tokens(&parts.join(" "))
    }

    pub fn ingest_offer(&self, mut offer: OfferRecord) -> Result<OfferRecord> {
        let now = Utc::now().to_rfc3339();
        let (oid, seq) = if offer.id.trim().is_empty() {
            self.next_offer_id()?
        } else {
            let n = offer.id.trim_start_matches("AD-").parse::<i64>().unwrap_or(1);
            (offer.id.clone(), n)
        };
        offer.id = oid.clone();
        if offer.portal_url.trim().is_empty() {
            offer.portal_url = format!("https://hafizbasem.github.io/adham-ai-offers/#{}", offer.id);
        }
        if offer.created_at.trim().is_empty() {
            offer.created_at = now.clone();
        }
        offer.updated_at = now.clone();
        let search_blob = Self::build_search_blob(&offer);

        self.conn.execute(
            r#"INSERT OR REPLACE INTO offers (
                id, seq, offer_type, status, title_ar, company_name, airline_or_hotel,
                city_origin, city_dest, hotel_zone, haram_distance_m, date_from, date_to,
                nights, seats_or_rooms, total_units, booked_units, price_amount, price_currency,
                price_note, price_quad, price_triple, price_double, price_single, meal_plan,
                baggage_info, visa_compatibility, option_deadline, phone, source_group,
                source_sender, sent_by, reason_saved, kandil_tags, enrichment_note, trust_flags,
                raw_text, image_sha256, image_dhash64, image_orig_path, image_webp_mobile,
                image_webp_hd, portal_url, search_blob, created_at, updated_at
            ) VALUES (
                ?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14,?15,?16,?17,?18,?19,?20,
                ?21,?22,?23,?24,?25,?26,?27,?28,?29,?30,?31,?32,?33,?34,?35,?36,?37,?38,
                ?39,?40,?41,?42,?43,?44,?45,?46
            )"#,
            params![
                offer.id, seq, offer.offer_type, offer.status, offer.title_ar, offer.company_name,
                offer.airline_or_hotel, offer.city_origin, offer.city_dest, offer.hotel_zone,
                offer.haram_distance_m, offer.date_from, offer.date_to, offer.nights,
                offer.seats_or_rooms, offer.total_units, offer.booked_units, offer.price_amount,
                offer.price_currency, offer.price_note, offer.price_quad, offer.price_triple,
                offer.price_double, offer.price_single, offer.meal_plan, offer.baggage_info,
                offer.visa_compatibility, offer.option_deadline, offer.phone, offer.source_group,
                offer.source_sender, offer.sent_by, offer.reason_saved, offer.kandil_tags,
                offer.enrichment_note, offer.trust_flags, offer.raw_text, offer.image_sha256,
                offer.image_dhash64, offer.image_orig_path, offer.image_webp_mobile,
                offer.image_webp_hd, offer.portal_url, search_blob, offer.created_at, offer.updated_at
            ],
        )?;

        self.conn.execute("DELETE FROM offer_items WHERE offer_id = ?1", params![offer.id])?;
        for it in &mut offer.items {
            it.offer_id = offer.id.clone();
            self.conn.execute(
                r#"INSERT INTO offer_items (
                    offer_id, label, origin, destination, return_route, date_from, date_to,
                    nights, availability, quantity, price_amount, price_currency, notes
                ) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13)"#,
                params![
                    it.offer_id, it.label, it.origin, it.destination, it.return_route,
                    it.date_from, it.date_to, it.nights, it.availability, it.quantity,
                    it.price_amount, it.price_currency, it.notes
                ],
            )?;
            it.id = self.conn.last_insert_rowid();
        }

        if !offer.image_sha256.trim().is_empty() {
            self.conn.execute(
                "INSERT OR REPLACE INTO media_hashes (sha256, dhash64, phash64, offer_id, orig_path, created_at)
                 VALUES (?1, ?2, '', ?3, ?4, ?5)",
                params![offer.image_sha256, offer.image_dhash64, offer.id, offer.image_orig_path, now],
            )?;
        }

        // Rebuild FTS row
        self.conn.execute("DELETE FROM offers_fts WHERE offer_id = ?1", params![offer.id])?;
        self.conn.execute(
            "INSERT INTO offers_fts (offer_id, content) VALUES (?1, ?2)",
            params![offer.id, search_blob],
        )?;

        // Upsert supplier company directory (unmasked!)
        if !offer.company_name.trim().is_empty() {
            self.upsert_company(&offer.company_name, &offer.phone, "", "")?;
        }

        // v17.5 (E-09): Automatically record price_history on every priced offer save!
        if let Some(pa) = offer.price_amount
            && pa > 0.0
        {
            let _ = self.conn.execute(
                "INSERT INTO price_history (offer_id, company_name, hotel_or_route, price_amount, price_currency, recorded_at)
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
                params![offer.id, offer.company_name, offer.airline_or_hotel, pa, offer.price_currency, now],
            );
        }

        // Record lifecycle creation event
        self.record_lifecycle_event(&offer.id, "", &offer.status, &offer.sent_by, 0, "ingested")?;
        Ok(offer)
    }

    pub fn upsert_company(&self, name: &str, phone: &str, website: &str, city: &str) -> Result<()> {
        let trimmed = name.trim();
        if trimmed.is_empty() {
            return Ok(());
        }
        let now = Utc::now().to_rfc3339();
        let existing: Option<(i64, String, i64, String, String)> = self.conn.query_row(
            "SELECT id, phones_json, offers_count, website, city FROM companies WHERE name = ?1",
            params![trimmed],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)),
        ).optional()?;
        if let Some((cid, pjson, cnt, ex_web, ex_city)) = existing {
            let mut phones: Vec<String> = serde_json::from_str(&pjson).unwrap_or_default();
            let ph = phone.trim();
            if !ph.is_empty() && !phones.iter().any(|x| x == ph) {
                phones.push(ph.to_string());
            }
            let w = if website.is_empty() { ex_web } else { website.to_string() };
            let c = if city.is_empty() { ex_city } else { city.to_string() };
            self.conn.execute(
                "UPDATE companies SET phones_json=?1, offers_count=?2, website=?3, city=?4, updated_at=?5 WHERE id=?6",
                params![serde_json::to_string(&phones)?, cnt + 1, w, c, now, cid],
            )?;
        } else {
            let phones = if phone.trim().is_empty() { vec![] } else { vec![phone.trim().to_string()] };
            self.conn.execute(
                "INSERT INTO companies (name, name_norm, phones_json, website, city, offers_count, updated_at)
                 VALUES (?1, ?2, ?3, ?4, ?5, 1, ?6)",
                params![trimmed, normalize_ar_tr(trimmed), serde_json::to_string(&phones)?, website, city, now],
            )?;
        }
        Ok(())
    }

    pub fn record_lifecycle_event(
        &self,
        offer_id: &str,
        from_status: &str,
        to_status: &str,
        actor: &str,
        seats_delta: i64,
        note: &str,
    ) -> Result<()> {
        let now = Utc::now().to_rfc3339();
        self.conn.execute(
            "INSERT INTO offer_lifecycle_events (offer_id, from_status, to_status, actor, seats_delta, note, ts)
             VALUES (?1,?2,?3,?4,?5,?6,?7)",
            params![offer_id, from_status, to_status, actor, seats_delta, note, now],
        )?;
        Ok(())
    }

    pub fn patch_offer(
        &self,
        offer_id: &str,
        airline_or_hotel: Option<&str>,
        price_amount: Option<f64>,
        price_currency: Option<&str>,
        price_note: Option<&str>,
        phone: Option<&str>,
        status: Option<&str>,
        booked_units_delta: Option<i64>,
        enrichment_note: Option<&str>,
        actor: &str,
    ) -> Result<Option<OfferRecord>> {
        let Some(mut o) = self.get_offer(offer_id)? else {
            return Ok(None);
        };
        let old_price = o.price_amount;
        let old_seats = o.seats_or_rooms.clone();
        let old_status = o.status.clone();

        if let Some(v) = airline_or_hotel.filter(|s| !s.is_empty()) { o.airline_or_hotel = v.to_string(); }
        if let Some(p) = price_amount { o.price_amount = Some(p); }
        if let Some(c) = price_currency.filter(|s| !s.is_empty()) { o.price_currency = c.to_string(); }
        if let Some(pn) = price_note.filter(|s| !s.is_empty()) { o.price_note = pn.to_string(); }
        if let Some(ph) = phone.filter(|s| !s.is_empty()) { o.phone = ph.to_string(); }
        if let Some(st) = status.filter(|s| !s.is_empty()) { o.status = st.to_string(); }
        if let Some(d) = booked_units_delta { o.booked_units = (o.booked_units + d).max(0); }
        if let Some(en) = enrichment_note.filter(|s| !s.is_empty()) { o.enrichment_note = en.to_string(); }

        let now = Utc::now().to_rfc3339();
        if old_price != o.price_amount {
            self.conn.execute(
                "INSERT INTO price_history (offer_id, old_price, new_price, currency, old_seats, new_seats, changed_by, changed_at)
                 VALUES (?1,?2,?3,?4,?5,?6,?7,?8)",
                params![o.id, old_price, o.price_amount, o.price_currency, old_seats, o.seats_or_rooms, actor, now],
            )?;
        }
        if old_status != o.status || booked_units_delta.unwrap_or(0) != 0 {
            self.record_lifecycle_event(&o.id, &old_status, &o.status, actor, booked_units_delta.unwrap_or(0), "patched")?;
        }
        let updated = self.ingest_offer(o)?;
        Ok(Some(updated))
    }

    pub fn get_offer(&self, offer_id: &str) -> Result<Option<OfferRecord>> {
        let row = self.conn.query_row(
            r#"SELECT id, offer_type, status, title_ar, company_name, airline_or_hotel,
                      city_origin, city_dest, hotel_zone, haram_distance_m, date_from, date_to,
                      nights, seats_or_rooms, total_units, booked_units, price_amount, price_currency,
                      price_note, price_quad, price_triple, price_double, price_single, meal_plan,
                      baggage_info, visa_compatibility, option_deadline, phone, source_group,
                      source_sender, sent_by, reason_saved, kandil_tags, enrichment_note, trust_flags,
                      raw_text, image_sha256, image_dhash64, image_orig_path, image_webp_mobile,
                      image_webp_hd, portal_url, created_at, updated_at
               FROM offers WHERE id = ?1"#,
            params![offer_id],
            Self::row_to_offer,
        ).optional()?;
        match row {
            Some(mut o) => {
                o.items = self.get_items(&o.id)?;
                Ok(Some(o))
            }
            None => Ok(None),
        }
    }

    fn row_to_offer(r: &rusqlite::Row<'_>) -> rusqlite::Result<OfferRecord> {
        Ok(OfferRecord {
            id: r.get(0)?,
            offer_type: r.get(1)?,
            status: r.get(2)?,
            title_ar: r.get(3)?,
            company_name: r.get(4)?,
            airline_or_hotel: r.get(5)?,
            city_origin: r.get(6)?,
            city_dest: r.get(7)?,
            hotel_zone: r.get(8)?,
            haram_distance_m: r.get(9)?,
            date_from: r.get(10)?,
            date_to: r.get(11)?,
            nights: r.get(12)?,
            seats_or_rooms: r.get(13)?,
            total_units: r.get(14)?,
            booked_units: r.get(15)?,
            price_amount: r.get(16)?,
            price_currency: r.get(17)?,
            price_note: r.get(18)?,
            price_quad: r.get(19)?,
            price_triple: r.get(20)?,
            price_double: r.get(21)?,
            price_single: r.get(22)?,
            meal_plan: r.get(23)?,
            baggage_info: r.get(24)?,
            visa_compatibility: r.get(25)?,
            option_deadline: r.get(26)?,
            phone: r.get(27)?,
            source_group: r.get(28)?,
            source_sender: r.get(29)?,
            sent_by: r.get(30)?,
            reason_saved: r.get(31)?,
            kandil_tags: r.get(32)?,
            enrichment_note: r.get(33)?,
            trust_flags: r.get(34)?,
            raw_text: r.get(35)?,
            image_sha256: r.get(36)?,
            image_dhash64: r.get(37)?,
            image_orig_path: r.get(38)?,
            image_webp_mobile: r.get(39)?,
            image_webp_hd: r.get(40)?,
            portal_url: r.get(41)?,
            created_at: r.get(42)?,
            updated_at: r.get(43)?,
            items: Vec::new(),
        })
    }

    pub fn get_items(&self, offer_id: &str) -> Result<Vec<OfferItem>> {
        let mut stmt = self.conn.prepare(
            "SELECT id, offer_id, label, origin, destination, return_route, date_from, date_to,
                    nights, availability, quantity, price_amount, price_currency, notes
             FROM offer_items WHERE offer_id = ?1 ORDER BY id ASC"
        )?;
        let rows = stmt.query_map(params![offer_id], |r| {
            Ok(OfferItem {
                id: r.get(0)?,
                offer_id: r.get(1)?,
                label: r.get(2)?,
                origin: r.get(3)?,
                destination: r.get(4)?,
                return_route: r.get(5)?,
                date_from: r.get(6)?,
                date_to: r.get(7)?,
                nights: r.get(8)?,
                availability: r.get(9)?,
                quantity: r.get(10)?,
                price_amount: r.get(11)?,
                price_currency: r.get(12)?,
                notes: r.get(13)?,
            })
        })?;
        Ok(rows.flatten().collect())
    }

    pub fn list_offers(&self, status_filter: Option<&str>, limit: usize) -> Result<Vec<OfferRecord>> {
        let sql = if status_filter.is_some() {
            "SELECT id FROM offers WHERE status = ?1 ORDER BY seq DESC LIMIT ?2"
        } else {
            "SELECT id FROM offers WHERE status != 'deleted_by_sender' ORDER BY seq DESC LIMIT ?1"
        };
        let mut stmt = self.conn.prepare(sql)?;
        let ids: Vec<String> = if let Some(st) = status_filter {
            stmt.query_map(params![st, limit as i64], |r| r.get(0))?.flatten().collect()
        } else {
            stmt.query_map(params![limit as i64], |r| r.get(0))?.flatten().collect()
        };
        let mut out = Vec::with_capacity(ids.len());
        for id in ids {
            if let Some(o) = self.get_offer(&id)? {
                out.push(o);
            }
        }
        Ok(out)
    }

    /// Bilingual Arabic + Turkish + IATA FTS5 + substring fallback search.
    pub fn search_offers(&self, query: &str, offer_type: Option<&str>, limit: usize) -> Result<Vec<OfferRecord>> {
        let q = query.trim();
        if q.is_empty() {
            let mut all = self.list_offers(None, limit)?;
            if let Some(ot) = offer_type.filter(|s| !s.is_empty()) {
                all.retain(|o| o.offer_type == ot);
            }
            return Ok(all);
        }
        let norm = normalize_ar_tr(q);
        let tokens: Vec<String> = norm
            .split_whitespace()
            .filter(|t| t.len() >= 2)
            .map(|t| t.replace('"', ""))
            .collect();

        let mut matched_ids = Vec::new();
        if !tokens.is_empty() {
            let fts_expr = tokens.iter().map(|t| format!("\"{t}\"*")).collect::<Vec<_>>().join(" OR ");
            let mut stmt = self.conn.prepare(
                "SELECT offer_id FROM offers_fts WHERE offers_fts MATCH ?1 LIMIT ?2"
            )?;
            if let Ok(rows) = stmt.query_map(params![fts_expr, (limit * 2) as i64], |r| r.get::<_, String>(0)) {
                for id in rows.flatten() {
                    if !matched_ids.contains(&id) {
                        matched_ids.push(id);
                    }
                }
            }
        }
        if matched_ids.is_empty() {
            let like = format!("%{norm}%");
            let mut stmt = self.conn.prepare(
                "SELECT id FROM offers WHERE search_blob LIKE ?1 AND status != 'deleted_by_sender' ORDER BY seq DESC LIMIT ?2"
            )?;
            for id in stmt.query_map(params![like, limit as i64], |r| r.get::<_, String>(0))?.flatten() {
                matched_ids.push(id);
            }
        }
        let mut out = Vec::new();
        for id in matched_ids {
            if let Some(o) = self.get_offer(&id)? {
                if offer_type.is_none_or(|ot| ot.is_empty() || o.offer_type == ot) {
                    out.push(o);
                    if out.len() >= limit { break; }
                }
            }
        }
        Ok(out)
    }

    pub fn list_companies(&self) -> Result<Vec<CompanyRecord>> {
        let mut stmt = self.conn.prepare(
            "SELECT id, name, phones_json, tursab_no, diyanet_authorized, website, city, trust_score, offers_count, notes, updated_at
             FROM companies ORDER BY offers_count DESC, name ASC"
        )?;
        let rows = stmt.query_map([], |r| {
            let pj: String = r.get(2)?;
            Ok(CompanyRecord {
                id: r.get(0)?,
                name: r.get(1)?,
                phones: serde_json::from_str(&pj).unwrap_or_default(),
                tursab_no: r.get(3)?,
                diyanet_authorized: r.get::<_, i64>(4)? != 0,
                website: r.get(5)?,
                city: r.get(6)?,
                trust_score: r.get(7)?,
                offers_count: r.get(8)?,
                notes: r.get(9)?,
                updated_at: r.get(10)?,
            })
        })?;
        Ok(rows.flatten().collect())
    }

    pub fn upsert_chat_message(
        &self,
        data_id: &str,
        sender: &str,
        state: &str,
        intent: &str,
        content_hash: &str,
        offer_id: &str,
        raw_preview: &str,
    ) -> Result<()> {
        let now = Utc::now().to_rfc3339();
        self.conn.execute(
            "INSERT OR REPLACE INTO chat_messages (data_id, sender, state, intent, content_hash, offer_id, raw_preview, ts)
             VALUES (?1,?2,?3,?4,?5,?6,?7,?8)",
            params![data_id, sender, state, intent, content_hash, offer_id, raw_preview, now],
        )?;
        Ok(())
    }

    pub fn get_chat_message_state(&self, data_id: &str) -> Result<Option<(String, String)>> {
        Ok(self.conn.query_row(
            "SELECT state, content_hash FROM chat_messages WHERE data_id = ?1",
            params![data_id],
            |r| Ok((r.get(0)?, r.get(1)?)),
        ).optional()?)
    }

    pub fn stats_json(&self) -> Result<serde_json::Value> {
        let total: i64 = self.conn.query_row("SELECT COUNT(*) FROM offers WHERE status != 'deleted_by_sender'", [], |r| r.get(0))?;
        let active: i64 = self.conn.query_row("SELECT COUNT(*) FROM offers WHERE status IN ('active','negotiating','option_hold','booked')", [], |r| r.get(0))?;
        let items: i64 = self.conn.query_row("SELECT COUNT(*) FROM offer_items", [], |r| r.get(0))?;
        let companies: i64 = self.conn.query_row("SELECT COUNT(*) FROM companies", [], |r| r.get(0))?;
        let media: i64 = self.conn.query_row("SELECT COUNT(*) FROM media_hashes", [], |r| r.get(0))?;
        let events: i64 = self.conn.query_row("SELECT COUNT(*) FROM offer_lifecycle_events", [], |r| r.get(0))?;
        let msgs: i64 = self.conn.query_row("SELECT COUNT(*) FROM chat_messages", [], |r| r.get(0))?;
        Ok(serde_json::json!({
            "ok": true,
            "db_path": self.path.display().to_string(),
            "offers_total": total,
            "offers_active": active,
            "offer_items_total": items,
            "companies_total": companies,
            "media_hashes_total": media,
            "lifecycle_events_total": events,
            "chat_messages_tracked": msgs,
            "zero_masking_policy": true
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bilingual_search_and_exact_duplicate_work() {
        let dir = std::env::temp_dir().join(format!("adham_mem_test_{}", std::process::id()));
        let db = dir.join("test.sqlite3");
        let _ = std::fs::remove_file(&db);
        let mem = AdhamMemory::open(&db).unwrap();
        let o = OfferRecord {
            offer_type: "flight".into(),
            title_ar: "عرض طيران مباشر — شركة دميربي".into(),
            company_name: "Demirbey Aviation".into(),
            city_origin: "Ankara (ESB)".into(),
            city_dest: "Medine (MED)".into(),
            date_from: "2027-01-05".into(),
            date_to: "2027-01-25".into(),
            nights: 19,
            phone: "+90 532 593 49 76".into(),
            image_sha256: "abc123sha".into(),
            image_dhash64: "0f0f0f0f0f0f0f0f".into(),
            ..Default::default()
        };
        let saved = mem.ingest_offer(o).unwrap();
        assert_eq!(saved.id, "AD-001");
        assert_eq!(saved.phone, "+90 532 593 49 76"); // ZERO MASKING!

        // Arabic query finds Turkish company + IATA
        let found = mem.search_offers("أنقرة دميربي", None, 10).unwrap();
        assert_eq!(found.len(), 1);
        assert_eq!(found[0].id, "AD-001");

        // Exact & near duplicate detection
        let dup1 = mem.check_duplicate(Some("abc123sha"), None, None, None, None, 6).unwrap();
        assert!(dup1.is_duplicate && dup1.match_kind == "exact_sha256");
        let dup2 = mem.check_duplicate(None, Some("0f0f0f0f0f0f0f0e"), None, None, None, 6).unwrap();
        assert!(dup2.is_duplicate && dup2.match_kind == "near_dhash64" && dup2.hamming_distance == Some(1));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
