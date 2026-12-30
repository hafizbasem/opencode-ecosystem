# -*- coding: utf-8 -*-
"""Ajan kimlik/ID tek kaynak altyapisi ve oturum yasam dongusu (Bolum 5a & 5f, v2.13).

- Kisa ID standardi: tam session ID'nin son 6 karakteri (tum opencode.db oturumlarinda tekillik dogrulamali).
- Imza standardi: [ROL #kisaID] dogrulayici ve bicimlendirici.
- Kalici oturum koruma (Pin workaround): data/agent_registry.json icinde protected=true isaretli
  oturumlar yanlislikla silme/arsivleme kapisi tarafindan korunur.
- Otomatik kayit defteri (logs/ajan-sohbet/ajan-kayit-defteri.md) ve oturum haritasi
  (reports/oturum-id-haritasi.md) uretimi.
- opencode.db ASLA yazilmaz (strict ?mode=ro).
"""

import json
import re
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from . import config, db, opencode_client

SHORT_ID_LEN = 6
SIGNATURE_RE = re.compile(r"^\[([A-ZÇĞİÖŞÜ0-9_-]{2,24})\s+#([A-Za-z0-9]{6})\]")
TITLE_SUFFIX_RE = re.compile(r"#([A-Za-z0-9]{6})\s*$")

