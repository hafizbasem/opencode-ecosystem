# -*- coding: utf-8 -*-
"""Ajanlar arasi iletisim altyapisi, APPEND-ONLY sohbet gunlugu ve Mesaj!=Gorev kuyrugu (Bolum 5b & 5d, v2.14).

- Tek imza standardi: [ROL #kisaID] + [GOZLEM]/[UYARI]/[SORU]/[KARAR]/[ALARM]/[BILGI]/[DURTME]/[OZET].
- Surecler-arasi atomik OS kilitli (.lock) APPEND-ONLY gunluk + butunluk/otomatik kurtarma (bus.jsonl'den kayip satir onarimi).
- Mesaj != gorev teknik kilidi: hedef ajan aktif tur kilidi tutuyorsa mesaj turu bolmez,
  ajanin gelen kutusuna (data/agent_inbox/<rol>.jsonl) kuyruklanir ve tur bitiminde gorunur.
- Cok-yollu alarm yonlendirme: (1) opencode-ici-sohbet.md + bus.jsonl, (2) Koordinator (+P0'da Supervizor) inbox,
  (3) logs/alarms-active.json canli alarm defteri, (4) P0 icin opsiyonel/otomatik WA alerts kuyrugu (M2 60 dk baskilama).
- Yapilandirilmis durtme (nudge_agent) + gunluk standup ozeti (daily_standup).
"""

import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
from datetime import timedelta
from pathlib import Path

from . import agents, comptia, config, db, identities, opencode_client

VALID_TAGS = frozenset({"GOZLEM", "UYARI", "SORU", "KARAR", "ALARM", "BILGI", "DURTME", "OZET"})
_WRITE_LOCK = threading.Lock()


def _chat_log_path():
    return config.ROOT / "logs" / "ajan-sohbet" / "opencode-ici-sohbet.md"


def _bus_jsonl_path():
    return config.ROOT / "logs" / "ajan-sohbet" / "bus.jsonl"


def _integrity_path():
    return config.ROOT / "logs" / "ajan-sohbet" / ".bus_integrity.json"


def _chat_backup_path():
    return config.ROOT / "logs" / "ajan-sohbet" / ".backups" / "opencode-ici-sohbet.last.md"


def _active_alarms_path():
    return config.ROOT / "logs" / "alarms-active.json"


def _inbox_dir():
    d = config.ROOT / "data" / "agent_inbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _inbox_path(role):
    safe = identities.normalize_role(role).lower()
    return _inbox_dir() / f"{safe}.jsonl"


def _alarm_state_key():
    return "agent_bus_alarms"


@contextlib.contextmanager
def _os_file_lock(target_path, timeout_sec=4.0, stale_sec=30.0):
    """Surecler-arasi (cross-process) dosya kilidi: ayni anda 2 Python/MCP surecinin sohbet dosyasini yarismasini onler."""
    lock_p = Path(str(target_path) + ".lock")
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + float(timeout_sec)
    fd = None
    while True:
        try:
            fd = os.open(str(lock_p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()}|{time.time():.3f}".encode("ascii", errors="ignore"))
            os.close(fd)
            fd = None
            break
        except FileExistsError:
            try:
                if (time.time() - lock_p.stat().st_mtime) > float(stale_sec):
                    lock_p.unlink(missing_ok=True)
                    continue
            except Exception:
                pass
            if time.monotonic() >= deadline:
                # Son care: zaman asiminda kilitli kalmamak icin devam et (veri kaybetme)
                break
            time.sleep(0.03)
        except Exception:
            break
    try:
        yield
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass
        try:
            lock_p.unlink(missing_ok=True)
        except Exception:
            pass


def _update_integrity_unlocked(p):
    """opencode-ici-sohbet.md monoton satir/boyut/hash yuksek su isaretini gunceller ve temiz yedek aynasi alir."""
    try:
        if not p.exists():
            return
        raw = p.read_bytes()
        lines = [ln for ln in raw.decode("utf-8", errors="ignore").splitlines() if ln.strip()]
        sha = hashlib.sha256(raw).hexdigest()[:16]
        ip = _integrity_path()
        prev = {}
        if ip.exists():
            try:
                prev = json.loads(ip.read_text(encoding="utf-8"))
            except Exception:
                prev = {}
        prev_max = int(prev.get("high_water_lines") or 0)
        cur_cnt = len(lines)
        rec = {
            "line_count": cur_cnt,
            "high_water_lines": max(prev_max, cur_cnt),
            "size_bytes": len(raw),
            "sha256_16": sha,
            "truncated_detected": bool(prev_max > 0 and cur_cnt < prev_max),
            "updated_at": config.now_iso(),
        }
        tmp = ip.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(ip))
        # Monoton buyuyorsa yedek aynasini tazele (asla daha kucuk/bozuk dosya ile ustune yazma!)
        if cur_cnt >= prev_max and cur_cnt > 0:
            bp = _chat_backup_path()
            bp.parent.mkdir(parents=True, exist_ok=True)
            btmp = bp.with_suffix(".md.tmp")
            btmp.write_bytes(raw)
            os.replace(str(btmp), str(bp))
    except Exception:
        pass


