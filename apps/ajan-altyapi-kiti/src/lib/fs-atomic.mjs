// Windows'ta guvenli atomik dosya yazimi: benzersiz gecici dosya + Defender/AV
// kaynakli gecici EPERM/EBUSY/EACCES kilitlerine karsi kisa geri cekilmeli rename.
import fsp from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';

const RETRYABLE_RENAME_CODES = new Set(['EPERM', 'EBUSY', 'EACCES']);

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function atomicWriteFile(filePath, content, { encoding = 'utf8', mode, retries = 5 } = {}) {
  const dir = path.dirname(filePath);
  await fsp.mkdir(dir, { recursive: true });
  const tmp = `${filePath}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`;
  const writeOpts = mode != null ? { encoding, mode } : { encoding };
  try {
    await fsp.writeFile(tmp, content, writeOpts);
    let lastErr = null;
    for (let attempt = 0; attempt <= retries; attempt++) {
      try {
        await fsp.rename(tmp, filePath);
        return;
      } catch (err) {
        lastErr = err;
        if (!err || !RETRYABLE_RENAME_CODES.has(err.code) || attempt === retries) break;
        const delayMs = 15 * (attempt + 1) + Math.floor(Math.random() * 15);
        await sleep(delayMs);
      }
    }
    throw lastErr;
  } catch (err) {
    await fsp.rm(tmp, { force: true }).catch(() => {});
    throw err;
  }
}
