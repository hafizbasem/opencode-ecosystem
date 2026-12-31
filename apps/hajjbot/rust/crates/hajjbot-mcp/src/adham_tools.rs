//! ADHAM AI AGENT v4.0 — 22 Native Rust+Blood MCP Tools (#99–#120).
//! PERMANENT RULES: ZERO MASKING, ZERO HIDING, ZERO PIN, PURE PRODUCTIVITY, %100 ARABIC OUTPUT!

use anyhow::Result;
use chrono::Utc;
use hajjbot_adham_crm_engine::{compute_supplier_scorecards, draft_negotiation_message, transition_offer};
use hajjbot_adham_domain_intel::{decode_iata, find_overlapping_islamic_events, lookup_hotel_geo};
use hajjbot_adham_ingest_omni::{parse_pdf_file, parse_text_offer};
use hajjbot_adham_media_optimizer::{check_repo_budget, optimize_for_mobile_pwa};
use hajjbot_adham_memory::{AdhamMemory, OfferRecord};
use hajjbot_adham_package_builder::{export_offers_csv, find_cross_matches, format_adham_vip_message};
use hajjbot_adham_perception::{IncomingEvent, classify_intent, coalesce_burst};
use hajjbot_adham_phone_intel::analyze_contacts;
use hajjbot_adham_pricing::{FxRates, analyze_vs_median, calc_duration, check_occupancy_monotonicity};
use hajjbot_adham_quality_gate::{audit_and_sanitize_offer, validate_single_offer_message};
use hajjbot_adham_radar::{build_arabic_digest, classify_expiry, compare_offers};
use hajjbot_adham_resilience::{backup_adham_db, watchdog_audit};
use hajjbot_adham_trust_guard::audit_offer_trust;
use hajjbot_adham_vision_prep::prepare_image;
use hajjbot_adham_web_sync::{default_portal_data_dir, export_portal_json, verify_zero_masking};
use hajjbot_events::{EventLedger, FleetEventKind};
use hajjbot_unified_search::search_adham_rrf;
use hajjbot_unified_storage::{default_redb_path, ensure_adham_wal_triggers, redb_put};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};

fn open_adham_mem(args: &Value) -> Result<(AdhamMemory, bool)> {
    if let Some(p) = args.get("db_path").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
        Ok((AdhamMemory::open(p)?, true))
    } else {
        Ok((AdhamMemory::open_default()?, false))
    }
}

