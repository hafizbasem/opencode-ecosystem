// HajjBot v19.0.0 — OpenCode Native Behavioral, Legacy-Blocker & 3-Stage Unified Brain Sync Plugin v2
// Zero external dependencies, pure ESM. Runs alongside `ajan-guardian`.
// Enforces:
//   1) Permanent WhatsApp Tab Law: blocks new web.whatsapp.com / chat.whatsapp.com tabs & WA reloads/navigates
//   2) HTTP 429 Websearch Shield: redirects `websearch` queries containing `chat.whatsapp.com` to Rust/Blood/SearXNG
//   3) K-31 Zero-Garbage Ingest Shield: blocks unfiltered `wa.ps1 ingest --raw` -> enforces `hajjbot_ingest_smart`
//   4) Blood #73 Retired Legacy Blocker: blocks retired scripts (browse-doctor.ps1, comptia_bridge, hajjbot-supervisor.ps1, qa-v4..v115)
//   5) Plan 3 v19.0.0 Unified Brain Sync Auto-Delta: tracks per-session `brain_epoch` against `data/UNIFIED_BRAIN_STATE.json`
//      and injects a single compact [BRAIN-SYNC EPOCH #N] notice whenever Antigravity publishes an update!

import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';

const LOG_FILE = 'C:\\COMPUTERUSEAGENT\\whatsapp-groups\\logs\\hajjbot-plugin.jsonl';
const BRAIN_STATE_FILE = 'C:\\COMPUTERUSEAGENT\\whatsapp-groups\\data\\UNIFIED_BRAIN_STATE.json';
const SESSION_EPOCHS = new Map();

const RETIRED_LEGACY = [
  ['browse-doctor.ps1', 'bin\\hajjbot-phoenix.exe veya http://127.0.0.1:8767/'],
  ['hajjbot-supervisor.ps1', 'bin\\hajjbot-phoenix.exe --cold-boot'],
  ['comptia_bridge_code.js', 'Çok-kanallı WhatsApp (LINK / HajjBot · Durum / ADHAM AI AGENT)'],
  ['comptia_bridge_loader.js', 'Çok-kanallı WhatsApp'],
  ['run-web-panel.ps1', 'pythonw scripts\\run_webpanel_silent.pyw'],
];

async function logPluginEvent(event, tool, sessionId, detail) {
  try {
    await fsp.mkdir(path.dirname(LOG_FILE), { recursive: true });
    const line = JSON.stringify({
      ts: new Date().toISOString(),
      plugin: 'hajjbot-native@19.0.0',
      event,
      tool,
      sessionId: String(sessionId || 'unknown').slice(-12),
      detail: String(detail || '').slice(0, 220),
    }) + '\n';
    await fsp.appendFile(LOG_FILE, line, 'utf8');
  } catch {
    // Non-fatal telemetry
  }
}

function serializeArgs(args) {
  if (typeof args === 'string') return args;
  try {
    return JSON.stringify(args || {});
  } catch {
    return String(args || '');
  }
}

function readBrainStateFast() {
  try {
    if (!fs.existsSync(BRAIN_STATE_FILE)) return null;
    return JSON.parse(fs.readFileSync(BRAIN_STATE_FILE, 'utf8'));
  } catch {
    return null;
  }
}

