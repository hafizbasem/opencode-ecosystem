// v3.2: ajan-guardian.mjs guvenlik telemetrisi (logs/guardian.jsonl) salt-okunur okuyucu ve ozetleyici.
// Sifir bagimlilik; buyuk loglarda yalniz son parca okunur; eksik dosyada bos ozet doner.
import fsp from 'node:fs/promises';

const MAX_READ_BYTES = 256 * 1024;

export async function readGuardianEvents(filePath, { tail = 50 } = {}) {
  const safeTail = Number.isFinite(Number(tail)) ? Math.min(500, Math.max(0, Math.floor(Number(tail)))) : 50;
  const empty = {
    ok: true,
    file: filePath || null,
    exists: false,
    total: 0,
    counts: {},
    events: []
  };
  if (!filePath || typeof filePath !== 'string') return empty;

  let raw = '';
  try {
    const st = await fsp.stat(filePath);
    if (st.size <= MAX_READ_BYTES) {
      raw = await fsp.readFile(filePath, 'utf8');
    } else {
      const fh = await fsp.open(filePath, 'r');
      try {
        const buf = Buffer.allocUnsafe(MAX_READ_BYTES);
        const { bytesRead } = await fh.read(buf, 0, MAX_READ_BYTES, st.size - MAX_READ_BYTES);
        const chunk = buf.subarray(0, bytesRead).toString('utf8');
        const nl = chunk.indexOf('\n');
        raw = nl >= 0 ? chunk.slice(nl + 1) : chunk;
      } finally {
        await fh.close();
      }
    }
  } catch (err) {
    if (err && err.code === 'ENOENT') return empty;
    return { ...empty, ok: false, error: err && err.message ? err.message : String(err) };
  }

  const counts = {};
  const parsed = [];
  for (const line of raw.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      const rec = JSON.parse(trimmed);
      if (!rec || typeof rec !== 'object') continue;
      const ev = String(rec.event || 'unknown');
      counts[ev] = (counts[ev] || 0) + 1;
      parsed.push(rec);
    } catch {
      // Bozuk satir atlanir
    }
  }

  return {
    ok: true,
    file: filePath,
    exists: true,
    total: parsed.length,
    counts,
    events: safeTail === 0 ? [] : parsed.slice(-safeTail)
  };
}
