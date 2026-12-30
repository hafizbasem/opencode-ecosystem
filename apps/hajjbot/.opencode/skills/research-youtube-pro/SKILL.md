---
name: research-youtube-pro
description: Use when mining WhatsApp invite links from YouTube Turkish Umre/Hac/Islamic video descriptions, pinned comments, and thumbnails.
---

# YouTube & Shorts Aciklama / Sabit Yorum / Thumbnail QR Madencisi

## Core Stack
- **Tools:** `yt-dlp --skip-download --dump-json --write-comments` + `browser/research_multitab_scout.js` (`site:youtube.com`)
- **Rust:** `hajjbot-parse` SIMD extractor + `hj.exe vision --qr <thumb.jpg>` (`rqrr` <5ms QR decoder!)
- **Rules:** Close every non-WA tab in `finally`; pre-dedupe via `hajjbot_check_codes` before ingesting.
