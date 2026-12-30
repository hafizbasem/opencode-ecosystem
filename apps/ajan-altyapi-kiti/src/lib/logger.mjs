import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { redactString, redactValue } from './redact.mjs';

// B3: boyut bazli rotasyon - dosya maxBytes'i (varsayilan 5 MB) asacagi zaman
// rename zinciriyle .1, .2, .3 olarak dondurulur (en eski silinir), sonra yeni dosya acilir.
// E6: tum mesaj ve meta alanlari sir sizintisina karsi maskelenir; seviye filtresi uygulanir.
export const DEFAULT_MAX_BYTES = 5 * 1024 * 1024;
export const DEFAULT_MAX_FILES = 3;

const LEVEL_RANK = { debug: 10, info: 20, warn: 30, error: 40, silent: 99 };

function rankOf(level) {
  return LEVEL_RANK[String(level || 'info').toLowerCase()] ?? LEVEL_RANK.info;
}

export class Logger {
  constructor({ file, console: toConsole, level = 'info', maxBytes = DEFAULT_MAX_BYTES, maxFiles = DEFAULT_MAX_FILES, redact = true } = {}) {
    this.file = file;
    // Start-ControlPlane.ps1 gibi baslaticilar AJAN_LOG_CONSOLE=0 ile cift loglamayi kapatabilir.
    this.toConsole = toConsole !== undefined ? Boolean(toConsole) : process.env.AJAN_LOG_CONSOLE !== '0';
    this.level = String(level || 'info').toLowerCase();
    this._minRank = rankOf(this.level);
    this.maxBytes = Number(maxBytes) > 0 ? Number(maxBytes) : DEFAULT_MAX_BYTES;
    this.maxFiles = maxFiles == null ? DEFAULT_MAX_FILES : Math.max(0, Math.floor(Number(maxFiles) || 0));
    this.redact = redact !== false;
    this._currentSize = null;
    this.queue = Promise.resolve();
    if (file) fs.mkdirSync(path.dirname(file), { recursive: true });
  }

  _rotated(i) { return `${this.file}.${i}`; }

  async _renameIfExists(src, dest) {
    try { await fsp.rename(src, dest); } catch { /* yoksa atla */ }
  }

  async _rotate() {
    if (this.maxFiles <= 0) {
      try { await fsp.rm(this.file, { force: true }); } catch { /* yok */ }
      this._currentSize = 0;
      return;
    }
    // En eskiden baslayarak zincir kaydir: .2 -> .3, .1 -> .2 (varsa)
    for (let i = this.maxFiles; i >= 2; i--) {
      await this._renameIfExists(this._rotated(i - 1), this._rotated(i));
    }
    await this._renameIfExists(this.file, this._rotated(1));
    this._currentSize = 0;
  }

  async _append(line) {
    if (this._currentSize === null) {
      try { this._currentSize = (await fsp.stat(this.file)).size; } catch { this._currentSize = 0; }
    }
    const bytes = Buffer.byteLength(line, 'utf8');
    if (this._currentSize > 0 && this._currentSize + bytes > this.maxBytes) {
      await this._rotate();
    }
    await fsp.appendFile(this.file, line, 'utf8');
    this._currentSize += bytes;
  }

  _write(rec) {
    if (!this.file) return;
    let line;
    try {
      line = JSON.stringify(rec) + '\n';
    } catch {
      line = JSON.stringify({ ts: rec.ts, level: rec.level, msg: String(rec.msg || '') }) + '\n';
    }
    this.queue = this.queue.then(() => this._append(line)).catch(() => { this._currentSize = null; });
  }

  log(level, msg, meta = {}) {
    const lvl = String(level || 'info').toLowerCase();
    if (rankOf(lvl) < this._minRank) return;
    const safeMsg = this.redact ? redactString(String(msg ?? '')) : String(msg ?? '');
    const safeMeta = meta && typeof meta === 'object'
      ? (this.redact ? redactValue(meta) : meta)
      : {};
    const rec = { ts: new Date().toISOString(), level: lvl, msg: safeMsg, ...safeMeta };
    if (this.toConsole && lvl !== 'debug') {
      let extra = '';
      if (safeMeta && Object.keys(safeMeta).length) {
        try { extra = ' ' + JSON.stringify(safeMeta); } catch { extra = ''; }
      }
      console.log(`[${rec.ts}] ${lvl.toUpperCase()} ${safeMsg}${extra}`);
    }
    this._write(rec);
  }

  info(m, meta) { this.log('info', m, meta); }
  warn(m, meta) { this.log('warn', m, meta); }
  error(m, meta) { this.log('error', m, meta); }
  debug(m, meta) { this.log('debug', m, meta); }

  async flush() { await this.queue; }
}

export function nullLogger() {
  return new Logger({ console: false });
}
