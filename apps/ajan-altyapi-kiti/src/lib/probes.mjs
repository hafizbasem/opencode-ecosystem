import { execFile } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import https from 'node:https';
import os from 'node:os';
import path from 'node:path';
import { statfs } from 'node:fs/promises';

// B10 esikleri: disk < 5GB veya ramFree < 1GB ise probes.resources.ok=false.
export const RESOURCE_THRESHOLDS = {
  diskFreeMinBytes: 5 * 1024 * 1024 * 1024,
  ramFreeMinBytes: 1024 * 1024 * 1024
};

function gb(bytes) {
  return bytes == null || !Number.isFinite(bytes) ? null : Number((bytes / (1024 * 1024 * 1024)).toFixed(2));
}

function mb(bytes) {
  return bytes == null || !Number.isFinite(bytes) ? null : Number((bytes / (1024 * 1024)).toFixed(1));
}

async function collectResources({ diskPath, diskFreeBytes, ramFreeBytes, ramTotalBytes, uptimeSec } = {}) {
  const ramFree = ramFreeBytes != null ? Number(ramFreeBytes) : os.freemem();
  const ramTotal = ramTotalBytes != null ? Number(ramTotalBytes) : os.totalmem();
  const uptime = uptimeSec != null ? Number(uptimeSec) : os.uptime();
  let diskFree = diskFreeBytes != null ? Number(diskFreeBytes) : null;
  if (diskFree == null) {
    try {
      const st = await statfs(diskPath || os.homedir());
      const blocks = st.bavail != null ? Number(st.bavail) : Number(st.bfree);
      const free = Number(st.bsize) * blocks;
      diskFree = Number.isFinite(free) ? free : null;
    } catch {
      diskFree = null;
    }
  }
  const problems = [];
  if (diskFree != null && diskFree < RESOURCE_THRESHOLDS.diskFreeMinBytes) {
    problems.push(`diskFree ${gb(diskFree)}GB < 5GB esigi`);
  }
  if (ramFree != null && ramFree < RESOURCE_THRESHOLDS.ramFreeMinBytes) {
    problems.push(`ramFree ${gb(ramFree)}GB < 1GB esigi`);
  }
  let ok;
  let detail;
  if (problems.length) {
    ok = false;
    detail = problems.join('; ');
  } else if (diskFree == null || ramFree == null) {
    ok = null;
    detail = 'kaynak bilgisi eksik (diskFree/ramFree olculemedi)';
  } else {
    ok = true;
    detail = 'ok';
  }
  return {
    ok,
    detail,
    diskFreeBytes: diskFree,
    diskFree,
    diskFreeGB: gb(diskFree),
    ramFreeBytes: ramFree,
    ramFree,
    ramFreeGB: gb(ramFree),
    ramTotalBytes: ramTotal,
    ramTotal,
    ramTotalGB: gb(ramTotal),
    uptimeSec: uptime,
    uptime,
    thresholds: {
      diskFreeMinBytes: RESOURCE_THRESHOLDS.diskFreeMinBytes,
      ramFreeMinBytes: RESOURCE_THRESHOLDS.ramFreeMinBytes,
      diskFreeMinGB: 5,
      ramFreeMinGB: 1
    }
  };
}

function collectProcessStats({ heapBudgetMB = 160 } = {}) {
  const mem = process.memoryUsage();
  const rssMB = mb(mem.rss);
  const heapUsedMB = mb(mem.heapUsed);
  const heapTotalMB = mb(mem.heapTotal);
  const budget = Number(heapBudgetMB) || 160;
  return {
    ok: heapUsedMB == null ? null : heapUsedMB <= budget,
    pid: process.pid,
    nodeVersion: process.version,
    rssMB,
    heapUsedMB,
    heapTotalMB,
    heapBudgetMB: budget
  };
}

export function httpPing(url, timeoutMs = 2500) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (val) => { if (!settled) { settled = true; resolve(val); } };
    try {
      const u = new URL(url);
      const mod = u.protocol === 'https:' ? https : http;
      const req = mod.get(u, { timeout: timeoutMs }, (res) => {
        res.resume();
        done({ ok: res.statusCode >= 200 && res.statusCode < 500, status: res.statusCode });
      });
      req.on('timeout', () => { req.destroy(); done({ ok: false, error: 'timeout' }); });
      req.on('error', (err) => done({ ok: false, error: err.code || err.message }));
    } catch (err) {
      done({ ok: false, error: err.message });
    }
  });
}

