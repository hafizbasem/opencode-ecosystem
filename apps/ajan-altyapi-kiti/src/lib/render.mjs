import fs from 'node:fs/promises';
import path from 'node:path';
import { KIT_ROOT, loadProfile, getPath, exists, detectProfileForHost } from './config.mjs';
import { KIT_VERSION, readRootVersionFile } from './version.mjs';
import { atomicWriteFile } from './fs-atomic.mjs';

export { KIT_VERSION };

function renderTemplate(text, ctx, file) {
  return text.replace(/\{\{\s*([A-Za-z0-9_.]+)\s*\}\}/g, (_, key) => {
    const v = getPath(ctx, key);
    if (v === undefined || v === null) throw new Error(`Template degiskeni bulunamadi: {{${key}}} (${file})`);
    return String(v);
  });
}

export function computed(profile) {
  const c = {};
  const f = profile.features || {};
  const wa = profile.whatsapp || {};
  const desk = profile.desktop || {};
  const br = profile.browser || {};
  const cp = profile.controlPlane || {};
  const enabled = !!wa.enabled && f.whatsapp !== false;
  const mode = enabled ? (wa.mode || 'auto') : 'off';
  c.whatsappMode = mode;
  c.whatsappAllowed = enabled;
  c.whatsappPolicy =
    mode === 'auto' ? "Kullanıcı 'gönder' dediğinde onay sormadan gönder; 'sadece bak/özetle' dediğinde mesaj gönderme."
      : mode === 'draft' ? 'Mesajı yaz ama GÖNDERME; taslağı kullanıcıya onaylat, onay gelince gönder.'
        : mode === 'readonly' ? 'Sadece oku ve özetle; hiçbir koşulda mesaj gönderme.'
          : "WhatsApp Web'i kullanma; kullanıcı isterse kapalı olduğunu söyle.";
  c.machineTitle = `${profile.machine.label} (${profile.machine.displayName})`;
  const m = profile.machine || {};
  const idParts = [
    m.hostname ? `Hostname: \`${m.hostname}\`` : null,
    m.isBase ? 'Rol: **Ana Şahsi Base Makine**' : null,
    m.formFactor && m.formFactor !== 'unknown' ? `Biçim: ${m.formFactor}` : null,
    m.model ? `Model: ${m.model}` : null,
    m.osEdition ? `OS: ${m.osEdition}` : null,
    m.cpu ? `CPU: ${m.cpu}` : null,
    m.ramGb ? `RAM: ${m.ramGb} GB` : null,
    m.gpu ? `GPU: ${m.gpu}` : null,
    m.tailscaleHost ? `Tailscale: \`${m.tailscaleHost}\`` : null
  ].filter(Boolean);
  c.machineIdentity = idParts.length ? idParts.join(' · ') : `Windows 11 (${m.role || profile.profile})`;
  const peers = (profile.fleet && Array.isArray(profile.fleet.peers)) ? profile.fleet.peers : [];
  c.fleetSummary = peers.length
    ? peers.map((p) => `${p.label} (${p.id}${p.opencodeUrl ? `, ${p.opencodeUrl}` : ', henüz URL eşlenmedi'})`).join('; ')
    : 'tanımlı eş makine yok';
  c.controlPlaneTokenFile = `%LOCALAPPDATA%\\${profile.agentRootName}\\secrets\\control-token.txt`;
  c.passwordFile = `%LOCALAPPDATA%\\${profile.agentRootName}\\secrets\\opencode-password.txt`;
  c.ajanMcpEnabled = f.controlPlane !== false && cp.enabled !== false;
  c.scheduleList = (cp.schedules && cp.schedules.length)
    ? cp.schedules.map((s) => `${s.at} ${s.id}`).join(', ')
    : 'yok';

  // Dec-2026 desktop (Windows-MCP) & browser (Browse + WebMCP + optional Chrome 144+ fallback) ozetleri
  const winVer = desk.version || '0.9.1';
  const pyVer = desk.pythonVersion || '3.14';
  const scale = desk.screenshotScale != null ? desk.screenshotScale : 0.75;
  const maxImg = desk.maxImageSize || '1280x720';
  const excl = Array.isArray(desk.excludeTools) && desk.excludeTools.length ? `; hariç tutulan araçlar: ${desk.excludeTools.join(', ')}` : '';
  c.desktopSummary = f.windowsMcp === false
    ? 'Kapalı (bu profilde Windows-MCP devre dışı)'
    : `Windows-MCP ${winVer} (Python ${pyVer}, ölçek ${scale}, ${maxImg}, ${desk.preferUiaSnapshot !== false ? 'UIA Snapshot öncelikli' : 'Screenshot öncelikli'}, ${desk.coordinateLock !== false ? 'ajan_desktop_lock koordineli' : 'kilit isteğe bağlı'}${excl})`;

  const brTabGroup = br.tabGroup || 'Agents';
  const brFallback = br.fallback || 'none';
  c.browserTabGroup = brTabGroup;
  c.browserFallback = brFallback;
  c.browserSummary = `OpenCode Browse (gerçek Chrome profili, "${brTabGroup}" daraltılmış sekme grubu, Lend a Tab + Handoff, WebMCP ${br.webmcp !== false ? 'açık' : 'kapalı'}, yedek MCP: ${brFallback})`;
  c.browserFallbackPolicy =
    brFallback === 'chrome-devtools-autoconnect'
      ? 'Yedek tarayıcı MCP etkin: `chrome_devtools_*` (`chrome-devtools-mcp --autoConnect`, Chrome 144+ `chrome://inspect/#remote-debugging` canlı profil onayıyla). Yalnız Browse yetersiz kaldığında (ağ/konsol/WebMCP hata ayıklama) kullan; aynı anda tek tarayıcı ajanı kuralına uy.'
      : brFallback === 'playwright-bridge'
        ? 'Yedek tarayıcı MCP etkin: `playwright_*` (`@playwright/mcp --extension`, gerçek Chrome köprüsü). Yalnız Browse ile sürülemeyen karmaşık formlarda kullan; aynı anda tek tarayıcı ajanı kuralına uy.'
        : 'Yedek tarayıcı MCP kapalı (`browser.fallback: "none"` — ADR-09 tek-ajan varsayılanı). Gerekirse profilde `browser.fallback` alanı `chrome-devtools-autoconnect` veya `playwright-bridge` yapılabilir.';

  const res = profile.resources || {};
  c.resourceTier = res.tier || 'thin';
  c.resourcePolicy = "İnce istemci ilkesi: Bu makine sınırlı RAM'e ve paylaşımlı entegre GPU'ya sahiptir. Yerel LLM, embedding/konuşma modeli, ağır derleme, Docker/WSL imajı veya headless tarayıcı ÇALIŞTIRMA. Ağır zekâ/hesaplama işlerini OpenCode model sağlayıcısına, websearch API'lerine veya uzak sunucuya devret. Aynı anda tek ağır iş çalıştır; büyük dosya kopyalama, derleme veya kurulum başlatmadan önce kullanıcıya bildir. Yerel kontrol düzlemi düşük bellek sınırıyla (Node heap ~" + (res.controlPlaneNodeHeapMb || 160) + " MB) çalışır.";
  const fb = profile.fallback || {};
  const fbOnly = Array.isArray(fb.providerOnly) ? fb.providerOnly.join(', ') : '';
  c.fallbackEnabled = fb.enabled !== false && fb.provider === 'openrouter';
  c.primaryModel = (profile.opencode && profile.opencode.agentModel) || 'opencode-go/muse-ember-1.1#max';
  c.primaryModelName = 'Meta: Muse Ember 1.1 (OpenCode Go)';
  c.fallbackPolicy = c.fallbackEnabled
    ? "Birincil model HER ZAMAN `opencode-go/muse-ember-1.1#max` (Meta: Muse Ember 1.1, OpenCode Go, max effort); ajanlar ve komutlar bu modeli kullanır, başka model seçme. Yalnızca bu modele erişilemediğinde yedek zekâ OpenRouter üzerinden devreye girer: `" + (fb.model || 'meta/muse-ember-1.1') + "` (sağlayıcı: " + (fbOnly || 'google-vertex/global') + "; allow_fallbacks=" + (fb.allowFallbacks === true) + "; reasoning effort=max). Kontrol düzlemi başarısız işi otomatik olarak yedekle (metin) tamamlar, `POST /v1/ask`, `ajan_ask` ve `ajanctl ask` doğrudan yedeğe sorar. Yedek modelin masaüstü aracı yoktur; yalnızca anlama/özet/taslak/plan/yanıt üretir. OpenCode içinde de yedek model olarak `openrouter/" + (fb.model || 'meta/muse-ember-1.1') + "#max` seçilebilir (OPENROUTER_API_KEY ortamda)."
    : 'Yedek zekâ (OpenRouter) bu profilde kapalı. Birincil model yine de `' + c.primaryModel + '`.';
  return c;
}

