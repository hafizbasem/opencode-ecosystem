// Minimal JSON Schema benzeri dogrulayici + yardimcilar (sifir bagimlilik).
// Prototype pollution'a karsi __proto__/constructor/prototype anahtarlari engellenir.

const FORBIDDEN_KEYS = new Set(['__proto__', 'constructor', 'prototype']);

export function isSafeKey(k) {
  return typeof k === 'string' && !FORBIDDEN_KEYS.has(k);
}

export function typeOf(v) {
  if (Array.isArray(v)) return 'array';
  if (v === null) return 'null';
  if (typeof v === 'number' && !Number.isFinite(v)) return 'nan';
  if (Number.isInteger(v)) return 'integer';
  return typeof v;
}

export function validate(schema, data, path = '$') {
  const errors = [];
  if (!schema || typeof schema !== 'object') return { ok: true, errors };
  if (schema.type) {
    const types = Array.isArray(schema.type) ? schema.type : [schema.type];
    const t = typeOf(data);
    const match = types.some((x) => x === t || (x === 'number' && t === 'integer'));
    if (!match) {
      errors.push(`${path}: beklenen ${types.join('|')}, gelen ${t}`);
      return { ok: false, errors };
    }
  }
  if (schema.enum && !schema.enum.includes(data)) {
    errors.push(`${path}: su degerlerden biri olmali: ${schema.enum.join(', ')}`);
  }
  if (typeof data === 'string') {
    if (schema.minLength != null && data.length < schema.minLength) errors.push(`${path}: en az ${schema.minLength} karakter`);
    if (schema.maxLength != null && data.length > schema.maxLength) errors.push(`${path}: en fazla ${schema.maxLength} karakter`);
    if (schema.pattern && !(new RegExp(schema.pattern)).test(data)) errors.push(`${path}: desene uymuyor (${schema.pattern})`);
  }
  if (typeof data === 'number') {
    if (schema.minimum != null && data < schema.minimum) errors.push(`${path}: >= ${schema.minimum} olmali`);
    if (schema.maximum != null && data > schema.maximum) errors.push(`${path}: <= ${schema.maximum} olmali`);
  }
  const t = typeOf(data);
  if (t === 'array') {
    if (schema.minItems != null && data.length < schema.minItems) errors.push(`${path}: en az ${schema.minItems} oge`);
    if (schema.maxItems != null && data.length > schema.maxItems) errors.push(`${path}: en fazla ${schema.maxItems} oge`);
    if (schema.items) data.forEach((item, i) => { errors.push(...validate(schema.items, item, `${path}[${i}]`).errors); });
  }
  if (t === 'object') {
    for (const req of (schema.required || [])) {
      if (!Object.hasOwn(data, req)) errors.push(`${path}: zorunlu alan eksik '${req}'`);
    }
    if (schema.properties) {
      for (const [k, sub] of Object.entries(schema.properties)) {
        if (Object.hasOwn(data, k)) errors.push(...validate(sub, data[k], `${path}.${k}`).errors);
      }
      if (schema.additionalProperties === false) {
        for (const k of Object.keys(data)) {
          if (!Object.hasOwn(schema.properties, k)) errors.push(`${path}: izin verilmeyen alan '${k}'`);
        }
      }
    }
  }
  return { ok: errors.length === 0, errors };
}

export function applyDefaults(schema, data) {
  if (!schema || typeof schema !== 'object') return data;
  if (schema.type === 'object' && data && typeof data === 'object' && !Array.isArray(data)) {
    const out = { ...data };
    for (const [k, sub] of Object.entries(schema.properties || {})) {
      if (!isSafeKey(k)) continue;
      if (out[k] === undefined && sub.default !== undefined) out[k] = structuredClone(sub.default);
      else if (out[k] !== undefined) out[k] = applyDefaults(sub, out[k]);
    }
    return out;
  }
  return data;
}

export function deepMerge(base, over) {
  if (over === undefined) return structuredClone(base);
  if (base === null || typeof base !== 'object' || Array.isArray(base)) return structuredClone(over);
  if (over === null || typeof over !== 'object' || Array.isArray(over)) return structuredClone(over);
  const out = {};
  for (const [k, v] of Object.entries(base)) {
    if (!isSafeKey(k)) continue;
    out[k] = structuredClone(v);
  }
  for (const [k, v] of Object.entries(over)) {
    if (!isSafeKey(k)) continue;
    out[k] = Object.hasOwn(out, k) ? deepMerge(out[k], v) : structuredClone(v);
  }
  return out;
}
