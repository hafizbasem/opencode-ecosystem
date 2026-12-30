# -*- coding: utf-8 -*-
"""Paralel HTTP dogrulama + gecici hata retry politikasi, adaptif 429 frenleme ve alarm (P1, v2.11)."""

import concurrent.futures
import html
import random
import re
import time
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from . import config, db, core

VALID_STATUSES_TO_PROMOTE = ("unchecked", "expired")
BACKOFF_SCHEDULE_SEC = (180, 600, 1800, 7200, 21600)  # 3dk, 10dk, 30dk, 2sa, 6sa
MAX_TRANSIENT_RETRIES = 5
QUARANTINE_COOLDOWN_SEC = 86400  # 24 saat (kalici dondurma yok)

PERMANENT_INVALID_RE = re.compile(
    r"(invite link was reset|this invite link is no longer valid|"
    r"couldn['’]t find|link has expired|link is invalid|group doesn['’]t exist)",
    re.IGNORECASE,
)


def _fetch(url, timeout):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": config.CONFIG["validation"]["user_agent"],
            "Accept-Language": "en-US,en;q=0.9,tr;q=0.8,ar;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(65536).decode("utf-8", "ignore")


def _wa_429_circuit_path():
    return config.ROOT / "data" / "wa_http_429_circuit.json"


def _is_wa_429_circuit_open():
    try:
        import json

        p = _wa_429_circuit_path()
        if not p.exists():
            return False
        st = json.loads(p.read_text(encoding="utf-8"))
        return time.time() < float(st.get("open_until_epoch", 0))
    except Exception:
        return False


def _trip_wa_429_circuit(reason="py_http_429"):
    try:
        import json

        p = _wa_429_circuit_path()
        st = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        hits = int(st.get("hits", 0)) + 1
        cooldown = (
            600
            if hits == 1
            else (1800 if hits == 2 else (7200 if hits == 3 else 21600))
        )
        st = {
            "open_until_epoch": int(time.time()) + cooldown,
            "hits": hits,
            "last_at": config.now_iso(),
            "reason": reason,
        }
        p.write_text(json.dumps(st, indent=2), encoding="utf-8")
    except Exception:
        pass


def check_code(code, timeout=None):
    """Tek bir davet kodunu HTTP og:title ile siniflandir (K-65 429 devre kesici + Microlink yedekli).

    Donus: (code, status, info)
      status: VALID | INVALID | TRANSIENT | ERR
    """
    timeout = timeout or config.CONFIG["validation"].get("timeout_sec", 10)
    url = "https://chat.whatsapp.com/" + code
    # K-65: Respect shared 429 circuit breaker so Python never resets WhatsApp IP cooldown!
    if _is_wa_429_circuit_open():
        try:
            ml_url = "https://api.microlink.io/?url=" + urllib.parse.quote(url, safe="")
            req = urllib.request.Request(
                ml_url,
                headers={
                    "User-Agent": config.CONFIG["validation"]["user_agent"],
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=11) as r:
                d = json.loads(r.read(65536).decode("utf-8", "ignore"))
                if d.get("status") == "success":
                    t = html.unescape(
                        str((d.get("data") or {}).get("title") or "")
                    ).strip()
                    if t and t.lower() not in ("whatsapp group invite", "whatsapp"):
                        return code, "VALID", t
                    return code, "INVALID", "no og:title (microlink)"
        except Exception:
            pass
        return code, "TRANSIENT", "HTTP 429 (shared circuit open)"
    try:
        body = _fetch(url, timeout)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return code, "INVALID", f"HTTP {e.code}"
        if e.code == 429:
            _trip_wa_429_circuit("py_validate_429")
        ra = ""
        try:
            ra_hdr = e.headers.get("Retry-After") if e.headers else None
            if ra_hdr:
                ra = f" retry-after={ra_hdr}"
        except Exception:
            pass
        return code, "TRANSIENT", f"HTTP {e.code}{ra}"[:120]
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return code, "TRANSIENT", str(e)[:120]
    except Exception as e:
        return code, "ERR", str(e)[:120]

    m = re.search(
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']*)', body
    )
    if not m:
        m = re.search(
            r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']og:title["\']',
            body,
        )
    if m and m.group(1).strip():
        return code, "VALID", html.unescape(m.group(1)).strip()
    if PERMANENT_INVALID_RE.search(body[:30000]):
        return code, "INVALID", "reset/invalid invite page"
    return code, "INVALID", "no og:title"


def _load_retry_state(conn):
    raw = db.get_state(conn, "validate_retry_state", {}) or {}
    return raw if isinstance(raw, dict) else {}


def _is_transient(status, info):
    if status == "TRANSIENT":
        return True
    if status == "ERR" and not any(x in str(info) for x in ("404", "410")):
        return True
    return False


def recommended_validate_capacity(conn):
    """Round 4 C3 + Round 22 F5: taze (validated_at IS NULL) vs stuck unchecked ayrimiyla batch40/threads4 kapasitesi."""
    c = core.counts(conn)
    pend = int(c.get("pendingCheck") or 0)
    unch_total = int(c.get("unchecked") or 0)
    unch_fresh = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE status='unchecked' AND validated_at IS NULL"
        ).fetchone()["c"]
        or 0
    )
    unch_stuck = max(0, unch_total - unch_fresh)
    base_threads = max(1, int(config.CONFIG["validation"].get("threads", 12)))
    if pend >= 900:
        rec_batch = min(max(unch_fresh, 40) if unch_fresh > 0 else 40, 40)
        rec_threads = min(base_threads, 4)
        mode = "fresh_fast_batch40"
    elif pend >= 500:
        rec_batch = min(max(unch_fresh, 40), 100)
        rec_threads = min(base_threads, 8)
        mode = "balanced"
    else:
        rec_batch = min(unch_total, 250)
        rec_threads = base_threads
        mode = "full_throughput"
    return {
        "ok": True,
        "mode": mode,
        "pending_check": pend,
        "unchecked": unch_total,
        "unchecked_fresh": unch_fresh,
        "unchecked_stuck": unch_stuck,
        "recommended_batch_limit": rec_batch,
        "recommended_threads": rec_threads,
    }


