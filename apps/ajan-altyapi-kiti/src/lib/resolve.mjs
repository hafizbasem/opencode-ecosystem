// ajanctl, acceptance, mcp-server ve eval-replay arasinda ortak ayar/kok/token/URL cozumu.
// Tek desen: --flag > env > secrets/<dosya> (DPAPI seffaf cozumlu).
import fsp from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { KIT_ROOT } from './config.mjs';
import { readSecretFile } from './secrets.mjs';

export function localAppDataBase(env = process.env) {
  return (env && env.LOCALAPPDATA) || path.join(os.homedir(), 'AppData', 'Local');
}

export async function readJsonFile(filePath, readFileFn = null) {
  const reader = readFileFn || ((p, o) => fsp.readFile(p, o));
  const raw = await reader(filePath, 'utf8');
  return JSON.parse(String(raw).replace(/^\uFEFF/, ''));
}

export async function loadFirstSettings({ flags = {}, env = process.env, kitRoot = KIT_ROOT, readFileFn = null } = {}) {
  const profile = (typeof flags.profile === 'string' && flags.profile) || (env && env.AJAN_PROFILE) || 'work';
  const localBase = localAppDataBase(env);
  const candidates = [];
  if (typeof flags.settings === 'string' && flags.settings) candidates.push(flags.settings);
  candidates.push(path.join(kitRoot, 'rendered', profile, 'runtime', 'settings.json'));
  if (typeof flags.root === 'string' && flags.root) {
    const installed = path.isAbsolute(flags.root)
      ? path.join(flags.root, 'settings.json')
      : path.join(localBase, flags.root, 'settings.json');
    candidates.push(installed);
  }
  candidates.push(path.join(kitRoot, 'rendered', 'personal', 'runtime', 'settings.json'));
  candidates.push(path.join(localBase, 'AjanInfra', 'settings.json'));
  for (const c of candidates) {
    try { return await readJsonFile(c, readFileFn); } catch { /* siradaki */ }
  }
  return null;
}

export async function resolveAgentRootDir({ flags = {}, env = process.env, kitRoot = KIT_ROOT, settings = undefined, readFileFn = null } = {}) {
  if (typeof flags.root === 'string' && flags.root && path.isAbsolute(flags.root)) {
    return path.resolve(flags.root);
  }
  if (env && env.AJAN_ROOT && (!flags.root || flags.root === true)) {
    return path.resolve(String(env.AJAN_ROOT));
  }
  let rootName = (typeof flags.root === 'string' && flags.root) || null;
  if (!rootName) {
    const s = settings === undefined ? await loadFirstSettings({ flags, env, kitRoot, readFileFn }) : settings;
    if (s && s.agentRootName) rootName = s.agentRootName;
  }
  if (!rootName) rootName = (env && env.AJAN_AGENT_ROOT_NAME) || 'AjanInfra';
  return path.join(localAppDataBase(env), rootName);
}

export async function tryReadSecret(filePath, opts = {}) {
  try {
    return await readSecretFile(filePath, opts);
  } catch {
    return '';
  }
}
