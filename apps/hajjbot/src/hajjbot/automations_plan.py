# -*- coding: utf-8 -*-
"""Kanonik C:\\COMPUTERUSEAGENT OpenCode otomasyon tanimlari ve config.json baglama (A1/A2/A3).

Not: OpenCode'un dahili opencode.db dosyasina ASLA dogrudan yazilmaz.
Bu modul, operatorun OpenCode'un kendi yerel `automation` araciyla 6 kanonik otomasyonu
C:\\COMPUTERUSEAGENT projesi altinda olusturmasi icin hazir spec uretir ve olusturulan
yeni automation_id'leri atomik olarak config.json -> agent_schedules icine baglar.
"""

import json
import os
import sqlite3
from pathlib import Path
from . import config, identities, opencode_client


def build_canonical_specs():
    """C:\\COMPUTERUSEAGENT kanonik yolu + hajjbot_* MCP + rol siniri + zero-LLM on-kapi icin 6 hazir otomasyon tanimi."""
    root = str(config.ROOT)
    wa = f"{root}\\scripts\\wa.ps1"
    join_js = f"{root}\\browser\\join_flow.js"
    bridge_js = f"{root}\\scripts\\comptia_bridge_code.js"
    bridge_loader = f"{root}\\scripts\\comptia_bridge_loader.js"
    zero_gate = f"{root}\\scripts\\zero-llm-gate.ps1"
    g_join = identities.render_role_contract_guard("JOIN")
    g_res = identities.render_role_contract_guard("ARASTIRMA")
    g_val = identities.render_role_contract_guard("VALIDATE")
    g_rep = identities.render_role_contract_guard("RAPOR")
    g_cmd = identities.render_role_contract_guard("KOMUT")
    return [
        {
            "key": "join",
            "name": "HajjBot · Join Ajanı (5 dk, staging, ayrı oturum)",
            "every": "5 minutes",
            "interval_minutes": 5,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "role_contract": identities.get_role_contract("JOIN"),
            "prompt": (
                f"{g_join} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='JOIN') ile bekleyen notlari oku (Mesaj!=Gorev). "
                f"1) Zero-LLM on-kapi: hajjbot_cli(args=['zero-llm','join']) needs_llm:false ise tek satirla bitir (0 gereksiz tarayici/token). "
                f"2) hajjbot_cli(args=['claim','--note','auto']) cagir (claimed:false ise bitir); hajjbot_fleet(action='gate_check', code=next_codes[0].code) passed:false ise release --defer <kod> --defer-seconds 3600. wait_seconds<=65 ise bekle, >65 ise release. "
                f"3) {join_js} dosyasini CODES=[next_codes[0].code] ile staging (LINK) modunda calistir (fail-fast try_acquire; yeni WA sekmesi ACMA/YENILEME). "
                f'4) Sonucu {root}\\result.json yaz + "{wa}" apply result.json (ozet icin --compact). Hata/retry durumunda finally icinde release --defer <kod> --defer-seconds 900.'
            ),
        },
        {
            "key": "research",
            "name": "HajjBot · Araştırma Koordinatörü (5 dk, tek-cagri claim-batch, ayrı oturum)",
            "every": "5 minutes",
            "interval_minutes": 5,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "role_contract": identities.get_role_contract("ARASTIRMA"),
            "prompt": (
                f"{g_res} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='ARASTIRMA') oku (Mesaj!=Gorev). "
                f"1) Tek-cagri claim+spawn (zero-llm uyumlu): hajjbot_cli(args=['research','claim-batch']) cagir (geri-basinc, tr-hac-umre/tr-balkan onceligi ve kompakt prompt dosyalari TEK cagrilik <1.2 KB yanitta gelir); claimed_count==0 veya stopped:true ise tek satirla bitir. "
                f"2) Her oge icin subagent(general) baslatip yalniz item.prompt_file dosyasini oku talimati ver (46 KB promptu kendi sohbetine yapistirma!). "
                f"3) Tur ozetini channel='research' (kind='research_digest') ile 1 satir raporla."
            ),
        },
        {
            "key": "validate",
            "name": "HajjBot · Doğrulama Ajanı (6 dk, zero-LLM uyumlu)",
            "every": "6 minutes",
            "interval_minutes": 6,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("VALIDATE"),
            "prompt": (
                f"{g_val} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='VALIDATE') oku (Mesaj!=Gorev). "
                f'1) Deterministik zero-LLM calistir: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role validate -Execute (outbox ice alma + HTTP-siz spam on-eleme + otomatik olcekli validate). '
                f"2) Yalniz hata/alarm varsa tek satir bildir; aksi halde kisa ozetle bitir."
            ),
        },
        {
            "key": "report",
            "name": "HajjBot · Rapor Ajanı (30 dk, zero-LLM uyumlu)",
            "every": "30 minutes",
            "interval_minutes": 30,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("RAPOR"),
            "prompt": (
                f"{g_rep} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='RAPOR') oku (Mesaj!=Gorev). "
                f'1) Deterministik zero-LLM calistir: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role report -Execute (report-latest.md diske yazilir + stdout --compact <500 B + gunluk [OZET] standup).'
            ),
        },
        {
            "key": "comptia_bridge",
            "name": "HajjBot · Çok-Kanallı WhatsApp Köprüsü (2 dk, hash-onbellekli wa-web I/O)",
            "every": "2 minutes",
            "interval_minutes": 2,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "code",
            "code_file": bridge_js,
            "loader_file": bridge_loader,
            "role_contract": identities.get_role_contract("KOPRU"),
            "prompt": (
                f"Hash'li kosullu kopru turu (ack-after-send; 41.5 KB dosyayi ASLA sohbet baglamina okuma!): "
                f"execute icinde {bridge_loader} uzerinden runBridgeCached(tools, {{now:new Date().toISOString()}}) calistir "
                f"(SHA-256 degismedikce onbellekten calisir, LLM baglamina <250 B doner). Tek satir ozetle bitir."
            ),
        },
        {
            "key": "comptia_chat",
            "name": "HajjBot · Komut Sohbet Ajanı (2 dk, zero-LLM on-kapili)",
            "every": "2 minutes",
            "interval_minutes": 2,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("KOMUT"),
            "prompt": (
                f"{g_cmd} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='KOMUT') oku (Mesaj!=Gorev). "
                f'1) Deterministik zero-LLM komut yonlendirici: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role chat -Execute (bos inbox + 7 standart komut 0 tokenle yanitlanir!). '
                f"2) Yalniz needs_llm:true (serbest sohbet) ise hajjbot_cli(args=['comptia','chat-job']) ile oku, <900 kar yanitla ve ack ile dus; riskli eylemlerde KOORDINATOR'e yukselt."
            ),
        },
    ]