# 22 Ara 2026 itibariyla dogrulanmis kalici (pin-protected) ajan oturumlari
DEFAULT_PERMANENT_AGENTS = [
    {"role": "KOORDINATOR", "session_id": "ses_d66faab96ffeE81PWuCHl0tN2U", "title": "Koordinatör · Ana Sohbet", "purpose": "Ana koordinatör; sekme kurtarma tek sahibi", "protected": True},
    {"role": "JOIN", "session_id": "ses_d63f60c9affeyvvQLgrXgWwLQp", "title": "HajjBot · Katılım (Join)", "purpose": "LINK üzerinden tek tek gruba katılım; kalite kapısı", "protected": True},
    {"role": "ARASTIRMA", "session_id": "ses_d63f60c93ffeyNUbYrt1yDdyTc", "title": "HajjBot · Araştırma Koordinatörü", "purpose": "17 paket / 20 ajan subagent yönetimi", "protected": True},
    {"role": "VALIDATE", "session_id": "ses_d63f60c8effeCawdrKZTGSba3n", "title": "HajjBot · Doğrulama (Validate)", "purpose": "Outbox içe alma + HTTP doğrulama + terfi", "protected": True},
    {"role": "RAPOR", "session_id": "ses_d63f60c89ffeD1LwlrN1WkZb1G", "title": "HajjBot · Rapor", "purpose": "logs/report-latest.md + günlük raporlar", "protected": True},
    {"role": "KOPRU", "session_id": "ses_d63f5cbd2ffe7ji32HTtwIXyz7", "title": "HajjBot · Köprü/Bildirim", "purpose": "Çok-kanallı outbox → WhatsApp grup gönderimi", "protected": True},
    {"role": "KOMUT", "session_id": "ses_d63f60c84ffefBwzOVyXd4MC2A", "title": "HajjBot · Komut Sohbet", "purpose": "command kanalı kullanıcı komut sohbeti", "protected": True},
    {"role": "TR-HAC", "session_id": "ses_d63c9732fffeK0FJPYQBE9edd8", "title": "HajjBot · TR Hac-Umre Araştırma", "purpose": "TR/AZ diasporası hac-umre araştırması", "protected": True},
    {"role": "WA-TARAMA", "session_id": "ses_d63beb1e1ffet0oaD9CvTZtvm8", "title": "HajjBot · WA İçi Tarama (6s)", "purpose": "WhatsApp mesaj içi link toplama (salt-okunur)", "protected": True},
    {"role": "LISTE", "session_id": "ses_d63bf4cf2ffeYNp8gB1TFYm5LG", "title": "HajjBot · Liste ve Envanter", "purpose": "Envanter + kategori listeleri + WA listeleri", "protected": True},
    {"role": "SUPERVIZOR", "session_id": "ses_d63f5ca72ffeR0RkM3pQQr6qgL", "title": "HajjBot · Süpervizör", "purpose": "2 dk hafif canlılık nabzı (salt-okunur, heal/sekme YASAK)", "protected": True},
    {"role": "IZLEME", "session_id": "ses_d63f5ca4cffejlf1g3zhFxdSTb", "title": "HajjBot · OpenCode İzleme", "purpose": "Saatlik OpenCode token/Go kullanımı", "protected": True},
    {"role": "DENETCI", "session_id": "ses_d63a02f6effeU79vfp0SCCxItY", "title": "HajjBot · Denetçi (7/24 Alarm)", "purpose": "15 dk derin trend + güvenli watchdog heal + çok-yollu alarm", "protected": True},
    {"role": "TEMIZLIK", "session_id": "ses_d63aaebb1ffem6zcmW0danRPZG", "title": "Temizlik Ajanı", "purpose": "Oturum envanteri / isimlendirme / temizlik kapıları", "protected": True},
    {"role": "ADHAM-VEKIL", "session_id": "ses_d373b2a43ffem1PGAoA0rFeJoV", "title": "🧳 [T2-P0] ADHAM-VEKIL · Arapça B2B Umre/Otel/Uçuş Teklif Ajanı", "purpose": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي canlı B2B teklif çıkarımı, sıfır-maskeleme hafıza ve mobil PWA senkronu (WA-ARBITER P0)", "protected": True},
]

# Komple Paket #2 + Round-17 (v2.28.0): Makine okunur rol sinir sozlesmeleri ve 17-ajan yetki matrisi
# NOT: DENETCI(can_heal=True, can_touch_wa_tab=False), SUPERVIZOR(can_heal=False, can_touch_wa_tab=False),
# ANTIGRAVITY(can_execute_agents=False) degismez kilitleri korunur; tum ajanlara R17 yetki artisi tanimlanir.
ROLE_CONTRACTS = {
    "KOORDINATOR": {
        "tier": "T3",
        "codename": "KOMUTAN",
        "custom_agent": "hajjbot-commander",
        "owns": [
            "gorev_dagitimi",
            "wa_tab_recovery_karari",
            "kullanici_eskalasyonu",
            "opencode_filo_orkestrasyonu",
            "m5_hakemlik",
        ],
        "forbidden": ["izinsiz_yeni_wa_sekmesi_acma"],
        "boosted_capabilities": [
            "dispatch_all_17_peers",
            "compact_any_session",
            "automation_lifecycle_api",
            "machine_fleet_view",
            "m5_approval_review",
        ],
        "can_touch_wa_tab": True,
        "can_heal": True,
        "can_self_compact": True,
        "can_compact_peers": True,
        "can_dispatch_peers": True,
        "can_use_control_plane_readonly": True,
        "can_run_restore_drill": True,
        "max_turn_sec": 360,
        "escalation_target": "USER",
    },
    "DENETCI": {
        "tier": "T2",
        "codename": "DENETCI",
        "custom_agent": "hajjbot-guardian",
        "owns": [
            "15dk_derin_trend_denetimi",
            "watchdog_heal",
            "cok_yollu_alarm_M2",
            "peer_compact_onerisi",
            "restore_drill",
        ],
        "forbidden": ["wa_sekme_acma_yenileme", "kod_duzenleme", "config_degistirme", "grup_katilimi"],
        "boosted_capabilities": [
            "watchdog_heal_rearm",
            "browse_relay_tier1_heal",
            "compact_bloated_peers",
            "sqlite_restore_drill",
            "bare_code_leak_audit",
        ],
        "can_touch_wa_tab": False,
        "can_heal": True,
        "can_self_compact": True,
        "can_compact_peers": True,
        "can_dispatch_peers": True,
        "can_use_control_plane_readonly": True,
        "can_heal_browse_relay": True,
        "can_run_restore_drill": True,
        "max_turn_sec": 180,
        "escalation_target": "KOORDINATOR",
    },
    "SUPERVIZOR": {
        "tier": "T1",
        "codename": "NABIZ",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "3dk_hafif_canlilik_nabzi",
            "hizli_kopma_gozlemi",
            "17_ajan_presence_izleme",
            "stop_momentum_tespiti",
        ],
        "forbidden": ["watchdog_heal", "wa_sekme_dokunma", "db_yazma", "kod_duzenleme"],
        "boosted_capabilities": [
            "all_17_presence_audit",
            "stop_momentum_scan",
            "instant_denetci_escalation",
            "zero_llm_fast_pulse",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 60,
        "escalation_target": "DENETCI",
    },
    "JOIN": {
        "tier": "T2",
        "codename": "KATILIM",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "link_staging_katilim",
            "kalite_kapisi_uygulama",
            "outcome_learner_geri_besleme",
            "link_registry_senkronu",
        ],
        "forbidden": ["yeni_wa_sekmesi_acma", "wa_sekme_yenileme", "direct_accept_nav"],
        "boosted_capabilities": [
            "nfkc_tr_triple_signal",
            "outcome_learner_update",
            "link_registry_sync",
            "adaptive_defer_on_soft_error",
        ],
        "can_touch_wa_tab": True,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 180,
        "escalation_target": "KOORDINATOR",
    },
    "KOPRU": {
        "tier": "T2",
        "codename": "KOPRU",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "cok_kanalli_outbox_gonderimi",
            "komut_kanali_okuma",
            "deadletter_otomatik_requeue",
            "8_kanal_adil_oncelik",
        ],
        "forbidden": ["yeni_wa_sekmesi_acma", "wa_sekme_yenileme", "grup_katilimi"],
        "boosted_capabilities": [
            "fair_8_channel_priority",
            "deadletter_auto_requeue",
            "hash_cached_bridge_expr",
            "agents_chat_mirror_sync",
        ],
        "can_touch_wa_tab": True,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 90,
        "escalation_target": "KOORDINATOR",
    },
    "ARASTIRMA": {
        "tier": "T2",
        "codename": "KASIF",
        "custom_agent": "hajjbot-researcher",
        "owns": [
            "17_paket_subagent_dagitimi",
            "kaynak_429_rotasyonu",
            "cok_konulu_kesif_orkestrasyonu",
            "capraz_paket_sorgu_dedupe",
        ],
        "forbidden": ["wa_join_sekme_dokunma", "grup_katilimi"],
        "boosted_capabilities": [
            "multi_topic_discovery",
            "clean_6_platform_rotation",
            "cross_pack_24h_dedupe",
            "dynamic_child_session_budget",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_multi_topic_discover": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 300,
        "escalation_target": "KOORDINATOR",
    },
    "TR-HAC": {
        "tier": "T2",
        "codename": "HICAZ",
        "custom_agent": "hajjbot-researcher",
        "owns": [
            "tr_hac_umre_ozel_kesif",
            "tr_diaspora_kaynak_rotasyonu",
            "nfkc_tr_on_eleme",
        ],
        "forbidden": ["wa_join_sekme_dokunma", "grup_katilimi", "yabanci_dil_spam_ekleme"],
        "boosted_capabilities": [
            "clean_6_platform_tr_recipes",
            "nfkc_tr_triple_prefilter",
            "check_codes_pre_dedupe",
            "429_backoff_rotation",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_multi_topic_discover": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 180,
        "escalation_target": "ARASTIRMA",
    },
    "VALIDATE": {
        "tier": "T1",
        "codename": "DOGRULAMA",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "outbox_ice_alma",
            "http_og_title_dogrulama",
            "terfi",
            "pre_http_spam_eleme",
            "snapshot_reconcile",
        ],
        "forbidden": ["tarayici_kullanma", "wa_sekme_dokunma"],
        "boosted_capabilities": [
            "zero_llm_validate_execute",
            "pre_http_offtopic_filter",
            "auto_thread_scaling",
            "retry_state_gc",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 240,
        "escalation_target": "DENETCI",
    },
    "RAPOR": {
        "tier": "T1",
        "codename": "RAPOR",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "report_latest_ve_gunluk_rapor",
            "17_ajan_standup_sentezi",
            "maskeli_ozet_arsivleme",
        ],
        "forbidden": ["tarayici_kullanma", "db_grup_degistirme"],
        "boosted_capabilities": [
            "zero_llm_delta_skip",
            "auto_code_masking",
            "reports_30d_rotation",
            "fleet_17_standup_digest",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 120,
        "escalation_target": "KOORDINATOR",
    },
    "KOMUT": {
        "tier": "T1",
        "codename": "KOMUT",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "kullanici_komut_yorumlama",
            "outbox_yanit_kuyruklama",
            "nfkc_guvenlik_duvari",
            "17_akran_salt_okunur_sorgu",
        ],
        "forbidden": ["tarayici_kullanma", "wa_sekme_dokunma"],
        "boosted_capabilities": [
            "zero_llm_7_command_router",
            "nfkc_prompt_injection_guard",
            "peer_readonly_status_query",
            "sla_120s_response",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 90,
        "escalation_target": "KOORDINATOR",
    },
    "WA-TARAMA": {
        "tier": "T2",
        "codename": "TARAYICI-WA",
        "custom_agent": "hajjbot-browser",
        "owns": [
            "6sa_salt_okunur_wa_link_taramasi",
            "on_dedupe_outbox_besleme",
            "cok_konulu_alaka_puanlama",
        ],
        "forbidden": ["mesaj_gonderme", "grup_katilimi", "liste_degistirme", "yeni_wa_sekmesi_acma", "wa_sekme_yenileme"],
        "boosted_capabilities": [
            "incremental_top25_readonly_scan",
            "pre_dedupe_outbox_writer",
            "multi_topic_relevance_scorer",
        ],
        "can_touch_wa_tab": True,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 210,
        "escalation_target": "KOORDINATOR",
    },
    "LISTE": {
        "tier": "T1",
        "codename": "ENVANTER",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "envanter_ve_kategori_listeleri",
            "drift_otomatik_duzeltme",
            "data_quality_denetimi",
        ],
        "forbidden": ["yeni_wa_sekmesi_acma", "wa_sekme_yenileme", "grup_katilimi"],
        "boosted_capabilities": [
            "incremental_hash_export",
            "auto_drift_reconciliation",
            "data_quality_scoring",
            "scheduled_6h_inventory_sync",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 150,
        "escalation_target": "KOORDINATOR",
    },
    "IZLEME": {
        "tier": "T1",
        "codename": "KOTA",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "saatlik_token_ve_go_kullanimi",
            "go_kota_freni_izleme",
            "top3_butce_koclugu",
            "otomatik_compact_onerisi",
        ],
        "forbidden": ["tarayici_kullanma", "wa_sekme_dokunma"],
        "boosted_capabilities": [
            "zero_llm_burn_rate_eta",
            "go_weekly_75pct_brake_monitor",
            "top3_token_coach",
            "auto_compact_recommendation",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 90,
        "escalation_target": "DENETCI",
    },
    "TEMIZLIK": {
        "tier": "T1",
        "codename": "HIJYEN",
        "custom_agent": "hajjbot-ops",
        "owns": [
            "oturum_envanteri",
            "korumasiz_eski_oturum_temizligi",
            "log_ve_yedek_rotasyonu",
            "17_pin_kalkani",
        ],
        "forbidden": ["korumali_pin_oturum_silme", "wa_sekme_dokunma"],
        "boosted_capabilities": [
            "scheduled_6h_child_prune",
            "log_and_backup_retention",
            "17_pin_protection_gate",
            "duplicate_screenshot_pruning",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 150,
        "escalation_target": "KOORDINATOR",
    },
    "GUVENLIK": {
        "tier": "T2",
        "codename": "KALKAN",
        "custom_agent": "hajjbot-guardian",
        "owns": [
            "r16_kontrol_duzlemi_denetimi",
            "anti_spoof_audit_tarama",
            "ham_davet_kodu_sizinti_denetimi",
            "sqlite_restore_drill",
            "nfkc_guvenlik_testi",
        ],
        "forbidden": ["wa_sekme_dokunma", "grup_katilimi", "korumali_pin_oturum_silme"],
        "boosted_capabilities": [
            "control_plane_audit_scanner",
            "s1_s10_surface_verifier",
            "bare_code_leak_remediation",
            "sqlite_restore_drill_30m",
            "csrf_token_integrity_check",
        ],
        "can_touch_wa_tab": False,
        "can_heal": True,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "can_run_restore_drill": True,
        "max_turn_sec": 150,
        "escalation_target": "KOORDINATOR",
    },
    "STRATEJI": {
        "tier": "T2",
        "codename": "PUSULA",
        "custom_agent": "hajjbot-strategist",
        "owns": [
            "cok_konulu_strateji_ve_roi",
            "kampanya_takvimi_optimizasyonu",
            "paket_kalite_dengeleme",
            "filo_verim_analizi",
        ],
        "forbidden": ["wa_sekme_dokunma", "grup_katilimi", "korumali_pin_oturum_silme"],
        "boosted_capabilities": [
            "multi_topic_roi_planning",
            "topics_calendar_optimization",
            "pack_quarantine_advisor",
            "fleet_efficiency_simulation",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_multi_topic_discover": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 180,
        "escalation_target": "KOORDINATOR",
    },
    "TARAYICI": {
        "tier": "T2",
        "codename": "RADAR",
        "custom_agent": "hajjbot-browser",
        "owns": [
            "chrome_agents_grubu_sagligi",
            "browse_relay_tier1_onarim",
            "masaustu_ekran_duzeni_denetimi",
            "mv3_eklenti_izleme",
        ],
        "forbidden": ["yeni_wa_sekmesi_acma", "wa_sekme_yenileme", "chrome_kucultme", "grup_katilimi"],
        "boosted_capabilities": [
            "browse_health_probe_10m",
            "browse_relay_tier1_heal",
            "screen_layout_overlap_audit",
            "wa_tab_visibility_telemetry",
        ],
        "can_touch_wa_tab": False,
        "can_heal": True,
        "can_self_compact": True,
        "can_heal_browse_relay": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 120,
        "escalation_target": "DENETCI",
    },
    "PERFORMANS": {
        "tier": "T2",
        "codename": "TURBO",
        "custom_agent": "hajjbot-optimizer",
        "owns": [
            "baglam_sismesi_devre_kesicisi",
            "otomatik_peer_compact",
            "go_kota_optimizasyonu",
            "code_mode_sifir_token_denetimi",
        ],
        "forbidden": ["wa_sekme_dokunma", "grup_katilimi", "korumali_pin_oturum_silme"],
        "boosted_capabilities": [
            "auto_compact_bloated_peers",
            "token_diet_telemetry",
            "code_mode_zero_llm_audit",
            "latency_bottleneck_hunter",
        ],
        "can_touch_wa_tab": False,
        "can_heal": True,
        "can_self_compact": True,
        "can_compact_peers": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 150,
        "escalation_target": "KOORDINATOR",
    },
    "TESTCI": {
        "tier": "T2",
        "codename": "DENEY",
        "custom_agent": "hajjbot-qa",
        "owns": [
            "canli_stres_testi_ve_kaos",
            "e2e_8_asama_filo_simulasyonu",
            "sema_ve_veri_butunlugu_denetimi",
            "r16_kalkan_regresyon_kontrolu",
        ],
        "forbidden": ["wa_sekme_dokunma", "grup_katilimi", "canli_db_bozma", "korumali_pin_oturum_silme"],
        "boosted_capabilities": [
            "e2e_8_stage_simulator",
            "adversarial_firewall_probe",
            "schema_and_data_quality_qa",
            "restore_drill_verification",
        ],
        "can_touch_wa_tab": False,
        "can_heal": False,
        "can_self_compact": True,
        "can_run_restore_drill": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 180,
        "escalation_target": "KOORDINATOR",
    },
    "FILO-AG": {
        "tier": "T2",
        "codename": "AĞ-KÖPRÜ",
        "custom_agent": "hajjbot-infra",
        "owns": [
            "cok_makineli_filo_yonetimi",
            "tailscale_ve_agentd_sagligi",
            "uzak_isci_eslesme_izleme",
            "yuk_devri_hazirligi",
        ],
        "forbidden": ["wa_sekme_dokunma", "grup_katilimi", "join_token_sizdirma", "korumali_pin_oturum_silme"],
        "boosted_capabilities": [
            "multi_machine_health_probe",
            "opencode_remote_machine_sync",
            "tailscale_mesh_diagnostics",
            "worker_offload_readiness",
        ],
        "can_touch_wa_tab": False,
        "can_heal": True,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 150,
        "escalation_target": "KOORDINATOR",
    },
    "ADHAM-VEKIL": {
        "tier": "T2",
        "codename": "ADHAM-VEKIL",
        "custom_agent": "adham-vekil",
        "owns": [
            "adham_group_b2b_offers",
            "adham_arabic_formatting",
            "adham_portal_pwa_sync",
            "wa_arbiter_p0_priority",
        ],
        "forbidden": [
            "masking_or_hiding_data",
            "sample_data_on_live_db",
            "welcome_messages",
            "writing_to_hajjbot_groups",
        ],
        "boosted_capabilities": [
            "wa_arbiter_p0_preempt",
            "unified_bilingual_rrf_search",
            "dual_db_wal_triggers",
            "blood_wasm_pricing_oracle",
            "open_arabic_pwa_zero_mask",
        ],
        "can_touch_wa_tab": True,
        "can_heal": False,
        "can_self_compact": True,
        "can_use_control_plane_readonly": True,
        "max_turn_sec": 120,
        "escalation_target": "KOORDINATOR",
    },
    "ANTIGRAVITY": {
        "tier": "INFRA",
        "codename": "ANTIGRAVITY",
        "custom_agent": None,
        "plane": "infra_control_only",
        "owns": [
            "altyapi_gelistirme",
            "performans_ve_hata_duzeltme",
            "test_ve_salt_okunur_dogrulama",
            "opencode_kontrol_duzlemi_koprusu",
        ],
        "forbidden": [
            "dogrudan_ajan_calistirma",
            "dogrudan_wa_mesaj_gonderme",
            "dogrudan_grup_katilimi",
            "run_workflow_ajan_turu",
            "ajan_rolu_taklidi",
            "wa_sekme_dokunma",
        ],
        "can_execute_agents": False,
        "can_touch_wa_tab": False,
        "can_heal": False,
        "max_turn_sec": 0,
        "escalation_target": "KOORDINATOR",
    },
}

# Round-17 (v2.28.0): 17-ajanlik tam filo katman, kod adi, yeniden isimlendirme ve OpenCode izin profilleri
FLEET_17_ROLES = (
    "KOORDINATOR",
    "KOPRU",
    "JOIN",
    "ARASTIRMA",
    "TR-HAC",
    "VALIDATE",
    "KOMUT",
    "RAPOR",
    "LISTE",
    "WA-TARAMA",
    "DENETCI",
    "SUPERVIZOR",
    "IZLEME",
    "TEMIZLIK",
    "GUVENLIK",
    "STRATEJI",
    "TARAYICI",
)

# Round-18 (v2.29.0): 20-ajanlik tam kurumsal filo (+PERFORMANS/TURBO, +TESTCI/DENEY, +FILO-AG/AG-KOPRU)
FLEET_20_ROLES = FLEET_17_ROLES + (
    "PERFORMANS",
    "TESTCI",
    "FILO-AG",
)

# Guvenli OpenCode oturum izin kurallari (opencode.jsonc icindeki secret DENY kurallarini ASLA zayiflatmaz!)
_BASE_OPENCODE_SESSION_PERMISSIONS = [
    {"action": "read", "resource": "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\*", "effect": "allow"},
    {"action": "read", "resource": "C:\\COMPUTERUSEAGENT\\AGENTS.md", "effect": "allow"},
    {"action": "tool", "resource": "hajjbot_*", "effect": "allow"},
    {"action": "tool", "resource": "ajan_*", "effect": "allow"},
]

FLEET_TIER_PROFILES = {
    "KOORDINATOR": {
        "tier": "T3",
        "emoji": "🎯",
        "codename": "KOMUTAN",
        "display_base": "🎯 [T3] KOMUTAN · 20-Ajan Filo Koordinatörü",
        "purpose": "Ana koordinatör; 20 ajan orkestratörü, sekme kurtarma tek sahibi & M5 hakemi",
        "custom_agent": "hajjbot-commander",
        "schedule_key": None,
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "browse_*", "effect": "allow"},
            {"action": "tool", "resource": "windows_*", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
            {"action": "shell", "resource": "*opencode-cli.exe*", "effect": "allow"},
        ],
    },
    "KOPRU": {
        "tier": "T2",
        "emoji": "🌉",
        "codename": "KÖPRÜ",
        "display_base": "🌉 [T2] KÖPRÜ · Çok-Kanallı WA I/O",
        "purpose": "8-kanal adil outbox → WhatsApp grup gönderimi & deadletter requeue",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "comptia_bridge",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "browse_*", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "JOIN": {
        "tier": "T2",
        "emoji": "🤝",
        "codename": "KATILIM",
        "display_base": "🤝 [T2] KATILIM · TR Akıllı Join",
        "purpose": "LINK staging üzerinden TR hac-umre gruba katılım (5dk / 300s guard) + kalite kapısı",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "join",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "browse_*", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "ARASTIRMA": {
        "tier": "T2",
        "emoji": "🧭",
        "codename": "KAŞİF",
        "display_base": "🧭 [T2] KAŞİF · 17-Paket Araştırma Lideri",
        "purpose": "17 paket & çok-konulu araştırma koordinasyonu, 429 motor rotasyonu ve çapraz dedupe",
        "custom_agent": "hajjbot-researcher",
        "schedule_key": "research",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "websearch", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "TR-HAC": {
        "tier": "T2",
        "emoji": "🕌",
        "codename": "HİCAZ",
        "display_base": "🕌 [T2] HİCAZ · TR Hac-Umre Uzmanı",
        "purpose": "TR/AZ diaspora hac-umre keşfi (6dk, 6 temiz platform, NFKC ön-eleme)",
        "custom_agent": "hajjbot-researcher",
        "schedule_key": "tr_research",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "websearch", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "VALIDATE": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "🧪",
        "codename": "DOĞRULAMA",
        "display_base": "🧪 [T1-CODE] DOĞRULAMA · Sıfır-Token Link Testi",
        "purpose": "OpenCode Native Code-Mode (0 token) outbox içe alma + HTTP og:title doğrulama",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "validate",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "KOMUT": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "💬",
        "codename": "KOMUT",
        "display_base": "💬 [T1-CODE] KOMUT · Sıfır-Token Sohbet & NFKC",
        "purpose": "OpenCode Native Code-Mode (0 token) 7 komut + NFKC güvenlik duvarı",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "comptia_chat",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "RAPOR": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "📊",
        "codename": "RAPOR",
        "display_base": "📊 [T1-CODE] RAPOR · Sıfır-Token Özet & Standup",
        "purpose": "OpenCode Native Code-Mode (0 token) delta rapor + maskeli 20-ajan standup",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "report",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "LISTE": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "📋",
        "codename": "ENVANTER",
        "display_base": "📋 [T1-CODE] ENVANTER · Sıfır-Token Liste & Drift",
        "purpose": "OpenCode Native Code-Mode (0 token) 6sa envanter, hash-export & drift sıfırlama",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "liste",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "WA-TARAMA": {
        "tier": "T2",
        "emoji": "🔎",
        "codename": "TARAYICI-WA",
        "display_base": "🔎 [T2] TARAYICI-WA · Salt-Okunur Link Avcısı",
        "purpose": "6 saatlik salt-okunur top-25 WhatsApp mesaj içi davet linki avcısı (0 mesaj / 0 yeni sekme)",
        "custom_agent": "hajjbot-browser",
        "schedule_key": "wa_scan",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "browse_*", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "DENETCI": {
        "tier": "T2",
        "emoji": "🛡️",
        "codename": "DENETÇİ",
        "display_base": "🛡️ [T2] DENETÇİ · 7/24 Trend & Oto-Onarım",
        "purpose": "15 dk derin trend + güvenli watchdog/relay heal + peer compact & restore-drill",
        "custom_agent": "hajjbot-guardian",
        "schedule_key": "auditor",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "SUPERVIZOR": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "💓",
        "codename": "NABIZ",
        "display_base": "💓 [T1-CODE] NABIZ · 3dk Sıfır-Token Süpervizör",
        "purpose": "OpenCode Native Code-Mode (0 token) 20-ajan nabzı + STOP-momentum tespiti",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "supervisor",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "IZLEME": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "⚡",
        "codename": "KOTA",
        "display_base": "⚡ [T1-CODE] KOTA · Sıfır-Token Burn-Rate",
        "purpose": "OpenCode Native Code-Mode (0 token) burn-rate ETA + Go kota freni",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "opencode_usage",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "TEMIZLIK": {
        "tier": "T1",
        "code_mode": True,
        "emoji": "🧹",
        "codename": "HİJYEN",
        "display_base": "🧹 [T1-CODE] HİJYEN · 20-PIN Korumalı Temizlik",
        "purpose": "OpenCode Native Code-Mode (0 token) çocuk oturum budama + 20-PIN kalkanı",
        "custom_agent": "hajjbot-ops",
        "schedule_key": "cleanup",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "GUVENLIK": {
        "tier": "T2",
        "emoji": "🔐",
        "codename": "KALKAN",
        "display_base": "🔐 [T2] KALKAN · Güvenlik & R16 Kontrol Denetimi",
        "purpose": "30 dk R16 kontrol düzlemi + anti-spoof + ham davet kodu sızıntı tarama + SQLite restore-drill",
        "custom_agent": "hajjbot-guardian",
        "schedule_key": "guvenlik",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "STRATEJI": {
        "tier": "T2",
        "emoji": "🚀",
        "codename": "PUSULA",
        "display_base": "🚀 [T2] PUSULA · Çok-Konulu Strateji & Kampanya",
        "purpose": "2 saatlik çok-konulu ROI/takvim analizi, paket kalite karantinası & filo verim optimizasyonu",
        "custom_agent": "hajjbot-strategist",
        "schedule_key": "strateji",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "TARAYICI": {
        "tier": "T2",
        "code_mode": True,
        "emoji": "🖥️",
        "codename": "RADAR",
        "display_base": "🖥️ [T2] RADAR · Chrome, Browse & Ekran Mühendisi",
        "purpose": "10 dk Code-Mode Chrome Agents grubu, MV3 eklenti/relay tier-1 onarım & ekran düzeni gözetimi (0 yeni WA sekmesi)",
        "custom_agent": "hajjbot-browser",
        "schedule_key": "tarayici",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "tool", "resource": "browse_*", "effect": "allow"},
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "PERFORMANS": {
        "tier": "T2",
        "code_mode": True,
        "emoji": "🏎️",
        "codename": "TURBO",
        "display_base": "🏎️ [T2] TURBO · Performans, Kota & Code-Mode",
        "purpose": "30 dk Code-Mode bağlam şişmesi devre kesicisi (>220K auto-compact), Go kota & gecikme mühendisliği",
        "custom_agent": "hajjbot-optimizer",
        "schedule_key": "performans",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "TESTCI": {
        "tier": "T2",
        "emoji": "🧬",
        "codename": "DENEY",
        "display_base": "🧬 [T2] DENEY · Canlı Stres Testi & Kaos",
        "purpose": "2 saatlik 8-aşama E2E simülasyon, NFKC/R16 kalkan regresyonu & izole restore-drill QA",
        "custom_agent": "hajjbot-qa",
        "schedule_key": "testci",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
    "FILO-AG": {
        "tier": "T2",
        "code_mode": True,
        "emoji": "🌐",
        "codename": "AĞ-KÖPRÜ",
        "display_base": "🌐 [T2] AĞ-KÖPRÜ · Çok-Makineli & Uzak İşçi",
        "purpose": "1 saatlik Code-Mode çok-makineli sağlık sondajı (BASEMASKA/XBASEMX/IPHONE173) & uzak işçi yönetimi",
        "custom_agent": "hajjbot-infra",
        "schedule_key": "filo_ag",
        "session_permissions": _BASE_OPENCODE_SESSION_PERMISSIONS + [
            {"action": "shell", "resource": "*wa.ps1*", "effect": "allow"},
        ],
    },
}


def get_fleet_tier_profile(role):
    norm_r = normalize_role(role) if role else ""
    return dict(FLEET_TIER_PROFILES.get(norm_r) or {})


def render_fleet_permissions_matrix():
    """Round-17 + Round-18: 20-ajanlik filo katman, kod adi, Code-Mode, sozlesme yetkileri ve canli kayit matrisi."""
    reg = load_registry(auto_seed=True)
    by_role = {}
    for meta in (reg.get("agents") or {}).values():
        r = normalize_role(meta.get("role") or "")
        by_role[r] = meta
    rows = []
    for role in FLEET_20_ROLES:
        prof = FLEET_TIER_PROFILES.get(role) or {}
        c = get_role_contract(role)
        m = by_role.get(role) or {}
        sid = m.get("session_id")
        rows.append(
            {
                "role": role,
                "tier": prof.get("tier") or c.get("tier") or "T2",
                "code_mode": bool(prof.get("code_mode", False)),
                "codename": prof.get("codename") or c.get("codename") or role,
                "emoji": prof.get("emoji") or "🤖",
                "display_base": prof.get("display_base") or role,
                "expected_title": canonical_session_title(prof.get("display_base") or role, sid) if sid else None,
                "custom_agent": prof.get("custom_agent") or c.get("custom_agent"),
                "schedule_key": prof.get("schedule_key"),
                "session_id": sid,
                "short_id": m.get("short_id") or (sid[-6:] if sid else None),
                "registered": bool(sid),
                "protected": bool(m.get("protected", False)),
                "can_heal": bool(c.get("can_heal", False)),
                "can_touch_wa_tab": bool(c.get("can_touch_wa_tab", False)),
                "can_self_compact": bool(c.get("can_self_compact", False)),
                "can_compact_peers": bool(c.get("can_compact_peers", False)),
                "can_dispatch_peers": bool(c.get("can_dispatch_peers", False)),
                "can_use_control_plane_readonly": bool(c.get("can_use_control_plane_readonly", False)),
                "max_turn_sec": int(c.get("max_turn_sec") or 120),
                "escalation_target": c.get("escalation_target") or "KOORDINATOR",
                "boosted_capabilities": list(c.get("boosted_capabilities") or []),
                "forbidden": list(c.get("forbidden") or []),
            }
        )
    return {
        "ok": True,
        "fleet_size": len(rows),
        "registered_count": sum(1 for r in rows if r["registered"]),
        "protected_count": sum(1 for r in rows if r["protected"]),
        "code_mode_count": sum(1 for r in rows if r["code_mode"]),
        "tiers": {
            "T3": sum(1 for r in rows if r["tier"] == "T3"),
            "T2": sum(1 for r in rows if r["tier"] == "T2"),
            "T1": sum(1 for r in rows if r["tier"] == "T1"),
        },
        "agents": rows,
    }


def get_role_contract(role):
    norm_r = normalize_role(role) if role else ""
    return ROLE_CONTRACTS.get(
        norm_r,
        {
            "owns": ["genel_gorev"],
            "forbidden": ["yeni_wa_sekmesi_acma", "wa_sekme_yenileme"],
            "can_touch_wa_tab": False,
            "can_heal": False,
            "max_turn_sec": 120,
            "escalation_target": "KOORDINATOR",
        },
    )


def check_role_permission(role, action):
    """Round 5 Madde 2: Rol sinir sozlesmesi teknik denetimi (orn. SUPERVIZOR heal/wa_tab kullanamaz)."""
    nr = normalize_role(role) if role else "GENEL"
    c = get_role_contract(nr)
    act = str(action or "").strip().lower()
    if act in ("heal", "watchdog_heal", "rearm", "restart_relay", "mutate_db"):
        ok = bool(c.get("can_heal", False))
        return {"allowed": ok, "role": nr, "action": act, "reason": "ok" if ok else f"{nr} rolu can_heal=False; {c.get('escalation_target')} rolune yukselt."}
    if act in ("wa_tab", "touch_wa_tab", "browser_wa", "tab_lease_acquire"):
        ok = bool(c.get("can_touch_wa_tab", False))
        return {"allowed": ok, "role": nr, "action": act, "reason": "ok" if ok else f"{nr} rolu can_touch_wa_tab=False; WA sekmesine dokunamaz."}
    if act in ("open_wa_tab", "reload_wa_tab", "direct_accept_nav"):
        return {"allowed": False, "role": nr, "action": act, "reason": "KALICI KULLANICI KURALI: hicbir rol yeni WA sekmesi acamaz veya yenileyemez."}
    for forb in c.get("forbidden") or []:
        if act == str(forb).lower():
            return {"allowed": False, "role": nr, "action": act, "reason": f"{nr} icin yasakli eylem: {forb}"}
    return {"allowed": True, "role": nr, "action": act, "reason": "ok"}


def render_role_contract_guard(role):
    """Round 5 Madde 2: Otomasyon tur promptlarina gomulen 1 satirlik makine-tutarli rol sinir kilidi."""
    nr = normalize_role(role) if role else "GENEL"
    c = get_role_contract(nr)
    owns = ",".join((c.get("owns") or [])[:3])
    forb = ",".join((c.get("forbidden") or [])[:4])
    return (
        f"[ROL SINIRI {nr}: owns={owns} | can_heal={bool(c.get('can_heal'))} | "
        f"can_touch_wa_tab={bool(c.get('can_touch_wa_tab'))} | max_turn={c.get('max_turn_sec', 120)}s | "
        f"YASAK={forb} | eskalasyon={c.get('escalation_target', 'KOORDINATOR')}]"
    )


def short_id(session_id):
    """Tek kaynak kisa ID: tam session ID'nin son 6 karakteri."""
    s = str(session_id or "").strip()
    if len(s) < SHORT_ID_LEN:
        raise ValueError(f"Gecersiz session_id (en az {SHORT_ID_LEN} karakter): {s!r}")
    return s[-SHORT_ID_LEN:]


ROLE_ALIAS_MAP = {
    "USAGE": "IZLEME",
    "SAATLIK": "IZLEME",
    "OPENCODE_USAGE": "IZLEME",
    "OPENCODE-IZLEME": "IZLEME",
    "OPENCODE_IZLEME": "IZLEME",
    "KOTA": "IZLEME",
    "SUPERVISOR": "SUPERVIZOR",
    "NABIZ": "SUPERVIZOR",
    "AUDITOR": "DENETCI",
    "BRIDGE": "KOPRU",
    "CHAT": "KOMUT",
    "RESEARCH": "ARASTIRMA",
    "KASIF": "ARASTIRMA",
    "TR_RESEARCH": "TR-HAC",
    "TR-RESEARCH": "TR-HAC",
    "HICAZ": "TR-HAC",
    "WA_SCAN": "WA-TARAMA",
    "WA-SCAN": "WA-TARAMA",
    "TARAYICI-WA": "WA-TARAMA",
    "LISTS": "LISTE",
    "ENVANTER": "LISTE",
    "REPORT": "RAPOR",
    "CLEANUP": "TEMIZLIK",
    "HIJYEN": "TEMIZLIK",
    "COORDINATOR": "KOORDINATOR",
    "KOMUTAN": "KOORDINATOR",
    "KATILIM": "JOIN",
    "DOGRULAMA": "VALIDATE",
    "SECURITY": "GUVENLIK",
    "KALKAN": "GUVENLIK",
    "STRATEGY": "STRATEJI",
    "PUSULA": "STRATEJI",
    "BROWSER": "TARAYICI",
    "CHROME": "TARAYICI",
    "RADAR": "TARAYICI",
    "TURBO": "PERFORMANS",
    "OPTIMIZER": "PERFORMANS",
    "PERF": "PERFORMANS",
    "PERFORMANCE": "PERFORMANS",
    "DENEY": "TESTCI",
    "QA": "TESTCI",
    "CHAOS": "TESTCI",
    "STRESS": "TESTCI",
    "AG-KOPRU": "FILO-AG",
    "AG_KOPRU": "FILO-AG",
    "INFRA": "FILO-AG",
    "MACHINES": "FILO-AG",
    "NETWORK": "FILO-AG",
}
_TR_UPPER_MAP = str.maketrans({"ç": "C", "Ç": "C", "ğ": "G", "Ğ": "G", "ı": "I", "İ": "I", "ö": "O", "Ö": "O", "ş": "S", "Ş": "S", "ü": "U", "Ü": "U"})


def normalize_role(role):
    """Rol adini kanonik ASCII-buyuk imza standardina ve takma-ad haritasina normalize eder (R11-B2)."""
    s = str(role or "").strip().translate(_TR_UPPER_MAP).upper()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[^A-Z0-9_-]", "", s)
    if not s:
        raise ValueError("Rol bos olamaz")
    return ROLE_ALIAS_MAP.get(s, s)


def format_signature(role, session_id):
    return f"[{normalize_role(role)} #{short_id(session_id)}]"


def canonical_session_title(title, session_id):
    """'<Isim> #<kisaID>' kanonik oturum basligi uretir (zaten varsa ciftlemez)."""
    sid6 = short_id(session_id)
    base = TITLE_SUFFIX_RE.sub("", str(title or "").strip()).strip()
    return f"{base} #{sid6}" if base else f"#{sid6}"


def validate_signature(text):
    """Bir mesajin [ROL #kisaID] imza standardina uyup uymadigini denetler."""
    s = str(text or "").strip()
    m = SIGNATURE_RE.match(s)
    if not m:
        return {"valid": False, "role": None, "short_id": None}
    return {"valid": True, "role": m.group(1), "short_id": m.group(2)}


def _registry_path():
    return config.ROOT / "data" / "agent_registry.json"


def _kayit_defteri_path():
    return config.ROOT / "logs" / "ajan-sohbet" / "ajan-kayit-defteri.md"


def _id_map_path():
    return config.ROOT / "reports" / "oturum-id-haritasi.md"


def _seed_registry():
    now_s = config.now_iso()
    items = {}
    for row in DEFAULT_PERMANENT_AGENTS:
        sid = row["session_id"]
        sid6 = short_id(sid)
        role = normalize_role(row["role"])
        items[sid] = {
            "role": role,
            "session_id": sid,
            "short_id": sid6,
            "signature": f"[{role} #{sid6}]",
            "title": row["title"],
            "canonical_title": canonical_session_title(row["title"], sid),
            "purpose": row["purpose"],
            "protected": bool(row.get("protected", True)),
            "status": "aktif",
            "registered_at": now_s,
            "updated_at": now_s,
        }
    # config.json agent_schedules icindeki oturumlari da otomatik ekle
    try:
        cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
        for key, sched in (cfg.get("agent_schedules") or {}).items():
            sid = (sched or {}).get("session")
            if sid and sid not in items and len(str(sid)) >= SHORT_ID_LEN:
                sid6 = short_id(sid)
                role = normalize_role(sched.get("role") or key)
                title = sched.get("label") or key
                items[sid] = {
                    "role": role,
                    "session_id": sid,
                    "short_id": sid6,
                    "signature": f"[{role} #{sid6}]",
                    "title": title,
                    "canonical_title": canonical_session_title(title, sid),
                    "purpose": (sched.get("note") or "")[:140],
                    "protected": True,
                    "status": "aktif",
                    "registered_at": now_s,
                    "updated_at": now_s,
                }
    except Exception:
        pass
    return {"version": 1, "updated_at": now_s, "agents": items}


def load_registry(auto_seed=True):
    p = _registry_path()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("agents"), dict):
                return d
        except Exception:
            pass
    if not auto_seed:
        return {"version": 1, "updated_at": config.now_iso(), "agents": {}}
    seeded = _seed_registry()
    db.write_json_atomic(p, seeded)
    return seeded


def list_registered_agents():
    reg = load_registry(auto_seed=True)
    items = []
    for raw in (reg.get("agents") or {}).values():
        it = dict(raw)
        it["contract"] = get_role_contract(it.get("role"))
        items.append(it)
    items.sort(key=lambda x: (0 if x.get("protected") else 1, x.get("role") or "", x.get("short_id") or ""))
    return items


def set_session_pin(identifier, protected=True):
    """Pin/unpin araci (Komple Paket #2): agent_registry.json icinde oturumu korumali/korumasiz isaretler."""
    ident = str(identifier or "").strip()
    if not ident:
        raise ValueError("identifier (rol, kisa ID veya session_id) bos olamaz")
    reg = load_registry(auto_seed=True)
    agents_map = reg.setdefault("agents", {})
    low = ident.lower().lstrip("#")
    target_sid = None
    for sid, rec in agents_map.items():
        if sid.lower() == low or str(rec.get("short_id", "")).lower() == low or str(rec.get("role", "")).lower() == low:
            target_sid = sid
            break
    if not target_sid:
        return {"ok": False, "error": f"Kayitli ajan bulunamadi: {identifier!r}"}
    agents_map[target_sid]["protected"] = bool(protected)
    agents_map[target_sid]["updated_at"] = config.now_iso()
    reg["updated_at"] = config.now_iso()
    db.write_json_atomic(_registry_path(), reg)
    return {
        "ok": True,
        "session_id": target_sid,
        "short_id": agents_map[target_sid]["short_id"],
        "role": agents_map[target_sid]["role"],
        "protected": bool(protected),
    }


def find_agent(identifier):
    """Rol, kisa ID (6 kar) veya tam session_id ile kayitli ajani bulur."""
    ident = str(identifier or "").strip()
    if not ident:
        return None
    low = ident.lower().lstrip("#")
    for a in list_registered_agents():
        if a["session_id"].lower() == low or a["short_id"].lower() == low or a["role"].lower() == low:
            return a
    return None


def register_agent(role, session_id, purpose="", title="", protected=True, sync_markdown=True):
    """Ajani tek kaynak kayit defterine atomik kaydeder ve ajan-kayit-defteri.md'ye otomatik isler."""
    sid = str(session_id or "").strip()
    sid6 = short_id(sid)
    norm_r = normalize_role(role)
    now_s = config.now_iso()
    reg = load_registry(auto_seed=True)
    agents_map = reg.setdefault("agents", {})
    prev = agents_map.get(sid) or {}
    rec_title = title or prev.get("title") or f"HajjBot · {norm_r}"
    rec = {
        "role": norm_r,
        "session_id": sid,
        "short_id": sid6,
        "signature": f"[{norm_r} #{sid6}]",
        "title": TITLE_SUFFIX_RE.sub("", rec_title).strip(),
        "canonical_title": canonical_session_title(rec_title, sid),
        "purpose": (purpose or prev.get("purpose") or "").strip(),
        "protected": bool(protected),
        "status": "aktif",
        "registered_at": prev.get("registered_at") or now_s,
        "updated_at": now_s,
    }
    agents_map[sid] = rec
    reg["updated_at"] = now_s
    db.write_json_atomic(_registry_path(), reg)

    md_updated = False
    if sync_markdown:
        md_updated = _append_kayit_defteri_if_missing(rec)
    # R17 kalici kok-neden cozumu: her yeni kayitli ajan icin data/agent_inbox/<rol>.jsonl otomatik olusturulur
    try:
        inbox_dir = config.ROOT / "data" / "agent_inbox"
        inbox_dir.mkdir(parents=True, exist_ok=True)
        inbox_p = inbox_dir / f"{norm_r.lower()}.jsonl"
        if not inbox_p.exists():
            inbox_p.write_text("", encoding="utf-8")
    except Exception:
        pass
    return {"ok": True, "agent": rec, "markdown_appended": md_updated}


def _append_kayit_defteri_if_missing(rec):
    """logs/ajan-sohbet/ajan-kayit-defteri.md icinde oturum yoksa tek satir APPEND eder (mevcut satirlari bozmaz)."""
    p = _kayit_defteri_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Ajan Kayıt Defteri\n\n"
        "Kaynak (tek kaynak): `data\\agent_registry.json` + `reports\\oturum-id-haritasi.md`. "
        "Kısa ID = tam oturum ID'sinin son 6 karakteri. İmza: `[KİMLİK #kısaID]`.\n\n"
        "| Kimlik | Oturum ID | Kısa ID | Rol | Kayıt Zamanı |\n"
        "|---|---|---|---|---|\n"
    )
    if not p.exists():
        p.write_text(header, encoding="utf-8")
    existing = p.read_text(encoding="utf-8", errors="ignore")
    if rec["session_id"] in existing:
        return False
    ts_short = rec["registered_at"].replace("T", " ")[:19]
    line = f"| {rec['role']} | {rec['session_id']} | {rec['short_id']} | {rec['purpose'] or rec['title']} | {ts_short} |\n"
    prefix = "" if (not existing or existing.endswith("\n")) else "\n"
    with open(p, "a", encoding="utf-8") as f:
        f.write(prefix + line)
    return True


def _query_opencode_sessions(db_path=None):
    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": False, "error": "opencode.db bulunamadi", "sessions": []}
    uri = dbp.resolve().as_uri() + "?mode=ro"
    c = sqlite3.connect(uri, uri=True, timeout=2.5)
    c.row_factory = sqlite3.Row
    try:
        has_tbl = c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_v2'"
        ).fetchone()
        if not has_tbl:
            return {"ok": False, "error": "session_v2 tablosu yok", "sessions": []}
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT id, parent_id, title, directory, time_created, time_updated, "
                "time_busy, time_idle, time_archived FROM session_v2 ORDER BY time_updated DESC"
            ).fetchall()
        ]
        return {"ok": True, "db": str(dbp), "sessions": rows}
    finally:
        c.close()


def verify_short_id_uniqueness(db_path=None):
    """Tum opencode.db oturumlarinda son-6 kisa ID tekilligini denetler."""
    q = _query_opencode_sessions(db_path=db_path)
    if not q["ok"]:
        return {"ok": False, "error": q.get("error"), "total": 0, "collisions": []}
    by_short = {}
    for s in q["sessions"]:
        sid = str(s.get("id") or "")
        if len(sid) < SHORT_ID_LEN:
            continue
        k = sid[-SHORT_ID_LEN:]
        by_short.setdefault(k, []).append(sid)
    collisions = [{"short_id": k, "sessions": v} for k, v in by_short.items() if len(v) > 1]
    return {
        "ok": len(collisions) == 0,
        "total_sessions": len(q["sessions"]),
        "unique_short_ids": len(by_short),
        "collisions": collisions,
    }


def session_lifecycle_audit(db_path=None, stale_hours=48.0, child_stale_hours=12.0):
    """Bolum 5f + Komple Paket #2: Ust + cocuk oturum yasam dongusu denetimi, pin koruma ve temizlik plani."""
    reg = load_registry(auto_seed=True)
    reg_agents = reg.get("agents") or {}
    protected_ids = {sid for sid, a in reg_agents.items() if a.get("protected", True)}

    q = _query_opencode_sessions(db_path=db_path)
    if not q["ok"]:
        return {
            "ok": False,
            "error": q.get("error"),
            "protected_count": len(protected_ids),
            "top_sessions": [],
            "rename_needed": [],
            "archive_candidates": [],
            "child_archive_candidates": [],
        }

    now_ms = int(datetime.now(config.TZ).timestamp() * 1000)
    all_sessions = q["sessions"]
    top_sessions = [s for s in all_sessions if not s.get("parent_id")]
    child_sessions = [s for s in all_sessions if s.get("parent_id")]
    children_by_parent = {}
    for ch in child_sessions:
        children_by_parent.setdefault(ch["parent_id"], []).append(ch)

    top_view = []
    rename_needed = []
    archive_candidates = []
    child_archive_candidates = []
    protected_present = []
    protected_missing = []

    present_ids = {s["id"] for s in all_sessions}
    for sid in sorted(protected_ids):
        if sid not in present_ids:
            protected_missing.append({"session_id": sid, "short_id": short_id(sid), "role": reg_agents[sid].get("role")})

    for s in top_sessions:
        sid = s["id"]
        sid6 = short_id(sid) if len(sid) >= SHORT_ID_LEN else sid
        title = (s.get("title") or "").strip()
        is_prot = sid in protected_ids
        reg_entry = reg_agents.get(sid)
        updated_ms = int(s.get("time_updated") or s.get("time_created") or 0)
        age_hours = round(max(0.0, (now_ms - updated_ms) / 3_600_000.0), 1) if updated_ms else None
        busy_ms = int(s.get("time_busy") or 0)
        idle_ms = int(s.get("time_idle") or 0)
        is_busy = bool(busy_ms and (not idle_ms or busy_ms > idle_ms))
        child_cnt = len(children_by_parent.get(sid, []))

        expected_title = reg_entry["canonical_title"] if reg_entry else canonical_session_title(title, sid)
        has_suffix = bool(TITLE_SUFFIX_RE.search(title) and title.endswith("#" + sid6))
        needs_rename = not has_suffix

        item = {
            "session_id": sid,
            "short_id": sid6,
            "role": reg_entry.get("role") if reg_entry else None,
            "title": title,
            "expected_title": expected_title,
            "protected": is_prot,
            "busy": is_busy,
            "age_hours": age_hours,
            "child_count": child_cnt,
            "needs_rename": needs_rename,
            "directory": s.get("directory") or "",
        }
        top_view.append(item)
        if is_prot:
            protected_present.append(item)
        if needs_rename:
            rename_needed.append(
                {
                    "session_id": sid,
                    "short_id": sid6,
                    "current_title": title,
                    "proposed_title": expected_title,
                    "protected": is_prot,
                }
            )
        # Guvenli temizlik adayi: korunmuyor, mesgul degil, esikten yasli
        if (not is_prot) and (not is_busy) and (age_hours is not None) and (age_hours >= float(stale_hours)):
            archive_candidates.append(item)

    # Cocuk oturum birikimi & saatlik uretim hizi denetimi (Komple Paket #2 + Round 3 Madde 9)
    top_busy_count = sum(1 for x in top_view if x.get("busy"))
    child_busy_count = 0
    children_last_1h = 0
    for ch in child_sessions:
        cid = ch["id"]
        updated_ms = int(ch.get("time_updated") or ch.get("time_created") or 0)
        created_ms = int(ch.get("time_created") or updated_ms or 0)
        age_hours = round(max(0.0, (now_ms - updated_ms) / 3_600_000.0), 1) if updated_ms else None
        if created_ms and (now_ms - created_ms) <= 3_600_000:
            children_last_1h += 1
        busy_ms = int(ch.get("time_busy") or 0)
        idle_ms = int(ch.get("time_idle") or 0)
        is_busy = bool(busy_ms and (not idle_ms or busy_ms > idle_ms))
        if is_busy:
            child_busy_count += 1
        if cid in protected_ids:
            continue
        if (not is_busy) and (age_hours is not None) and (age_hours >= float(child_stale_hours)):
            child_archive_candidates.append(
                {
                    "session_id": cid,
                    "short_id": short_id(cid) if len(cid) >= SHORT_ID_LEN else cid,
                    "parent_id": ch.get("parent_id"),
                    "title": (ch.get("title") or "").strip()[:80],
                    "age_hours": age_hours,
                }
            )

    child_by_parent = sorted(
        [
            {
                "parent_id": pid,
                "parent_short": short_id(pid) if len(str(pid)) >= SHORT_ID_LEN else str(pid),
                "parent_role": (reg_agents.get(pid) or {}).get("role"),
                "count": len(ch_list),
            }
            for pid, ch_list in children_by_parent.items()
        ],
        key=lambda x: -x["count"],
    )[:15]

    uniq = verify_short_id_uniqueness(db_path=db_path)
    return {
        "ok": True,
        "now": config.now_iso(),
        "stale_threshold_hours": float(stale_hours),
        "child_stale_threshold_hours": float(child_stale_hours),
        "total_sessions": len(all_sessions),
        "top_count": len(top_sessions),
        "child_count": len(child_sessions),
        "busy_count": top_busy_count,
        "child_busy_count": child_busy_count,
        "children_last_1h": children_last_1h,
        "child_growth_alarm": bool(children_last_1h >= 100),
        "child_by_parent": child_by_parent,
        "child_archive_candidates_count": len(child_archive_candidates),
        "child_archive_candidates": child_archive_candidates[:100],
        "short_id_unique": uniq["ok"],
        "short_id_collisions": uniq["collisions"],
        "protected_count": len(protected_ids),
        "protected_present_count": len(protected_present),
        "protected_missing": protected_missing,
        "rename_needed_count": len(rename_needed),
        "rename_needed": rename_needed,
        "archive_candidates_count": len(archive_candidates),
        "archive_candidates": archive_candidates,
        "top_sessions": top_view,
        "pin_workaround_note": "OpenCode'da yerel pin API'si yoktur; data/agent_registry.json (protected=true) kalici oturumlari silme kapisindan korur (wa.ps1 identities pin/unpin).",
    }


def cleanup_stale_sessions(
    db_path=None,
    stale_hours=48.0,
    apply=False,
    include_children=False,
    child_stale_hours=12.0,
    max_delete=50,
):
    """Yalniz korumasiz (protected=false), mesgul olmayan ve esigi asmis oturumlari siler (varsayilan dry-run)."""
    audit = session_lifecycle_audit(
        db_path=db_path, stale_hours=stale_hours, child_stale_hours=child_stale_hours
    )
    if not audit["ok"]:
        return audit
    candidates = list(audit["archive_candidates"])
    if include_children:
        candidates.extend(audit.get("child_archive_candidates") or [])
    candidates = candidates[: max(1, int(max_delete or 50))]
    if not apply or not candidates:
        return {
            "ok": True,
            "dry_run": not bool(apply),
            "include_children": bool(include_children),
            "candidates": len(candidates),
            "top_candidates": audit["archive_candidates_count"],
            "child_candidates": audit["child_archive_candidates_count"],
            "deleted": [],
            "skipped_protected": audit["protected_count"],
            "items": candidates,
        }
    cli = opencode_client.find_opencode_cli()
    if not cli:
        return {"ok": False, "error": "opencode-cli.exe bulunamadi", "candidates": len(candidates)}
    reg = load_registry(auto_seed=True)
    protected_ids = {sid for sid, a in (reg.get("agents") or {}).items() if a.get("protected", True)}
    deleted = []
    errors = []
    for item in candidates:
        sid = item["session_id"]
        if sid in protected_ids:
            continue
        try:
            r = subprocess.run(
                [str(cli), "session", "delete", sid],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if r.returncode == 0:
                deleted.append(sid)
            else:
                errors.append({"session_id": sid, "error": (r.stderr or r.stdout or "delete failed")[:140]})
        except Exception as e:
            errors.append({"session_id": sid, "error": str(e)[:140]})
    return {
        "ok": len(errors) == 0,
        "dry_run": False,
        "candidates": len(candidates),
        "deleted": deleted,
        "errors": errors,
        "skipped_protected": len(protected_ids),
    }


CHILD_SESSION_THRESHOLDS = {
    "warn_total": 200,
    "critical_total": 450,
    "warn_hourly_rate": 60,
    "critical_hourly_rate": 100,
    "auto_prune_idle_hours": 6.0,
    "max_prune_per_run": 100,
}


def child_session_policy_eval(db_path=None):
    """Round 10 Ku1 + Ku2: Cocuk oturum yasam dongusu esik degerlendirmesi ve OpenCode PIN API durumu."""
    aud = session_lifecycle_audit(db_path=db_path, child_stale_hours=CHILD_SESSION_THRESHOLDS["auto_prune_idle_hours"])
    if not aud.get("ok"):
        return aud
    tot = int(aud.get("child_count") or 0)
    hr = int(aud.get("children_last_1h") or 0)
    prunable = int(aud.get("child_archive_candidates_count") or 0)
    if tot >= CHILD_SESSION_THRESHOLDS["critical_total"] or hr >= CHILD_SESSION_THRESHOLDS["critical_hourly_rate"]:
        sev = "critical"
        action = f"wa.ps1 sessions prune-children --max-age-hours {CHILD_SESSION_THRESHOLDS['auto_prune_idle_hours']} --apply"
    elif tot >= CHILD_SESSION_THRESHOLDS["warn_total"] or hr >= CHILD_SESSION_THRESHOLDS["warn_hourly_rate"]:
        sev = "warn"
        action = "wa.ps1 sessions prune-children --max-age-hours 6"
    else:
        sev = "ok"
        action = "none"
    return {
        "ok": sev == "ok",
        "severity": sev,
        "child_count": tot,
        "children_last_1h": hr,
        "prunable_idle_children": prunable,
        "thresholds": CHILD_SESSION_THRESHOLDS,
        "recommended_action": action,
        "pin_policy": {
            "opencode_native_pin_api": False,
            "canonical_store": "data/agent_registry.json (protected=true)",
            "mirror_md": "reports/oturum-id-haritasi.md",
            "protected_count": aud.get("protected_count", 0),
        },
    }


def sync_registry_and_map(db_path=None):
    """data/agent_registry.json, logs/ajan-sohbet/ajan-kayit-defteri.md ve reports/oturum-id-haritasi.md'yi esitler."""
    reg = load_registry(auto_seed=True)
    agents_list = list_registered_agents()
    appended = 0
    for a in agents_list:
        if _append_kayit_defteri_if_missing(a):
            appended += 1

    audit = session_lifecycle_audit(db_path=db_path)
    now_s = config.now_iso()
    lines = [
        "# Oturum ID Haritası (Otomatik Üretilen Tek Kaynak)",
        "",
        f"- Güncelleme: `{now_s}` | Kaynak: `data\\agent_registry.json` + salt-okunur `opencode.db`.",
        f"- Kısa ID = tam ID'nin son 6 karakteri. Tekillik: **{'DOĞRULANDI' if audit.get('short_id_unique', True) else 'ÇAKIŞMA VAR'}** ({audit.get('total_sessions', 0)} toplam / {audit.get('top_count', 0)} üst oturum).",
        "- Pin koruması (`protected=true`): bu listedeki `aktif (korumalı)` oturumlar otomatik temizlik tarafından ASLA silinmez.",
        "",
        "| Kanonik Ad | Rol | Kısa ID | Tam ID | Durum |",
        "|---|---|---|---|---|",
    ]
    seen_sids = set()
    for a in agents_list:
        seen_sids.add(a["session_id"])
        prot_txt = "aktif (korumalı)" if a.get("protected") else "aktif"
        lines.append(
            f"| {a['canonical_title']} | {a['role']} | {a['short_id']} | {a['session_id']} | {prot_txt} |"
        )
    for s in audit.get("top_sessions") or []:
        if s["session_id"] in seen_sids:
            continue
        st_lbl = "korumasız (aday)" if s.get("age_hours") and s["age_hours"] >= 48 else "korumasız (gözlem)"
        lines.append(
            f"| {s['title'] or s['expected_title']} | - | {s['short_id']} | {s['session_id']} | {st_lbl} |"
        )
    lines.append("")
    lines.append(
        f"- Özet: korunan={audit.get('protected_count', len(agents_list))}, "
        f"isim-düzeltme-gereken={audit.get('rename_needed_count', 0)}, "
        f"temizlik-adayı={audit.get('archive_candidates_count', 0)}."
    )
    out_p = _id_map_path()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_p.with_suffix(".md.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import os
    os.replace(str(tmp), str(out_p))
    return {
        "ok": True,
        "registry_count": len(agents_list),
        "kayit_defteri_appended": appended,
        "map_path": str(out_p),
        "audit_summary": {
            "total_sessions": audit.get("total_sessions"),
            "top_count": audit.get("top_count"),
            "short_id_unique": audit.get("short_id_unique"),
            "rename_needed_count": audit.get("rename_needed_count"),
            "archive_candidates_count": audit.get("archive_candidates_count"),
        },
    }


def pin_visibility_report(db_path=None, sync_mirror=False):
    """Round 5 Madde 2: OpenCode UI pin eksikligine kalici gorunurluk ve data/pinned_sessions.json aynasi."""
    reg = load_registry(auto_seed=True)
    pinned = []
    unpinned_reg = []
    for a in list_registered_agents():
        row = {"role": a["role"], "short_id": a["short_id"], "session_id": a["session_id"], "title": a.get("canonical_title") or a.get("title")}
        if a.get("protected", True):
            pinned.append(row)
        else:
            unpinned_reg.append(row)
    audit = session_lifecycle_audit(db_path=db_path)
    pinned_ids = {p["session_id"] for p in pinned}
    unpinned_top = [
        {"session_id": s["session_id"], "short_id": s["short_id"], "title": s.get("title"), "age_hours": s.get("age_hours")}
        for s in (audit.get("top_sessions") or [])
        if s.get("session_id") not in pinned_ids
    ]
    mirror_path = config.ROOT / "data" / "pinned_sessions.json"
    out = {
        "ok": True,
        "updated_at": config.now_iso(),
        "pinned_count": len(pinned),
        "unpinned_registered_count": len(unpinned_reg),
        "unpinned_top_sessions_count": len(unpinned_top),
        "child_sessions_total": int(audit.get("child_count") or 0),
        "child_archive_candidates_count": int(audit.get("child_archive_candidates_count") or 0),
        "pinned": pinned,
        "unpinned_top": unpinned_top[:20],
        "mirror_path": str(mirror_path),
    }
    if sync_mirror:
        db.write_json_atomic(mirror_path, out)
    return out


def auto_prune_child_sessions(db_path=None, max_age_hours=6.0, max_delete=100, apply=False):
    """Round 5 Madde 2: 480-942 cocuk oturum birikimini PIN ve mesgul korumasini delmeden temizler (varsayilan dry-run)."""
    audit = session_lifecycle_audit(db_path=db_path, stale_hours=48.0, child_stale_hours=float(max_age_hours))
    if not audit.get("ok"):
        return audit
    child_cands = list(audit.get("child_archive_candidates") or [])[: max(1, int(max_delete or 100))]
    if not apply or not child_cands:
        return {
            "ok": True,
            "dry_run": not bool(apply),
            "max_age_hours": float(max_age_hours),
            "child_total": int(audit.get("child_count") or 0),
            "child_busy_skipped": int(audit.get("child_busy_count") or 0),
            "protected_skipped": int(audit.get("protected_count") or 0),
            "eligible_count": len(child_cands),
            "deleted_count": 0,
            "sample": child_cands[:10],
        }
    res = cleanup_stale_sessions(
        db_path=db_path,
        stale_hours=99999.0,  # yalniz cocuk oturumlar hedef alinsin
        apply=True,
        include_children=True,
        child_stale_hours=float(max_age_hours),
        max_delete=max_delete,
    )
    res["max_age_hours"] = float(max_age_hours)
    res["deleted_count"] = len(res.get("deleted") or [])
    return res