def pre_filter_unchecked(conn, codes=None):
    """Round 4 C3: HTTP istegi atmadan ONCE kesin spam/alakasiz adaylari (OFF_TOPIC_BLOCK_RE) eleyip HTTP 429 tasarrufu saglar."""
    from . import efficiency, topics

    active_t = topics.get_active_topic(conn)
    if codes is None:
        rows = conn.execute(
            "SELECT code, name, hint, note, region, source, topic FROM groups WHERE status='unchecked' AND validated_at IS NULL ORDER BY id ASC"
        ).fetchall()
    else:
        if not codes:
            return {"kept": [], "filtered_spam": []}
        rows = conn.execute(
            f"SELECT code, name, hint, note, region, source, topic FROM groups WHERE code IN ({','.join('?' * len(codes))})",
            list(codes),
        ).fetchall()

    now_s = config.now_iso()
    kept_scored = []
    filtered_spam = []
    for r in rows:
        d = dict(r)
        txt = f"{d.get('name') or ''} {d.get('hint') or ''}".strip()
        # Global spam (webinar/crypto/forex/betting vb.) -> 0 HTTP istegi ile dogrudan skipped_irrelevant!
        if txt and (
            efficiency.OFF_TOPIC_BLOCK_RE.search(txt)
            or topics.GLOBAL_SPAM_RE.search(txt)
        ):
            conn.execute(
                "UPDATE groups SET status='skipped_irrelevant', validated_at=?, validation_note='pre_validate_off_topic', updated_at=? WHERE code=? AND status='unchecked'",
                (now_s, now_s, d["code"]),
            )
            filtered_spam.append(d["code"])
            continue
        rel = topics.score_topic_relevance(
            d, topic_slug=d.get("topic") or active_t["slug"]
        )
        kept_scored.append(
            (
                1 if rel.get("passed") else 0,
                float(rel.get("score_delta", 0.0)),
                d["code"],
            )
        )

    if filtered_spam:
        conn.commit()
    kept_scored.sort(key=lambda x: (-x[0], -x[1]))
    return {
        "kept": [x[2] for x in kept_scored],
        "filtered_spam": filtered_spam,
    }