def build_extended_agent_specs():
    """Round 11: Cekirdek 6 otomasyon disindaki filo ajanlari icin kanonik spec kutuphanesi (geriye uyumlu!)."""
    root = str(config.ROOT)
    zero_gate = f"{root}\\scripts\\zero-llm-gate.ps1"
    g_aud = identities.render_role_contract_guard("DENETCI")
    g_sup = identities.render_role_contract_guard("SUPERVIZOR")
    g_trh = identities.render_role_contract_guard("TR-HAC")
    g_was = identities.render_role_contract_guard("WA-TARAMA")
    g_lst = identities.render_role_contract_guard("LISTE")
    g_izl = identities.render_role_contract_guard("IZLEME")
    g_tmz = identities.render_role_contract_guard("TEMIZLIK")
    g_kor = identities.render_role_contract_guard("KOORDINATOR")
    return [
        {
            "key": "auditor",
            "name": "HajjBot · Denetçi Kontrol Turu (15 dk, zero-LLM + trend/korelasyon)",
            "every": "15 minutes",
            "interval_minutes": 15,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("DENETCI"),
            "prompt": (
                f"{g_aud} "
                f"0) STOP-COORDINATOR.txt varsa salt-okunur kal (heal/rearm atla); hajjbot_bus(action='inbox', role='DENETCI') oku (Mesaj!=Gorev); bagimsiz prob: independent-probe.ps1 -Compact. "
                f"1) Deterministik zero-LLM calistir: powershell -NoProfile -ExecutionPolicy Bypass -File \"{zero_gate}\" -Role auditor -Execute (96-nokta trend + alarm TTL/MTTR + N=2 korelasyon + <1.2 KB paket). "
                f"2) needs_llm:false ise 0 ek aracla tek satir ozetleyip bitir; teyitli P0/P1 varsa tek kok-nedenle KOORDINATOR'e bildir (WA sekmesine DOKUNMA)."
            ),
        },
        {
            "key": "supervisor",
            "name": "HajjBot · Süpervizör Nabız Turu (3 dk, zero-LLM <50ms, salt-okunur)",
            "every": "3 minutes",
            "interval_minutes": 3,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("SUPERVIZOR"),
            "prompt": (
                f"{g_sup} "
                f"0) STOP-COORDINATOR.txt kontrol et; hajjbot_bus(action='inbox', role='SUPERVIZOR') oku (Mesaj!=Gorev). "
                f"1) Deterministik zero-LLM nabiz: powershell -NoProfile -ExecutionPolicy Bypass -File \"{zero_gate}\" -Role supervisor -Execute (<50ms port+outbox+lost+streak). "
                f"2) needs_llm:false ise 0 ek aracla cik; ardisik >=2 kopma varsa YALNIZ DENETCI'ye [UYARI] ilet (heal/WA-tab/db-write KESIN YASAK, maks 45s)."
            ),
        },
        {
            "key": "tr_research",
            "name": "HajjBot · TR Hac-Umre Araştırma Ajanı (6 dk, 429-duyarlı, yalnız Türkçe)",
            "every": "6 minutes",
            "interval_minutes": 6,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("TR-HAC"),
            "prompt": (
                f"{g_trh} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='TR-HAC') oku (Mesaj!=Gorev). "
                f'1) Zero-LLM on-kapi: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role tr-research (TR havuzu>=150 veya kilit cakismasinda 0 token cik!). '
                f"2) 6 temiz platformdan (instagram/t.me/tiktok/facebook/youtube/ecosia) yalniz Turkce hac/umre ara; outbox oncesi TR uclu-sinyal + check_codes uygula (WA sekmesine DOKUNMA)."
            ),
        },
        {
            "key": "wa_scan",
            "name": "HajjBot · WA İçi Link Tarama (6 saat, salt-okunur artımlı top-25)",
            "every": "6 hours",
            "interval_minutes": 360,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("WA-TARAMA"),
            "prompt": (
                f"{g_was} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='WA-TARAMA') oku (Mesaj!=Gorev). "
                f'1) Zero-LLM on-kapi: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role wa-scan (paused/kilitli/<6sa ise 0 token cik!). '
                f"2) Yalniz artimli top-25 sohbeti browser/wa_scan_readonly_expr.js ile salt-okunur tara; mesaj GONDERME, gruba KATILMA, liste YAPMA, yeni WA sekmesi ACMA/YENILEME."
            ),
        },
        {
            "key": "liste",
            "name": "HajjBot · Liste ve Envanter (hash-korumalı artımlı export + WA liste planı)",
            "every": "6 hours",
            "interval_minutes": 360,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("LISTE"),
            "prompt": (
                f"{g_lst} "
                f"0) STOP-COORDINATOR.txt varsa bitir; hajjbot_bus(action='inbox', role='LISTE') oku (Mesaj!=Gorev). "
                f'1) Zero-LLM artimli kapi: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role liste (DB degismediyse 0 yazim, 0 token!). '
                f"2) Ham 950 KB CSV/JSON dosyalarini sohbete OKUMA; <360 B envanter/drift brifingi ile calis (yeni WA sekmesi ACMA/YENILEME, gruba KATILMA)."
            ),
        },
        {
            "key": "opencode_usage",
            "name": "HajjBot · OpenCode İzleme Turu (20 dk, zero-LLM burn-rate & sıçrama alarmı)",
            "every": "20 minutes",
            "interval_minutes": 20,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("IZLEME"),
            "prompt": (
                f"{g_izl} "
                f"0) STOP-COORDINATOR.txt kontrol et; hajjbot_bus(action='inbox', role='IZLEME') oku (Mesaj!=Gorev). "
                f'1) Deterministik zero-LLM calistir: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role usage -Execute (salt-okunur opencode.db 1sa/5sa/24sa burn-rate + sicrama alarmi, 0 token!). '
                f"2) needs_llm:false ise 0 ek aracla cik; sicrama (>150M/sa) varsa DENETCI'ye [UYARI] ilet (tarayici/WA sekmesi YASAK)."
            ),
        },
        {
            "key": "cleanup",
            "name": "HajjBot · Temizlik & Oturum Hijyeni (6 saat, zero-LLM + 14-PIN kalkanı)",
            "every": "6 hours",
            "interval_minutes": 360,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("TEMIZLIK"),
            "prompt": (
                f"{g_tmz} "
                f"0) STOP-COORDINATOR.txt varsa salt-okunur manifest uret; hajjbot_bus(action='inbox', role='TEMIZLIK') oku (Mesaj!=Gorev). "
                f'1) Zero-LLM kapisi: powershell -NoProfile -ExecutionPolicy Bypass -File "{zero_gate}" -Role cleanup (14 korumali PIN KESINLIKLE dislanir, opencode.db salt-okunur!). '
                f"2) Budama >200 ise manifesti KOORDINATOR'e sun; oturum-id-haritasi.md guncelle (WA sekmesi YASAK)."
            ),
        },
        {
            "key": "coordinator",
            "name": "Koordinatör · Ana Sohbet (tek-çağrı <1.8 KB brifing + sekme kurtarma tek sahibi)",
            "every": "on-demand",
            "interval_minutes": 0,
            "tz": "Europe/Istanbul",
            "expires_at": "2027-12-21T00:00:00+03:00",
            "directory": "C:\\COMPUTERUSEAGENT",
            "type": "session",
            "zero_llm_runner": zero_gate,
            "role_contract": identities.get_role_contract("KOORDINATOR"),
            "prompt": (
                f"{g_kor} "
                f"0) STOP-COORDINATOR.txt durumunu koru; hajjbot_bus(action='inbox', role='KOORDINATOR') oku. "
                f"1) 6-8 agir cagri yerine tek cagri hajjbot_fleet(action='coord_brief') (<1.8 KB) + pre_resume ile karar ver. "
                f"2) wa-join kurtarmada yalniz deterministik karar agacini uygula (izinsiz sekme acma/yenileme YASAK; kullanici baslat demeden uretimi baslatma)."
            ),
        },
    ]


