---
name: method-visual-qr-ocr
description: Use when extracting WhatsApp invite links from QR code posters, screenshots, or verifying WhatsApp modal states visually.
---

# Gorsel QR-Kod & Afis-to-Link Madenciligi (rqrr <5ms + dHash + Win11 OCR)

## Core Stack
- **Rust CLI / MCP:** `hj.exe vision --qr <path>` / `hajjbot_vision_qr` (`rqrr` pure-Rust QR decoder + 64-bit `dHash` diff + 5-state visual WA classifier)
- **Agents:** `#23 GÖZ-OCR` and `#31 GÖRSEL-AVCI`.
