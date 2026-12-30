// HajjBot v3.7 — Standart WA Sekmesi Uyandirma, Donma Onleme & Sinirli Eval Kutuphanesi (Round 6 K3)
// KALICI KULLANICI KURALI:
//   - Yeni WhatsApp sekmesi ASLA ACMA!
//   - Mevcut WhatsApp sekmesini ASLA YENILEME (reload / browse.navigate = 0)!
// Cozulen sorun (K3):
//   - Chrome Memory Saver whitelist'ine ragmen arka plandaki WA Web sekmesi JS timer'larini kisip
//     40sn eval timeout zinciri olusturabiliyor.
//   - Bu kutuphane: (1) 2.5sn hizli canlilik pingi, (2) yavas/donuksa navigasyonsuz DOM focus +
//     #pane-side mikro-scroll (+1/-1px) uyandirma darbesi, (3) 12sn ust sinirli eval + tek tekrar
//     ile 40sn kilitlenmeyi kokten engeller.

function buildLivenessPingExpr() {
  return "(() => {" +
    "const t0=Date.now();" +
    "const pane=!!document.querySelector('#pane-side');" +
    "const load=!!document.querySelector('[data-testid=\"wa-web-loading-screen\"]');" +
    "const body=pane?'':String((document.body&&document.body.innerText)||'').slice(0,220);" +
    "const qr=!pane&&!load&&/scan this qr|log in with phone|link with phone/i.test(body);" +
    "return JSON.stringify({ok:true,pane:pane,load:load,qr:qr,vis:document.visibilityState||'unknown',ms:Date.now()-t0});" +
    "})()";
}

function buildWakePulseExpr() {
  return "(() => {" +
    "let nudged=false;" +
    "try{ window.dispatchEvent(new Event('focus')); }catch(e){}" +
    "try{ document.dispatchEvent(new Event('visibilitychange')); }catch(e){}" +
    "try{ const ps=document.querySelector('#pane-side'); if(ps){ const y=ps.scrollTop; ps.scrollTop=y+1; ps.scrollTop=y; nudged=true; } }catch(e){}" +
    "return JSON.stringify({woke:true,pane:!!document.querySelector('#pane-side'),nudged:nudged,vis:document.visibilityState||'unknown'});" +
    "})()";
}

async function evalWithTimeout(evalFn, expr, timeoutMs) {
  const limit = Math.max(500, Number(timeoutMs || 12000));
  let timer = null;
  try {
    const p = Promise.resolve().then(() => evalFn(expr));
    let res;
    if (typeof setTimeout === "function") {
      res = await Promise.race([
        p,
        new Promise((_, rej) => {
          timer = setTimeout(() => rej(new Error("eval_timeout_" + limit + "ms")), limit);
        }),
      ]);
    } else {
      res = await p;
    }
    return { ok: true, value: res };
  } catch (e) {
    return { ok: false, timeout: /eval_timeout_/i.test(String(e)), error: String(e).slice(0, 140) };
  } finally {
    if (timer && typeof clearTimeout === "function") clearTimeout(timer);
  }
}

async function ensureWaTabAwake(ctx, opts) {
  // ctx: { evalExpr(expr), waitPulse?(ms) } — SIFIR browse.navigate, SIFIR reload!
  const o = opts || {};
  const pingMs = Number(o.pingTimeoutMs || 3500);
  const wakeMs = Number(o.wakeTimeoutMs || 8000);
  const t0 = Date.now();

  const p1 = await evalWithTimeout(ctx.evalExpr, buildLivenessPingExpr(), pingMs);
  if (p1.ok) {
    let parsed = {};
    try { parsed = JSON.parse(String(p1.value || "{}")); } catch (e) {}
    if (parsed.pane) {
      return { ok: true, awake: true, woke_via: "direct_ping", pane: true, qr: false, ms: Date.now() - t0 };
    }
    if (parsed.qr) {
      return { ok: false, awake: true, woke_via: "direct_ping", pane: false, qr: true, reason: "qr_required", ms: Date.now() - t0 };
    }
  }

  // Yavas/uykuda/timeout -> navigasyonsuz focus + mikro-scroll uyandirma darbesi
  if (typeof ctx.waitPulse === "function") {
    try { await ctx.waitPulse(350); } catch (e) {}
  }
  const w1 = await evalWithTimeout(ctx.evalExpr, buildWakePulseExpr(), wakeMs);
  if (!w1.ok) {
    return { ok: false, awake: false, woke_via: "wake_failed", pane: false, qr: false, reason: w1.error, timeout: !!w1.timeout, ms: Date.now() - t0 };
  }
  const p2 = await evalWithTimeout(ctx.evalExpr, buildLivenessPingExpr(), wakeMs);
  if (!p2.ok) {
    return { ok: false, awake: false, woke_via: "post_wake_timeout", pane: false, qr: false, reason: p2.error, timeout: !!p2.timeout, ms: Date.now() - t0 };
  }
  let parsed2 = {};
  try { parsed2 = JSON.parse(String(p2.value || "{}")); } catch (e) {}
  return {
    ok: !!parsed2.pane,
    awake: true,
    woke_via: "focus_microscroll_pulse",
    pane: !!parsed2.pane,
    qr: !!parsed2.qr,
    load: !!parsed2.load,
    reason: parsed2.pane ? "ok" : (parsed2.qr ? "qr_required" : "pane_missing"),
    ms: Date.now() - t0,
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    buildLivenessPingExpr,
    buildWakePulseExpr,
    evalWithTimeout,
    ensureWaTabAwake,
  };
}