def build_all_agent_specs():
    """Cekirdek 6 + genisletilmis ajan kanonik spec birlesimi."""
    return build_canonical_specs() + build_extended_agent_specs()


def get_rebind_plan():
    """Mevcut OpenCode otomasyon durumunu kanonik spec ile karsilastirip eylem plani uretir."""
    cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    scheds = cfg.get("agent_schedules") or {}
    aut_ids = [
        v.get("automation_id") for v in scheds.values() if v.get("automation_id")
    ]
    insp = opencode_client.inspect_automations(aut_ids, expected_root=config.ROOT)
    items = insp.get("items") or {}

    specs = build_canonical_specs()
    plan = []
    for sp in specs:
        k = sp["key"]
        cur = scheds.get(k) or {}
        cur_id = cur.get("automation_id")
        aut = items.get(cur_id) if cur_id else None
        needs_rebind = (
            (not aut)
            or bool(aut.get("path_mismatch"))
            or bool(aut.get("uses_old_onedrive"))
            or (aut.get("status") == "paused")
        )
        plan.append(
            {
                **sp,
                "current_automation_id": cur_id,
                "current_session": cur.get("session"),
                "current_opencode_status": (aut or {}).get("status", "missing"),
                "current_directory": (aut or {}).get("directory", ""),
                "path_mismatch": bool(aut and aut.get("path_mismatch")),
                "needs_rebind": needs_rebind,
            }
        )
    return {
        "ok": True,
        "canonical_project_dir": "C:\\COMPUTERUSEAGENT",
        "canonical_root": str(config.ROOT),
        "opencode_cli": str(opencode_client.find_opencode_cli() or ""),
        "needs_rebind_count": sum(1 for x in plan if x["needs_rebind"]),
        "automations": plan,
        "bind_hint": "Yeni otomasyonu OpenCode icinde olusturduktan sonra hajjbot_cli(args=['automations','bind','--key','join','--id','aut_...','--session','ses_...']) ile config.json'a bagla.",
    }