// opencode.jsonc'yi profilden uretir (permissionMode, MCP'ler [windows, ajan, opsiyonel browser fallback], websearch, default_agent, policies).
export function buildOpenCodeConfig(profile) {
  const mode = (profile.opencode && profile.opencode.permissionMode) || 'max';
  let permissions;
  if (mode === 'balanced') {
    permissions = [
      { action: '*', resource: '*', effect: 'allow' },
      { action: 'shell', resource: '*', effect: 'ask' },
      { action: 'external_directory', resource: '*', effect: 'ask' }
    ];
  } else if (mode === 'safe') {
    permissions = [
      { action: '*', resource: '*', effect: 'allow' },
      { action: 'edit', resource: '*', effect: 'ask' },
      { action: 'shell', resource: '*', effect: 'ask' },
      { action: 'external_directory', resource: '*', effect: 'ask' }
    ];
  } else {
    permissions = [{ action: '*', resource: '*', effect: 'allow' }];
  }

  const servers = {};
  const f = profile.features || {};
  const desk = profile.desktop || {};
  const br = profile.browser || {};
  const cp = profile.controlPlane || {};

  // 1) Masaustu bilgisayar kullanimi: CursorTouch/Windows-MCP (pinli surum + olcek + opsiyonel --exclude-tools)
  if (f.windowsMcp !== false) {
    const pyVer = String(desk.pythonVersion || '3.14');
    const winVer = String(desk.version || '0.9.1');
    const winCmd = ['uvx', '--python', pyVer, `windows-mcp@${winVer}`, 'serve'];
    if (Array.isArray(desk.excludeTools) && desk.excludeTools.length > 0) {
      winCmd.push('--exclude-tools', desk.excludeTools.join(','));
    }
    servers.windows = {
      type: 'local',
      command: winCmd,
      environment: {
        ANONYMIZED_TELEMETRY: 'false',
        WINDOWS_MCP_SCREENSHOT_SCALE: String(desk.screenshotScale != null ? desk.screenshotScale : 0.75),
        WINDOWS_MCP_MAX_IMAGE_SIZE: String(desk.maxImageSize || '1280x720')
      },
      timeout: { startup: 45000, catalog: 30000, execution: 600000 }
    };
  }

  // 2) Yerel kontrol duzlemi MCP koprusu (ajan): stdio (ajan-mcp, DPAPI) veya Streamable HTTP (/mcp, sifir ek surec).
  if (f.controlPlane !== false && cp.enabled !== false) {
    const cpPort = Number(cp.port || 28900);
    if (cp.mcpTransport === 'http') {
      servers.ajan = {
        type: 'remote',
        url: `http://127.0.0.1:${cpPort}/mcp`,
        oauth: false,
        headers: {
          Authorization: 'Bearer {env:AJAN_CONTROL_TOKEN}'
        },
        timeout: { startup: 15000, catalog: 15000, execution: 120000 }
      };
    } else {
      servers.ajan = {
        type: 'local',
        command: ['ajan-mcp'],
        environment: {
          AJAN_AGENTD_URL: `http://127.0.0.1:${cpPort}`,
          AJAN_AGENT_ROOT_NAME: String(profile.agentRootName || 'AjanInfra')
        },
        timeout: { startup: 15000, catalog: 15000, execution: 120000 }
      };
    }
  }

  // 3) Opsiyonel tarayici yedek MCP (Aralik 2026: Chrome 144+ --autoConnect veya Playwright Bridge extension)
  if (br.fallback === 'chrome-devtools-autoconnect') {
    servers.chrome_devtools = {
      type: 'local',
      command: ['npx', '-y', 'chrome-devtools-mcp@latest', '--autoConnect'],
      timeout: { startup: 30000, catalog: 30000, execution: 120000 }
    };
  } else if (br.fallback === 'playwright-bridge') {
    servers.playwright = {
      type: 'local',
      command: ['npx', '-y', '@playwright/mcp@latest', '--extension'],
      timeout: { startup: 30000, catalog: 30000, execution: 120000 }
    };
  }

  const cfg = {
    $schema: 'https://opencode.ai/config.json',
    default_agent: profile.opencode.agent,
    // Not: kok `model` alani varyanti (effort) tutmaz; #max ajan/komut tanimlarinda tasinir.
    model: (profile.opencode && profile.opencode.defaultModel) || 'opencode-go/muse-ember-1.1',
    websearch: { provider: (profile.websearch && profile.websearch.provider) || 'exa' },
    mcp: { servers },
    permissions
  };

  // v3.2: Yerel OpenCode Guardian eklentisi (opencode v2.6+ dizin paketi: ./plugins/ajan-guardian).
  const guard = profile.guardian || {};
  if (guard.enabled !== false) {
    cfg.plugins = ['./plugins/ajan-guardian'];
  }

  // D2 + v3.0 savunma derinligi: sir dosyalari icin hard-deny (read/grep/glob/shell + Windows-MCP!).
  // Policies permission'lari yalniz sikilastirir; "allow always" onayini da ezer. Tum izin modlarinda gecerli.
  const secretPathPatterns = ['*secrets*', '*.env', '*.env.*', '*control-token*', '*agent-token*', '*opencode-password*', '*openrouter-key*', '*/.ssh/*'];
  const secretPolicies = [];
  for (const tool of ['read', 'grep', 'glob']) {
    for (const p of secretPathPatterns) {
      secretPolicies.push({ action: 'tool.use', resource: `${tool}:${p}`, effect: 'deny' });
    }
  }
  const execSecretPatterns = ['*secrets*', '*.env*', '*control-token*', '*agent-token*', '*opencode-password*', '*openrouter-key*'];
  for (const tool of ['shell', 'windows_PowerShell', 'windows_FileSystem', 'windows_Registry']) {
    for (const p of execSecretPatterns) {
      secretPolicies.push({ action: 'tool.use', resource: `${tool}:${p}`, effect: 'deny' });
    }
  }
  cfg.policies = secretPolicies;

  // OpenRouter yedek saglayicisi (OpenCode yerel openrouter provider'i): OPENROUTER_API_KEY ortamdan okunur.
  const fb = profile.fallback || {};
  if (fb.enabled !== false && fb.provider === 'openrouter') {
    const only = Array.isArray(fb.providerOnly) && fb.providerOnly.length ? fb.providerOnly : ['google-vertex/global'];
    cfg.providers = {
      openrouter: {
        env: ['OPENROUTER_API_KEY'],
        body: { provider: { only, allow_fallbacks: fb.allowFallbacks === true } }
      }
    };
  }
  const header = [
    `// AJAN ALTYAPI KITI v${KIT_VERSION} - profil: ${profile.profile} (${profile.machine.label})`,
    '// Birincil model her zaman: ' + ((profile.opencode && profile.opencode.agentModel) || 'opencode-go/muse-ember-1.1#max') + ' (OpenCode Go)',
    '// Bu dosya `ajanctl render` ile uretilir; elle duzenlemek yerine profiles/*.json degistirin.',
    '// "browse" MCP kaydini `browse install -a opencode` komutu kendisi ekler; "ajan" MCP shimi `07-controlplane.ps1` ile kurulur.',
    ''
  ].join('\n');
  return header + JSON.stringify(cfg, null, 2) + '\n';
}

