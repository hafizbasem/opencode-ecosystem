---
name: method-multitab-swarm
description: Use when running concurrent multi-topic research across non-WA Chrome tabs without ever risking the sacred wa-join tab.
---

# Izole 4-8 Sekmeli Non-WA Arastirma Havuzu (Blood Linear ResearchTabSlot)

## Core Stack
- **Formal Guard:** `blood/hajjbot-research-pool` (`linear ResearchTabSlot`, compile-time `WaTabForbiddenInResearchPool`)
- **Runner:** `browser/research_multitab_scout.js` (`omniscout-research` tab group, unconditional `finally` tab close).