def bind_automation(key, automation_id, session=None, interval_minutes=None):
    """Yeni olusturulan OpenCode automation_id (ve opsiyonel session) bilgisini config.json'a atomik yazar."""
    p = config.ROOT / "config.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    scheds = cfg.setdefault("agent_schedules", {})
    if key not in scheds:
        raise ValueError("Bilinmeyen schedule anahtari: " + str(key))
    aut_id = str(automation_id or "").strip()
    if not aut_id:
        raise ValueError("automation_id bos olamaz")
    scheds[key]["automation_id"] = aut_id
    if session is not None:
        scheds[key]["session"] = str(session).strip() or None
    if interval_minutes is not None:
        iv = max(1, min(1440, int(interval_minutes)))
        scheds[key]["interval_minutes"] = iv
        if key == "join":
            cfg.setdefault("automation", {})["interval_minutes"] = iv
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))
    config.CONFIG = cfg
    return {
        "ok": True,
        "key": key,
        "schedule": scheds[key],
        "plan": get_rebind_plan(),
    }


def verify_bindings():
    """Yeni baglanan otomasyonlarin OpenCode icinde aktif, kanonik ve calismis oldugunu dogrular (Item #1).
    Eski OneDrive paused otomasyonlari yalnizca safe_to_retire_old=True olunca emekli edilmelidir."""
    plan = get_rebind_plan()
    auts = plan.get("automations") or []
    verified = []
    ready_count = 0
    for a in auts:
        active = a.get("current_opencode_status") == "active"
        canonical = not a.get("path_mismatch")
        ok = bool(active and canonical)
        if ok:
            ready_count += 1
        verified.append(
            {
                "key": a["key"],
                "automation_id": a.get("current_automation_id"),
                "opencode_status": a.get("current_opencode_status"),
                "path_mismatch": a.get("path_mismatch"),
                "ready": ok,
            }
        )
    all_ready = ready_count == len(auts) and len(auts) > 0
    return {
        "ok": all_ready,
        "ready_count": ready_count,
        "total": len(auts),
        "safe_to_retire_old": all_ready,
        "items": verified,
        "note": (
            "Tum 6 otomasyon kanonik konumda aktif — eski OneDrive paused kopyalari guvenle silinebilir."
            if all_ready
            else "Gecis henuz tamamlanmadi: OpenCode otomasyonlari unpause/rebind edilmeden eski kopyalari silme."
        ),
    }


