---
description: Gercek Chrome (OpenCode Browse / WebMCP) uzerinde web gorevi yurut
agent: {{opencode.agent}}
model: {{opencode.agentModel}}
---

Tarayıcı görevi: $ARGUMENTS

tarayici-kontrol skill'ini izle: OpenCode Browse ile "{{computed.browserTabGroup}}" sekme grubunda çalış, site WebMCP (`document.modelContext`) sunuyorsa önce onu değerlendir, login/2FA/ödeme çıkarsa `browse_handoff` ile kullanıcıya devret, sonucu kısa Türkçe raporla.