function httpGetJson(url, timeoutMs = 1800, extraHeaders = {}) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (val) => { if (!settled) { settled = true; resolve(val); } };
    try {
      const u = new URL(url);
      const mod = u.protocol === 'https:' ? https : http;
      const req = mod.get(u, { timeout: timeoutMs, headers: { accept: 'application/json', ...extraHeaders } }, (res) => {
        const chunks = [];
        let size = 0;
        res.on('data', (c) => {
          size += c.length;
          if (size <= 256 * 1024) chunks.push(c);
        });
        res.on('end', () => {
          const text = Buffer.concat(chunks).toString('utf8');
          let data = null;
          try { data = JSON.parse(text); } catch { data = null; }
          done({ ok: res.statusCode >= 200 && res.statusCode < 300, status: res.statusCode, data });
        });
      });
      req.on('timeout', () => { req.destroy(); done({ ok: false, error: 'timeout' }); });
      req.on('error', (err) => done({ ok: false, error: err.code || err.message }));
    } catch (err) {
      done({ ok: false, error: err.message });
    }
  });
}

// v3.2: Canli OpenCode /api/mcp ozet probu (sifir sir; yalniz sunucu adi ve durum sayilari).
export function parseOpenCodeMcpPayload(payload) {
  const servers = {};
  let connected = 0;
  let failed = 0;
  let total = 0;
  const extractStatus = (raw) => {
    if (typeof raw === 'string') return raw.toLowerCase();
    if (raw && typeof raw === 'object' && typeof raw.status === 'string') return raw.status.toLowerCase();
    return 'unknown';
  };
  const list = Array.isArray(payload)
    ? payload
    : (payload && Array.isArray(payload.data) ? payload.data : null);
  if (list) {
    for (const item of list) {
      if (!item || typeof item !== 'object' || !item.name) continue;
      total++;
      const st = extractStatus(item.status);
      servers[String(item.name)] = st;
      if (st === 'connected') connected++;
      else if (st === 'failed' || st === 'error') failed++;
    }
  } else if (payload && typeof payload === 'object') {
    const obj = (payload.data && typeof payload.data === 'object' && !Array.isArray(payload.data)) ? payload.data : payload;
    for (const [name, info] of Object.entries(obj)) {
      if (!info || typeof info !== 'object') continue;
      total++;
      const st = extractStatus(info.status);
      servers[name] = st;
      if (st === 'connected') connected++;
      else if (st === 'failed' || st === 'error') failed++;
    }
  }
  return {
    ok: total > 0 ? failed === 0 : null,
    detail: total > 0 ? `${connected}/${total} bagli${failed ? `, ${failed} hata` : ''}` : 'tanimli MCP yok',
    total,
    connected,
    failed,
    servers
  };
}

export async function probeOpenCodeMcp(opencodePort = 28894, timeoutMs = 1500, { password = '', username = 'opencode' } = {}) {
  const headers = {};
  if (password) {
    headers.authorization = 'Basic ' + Buffer.from(`${username}:${password}`, 'utf8').toString('base64');
  }
  const r = await httpGetJson(`http://127.0.0.1:${opencodePort}/api/mcp`, timeoutMs, headers);
  if (!r.ok || !r.data || typeof r.data !== 'object') {
    if (r.status === 401 || r.status === 403) return { ok: null, detail: 'auth_required', servers: {} };
    return { ok: null, detail: r.error || (r.status ? `HTTP ${r.status}` : 'erisilemedi'), servers: {} };
  }
  return parseOpenCodeMcpPayload(r.data);
}

const execFileAsync = (file, args, timeout = 5000) => new Promise((resolve) => {
  execFile(file, args, { timeout, windowsHide: true }, (err, stdout, stderr) => {
    resolve({ err, stdout: String(stdout || ''), stderr: String(stderr || '') });
  });
});