def audit_live_automation_prompts(db_path=None):
    """Round 9 Track B + Bulgu F4: Canli opencode.db otomasyon promptlarini (?mode=ro) denetleyip drift raporu cikarir.

    Kontrol edilen 6 uyumluluk kapisi:
    - bus_inbox: Adim-0 hajjbot_bus / agent_inbox (Mesaj!=Gorev)
    - stop_guard: STOP-COORDINATOR.txt kontrolu
    - compact_mode: --compact / compact=true / hash-onbellekli loader
    - zero_llm_or_code: zero-llm on-kapisi veya deterministik code/loader akisi
    - independent_probe: Denetci/Supervizor icin bagimsiz MCP-siz probe
    - canonical_path: Eski OneDrive yolu icermemesi
    """
    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": False, "error": "opencode.db bulunamadi", "items": []}

    uri = dbp.resolve().as_uri() + "?mode=ro"
    oc = sqlite3.connect(uri, uri=True, timeout=4.0)
    oc.row_factory = sqlite3.Row
    items = []
    try:
        tbls = {r[0] for r in oc.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "automation" not in tbls:
            return {"ok": False, "error": "automation tablosu yok", "items": []}
        rows = oc.execute(
            "SELECT id, name, status, session_id, trigger, action, directory FROM automation "
            "WHERE status IN ('active','paused') ORDER BY name ASC"
        ).fetchall()
        for r in rows:
            name = str(r["name"] or "")
            act_raw = str(r["action"] or "")
            directory = str(r["directory"] or "")
            # Yalniz HajjBot/OpenCode proje otomasyonlarini denetle
            if not any(k in (name + " " + directory + " " + act_raw).lower() for k in ("hajjbot", "whatsapp", "computeruseagent", "opencode", "süperviz", "superviz", "denet")):
                continue
            act_low = act_raw.lower()
            name_low = name.lower()
            act_type = "session"
            try:
                ao = json.loads(act_raw)
                if isinstance(ao, dict):
                    act_type = str(ao.get("type") or "session").lower()
            except Exception:
                pass

            needs_ind_probe = any(k in name_low for k in ("denet", "süperviz", "superviz", "audit", "supervisor"))
            checks = {
                "bus_inbox": ("hajjbot_bus" in act_low) or ("agent_inbox" in act_low) or ("bus inbox" in act_low) or (act_type == "code"),
                "stop_guard": ("stop-coordinator" in act_low),
                "compact_mode": ("compact" in act_low) or ("comptia_bridge_loader" in act_low) or ("bridge-meta" in act_low),
                "zero_llm_or_code": ("zero-llm" in act_low) or ("zero_llm" in act_low) or (act_type == "code") or ("comptia_bridge_loader" in act_low),
                "canonical_path": ("onedrive" not in (directory + " " + act_raw).lower()),
            }
            if needs_ind_probe:
                checks["independent_probe"] = "independent-probe" in act_low
            missing = [k for k, v in checks.items() if not v]
            passed = sum(1 for v in checks.values() if v)
            total_c = len(checks)
            items.append(
                {
                    "id": r["id"],
                    "name": name,
                    "status": r["status"],
                    "type": act_type,
                    "session_short": str(r["session_id"] or "")[-6:] if r["session_id"] else "",
                    "prompt_chars": len(act_raw),
                    "checks": checks,
                    "missing": missing,
                    "score_pct": round(100.0 * passed / max(1, total_c), 1),
                    "compliant": len(missing) == 0,
                }
            )
    finally:
        oc.close()

    tot = len(items)
    comp_cnt = sum(1 for x in items if x["compliant"])
    drifted = [x for x in items if not x["compliant"]]
    summary_missing = {}
    for x in drifted:
        for m in x["missing"]:
            summary_missing[m] = summary_missing.get(m, 0) + 1

    return {
        "ok": True,
        "total_audited": tot,
        "compliant_count": comp_cnt,
        "drifted_count": len(drifted),
        "compliance_pct": round(100.0 * comp_cnt / max(1, tot), 1) if tot else 100.0,
        "missing_breakdown": summary_missing,
        "items": items,
        "patch_hint": "Kanonik spec'ler icin wa.ps1 automations spec calistirin ve her driftli otomasyona Adim-0 hajjbot_bus inbox + STOP-COORDINATOR + --compact + zero-llm ekleyin.",
    }
