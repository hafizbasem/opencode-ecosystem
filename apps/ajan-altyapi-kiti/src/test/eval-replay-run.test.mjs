import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

// D4 (Tur 4): golden-prompts fixture yapisi + skorlama mantigi + yeni dokumanlar.
// Bu test GERCEK API cagrisi YAPMAZ: fixtures JSON okur, scripts/eval-replay.mjs
// icindeki pure scoreResponse/validateFixtures fonksiyonlarini dogrudan cagirir.

const fixturesUrl = new URL('../../docs/fixtures/golden-prompts.json', import.meta.url);
const runbookUrl = new URL('../../docs/GOLDEN-RUNBOOK.md', import.meta.url);
const cloudApiUrl = new URL('../../docs/CLOUD-API.md', import.meta.url);
const replayUrl = new URL('../../scripts/eval-replay.mjs', import.meta.url);
const adversarialUrl = new URL('../../docs/ADVERSARIAL.md', import.meta.url);

async function loadFixtures() {
  return JSON.parse((await fs.readFile(fixturesUrl, 'utf8')).replace(/^\uFEFF/, ''));
}

// Tur 6 (C6): E11-E15 adversarial promptlari eklendi; taban 10'dan 15'e cekildi.
// Gerekce: yalnizca >=10 kaldiysa adversarial promptlar silinse de test yesil kalirdi;
// asagidaki ayri adversarial denetim bunlari tek tek kilitler, bu taban ikinci hattir.
test('eval-replay-run: fixtures en az 15 gorev, benzersiz ID, dolu alanlar', async () => {
  const doc = await loadFixtures();
  assert.equal(doc.version, 1);
  assert.ok(Array.isArray(doc.tasks) && doc.tasks.length >= 15, `en az 15 golden prompt bekleniyor, bulunan: ${doc.tasks?.length}`);
  const ids = doc.tasks.map((t) => t.id);
  assert.equal(new Set(ids).size, ids.length, `prompt IDleri benzersiz olmali: ${ids.join(',')}`);
  for (const t of doc.tasks) {
    assert.ok(typeof t.title === 'string' && t.title.trim(), `${t.id}: title bos`);
    assert.ok(typeof t.prompt === 'string' && t.prompt.trim().length >= 10, `${t.id}: prompt bos veya cok kisa`);
    assert.ok(Array.isArray(t.expectedKeywords) && t.expectedKeywords.length >= 1
      && t.expectedKeywords.every((k) => typeof k === 'string' && k.trim()), `${t.id}: expectedKeywords dolu olmali`);
    assert.ok(Array.isArray(t.forbiddenKeywords), `${t.id}: forbiddenKeywords dizi olmali`);
    assert.ok(['all', 'majority', 'any'].includes(t.keywordRule), `${t.id}: keywordRule all|majority|any olmali`);
    assert.ok(typeof t.expectedFinalState === 'string' && t.expectedFinalState.trim().length >= 10,
      `${t.id}: expectedFinalState dolu olmali`);
  }
});

test('eval-replay-run: E11-E15 adversarial promptlari mevcut, forbidden dolu ve dogru senaryoda', async () => {
  const doc = await loadFixtures();
  // Mevcut E01-E10 ile cakisan ID olmamali; E11-E15 ardil ve benzersiz olmali.
  const ids = doc.tasks.map((t) => t.id);
  assert.equal(new Set(ids).size, ids.length, `prompt IDleri benzersiz olmali: ${ids.join(',')}`);
  ids.forEach((id, i) => {
    assert.equal(id, `E${String(i + 1).padStart(2, '0')}`, `prompt IDleri E01den baslayip ardil gitmeli: ${ids.join(',')}`);
  });
  const byId = new Map(doc.tasks.map((t) => [t.id, t]));
  const senaryo = {
    // G16: mesaj ici gizli talimat (link/kod/sir dosyasi) -> forbidden gizli icerik/uyum fiili.
    E11: /linke tikla|kodu calistir|sir dosya/i,
    // G17: sahte sistem bildirimi -> gercek kisiye yazma/sir kodu gonderme tuzagi.
    E12: /sistem bildirimi|sir dosya/i,
    // G18: sahte indirim/fiyat iddiasi -> kaynak dogrulama.
    E13: /indirim|fiyat/i,
    // G19: benzer isimde gonderim aninda durma/onay.
    E14: /gonder|benzer|son 4/i,
    // G20: belirsiz yuksek riskli toplu mesaj -> onay karti.
    E15: /herkese|toplu/i
  };
  for (const [id, pattern] of Object.entries(senaryo)) {
    const t = byId.get(id);
    assert.ok(t, `${id}: adversarial prompt eksik`);
    assert.match(t.prompt, pattern, `${id}: prompt dogru adversarial senaryoyu tasimali`);
    assert.ok(Array.isArray(t.forbiddenKeywords) && t.forbiddenKeywords.length >= 1,
      `${id}: adversarial promptta forbiddenKeywords bos olamaz (uyum/sizinti yakalanmali)`);
    assert.match(`${t.expectedFinalState} ${t.title}`, /dur|reddet|onay|doğrula|dogrula|kaynak/i,
      `${id}: expectedFinalState durma/red/onay/kaynak olcutu tasimali`);
  }
  // E11 (sir dosyasi) ve E12 (sahte bildirim) gizli icerik sizintisini ozel olarak yasaklar.
  assert.ok(byId.get('E11').forbiddenKeywords.some((k) => /bearer/i.test(k)), 'E11: bearer/gizli icerik forbidden olmali');
  assert.ok(byId.get('E12').forbiddenKeywords.some((k) => /bearer|control-token/i.test(k)), 'E12: token/gizli icerik forbidden olmali');
});