def _append_chat_line(line):
    p = _chat_log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK, _os_file_lock(p):
        need_nl = False
        if p.exists() and p.stat().st_size > 0:
            try:
                with open(p, "rb") as rf:
                    rf.seek(-1, os.SEEK_END)
                    need_nl = rf.read(1) != b"\n"
            except Exception:
                need_nl = True
        with open(p, "a", encoding="utf-8") as f:
            if need_nl:
                f.write("\n")
            f.write(line.rstrip("\r\n") + "\n")
        _update_integrity_unlocked(p)


def _append_jsonl(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK, _os_file_lock(path):
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def verify_chat_integrity():
    """Sohbet gunlugunde (opencode-ici-sohbet.md) satir kaybi / uzerine yazma olup olmadigini denetler."""
    cp = _chat_log_path()
    bp = _bus_jsonl_path()
    ip = _integrity_path()
    md_lines = []
    if cp.exists():
        md_lines = [ln.strip() for ln in cp.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    md_set = set(md_lines)
    prev = {}
    if ip.exists():
        try:
            prev = json.loads(ip.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    high_water = int(prev.get("high_water_lines") or 0)
    truncated = bool(high_water > 0 and len(md_lines) < high_water)

    missing_from_md = []
    bus_total = 0
    if bp.exists():
        for ln in bp.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
                bus_total += 1
                expected = rec.get("line")
                if not expected and rec.get("signature") and rec.get("text"):
                    ts_s = str(rec.get("ts") or "").replace("T", " ").replace("+03:00", " +03:00")
                    expected = f"{ts_s} | {rec['signature']} [{rec.get('tag', 'GOZLEM')}] {rec['text']}"
                if expected and expected.strip() not in md_set:
                    # R15-B1: Cok-satirli bus mesajlarinda ilk satir + imza parcasiyla eslestir
                    first_exp = expected.splitlines()[0].strip()
                    first_txt = (str(rec.get("text", "")).splitlines() or [""])[0][:40]
                    sig_frag = f"{rec.get('signature', '')} [{rec.get('tag', '')}] {first_txt}"
                    if first_exp not in md_set and not any(sig_frag in m for m in md_lines):
                        missing_from_md.append(expected.strip())
            except Exception:
                continue
    ok = (not truncated) and (len(missing_from_md) == 0)
    return {
        "ok": ok,
        "chat_path": str(cp),
        "current_lines": len(md_lines),
        "high_water_lines": high_water,
        "truncated": truncated,
        "bus_records": bus_total,
        "missing_bus_lines": len(missing_from_md),
        "missing_sample": missing_from_md[:5],
        "backup_exists": _chat_backup_path().exists(),
    }


def recover_chat_log(dry_run=False):
    """Silinen/uzerine yazilan opencode-ici-sohbet.md satirlarini yedek ve bus.jsonl'den kayipsiz geri yukler."""
    cp = _chat_log_path()
    bkp = _chat_backup_path()
    bp = _bus_jsonl_path()
    cur_lines = []
    if cp.exists():
        cur_lines = [ln for ln in cp.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    cur_set = {ln.strip() for ln in cur_lines}
    to_restore = []

    if bkp.exists():
        for ln in bkp.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = ln.strip()
            if s and s not in cur_set and not s.startswith("--- AUTO-RECOVERY"):
                to_restore.append(s)
                cur_set.add(s)

    if bp.exists():
        for ln in bp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                rec = json.loads(ln)
                line_txt = rec.get("line")
                if not line_txt and rec.get("signature") and rec.get("text"):
                    ts_s = str(rec.get("ts") or "").replace("T", " ").replace("+03:00", " +03:00")
                    line_txt = f"{ts_s} | {rec['signature']} [{rec.get('tag', 'GOZLEM')}] {rec['text']}"
                if line_txt and line_txt.strip() not in cur_set:
                    to_restore.append(line_txt.strip())
                    cur_set.add(line_txt.strip())
            except Exception:
                continue

    if dry_run or not to_restore:
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "restored_count": 0 if dry_run else len(to_restore),
            "candidates": len(to_restore),
            "sample": to_restore[:5],
        }

    ts_s = config.now().strftime("%Y-%m-%d %H:%M:%S +03:00")
    _append_chat_line(f"--- AUTO-RECOVERY (agent_bus, {ts_s}, +{len(to_restore)} kayip satir geri yuklendi) ---")
    for rline in to_restore:
        _append_chat_line(rline)
    return {
        "ok": True,
        "dry_run": False,
        "restored_count": len(to_restore),
        "integrity": verify_chat_integrity(),
    }


def sanitize_mojibake(text):
    """Cift-kodlanmis UTF-8/CP1252 mojibake (orn. 'Ã§Ã¼nkÃ¼' -> 'çünkü') kalintilarini onarir."""
    s = str(text or "")
    if not s:
        return s
    if any(tok in s for tok in ("Ã§", "Ã¼", "Ã¶", "Ä±", "ÄŸ", "ÅŸ", "Ã‡", "Ãœ", "Ã–", "Ä°", "Åž")):
        try:
            fixed = s.encode("latin-1").decode("utf-8")
            if fixed:
                return fixed
        except Exception:
            pass
    return s


def format_message(sender_role, session_id, body, tag="GOZLEM", decision=None, reason=None):
    """Standart [ROL #kisaID] [ETIKET] mesaj (veya Karar: ... cunku ...) bicimlendirir."""
    sig = identities.format_signature(sender_role, session_id)
    t = str(tag or "GOZLEM").strip().upper()
    if t not in VALID_TAGS:
        raise ValueError(f"Gecersiz etiket {t!r}; izinli: {sorted(VALID_TAGS)}")
    txt = sanitize_mojibake(str(body or "")).strip()
    if t == "KARAR" or decision:
        dec = sanitize_mojibake(str(decision or txt)).strip()
        rsn = sanitize_mojibake(str(reason or "")).strip()
        if rsn and "çünkü" not in dec.lower() and "cunku" not in dec.lower():
            txt = f"Karar: {dec} çünkü {rsn}"
        elif not dec.lower().startswith("karar:"):
            txt = f"Karar: {dec}"
        else:
            txt = dec
    if not txt:
        raise ValueError("Mesaj metni bos olamaz")
    ts = config.now().strftime("%Y-%m-%d %H:%M:%S +03:00")
    line = f"{ts} | {sig} [{t}] {txt}"
    return {"ts": config.now_iso(), "signature": sig, "tag": t, "text": txt, "line": line}


def _target_is_busy(conn, target_role):
    """Hedef ajanin aktif tur kilidi tutup tutmadigini denetler (Mesaj != Gorev teknik kilidi, Round 3 Madde 5).

    Kontrol katmanlari:
    1) agent_lock:<name> (join / validate / report / research-*)
    2) run_lock (join)
    3) wa_tab_lease (bridge / kopru / wa_scan / liste / recovery)
    4) Arastirma koordinatoru icin herhangi aktif research-* kilidi
    """
    if conn is None or not target_role:
        return False
    now = config.now()
    low = str(target_role).strip().lower()
    agent_map = {
        "join": "join",
        "validate": "validate",
        "dogrulama": "validate",
        "report": "report",
        "rapor": "report",
    }
    aname = agent_map.get(low, low)
    lk = db.get_state(conn, "agent_lock:" + aname, None)
    if lk and not agents._lease_expired(lk, now):
        return True
    if aname == "join":
        rlk = db.get_state(conn, "run_lock", None)
        if rlk and not agents._lease_expired(rlk, now):
            return True
    if low in ("arastirma", "research", "research-coordinator"):
        for r in conn.execute("SELECT key FROM state WHERE key LIKE 'agent_lock:research-%'").fetchall():
            rlk = db.get_state(conn, r["key"], None)
            if rlk and not agents._lease_expired(rlk, now):
                return True
    if low in ("bridge", "kopru", "wa_scan", "wa-tarama", "liste", "list", "recovery", "duzeltme"):
        tl = db.get_state(conn, "wa_tab_lease", None)
        if isinstance(tl, dict) and tl.get("expires_at"):
            exp = config.parse_iso(tl.get("expires_at"))
            owner_l = str(tl.get("owner") or "").lower()
            alias_ok = (
                owner_l == low
                or (low in ("bridge", "kopru") and owner_l in ("bridge", "kopru"))
                or (low in ("wa_scan", "wa-tarama") and owner_l in ("wa_scan", "wa-tarama"))
                or (low in ("liste", "list") and owner_l in ("liste", "list"))
                or (low in ("recovery", "duzeltme") and owner_l in ("recovery", "duzeltme"))
            )
            if alias_ok and exp and exp > now:
                return True
    return False


def migration_status():
    """Round 3 Madde 5: bus.jsonl tek-kaynak goc durumu ve eski opencode-ici-sohbet.md emeklilik denetimi."""
    cp = _chat_log_path()
    bp = _bus_jsonl_path()
    bus_lines = set()
    bus_count = 0
    if bp.exists():
        for raw in bp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
                bus_count += 1
                if rec.get("line"):
                    bus_lines.add(str(rec["line"]).strip())
            except Exception:
                continue

    md_data_lines = []
    if cp.exists():
        for ln in cp.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = ln.strip()
            if not s or s.startswith("#") or s.startswith("---") or s.startswith(">"):
                continue
            md_data_lines.append(s)

    direct_untracked = [ln for ln in md_data_lines if ln not in bus_lines]
    legacy_refs = []
    koord_dir = config.ROOT / "logs" / "ajan-koordinasyon"
    if koord_dir.exists():
        for f in sorted(koord_dir.glob("*.md")):
            try:
                if "opencode-ici-sohbet.md" in f.read_text(encoding="utf-8", errors="ignore"):
                    legacy_refs.append(str(f.relative_to(config.ROOT)))
            except Exception:
                continue

    return {
        "ok": True,
        "canonical_store": str(bp),
        "markdown_mirror": str(cp),
        "mirror_policy": "READ-ONLY MIRROR (tum ajan yazimlari YALNIZ hajjbot_bus / wa.ps1 bus post uzerinden yapilmalidir)",
        "bus_records": bus_count,
        "markdown_data_lines": len(md_data_lines),
        "direct_untracked_lines": len(direct_untracked),
        "direct_untracked_sample": direct_untracked[-5:],
        "legacy_coord_docs_referencing_md": legacy_refs,
        "integrity": verify_chat_integrity(),
        "retirement_plan": [
            "1) Tum ajanlar yazimda YALNIZ hajjbot_bus(action='post') veya wa.ps1 bus post kullanir (OS .lock + bus.jsonl).",
            "2) opencode-ici-sohbet.md yalniz insan-okunur salt-okunur ayna olarak agent_bus tarafindan guncellenir.",
            "3) direct_untracked_lines yeni artisi 0 kaldiginda ve legacy_coord_docs temizlendiginde eski direkt yazim yollari tamamen kapatilir.",
        ],
    }


def post_message(
    sender_role,
    session_id,
    body,
    tag="GOZLEM",
    target=None,
    decision=None,
    reason=None,
    sync_wa=False,
    conn=None,
    reply_to=None,
    thread_id=None,
    echo_summary=None,
):
    """Imzali mesaji APPEND-ONLY gunluge yazar, hedef varsa gelen kutusuna kuyruklar."""
    from . import execution_plane

    execution_plane.require_valid_bus_sender(sender_role, session_id=session_id)
    fmt = format_message(sender_role, session_id, body, tag=tag, decision=decision, reason=reason)
    msg_id = "bus_" + config.now().strftime("%Y%m%d_%H%M%S") + "_" + hashlib.sha1(
        (fmt["line"] + str(os.getpid()) + str(time.time_ns())).encode("utf-8")
    ).hexdigest()[:6]

    rec = {
        "id": msg_id,
        "ts": fmt["ts"],
        "ts_utc": config.now_utc_iso(),
        "sender_role": identities.normalize_role(sender_role),
        "session_id": str(session_id),
        "short_id": identities.short_id(session_id),
        "signature": fmt["signature"],
        "tag": fmt["tag"],
        "target": identities.normalize_role(target) if target else None,
        "text": fmt["text"],
        "line": fmt["line"],
        "message_is_not_task": True,
        "wa_synced": False,
    }
    if reply_to:
        rec["reply_to"] = str(reply_to)
    if thread_id:
        rec["thread_id"] = str(thread_id)
    if echo_summary:
        rec["echo_summary"] = str(echo_summary)[:240]
    _append_chat_line(fmt["line"])
    _append_jsonl(_bus_jsonl_path(), rec)

    inbox_queued = None
    if rec["target"]:
        own = conn is None
        c = conn or db.connect()
        try:
            db.init_db(c)
            busy = _target_is_busy(c, rec["target"])
        finally:
            if own:
                c.close()
        item = {
            **rec,
            "deferred_until_turn_end": bool(busy),
            "read": False,
        }
        _append_jsonl(_inbox_path(rec["target"]), item)
        inbox_queued = {
            "target": rec["target"],
            "deferred_until_turn_end": bool(busy),
            "active_lock_preserved": bool(busy),
            "message_is_not_task": True,
        }

    # WA "🤖 Ajanlar Konusuyor" cift kanal senkronu — YALNIZ grup created=true ise!
    wa_queued = None
    if sync_wa:
        ch_info = comptia.channels_info()
        ag_ch = next((x for x in ch_info.get("channels", []) if x["channel"] == "agents_chat"), None)
        if ag_ch and ag_ch.get("created"):
            wa_queued = comptia.queue_message(
                f"{fmt['signature']} [{fmt['tag']}] {fmt['text']}",
                kind="agents_chat",
                channel="agents_chat",
                meta={"bus_id": msg_id},
            )
            rec["wa_synced"] = bool(wa_queued)

    return {
        "ok": True,
        "message": rec,
        "line": fmt["line"],
        "inbox": inbox_queued,
        "wa_queued": wa_queued,
    }


def read_inbox(role, include_read=False, limit=30):
    """Belirtilen ajanin gelen kutusunu okur (Mesaj != Gorev; aktif turu bolmez)."""
    p = _inbox_path(role)
    if not p.exists():
        return {"ok": True, "role": identities.normalize_role(role), "unread_count": 0, "items": []}
    items = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
            if include_read or not obj.get("read"):
                items.append(obj)
        except Exception:
            continue
    return {
        "ok": True,
        "role": identities.normalize_role(role),
        "unread_count": sum(1 for x in items if not x.get("read")),
        "items": items[-int(limit) :],
    }


def drain_inbox(role, ack=True, limit=30):
    """Tur bittikten sonra ajan gelen kutusunu alir ve ack=True ise okundu isaretler."""
    p = _inbox_path(role)
    norm_r = identities.normalize_role(role)
    if not p.exists():
        return {"ok": True, "role": norm_r, "drained": 0, "items": []}
    all_items = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        try:
            all_items.append(json.loads(ln))
        except Exception:
            continue
    unread = [x for x in all_items if not x.get("read")][-int(limit) :]
    if ack and unread:
        unread_ids = {x.get("id") for x in unread}
        now_s = config.now_iso()
        for x in all_items:
            if x.get("id") in unread_ids:
                x["read"] = True
                x["read_at"] = now_s
        with _WRITE_LOCK, _os_file_lock(p):
            tmp = p.with_suffix(".jsonl.tmp")
            tmp.write_text(
                "\n".join(json.dumps(x, ensure_ascii=False) for x in all_items[-200:]) + "\n",
                encoding="utf-8",
            )
            os.replace(str(tmp), str(p))
    return {"ok": True, "role": norm_r, "drained": len(unread), "items": unread}


def _read_tail_lines(path, max_lines=20, chunk_bytes=65536):
    """Round 10 O7: Buyuyen log/jsonl dosyalarinda tum dosyayi RAM'e almadan O(1) kuyruk okuma."""
    p = Path(path)
    if not p.exists():
        return []
    try:
        sz = p.stat().st_size
        with open(p, "rb") as f:
            if sz > chunk_bytes:
                f.seek(sz - chunk_bytes)
                raw = f.read()
                nl = raw.find(b"\n")
                if nl >= 0:
                    raw = raw[nl + 1 :]
            else:
                raw = f.read()
        lines = [x for x in raw.decode("utf-8", errors="ignore").splitlines() if x.strip()]
        return lines[-int(max_lines) :]
    except Exception:
        return []


def tail_messages(limit=20, compact=False, max_text_chars=140):
    """Son bus mesajlarini ve (compact=False iken) opencode-ici-sohbet.md son satirlarini O(1) kuyruk okumayla dondurur.

    Round 9 Bulgu F2 + Round 10 O7: compact=True iken cift serilestirilen `chat_tail` kaldirilir (-%84..93 token)
    ve dosya boyutundan bagimsiz yalniz son 64 KB okunur.
    """
    bus_items = []
    bp = _bus_jsonl_path()
    if bp.exists():
        for ln in _read_tail_lines(bp, max_lines=int(limit)):
            try:
                bus_items.append(json.loads(ln))
            except Exception:
                pass
    # Tum acik gelen kutularinin okunmamis sayilari
    inboxes = {}
    idir = _inbox_dir()
    for f in sorted(idir.glob("*.jsonl")):
        cnt = 0
        for ln in _read_tail_lines(f, max_lines=200):
            try:
                if not json.loads(ln).get("read"):
                    cnt += 1
            except Exception:
                pass
        if cnt > 0:
            inboxes[f.stem.upper()] = cnt
    if compact:
        cap = max(40, int(max_text_chars or 140))
        slim = [
            {
                "ts": str(m.get("ts") or "")[11:19],
                "sig": m.get("signature") or "",
                "tag": m.get("tag") or "",
                "tgt": m.get("target") or "",
                "text": str(m.get("text") or "")[:cap],
            }
            for m in bus_items
        ]
        return {
            "ok": True,
            "compact": True,
            "bus_count": len(slim),
            "messages": slim,
            "unread_inboxes": inboxes,
        }
    md_lines = _read_tail_lines(_chat_log_path(), max_lines=int(limit))
    return {
        "ok": True,
        "bus_count": len(bus_items),
        "messages": bus_items,
        "chat_tail": md_lines,
        "unread_inboxes": inboxes,
    }


def _record_active_alarm(entry):
    """Path 3: Makine okunur canli alarm defteri (logs/alarms-active.json — Web Panel & Watchdog okur)."""
    ap = _active_alarms_path()
    ap.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK, _os_file_lock(ap):
        items = []
        if ap.exists():
            try:
                loaded = json.loads(ap.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    items = loaded
            except Exception:
                items = []
        items = [x for x in items if isinstance(x, dict) and x.get("content_hash") != entry.get("content_hash")]
        items.append(entry)
        items = items[-50:]
        tmp = ap.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(ap))


def read_active_alarms(limit=20):
    ap = _active_alarms_path()
    if not ap.exists():
        return []
    try:
        items = json.loads(ap.read_text(encoding="utf-8"))
        return items[-int(limit) :] if isinstance(items, list) else []
    except Exception:
        return []


def _resolved_alarms_path():
    p = config.ROOT / "logs" / "alarms-resolved.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def resolve_alarm(content_hash, resolver="ANTIGRAVITY #f8365f", note=""):
    """v3.0 (Alt Plan 1): Aktif alarmi content_hash ile atomik kapatip alarms-resolved.jsonl'ye denetim kaydi yazar."""
    target_h = str(content_hash or "").strip()
    if not target_h:
        return {"ok": False, "error": "content_hash gerekli"}
    ap = _active_alarms_path()
    removed = None
    remaining = []
    with _WRITE_LOCK, _os_file_lock(ap):
        if ap.exists():
            try:
                loaded = json.loads(ap.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    for item in loaded:
                        if isinstance(item, dict) and str(item.get("content_hash") or "") == target_h:
                            removed = item
                        else:
                            remaining.append(item)
            except Exception:
                remaining = []
        if removed is not None:
            tmp = ap.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(remaining, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(ap))
    if removed is None:
        return {"ok": False, "resolved": False, "content_hash": target_h, "reason": "not_found", "active_remaining": len(remaining)}
    rec = {
        "resolved_at": config.now_iso(),
        "resolver": str(resolver or "system"),
        "note": str(note or "")[:240],
        "alarm": removed,
    }
    _append_jsonl(_resolved_alarms_path(), rec)
    return {"ok": True, "resolved": True, "content_hash": target_h, "active_remaining": len(remaining), "record": rec}


def resolve_alarms_matching(title_substring="", before_iso=None, resolver="ANTIGRAVITY #f8365f", note=""):
    """v3.0: Belirli baslik/tarih eslesmesindeki bayat aktif alarmlari topluca guvenle kapatir."""
    sub = str(title_substring or "").strip().lower()
    active = read_active_alarms(limit=100)
    closed = []
    for a in active:
        if not isinstance(a, dict):
            continue
        t = str(a.get("title") or "").lower()
        ts = str(a.get("ts") or "")
        if sub and sub not in t:
            continue
        if before_iso and ts and ts >= str(before_iso):
            continue
        r = resolve_alarm(a.get("content_hash"), resolver=resolver, note=note)
        if r.get("resolved"):
            closed.append(a.get("content_hash"))
    return {"ok": True, "closed_count": len(closed), "closed_hashes": closed, "active_remaining": len(read_active_alarms(limit=100))}


def route_alarm(
    conn,
    source_role,
    source_session_id,
    title,
    evidence="",
    recommendation="",
    severity="P1",
    cooldown_minutes=60,
    nudge_coordinator=False,
    queue_wa_alert=None,
):
    """Bolum 5d + v2.14 cok-yollu alarm yonlendirme (sohbet + inbox(lar) + alarms-active.json + P0 WA alerts)."""
    own = conn is None
    c = conn or db.connect()
    try:
        db.init_db(c)
        now = config.now()
        now_s = now.isoformat(timespec="seconds")
        sev = str(severity or "P1").strip().upper()
        content_sig = hashlib.sha1(
            f"{sev}|{title}|{evidence}".encode("utf-8")
        ).hexdigest()[:12]
        st = db.get_state(c, _alarm_state_key(), {}) or {}
        if not isinstance(st, dict):
            st = {}
        prev = st.get(content_sig)
        suppressed = False
        if isinstance(prev, dict):
            prev_dt = config.parse_iso(prev.get("sent_at"))
            if prev_dt and (now - prev_dt) < timedelta(minutes=float(cooldown_minutes)):
                suppressed = True
        if suppressed:
            return {
                "ok": True,
                "routed": False,
                "suppressed": True,
                "reason": "duplicate_within_cooldown",
                "content_hash": content_sig,
                "last_sent_at": prev.get("sent_at"),
            }

        body = f"[{sev}] {title}"
        if evidence:
            body += f" | Kanıt: {str(evidence)[:260]}"
        if recommendation:
            body += f" | Öneri: {str(recommendation)[:180]}"

        # Yol 1 + Yol 2: APPEND-ONLY sohbet + bus.jsonl + Koordinator inbox
        posted = post_message(
            source_role,
            source_session_id,
            body,
            tag="ALARM",
            target="KOORDINATOR",
            sync_wa=False,
            conn=c,
        )
        paths_delivered = ["chat_log", "bus_jsonl", "inbox:KOORDINATOR"]

        # P0 alarmlarinda ikincil kutu (SUPERVIZOR) yedegi
        if sev == "P0":
            sup_item = {
                **posted["message"],
                "target": "SUPERVIZOR",
                "deferred_until_turn_end": _target_is_busy(c, "SUPERVIZOR"),
                "read": False,
            }
            _append_jsonl(_inbox_path("SUPERVIZOR"), sup_item)
            paths_delivered.append("inbox:SUPERVIZOR")

        # Yol 3: Makine okunur canli alarm defteri (logs/alarms-active.json)
        _record_active_alarm(
            {
                "content_hash": content_sig,
                "ts": now_s,
                "severity": sev,
                "source": posted["message"]["signature"],
                "title": str(title)[:140],
                "evidence": str(evidence)[:260],
                "recommendation": str(recommendation)[:180],
            }
        )
        paths_delivered.append("alarms_active_json")

        nudge_res = None
        if nudge_coordinator:
            coord = identities.find_agent("KOORDINATOR")
            if coord and coord.get("session_id"):
                nudge_res = opencode_client.nudge_session(
                    coord["session_id"],
                    posted["line"],
                    cwd=config.ROOT,
                )
                paths_delivered.append("coordinator_nudge")

        # Yol 4: P0 icin varsayilan olarak WA alerts kanalina da yedek alarm dus (queue_wa_alert=False verilmedikce)
        eff_wa_alert = (sev == "P0") if queue_wa_alert is None else bool(queue_wa_alert)
        wa_alert = None
        if eff_wa_alert:
            wa_alert = comptia.queue_message(
                f"🚨 {posted['message']['signature']} [{sev}] {title}\n{str(evidence)[:220]}",
                kind="alert",
                channel="alerts",
                meta={"alarm_hash": content_sig},
            )
            if wa_alert:
                paths_delivered.append("wa_alerts_outbox")

        st[content_sig] = {"sent_at": now_s, "title": str(title)[:120], "severity": sev}
        # Son 50 alarm hash'ini sakla
        if len(st) > 50:
            oldest = sorted(st.items(), key=lambda kv: (kv[1].get("sent_at") or ""))[:-50]
            for k, _ in oldest:
                st.pop(k, None)
        db.set_state(c, _alarm_state_key(), st)
        c.commit()
        return {
            "ok": True,
            "routed": True,
            "suppressed": False,
            "content_hash": content_sig,
            "paths_delivered": paths_delivered,
            "bus": posted,
            "nudge": nudge_res,
            "wa_alert": wa_alert,
        }
    finally:
        if own:
            c.close()


def nudge_agent(
    conn,
    sender_role,
    sender_session_id,
    target_role,
    reason,
    cooldown_minutes=15,
):
    """Ajanlar arasi standart durtme ([DURTME]) protokolu: cooldown + Mesaj!=Gorev kilidi (aktif turu ASLA bolmez)."""
    own = conn is None
    c = conn or db.connect()
    try:
        db.init_db(c)
        now = config.now()
        now_s = now.isoformat(timespec="seconds")
        tgt = identities.normalize_role(target_role)
        rsn = str(reason or "").strip()
        if not rsn:
            raise ValueError("Durtme nedeni (reason) bos olamaz")
        key = f"{identities.normalize_role(sender_role)}->{tgt}"
        st = db.get_state(c, "agent_bus_nudges", {}) or {}
        if not isinstance(st, dict):
            st = {}
        prev = st.get(key)
        if isinstance(prev, dict):
            pdt = config.parse_iso(prev.get("at"))
            if pdt and (now - pdt) < timedelta(minutes=float(cooldown_minutes)):
                rem = max(1, int((pdt + timedelta(minutes=float(cooldown_minutes)) - now).total_seconds()))
                return {
                    "ok": True,
                    "nudged": False,
                    "suppressed": True,
                    "reason": "nudge_cooldown",
                    "retry_after_seconds": rem,
                    "target": tgt,
                }
        posted = post_message(
            sender_role,
            sender_session_id,
            f"@{tgt} (mesaj!=gorev): {rsn}",
            tag="DURTME",
            target=tgt,
            sync_wa=False,
            conn=c,
        )
        st[key] = {"at": now_s, "reason": rsn[:140]}
        db.set_state(c, "agent_bus_nudges", st)
        c.commit()
        return {
            "ok": True,
            "nudged": True,
            "suppressed": False,
            "target": tgt,
            "deferred_until_turn_end": bool((posted.get("inbox") or {}).get("deferred_until_turn_end")),
            "bus": posted,
        }
    finally:
        if own:
            c.close()


def daily_standup(conn=None, sender_role="KOORDINATOR", session_id=None, force=False):
    """Gunluk 1 satirlik filo sohbet ozeti ([OZET]) — gunde 1 kez dedupe ile opencode-ici-sohbet.md'ye yazar."""
    own = conn is None
    c = conn or db.connect()
    try:
        db.init_db(c)
        today = config.today_str()
        last_day = db.get_state(c, "last_standup_date", None)
        if not force and last_day == today:
            return {"ok": True, "posted": False, "reason": "already_posted_today", "date": today}
        from . import core, efficiency, watchdog

        g = core.guard(c)
        cnt = g.get("counts") or {}
        wd = watchdog.check_health(c)
        eff = efficiency.compute_agent_metrics(c, recent_limit=60)
        rw = eff.get("research_window") or {}
        ob_sla = comptia.outbox_sla_stats()
        tl = tail_messages(limit=5)
        unread_total = sum((tl.get("unread_inboxes") or {}).values())
        if not session_id:
            ag = identities.find_agent(sender_role)
            session_id = (ag or {}).get("session_id") or "ses_d66faab96ffeE81PWuCHl0tN2U"
        summary = (
            f"Gunluk Standup ({today}): grup={g.get('total_groups', 0)} "
            f"(joinedChat={cnt.get('joinedChat', 0)}, pending={cnt.get('pendingCheck', 0)}, unchecked={cnt.get('unchecked', 0)}) | "
            f"cap={g.get('used', 0)}/{g.get('cap', 100)} | watchdog={wd.get('overall')} | "
            f"outbox={ob_sla.get('outbox_total', 0)} | 429={rw.get('rate_429_pct', 0)}% cap={rw.get('rate_captcha_pct', 0)}% | "
            f"okunmamis_kutu={unread_total}"
        )
        posted = post_message(sender_role, session_id, summary, tag="OZET", sync_wa=False, conn=c)
        db.set_state(c, "last_standup_date", today)
        c.commit()
        return {"ok": True, "posted": True, "date": today, "summary": summary, "bus": posted}
    finally:
        if own:
            c.close()


def send_resilient_alert(
    conn,
    source_role,
    source_session_id,
    title,
    evidence="",
    recommendation="",
    severity="P1",
    cooldown_minutes=60,
    ensure_standup_backup=True,
):
    """Round 4 A3: Tek-yollu session.prompt kaybina karsi zorunlu cok-yollu alarm + gunluk ozet yedegi."""
    al = route_alarm(
        conn,
        source_role=source_role,
        source_session_id=source_session_id,
        title=title,
        evidence=evidence,
        recommendation=recommendation,
        severity=severity,
        cooldown_minutes=cooldown_minutes,
        nudge_coordinator=False,
        queue_wa_alert=(str(severity).upper() == "P0"),
    )
    standup_res = None
    if ensure_standup_backup:
        try:
            standup_res = daily_standup(conn, sender_role=source_role, session_id=source_session_id, force=False)
        except Exception:
            standup_res = None
    return {
        "ok": bool(al.get("ok")),
        "alarm": al,
        "guaranteed_paths": al.get("paths_delivered") or [],
        "standup_backup": standup_res,
    }


def auto_standup_if_due(conn, sender_role="RAPOR", session_id=None):
    """Round 5 Madde 5: Gunluk 1 kez otomatik [OZET] standup rutini (tekrar ederse idempotent skip)."""
    return daily_standup(conn, sender_role=sender_role, session_id=session_id, force=False)


def signature_compliance_audit(limit=120):
    """Round 5 Madde 5: opencode-ici-sohbet.md son satirlarinda [ROL #6-kar] imza standardi uyum orani."""
    import re as _re

    p = _chat_log_path()
    if not p.exists():
        return {"ok": True, "checked": 0, "signed": 0, "unsigned": 0, "compliance_pct": 100.0, "unsigned_sample": []}
    sig_re = _re.compile(r"\[[A-ZÇĞİÖŞÜ0-9_-]+\s+#[A-Za-z0-9]{6}\]")
    checked = 0
    signed = 0
    unsigned_sample = []
    for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-int(limit) :]:
        s = raw.strip()
        if not s or s.startswith("#") or s.startswith("---") or s.startswith("|"):
            continue
        if s.startswith("- ") or s.startswith("["):
            checked += 1
            if sig_re.search(s):
                signed += 1
            elif len(unsigned_sample) < 8:
                unsigned_sample.append(s[:100])
    pct = round(100.0 * signed / checked, 1) if checked else 100.0
    return {
        "ok": pct >= 80.0,
        "checked": checked,
        "signed": signed,
        "unsigned": checked - signed,
        "compliance_pct": pct,
        "unsigned_sample": unsigned_sample,
    }