// ADR-02 + v3.2: Tailscale Serve HTTPS (443 OpenCode + opsiyonel 8443 Panel) cikti cozumleyici.
export function parseTailscaleServeStatus(rawText, err = null) {
  if (err && err.code === 'ENOENT') return { ok: null, url: null, panelUrl: null, urls: [], detail: 'tailscale yok' };
  const text = String(rawText || '').trim();
  if (!text || /no serve|not configured|no config/i.test(text)) {
    return { ok: false, url: null, panelUrl: null, urls: [], detail: 'tanimli degil' };
  }
  const matches = [...text.matchAll(/https:\/\/[A-Za-z0-9.-]+\.ts\.net(?::\d+)?(?:\/[^\s)]*)?/gi)]
    .map((m) => m[0].replace(/\/+$/, ''));
  const urls = [...new Set(matches)];
  if (urls.length > 0) {
    const primary = urls.find((u) => !/:8443(?:\/|$)/.test(u)) || urls[0];
    const panelUrl = urls.find((u) => /:8443(?:\/|$)/.test(u)) || null;
    return { ok: true, url: primary, panelUrl, urls, detail: primary };
  }
  if (err) return { ok: null, url: null, panelUrl: null, urls: [], detail: 'hata' };
  return { ok: true, url: null, panelUrl: null, urls: [], detail: 'aktif' };
}

async function probeTailscaleServe(tailscaleCommand = 'tailscale') {
  try {
    const r = await execFileAsync(tailscaleCommand, ['serve', 'status'], 3000);
    return parseTailscaleServeStatus(`${r.stdout || ''}\n${r.stderr || ''}`, r.err);
  } catch {
    return { ok: null, url: null, panelUrl: null, urls: [], detail: 'tailscale yok' };
  }
}

// v3.2: @opencode/browse 0.5+ ('Extension: connected' / 'Relay: running') ve eski ('paired') cikti cozumleyici.
export function parseBrowseStatus(rawText, err = null) {
  if (err && err.code === 'ENOENT') return { ok: null, detail: 'yok', extension: null, relay: null };
  const text = String(rawText || '');
  const extMatch = text.match(/Extension:\s*([^\r\n]+)/i);
  const relayMatch = text.match(/Relay:\s*([^\r\n]+)/i);
  const extension = extMatch ? extMatch[1].trim() : null;
  const relay = relayMatch ? relayMatch[1].trim() : null;

  if (/Extension:\s*(?:not connected|disconnected|unpaired|missing)/i.test(text)
    || /\b(?:disconnected|not paired|unpaired|not connected)\b/i.test(text)) {
    return { ok: false, detail: 'disconnected', extension, relay };
  }
  if (/Extension:\s*connected\b/i.test(text) || /\bconnected\b/i.test(extension || '')) {
    return { ok: true, detail: 'connected', extension, relay };
  }
  if (/\bpaired\b/i.test(text)) {
    return { ok: true, detail: 'paired', extension, relay };
  }
  if (/Relay:\s*running\b/i.test(text)) {
    return { ok: true, detail: 'relay-running', extension, relay };
  }
  if (/it starts when an agent uses browse/i.test(text) || /Setup:\s*installed\b/i.test(text)) {
    return { ok: true, detail: 'ready (on-demand)', extension, relay };
  }
  if (err) return { ok: null, detail: 'hata', extension, relay };
  return { ok: null, detail: 'bilinmiyor', extension, relay };
}

function resolveWindowsBrowseBin(browseCommand) {
  if (browseCommand && browseCommand !== 'browse') return { file: browseCommand, prefixArgs: [] };
  const candidates = [
    path.join(process.env.USERPROFILE || os.homedir(), '.local', 'bin', 'browse.exe'),
    path.join(process.env.LOCALAPPDATA || '', 'Programs', 'browse', 'browse.exe'),
    path.join(process.env.APPDATA || '', 'npm', 'node_modules', '@opencode', 'browse', 'bin', 'browse.exe'),
    path.join(process.env.APPDATA || '', 'npm', 'browse.cmd')
  ];
  for (const c of candidates) {
    if (c && fs.existsSync(c)) {
      if (/\.cmd$/i.test(c)) return { file: 'cmd.exe', prefixArgs: ['/d', '/c', c] };
      return { file: c, prefixArgs: [] };
    }
  }
  return { file: browseCommand || 'browse', prefixArgs: [] };
}

async function execBrowse(browseCommand, subArgs, timeout = 3000) {
  const target = process.platform === 'win32'
    ? resolveWindowsBrowseBin(browseCommand)
    : { file: browseCommand || 'browse', prefixArgs: [] };
  let res = await execFileAsync(target.file, [...target.prefixArgs, ...subArgs], timeout);
  // Windows'ta PATH uzerinde yalniz .cmd shim varsa cmd.exe /d /c ile tek yedek deneme.
  if (process.platform === 'win32' && res.err && res.err.code === 'ENOENT' && target.file === 'browse') {
    res = await execFileAsync('cmd.exe', ['/d', '/c', 'browse', ...subArgs], timeout);
  }
  return res;
}

