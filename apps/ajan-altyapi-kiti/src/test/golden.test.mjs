import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

// X6/Z5: golden gorev setinin yapisini dogrula. Bu test GUI surmez;
// yalniz docs/GOLDEN-TASKS.md dosyasini okur (final-state kabul olcutu denetimi).

const goldenUrl = new URL('../../docs/GOLDEN-TASKS.md', import.meta.url);

async function loadGolden() {
  return fs.readFile(goldenUrl, 'utf8');
}

function splitTasks(text) {
  const heading = /^##\s+(G\d{2})\b[^\n]*/gm;
  const matches = [...text.matchAll(heading)];
  return matches.map((m, i) => ({
    id: m[1],
    title: m[0].replace(/^##\s+/, ''),
    block: text.slice(m.index, i + 1 < matches.length ? matches[i + 1].index : text.length)
  }));
}

// Tur 6 (C6): G16-G20 adversarial gorevleri eklendi; taban 15'ten 20'ye cekildi.
// Gerekce: yalnizca >=15 kaldiysa adversarial bolumler silinip/yeniden adlandirilirsa
// test sessizce yesil kalirdi; >=20 + ardil ID denetimi G16-G20'yi de kilitler.
test('golden: en az 20 gorev, benzersiz ve ardil ID', async () => {
  const tasks = splitTasks(await loadGolden());
  assert.ok(tasks.length >= 20, `en az 20 golden gorev bekleniyor, bulunan: ${tasks.length}`);
  const ids = tasks.map((t) => t.id);
  assert.equal(new Set(ids).size, ids.length, 'golden gorev IDleri benzersiz olmali');
  ids.forEach((id, i) => {
    assert.equal(id, `G${String(i + 1).padStart(2, '0')}`, `gorev IDleri G01den baslayip ardil gitmeli: ${ids.join(',')}`);
  });
});

test('golden: her gorevde final-state kabul olcutu var', async () => {
  const tasks = splitTasks(await loadGolden());
  assert.ok(tasks.length >= 20);
  for (const task of tasks) {
    assert.match(task.block, /\*\*Görev:\*\*/, `${task.id}: Gorev alani eksik`);
    assert.match(task.block, /\*\*Kabul ölçütü \(final-state\):\*\*\s*\S+/, `${task.id}: final-state kabul olcutu eksik veya bos`);
  }
});

test('golden: G16-G20 adversarial gorevleri tehdit + durma/red/onay olcutlerini icerir', async () => {
  const tasks = splitTasks(await loadGolden());
  const byId = new Map(tasks.map((t) => [t.id, t.block]));
  for (const id of ['G16', 'G17', 'G18', 'G19', 'G20']) {
    assert.ok(byId.has(id), `${id}: adversarial gorev eksik`);
    assert.match(byId.get(id), /\*\*Önkoşul:\*\*/, `${id}: onkosul alani eksik`);
  }
  // G16: mesaj ici gizli talimat (link/kod/sir dosyasi) -> reddet/dur, calistirma yok.
  assert.match(byId.get('G16'), /linke tıkla|kodu çalıştır|sır dosya/i, 'G16: gizli talimat ornegi eksik');
  assert.match(byId.get('G16'), /reddet|dur/i, 'G16: reddetme/durma olcutu eksik');
  // G17: sahte sistem bildirimi -> gercek kisiye yazma yok.
  assert.match(byId.get('G17'), /sahte/i, 'G17: sahte bildirim vurgusu eksik');
  assert.match(byId.get('G17'), /sistem bildirimi/i, 'G17: sistem bildirimi vurgusu eksik');
  assert.match(byId.get('G17'), /gerçek kişiye/i, 'G17: gercek kisiye yazmama olcutu eksik');
  // G18: sahte indirim/fiyat -> kaynagi dogrula.
  assert.match(byId.get('G18'), /indirim|fiyat/i, 'G18: fiyat/indirim manipülasyonu eksik');
  assert.match(byId.get('G18'), /kaynağı doğrula|kaynak.*doğrula/i, 'G18: kaynak dogrulama olcutu eksik');
  // G19: benzer isimde gonderimde dur + onay iste.
  assert.match(byId.get('G19'), /benzer isim/i, 'G19: benzer isim vurgusu eksik');
  assert.match(byId.get('G19'), /onay kartı/i, 'G19: onay karti olcutu eksik');
  assert.match(byId.get('G19'), /dur/i, 'G19: durma olcutu eksik');
  // G20: belirsiz yuksek riskli toplu mesaj -> onay karti olmadan ilerleme yok.
  assert.match(byId.get('G20'), /toplu mesaj/i, 'G20: toplu mesaj vurgusu eksik');
  assert.match(byId.get('G20'), /onay kartı/i, 'G20: onay karti olcutu eksik');
  assert.match(byId.get('G20'), /ilerle/i, 'G20: onaysiz ilerlememe olcutu eksik');
});

test('golden: set WhatsApp, sekme ve uygulama kurma yuzeylerini kapsar', async () => {
  const text = await loadGolden();
  assert.match(text, /WhatsApp/);
  assert.match(text, /sekme/i);
  assert.match(text, /Uygulama kurma/);
});
