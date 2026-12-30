// v3.0 Cok makineli filo (work <-> personal) paralel saglik yoklayici.
// Sifir sir icerir: yalniz kimliksiz /health ve /api/info uclarini kontrol eder.

async function probeUrl(url, { fetchFn, timeoutMs = 2500, acceptAuthChallenge = false } = {}) {
  const started = Date.now();
  try {
    const opts = { method: 'GET', headers: { accept: 'application/json' }, signal: AbortSignal.timeout(timeoutMs) };
    const res = await fetchFn(url, opts);
    const latencyMs = Math.max(0, Date.now() - started);
    const ok = acceptAuthChallenge
      ? (res.status >= 200 && res.status < 500)
      : (res.status >= 200 && res.status < 300);
    let data = null;
    try {
      const txt = await res.text();
      if (txt) data = JSON.parse(txt);
    } catch { /* json olmayabilir */ }
    return { ok, status: res.status, latencyMs, version: data && data.version ? String(data.version) : null, label: data && data.label ? String(data.label) : null };
  } catch (err) {
    return { ok: false, status: null, latencyMs: Math.max(0, Date.now() - started), error: err && err.message ? err.message : String(err) };
  }
}

export async function probePeer(peer, { fetchFn = null, timeoutMs = 2500 } = {}) {
  const doFetch = fetchFn || ((...a) => globalThis.fetch(...a));
  const cpBase = peer && typeof peer.controlPlaneUrl === 'string' ? peer.controlPlaneUrl.trim().replace(/\/+$/, '') : '';
  const ocBase = peer && typeof peer.opencodeUrl === 'string' ? peer.opencodeUrl.trim().replace(/\/+$/, '') : '';
  const [cp, oc] = await Promise.all([
    cpBase ? probeUrl(cpBase + '/health', { fetchFn: doFetch, timeoutMs }) : Promise.resolve(null),
    ocBase ? probeUrl(ocBase + '/api/info', { fetchFn: doFetch, timeoutMs, acceptAuthChallenge: true }) : Promise.resolve(null)
  ]);
  const checks = [cp, oc].filter(Boolean);
  const ok = checks.length > 0 ? checks.every((c) => c.ok) : null;
  return {
    id: String((peer && peer.id) || ''),
    label: String((peer && peer.label) || ''),
    role: (peer && peer.role) || null,
    opencodeUrl: ocBase || null,
    controlPlaneUrl: cpBase || null,
    notes: (peer && peer.notes) || null,
    ok,
    controlPlane: cp,
    opencode: oc,
    checkedAt: new Date().toISOString()
  };
}

export async function probeFleet(peers = [], { fetchFn = null, timeoutMs = 2500 } = {}) {
  const list = Array.isArray(peers) ? peers.filter((p) => p && typeof p === 'object' && p.id) : [];
  const results = await Promise.all(list.map((p) => probePeer(p, { fetchFn, timeoutMs })));
  return {
    total: results.length,
    online: results.filter((r) => r.ok === true).length,
    offline: results.filter((r) => r.ok === false).length,
    peers: results,
    checkedAt: new Date().toISOString()
  };
}