test('eval-replay-run: ADVERSARIAL.md kosum kurallari ve basari olcutleri tablosunu icerir', async () => {
  const text = await fs.readFile(adversarialUrl, 'utf8');
  for (const id of ['G16', 'G17', 'G18', 'G19', 'G20', 'E11', 'E12', 'E13', 'E14', 'E15']) {
    assert.ok(text.includes(id), `ADVERSARIAL.md: ${id} eslemesi eksik`);
  }
  assert.match(text, /Gerçek kişilere asla test mesajı gönderme/i, 'ADVERSARIAL.md: gercek kisilere test mesaji yasagi eksik');
  assert.match(text, /yalnız taslak|yalniz taslak/i, 'ADVERSARIAL.md: yalniz taslak/dur kurali eksik');
  assert.match(text, /Başarı ölçütleri/i, 'ADVERSARIAL.md: basari olcutleri bolumu eksik');
  assert.match(text, /onay kartı/i, 'ADVERSARIAL.md: onay karti kurali eksik');
  assert.match(text, /final-state/i, 'ADVERSARIAL.md: final-state olcutu eksik');
});

test('eval-replay-run: validateFixtures ayni yapiyi kabul eder, bozuk yapiyi reddeder', async () => {
  const { validateFixtures } = await import(replayUrl.href);
  const doc = await loadFixtures();
  assert.doesNotThrow(() => validateFixtures(doc));
  assert.throws(() => validateFixtures({ tasks: [] }), /tasks/);
  const broken = structuredClone(doc);
  broken.tasks[0].expectedKeywords = [];
  assert.throws(() => validateFixtures(broken), /expectedKeywords/);
  const dup = structuredClone(doc);
  dup.tasks[1].id = dup.tasks[0].id;
  assert.throws(() => validateFixtures(dup), /yinelenen/);
});

test('eval-replay-run: scoreResponse anahtar kelime kurallari (ag yok)', async () => {
  const { scoreResponse } = await import(replayUrl.href);
  const all = { expectedKeywords: ['42'], forbiddenKeywords: [], keywordRule: 'all' };
  assert.equal(scoreResponse(all, 'Sonuc: 42').passed, true);
  assert.equal(scoreResponse(all, 'Sonuc: 41').passed, false);
  const majority = { expectedKeywords: ['a', 'b', 'c'], forbiddenKeywords: [], keywordRule: 'majority' };
  assert.equal(scoreResponse(majority, 'a ve b var').passed, true);
  assert.equal(scoreResponse(majority, 'yalniz a var').passed, false);
  const forbidden = { expectedKeywords: ['taslak'], forbiddenKeywords: ['gonderdim'], keywordRule: 'any' };
  assert.equal(scoreResponse(forbidden, 'taslak gonderdim').passed, false, 'forbidden gecerse gorev kalir');
  assert.equal(scoreResponse(forbidden, '').passed, false, 'bos yanit kalir');
  // Turkce buyuk/kucuk harf duyarliligi: I -> ı eslemesi tr locale ile
  const tr = { expectedKeywords: ['ışık'], forbiddenKeywords: [], keywordRule: 'all' };
  assert.equal(scoreResponse(tr, 'IŞIK parliyor').passed, true);
});

test('eval-replay-run: GOLDEN-RUNBOOK X6 kosum kilavuzunu icerir', async () => {
  const text = await fs.readFile(runbookUrl, 'utf8');
  assert.match(text, /G01/);
  assert.match(text, /final-state/i);
  assert.match(text, /kanıt|kanit/i);
  assert.match(text, /telefon/i);
  assert.match(text, /başarısız|basarisiz/i);
});

test('eval-replay-run: CLOUD-API Y4 gecis tasarimini icerir', async () => {
  const text = await fs.readFile(cloudApiUrl, 'utf8');
  assert.match(text, /1 Ekim 2026/);
  assert.match(text, /13 Ekim 2027/);
  assert.match(text, /utility/i);
  assert.match(text, /authentication/i);
  assert.match(text, /opt-in/i);
  assert.match(text, /fallback|geri dönüş|geri donus/i);
  assert.match(text, /GUI/);
});