pub fn adham_tool_definitions() -> Vec<Value> {
    vec![
        json!({"name": "adham_ingest_offer", "description": "ADHAM #99: Kalici SQLite WAL + Arapca FTS5 hafizasina maskesiz teklif (+ cok-satirli offer_items) kaydeder, otomatik Ucus<->Otel eslestirir ve ferah Arapca kart uretir.", "inputSchema": {"type": "object", "properties": {"offer": {"type": "object"}, "sync_portal": {"type": "boolean", "default": true}}}}),
        json!({"name": "adham_check_duplicate", "description": "ADHAM #100: SHA-256 + algisal dHash64 (Hamming<=6) + semantik anahtar ile tekrar ilan kontrolu.", "inputSchema": {"type": "object", "properties": {"sha256": {"type": "string"}, "dhash64": {"type": "string"}, "company": {"type": "string"}, "date_from": {"type": "string"}, "date_to": {"type": "string"}, "max_hamming": {"type": "integer", "default": 6}}}}),
        json!({"name": "adham_search_offers", "description": "ADHAM #101: Arapca/Turkce/IATA/Dogu-rakam capraz FTS5 hafiza aramasi (sifir maskeleme).", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "offer_type": {"type": "string"}, "limit": {"type": "integer", "default": 15}}}}),
        json!({"name": "adham_update_offer", "description": "ADHAM #102: Mevcut #AD-XXX teklifine eksik otel/fiyat/telefon yamasi uygular ve price_history kaydeder.", "inputSchema": {"type": "object", "properties": {"offer_id": {"type": "string"}, "airline_or_hotel": {"type": "string"}, "price_amount": {"type": "number"}, "price_currency": {"type": "string"}, "price_note": {"type": "string"}, "phone": {"type": "string"}, "status": {"type": "string"}, "enrichment_note": {"type": "string"}, "actor": {"type": "string", "default": "adham"}}}}),
        json!({"name": "adham_compare_offers", "description": "ADHAM #103: Birden fazla #AD-XXX teklifini yan yana kiyaslar ve ferah Arapca kiyas karti uretir.", "inputSchema": {"type": "object", "properties": {"offer_ids": {"type": "array", "items": {"type": "string"}}}}}),
        json!({"name": "adham_company_directory", "description": "ADHAM #104: Kayitli tum tedarikci sirketleri ve tam (maskesiz) telefon numaralarini listeler.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}}}),
        json!({"name": "adham_vision_prep", "description": "ADHAM #105: Gorsel icin SHA-256 + dHash64/pHash64 + WA ust durum cubugu yakinlastirma + yogun tablo dilimleme.", "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "emit_tiles": {"type": "boolean", "default": true}}}}),
        json!({"name": "adham_pricing_calc", "description": "ADHAM #106: SAR/USD/TRY/EUR donusumu + gece/gun hesabi + Quad<=Triple<=Double kontrolu + canli Blood WASM #25 oracle.", "inputSchema": {"type": "object", "properties": {"amount": {"type": "number"}, "currency": {"type": "string", "default": "USD"}, "date_from": {"type": "string"}, "date_to": {"type": "string"}, "median_usd": {"type": "number"}, "quad": {"type": "number"}, "triple": {"type": "number"}, "double": {"type": "number"}, "single": {"type": "number"}}}}),
        json!({"name": "adham_publish_portal", "description": "ADHAM #107: hafizbasem/adham-ai-offers acik mobil PWA icin sifir-maskelemeli offers.json ihraci.", "inputSchema": {"type": "object", "properties": {"out_dir": {"type": "string"}}}}),
        json!({"name": "adham_digest_stats", "description": "ADHAM #108: Kalici ADHAM hafiza istatistikleri + kisa Arapca aktif teklif ozeti.", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}}}),
        json!({"name": "adham_perception_classify", "description": "ADHAM #109: 6-katmanli sifir-gurultu niyet siniflandirici (IGNORE_CHITCHAT sessizlik, burst coalescing).", "inputSchema": {"type": "object", "properties": {"event": {"type": "object"}, "burst": {"type": "array"}}}}),
        json!({"name": "adham_omni_parse", "description": "ADHAM #110: Metin veya PDF dosyasindan maskesiz telefon, tarih, fiyat, #AD-XXX ve sahis IBAN cikarimi.", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}, "pdf_path": {"type": "string"}, "is_reply": {"type": "boolean", "default": false}}}}),
        json!({"name": "adham_hijri_kandil_check", "description": "ADHAM #111: Kesin 2027 Diyanet Hicri/Kandil/Ramazan/Hac takvimi kesisim kontrolu + IATA acici.", "inputSchema": {"type": "object", "properties": {"date_from": {"type": "string"}, "date_to": {"type": "string"}, "iata": {"type": "string"}}}}),
        json!({"name": "adham_hotel_geo_lookup", "description": "ADHAM #112: Mekke/Medine otel bolge, Harem mesafesi (m), yildiz ve ring servisi graf sorgusu.", "inputSchema": {"type": "object", "properties": {"hotel": {"type": "string"}}}}),
        json!({"name": "adham_cross_match", "description": "ADHAM #113: Bir ucus veya otel teklifi icin tarih+sehir uyumlu karsi teklifleri otomatik eslestirir.", "inputSchema": {"type": "object", "properties": {"offer_id": {"type": "string"}}}}),
        json!({"name": "adham_export_sheet", "description": "ADHAM #114: Tum ADHAM tekliflerini UTF-8-BOM CSV (Excel uyumlu, maskesiz) olarak disari aktarir.", "inputSchema": {"type": "object", "properties": {"out_path": {"type": "string"}}}}),
        json!({"name": "adham_trust_audit", "description": "ADHAM #115: TURSAB/Diyanet/Nusuk vize uyumu, klon telefon ve sahis IBAN dolandiricilik denetimi.", "inputSchema": {"type": "object", "properties": {"company_name": {"type": "string"}, "phone": {"type": "string"}, "raw_text": {"type": "string"}}}}),
        json!({"name": "adham_lifecycle_transition", "description": "ADHAM #116: B2B CRM yasam dongusu gecisi (active/negotiating/option_hold/booked/settled/rejected) + koltuk stogu.", "inputSchema": {"type": "object", "properties": {"offer_id": {"type": "string"}, "to_status": {"type": "string"}, "actor": {"type": "string", "default": "adham"}, "booked_delta": {"type": "integer", "default": 0}, "note": {"type": "string"}}}}),
        json!({"name": "adham_supplier_scorecard", "description": "ADHAM #117: Tedarikci 0-100 guven ve hacim puan karti.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "adham_negotiation_draft", "description": "ADHAM #118: Secili teklif icin tek-tik nazik B2B pazarlik mesaji taslagi (Arapca/Turkce).", "inputSchema": {"type": "object", "properties": {"offer_id": {"type": "string"}, "target_price": {"type": "number"}, "lang": {"type": "string", "default": "ar"}}}}),
        json!({"name": "adham_media_budget_check", "description": "ADHAM #119: Mobil PWA WebP donusumu + GitHub Pages 500MB guvenli depo butcesi denetimi.", "inputSchema": {"type": "object", "properties": {"optimize_path": {"type": "string"}, "stem": {"type": "string"}, "repo_dir": {"type": "string"}}}}),
        json!({"name": "adham_backup_health", "description": "ADHAM #120: SQLite WAL online backup (VACUUM INTO) + ADHAM-WATCHDOG saglik raporu.", "inputSchema": {"type": "object", "properties": {"run_backup": {"type": "boolean", "default": false}, "repo_dir": {"type": "string"}}}}),
        json!({"name": "adham_phone_normalize", "description": "ADHAM #131: 9-ulkeli E.164 telefon cozucu (+20/+966/+90/+971/+962/+965...), eksik/ters rakam tespiti, Bi-Di LRI/NBSP/PDI, wa.me/ & e-posta cikarici.", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}, "context": {"type": "string", "default": ""}}}}),
        json!({"name": "adham_quality_audit", "description": "ADHAM #132: 15-kuralli yayin oncesi sifir-halusinasyon kalite kapisi (saat-fiyat engeli, Arapca imla, 80+ otel grafigi, sirket iletisim mirasi, 1 ilan=1 mesaj).", "inputSchema": {"type": "object", "properties": {"offer": {"type": "object"}, "message_text": {"type": "string"}, "db_path": {"type": "string"}}}}),
        json!({"name": "adham_company_research", "description": "ADHAM #133: 2-asamali firma istihbarati (yerel SQLite sirket hafizasi + canli SearXNG :8888 1-2 dogrulanmis Arapca bilgi).", "inputSchema": {"type": "object", "properties": {"company_name": {"type": "string"}, "phone": {"type": "string", "default": ""}, "email": {"type": "string", "default": ""}, "db_path": {"type": "string"}}}}),
        json!({"name": "adham_format_vip_message", "description": "ADHAM #134: Katı '1 Ilan = 1 Ayri Mesaj' VIP Arapca kart uretici (ulke bayrakli Bi-Di telefon + wa.me/ + 1-2 firma bilgisi + 0 PNG + 0 maskeleme).", "inputSchema": {"type": "object", "properties": {"offer_id": {"type": "string"}, "offer": {"type": "object"}, "company_bio_ar": {"type": "string", "default": ""}, "source_channel": {"type": "string", "default": ""}, "db_path": {"type": "string"}}}}),
    ]
}

