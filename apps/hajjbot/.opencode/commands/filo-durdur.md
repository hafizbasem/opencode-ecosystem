---
description: "Tüm HajjBot otomasyonlarını güvenli ve atomik olarak durdur (ALL_STOP)"
agent: komutan
model: opencode-go/hy4-flash#high
---

Başkomutan acil durdurma komutu: **FİLO DURDUR!** $ARGUMENTS

1. `hajjbot_rust` MCP üzerinden `commander_macro(name="ALL_STOP")` çağır.
2. `commander_fleet_live()` ile tüm otomasyonların durduğunu teyit et ve kısa Türkçe onay ver.
