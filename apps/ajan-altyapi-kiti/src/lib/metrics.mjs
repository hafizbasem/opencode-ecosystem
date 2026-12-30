// Prometheus text exposition ureticisi (P2 + v3.0 MCP/DesktopLock metrikleri).
import { escapeLabel } from './http-utils.mjs';

export function renderPrometheusMetrics({
  store, cache, fallback, jobs, artifacts, startedAt,
  askActive = 0, mcpRequestsTotal = 0, desktopLocked = 0, guardianEventsTotal = 0
} = {}) {
  const jobsObj = (store && store.data && store.data.jobs) || {};
  const jobValues = Object.values(jobsObj);
  const byStatus = {};
  for (const s of ['queued', 'running', 'completed', 'failed', 'blocked', 'cancelled']) byStatus[s] = 0;
  for (const j of jobValues) {
    const s = j && j.status ? String(j.status) : 'unknown';
    byStatus[s] = (byStatus[s] || 0) + 1;
  }
  let hits = 0;
  let misses = 0;
  try {
    const cs = cache && typeof cache.stats === 'function' ? cache.stats() : null;
    if (cs) { hits = Number(cs.hits) || 0; misses = Number(cs.misses) || 0; }
  } catch { /* yok */ }
  let fallbackActive = 0;
  if (fallback) {
    if (fallback.enabled && fallback.hasKey) fallbackActive = 1;
    else if (typeof fallback.status === 'function') {
      try { const s = fallback.status(); if (s && s.enabled && s.keyPresent) fallbackActive = 1; } catch { /* yok */ }
    }
  }
  let circuitOpen = 0;
  try {
    if (jobs && typeof jobs.circuitStatus === 'function' && jobs.circuitStatus().open) circuitOpen = 1;
  } catch { /* yok */ }
  const artifactsTotal = artifacts && Array.isArray(artifacts.items) ? artifacts.items.length : 0;
  const uptimeSec = Math.max(0, (Date.now() - (startedAt || Date.now())) / 1000);
  const mem = process.memoryUsage();
  const lines = [
    '# HELP ajan_jobs_total Toplam job sayisi',
    '# TYPE ajan_jobs_total gauge',
    `ajan_jobs_total ${jobValues.length}`,
    '# HELP ajan_jobs_by_status Duruma gore job sayisi',
    '# TYPE ajan_jobs_by_status gauge',
    ...Object.entries(byStatus).map(([s, n]) => `ajan_jobs_by_status{status="${escapeLabel(s)}"} ${n}`),
    '# HELP ajan_artifacts_total Toplam artifact sayisi',
    '# TYPE ajan_artifacts_total gauge',
    `ajan_artifacts_total ${artifactsTotal}`,
    '# HELP ajan_cache_hits Cache hit sayisi',
    '# TYPE ajan_cache_hits counter',
    `ajan_cache_hits ${hits}`,
    '# HELP ajan_cache_misses Cache miss sayisi',
    '# TYPE ajan_cache_misses counter',
    `ajan_cache_misses ${misses}`,
    '# HELP ajan_uptime_seconds Sunucu calisma suresi (saniye)',
    '# TYPE ajan_uptime_seconds gauge',
    `ajan_uptime_seconds ${uptimeSec.toFixed(3)}`,
    '# HELP ajan_fallback_active Yedek zeka aktif mi (1/0)',
    '# TYPE ajan_fallback_active gauge',
    `ajan_fallback_active ${fallbackActive}`,
    '# HELP ajan_circuit_open Birincil saglayici devre kesicisi acik mi (1/0)',
    '# TYPE ajan_circuit_open gauge',
    `ajan_circuit_open ${circuitOpen}`,
    '# HELP ajan_ask_active Eszamanli calisan /v1/ask istek sayisi',
    '# TYPE ajan_ask_active gauge',
    `ajan_ask_active ${askActive}`,
    '# HELP ajan_mcp_requests_total Streamable HTTP /mcp uzerinden islenen toplam JSON-RPC cagrisi',
    '# TYPE ajan_mcp_requests_total counter',
    `ajan_mcp_requests_total ${mcpRequestsTotal}`,
    '# HELP ajan_desktop_locked Masaustu kilidi su an dolu mu (1/0)',
    '# TYPE ajan_desktop_locked gauge',
    `ajan_desktop_locked ${desktopLocked ? 1 : 0}`,
    '# HELP ajan_guardian_events_total ajan-guardian guvenlik engeli/redaksiyon olay sayisi',
    '# TYPE ajan_guardian_events_total counter',
    `ajan_guardian_events_total ${Number(guardianEventsTotal) || 0}`,
    '# HELP ajan_process_rss_bytes agentd sureci fiziksel bellek (RSS bayt)',
    '# TYPE ajan_process_rss_bytes gauge',
    `ajan_process_rss_bytes ${mem.rss || 0}`,
    '# HELP ajan_process_heap_used_bytes agentd V8 heap kullanimi (bayt)',
    '# TYPE ajan_process_heap_used_bytes gauge',
    `ajan_process_heap_used_bytes ${mem.heapUsed || 0}`
  ];
  return lines.join('\n') + '\n';
}
