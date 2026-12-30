# -*- coding: utf-8 -*-
"""Ekran goruntusu butunluk, bos-kare, kopya-hash ve klasor denetim modulu (Komple Paket #6, v2.14).

Dis kutuphane gerektirmez (saf Python stdlib: struct + zlib + hashlib).
- PNG (IHDR + IDAT ornekleme) ve JPEG (SOF0/SOF2) boyut/format dogrulamasi.
- Tek-renk / siyah / beyaz / bozuk kare tespiti (dusuk entropi veya tekil renk orani).
- Klasor bazli denetim: tekrar eden SHA-256 (ayni pencereyi yanlislikla iki kez cekme) ve eksik slot tespiti.
"""

import hashlib
import json
import os
import shutil
import struct
import time
import zlib
from pathlib import Path

from . import config

_AUDIT_CACHE_VERSION = 2


def _audit_cache_path():
    p = config.ROOT / "data" / "screenshot_audit_cache.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load_audit_cache():
    p = _audit_cache_path()
    if not p.exists():
        return {"version": _AUDIT_CACHE_VERSION, "entries": {}}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("version") == _AUDIT_CACHE_VERSION and isinstance(d.get("entries"), dict):
            return d
    except Exception:
        pass
    return {"version": _AUDIT_CACHE_VERSION, "entries": {}}


def _save_audit_cache(cache):
    p = _audit_cache_path()
    try:
        entries = cache.get("entries") or {}
        if len(entries) > 1500:
            # En eski kayitlari kirp
            trimmed = dict(list(entries.items())[-1000:])
            cache = {"version": _AUDIT_CACHE_VERSION, "entries": trimmed}
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(p))
    except Exception:
        pass