async function probeBrowse(browseCommand) {
  try {
    const st = await execBrowse(browseCommand, ['status'], 3000);
    const text = `${st.stdout || ''}\n${st.stderr || ''}`;
    const browse = parseBrowseStatus(text, st.err);
    const browseYok = browse.detail === 'yok';
    let whatsappTab = null;
    if (!browseYok && browse.ok !== false) {
      try {
        const tb = await execBrowse(browseCommand, ['tabs'], 3000);
        const tabText = `${tb.stdout || ''}\n${tb.stderr || ''}`;
        if (/web\.whatsapp\.com/i.test(tabText)) {
          whatsappTab = { ok: true, detail: 'web.whatsapp.com' };
        }
      } catch {
        // Sekme probu bozuksa browse sonucunu bozma.
      }
    }
    return { browse, whatsappTab };
  } catch {
    return { browse: { ok: null, detail: 'yok', extension: null, relay: null }, whatsappTab: null };
  }
}

export async function collectProbes({
  opencodePort = 28894, opencodePassword = '', platform = process.platform, services = ['Tailscale', 'RustDesk', 'sshd'],
  browseCommand = 'browse', tailscaleCommand = 'tailscale', heapBudgetMB = 160,
  diskPath = null, diskFreeBytes = null, ramFreeBytes = null, ramTotalBytes = null, uptimeSec = null
} = {}) {
  const out = { at: new Date().toISOString() };
  const pingPromise = httpPing(`http://127.0.0.1:${opencodePort}/api/info`);
  const mcpPromise = probeOpenCodeMcp(opencodePort, 1500, { password: opencodePassword });
  const resPromise = collectResources({ diskPath, diskFreeBytes, ramFreeBytes, ramTotalBytes, uptimeSec });
  out.process = collectProcessStats({ heapBudgetMB });

  if (platform !== 'win32') {
    const [ping, ocMcp, resources] = await Promise.all([pingPromise, mcpPromise, resPromise]);
    out.opencode = { ok: ping.ok, detail: ping.status ? `HTTP ${ping.status}` : (ping.error || 'yanit yok') };
    out.opencodeMcp = ocMcp;
    out.resources = resources;
    out.diskFreeBytes = resources.diskFreeBytes;
    out.ramFreeBytes = resources.ramFreeBytes;
    out.ramTotalBytes = resources.ramTotalBytes;
    out.uptimeSec = resources.uptimeSec;
    out.platformNote = 'windows-disi platform: surec/servis kontrolleri atlandi';
    out.chrome = { ok: null, detail: 'n/a' };
    out.services = {};
    out.browse = { ok: null, detail: 'yok', extension: null, relay: null };
    out.tailscaleServe = { ok: null, url: null, panelUrl: null, urls: [], detail: 'n/a' };
    return out;
  }

  // Bagimsiz Windows problari paralel kosulur: /v1/status gecikmesi 3-5x duser.
  const [ping, ocMcp, resources, tl, svcEntries, browseInfo, tsServe] = await Promise.all([
    pingPromise,
    mcpPromise,
    resPromise,
    execFileAsync('tasklist', ['/FI', 'IMAGENAME eq chrome.exe', '/NH']),
    Promise.all(services.map(async (name) => {
      const r = await execFileAsync('sc.exe', ['query', name]);
      const running = /RUNNING/i.test(r.stdout);
      return [name, { ok: running, detail: running ? 'Running' : 'Running degil' }];
    })),
    probeBrowse(browseCommand),
    probeTailscaleServe(tailscaleCommand)
  ]);

  out.opencode = { ok: ping.ok, detail: ping.status ? `HTTP ${ping.status}` : (ping.error || 'yanit yok') };
  out.opencodeMcp = ocMcp;
  out.resources = resources;
  out.diskFreeBytes = resources.diskFreeBytes;
  out.ramFreeBytes = resources.ramFreeBytes;
  out.ramTotalBytes = resources.ramTotalBytes;
  out.uptimeSec = resources.uptimeSec;
  const chromeOn = /chrome\.exe/i.test(tl.stdout);
  out.chrome = { ok: chromeOn, detail: chromeOn ? 'calisiyor' : 'kapali' };
  out.services = Object.fromEntries(svcEntries);
  out.browse = browseInfo.browse;
  out.tailscaleServe = tsServe;
  if (browseInfo.whatsappTab) out.whatsappTab = browseInfo.whatsappTab;
  return out;
}
