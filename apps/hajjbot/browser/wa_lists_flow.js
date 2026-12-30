// HajjBot v3.5 — WhatsApp Listeleri (Lists) Guvenilir Picker & Edit Otomasyonu (Round 5 Madde 4)
// Cozulen canli sorunlar (Arapca 1/73, ID-MS 1/18, Turkce Islami 2/14):
//   1) Multi-select dialog'unun coklu secimde kapanip tum ilerlemeyi kaybetmesini onlemek icin
//      PARCALI KAYIT (CHUNK_SIZE=5): her 5 uye isaretlenince Kaydet/Done ile checkpoint alinir!
//   2) Edit List ekranina ulasmak icin 3 kademeli kesif:
//      (a) Filtre cubugundaki liste hapina sag-tik (contextmenu) -> 'Edit list' / 'Listeyi düzenle'
//      (b) Liste seciliyken ust menuden '⋮' -> 'Edit list' / 'Manage list' / 'Listeyi düzenle'
//      (c) Filtre cubugundaki '+' / 'Manage lists' kalemi -> hedef liste -> 'Add people or groups'
//   3) Unicode / Arapca hareke / Turkce I-i / emoji / noktalama bagimsiz kesin + yumusak ad eslestirme
//   4) Kalici WA sekme kurali (%100): SIFIR browse.navigate, SIFIR yenileme, fail-fast tab_lease('liste') + finally release!

const CHUNK_SIZE = 5;

function foldUnicodeName(s) {
  return String(s || "")
    .normalize("NFKC")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "") // Arapca hareke & tatwil
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, " ") // emoji
    .replace(/\u0130/g, "i").replace(/I/g, "i").replace(/\u0131/g, "i")
    .toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^\p{L}\p{N}\s]+/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function namesMatch(candidateTitle, targetName) {
  const c = foldUnicodeName(candidateTitle);
  const t = foldUnicodeName(targetName);
  if (!c || !t) return false;
  if (c === t) return true;
  // Uzun Arapca/Endonezce basliklarda WA 35+ karakteri '...' ile kesebilir -> guvenli onek eslesmesi
  if (t.length >= 16 && c.length >= 14 && (t.indexOf(c) === 0 || c.indexOf(t) === 0)) return true;
  return false;
}

function chunkMembers(members, size) {
  const n = Math.max(1, Number(size || CHUNK_SIZE));
  const out = [];
  for (let i = 0; i < (members || []).length; i += n) {
    out.push(members.slice(i, i + n));
  }
  return out;
}

function buildFindFilterPillExpr(listName) {
  const want = foldUnicodeName(listName);
  return "(() => {" +
    "const fold=function(s){return String(s||'').normalize('NFKC').replace(/[\\u064B-\\u065F\\u0670\\u0640]/g,'').replace(/[\\u{1F300}-\\u{1FAFF}\\u{2600}-\\u{27BF}\\uFE0F]/gu,' ').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[^\\p{L}\\p{N}\\s]+/gu,' ').replace(/\\s+/g,' ').trim();};" +
    "const want=" + JSON.stringify(want) + ";" +
    "const btns=[...document.querySelectorAll('#side button, #side [role=tab], #side [role=button]')];" +
    "for(const b of btns){" +
    "  const r=b.getBoundingClientRect(); if(r.width<18||r.height<16||r.top>260) continue;" +
    "  const lbl=fold(b.getAttribute('aria-label')||b.innerText||'');" +
    "  if(lbl===want || (want.length>=4 && lbl.indexOf(want)===0)){" +
    "    return JSON.stringify({found:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),text:(b.innerText||b.getAttribute('aria-label')||'').trim()});" +
    "  }" +
    "}" +
    "return JSON.stringify({found:false});" +
    "})()";
}

function buildOpenEditMenuExpr() {
  // O2 (4-kademeli Edit List kesfi): sag-tik menusu -> ust menu -> sol Listeler/Lists cekmecesi -> '+' Yonet
  return "(() => {" +
    "const wants=['edit list','listeyi duzenle','listeyi düzenle','add people or groups','kişi veya grup ekle','kisi veya grup ekle','manage list','listeyi yonet','listeyi yönet','lists','listeler','new list','yeni liste'];" +
    "const els=[...document.querySelectorAll('[role=menuitem], button, [role=button], [data-testid*=\"list\"]')];" +
    "for(const e of els){" +
    "  const r=e.getBoundingClientRect(); if(r.width<10||r.height<10) continue;" +
    "  const t=((e.getAttribute('aria-label')||e.innerText||'').replace(/\\s+/g,' ').trim()).toLowerCase();" +
    "  if(wants.some(function(w){return t===w || t.indexOf(w)>=0;})){" +
    "    return JSON.stringify({found:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),label:t});" +
    "  }" +
    "}" +
    "return JSON.stringify({found:false});" +
    "})()";
}