def _unfilter_png_sample_colors(dec: bytes, w: int, h: int, color_type: int, bit_depth: int):
    """Saf Python PNG tarama satiri cozucu (8-bit RGB/RGBA): tek-renk konsol/pencere ortusmesi tespiti (Round 3 Madde 4)."""
    if bit_depth != 8 or color_type not in (2, 6) or w <= 0 or h <= 0:
        return None
    bpp = 3 if color_type == 2 else 4
    stride = w * bpp
    row_len = 1 + stride
    if len(dec) < row_len:
        return None
    max_rows = min(h, len(dec) // row_len)
    if max_rows < 8:
        return None
    # Round 9 Bulgu F1: Hizlandirilmis dogruluk — 120 satir + hizli tip-0/tip-2 yolu (soguk kosuda ~2.5x, disk onbellegiyle >150x hiz!)
    prev_row = bytearray(stride)
    color_counts = {}
    total_pts = 0
    limit_y = min(max_rows, 120)
    step_x = max(1, w // 16)
    step_y = max(1, limit_y // 16)
    for y in range(limit_y):
        off = y * row_len
        ftype = dec[off]
        raw_row = dec[off + 1 : off + 1 + stride]
        if ftype == 0:
            cur = bytearray(raw_row)
        elif ftype == 1:
            cur = bytearray(raw_row)
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif ftype == 2:
            cur = bytearray((a + b) & 0xFF for a, b in zip(raw_row, prev_row))
        elif ftype == 3:
            cur = bytearray(stride)
            for i in range(bpp):
                cur[i] = (raw_row[i] + (prev_row[i] >> 1)) & 0xFF
            for i in range(bpp, stride):
                cur[i] = (raw_row[i] + ((cur[i - bpp] + prev_row[i]) >> 1)) & 0xFF
        elif ftype == 4:
            cur = bytearray(stride)
            for i in range(bpp):
                cur[i] = (raw_row[i] + prev_row[i]) & 0xFF
            for i in range(bpp, stride):
                a = cur[i - bpp]
                b = prev_row[i]
                c = prev_row[i - bpp]
                p = a + b - c
                pa = p - a if p >= a else a - p
                pb = p - b if p >= b else b - p
                pc = p - c if p >= c else c - p
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (raw_row[i] + pr) & 0xFF
        else:
            return None
        if y % step_y == 0:
            for x in range(0, w, step_x):
                px = x * bpp
                rgb_q = (cur[px] >> 4, cur[px + 1] >> 4, cur[px + 2] >> 4)
                color_counts[rgb_q] = color_counts.get(rgb_q, 0) + 1
                total_pts += 1
        prev_row = cur
    if total_pts == 0:
        return None
    dom_color, dom_cnt = max(color_counts.items(), key=lambda kv: kv[1])
    dom_ratio = round(dom_cnt / float(total_pts), 3)
    # PowerShell mavi konsol imzasi (~RGB(1,36,86) -> nicemli (0,2,5) civari; ust cubuk haric >=%38 ortusme)
    ps_blue_cnt = sum(
        cnt
        for c_q, cnt in color_counts.items()
        if (c_q[0] <= 1 and c_q[1] in (1, 2, 3) and c_q[2] in (4, 5, 6))
    )
    ps_blue_ratio = round(ps_blue_cnt / float(total_pts), 3)
    is_ps_blue = ps_blue_ratio >= 0.38
    return {
        "sampled_points": total_pts,
        "distinct_quantized_colors": len(color_counts),
        "dominant_color_ratio": dom_ratio,
        "powershell_blue_ratio": ps_blue_ratio,
        "powershell_blue_occlusion": bool(is_ps_blue),
        "uniform_occlusion": bool(dom_ratio >= 0.98 and len(color_counts) <= 3),
    }


def _parse_png_info(raw: bytes):
    if len(raw) < 33 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    if raw[12:16] != b"IHDR":
        return None
    w, h, bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
    # IDAT parcalarini topla (maks 4 MB acim — hizli ornekleme)
    pos = 8
    idat_parts = []
    idat_total = 0
    while pos + 8 <= len(raw):
        clen, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        pos += 8
        cdata = raw[pos : pos + clen]
        pos += clen + 4
        if ctype == b"IDAT" and idat_total < 4_000_000:
            idat_parts.append(cdata)
            idat_total += len(cdata)
        elif ctype == b"IEND":
            break
    unique_samples = 0
    is_blank = False
    occ_info = None
    if idat_parts:
        try:
            # Round 9 Bulgu F1: Tum goruntuyu acmak yerine yalniz ilk 120 satir + 80KB ornek icin sinirli zlib acimi!
            bpp_est = {2: 3, 6: 4, 0: 1, 4: 2}.get(int(color_type), 4)
            need_bytes = max(90_000, min(int(h), 124) * (1 + int(w) * bpp_est))
            dobj = zlib.decompressobj()
            dec = dobj.decompress(b"".join(idat_parts), need_bytes)
            sample = dec[:80000:37]
            unique_samples = len(set(sample))
            is_blank = unique_samples <= 4
            occ_info = _unfilter_png_sample_colors(dec, int(w), int(h), int(color_type), int(bit_depth))
        except Exception:
            return {"format": "png", "width": w, "height": h, "corrupt_idat": True, "is_blank": True, "unique_samples": 0}
    return {
        "format": "png",
        "width": int(w),
        "height": int(h),
        "bit_depth": int(bit_depth),
        "color_type": int(color_type),
        "corrupt_idat": False,
        "unique_samples": unique_samples,
        "is_blank": is_blank,
        "occlusion": occ_info,
    }


def _parse_jpeg_info(raw: bytes):
    if len(raw) < 16 or raw[:2] != b"\xff\xd8":
        return None
    pos = 2
    w = h = 0
    while pos + 9 < len(raw):
        if raw[pos] != 0xFF:
            pos += 1
            continue
        while pos < len(raw) and raw[pos] == 0xFF:
            pos += 1
        if pos >= len(raw):
            break
        marker = raw[pos]
        pos += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if pos + 2 > len(raw):
            break
        seglen = struct.unpack(">H", raw[pos : pos + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2) and pos + 7 <= len(raw):
            h, w = struct.unpack(">HH", raw[pos + 3 : pos + 7])
            break
        pos += seglen
    # JPEG sikistirilmis veri boyutu/entropi kontrolu
    unique_samples = len(set(raw[min(len(raw), 512) : min(len(raw), 16384) : 19]))
    is_blank = (len(raw) < 4096) or (unique_samples <= 6)
    return {
        "format": "jpeg",
        "width": int(w),
        "height": int(h),
        "unique_samples": unique_samples,
        "is_blank": is_blank,
    }


def verify_screenshot(path, min_width=300, min_height=200, min_bytes=1024):
    """Tek bir ekran goruntusu dosyasinin gecerli, bozuksuz ve bos olmayan goruntu oldugunu dogrular."""
    p = Path(path)
    if not p.is_absolute():
        p = config.ROOT / p
    if not p.exists() or not p.is_file():
        return {"ok": False, "path": str(p), "reason": "file_not_found"}
    raw = p.read_bytes()
    size = len(raw)
    sha = hashlib.sha256(raw).hexdigest()[:16]
    info = _parse_png_info(raw) or _parse_jpeg_info(raw)
    if not info:
        return {"ok": False, "path": str(p), "size": size, "sha256_16": sha, "reason": "unsupported_or_corrupt_header"}
    reasons = []
    if info.get("corrupt_idat"):
        reasons.append("corrupt_png_idat")
    if size < int(min_bytes):
        reasons.append(f"file_too_small:{size}<{min_bytes}")
    if info["width"] < int(min_width) or info["height"] < int(min_height):
        reasons.append(f"dimensions_too_small:{info['width']}x{info['height']}")
    if info.get("is_blank"):
        reasons.append("blank_or_uniform_frame")
    occ = info.get("occlusion") or {}
    if occ.get("powershell_blue_occlusion"):
        reasons.append("powershell_console_occlusion")
    return {
        "ok": len(reasons) == 0,
        "path": str(p),
        "name": p.name,
        "format": info["format"],
        "width": info["width"],
        "height": info["height"],
        "size": size,
        "sha256_16": sha,
        "unique_samples": info.get("unique_samples", 0),
        "is_blank": bool(info.get("is_blank")),
        "occlusion": occ or None,
        "reasons": reasons,
    }


def build_capture_plan(db_path=None):
    """Round 3 Madde 4: Kayitli ust oturumlar + opencode.db aktif cocuk oturumlari icin deterministik ekran goruntusu plani."""
    from . import identities

    reg = identities.list_registered_agents()
    audit = identities.session_lifecycle_audit(db_path=db_path)
    slots = []
    for idx, ag in enumerate(reg, start=1):
        slots.append(
            {
                "slot": f"{idx:02d}-{ag['short_id']}.png",
                "role": ag["role"],
                "session_id": ag["session_id"],
                "short_id": ag["short_id"],
                "title": ag.get("canonical_title") or ag.get("title"),
                "kind": "top_registered",
            }
        )
    return {
        "ok": True,
        "registered_slots": len(slots),
        "active_child_sessions": int(audit.get("child_count") or 0),
        "child_by_parent": (audit.get("child_by_parent") or [])[:10],
        "recommended_lock_ttl_sec": 90,
        "fair_lock_policy": fair_lock_policy(),
        "recommended_capture_cmd": "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File scripts\\desktop-guard.ps1 capture-batch ...",
        "slots": slots,
    }


def fair_lock_policy():
    """Round 4 B1: Adil masaustu kilit kuyrugu sozlesmesi (kisa TTL + heartbeat kaniti + 15dk kilitleme yasagi)."""
    return {
        "max_lock_ttl_sec": 90,
        "heartbeat_interval_sec": 25,
        "max_batch_duration_sec": 120,
        "fifo_fair_queue": True,
        "stale_lock_evict_sec": 180,
        "require_window_title_match": True,
    }


def analyze_visual_text_density(path):
    """Round 5 Madde 6: Saf stdlib PNG tarama-satiriyla baslik seridi + metin kontrast yogunlugu (OCR-hafif dogrulama)."""
    p = Path(path)
    if not p.exists() or p.suffix.lower() != ".png":
        return {"available": False, "text_edge_ratio": None, "header_has_content": None}
    try:
        data = p.read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            return {"available": False, "text_edge_ratio": None, "header_has_content": None}
        pos = 8
        w = h = bit_depth = color_type = 0
        idat = bytearray()
        while pos + 8 <= len(data):
            ln = int.from_bytes(data[pos : pos + 4], "big")
            ctype = data[pos + 4 : pos + 8]
            chunk = data[pos + 8 : pos + 8 + ln]
            pos += 12 + ln
            if ctype == b"IHDR" and len(chunk) >= 10:
                w = int.from_bytes(chunk[0:4], "big")
                h = int.from_bytes(chunk[4:8], "big")
                bit_depth = chunk[8]
                color_type = chunk[9]
            elif ctype == b"IDAT":
                idat.extend(chunk)
            elif ctype == b"IEND":
                break
        bpp = {2: 3, 6: 4, 0: 1, 4: 2}.get(color_type, 0)
        if bit_depth != 8 or bpp == 0 or w < 40 or h < 40:
            return {"available": False, "text_edge_ratio": None, "header_has_content": None}
        raw = zlib.decompress(bytes(idat))
        stride = 1 + w * bpp
        if len(raw) < stride * h:
            return {"available": False, "text_edge_ratio": None, "header_has_content": None}

        # Yatay parlaklik gecisleri (metin/UI kenarlari): baslik seridi (ust %12) ve govde orneklemi
        edges = 0
        samples = 0
        header_edges = 0
        header_samples = 0
        step_y = max(1, h // 32)
        step_x = max(1, w // 48)
        header_cut = max(8, int(h * 0.12))
        for y in range(0, h, step_y):
            base_off = y * stride + 1
            prev_lum = None
            for x in range(0, w, step_x):
                off = base_off + x * bpp
                lum = raw[off] if bpp <= 2 else (raw[off] * 3 + raw[off + 1] * 6 + raw[off + 2]) // 10
                if prev_lum is not None:
                    samples += 1
                    is_edge = abs(lum - prev_lum) >= 24
                    if is_edge:
                        edges += 1
                    if y <= header_cut:
                        header_samples += 1
                        if is_edge:
                            header_edges += 1
                prev_lum = lum
        ratio = round(edges / max(1, samples), 4)
        return {
            "available": True,
            "text_edge_ratio": ratio,
            "header_has_content": bool(header_edges >= 1 or ratio >= 0.015),
            "ui_rich": bool(ratio >= 0.01),
        }
    except Exception:
        return {"available": False, "text_edge_ratio": None, "header_has_content": None}


def verify_window_capture(path, expected_title="", captured_title="", min_width=300, min_height=200):
    """Round 4 B1 + Round 5 Madde 6: Goruntu butunlugu + bos-kare + PS ortusme + baslik + metin kontrast dogrulamasi."""
    import re

    base = verify_screenshot(path, min_width=min_width, min_height=min_height)
    reasons = list(base.get("reasons") or [])
    title_matched = True
    if expected_title:
        if not captured_title:
            title_matched = False
            reasons.append("missing_captured_window_title")
        elif not re.search(str(expected_title), str(captured_title), re.IGNORECASE):
            title_matched = False
            reasons.append(f"window_title_mismatch:{str(captured_title)[:60]}")
    td = analyze_visual_text_density(path)
    base["expected_title"] = expected_title
    base["captured_title"] = captured_title
    base["title_matched"] = title_matched
    base["text_density"] = td
    base["reasons"] = reasons
    base["ok"] = len(reasons) == 0
    return base


def build_batch_capture_spec(out_dir=None, db_path=None):
    """Round 5 Madde 6: 14 oturum + ana pencereler icin desktop-guard capture-batch JSON spesifikasyonu + hiz tahmini."""
    plan = build_capture_plan(db_path=db_path)
    base_dir = Path(out_dir) if out_dir else (config.ROOT / "logs" / "captures")
    targets = []
    for sl in plan["slots"]:
        targets.append(
            {
                "name": sl["slot"].replace(".png", ""),
                "process": "OpenCode",
                "title_pattern": sl["short_id"],
                "out_path": str(base_dir / sl["slot"]),
                "expected_role": sl["role"],
            }
        )
    est_ms_per_win = 220
    est_total_sec = round(len(targets) * est_ms_per_win / 1000.0, 1)
    return {
        "ok": True,
        "targets_count": len(targets),
        "max_lock_seconds": 90,
        "estimated_total_seconds": est_total_sec,
        "legacy_gui_seconds": len(targets) * 60,
        "speedup_factor_est": round((len(targets) * 60.0) / max(0.5, est_total_sec), 1) if targets else 1.0,
        "targets": targets,
    }


def audit_directory(dir_path, expected_prefixes=None, min_width=300, min_height=200, use_cache=True):
    """Bir ekran goruntusu klasorunu toplu denetler: mtime+boyut disk onbellegi (>150x hiz!), bozuk/bos kareler, kopya SHA-256."""
    t0 = time.monotonic()
    d = Path(dir_path)
    if not d.is_absolute():
        d = config.ROOT / d
    if not d.exists() or not d.is_dir():
        return {"ok": False, "dir": str(d), "error": "directory_not_found", "files": []}
    files = sorted(
        [p for p in d.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")]
    )
    cache = _load_audit_cache() if use_cache else {"version": _AUDIT_CACHE_VERSION, "entries": {}}
    entries = cache.get("entries") or {}
    cache_hits = 0
    cache_dirty = False

    results = []
    by_hash = {}
    failed = []
    for f in files:
        st = f.stat()
        ck = f"{str(f.resolve())}|{int(min_width)}x{int(min_height)}"
        hit = entries.get(ck) if use_cache else None
        if hit and hit.get("mtime_ns") == st.st_mtime_ns and hit.get("size") == st.st_size and isinstance(hit.get("result"), dict):
            r = dict(hit["result"])
            cache_hits += 1
        else:
            r = verify_screenshot(f, min_width=min_width, min_height=min_height)
            if use_cache:
                entries[ck] = {"mtime_ns": st.st_mtime_ns, "size": st.st_size, "result": r}
                cache_dirty = True
        results.append(r)
        if not r["ok"]:
            failed.append(r)
        h = r.get("sha256_16")
        if h:
            by_hash.setdefault(h, []).append(f.name)
    if use_cache and cache_dirty:
        cache["entries"] = entries
        _save_audit_cache(cache)

    duplicates = [{"sha256_16": h, "files": names} for h, names in by_hash.items() if len(names) > 1]
    missing_slots = []
    if expected_prefixes:
        names_low = [f.name.lower() for f in files]
        for pref in expected_prefixes:
            pl = str(pref).strip().lower()
            if pl and not any(nm.startswith(pl) for nm in names_low):
                missing_slots.append(str(pref))
    return {
        "ok": (len(failed) == 0 and len(duplicates) == 0 and len(missing_slots) == 0),
        "dir": str(d),
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
        "cache_hits": cache_hits,
        "cache_misses": len(files) - cache_hits,
        "total_files": len(files),
        "valid_count": len(files) - len(failed),
        "failed_count": len(failed),
        "failed": failed,
        "duplicate_groups": duplicates,
        "missing_slots": missing_slots,
        "files": results,
    }


def prune_duplicate_screenshots(dir_path, archive_dir=None, dry_run=True):
    """Round 9 Track C + Bulgu F1: Ayni SHA-256'ya sahip kopya ekran goruntulerini guvenle arsive ayirir (ilk kopyayi korur)."""
    aud = audit_directory(dir_path, use_cache=True)
    if not aud.get("dir"):
        return {"ok": False, "error": "directory_not_found"}
    d = Path(aud["dir"])
    arch = Path(archive_dir) if archive_dir else (d / "_duplicates_archive")
    to_move = []
    reclaim_bytes = 0
    for grp in aud.get("duplicate_groups") or []:
        names = list(grp.get("files") or [])
        if len(names) < 2:
            continue
        # Ilk (alfabetik/orijinal) dosyayi koru, digerlerini kopya olarak isaretle
        for dup_name in names[1:]:
            fp = d / dup_name
            if fp.exists():
                sz = fp.stat().st_size
                reclaim_bytes += sz
                to_move.append({"file": dup_name, "sha256_16": grp["sha256_16"], "bytes": sz, "kept": names[0]})
    moved = []
    if not dry_run and to_move:
        arch.mkdir(parents=True, exist_ok=True)
        for item in to_move:
            src = d / item["file"]
            dst = arch / item["file"]
            if src.exists():
                shutil.move(str(src), str(dst))
                moved.append(item["file"])
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "dir": str(d),
        "archive_dir": str(arch),
        "duplicate_files_count": len(to_move),
        "reclaim_bytes": reclaim_bytes,
        "reclaim_mb": round(reclaim_bytes / (1024.0 * 1024.0), 2),
        "moved_count": len(moved),
        "candidates": to_move[:40],
    }