def validate_and_apply(
    conn,
    codes=None,
    all_unchecked=False,
    retry_failed=False,
    quiet=False,
    max_codes=None,
    pre_filter=True,
    auto_scale=False,
    max_print_lines=12,
    verbose=False,
):
    """codes verilirse onlari, all_unchecked ise DB'deki dogrulanmamis unchecked kayitlari dogrular.

    Gecici hatalar (429/5xx/timeout/DNS) validated_at isaretlemez; ustel geri cekilme
    (validate_retry_state) ile tekrar denenir ve %25+ gecici hata oraninda alarm uretir.
    Round 4 C3 + Round 5 Madde 3: HTTP oncesi spam on-elemesi (pre_filter=True) + kuyruga gore
    otomatik kapasite/is-parcacigi olcekleme (auto_scale=True).
    """
    now = config.now()
    retry_state = _load_retry_state(conn)
    skipped_backoff = 0
    pre_filtered_spam = 0
    cap_rec = recommended_validate_capacity(conn)
    if auto_scale and all_unchecked and max_codes is None:
        max_codes = max(1, int(cap_rec.get("recommended_batch_limit") or 100))

    if all_unchecked:
        if pre_filter and not retry_failed:
            pf = pre_filter_unchecked(conn)
            raw_codes = pf["kept"]
            pre_filtered_spam = len(pf["filtered_spam"])
        else:
            q = "SELECT code FROM groups WHERE status='unchecked'"
            if not retry_failed:
                q += " AND validated_at IS NULL"
            q += " ORDER BY id ASC"
            raw_codes = [r["code"] for r in conn.execute(q).fetchall()]
        if not retry_failed:
            codes = []
            for c in raw_codes:
                rs = retry_state.get(c)
                if isinstance(rs, dict) and rs.get("next_retry_at"):
                    nrt = config.parse_iso(rs["next_retry_at"])
                    if nrt and nrt > now:
                        skipped_backoff += 1
                        continue
                codes.append(c)
        else:
            codes = raw_codes

    codes = list(dict.fromkeys([c.strip() for c in (codes or []) if c and c.strip()]))
    if max_codes is not None and int(max_codes) > 0:
        codes = codes[: int(max_codes)]
    if not codes:
        return {
            "ok": True,
            "total": 0,
            "valid": 0,
            "promoted": 0,
            "transient": 0,
            "invalid": 0,
            "rate_429": 0,
            "skipped_backoff": skipped_backoff,
            "pre_filtered_spam": pre_filtered_spam,
            "capacity": recommended_validate_capacity(conn),
            "alarm": db.get_state(conn, "validate_alarm", None),
            "lines": [],
            "counts": core.counts(conn),
        }

    threads = (
        max(1, int(cap_rec.get("recommended_threads") or 4))
        if auto_scale
        else max(1, int(config.CONFIG["validation"].get("threads", 12)))
    )
    results = []
    rate_429 = 0
    # Kucuk dilimler halinde paralel calistir; 429 algilanirsa adaptif olarak yavasla
    chunk_size = max(threads * 2, 16)
    idx = 0
    throttled = False
    while idx < len(codes):
        if throttled:
            c = codes[idx]
            idx += 1
            time.sleep(0.35 + random.uniform(0.05, 0.25))
            res = check_code(c)
            results.append(res)
            if "429" in str(res[2]):
                rate_429 += 1
        else:
            chunk = codes[idx : idx + chunk_size]
            idx += len(chunk)
            with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as ex:
                for res in ex.map(check_code, chunk):
                    results.append(res)
                    if "429" in str(res[2]):
                        rate_429 += 1
            if rate_429 >= 2:
                throttled = True

    now_s = config.now_iso()
    now = config.now()
    valid = 0
    promoted = 0
    transient = 0
    invalid = 0
    lines = []

    for code, status, info in results:
        line = f"{status}\t{code}\t{info}"
        lines.append(line)
        if status == "VALID":
            valid += 1
        row = conn.execute(
            "SELECT status, name FROM groups WHERE code=?", (code,)
        ).fetchone()
        if not row:
            continue
        st = row["status"]
        if status == "VALID":
            retry_state.pop(code, None)
            if st in VALID_STATUSES_TO_PROMOTE:
                nm = row["name"] or info[:120]
                conn.execute(
                    "UPDATE groups SET status='pending_check', name=?, validated_at=?, validation_note=NULL, updated_at=? WHERE code=?",
                    (nm, now_s, now_s, code),
                )
                promoted += 1
            else:
                if not row["name"]:
                    conn.execute(
                        "UPDATE groups SET name=?, validated_at=?, updated_at=? WHERE code=?",
                        (info[:120], now_s, now_s, code),
                    )
                else:
                    conn.execute(
                        "UPDATE groups SET validated_at=?, updated_at=? WHERE code=?",
                        (now_s, now_s, code),
                    )
        elif _is_transient(status, info):
            transient += 1
            prev = retry_state.get(code) or {}
            attempts = int(prev.get("attempts", 0)) + 1
            if attempts > MAX_TRANSIENT_RETRIES:
                backoff_s = QUARANTINE_COOLDOWN_SEC
                note_s = f"transient_max_retries({attempts}): {str(info)[:110]}"
            else:
                backoff_s = BACKOFF_SCHEDULE_SEC[
                    min(attempts - 1, len(BACKOFF_SCHEDULE_SEC) - 1)
                ]
                note_s = f"transient({attempts}): {str(info)[:120]}"
            next_retry = (now + timedelta(seconds=backoff_s)).isoformat(
                timespec="seconds"
            )
            retry_state[code] = {
                "attempts": attempts,
                "next_retry_at": next_retry,
                "last_error": str(info)[:120],
                "last_at": now_s,
            }
            # Gecici hata: validated_at NULL kalir, backoff suresi dolunca yeniden denenir
            conn.execute(
                "UPDATE groups SET validation_note=?, updated_at=? WHERE code=?",
                (note_s[:160], now_s, code),
            )
        else:
            invalid += 1
            retry_state.pop(code, None)
            conn.execute(
                "UPDATE groups SET validated_at=?, validation_note=?, updated_at=? WHERE code=?",
                (now_s, str(info)[:160], now_s, code),
            )

    # retry_state budama (en fazla 1000 kayit)
    if len(retry_state) > 1000:
        ordered = sorted(
            retry_state.items(),
            key=lambda kv: str((kv[1] or {}).get("last_at") or ""),
            reverse=True,
        )
        retry_state = dict(ordered[:1000])
    db.set_state(conn, "validate_retry_state", retry_state)

    # Alarm degerlendirmesi
    total_n = len(results)
    transient_ratio = (transient / total_n) if total_n else 0.0
    alarm = db.get_state(conn, "validate_alarm", None)
    if (total_n >= 5 and transient_ratio >= 0.25) or rate_429 >= 3:
        alarm = {
            "active": True,
            "at": now_s,
            "total": total_n,
            "transient": transient,
            "rate_429": rate_429,
            "ratio": round(transient_ratio, 3),
            "throttled": throttled,
            "message": f"Dogrulama gecici hata sicramasi: {transient}/{total_n} ({round(transient_ratio * 100)}%), HTTP 429={rate_429}",
        }
        db.set_state(conn, "validate_alarm", alarm)
        core.event(conn, "validate_alarm", alarm["message"], alarm)
    elif total_n >= 3 and transient_ratio < 0.15 and rate_429 == 0:
        if isinstance(alarm, dict) and alarm.get("active"):
            alarm = {"active": False, "cleared_at": now_s, "last_total": total_n}
            db.set_state(conn, "validate_alarm", alarm)

    conn.commit()
    if not quiet:
        if verbose or max_print_lines is None or len(lines) <= int(max_print_lines):
            for l in lines:
                print(l)
        else:
            # Round 5 EK: Validate (#GSba3n) baglam sismesini onle — once VALID satirlarini goster, gerisini ozetle
            valid_first = [l for l in lines if l.startswith("VALID\t")]
            other_lines = [l for l in lines if not l.startswith("VALID\t")]
            cap = max(1, int(max_print_lines))
            shown = (valid_first + other_lines)[:cap]
            for l in shown:
                print(l)
            omitted = len(lines) - len(shown)
            if omitted > 0:
                print(
                    f"[...{omitted} satir baglam korumasi icin kisaltildi: valid={valid} promoted={promoted} transient={transient} invalid={invalid} 429={rate_429}]"
                )
    core.append_log(
        f"[{now_s}] Toplu HTTP dogrulama: {valid}/{total_n} gecerli, {promoted} promo, {transient} gecici (429={rate_429}, backoff_skip={skipped_backoff})"
    )
    core.event(
        conn,
        "validate",
        f"Toplu HTTP dogrulama: {valid}/{total_n} gecerli, {promoted} promo, {transient} gecici",
        {
            "valid": valid,
            "total": total_n,
            "promoted": promoted,
            "transient": transient,
            "invalid": invalid,
            "rate_429": rate_429,
            "skipped_backoff": skipped_backoff,
            "throttled": throttled,
            "codes": codes[:50],
        },
    )
    conn.commit()
    return {
        "ok": True,
        "total": total_n,
        "valid": valid,
        "promoted": promoted,
        "transient": transient,
        "invalid": invalid,
        "rate_429": rate_429,
        "skipped_backoff": skipped_backoff,
        "pre_filtered_spam": pre_filtered_spam,
        "capacity": recommended_validate_capacity(conn),
        "alarm": alarm,
        "lines": lines,
        "counts": core.counts(conn),
    }