function buildPickerSearchAndSelectExpr(targetName) {
  const shortQuery = String(targetName || "").replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, "").trim().slice(0, 32);
  const wantFold = foldUnicodeName(targetName);
  return "(() => {" +
    "const fold=function(s){return String(s||'').normalize('NFKC').replace(/[\\u064B-\\u065F\\u0670\\u0640]/g,'').replace(/[\\u{1F300}-\\u{1FAFF}\\u{2600}-\\u{27BF}\\uFE0F]/gu,' ').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[^\\p{L}\\p{N}\\s]+/gu,' ').replace(/\\s+/g,' ').trim();};" +
    "const want=" + JSON.stringify(wantFold) + ";" +
    "const dlg=document.querySelector('[role=dialog]') || document.querySelector('[data-animate-modal-popup=\"true\"]') || document.body;" +
    "const cells=[...dlg.querySelectorAll('[data-testid=\"cell-frame-container\"], [role=listitem], [role=row]')].filter(function(e){return !e.closest('#pane-side') && e.getBoundingClientRect().height>20;});" +
    "for(const c of cells){" +
    "  const te=c.querySelector('span[title]')||c.querySelector('[data-testid=\"cell-frame-title\"]')||c;" +
    "  const raw=(te.getAttribute&&te.getAttribute('title'))||te.innerText||'';" +
    "  const cf=fold(raw);" +
    "  const ok=(cf===want)||(want.length>=16&&cf.length>=14&&(want.indexOf(cf)===0||cf.indexOf(want)===0));" +
    "  if(!ok) continue;" +
    "  const chk=c.querySelector('input[type=checkbox],[role=checkbox]');" +
    "  const already=!!(chk && (chk.checked || chk.getAttribute('aria-checked')==='true'));" +
    "  const r=c.getBoundingClientRect();" +
    "  return JSON.stringify({found:true,already_checked:already,x:Math.round(r.left+Math.min(r.width*0.4,140)),y:Math.round(r.top+r.height/2),matched_title:raw.slice(0,80),query:" + JSON.stringify(shortQuery) + "});" +
    "}" +
    "return JSON.stringify({found:false,visible_cells:cells.length,query:" + JSON.stringify(shortQuery) + "});" +
    "})()";
}

function buildSaveListButtonExpr() {
  return "(() => {" +
    "const wants=['save','done','confirm','kaydet','bitti','tamam','update list','listeyi guncelle','listeyi güncelle','checkmark'];" +
    "const dlg=document.querySelector('[role=dialog]') || document.querySelector('[data-animate-modal-popup=\"true\"]') || document;" +
    "const btns=[...dlg.querySelectorAll('button,[role=button]')];" +
    "for(const b of btns){" +
    "  const r=b.getBoundingClientRect(); if(r.width<16||r.height<16) continue;" +
    "  const lbl=((b.getAttribute('aria-label')||b.innerText||b.getAttribute('data-testid')||'').replace(/\\s+/g,' ').trim()).toLowerCase();" +
    "  if(wants.some(function(w){return lbl===w || lbl.indexOf(w)>=0;})){" +
    "    return JSON.stringify({found:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),label:lbl});" +
    "  }" +
    "}" +
    "return JSON.stringify({found:false});" +
    "})()";
}

