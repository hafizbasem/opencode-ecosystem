# -*- coding: utf-8 -*-
"""Sorgu & Paket Bazli Verim Zekasi (Round 6 K5 + A6, v2.18).

Cozulen kok sorunlar:
- K5: 429 %45-83 duvarlari, zero-yield turlar ve TR aday tukenmesi vs kaynak korlugu ayirimi yoktu.
- A6: SQLite `research_recipes` tablosundaki 493 recetenin tamami `uses=0` idi (statik 6 terim tekrar ediliyordu).

Bu modul:
1) `select_rotated_recipes()`: `research_recipes` tablosundan en az kullanilmis / en verimli receteleri
   dondurur ve `uses`, `last_used_at` alanlarini canli gunceller.
2) `record_query_outcome()`: her arama/tur ciktisini 4 ayri kok nedene siniflandirir:
   - `productive` (yeni benzersiz kod uretildi),
   - `engine_429_blocked` (429/captcha/timeout motor duvarina takildi),
   - `candidate_exhaustion` (sonuc var ama dupe >= %80 -> gercek havuz doygunlugu, orn. TR doygunlugu!),
   - `source_blindness` (HTTP ok ama 0 sonuc -> motor o siteyi/dili indekslemiyor).
3) `diagnose_pack_yield()`: paket & motor bazli matris ve alternatif kaynak/sorgu pivot onerisi uretir.
"""

from . import config, db, efficiency

STATE_KEY = "query_intel"
MAX_RECORDS = 400


def _load(conn):
    raw = db.get_state(conn, STATE_KEY, None)
    if isinstance(raw, dict):
        return raw
    return {"packs": {}, "engines": {}, "recent": []}


def _save(conn, data):
    recent = data.get("recent") or []
    if len(recent) > MAX_RECORDS:
        data["recent"] = recent[-MAX_RECORDS:]
    db.set_state(conn, STATE_KEY, data)


def classify_query_outcome(found=0, added=0, dupes=0, outcome="ok"):
    """K5: 4-yonlu kok neden ayirimi (engine_429_blocked | candidate_exhaustion | source_blindness | productive)."""
    oc = str(outcome or "ok").strip().lower()
    if oc in ("429", "rate_limited", "captcha", "blocked", "timeout", "error"):
        return "engine_429_blocked"
    f = max(0, int(found or 0))
    a = max(0, int(added or 0))
    d = max(0, int(dupes or 0))
    if a > 0:
        return "productive"
    total_seen = max(f, a + d)
    if total_seen >= 2 and d / max(1, total_seen) >= 0.80:
        return "candidate_exhaustion"
    if total_seen == 0:
        return "source_blindness"
    return "low_yield"


def record_query_outcome(
    conn,
    pack,
    engine,
    query="",
    found=0,
    added=0,
    dupes=0,
    outcome="ok",
    note="",
    recipe_id=None,
    commit=True,
):
    """Sorgu/paket verimini kaydeder ve 4-yonlu kok neden siniflandirmasi yapar."""
    pk = str(pack or "unknown").strip().lower()
    eng = str(engine or "unknown").strip().lower()
    cls = classify_query_outcome(found=found, added=added, dupes=dupes, outcome=outcome)
    now_s = config.now_iso()

    data = _load(conn)
    packs = data.setdefault("packs", {})
    p_st = packs.setdefault(
        pk,
        {
            "turns": 0,
            "found": 0,
            "added": 0,
            "dupes": 0,
            "productive": 0,
            "engine_429_blocked": 0,
            "candidate_exhaustion": 0,
            "source_blindness": 0,
            "low_yield": 0,
            "zero_yield_streak": 0,
            "last_at": None,
        },
    )
    p_st["turns"] += 1
    p_st["found"] += max(0, int(found or 0))
    p_st["added"] += max(0, int(added or 0))
    p_st["dupes"] += max(0, int(dupes or 0))
    p_st[cls] = int(p_st.get(cls, 0)) + 1
    p_st["zero_yield_streak"] = 0 if int(added or 0) > 0 else (int(p_st.get("zero_yield_streak", 0)) + 1)
    p_st["last_at"] = now_s

    engines = data.setdefault("engines", {})
    e_st = engines.setdefault(
        eng,
        {
            "turns": 0,
            "added": 0,
            "engine_429_blocked": 0,
            "candidate_exhaustion": 0,
            "source_blindness": 0,
            "productive": 0,
            "last_at": None,
        },
    )
    e_st["turns"] += 1
    e_st["added"] += max(0, int(added or 0))
    if cls in e_st:
        e_st[cls] += 1
    e_st["last_at"] = now_s

    rec = {
        "ts": now_s,
        "pack": pk,
        "engine": eng,
        "query": str(query or "")[:120],
        "found": int(found or 0),
        "added": int(added or 0),
        "dupes": int(dupes or 0),
        "outcome": str(outcome or "ok"),
        "classification": cls,
        "note": str(note or "")[:120],
    }
    data.setdefault("recent", []).append(rec)
    _save(conn, data)

    if recipe_id is not None:
        try:
            conn.execute(
                "UPDATE research_recipes SET uses=COALESCE(uses,0)+1, last_used_at=? WHERE id=?",
                (now_s, int(recipe_id)),
            )
        except Exception:
            pass
    if commit:
        conn.commit()
    return {"ok": True, "classification": cls, "record": rec, "pack_stats": p_st}


