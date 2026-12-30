#!/usr/bin/env node
// J3: sifir bagimlilikli butunluk ve sozdizimi kapisi.
// 1) src/**/*.mjs + scripts/*.mjs dosyalari `node --check` ile dogrulanir.
// 2) Tum *.ps1 dosyalari Windows PowerShell 5.1 ASCII-only kurali icin bayt duzeyinde denetlenir.
// 3) Profil/sablon/fixture JSON dosyalari ve VERSION <-> src/package.json paritesi dogrulanir.
// Kullanim: npm run lint   (veya: node bin/lint.mjs) - bulundugu dizinden bagimsiz calisir.
import { spawnSync } from 'node:child_process';
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const srcRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const kitRoot = path.resolve(srcRoot, '..');

function collectByExt(dir, ext, out, skipDirs = new Set(['node_modules', '.git', 'logs'])) {
  if (!existsSync(dir)) return out;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (skipDirs.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) collectByExt(full, ext, out, skipDirs);
    else if (entry.isFile() && entry.name.toLowerCase().endsWith(ext)) out.push(full);
  }
  return out;
}

let failed = 0;

// 1) ESM sozdizimi denetimi (src/**/*.mjs + scripts/*.mjs + rendered/**/plugins/*.mjs)
const mjsFiles = [
  ...collectByExt(srcRoot, '.mjs', []),
  ...collectByExt(path.join(kitRoot, 'scripts'), '.mjs', []),
  ...collectByExt(path.join(kitRoot, 'rendered'), '.mjs', [])
].sort();
if (mjsFiles.length === 0) {
  console.error(`[lint] HATA: ${srcRoot} altinda .mjs bulunamadi`);
  process.exit(1);
}
for (const file of mjsFiles) {
  const rel = path.relative(kitRoot, file);
  const res = spawnSync(process.execPath, ['--check', file], { encoding: 'utf8' });
  if (res.status !== 0) {
    failed++;
    console.error(`[lint] FAIL syntax ${rel}`);
    if (res.stderr) process.stderr.write(res.stderr);
    if (res.stdout) process.stdout.write(res.stdout);
  }
}

// 2) PowerShell 5.1 ASCII-only + tr-TR locale regex guvenligi denetimi (tum kit *.ps1)
const ps1Files = collectByExt(kitRoot, '.ps1', []).sort();
// Turkce (tr-TR) Windows'ta case-insensitive -match/-replace [A-Z]/[a-z] araligi ASCII I/i ile bozulur; -cmatch/-creplace zorunlu.
const trLocaleRangeHazard = /-(?:match|notmatch|replace)\s+['"][^'"]*\[(?:A-Z|a-z)/;
for (const file of ps1Files) {
  const rel = path.relative(kitRoot, file);
  const buf = readFileSync(file);
  let nonAscii = 0;
  for (let i = 0; i < buf.length; i++) {
    if (buf[i] > 127) nonAscii++;
  }
  if (nonAscii > 0) {
    failed++;
    console.error(`[lint] FAIL ascii ${rel}: ${nonAscii} non-ASCII byte (PS 5.1 ASCII-only kurali ihlali)`);
  }
  const lines = buf.toString('utf8').split(/\r?\n/);
  lines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) return;
    if (trLocaleRangeHazard.test(trimmed)) {
      failed++;
      console.error(`[lint] FAIL tr-TR-regex ${rel}:${idx + 1}: case-insensitive [A-Z]/[a-z] araligi yerine -cmatch/-creplace kullanin`);
    }
    if (/Write-Host\s+['"][^'"]*['"]\s+-f\s+/.test(trimmed)) {
      failed++;
      console.error(`[lint] FAIL write-host-f ${rel}:${idx + 1}: Write-Host "..." -f (-ForegroundColor olarak yorumlanir); parantez ("..." -f ...) kullanin`);
    }
  });
}

// 3) Kritik JSON dosyalari sozdizimi + VERSION <-> package.json paritesi
const jsonFiles = [
  path.join(srcRoot, 'package.json'),
  path.join(kitRoot, 'jsconfig.json'),
  path.join(kitRoot, 'tailnet-policy.example.json'),
  path.join(kitRoot, 'templates', 'manifest.json'),
  path.join(kitRoot, 'docs', 'fixtures', 'golden-prompts.json'),
  ...collectByExt(path.join(kitRoot, 'profiles'), '.json', [])
].filter((f) => existsSync(f)).sort();

let pkgVersion = null;
for (const file of jsonFiles) {
  const rel = path.relative(kitRoot, file);
  try {
    const parsed = JSON.parse(readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
    if (file === path.join(srcRoot, 'package.json')) pkgVersion = parsed.version;
  } catch (err) {
    failed++;
    console.error(`[lint] FAIL json ${rel}: ${err.message}`);
  }
}

const versionFile = path.join(kitRoot, 'VERSION');
if (existsSync(versionFile) && pkgVersion) {
  const rootVer = readFileSync(versionFile, 'utf8').replace(/^\uFEFF/, '').trim();
  if (rootVer !== pkgVersion) {
    failed++;
    console.error(`[lint] FAIL version-parity: VERSION=${rootVer} != src/package.json=${pkgVersion}`);
  }
}

if (failed > 0) {
  console.error(`[lint] ${failed} denetim basarisiz`);
  process.exit(1);
}
console.log(`[lint] OK - ${mjsFiles.length} .mjs, ${ps1Files.length} .ps1 (ASCII), ${jsonFiles.length} .json, VERSION=${pkgVersion} gecti`);
