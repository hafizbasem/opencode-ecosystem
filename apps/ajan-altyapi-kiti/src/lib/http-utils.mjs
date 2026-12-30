// Ortak HTTP, kimlik, yol guvenligi ve sanitizasyon yardimcilari (server.mjs'den ayristirildi).
import crypto from 'node:crypto';
import path from 'node:path';
import { isSafeKey } from './schema.mjs';

export const MAX_ARTIFACT_FILE_BYTES = 1024 * 1024; // 1 MB (ince istemci heap korumasi)

const SENSITIVE_DIR_SEGMENTS = new Set(['secrets', '.ssh', 'audit']);
const SENSITIVE_FILE_PATTERNS = [
  /^\.env(\.|$)/i,
  /(control-token|agent-token|opencode-password|openrouter-key)/i,
  /\.(pem|pfx|p12|key)$/i
];

export function httpError(status, message, code) {
  const e = new Error(message);
  e.status = status;
  e.code = code || 'error';
  return e;
}

export function sendJson(res, status, body, headers = {}) {
  const data = JSON.stringify(body);
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': Buffer.byteLength(data),
    'x-content-type-options': 'nosniff',
    'x-frame-options': 'DENY',
    'referrer-policy': 'no-referrer',
    ...headers
  });
  res.end(data);
}

export function readJsonBody(req, { limit = 1024 * 1024, allowArray = false } = {}) {
  const maxBytes = typeof limit === 'number' ? limit : 1024 * 1024;
  return new Promise((resolve, reject) => {
    let size = 0;
    let rejected = false;
    const chunks = [];
    req.on('data', (c) => {
      if (rejected) return;
      size += c.length;
      if (size > maxBytes) {
        rejected = true;
        reject(httpError(413, 'istek govdesi cok buyuk', 'payload_too_large'));
        req.destroy();
      } else chunks.push(c);
    });
    req.on('end', () => {
      if (rejected) return;
      const raw = Buffer.concat(chunks).toString('utf8');
      if (!raw.trim()) return resolve({});
      let parsed;
      try {
        parsed = JSON.parse(raw);
      } catch {
        return reject(httpError(400, 'gecersiz JSON', 'bad_request'));
      }
      if (!parsed || typeof parsed !== 'object' || (!allowArray && Array.isArray(parsed))) {
        return reject(httpError(400, allowArray ? 'JSON govdesi nesne veya dizi olmali' : 'JSON govdesi bir nesne olmali', 'validation_error'));
      }
      resolve(parsed);
    });
    req.on('error', (err) => {
      if (!rejected) { rejected = true; reject(err); }
    });
  });
}

export function safeEqual(a, b) {
  const ba = Buffer.from(String(a ?? ''));
  const bb = Buffer.from(String(b ?? ''));
  if (ba.length !== bb.length) return false;
  try { return crypto.timingSafeEqual(ba, bb); } catch { return false; }
}

export function safeDecodeSegment(seg) {
  try {
    return decodeURIComponent(seg);
  } catch {
    throw httpError(400, 'gecersiz URL kodlamasi', 'bad_request');
  }
}

export function lookupOwnPath(obj, dotted) {
  if (!obj || typeof obj !== 'object') return undefined;
  if (Object.hasOwn(obj, dotted)) return obj[dotted];
  return String(dotted).split('.').reduce((cur, k) => {
    if (!cur || typeof cur !== 'object' || !isSafeKey(k) || !Object.hasOwn(cur, k)) return undefined;
    return cur[k];
  }, obj);
}

export function fillTemplate(text, values) {
  return String(text).replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_, k) => {
    const v = lookupOwnPath(values, k);
    return v == null ? '' : String(v);
  });
}

// child mutlak yolu root'un KESIN altinda mi? (root'un kendisi degil)
export function isUnderRoot(child, root) {
  const rel = path.relative(path.resolve(String(root)), path.resolve(String(child)));
  return rel !== '' && rel !== '..' && !rel.startsWith('..' + path.sep) && !path.isAbsolute(rel);
}

// D2/T11 savunma derinligi: allowlist koklerinin icinde kalsa dahi sir/audit dosyalari okunamaz.
export function isSensitiveArtifactPath(targetPath) {
  const normalized = path.resolve(String(targetPath || ''));
  const parts = normalized.split(/[\\/]+/).filter(Boolean);
  for (let i = 0; i < parts.length - 1; i++) {
    if (SENSITIVE_DIR_SEGMENTS.has(parts[i].toLowerCase())) return true;
  }
  const base = parts[parts.length - 1] || '';
  if (SENSITIVE_DIR_SEGMENTS.has(base.toLowerCase())) return true;
  return SENSITIVE_FILE_PATTERNS.some((re) => re.test(base));
}

export function escapeLabel(value) {
  return String(value).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, '\\n');
}

export function sanitizeSessionId(value) {
  if (typeof value !== 'string' && typeof value !== 'number') return '';
  const sid = String(value).trim().slice(0, 512);
  if (!sid || /[\r\n\u0000-\u001f\u007f]/.test(sid)) return '';
  return sid;
}

export function sessionIdFromReq(req) {
  const headers = req && typeof req === 'object' ? req.headers : null;
  if (!headers || typeof headers !== 'object') return '';
  return sanitizeSessionId(headers['x-session-id'] || headers['X-Session-Id'] || headers['X-Session-ID'] || '');
}

export function withJobDuration(job) {
  if (!job || typeof job !== 'object') return job;
  const started = Date.parse(job.startedAt || '');
  const finished = Date.parse(job.finishedAt || '');
  let durationMs = null;
  if (Number.isFinite(started) && Number.isFinite(finished) && finished >= started) durationMs = finished - started;
  else if (Number.isFinite(started)) durationMs = Math.max(0, Date.now() - started);
  return { ...job, durationMs };
}