def select_rotated_recipes(conn, pack, limit=6, consume=False):
    """A6: research_recipes tablosundan en az kullanilmis receteleri dondurur (493 recete uses=0 korlugunu bitirir!)."""
    pk = str(pack or "").strip()
    lim = max(1, min(20, int(limit or 6)))
    rows = conn.execute(
        """SELECT id, pack, lang, hl, engine, site, query, uses, last_used_at
           FROM research_recipes
           WHERE pack=?
           ORDER BY COALESCE(uses, 0) ASC, COALESCE(last_used_at, '') ASC, id ASC
           LIMIT ?""",
        (pk, lim),
    ).fetchall()
    items = [dict(r) for r in rows]
    if consume and items:
        now_s = config.now_iso()
        ids = [r["id"] for r in items]
        ph = ",".join("?" for _ in ids)
        conn.execute(
            f"UPDATE research_recipes SET uses=COALESCE(uses,0)+1, last_used_at=? WHERE id IN ({ph})",
            [now_s] + ids,
        )
        conn.commit()
    return items


def diagnose_pack_yield(conn, pack=None):
    """K5: Paket ve motor bazli verim matrisi + TR aday tukenmesi vs kaynak korlugu vs 429 duvari tanisi."""
    data = _load(conn)
    packs_map = data.get("packs") or {}
    engines_map = data.get("engines") or {}
    sh = efficiency.get_source_health(conn)
    blocked = set(sh.get("blocked_sources") or [])
    clean_rec = [s for s in (sh.get("recommended") or []) if s not in blocked][:6]

    # DB'den canli paket/dil havuz tazeligi
    tr_pending = int(conn.execute("SELECT COUNT(*) c FROM groups WHERE status='pending_check' AND lang='tr'").fetchone()["c"] or 0)
    tr_joined = int(conn.execute("SELECT COUNT(*) c FROM groups WHERE status IN ('joined','requested') AND lang='tr'").fetchone()["c"] or 0)
    rec_tot = int(conn.execute("SELECT COUNT(*) c FROM research_recipes").fetchone()["c"] or 0)
    rec_used = int(conn.execute("SELECT COUNT(*) c FROM research_recipes WHERE COALESCE(uses,0)>0").fetchone()["c"] or 0)

    out_packs = []
    target_keys = [pack] if pack and pack in packs_map else sorted(packs_map.keys())
    for pk in target_keys:
        st = packs_map[pk]
        turns = max(1, int(st.get("turns") or 1))
        blk = int(st.get("engine_429_blocked") or 0)
        exh = int(st.get("candidate_exhaustion") or 0)
        bln = int(st.get("source_blindness") or 0)
        prd = int(st.get("productive") or 0)
        if blk >= exh and blk >= bln and blk / turns >= 0.40:
            dominant = "engine_429_wall"
            action = f"429/captcha motor duvarini atla -> temiz kaynaklara gec: {', '.join(clean_rec[:4])}"
        elif exh >= bln and exh / turns >= 0.40:
            dominant = "candidate_exhaustion"
            action = "Aday havuzu doymus (dupe>=%80) -> yeni recete/sezon/sosyal medya (TikTok/IG/Telegram) pivotu yap"
        elif bln / turns >= 0.40:
            dominant = "source_blindness"
            action = "Kaynak korlugu (0 sonuc) -> site: filtresini kaldir veya alternatif motor/yerel dil sorgusuna gec"
        elif prd > 0:
            dominant = "healthy_productive"
            action = "Verimli; mevcut kaynak + recete rotasyonuna devam et"
        else:
            dominant = "low_yield"
            action = "Recete rotasyonu ve yeni anahtar kelime deneyi yap"
        out_packs.append(
            {
                "pack": pk,
                "turns": st.get("turns", 0),
                "added": st.get("added", 0),
                "dupes": st.get("dupes", 0),
                "zero_yield_streak": st.get("zero_yield_streak", 0),
                "dominant_diagnosis": dominant,
                "breakdown": {
                    "productive": prd,
                    "engine_429_blocked": blk,
                    "candidate_exhaustion": exh,
                    "source_blindness": bln,
                },
                "recommendation": action,
            }
        )

    return {
        "ok": True,
        "recipes_total": rec_tot,
        "recipes_used": rec_used,
        "recipes_unused_pct": round(100.0 * max(0, rec_tot - rec_used) / max(1, rec_tot), 1),
        "tr_pool": {"pending_check": tr_pending, "joined_or_requested": tr_joined},
        "blocked_engines": sorted(blocked),
        "clean_recommended_engines": clean_rec,
        "packs": out_packs,
        "engines": engines_map,
    }


