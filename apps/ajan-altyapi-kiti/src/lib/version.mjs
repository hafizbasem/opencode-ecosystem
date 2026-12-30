// Tek surum kaynagi: src/package.json (VERSION dosyasi ile parite doctor/lint tarafindan dogrulanir).
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const SRC_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PKG_PATH = path.join(SRC_DIR, 'package.json');

function readPackageVersion() {
  try {
    const raw = fs.readFileSync(PKG_PATH, 'utf8').replace(/^\uFEFF/, '');
    const pkg = JSON.parse(raw);
    if (pkg && typeof pkg.version === 'string' && pkg.version.trim()) return pkg.version.trim();
  } catch { /* yedek surum asagida */ }
  return '3.0.0';
}

export const KIT_VERSION = readPackageVersion();

export async function readRootVersionFile(kitRoot) {
  const file = path.join(kitRoot, 'VERSION');
  const raw = await fsp.readFile(file, 'utf8');
  return raw.replace(/^\uFEFF/, '').trim();
}
