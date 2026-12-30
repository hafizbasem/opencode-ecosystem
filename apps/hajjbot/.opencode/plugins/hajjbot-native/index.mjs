// HajjBot v6.0 — OpenCode Native Behavioral, Zero-Garbage & Velocity Plugin
// Zero external dependencies, pure ESM. Runs alongside `ajan-guardian`.
// Enforces:
//   1) Permanent WhatsApp Tab Law: blocks new web.whatsapp.com / chat.whatsapp.com tabs & WA reloads/navigates
//   2) HTTP 429 Websearch Shield: redirects `websearch` queries containing `chat.whatsapp.com` to Rust Deep-Crawl/OMNISCOUT/Snowball
//   3) K-31 Zero-Garbage Ingest Shield: blocks unfiltered `wa.ps1 ingest --raw` -> enforces `hajjbot_ingest_smart`!
//   4) Telemetry: logs plugin interventions to `C:\COMPUTERUSEAGENT\whatsapp-groups\logs\hajjbot-plugin.jsonl`

import fsp from 'node:fs/promises';
import path from 'node:path';

const LOG_FILE = 'C:\\COMPUTERUSEAGENT\\whatsapp-groups\\logs\\hajjbot-plugin.jsonl';

async function logPluginEvent(event, tool, sessionId, detail) {
  try {
    await fsp.mkdir(path.dirname(LOG_FILE), { recursive: true });
    const line = JSON.stringify({
      ts: new Date().toISOString(),
      plugin: 'hajjbot-native@6.0.0',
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

export function createHajjBotNativeHooks() {
  return {
    'tool.execute.before': async (input, output) => {
      const toolName = String((input && input.tool) || '').trim();
      const norm = toolName.toLowerCase();
      const args = (output && output.args !== undefined) ? output.args : (input && input.args);
      const argText = serializeArgs(args).toLowerCase();
      const sid = (input && (input.sessionID || input.sessionId)) || 'default';

      // 1) Permanent WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates!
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

      // 2) HTTP 429 Websearch Shield: stop burning tokens on 429-blocked chat.whatsapp.com websearch!
      if (norm === 'websearch' || norm === 'web_search' || norm.endsWith('_websearch')) {
        if (argText.includes('chat.whatsapp.com')) {
          await logPluginEvent('websearch_429_redirect', toolName, sid, 'chat.whatsapp.com websearch engellendi -> Rust/Dizin/Snowball');
          throw new Error(
            'hajjbot-native (v3.0 HTTP 429 Kalkani): `websearch` ile `chat.whatsapp.com` aramasi %78+ HTTP 429 / 0 yeni kod verir ve bosuna token yakar. ' +
            'Bunun yerine: (1) Rust 0-LLM dizin motoru (`hj.exe discover` / `tr_discovery.py`), (2) Telegram t.me/s/ taramasi veya (3) `browser/wa_links_snowball.js` (Media->Links kartopu) kullanin.'
          );
        }
      }
      // 3) K-31 Zero-Garbage Ingest Shield: block unfiltered `wa.ps1 ingest --raw` -> enforce `hajjbot_ingest_smart`!
      if (norm === 'shell' || norm === 'bash' || norm === 'windows_powershell') {
        if (argText.includes('wa.ps1') && argText.includes('ingest') && argText.includes('--raw')) {
          await logPluginEvent('raw_ingest_blocked_k31', toolName, sid, 'Ham ingest --raw engellendi -> hajjbot_ingest_smart');
          throw new Error(
            'hajjbot-native (v6.0 K-31 Sıfır-Çöp Kalkanı): Ham `wa.ps1 ingest --raw` komutu DB yi ölü/Rusça/okul linkleriyle kirlettiği için KALICI OLARAK ENGELLENDİ. ' +
            'Bunun yerine `hajjbot_ingest_smart(apply=true)` MCP aracını veya `hj.exe ingest-smart --file <dosya> --source <kaynak> --apply` komutunu kullanın!'
          );
        }
      }
    },

    'tool.execute.after': async (input, output) => {
      if (!output || typeof output !== 'object') return;
      const toolName = String((input && input.tool) || '').trim();
      const norm = toolName.toLowerCase();
      const sid = (input && (input.sessionID || input.sessionId)) || 'default';

      // Track successful join/ingest mutations for automatic lists_drift=0 awareness
      if (norm.includes('hajjbot') && typeof output.output === 'string') {
        if (output.output.includes('"joined"') || output.output.includes('"applied": true')) {
          await logPluginEvent('mutation_observed', toolName, sid, 'DB degisikligi goruldu (lists sync onerilir)');
        }
      }
    },
  };
}

export default {
  id: 'hajjbot-native',
  async setup() {
    return createHajjBotNativeHooks();
  },
};
