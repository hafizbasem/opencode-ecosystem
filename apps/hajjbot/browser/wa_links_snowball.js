/**
 * HajjBot APEX-FLEET v3.0 — WhatsApp `Media, links and docs -> Links` Snowball Harvester
 * (Sub-Plan 2 & 3: Harvests OTHER groups' invite links shared INSIDE our joined Turkish Umre/Hac chats,
 *  NEVER the group's own `Invite via link` self-invite!)
 *
 * PERMANENT LAWS ENFORCED:
 * - ZERO new tabs, ZERO window.open, ZERO location.reload/navigate.
 * - Strictly operates on the existing `wa-join` tab (`#pane-side` & `#main`).
 * - Source tag: `wa-chat-links-snowball` (NEVER `wa-group-info*`).
 * - Safe in QuickJS & Chrome eval environments.
 */
(function () {
  var CODE_RE = /chat\.whatsapp\.com\/(?:invite\/)?([A-Za-z0-9]{14,24})/gi;

  function extractCodesFromText(text) {
    var out = [];
    var seen = {};
    var s = String(text || "");
    var m;
    CODE_RE.lastIndex = 0;
    while ((m = CODE_RE.exec(s)) !== null) {
      var code = m[1];
      if (code && !seen[code]) {
        seen[code] = true;
        out.push(code);
      }
    }
    return out;
  }

  function scanVisibleLinksPanel() {
    var mainEl = document.querySelector("#main");
    var drawer =
      document.querySelector('[data-testid="drawer-right"]') ||
      document.querySelector('section[aria-label*="Media"]') ||
      document.querySelector('section[aria-label*="Medya"]') ||
      document.querySelector('div[role="region"]');

    var activeHeader = "";
    var hdr = document.querySelector('#main header span[dir="auto"][title], #main header span[dir="auto"]');
    if (hdr) activeHeader = (hdr.getAttribute("title") || hdr.textContent || "").trim();

    var results = [];
    var seen = {};

    function collectFromRoot(root, originTag) {
      if (!root) return;
      var anchors = root.querySelectorAll('a[href*="chat.whatsapp.com"]');
      for (var i = 0; i < anchors.length; i++) {
        var href = anchors[i].getAttribute("href") || "";
        var codes = extractCodesFromText(href);
        var cardText = (anchors[i].closest("div") ? anchors[i].closest("div").innerText : anchors[i].innerText || "").trim();
        for (var j = 0; j < codes.length; j++) {
          var c = codes[j];
          if (!seen[c]) {
            seen[c] = true;
            results.push({
              code: c,
              url: "https://chat.whatsapp.com/" + c,
              origin: originTag,
              chat_name: activeHeader,
              snippet: cardText.slice(0, 140),
              source: "wa-chat-links-snowball",
            });
          }
        }
      }
      var textCodes = extractCodesFromText(root.innerText || "");
      for (var k = 0; k < textCodes.length; k++) {
        var tc = textCodes[k];
        if (!seen[tc]) {
          seen[tc] = true;
          results.push({
            code: tc,
            url: "https://chat.whatsapp.com/" + tc,
            origin: originTag + ":text",
            chat_name: activeHeader,
            snippet: "",
            source: "wa-chat-links-snowball",
          });
        }
      }
    }

    collectFromRoot(drawer, "links_drawer");
    collectFromRoot(mainEl, "chat_messages");

    return {
      ok: true,
      version: "3.0.0",
      active_chat: activeHeader,
      pane_side_present: !!document.querySelector("#pane-side"),
      drawer_present: !!drawer,
      count: results.length,
      items: results,
    };
  }

  function clickLinksTabInDrawer() {
    var btns = document.querySelectorAll('button, [role="tab"]');
    for (var i = 0; i < btns.length; i++) {
      var label = ((btns[i].innerText || "") + " " + (btns[i].getAttribute("aria-label") || "")).trim().toLowerCase();
      if (label === "links" || label === "bağlantılar" || label === "baglantilar") {
        btns[i].click();
        return { ok: true, clicked: label };
      }
    }
    return { ok: false, reason: "links_tab_not_found" };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { extractCodesFromText: extractCodesFromText, scanVisibleLinksPanel: scanVisibleLinksPanel, clickLinksTabInDrawer: clickLinksTabInDrawer };
  }
  if (typeof window !== "undefined") {
    window.__HAJJBOT_LINKS_SNOWBALL__ = {
      extractCodesFromText: extractCodesFromText,
      scanVisibleLinksPanel: scanVisibleLinksPanel,
      clickLinksTabInDrawer: clickLinksTabInDrawer,
    };
  }
  return (typeof document !== "undefined" && typeof document.querySelector === "function") ? scanVisibleLinksPanel() : { ok: true, module_loaded: true };
})();
