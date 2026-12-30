// HajjBot Round 10 O3 — WA Grup & Liste Akislari Regresyon Test Harness'i (Node.js)
// Canli WhatsApp oturumuna dokunmadan (<200ms) tum kritik hata siniflarini (QR, benign/kritik dialog,
// yabanci taslak, sekme donmasi/wake, parcali liste kaydi + snapshot-ref, Browse 0.5.1 named wa-join,
// sifir navigate degismezi) dogrular.
// Calistirma: node browser/wa_flow_harness.js

const assert = require("assert");
const fs = require("fs");
const path = require("path");

const tabWake = require("./tab_wake.js");
const waLists = require("./wa_lists_flow.js");
const b05 = require("./browse_v05_helpers.js");

async function runHarness() {
  const results = [];
  async function check(name, fn) {
    const t0 = Date.now();
    try {
      await fn();
      results.push({ name, ok: true, ms: Date.now() - t0 });
    } catch (e) {
      results.push({ name, ok: false, ms: Date.now() - t0, error: String(e && e.message ? e.message : e) });
    }
  }

  // 1) QR duvarinda reload/navigate yapmadan qr_required donmesi
  await check("01_qr_wall_fail_closed_no_reload", async () => {
    let calls = 0;
    const res = await tabWake.ensureWaTabAwake({
      evalExpr: async () => {
        calls++;
        return JSON.stringify({ ok: true, pane: false, load: false, qr: true, vis: "visible", ms: 4 });
      },
    }, { pingTimeoutMs: 500, wakeTimeoutMs: 500 });
    assert.strictEqual(res.ok, false);
    assert.strictEqual(res.qr, true);
    assert.strictEqual(res.reason, "qr_required");
    assert.strictEqual(calls, 1);
  });

  // 2) Donuk/uykuda WA sekmesinin focus+mikro-scroll darbesiyle uyanmasi (K4)
  await check("02_tab_freeze_wake_pulse_recovery", async () => {
    let step = 0;
    const res = await tabWake.ensureWaTabAwake({
      evalExpr: async () => {
        step++;
        if (step === 1) {
          // Ilk ping zaman asimina ugrar
          await new Promise((r) => setTimeout(r, 700));
          return "{}";
        }
        if (step === 2) return JSON.stringify({ woke: true, pane: true, nudged: true });
        return JSON.stringify({ ok: true, pane: true, load: false, qr: false, vis: "visible", ms: 3 });
      },
    }, { pingTimeoutMs: 120, wakeTimeoutMs: 800 });
    assert.strictEqual(res.ok, true);
    assert.strictEqual(res.woke_via, "focus_microscroll_pulse");
    assert.strictEqual(res.pane, true);
  });

  // 3) WA Listeleri parcali kayit (CHUNK_SIZE=5) + resume + join(100) yield sozlesmesi (O2)
  await check("03_wa_lists_chunked_checkpoint_and_yield", async () => {
    let savedProgress = null;
    let leaseReleased = false;
    const members = ["Grup 1", "Grup 2", "Grup 3", "Grup 4", "Grup 5", "Grup 6", "Grup 7"];
    const r = await waLists.syncListMembersChunked({
      acquireLease: async () => ({ acquired: true, token: "tok_test_1" }),
      heartbeatLease: async () => ({ ok: true, should_yield: true, yield_to: "join" }),
      releaseLease: async () => { leaseReleased = true; },
      loadProgress: async () => ({ done: ["Grup 1"] }),
      saveProgress: async (_ln, data) => { savedProgress = data; },
      openListEditor: async () => {},
      typePickerSearch: async () => {},
      clickAt: async () => {},
      evalExpr: async (expr) => {
        if (expr.indexOf("want=") >= 0 && expr.indexOf("already_checked") >= 0) {
          return JSON.stringify({ found: true, already_checked: false, x: 100, y: 120 });
        }
        if (expr.indexOf("checkmark") >= 0) {
          return JSON.stringify({ found: true, x: 200, y: 300, label: "save" });
        }
        return JSON.stringify({ found: true, x: 50, y: 60, text: "Arapça" });
      },
    }, "Arapça", members, { chunkSize: 5 });
    assert.strictEqual(r.ok, true);
    assert.strictEqual(r.summary.resumed_skipped, 1);
    assert.strictEqual(r.summary.chunks_saved, 1);
    assert.strictEqual(r.summary.yielded_for_higher_priority, true);
    assert.strictEqual(leaseReleased, true);
    assert.ok(savedProgress && savedProgress.done.length >= 6);
  });

  // 4) Snapshot-Ref Edit List parser + eksik uyeler gap hesabi (O2)
  await check("04_snapshot_ref_edit_parser_and_gap", async () => {
    const snap = [
      '- tab "Arapça" [ref=e12]',
      '- menuitem "Edit list" [ref=e24]',
      '- searchbox "Search contacts or groups" [ref=e31]',
      '- checkbox "Hac Grubu 1" [ref=e41]',
      '- button "Save" [ref=e55]',
    ].join("\n");
    const refs = waLists.parseSnapshotEditRefs(snap, "Arapça");
    assert.strictEqual(refs.list_pill_ref, "e12");
    assert.strictEqual(refs.edit_action_ref, "e24");
    assert.strictEqual(refs.search_box_ref, "e31");
    assert.strictEqual(refs.save_button_ref, "e55");
    assert.strictEqual(refs.ready_for_ref_click, true);
    const gap = waLists.computeListGap(["Grup A", "Grup B", "Grup C"], ["grup a"]);
    assert.strictEqual(gap.remaining_count, 2);
    assert.strictEqual(gap.already_assigned, 1);
  });

  // 5) Browse 0.5.1 named wa-join cozumleme & compact snapshot (Round 8-10)
  await check("05_browse_v05_named_wa_join_and_compact", async () => {
    const picked = b05.resolveWaJoinTab([
      { tab: 101, url: "https://web.whatsapp.com/", id: "other" },
      { tab: 202, url: "https://web.whatsapp.com/", id: "wa-join", keepOpen: true, keepVisible: true },
    ]);
    assert.strictEqual(picked.found, true);
    assert.strictEqual(picked.tab, 202);
    assert.strictEqual(picked.named_id, "wa-join");
    const snapArgs = b05.buildCompactSnapshotArgs(202, { within: "#pane-side", maxItems: 30, delta: true });
    assert.strictEqual(snapArgs.tab, 202);
    assert.strictEqual(snapArgs.delta, true);
  });

  // 6) Kopru kodunda Persist-Before-Mark-Seen, bounded eval ve 0 navigate degismezi (K4/K6)
  await check("06_bridge_persist_before_seen_and_zero_navigate", async () => {
    const root = path.resolve(__dirname, "..");
    const files = [
      path.join(root, "scripts", "comptia_bridge_code.js"),
      path.join(root, "browser", "join_flow.js"),
      path.join(root, "browser", "create_groups_flow.js"),
      path.join(root, "browser", "wa_lists_flow.js"),
      path.join(root, "browser", "tab_wake.js"),
      path.join(root, "browser", "browse_v05_helpers.js"),
    ];
    const forbidden = "tools." + "browse." + "navigate";
    for (const fp of files) {
      const txt = fs.readFileSync(fp, "utf8");
      assert.strictEqual(txt.indexOf(forbidden), -1, "Yasak navigate bulundu: " + fp);
    }
    const bridgeTxt = fs.readFileSync(path.join(root, "scripts", "comptia_bridge_code.js"), "utf8");
    assert.ok(bridgeTxt.indexOf("eval_timeout_") >= 0, "Bounded eval timeout eksik");
    assert.ok(bridgeTxt.indexOf("inbox_persist_failed_kept_unseen") >= 0, "Persist-Before-Mark-Seen eksik");
    assert.ok(bridgeTxt.indexOf("last_inbox_poll_at") >= 0, "Bos outbox inbox tarama korumasi eksik");
  });

  // 7) Davet kodu cikarma kesinligi (O4)
  await check("07_invite_code_extraction_precision", async () => {
    const codes = waLists.extractInviteCodesFromText(
      "Katil: https://chat.whatsapp.com/AbCdEfGhIjKlMnOpQrStUv ve chat.whatsapp.com/invite/ZyXwVuTsRqPoNmLkJiHgFe"
    );
    assert.deepStrictEqual(codes, ["AbCdEfGhIjKlMnOpQrStUv", "ZyXwVuTsRqPoNmLkJiHgFe"]);
  });

  // 8-12) Round-20 wa_fast_ops.js v2 (D3/D4/D5/D6) gercek Node.js DOM/siniflandirma testleri
  const waFast = require(path.join(__dirname, "wa_fast_ops.js"));

  await check("08_r20_wa_fast_ops_selectors_and_page_state", async () => {
    assert.strictEqual(waFast.version, "2.31.0");
    assert.ok(waFast.WA_SELECTORS && waFast.WA_SELECTORS.paneSide === "#pane-side");
    const stReady = waFast.classifyWaPageState({ body: { innerText: "Chats" }, querySelector: (s) => (s === "#pane-side" ? {} : null) });
    assert.strictEqual(stReady.state, "ready_pane");
    assert.strictEqual(stReady.ready, true);
    const stQr = waFast.classifyWaPageState({ body: { innerText: "Link with phone number" }, querySelector: () => null });
    assert.strictEqual(stQr.state, "qr_wall");
    assert.strictEqual(stQr.safe_to_act, false);
    const stUseHere = waFast.classifyWaPageState({ body: { innerText: "WhatsApp is open in another window. Use here" }, querySelector: () => null });
    assert.strictEqual(stUseHere.state, "use_here_conflict");
  });

  await check("09_r20_invite_modal_tr_en_ar_6way_classifier", async () => {
    assert.strictEqual(waFast.classifyInviteModal("Gruba katıl - Umre 2027").kind, "join_chat");
    assert.strictEqual(waFast.classifyInviteModal("Request to join group").kind, "request_to_join");
    assert.strictEqual(waFast.classifyInviteModal("Katılma isteği gönder").kind, "request_to_join");
    assert.strictEqual(waFast.classifyInviteModal("Join community - Hac Topluluk").kind, "community_skip");
    assert.strictEqual(waFast.classifyInviteModal("This invite link was reset").kind, "expired_reset");
    assert.strictEqual(waFast.classifyInviteModal("Zaten bu grubun üyesisiniz").kind, "already_member");
    assert.strictEqual(waFast.classifyInviteModal("Group is full").kind, "full_group");
  });

  await check("10_r20_extract_invites_context_and_shared_links_dedupe", async () => {
    const sample = "Umre 2027: https://chat.whatsapp.com/FreshCode111111111111\nMekke: chat.whatsapp.com%2FKnownCode222222222222";
    const ctx = waFast.extractInvitesAndContext(sample);
    assert.strictEqual(ctx.length, 2);
    assert.strictEqual(ctx[0].code, "FreshCode111111111111");
    assert.ok(ctx[0].context.includes("Umre 2027"));
    const sc = waFast.scanChatSharedLinks(["KnownCode222222222222"], sample);
    assert.strictEqual(sc.fresh_count, 1);
    assert.strictEqual(sc.known_count, 1);
    assert.strictEqual(sc.fresh[0].code, "FreshCode111111111111");
  });

  await check("11_r20_react_input_beforeinput_input_chain", async () => {
    const fired = [];
    const fakeEl = {
      tagName: "DIV",
      textContent: "",
      focus: () => fired.push("focus"),
      querySelector: () => null,
      dispatchEvent: (ev) => { fired.push(ev.type); return true; },
    };
    global.document = { execCommand: () => false };
    const ok = waFast.setReactInput(fakeEl, "LINK");
    assert.strictEqual(ok, true);
    assert.strictEqual(fakeEl.textContent, "LINK");
    assert.ok(fired.includes("beforeinput"));
    assert.ok(fired.includes("input"));
  });

  await check("12_r20_simulate_full_click_4event_chain", async () => {
    const events = [];
    const fakeBtn = {
      getBoundingClientRect: () => ({ left: 10, top: 20, width: 100, height: 30 }),
      dispatchEvent: (ev) => { events.push(ev.type); return true; },
    };
    const ok = waFast.simulateFullClick(fakeBtn);
    assert.strictEqual(ok, true);
    assert.deepStrictEqual(events, ["mouseover", "mousedown", "mouseup", "click"]);
  });

  // 13) Round-21 E1: OpenCode Code-Mode QuickJS sandbox (setTimeout/clearTimeout undefined) guvenlik testi
  await check("13_r21_quickjs_no_settimeout_sandbox_safety", async () => {
    const root = path.resolve(__dirname, "..");
    for (const rel of ["scripts/comptia_bridge_code.js", "browser/wa_channel_bridge.js", "browser/join_flow.js", "browser/tab_wake.js", "browser/wa_fast_ops.js"]) {
      const txt = fs.readFileSync(path.join(root, rel), "utf8");
      assert.ok(txt.includes('typeof setTimeout === "function"'), "setTimeout guard eksik: " + rel);
      assert.ok(txt.includes('typeof clearTimeout === "function"'), "clearTimeout guard eksik: " + rel);
    }
    const origSet = global.setTimeout;
    const origClear = global.clearTimeout;
    try {
      global.setTimeout = undefined;
      global.clearTimeout = undefined;
      const r = await tabWake.evalWithTimeout(async () => "OK_NO_TIMER", "1+1", 3000);
      assert.strictEqual(r.ok, true);
      assert.strictEqual(r.value, "OK_NO_TIMER");
    } finally {
      global.setTimeout = origSet;
      global.clearTimeout = origClear;
    }
  });

  // 14) v3.0 Sub-Plan 3: wa_links_snowball.js invite extraction (excludes self-invite wa-group-info*)
  await check("14_v3_wa_links_snowball_extractor", async () => {
    const snow = require("./wa_links_snowball.js");
    const codes = snow.extractCodesFromText(
      "Yeni Umre grubu https://chat.whatsapp.com/AbCdEf1234567890GhIjKl ve yedek https://chat.whatsapp.com/invite/XyZ9876543210AbCdEfGhI dupe https://chat.whatsapp.com/AbCdEf1234567890GhIjKl"
    );
    assert.deepStrictEqual(codes, ["AbCdEf1234567890GhIjKl", "XyZ9876543210AbCdEfGhI"]);
  });

  // 15) v3.0 Sub-Plan 3: Canonical browser/wa_channel_bridge.js exists and bans new WA tabs
  await check("15_v3_canonical_wa_channel_bridge_contract", async () => {
    const root = path.resolve(__dirname, "..");
    const txt = fs.readFileSync(path.join(root, "browser/wa_channel_bridge.js"), "utf8");
    assert.ok(txt.includes("APEX-FLEET v3.0"), "v3.0 canonical header eksik");
    assert.ok(!txt.includes("browse.navigate("), "wa_channel_bridge.js icinde browse.navigate yasak!");
  });

  // 16) v3.0 Sub-Plan 4: OpenCode hajjbot-native plugin blocks new WA tabs & 429 websearch
  await check("16_v3_opencode_hajjbot_native_plugin_guards", async () => {
    const root = path.resolve(__dirname, "..");
    const pluginPath = "file:///" + path.join(root, ".opencode/plugins/hajjbot-native/index.mjs").replace(/\\/g, "/");
    const mod = await import(pluginPath);
    const hooks = mod.createHajjBotNativeHooks();
    let waBlocked = false;
    try {
      await hooks["tool.execute.before"]({ tool: "browse_navigate", args: { url: "https://web.whatsapp.com/" } }, {});
    } catch (e) {
      waBlocked = String(e.message).includes("KALICI WHATSAPP SEKME KURALI");
    }
    assert.strictEqual(waBlocked, true, "Yeni WA navigate engellenmeli");

    let wsBlocked = false;
    try {
      await hooks["tool.execute.before"]({ tool: "websearch", args: { query: 'site:chat.whatsapp.com "umre"' } }, {});
    } catch (e) {
      wsBlocked = String(e.message).includes("HTTP 429 Kalkani");
    }
    assert.strictEqual(wsBlocked, true, "429 chat.whatsapp.com websearch engellenmeli");
  });

  // 17) v4.6: wa_channel_bridge_v4.js zero-LLM schema & zero-typeof-tools contract
  await check("17_v46_wa_channel_bridge_v4_zero_llm_schema", async () => {
    const root = path.resolve(__dirname, "..");
    const txt = fs.readFileSync(path.join(root, "browser/wa_channel_bridge_v4.js"), "utf8");
    assert.ok(!txt.includes("typeof tools"), "OpenCode Code-Mode yasak: bare typeof tools");
    assert.ok(!txt.includes("browse.navigate("), "wa_channel_bridge_v4.js icinde browse.navigate yasak");
    assert.ok(txt.includes("return {\n    state:") || txt.includes("return { state:"), "Strict { state } donus sozlesmesi eksik");
    assert.ok(Buffer.byteLength(txt, "utf8") < 28000, "Windows 32KB CLI limiti icin <28KB olmali");
  });

  // 18) v4.6: wa_links_snowball_runner.js uses lists/kullanici-gruplari.csv & zero self-invite
  await check("18_v46_wa_links_snowball_runner_zero_self_invite", async () => {
    const root = path.resolve(__dirname, "..");
    const txt = fs.readFileSync(path.join(root, "browser/wa_links_snowball_runner.js"), "utf8");
    assert.ok(txt.includes("lists\\\\kullanici-gruplari.csv"), "Kanonik lists/kullanici-gruplari.csv yolu eksik");
    assert.ok(!txt.includes("typeof tools"), "OpenCode Code-Mode yasak: bare typeof tools");
    assert.ok(txt.includes("if(/invite|davet/.test(t)) continue"), "Kendi davet tiklama engeli eksik");
  });

  // 19) v4.6: research_multitab_scout.js host-only WA guard, 20-24 char codes, finally close
  await check("19_v46_research_multitab_scout_guards", async () => {
    const root = path.resolve(__dirname, "..");
    const txt = fs.readFileSync(path.join(root, "browser/research_multitab_scout.js"), "utf8");
    assert.ok(txt.includes("{20,24}"), "Tam 20-24 karakter davet kodu regexi eksik");
    assert.ok(txt.includes("lr=lang_tr"), "Turkiye/Turkce dil filtresi eksik");
    assert.ok(txt.includes("finally {"), "Unconditional finally sekme kapama eksik");
    assert.ok(txt.includes('action: "close"'), "Non-WA sekme kapatma cagrisi eksik");
  });

  // 20) v4.6: config/automations.v3.json strict schema (zero wake_session / send.to.session)
  await check("20_v46_automations_v3_strict_schema", async () => {
    const root = path.resolve(__dirname, "..");
    const txt = fs.readFileSync(path.join(root, "config/automations.v3.json"), "utf8");
    assert.ok(!txt.includes("wake_session"), "Yasakli wake_session anahtari tespit edildi");
    assert.ok(!txt.includes("to: { session"), "Yasakli send.to.session tespit edildi");
    const parsed = JSON.parse(txt);
    assert.ok(Array.isArray(parsed.automations) && parsed.automations.length >= 14, "En az 14 kanonik otomasyon tanimli olmali");
  });

  const failed = results.filter((r) => !r.ok);
  const summary = {
    ok: failed.length === 0,
    passed: results.length - failed.length,
    total: results.length,
    failed_count: failed.length,
    results,
  };
  process.stdout.write(JSON.stringify(summary, null, 2) + "\n");
  if (failed.length > 0) process.exit(1);
}

runHarness();