def closed_loop_rotation_feedback(conn):
    """Round 10 O1 + Round 22 F3/P1#10: research_yield + agent_runs (added/run) + 429% + olu kaynak dislamasi."""
    diag = diagnose_pack_yield(conn)
    ymap = db.get_state(conn, "research_yield", {}) or {}
    dead = getattr(efficiency, "DEAD_ZERO_JOIN_SOURCES", frozenset({"ecosia", "watmes.com", "startpage"}))
    clean = [e for e in (diag.get("clean_recommended_engines") or ["bing", "ddg_html", "yahoo", "yandex_tr", "instagram", "t.me"]) if str(e).lower() not in dead]
    if not clean:
        clean = ["bing", "ddg_html", "yahoo", "yandex_tr", "t.me", "facebook"]
    blocked = set(diag.get("blocked_engines") or []) | set(dead)

    # Round-22 P1 #10: gercek agent_runs sayisini added/run verim oranina bagla (eu-diaspora 68->1 asla healthy sayilmaz!)
    run_counts = {}
    try:
        for r in conn.execute(
            "SELECT agent, COUNT(*) c FROM agent_runs WHERE agent LIKE 'research-%' GROUP BY agent"
        ).fetchall():
            pk_name = str(r["agent"]).replace("research-", "", 1)
            run_counts[pk_name] = int(r["c"] or 0)
    except Exception:
        pass

    actions = []
    pack_index = {p["pack"]: p for p in (diag.get("packs") or [])}
    all_packs = sorted(set(pack_index.keys()) | set(ymap.keys()) | set(run_counts.keys()))
    for pk in all_packs:
        pi = pack_index.get(pk) or {}
        yi = ymap.get(pk) or {}
        dupe_rate = float(yi.get("dupe_rate") or 0.0)
        added_tot = int(yi.get("added") or pi.get("added") or 0)
        runs_n = int(run_counts.get(pk) or pi.get("turns") or 0)
        added_per_run = round(added_tot / float(max(1, runs_n)), 4) if runs_n > 0 else 0.0
        bd = pi.get("breakdown") or {}
        turns_i = max(1, int(pi.get("turns") or 0))
        rate_429_pct = round(100.0 * int(bd.get("engine_429_blocked") or 0) / turns_i, 1) if pi.get("turns") else 0.0

        dom = pi.get("dominant_diagnosis")
        if not dom or dom == "healthy_productive":
            if rate_429_pct >= 50.0:
                dom = "engine_429_wall"
            elif dupe_rate >= 0.80:
                dom = "candidate_exhaustion"
            elif runs_n >= 20 and added_per_run < 0.08:
                dom = "low_yield_pivot"
            elif added_tot == 0 and int(yi.get("files") or 0) >= 2:
                dom = "source_blindness"
            elif not dom:
                dom = "healthy_productive"
        next_recipes = select_rotated_recipes(conn, pk, limit=3, consume=False)
        next_engine = clean[0] if clean else "bing"
        for nr in next_recipes:
            eng = str(nr.get("engine") or "").lower()
            if eng and eng not in blocked:
                next_engine = eng
                break
        actions.append(
            {
                "pack": pk,
                "runs": runs_n,
                "diagnosis": dom,
                "historical_added": added_tot,
                "added_per_run": added_per_run,
                "rate_429_pct": rate_429_pct,
                "historical_dupe_rate": round(dupe_rate, 3),
                "recommended_next_engine": next_engine,
                "unused_recipes_sample": [r["query"] for r in next_recipes],
                "pivot_required": dom in ("engine_429_wall", "candidate_exhaustion", "source_blindness", "low_yield_pivot"),
            }
        )
    return {
        "ok": True,
        "now_utc": config.now_utc_iso(),
        "recipes_unused_pct": diag["recipes_unused_pct"],
        "blocked_engines": sorted(blocked),
        "dead_sources_excluded": sorted(dead),
        "clean_engines": clean,
        "packs_evaluated": len(actions),
        "pivots_recommended": sum(1 for a in actions if a["pivot_required"]),
        "actions": actions,
    }
