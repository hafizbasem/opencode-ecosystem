// HajjBot Round 10 Y7 — WhatsApp Web Bagli Cihazlar (Linked Devices) Salt-Okunur DOM Okuyucu
// SIFIR navigasyon, SIFIR sekme yenileme!

function buildReadLinkedDevicesExpr() {
  return "(() => {" +
    "const clean=function(s){return String(s||'').replace(/\\s+/g,' ').trim();};" +
    "const panel=document.querySelector('[data-testid=\"linked-devices-panel\"]') || document.querySelector('[role=dialog]') || document.querySelector('#pane-side');" +
    "const txt=panel?String(panel.innerText||''):'';" +
    "const lines=txt.split(/\\r?\\n/).map(clean).filter(Boolean);" +
    "const pat=/(chrome|edge|firefox|safari|windows|macos|linux|android|iphone|ipad|desktop)/i;" +
    "const devs=lines.filter(function(l){return pat.test(l) && !/link a device|cihaz ba/i.test(l);}).slice(0,20);" +
    "return JSON.stringify({ok:true, count:devs.length, devices:devs, raw_sample:txt.slice(0,500)});" +
    "})()";
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { buildReadLinkedDevicesExpr };
}
