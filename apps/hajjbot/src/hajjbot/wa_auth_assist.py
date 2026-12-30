# -*- coding: utf-8 -*-
"""Uzaktan WhatsApp Giris / Telefon-Kodu & Kisa-Omurlu QR Yardimcisi (Round 6 Ku6 + A22, v2.18).

Cozulen sorun (Ku6):
- Kamerasiz telefon-numarasi 8-karakter kod yolu uzaktan (Tailscale/mobil) calisir;
  ancak QR zorunlu olursa ham QR dosyasinin diskte kalici birakilmasi risklidir.
- Bu modul:
  1) Birincil yol: Kamerasiz 8-karakter telefon-kodu uzaktan giris rehberi + durum kontrolu,
  2) Yedek yol: TTL-sinirli (<=120 sn) kisa omurlu yerel QR onizlemesi (`logs/wa-qr-ephemeral.png`)
     ve otomatik sure-sonu silme (`purge_expired_qr()`).
"""

import json
import shutil
import time
from pathlib import Path

from . import config, tab_lease


def _qr_path():
    return config.ROOT / "logs" / "wa-qr-ephemeral.png"


def _qr_meta_path():
    return config.ROOT / "logs" / "wa-qr-ephemeral.json"


def purge_expired_qr(force=False):
    """Suresi dolmus (varsayilan >120 sn) gecici QR dosyasini diskten temizler."""
    qp = _qr_path()
    mp = _qr_meta_path()
    removed = False
    expired = False
    if mp.exists():
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
            exp_ts = float(meta.get("expires_epoch") or 0)
            expired = force or (time.time() >= exp_ts)
        except Exception:
            expired = True
    elif qp.exists():
        expired = force or ((time.time() - qp.stat().st_mtime) >= 120)

    if expired:
        for p in (qp, mp):
            try:
                if p.exists():
                    p.unlink()
                    removed = True
            except Exception:
                pass
    return {"ok": True, "expired": expired, "removed": removed}


def store_ephemeral_qr(src_image_path, ttl_seconds=120):
    """Gecici QR goruntusunu yalniz <=120 sn TTL ile kaydeder (kalici gizlilik sizintisi YOK)."""
    src = Path(src_image_path)
    if not src.exists() or not src.is_file():
        return {"ok": False, "error": f"QR kaynak dosyasi bulunamadi: {src}"}
    ttl = max(30, min(180, int(ttl_seconds or 120)))
    qp = _qr_path()
    mp = _qr_meta_path()
    qp.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(str(src), str(qp))
    now_e = time.time()
    meta = {
        "created_at": config.now_iso(),
        "ttl_seconds": ttl,
        "expires_epoch": round(now_e + ttl, 2),
        "bytes": qp.stat().st_size,
        "delivery": "authenticated_local_or_tailscale_only",
    }
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "path": str(qp), **meta}


def auth_assist_status(conn):
    """WA sekme oturum durumu + kamerasiz uzaktan giris eylem plani."""
    purge_expired_qr(force=False)
    tl = tab_lease.status(conn)
    base = tl.get("baseline") or {}
    qr_req = bool(base.get("qr_required"))
    st = str(base.get("state") or "unknown").lower()
    qp = _qr_path()
    mp = _qr_meta_path()
    ephemeral = None
    if qp.exists() and mp.exists():
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
            rem = max(0, int(float(meta.get("expires_epoch") or 0) - time.time()))
            ephemeral = {"available": rem > 0, "remaining_seconds": rem, "bytes": meta.get("bytes")}
        except Exception:
            ephemeral = None

    return {
        "ok": True,
        "wa_tab_state": st,
        "qr_required": qr_req,
        "authenticated": (st == "ok" and not qr_req),
        "primary_remote_method": "phone_number_8char_code",
        "phone_link_steps": [
            "1) Mevcut wa-join sekmesinde (ASLA yeni sekme acma/yenileme) 'Link with phone number' / 'Telefon numarasiyla bagla' dugmesine tikla.",
            "2) Ulke kodu + telefon numarasini gir ve uretilen 8 karakterli kodu kullaniciya guvenli kanaldan (OpenCode sohbeti / SMS) ilet.",
            "3) Kullanici telefondaki WhatsApp > Bagli Cihazlar > Cihaz Bagla > 'Bunun yerine telefon numarasiyla bagla' ekranina kodu girer (kamera gerekmez!).",
            "4) #pane-side acilinca tab-lease observe --state ok ile baseline temizlenir.",
        ],
        "fallback_qr_policy": {
            "method": "ephemeral_authenticated_web_panel_or_rustdesk_tailscale",
            "max_ttl_seconds": 120,
            "auto_purge": True,
            "ephemeral_qr": ephemeral,
        },
        "never_recreate_tab_rule": True,
    }
