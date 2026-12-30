// HajjBot v2.22 — WA-TARAMA (#TZtvm8) Salt-Okunur DOM Davet Linki Cikarici (Round 11 F2-WA-TARAMA)
// KESIN KURAL: Sifir tiklama, sifir mesaj gonderimi, sifir grup katilimi, sifir liste degisikligi, sifir navigasyon!
// Yalniz aktif #main sohbet metninden 22-karakter chat.whatsapp.com davet kodlarini salt-okunur okur.

function buildReadonlyMainScanExpr() {
  return (
    "(() => {" +
    " const main = document.querySelector('#main');" +
    " if (!main) return JSON.stringify({ ok: false, reason: 'no_main_pane', chat: '', codes: [] });" +
    " const hdr = main.querySelector('header span[dir=\"auto\"][title], header span[title]');" +
    " const chat = hdr ? (hdr.getAttribute('title') || hdr.textContent || '').trim() : '';" +
    " const txt = (main.innerText || '').slice(-45000);" +
    " const re = /chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{20,24})/g;" +
    " const seen = new Set();" +
    " const codes = [];" +
    " let m;" +
    " while ((m = re.exec(txt)) !== null) {" +
    "   const c = m[1];" +
    "   if (c && !seen.has(c)) { seen.add(c); codes.push(c); }" +
    " }" +
    " return JSON.stringify({ ok: true, readonly: true, chat: chat.slice(0, 120), scanned_chars: txt.length, count: codes.length, codes: codes.slice(0, 100) });" +
    "})()"
  );
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { buildReadonlyMainScanExpr };
}