export async function renderProfile({ profileName, overrides = {}, kitRoot = KIT_ROOT, outRoot } = {}) {
  const profile = await loadProfile(profileName, { kitRoot, overrides });
  const ctx = { ...profile, kitVersion: KIT_VERSION, computed: computed(profile) };

  const resRoot = path.resolve(outRoot || path.join(kitRoot, 'rendered'), profile.profile);
  const opencodeDir = path.join(resRoot, 'opencode');
  await fs.rm(opencodeDir, { recursive: true, force: true });
  await fs.mkdir(opencodeDir, { recursive: true });

  const manifest = JSON.parse((await fs.readFile(path.join(kitRoot, 'templates', 'manifest.json'), 'utf8')).replace(/^\uFEFF/, ''));
  const outputs = [];
  for (const entry of manifest.files) {
    if (entry.when && !getPath(ctx, entry.when)) continue;
    const src = path.join(kitRoot, 'templates', entry.src);
    let text = await fs.readFile(src, 'utf8');
    text = renderTemplate(text, ctx, entry.src);
    const destRel = renderTemplate(entry.dest, ctx, entry.dest);
    const dest = path.join(resRoot, destRel);
    await fs.mkdir(path.dirname(dest), { recursive: true });
    await fs.writeFile(dest, text, 'utf8');
    outputs.push(destRel.replace(/\\/g, '/'));
  }

  await fs.writeFile(path.join(opencodeDir, 'opencode.jsonc'), buildOpenCodeConfig(profile), 'utf8');
  outputs.push('opencode/opencode.jsonc');

  const runtimeDir = path.join(resRoot, 'runtime');
  await fs.mkdir(runtimeDir, { recursive: true });
  const settings = { ...ctx, renderedAt: new Date().toISOString(), kitVersion: KIT_VERSION };
  delete settings.computed;
  await atomicWriteFile(path.join(runtimeDir, 'settings.json'), JSON.stringify(settings, null, 2), { encoding: 'utf8' });

  await atomicWriteFile(path.join(resRoot, 'RENDER-MANIFEST.json'), JSON.stringify({
    profile: profile.profile, label: profile.machine.label, renderedAt: settings.renderedAt,
    kitVersion: KIT_VERSION, overrides, outputs
  }, null, 2), { encoding: 'utf8' });

  return { profile: profile.profile, label: profile.machine.label, outDir: resRoot, files: outputs.length, outputs };
}

