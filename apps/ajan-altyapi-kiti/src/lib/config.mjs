import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { validate, deepMerge, isSafeKey } from './schema.mjs';

export const SRC_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const KIT_ROOT = path.resolve(SRC_DIR, '..');

export function getPath(obj, dotted) {
  return String(dotted).split('.').reduce((o, k) => {
    if (o == null || typeof o !== 'object' || !isSafeKey(k) || !Object.hasOwn(o, k)) return undefined;
    return o[k];
  }, obj);
}

export function setPath(obj, dotted, value) {
  const parts = String(dotted).split('.');
  for (const p of parts) {
    if (!p || !isSafeKey(p)) throw new Error(`Gecersiz veya guvensiz ayar yolu: ${dotted}`);
  }
  let cur = obj;
  for (let i = 0; i < parts.length - 1; i++) {
    const p = parts[i];
    if (!Object.hasOwn(cur, p) || typeof cur[p] !== 'object' || cur[p] === null || Array.isArray(cur[p])) {
      cur[p] = {};
    }
    cur = cur[p];
  }
  cur[parts[parts.length - 1]] = value;
  return obj;
}

export function parseScalar(v) {
  if (v === 'true') return true;
  if (v === 'false') return false;
  if (v === 'null') return null;
  if (/^-?\d+(\.\d+)?$/.test(v)) return Number(v);
  return v;
}

export async function exists(p) {
  try { await fs.access(p); return true; } catch { return false; }
}

export async function loadProfile(nameOrPath, { kitRoot = KIT_ROOT, overrides = {} } = {}) {
  const profilesDir = path.join(kitRoot, 'profiles');
  const fileName = String(nameOrPath).endsWith('.json') ? nameOrPath : `${nameOrPath}.json`;
  let file = path.join(profilesDir, fileName);
  if (!(await exists(file)) && (await exists(nameOrPath))) file = nameOrPath;
  const raw = JSON.parse((await fs.readFile(file, 'utf8')).replace(/^\uFEFF/, ''));
  const defaults = JSON.parse((await fs.readFile(path.join(profilesDir, '_defaults.json'), 'utf8')).replace(/^\uFEFF/, ''));
  const schema = JSON.parse((await fs.readFile(path.join(profilesDir, 'profile.schema.json'), 'utf8')).replace(/^\uFEFF/, ''));
  let merged = deepMerge(defaults, raw);
  const o = {};
  for (const [k, v] of Object.entries(overrides || {})) setPath(o, k, parseScalar(v));
  merged = deepMerge(merged, o);
  const { ok, errors } = validate(schema, merged);
  if (!ok) throw new Error('Profil dogrulanamadi: ' + errors.join('; '));
  return merged;
}

// Mevcut bilgisayarin hostname'ini profiles/*.json icindeki machine.hostname alanlariyla eslestirir.
// Eslesme yoksa henuz sahiplenilmemis profili (or. personal=XBASEMX ise yeni PC'de 'work') onerir.
export async function detectProfileForHost({ kitRoot = KIT_ROOT, hostname = os.hostname() } = {}) {
  const host = String(hostname || '').trim();
  const hostLower = host.toLowerCase();
  const profilesDir = path.join(kitRoot, 'profiles');
  const entries = (await fs.readdir(profilesDir))
    .filter((f) => f.endsWith('.json') && !f.startsWith('_') && !f.endsWith('.schema.json'))
    .sort();

  const knownHosts = [];
  let match = null;
  const unclaimed = [];

  for (const file of entries) {
    const name = file.slice(0, -5);
    let raw = null;
    try {
      raw = JSON.parse((await fs.readFile(path.join(profilesDir, file), 'utf8')).replace(/^\uFEFF/, ''));
    } catch { continue; }
    const m = (raw && raw.machine && typeof raw.machine === 'object') ? raw.machine : {};
    const pHost = typeof m.hostname === 'string' ? m.hostname.trim() : '';
    const info = {
      profile: raw.profile || name,
      label: m.label || name.toUpperCase(),
      role: m.role || name,
      displayName: m.displayName || name,
      hostname: pHost || null,
      formFactor: m.formFactor || 'unknown',
      isBase: Boolean(m.isBase)
    };
    knownHosts.push(info);
    if (pHost && hostLower && pHost.toLowerCase() === hostLower) {
      match = info;
    } else if (!pHost) {
      unclaimed.push(info.profile);
    }
  }

  const suggestedProfile = match ? match.profile : (unclaimed[0] || (knownHosts[0] ? knownHosts[0].profile : 'work'));
  return {
    ok: true,
    hostname: host,
    matched: Boolean(match),
    profile: match ? match.profile : null,
    suggestedProfile,
    device: match,
    unclaimedProfiles: unclaimed,
    knownHosts
  };
}