fn eval_wasm_pricing_oracle(start_day: i64, end_day: i64, amount_cents: i64, currency_code: i64) -> Option<Value> {
    let wasm_path = Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wasm\adham_pricing_oracle.wasm");
    if !wasm_path.exists() { return None; }
    let engine = wasmtime::Engine::default();
    let module = wasmtime::Module::from_file(&engine, wasm_path).ok()?;
    let mut store = wasmtime::Store::new(&engine, ());
    let inst = wasmtime::Instance::new(&mut store, &module, &[]).ok()?;
    let nights_fn = inst.get_typed_func::<(i64, i64), i64>(&mut store, "adham_nights_between").ok()?;
    let usd_fn = inst.get_typed_func::<(i64, i64), i64>(&mut store, "adham_to_usd_cents").ok()?;
    let nights = nights_fn.call(&mut store, (start_day, end_day)).ok()?;
    let usd_cents = usd_fn.call(&mut store, (amount_cents, currency_code)).ok()?;
    Some(json!({ "engine": "wasmtime-31-adham-blood-wasm", "nights": nights, "usd_cents": usd_cents }))
}

pub fn handle_adham_tool(name: &str, args: &Value) -> Option<Result<Value>> {
    if !name.starts_with("adham_") {
        return None;
    }
    Some(dispatch(name, args))
}