export async function doctorKit({ kitRoot = KIT_ROOT } = {}) {
  const report = { ok: true, kitRoot, node: process.version, profiles: [], templates: 0, problems: [] };
  const pdir = path.join(kitRoot, 'profiles');
  let files = [];
  try { files = (await fs.readdir(pdir)).filter((f) => f.endsWith('.json') && !f.startsWith('_') && f !== 'profile.schema.json'); }
  catch (err) { report.ok = false; report.problems.push('profiles klasoru okunamadi: ' + err.message); }
  for (const f of files) {
    try {
      const p = await loadProfile(f.replace(/\.json$/, ''), { kitRoot });
      report.profiles.push({
        profile: p.profile,
        label: p.machine.label,
        role: p.machine.role,
        hostname: p.machine.hostname || null,
        isBase: Boolean(p.machine.isBase),
        permissionMode: (p.opencode && p.opencode.permissionMode) || 'max'
      });
    } catch (err) {
      report.ok = false;
      report.problems.push(`${f}: ${err.message}`);
    }
  }
  try {
    const det = await detectProfileForHost({ kitRoot });
    report.hostDetection = {
      hostname: det.hostname,
      matched: det.matched,
      profile: det.profile,
      suggestedProfile: det.suggestedProfile
    };
  } catch { /* istege bagli */ }
  try {
    const manifest = JSON.parse((await fs.readFile(path.join(kitRoot, 'templates', 'manifest.json'), 'utf8')).replace(/^\uFEFF/, ''));
    report.templates = manifest.files.length;
    for (const e of manifest.files) {
      if (!(await exists(path.join(kitRoot, 'templates', e.src)))) {
        report.ok = false;
        report.problems.push('Template eksik: ' + e.src);
      }
    }
  } catch (err) {
    report.ok = false;
    report.problems.push('manifest okunamadi: ' + err.message);
  }
  if (report.profiles.length === 0) { report.ok = false; report.problems.push('Hic profil bulunamadi'); }
  try {
    const rootVer = await readRootVersionFile(kitRoot);
    if (rootVer !== KIT_VERSION) {
      report.ok = false;
      report.problems.push(`Surum uyusmazligi: VERSION=${rootVer}, src/package.json=${KIT_VERSION}`);
    }
  } catch (err) {
    if (err && err.code !== 'ENOENT') {
      report.ok = false;
      report.problems.push('VERSION dosyasi okunamadi: ' + err.message);
    }
  }
  const runtimeDir = path.join(kitRoot, 'runtime');
  if (await exists(runtimeDir)) {
    for (const scriptName of ['Start-OpenCodeElevated.ps1', 'Start-ControlPlane.ps1', 'agent-watchdog.ps1']) {
      if (!(await exists(path.join(runtimeDir, scriptName)))) {
        report.ok = false;
        report.problems.push('Runtime script eksik: runtime/' + scriptName);
      }
    }
  }
  return report;
}