// Fail-fast tab_lease('liste') ile parcali checkpoint + kalici devam + join(100) yield uyumlu uye ekleme orkestratoru (O2 + K4)
async function syncListMembersChunked(ctx, listName, memberNames, opts) {
  const o = opts || {};
  const chunkSz = Math.max(1, Number(o.chunkSize || CHUNK_SIZE));
  let prevDone = new Set();
  if (typeof ctx.loadProgress === "function") {
    try {
      const p = await ctx.loadProgress(listName);
      if (p && Array.isArray(p.done)) p.done.forEach(function (x) { prevDone.add(foldUnicodeName(x)); });
    } catch (e) {}
  }
  const allMembers = memberNames || [];
  const pendingMembers = allMembers.filter(function (m) { return !prevDone.has(foldUnicodeName(m)); });
  const summary = {
    ok: true,
    list: listName,
    requested: allMembers.length,
    resumed_skipped: allMembers.length - pendingMembers.length,
    added: [],
    already_present: [],
    missing: [],
    chunks_saved: 0,
    yielded_for_higher_priority: false,
    errors: [],
  };

  // 1) Fail-fast tab_lease('liste') al
  const acq = await ctx.acquireLease("liste", 150, "wa_lists_sync:" + listName);
  if (!acq || acq.acquired !== true || !acq.token) {
    return { ok: false, reason: "tab_lease_busy:" + String((acq && (acq.reason || acq.holder)) || "denied"), summary: summary };
  }
  const tok = acq.token;
  try {
    const chunks = chunkMembers(pendingMembers, chunkSz);
    for (let ci = 0; ci < chunks.length; ci++) {
      const ch = chunks[ci];
      if (ci > 0 && typeof ctx.heartbeatLease === "function") {
        const hb = await ctx.heartbeatLease("liste", tok, 150);
        if (hb && hb.should_yield) {
          summary.yielded_for_higher_priority = true;
          summary.yield_to = hb.yield_to || "join";
          break;
        }
      }
      // Liste duzenleme ekranini ac (pill contextmenu -> Edit list -> 4-kademeli fallback)
      const pill = JSON.parse((await ctx.evalExpr(buildFindFilterPillExpr(listName))) || "{}");
      if (!pill.found) {
        summary.errors.push({ chunk: ci, reason: "list_pill_not_found" });
        summary.ok = false;
        break;
      }
      await ctx.openListEditor(pill);
      const editBtn = JSON.parse((await ctx.evalExpr(buildOpenEditMenuExpr())) || "{}");
      if (editBtn.found) {
        await ctx.clickAt(editBtn.x, editBtn.y);
      }

      let chunkSelected = 0;
      const chunkCompleted = [];
      for (const member of ch) {
        const q = String(member || "").replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, "").trim().slice(0, 32);
        await ctx.typePickerSearch(q);
        const hit = JSON.parse((await ctx.evalExpr(buildPickerSearchAndSelectExpr(member))) || "{}");
        if (!hit.found) {
          summary.missing.push(member);
          continue;
        }
        if (hit.already_checked) {
          summary.already_present.push(member);
          chunkCompleted.push(member);
          continue;
        }
        await ctx.clickAt(hit.x, hit.y);
        summary.added.push(member);
        chunkCompleted.push(member);
        chunkSelected++;
      }

      // Checkpoint kaydet: 5 uyelik dilim sonunda aninda Kaydet'e bas (dialog kapanirsa kayip = 0!)
      if (chunkSelected > 0) {
        const sv = JSON.parse((await ctx.evalExpr(buildSaveListButtonExpr())) || "{}");
        if (sv.found) {
          await ctx.clickAt(sv.x, sv.y);
          summary.chunks_saved++;
        } else {
          summary.errors.push({ chunk: ci, reason: "save_button_not_found" });
        }
      }
      if (typeof ctx.saveProgress === "function" && chunkCompleted.length > 0) {
        chunkCompleted.forEach(function (x) { prevDone.add(foldUnicodeName(x)); });
        try { await ctx.saveProgress(listName, { list: listName, done: [...prevDone], updated_at: new Date().toISOString() }); } catch (e) {}
      }
    }
    return { ok: summary.ok, summary: summary };
  } finally {
    try { await ctx.releaseLease("liste", tok); } catch (e) {}
  }
}

// Round 5 EK Bulgu (b): Acik grup bilgi panelinden veya sohbet DOM'undan kesin 22-karakter WA davet kodunu cikar (0 browse.navigate)
function extractInviteCodesFromText(txt) {
  const re = /(?:https?:\/\/)?chat\.whatsapp\.com\/(?:invite\/)?([A-Za-z0-9]{20,24})/gi;
  const out = [];
  const seen = new Set();
  let m;
  const s = String(txt || "");
  while ((m = re.exec(s)) !== null) {
    const c = m[1];
    if (c && !seen.has(c)) { seen.add(c); out.push(c); }
  }
  return out;
}