fn dispatch(name: &str, args: &Value) -> Result<Value> {
    let root_adham = PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\adham-offers");
    let portal_repo = PathBuf::from(r"C:\COMPUTERUSEAGENT\adham-ai-offers");
    match name {
        "adham_ingest_offer" => {
            let (mem, is_isolated) = open_adham_mem(args)?;
            let origin = args.get("origin").and_then(|v| v.as_str()).unwrap_or("live_group");
            if !is_isolated && matches!(origin, "sample" | "test" | "synthetic") {
                anyhow::bail!("PERMANENT RULE VIOLATION: sample/test offers are strictly forbidden on live adham_offers.sqlite3; pass db_path for isolated tests");
            }
            let _ = ensure_adham_wal_triggers(&mem);
            let mut offer: OfferRecord = serde_json::from_value(
                args.get("offer").cloned().unwrap_or_else(|| args.clone()),
            )?;
            // Auto-enrich hotel geo & kandil tags if empty
            if offer.hotel_zone.is_empty() && !offer.airline_or_hotel.is_empty() {
                if let Some(geo) = lookup_hotel_geo(&offer.airline_or_hotel) {
                    offer.hotel_zone = geo.zone_ar;
                    offer.haram_distance_m = Some(geo.distance_m);
                    if offer.enrichment_note.is_empty() {
                        offer.enrichment_note = geo.note_ar;
                    }
                }
            }
            if offer.kandil_tags.is_empty() && !offer.date_from.is_empty() && !offer.date_to.is_empty() {
                let evs = find_overlapping_islamic_events(&offer.date_from, &offer.date_to);
                if !evs.is_empty() {
                    offer.kandil_tags = evs.iter().map(|e| format!("{} ({})", e.name_ar, e.date)).collect::<Vec<_>>().join(" + ");
                }
            }
            if offer.nights == 0 && !offer.date_from.is_empty() && !offer.date_to.is_empty() {
                let d = calc_duration(&offer.date_from, &offer.date_to);
                if d.valid { offer.nights = d.nights; }
            }
            // Trust audit
            let trust = audit_offer_trust(&mem, &offer.company_name, &offer.phone, &offer.raw_text)?;
            if offer.visa_compatibility.is_empty() && trust.visa_rule != "unspecified" {
                offer.visa_compatibility = match trust.visa_rule.as_str() {
                    "umrah_only" => "لحاملي تأشيرة العمرة فقط".into(),
                    "nusuk_masar_required" => "يتطلب حجز فندق مرخص عبر نسك مسار".into(),
                    "tourist_ok" => "متاح للتأشيرة السياحية والعمرة".into(),
                    _ => String::new(),
                };
            }
            if !trust.warnings_ar.is_empty() && offer.trust_flags.is_empty() {
                offer.trust_flags = trust.warnings_ar.join(" | ");
            }
            // v14.0 ADHAM-PRECISION: Run 15-rule Quality Gate (blocks 8.41 timestamp fake prices, fixes Arabic typos, normalizes +20/+966/+90 phones, inherits company contacts!)
            let qgate = audit_and_sanitize_offer(&offer, Some(&mem));
            offer = qgate.sanitized_offer.clone();
            let saved = mem.ingest_offer(offer)?;
            // B3 & B10 (v13.5 HajjBot -> ADHAM): <50us redb hot cache + K-90 SHA-256 EventLedger seal!
            if !is_isolated {
                if !saved.image_dhash64.is_empty() {
                    let _ = redb_put(default_redb_path(), &format!("adham:dhash:{}", saved.image_dhash64), &saved.id);
                }
                if let Ok(ledger) = EventLedger::open(Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups")) {
                    let _ = ledger.emit(
                        FleetEventKind::PluginIntervention,
                        "adham-vekil",
                        json!({
                            "event": "adham_offer_ingested",
                            "offer_id": saved.id,
                            "company": saved.company_name,
                            "zero_mask": true
                        }),
                    );
                }
            }
            let catalog = mem.list_offers(None, 200)?;
            let matches = find_cross_matches(&saved, &catalog);
            let comp_bio = args.get("company_bio_ar").and_then(|v| v.as_str()).unwrap_or("");
            let src_ch = args.get("source_channel").and_then(|v| v.as_str()).unwrap_or("");
            let card_ar = format_adham_vip_message(&saved, &matches, comp_bio, src_ch);
            verify_zero_masking(&card_ar)?;
            let do_sync = !is_isolated && args.get("sync_portal").and_then(|v| v.as_bool()).unwrap_or(true);
            let sync = if do_sync {
                Some(export_portal_json(&mem, default_portal_data_dir())?)
            } else {
                None
            };
            Ok(json!({
                "ok": true,
                "offer": saved,
                "quality_audit": {
                    "passed": qgate.passed,
                    "score": qgate.score,
                    "auto_fixes": qgate.auto_fixes,
                    "warnings": qgate.warnings,
                    "needs_second_vision_pass": qgate.needs_second_vision_pass,
                },
                "cross_matches": matches,
                "trust_audit": trust,
                "card_ar": card_ar,
                "portal_sync": sync,
            }))
        }
        "adham_check_duplicate" => {
            let mem = AdhamMemory::open_default()?;
            let res = mem.check_duplicate(
                args.get("sha256").and_then(|v| v.as_str()),
                args.get("dhash64").and_then(|v| v.as_str()),
                args.get("company").and_then(|v| v.as_str()),
                args.get("date_from").and_then(|v| v.as_str()),
                args.get("date_to").and_then(|v| v.as_str()),
                args.get("max_hamming").and_then(|v| v.as_u64()).unwrap_or(6) as u32,
            )?;
            Ok(serde_json::to_value(res)?)
        }
        "adham_search_offers" => {
            let (mem, _) = open_adham_mem(args)?;
            let q = args.get("query").and_then(|v| v.as_str()).unwrap_or("");
            let ot = args.get("offer_type").and_then(|v| v.as_str());
            let lim = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            // B1 (v13.5 HajjBot -> ADHAM): Bilingual Tantivy BM25 + Daachorse SIMD + Trigram RRF search (<2ms) with FTS5 fallback!
            let rrf_rep = search_adham_rrf(&mem, q, lim).ok();
            let mut hits = mem.search_offers(q, ot, lim)?;
            if let Some(ref rep) = rrf_rep {
                if !rep.hits.is_empty() && ot.is_none() {
                    let mut by_id = Vec::new();
                    for h in &rep.hits {
                        if let Some(o) = mem.get_offer(&h.id)? {
                            by_id.push(o);
                        }
                    }
                    if !by_id.is_empty() {
                        hits = by_id;
                    }
                }
            }
            Ok(json!({
                "ok": true,
                "engine": if rrf_rep.is_some() { "rust-v13.5-unified-rrf+fts5" } else { "sqlite-fts5" },
                "query": q,
                "count": hits.len(),
                "rrf_meta": rrf_rep.as_ref().map(|r| json!({
                    "normalized_query": r.normalized_query,
                    "total_indexed": r.total_indexed,
                    "elapsed_ms": r.elapsed_ms,
                    "rrf_hits": r.hits.len(),
                })),
                "offers": hits,
            }))
        }
        "adham_update_offer" => {
            let mem = AdhamMemory::open_default()?;
            let oid = args.get("offer_id").and_then(|v| v.as_str()).unwrap_or("");
            let updated = mem.patch_offer(
                oid,
                args.get("airline_or_hotel").and_then(|v| v.as_str()),
                args.get("price_amount").and_then(|v| v.as_f64()),
                args.get("price_currency").and_then(|v| v.as_str()),
                args.get("price_note").and_then(|v| v.as_str()),
                args.get("phone").and_then(|v| v.as_str()),
                args.get("status").and_then(|v| v.as_str()),
                args.get("booked_delta").and_then(|v| v.as_i64()),
                args.get("enrichment_note").and_then(|v| v.as_str()),
                args.get("actor").and_then(|v| v.as_str()).unwrap_or("adham"),
            )?;
            let sync = export_portal_json(&mem, default_portal_data_dir())?;
            Ok(json!({ "ok": updated.is_some(), "offer": updated, "portal_sync": sync }))
        }
        "adham_compare_offers" => {
            let mem = AdhamMemory::open_default()?;
            let ids: Vec<String> = args
                .get("offer_ids")
                .and_then(|v| v.as_array())
                .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
                .unwrap_or_default();
            let mut offers = Vec::new();
            if ids.is_empty() {
                offers = mem.list_offers(Some("active"), 5)?;
            } else {
                for id in ids {
                    if let Some(o) = mem.get_offer(&id)? { offers.push(o); }
                }
            }
            Ok(serde_json::to_value(compare_offers(&offers))?)
        }
        "adham_company_directory" => {
            let mem = AdhamMemory::open_default()?;
            let q = args.get("query").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
            let mut list = mem.list_companies()?;
            if !q.is_empty() {
                list.retain(|c| c.name.to_lowercase().contains(&q) || c.phones.iter().any(|p| p.contains(&q)));
            }
            Ok(json!({ "ok": true, "count": list.len(), "companies": list }))
        }
        "adham_vision_prep" => {
            let p = args.get("path").and_then(|v| v.as_str()).unwrap_or("");
            let emit = args.get("emit_tiles").and_then(|v| v.as_bool()).unwrap_or(true);
            let tdir = root_adham.join("tiles");
            let res = prepare_image(p, if emit { Some(tdir.as_path()) } else { None })?;
            Ok(serde_json::to_value(res)?)
        }
        "adham_pricing_calc" => {
            let fx = FxRates::load_or_default(root_adham.join("fx_rates.json"));
            let amt = args.get("amount").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let cur = args.get("currency").and_then(|v| v.as_str()).unwrap_or("USD");
            let df = args.get("date_from").and_then(|v| v.as_str()).unwrap_or("");
            let dt = args.get("date_to").and_then(|v| v.as_str()).unwrap_or("");
            let conv = fx.convert_all(amt, cur);
            let dur = if !df.is_empty() && !dt.is_empty() { Some(calc_duration(df, dt)) } else { None };
            let occ_ok = check_occupancy_monotonicity(
                args.get("quad").and_then(|v| v.as_f64()),
                args.get("triple").and_then(|v| v.as_f64()),
                args.get("double").and_then(|v| v.as_f64()),
                args.get("single").and_then(|v| v.as_f64()),
            );
            let anomaly = args.get("median_usd").and_then(|v| v.as_f64()).map(|m| analyze_vs_median(conv.usd, m));
            let cur_code = match cur.to_ascii_uppercase().as_str() { "SAR" => 1, "TRY" | "TL" => 2, "EUR" => 3, _ => 0 };
            let wasm = eval_wasm_pricing_oracle(5, 25, (amt * 100.0).round() as i64, cur_code);
            Ok(json!({
                "ok": true,
                "conversion": conv,
                "duration": dur,
                "occupancy_monotonic": occ_ok,
                "anomaly": anomaly,
                "blood_wasm_oracle": wasm,
            }))
        }
        "adham_publish_portal" => {
            let mem = AdhamMemory::open_default()?;
            let dir = args.get("out_dir").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_portal_data_dir);
            Ok(serde_json::to_value(export_portal_json(&mem, dir)?)?)
        }
        "adham_digest_stats" => {
            let mem = AdhamMemory::open_default()?;
            let lim = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
            let offers = mem.list_offers(None, lim)?;
            let today = Utc::now().date_naive();
            let badges: Vec<_> = offers.iter().map(|o| classify_expiry(o, today)).collect();
            Ok(json!({
                "ok": true,
                "stats": mem.stats_json()?,
                "digest_ar": build_arabic_digest(&offers),
                "expiry_badges": badges,
            }))
        }
        "adham_perception_classify" => {
            if let Some(burst_v) = args.get("burst") {
                let evs: Vec<IncomingEvent> = serde_json::from_value(burst_v.clone())?;
                let merged = coalesce_burst(&evs, 12_000);
                let decs: Vec<_> = merged.iter().map(classify_intent).collect();
                return Ok(json!({ "ok": true, "coalesced_count": merged.len(), "events": merged, "decisions": decs }));
            }
            let ev: IncomingEvent = serde_json::from_value(args.get("event").cloned().unwrap_or_else(|| args.clone()))?;
            Ok(serde_json::to_value(classify_intent(&ev))?)
        }
        "adham_omni_parse" => {
            if let Some(pdf) = args.get("pdf_path").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                return Ok(serde_json::to_value(parse_pdf_file(pdf)?)?);
            }
            let txt = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
            let rep = args.get("is_reply").and_then(|v| v.as_bool()).unwrap_or(false);
            Ok(serde_json::to_value(parse_text_offer(txt, rep))?)
        }
        "adham_hijri_kandil_check" => {
            let df = args.get("date_from").and_then(|v| v.as_str()).unwrap_or("");
            let dt = args.get("date_to").and_then(|v| v.as_str()).unwrap_or("");
            let evs = find_overlapping_islamic_events(df, dt);
            let iata = args.get("iata").and_then(|v| v.as_str()).and_then(decode_iata);
            Ok(json!({ "ok": true, "events": evs, "iata": iata }))
        }
        "adham_hotel_geo_lookup" => {
            let h = args.get("hotel").and_then(|v| v.as_str()).unwrap_or("");
            Ok(json!({ "ok": true, "query": h, "geo": lookup_hotel_geo(h) }))
        }
        "adham_cross_match" => {
            let mem = AdhamMemory::open_default()?;
            let oid = args.get("offer_id").and_then(|v| v.as_str()).unwrap_or("");
            let target = mem.get_offer(oid)?.ok_or_else(|| anyhow::anyhow!("offer {oid} not found"))?;
            let catalog = mem.list_offers(None, 200)?;
            let matches = find_cross_matches(&target, &catalog);
            Ok(json!({ "ok": true, "offer_id": oid, "matches": matches }))
        }
        "adham_export_sheet" => {
            let mem = AdhamMemory::open_default()?;
            let offers = mem.list_offers(None, 1000)?;
            let out_p = args
                .get("out_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(|| root_adham.join("adham_offers_export.csv"));
            let n = export_offers_csv(&offers, &out_p)?;
            Ok(json!({ "ok": true, "rows": n, "path": out_p.display().to_string() }))
        }
        "adham_trust_audit" => {
            let mem = AdhamMemory::open_default()?;
            let rep = audit_offer_trust(
                &mem,
                args.get("company_name").and_then(|v| v.as_str()).unwrap_or(""),
                args.get("phone").and_then(|v| v.as_str()).unwrap_or(""),
                args.get("raw_text").and_then(|v| v.as_str()).unwrap_or(""),
            )?;
            Ok(serde_json::to_value(rep)?)
        }
        "adham_lifecycle_transition" => {
            let mem = AdhamMemory::open_default()?;
            let updated = transition_offer(
                &mem,
                args.get("offer_id").and_then(|v| v.as_str()).unwrap_or(""),
                args.get("to_status").and_then(|v| v.as_str()).unwrap_or("negotiating"),
                args.get("actor").and_then(|v| v.as_str()).unwrap_or("adham"),
                args.get("booked_delta").and_then(|v| v.as_i64()).unwrap_or(0),
                args.get("note").and_then(|v| v.as_str()).unwrap_or(""),
            )?;
            let sync = export_portal_json(&mem, default_portal_data_dir())?;
            Ok(json!({ "ok": true, "offer": updated, "portal_sync": sync }))
        }
        "adham_supplier_scorecard" => {
            let mem = AdhamMemory::open_default()?;
            let cards = compute_supplier_scorecards(&mem)?;
            Ok(json!({ "ok": true, "count": cards.len(), "scorecards": cards }))
        }
        "adham_negotiation_draft" => {
            let mem = AdhamMemory::open_default()?;
            let oid = args.get("offer_id").and_then(|v| v.as_str()).unwrap_or("");
            let offer = mem.get_offer(oid)?.ok_or_else(|| anyhow::anyhow!("offer {oid} not found"))?;
            let draft = draft_negotiation_message(
                &offer,
                args.get("target_price").and_then(|v| v.as_f64()),
                args.get("lang").and_then(|v| v.as_str()).unwrap_or("ar"),
            );
            Ok(json!({ "ok": true, "offer_id": oid, "phone": offer.phone, "draft": draft }))
        }
        "adham_media_budget_check" => {
            let opt = if let Some(p) = args.get("optimize_path").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                let stem = args.get("stem").and_then(|v| v.as_str()).unwrap_or("poster");
                Some(optimize_for_mobile_pwa(p, root_adham.join("webp"), stem)?)
            } else {
                None
            };
            let repo = args.get("repo_dir").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or(portal_repo);
            let budget = check_repo_budget(&repo);
            Ok(json!({ "ok": true, "optimized": opt, "repo_budget": budget }))
        }
        "adham_backup_health" => {
            let mem = AdhamMemory::open_default()?;
            let backup = if args.get("run_backup").and_then(|v| v.as_bool()).unwrap_or(false) {
                Some(backup_adham_db(&mem.path, root_adham.join("backups"))?)
            } else {
                None
            };
            let repo = args.get("repo_dir").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or(portal_repo);
            let audit = watchdog_audit(&mem, &repo)?;
            Ok(json!({ "ok": true, "backup": backup, "watchdog": audit }))
        }
        "adham_phone_normalize" => {
            let txt = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
            let ctx = args.get("context").and_then(|v| v.as_str()).unwrap_or("");
            Ok(serde_json::to_value(analyze_contacts(txt, ctx))?)
        }
        "adham_quality_audit" => {
            let (mem, _) = open_adham_mem(args)?;
            let msg_check = args
                .get("message_text")
                .and_then(|v| v.as_str())
                .map(|m| match validate_single_offer_message(m) {
                    Ok(()) => json!({ "single_offer_ok": true }),
                    Err(e) => json!({ "single_offer_ok": false, "error": e }),
                });
            if let Some(ov) = args.get("offer") {
                let offer: OfferRecord = serde_json::from_value(ov.clone())?;
                let rep = audit_and_sanitize_offer(&offer, Some(&mem));
                return Ok(json!({
                    "ok": true,
                    "audit": rep,
                    "message_check": msg_check,
                }));
            }
            Ok(json!({ "ok": true, "message_check": msg_check }))
        }
        "adham_company_research" => {
            let (mem, _) = open_adham_mem(args)?;
            let cname = args.get("company_name").and_then(|v| v.as_str()).unwrap_or("").trim();
            let phone = args.get("phone").and_then(|v| v.as_str()).unwrap_or("");
            let email = args.get("email").and_then(|v| v.as_str()).unwrap_or("");
            let contacts = analyze_contacts(&format!("{phone} {email} {cname}"), cname);
            let existing = mem
                .list_companies()?
                .into_iter()
                .find(|c| !cname.is_empty() && (c.name.to_lowercase().contains(&cname.to_lowercase()) || cname.to_lowercase().contains(&c.name.to_lowercase())));
            let country_ar = contacts.phones.first().map(|p| p.country_ar.as_str()).unwrap_or("غير محدد");
            let flag = contacts.phones.first().map(|p| p.flag.as_str()).unwrap_or("🌐");
            // Live SearXNG :8888 enrichment via adham_portal_sync.py enrich (0-CAPTCHA!)
            let q = if !cname.is_empty() {
                format!("{cname} مكة فنادق عمرة")
            } else {
                format!("{phone} فنادق مكة")
            };
            let searx_out = _no_win(std::process::Command::new("python"))
                .args([r"C:\COMPUTERUSEAGENT\whatsapp-groups\scripts\adham_portal_sync.py", "enrich", &q])
                .output()
                .ok()
                .and_then(|o| serde_json::from_slice::<Value>(&o.stdout).ok());
            Ok(json!({
                "ok": true,
                "company_name": cname,
                "inferred_country_ar": country_ar,
                "flag": flag,
                "contacts": contacts,
                "local_record": existing,
                "searx_enrichment": searx_out,
            }))
        }
        "adham_format_vip_message" => {
            let (mem, _) = open_adham_mem(args)?;
            let offer = if let Some(oid) = args.get("offer_id").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                mem.get_offer(oid)?.ok_or_else(|| anyhow::anyhow!("offer {oid} not found"))?
            } else {
                serde_json::from_value(args.get("offer").cloned().unwrap_or_else(|| args.clone()))?
            };
            let qgate = audit_and_sanitize_offer(&offer, Some(&mem));
            let catalog = mem.list_offers(None, 200)?;
            let matches = find_cross_matches(&qgate.sanitized_offer, &catalog);
            let bio = args.get("company_bio_ar").and_then(|v| v.as_str()).unwrap_or("");
            let src_ch = args.get("source_channel").and_then(|v| v.as_str()).unwrap_or("");
            let message_ar = format_adham_vip_message(&qgate.sanitized_offer, &matches, bio, src_ch);
            validate_single_offer_message(&message_ar).map_err(|e| anyhow::anyhow!(e))?;
            verify_zero_masking(&message_ar)?;
            Ok(json!({
                "ok": true,
                "offer_id": qgate.sanitized_offer.id,
                "one_offer_per_message": true,
                "quality_passed": qgate.passed,
                "quality_score": qgate.score,
                "auto_fixes": qgate.auto_fixes,
                "message_ar": message_ar,
            }))
        }
        other => Ok(json!({ "ok": false, "error": format!("unknown adham tool: {other}") })),
    }
}

#[cfg(windows)]
fn _no_win(mut c: std::process::Command) -> std::process::Command {
    use std::os::windows::process::CommandExt;
    c.creation_flags(0x08000000);
    c
}
#[cfg(not(windows))]
fn _no_win(c: std::process::Command) -> std::process::Command { c }
