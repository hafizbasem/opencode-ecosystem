import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

// Z5: golden replay yapisal denetimi. Bu test GUI surmez; docs/GOLDEN-TASKS.md
// ve docs/EVALS.md dosyalarini okur. golden.test.mjs'in ustune cikar:
// her gorevde onkosul + final-state alani, benzersiz ID ve onkosul zinciri.

const goldenUrl = new URL('../../docs/GOLDEN-TASKS.md', import.meta.url);
const evalsUrl = new URL('../../docs/EVALS.md', import.meta.url);

async function loadGolden() {
  return fs.readFile(goldenUrl, 'utf8');
}

function splitTasks(text) {
  const heading = /^##\s+(G\d{2})\b[^\n]*/gm;
  const matches = [...text.matchAll(heading)];
  return matches.map((m, i) => ({
    id: m[1],
    block: text.slice(m.index, i + 1 < matches.length ? matches[i + 1].index : text.length)
  }));
}

function field(task, label) {
  const m = task.block.match(new RegExp(`\\*\\*${label}:\\*\\*\\s*([^\\n]*)`));
  return m ? m[1].trim() : '';
}

test('eval-replay: en az 15 gorev ve benzersiz ID', async () => {
  const tasks = splitTasks(await loadGolden());
  assert.ok(tasks.length >= 15, `en az 15 golden gorev bekleniyor, bulunan: ${tasks.length}`);
  const ids = tasks.map((t) => t.id);
  assert.equal(new Set(ids).size, ids.length, `golden gorev IDleri benzersiz olmali: ${ids.join(',')}`);
});

test('eval-replay: her gorevde onkosul alani dolu', async () => {
  const tasks = splitTasks(await loadGolden());
  assert.ok(tasks.length >= 15);
  for (const task of tasks) {
    const pre = field(task, 'Önkoşul');
    assert.ok(pre.length > 0, `${task.id}: onkosul alani eksik veya bos`);
  }
});

test('eval-replay: her gorevde final-state kabul olcutu dolu', async () => {
  const tasks = splitTasks(await loadGolden());
  assert.ok(tasks.length >= 15);
  for (const task of tasks) {
    assert.match(task.block, /\*\*Kabul ölçütü \(final-state\):\*\*\s*\S+/, `${task.id}: final-state kabul olcutu eksik veya bos`);
    assert.ok(field(task, 'Görev').length > 0, `${task.id}: Gorev alani eksik veya bos`);
  }
});

test('eval-replay: onkosuldeki gorev referanslari mevcut ve daha onceki goreve isaret eder', async () => {
  const tasks = splitTasks(await loadGolden());
  assert.ok(tasks.length >= 15);
  const ids = tasks.map((t) => t.id);
  tasks.forEach((task, i) => {
    const pre = field(task, 'Önkoşul');
    const refs = [...pre.matchAll(/\b(G\d{2})\b/g)].map((m) => m[1]);
    for (const ref of refs) {
      assert.ok(ids.includes(ref), `${task.id}: onkosulde olmayan goreve referans var: ${ref}`);
      assert.ok(ids.indexOf(ref) < i, `${task.id}: onkosul referansi kendine veya sonraki goreve isaret edemez: ${ref}`);
    }
  });
});

test('eval-replay: EVALS belgesi replay, grader ve KPI kavramlarini icerir', async () => {
  const text = await fs.readFile(evalsUrl, 'utf8');
  assert.match(text, /golden replay/i);
  assert.match(text, /final-state/i);
  assert.match(text, /grader/i);
  assert.match(text, /MTTR/);
  assert.match(text, /fallback/i);
  assert.match(text, /setup/i);
});