function buildExtractGroupInviteCodeExpr() {
  return "(() => {" +
    "const re=/(?:https?:\\/\\/)?chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{20,24})/gi;" +
    "const seen=new Set(); const codes=[];" +
    "const scan=function(s){ let m; const tx=String(s||''); while((m=re.exec(tx))!==null){ if(m[1]&&!seen.has(m[1])){ seen.add(m[1]); codes.push(m[1]); } } };" +
    "const hdr=document.querySelector('#main header [title], #main header span[dir=\"auto\"]');" +
    "const headerName=hdr?((hdr.getAttribute('title')||hdr.textContent||'').trim()):'';" +
    "const drawer=document.querySelector('[data-testid=\"chat-info-drawer\"]') || document.querySelector('aside') || document.querySelector('[role=dialog]');" +
    "if(drawer){ scan(drawer.innerText||''); [...drawer.querySelectorAll('a[href]')].forEach(a=>scan(a.getAttribute('href')||'')); }" +
    "const main=document.querySelector('#main');" +
    "if(main){ [...main.querySelectorAll('a[href*=\"chat.whatsapp.com\"]')].slice(-12).forEach(a=>scan(a.getAttribute('href')||a.textContent||'')); }" +
    "return JSON.stringify({header:headerName, invite_code:codes[0]||null, invite_codes:codes, invite_url:codes[0]?('https://chat.whatsapp.com/'+codes[0]):null});" +
    "})()";
}

// Round 10 O2: OpenCode Browse 0.5.1 `snapshot` ciktisindan koordinatsiz, kesin [ref=eXX] Edit-List adim plani cikarir
function parseSnapshotEditRefs(snapshotText, listName) {
  const lines = String(snapshotText || "").split(/\r?\n/);
  const wantFold = foldUnicodeName(listName || "");
  const out = {
    list_name: listName || "",
    list_pill_ref: null,
    edit_action_ref: null,
    search_box_ref: null,
    save_button_ref: null,
    checkbox_refs: [],
  };
  const refRe = /\[ref=(e\d+)\]/i;
  for (const raw of lines) {
    const m = raw.match(refRe);
    if (!m) continue;
    const ref = m[1];
    const low = raw.toLowerCase();
    const folded = foldUnicodeName(raw);
    if (!out.list_pill_ref && wantFold && (low.indexOf("tab") >= 0 || low.indexOf("button") >= 0) && folded.indexOf(wantFold) >= 0) {
      out.list_pill_ref = ref;
    }
    if (!out.edit_action_ref && /(?:edit list|listeyi d[uü]zenle|add people or groups|ki[sş]i veya grup ekle|manage list)/i.test(raw)) {
      out.edit_action_ref = ref;
    }
    if (!out.search_box_ref && /(?:searchbox|textbox)/i.test(low) && /(?:search|ara|type name|grup|kisi|kişi|contact)/i.test(raw)) {
      out.search_box_ref = ref;
    }
    if (!out.save_button_ref && /(?:button)/i.test(low) && /(?:save|done|kaydet|bitti|tamam|confirm|update list)/i.test(raw)) {
      out.save_button_ref = ref;
    }
    if (/(?:checkbox|option|listitem)/i.test(low)) {
      out.checkbox_refs.push({ ref: ref, line: raw.trim().slice(0, 120) });
    }
  }
  out.ready_for_ref_click = Boolean(out.list_pill_ref || out.edit_action_ref || out.save_button_ref);
  return out;
}

function computeListGap(targetMembers, alreadyAssigned) {
  const assignedSet = new Set((alreadyAssigned || []).map(foldUnicodeName).filter(Boolean));
  const remaining = [];
  const present = [];
  for (const m of (targetMembers || [])) {
    const f = foldUnicodeName(m);
    if (!f) continue;
    if (assignedSet.has(f)) present.push(m);
    else remaining.push(m);
  }
  return {
    total_target: (targetMembers || []).length,
    already_assigned: present.length,
    remaining_count: remaining.length,
    completion_pct: (targetMembers || []).length ? Math.round((1000 * present.length) / targetMembers.length) / 10 : 100,
    remaining_chunks: chunkMembers(remaining, CHUNK_SIZE),
    remaining: remaining,
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    CHUNK_SIZE,
    foldUnicodeName,
    namesMatch,
    chunkMembers,
    extractInviteCodesFromText,
    buildExtractGroupInviteCodeExpr,
    buildFindFilterPillExpr,
    buildOpenEditMenuExpr,
    buildPickerSearchAndSelectExpr,
    buildSaveListButtonExpr,
    syncListMembersChunked,
    parseSnapshotEditRefs,
    computeListGap,
  };
}