export function createHajjBotNativeHooks() {
  return {
    'tool.execute.before': async (input, output) => {
      const toolName = String((input && input.tool) || '').trim();
      const norm = toolName.toLowerCase();
      const args = (output && output.args !== undefined) ? output.args : (input && input.args);
      const argText = serializeArgs(args).toLowerCase();
      const sid = (input && (input.sessionID || input.sessionId)) || 'default';

      // 1) Permanent WhatsApp Tab Law
      if (
        (norm.includes('browse') || norm.includes('chrome_devtools')) &&
        (norm.includes('navigate') || norm.includes('reload') || norm.includes('new') || norm.includes('open') || norm.includes('tabs'))
      ) {
        const mentionsWa = argText.includes('web.whatsapp.com') || argText.includes('chat.whatsapp.com');
        const isTabCreateOrNav =
          norm.includes('navigate') ||
          norm.includes('reload') ||
          argText.includes('"new"') ||
          argText.includes('"open"') ||
          argText.includes('"create"');
        if (mentionsWa && isTabCreateOrNav) {
          await logPluginEvent('wa_tab_law_blocked', toolName, sid, 'Yeni WA sekmesi / WA reload engellendi');
          throw new Error(
            'hajjbot-native (KALICI WHATSAPP SEKME KURALI): Yeni WhatsApp sekmesi acmak veya mevcut wa-join sekmesini yenilemek/navigate etmek YASAKTIR. ' +
            'Davet linklerini mevcut wa-join sekmesindeki LINK sohbetine yazip sohbetten tiklayin; sekme yoksa hajjbot_tab_lease(action="observe") ile bildirin.'
          );
        }
      }

      // 2) HTTP 429 Websearch Shield
      if (norm === 'websearch' || norm === 'web_search' || norm.endsWith('_websearch')) {
        if (argText.includes('chat.whatsapp.com')) {
          await logPluginEvent('websearch_429_redirect', toolName, sid, 'chat.whatsapp.com websearch engellendi -> Rust/Blood/SearXNG');
          throw new Error(
            'hajjbot-native (v19 HTTP 429 Kalkani): `websearch` ile `chat.whatsapp.com` aramasi %78+ HTTP 429 verir. ' +
            'Bunun yerine: (1) Blood Browser :8767 + SearXNG :8888 (`blood_scrape_wave.py`), (2) `hj.exe discover`, veya (3) Telegram t.me/s/ kullanin.'
          );
        }
      }

      // 3) K-31 Zero-Garbage Ingest Shield + 4) Blood #73 Retired Legacy Blocker
      if (norm === 'shell' || norm === 'bash' || norm === 'windows_powershell') {
        if (argText.includes('wa.ps1') && argText.includes('ingest') && argText.includes('--raw')) {
          await logPluginEvent('raw_ingest_blocked_k31', toolName, sid, 'Ham ingest --raw engellendi -> hajjbot_ingest_smart');
          throw new Error(
            'hajjbot-native (v19 K-31 Sifir-Cop Kalkani): Ham `wa.ps1 ingest --raw` KALICI OLARAK ENGELLENDI. `hajjbot_ingest_smart(apply=true)` kullanin.'
          );
        }
        for (const [bad, modern] of RETIRED_LEGACY) {
          if (argText.includes(bad)) {
            await logPluginEvent('legacy_blocked_b73', toolName, sid, `${bad} -> ${modern}`);
            throw new Error(
              `hajjbot-native (Blood #73 Emekli Betik Kalkani): '${bad}' kalici olarak kaldirildi. Yerine modern karsiligini kullanin: ${modern}`
            );
          }
        }
      }
    },

    'tool.execute.after': async (input, output) => {
      if (!output || typeof output !== 'object') return;
      const toolName = String((input && input.tool) || '').trim();
      const norm = toolName.toLowerCase();
      const sid = String((input && (input.sessionID || input.sessionId)) || 'default');

      if (norm.includes('hajjbot') && typeof output.output === 'string') {
        if (output.output.includes('"joined"') || output.output.includes('"applied": true')) {
          await logPluginEvent('mutation_observed', toolName, sid, 'DB degisikligi goruldu');
        }
      }

      // 5) Plan 3 (v19.0.0) Unified Brain Sync Auto-Delta Injection (zero token waste: once per new epoch!)
      const brain = readBrainStateFast();
      if (brain && typeof brain.brain_epoch === 'number') {
        const seen = SESSION_EPOCHS.get(sid) || 0;
        if (brain.brain_epoch > seen) {
          SESSION_EPOCHS.set(sid, brain.brain_epoch);
          const latest = Array.isArray(brain.recent_syncs) && brain.recent_syncs.length > 0 ? brain.recent_syncs[0] : null;
          const sidTag = latest ? latest.sync_id : `EPOCH-${brain.brain_epoch}`;
          const notice =
            `\n[UNIFIED-BRAIN-SYNC EPOCH #${brain.brain_epoch} · ${sidTag}] ` +
            `Antigravity guncellemesi: ${brain.last_antigravity_action} ` +
            `| Onay icin: brain_sync_ack(sync_id="${sidTag}", agent="<rol>", understood_summary="...")`;
          if (typeof output.output === 'string') {
            output.output += notice;
          }
          await logPluginEvent('brain_epoch_injected', toolName, sid, `epoch=${brain.brain_epoch} sync=${sidTag}`);
        }
      }
    },
  };
}

export default {
  id: 'hajjbot-native',
  version: '19.0.0',
  async setup() {
    return createHajjBotNativeHooks();
  },
};
