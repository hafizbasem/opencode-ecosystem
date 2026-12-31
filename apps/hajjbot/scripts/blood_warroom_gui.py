#!/usr/bin/env python3
"""v17.5.0: Ultra-Light Native Windows War Room + Visible Blood Browser Live Deck (<25MB RAM, zero Electron/Chrome!)."""
from __future__ import annotations

import io
import json
import sys
import threading
import tkinter as tk
import urllib.request
import webbrowser
from tkinter import ttk


def fetch_json(url: str, method: str = "GET", payload: dict | None = None, timeout: float = 3.0) -> dict:
    try:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"ok": False, "error": str(e)}


def fetch_bytes(url: str, timeout: float = 5.0) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read()
    except Exception:
        return None


def main() -> int:
    if "--headless-check" in sys.argv:
        h1 = fetch_json("http://127.0.0.1:8766/health")
        h2 = fetch_json("http://127.0.0.1:8767/health")
        print(json.dumps({
            "ok": bool(h1.get("ok") and h2.get("ok")),
            "hud": "blood-warroom-gui-v17.5",
            "live_deck": "http://127.0.0.1:8767/",
            "hajjbotd": h1.get("version"),
            "bloodd": h2.get("version"),
            "zero_flash": bool(h1.get("zero_flash_v175") or h2.get("zero_flash_v175")),
        }))
        return 0

    root = tk.Tk()
    root.title("🩸⚡ HajjBot v17.5.0 CLEAN-SILENT War Room & Visible Blood Browser Live Deck")
    root.configure(bg="#090d16")
    root.geometry("980x700")

    # Top telemetry bar
    top = tk.Frame(root, bg="#0f172a", bd=1, relief="solid")
    top.pack(fill="x", padx=10, pady=(10, 6))

    lbl = tk.Label(
        top,
        text="Loading v17.5.0 telemetry...",
        fg="#22d3ee",
        bg="#0f172a",
        font=("Consolas", 10),
        justify="left",
        anchor="nw",
    )
    lbl.pack(fill="x", padx=12, pady=8)

    # Visible Blood Browser URL Bar
    bar = tk.Frame(root, bg="#090d16")
    bar.pack(fill="x", padx=10, pady=4)

    tk.Label(bar, text="🩸 Profil:", fg="#38bdf8", bg="#090d16", font=("Consolas", 10, "bold")).pack(side="left", padx=(0, 4))
    prof_var = tk.StringVar(value="auto")
    prof_cb = ttk.Combobox(
        bar,
        textvariable=prof_var,
        values=["auto", "public", "instagram", "facebook", "x_twitter", "linkedin", "tiktok", "youtube_google"],
        width=14,
        state="readonly",
    )
    prof_cb.pack(side="left", padx=(0, 8))
    tk.Label(bar, text="URL:", fg="#f43f5e", bg="#090d16", font=("Consolas", 10, "bold")).pack(side="left", padx=(0, 6))
    url_var = tk.StringVar(value="https://iklimtur.com")
    entry = tk.Entry(bar, textvariable=url_var, bg="#1e293b", fg="#f8fafc", insertbackground="#22d3ee", font=("Consolas", 10), relief="flat")
    entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))

    status_var = tk.StringVar(value="Ready — Blood Browser Live Deck http://127.0.0.1:8767/")
    img_holder: dict[str, object] = {"photo": None}

    canvas_frame = tk.Frame(root, bg="#020617", bd=1, relief="solid")
    canvas_frame.pack(fill="both", expand=True, padx=10, pady=6)
    img_label = tk.Label(
        canvas_frame,
        text="🩸 Visible Blood Browser Live Deck\nClick 'Open & Capture' or open http://127.0.0.1:8767/",
        fg="#94a3b8",
        bg="#020617",
        font=("Consolas", 11),
    )
    img_label.pack(fill="both", expand=True)

    status_lbl = tk.Label(root, textvariable=status_var, fg="#a3e635", bg="#090d16", font=("Consolas", 9), anchor="w")
    status_lbl.pack(fill="x", padx=12, pady=(0, 8))

    def render_shot() -> None:
        raw = fetch_bytes("http://127.0.0.1:8767/browse/live-shot")
        if not raw:
            return
        try:
            from PIL import Image, ImageTk  # type: ignore
            im = Image.open(io.BytesIO(raw))
            im.thumbnail((940, 490))
            photo = ImageTk.PhotoImage(im)
            img_holder["photo"] = photo
            img_label.config(image=photo, text="")
        except Exception:
            try:
                photo = tk.PhotoImage(data=raw)
                img_holder["photo"] = photo
                img_label.config(image=photo, text="")
            except Exception:
                img_label.config(text=f"Captured {len(raw):,} bytes PNG — View full at http://127.0.0.1:8767/")

    def do_capture() -> None:
        target = url_var.get().strip()
        if not target:
            return
        status_var.set(f"🩸 Blood Browser capturing {target} ...")

        def worker() -> None:
            res = fetch_json(
                "http://127.0.0.1:8767/browse/open-and-shot",
                method="POST",
                payload={"url": target, "profile": prof_var.get()},
                timeout=25.0,
            )
            if res.get("ok"):
                msg = f"✅ [{res.get('profile','public')}] {res.get('url')} | {res.get('screenshot_bytes', 0):,} B PNG | links={res.get('links_count', 0)} | {res.get('elapsed_ms', 0)} ms (0 Chrome tabs!)"
                root.after(0, lambda: (status_var.set(msg), render_shot()))
            else:
                root.after(0, lambda: status_var.set(f"❌ Capture failed: {res.get('error')}"))

        threading.Thread(target=worker, daemon=True).start()

    tk.Button(bar, text="▶ Open & Capture", command=do_capture, bg="#be123c", fg="white", font=("Consolas", 9, "bold"), relief="flat", padx=10, pady=4).pack(side="left", padx=3)
    tk.Button(bar, text="🌐 Web Live Deck :8767", command=lambda: webbrowser.open("http://127.0.0.1:8767/"), bg="#0e7490", fg="white", font=("Consolas", 9, "bold"), relief="flat", padx=10, pady=4).pack(side="left", padx=3)
    tk.Button(bar, text="📊 WebPanel :8765", command=lambda: webbrowser.open("http://127.0.0.1:8765/"), bg="#1e40af", fg="white", font=("Consolas", 9, "bold"), relief="flat", padx=10, pady=4).pack(side="left", padx=3)

    def refresh() -> None:
        h1 = fetch_json("http://127.0.0.1:8766/health")
        h2 = fetch_json("http://127.0.0.1:8767/health")
        tr = h2.get("wa_truth") or {}
        txt = (
            f"🩸⚡ HAJJBOT v17.5.0 CLEAN-SILENT-LEAN × BLOOD-NATIVE OS (0 ms Flash)\n"
            f"• hajjbotd :8766 : {'UP' if h1.get('ok') else 'DOWN'} v{h1.get('version')} | {h1.get('crates')} Rust Crates | {h1.get('mcp_tools')} MCP | Doctor-{h1.get('doctor_invariants')}\n"
            f"• bloodd   :8767 : {'UP' if h2.get('ok') else 'DOWN'} v{h2.get('version')} | {h2.get('blood_packages')} Blood Pkgs | {h2.get('wasm_oracles_count')} WASM | Live Deck: http://127.0.0.1:8767/\n"
            f"• WA-TRUTH       : {tr.get('status')} (healthy={tr.get('healthy')}) | Tab {tr.get('tab_id')} | {tr.get('bot_phone')}"
        )
        lbl.config(text=txt)
        root.after(4000, refresh)

    refresh()
    render_shot()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
