/* ---------- browser extraction ---------- */
module.exports = async function extractView(page, view) {
  return await page.evaluate((view) => {
    const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    const fmt = (s) => clean(s).slice(0, 180);
    const TOKEN_RE = /(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:(?<![\w%.])-\d[\d,]*(?:\.\d+)?%?|\+?\d[\d,]*(?:\.\d+)?%?)/g;
    const reg = window.__figs || [];
    function exprOf(marker) { return marker ? (reg[Number(marker.getAttribute("data-fi"))] || {}).expr || "" : ""; }
    function textBeforeIn(container, node, offset) {
      try {
        const r = document.createRange();
        r.setStart(container, 0);
        r.setEnd(node, offset);
        return r.toString();
      } catch (e) { return ""; }
    }
    function textAfterIn(container, node, offset) {
      try {
        const r = document.createRange();
        r.setStart(node, offset);
        r.setEnd(container, container.childNodes.length);
        return r.toString();
      } catch (e) { return ""; }
    }
    function nearestHeading(el, stop) {
      let cur = el;
      while (cur && cur !== stop && cur !== document.body) {
        let prev = cur.previousElementSibling;
        while (prev) {
          if (/^H[1-4]$/.test(prev.tagName) || prev.querySelector && prev.querySelector("h1,h2,h3,h4")) {
            const h = /^H[1-4]$/.test(prev.tagName) ? prev : prev.querySelector("h1,h2,h3,h4");
            if (h) return clean(h.textContent);
          }
          prev = prev.previousElementSibling;
        }
        cur = cur.parentElement;
      }
      return "";
    }
    function labelFor(el, token, fullText, matchStart, textNode) {
      const marker = el.closest("[data-fi]");
      const expr = exprOf(marker);
      const node = textNode || el;
      const header = el.closest(".asof");
      if (header) return { label: "Header / Data as of", assetName: "", around: clean(fullText) };
      const buildEl = el.closest("#foot-build");
      if (buildEl) return { label: "Footer / Build commit", assetName: "", around: clean(fullText), isBuildCommit: true };
      const foot = el.closest("#foot-meta");
      if (foot) {
        const before = textBeforeIn(foot, node, matchStart);
        let lab = "Footer metadata";
        if (/Physical checks\s*:\s*$/.test(before)) lab = "Footer / Physical checks as of";
        else if (/Companies\s*:\s*$/.test(before)) lab = "Footer / Companies count";
        else if (/Evidence rows\s*:\s*$/.test(before)) lab = "Footer / Evidence rows count";
        return { label: lab, assetName: "", around: clean(fullText) };
      }
      if (el.closest(".pack-sec h2 .no") || el.closest(".no") && el.closest(".pack-sec h2")) {
        return { label: "Monday pack / Section number", assetName: "", around: clean(fullText), isSectionNo: true };
      }
      const stat = el.closest(".stat");
      if (stat) {
        const l = stat.querySelector(".l");
        const lab = l ? clean(l.textContent) : "stat";
        return { label: "Stat card / " + lab, assetName: "", around: clean(fullText) + " | " + lab, isStatLabel: !!l && !!el.closest(".l") };
      }
      const obsDiv = el.closest(".obs > div");
      if (obsDiv) {
        const asset = el.closest(".asset");
        const assetName = asset && asset.querySelector(".name") ? clean(asset.querySelector(".name").textContent) : "";
        const kEl = obsDiv.querySelector(".k");
        const key = (kEl ? clean(kEl.textContent) : "Observation").replace(/:$/, "");
        const divText = clean(obsDiv.textContent);
        let qual = "";
        if (/LATEST SCENE|CLEAREST SCENE/.test(key)) {
          if (/cloud/i.test(textBeforeIn(obsDiv, node, matchStart))) qual = "cloud cover";
          else if (/^(?:[\d.]+%?)$/.test(token)) qual = "cloud cover";
          else if (/^S2/i.test(fullText)) qual = "scene id";
          else qual = "date";
          if (/CLEAREST/.test(key) && /^[\d.]+$/.test(token) && !/%/.test(token) && !/^20\d\d-\d\d-\d\d$/.test(token)) qual = "cloud cover";
        } else if (/SCENES IN 90-DAY WINDOW/.test(key)) {
          if (expr.includes("scenes_under_30pct_cloud") || /^30%$/.test(token)) qual = "scenes with cloud cover under threshold";
        } else if (/^WINDOW/.test(key)) {
          const before = clean(textBeforeIn(obsDiv, node, matchStart));
          qual = /to\s*$/.test(before) ? "window end" : (/(?:WINDOW:\s*)$/.test(before) || before === clean(key + ":")) ? "window start" : "window date";
        } else if (/^POINT/.test(key)) {
          const before = clean(textBeforeIn(obsDiv, node, matchStart) + token);
          qual = /,/.test(before.slice(-8)) ? "point longitude" : "point latitude";
        }
        const label = assetName + " / " + key + (qual ? " / " + qual : "");
        return { label, assetName, key, qual, around: divText, before: clean(textBeforeIn(obsDiv, node, matchStart)), after: clean(textAfterIn(obsDiv, node, matchStart + token.length)) };
      }
      const tr = el.closest("tr");
      if (tr) {
        const table = tr.closest("table");
        const cell = el.closest("td,th");
        const idx = cell && cell.parentElement ? Array.from(cell.parentElement.children).indexOf(cell) : -1;
        let hdr = "";
        if (table && table.tHead && idx >= 0) {
          const ths = table.tHead.querySelectorAll("tr:last-child th");
          hdr = ths[idx] ? clean(ths[idx].textContent) : "";
        }
        let tableTitle = "";
        const sec = tr.closest(".pack-sec");
        if (sec) {
          const h2 = sec.querySelector("h2");
          const h3 = tr.closest("div") && tr.closest("div").previousElementSibling && tr.closest("div").previousElementSibling.tagName === "H3" ? tr.closest("div").previousElementSibling : null;
          tableTitle = h3 ? clean(h3.textContent) : (h2 ? clean(h2.textContent) : "");
        }
        if (!tableTitle) {
          const h = el.closest("#view").querySelector("h1");
          tableTitle = h ? clean(h.textContent) : nearestHeading(table, el.closest("#view"));
        }
        const co = tr.querySelector(".co");
        let rowKey = co ? clean(co.textContent) : (tr.querySelector("td") ? clean(tr.querySelector("td").textContent).slice(0, 50) : "");
        if (!rowKey) { const strong = tr.querySelector("td strong"); rowKey = strong ? clean(strong.textContent) : ""; }
        const label = "Table " + tableTitle + (hdr ? " / " + hdr : "") + (rowKey ? " / " + rowKey : "");
        const around = clean((cell ? cell.textContent : tr.textContent));
        return { label, assetName: tr.closest(".contract") ? "" : "", around };
      }
      const rc = el.closest(".rank-card");
      if (rc) {
        const co = rc.querySelector(".co");
        const company = co ? clean(co.textContent) : "";
        let field = "";
        if (el.closest(".rank-num")) field = "List rank number";
        else if (el.closest(".ev-title")) field = "Event title";
        else if (el.closest(".ev-sum")) field = "Summary";
        else if (el.closest(".ev-mag")) field = "MAGNITUDE";
        else if (el.closest(".mono")) field = "Date and as-of";
        else if (el.closest(".tick")) field = "Ticker, exchange and country";
        else if (el.closest("a")) field = "Source link"
        else if (/^rank\s/.test(clean(el.textContent))) field = "Rank score";
        else if (el.closest(".rank-head")) field = clean(el.textContent);
        else if (el.closest(".ev-foot")) field = expr;
        else field = "Event text";
        return { label: "Rank card " + company + " / " + field, assetName: "", around: clean(rc.textContent).slice(0, 260) };
      }
      const contract = el.closest(".contract");
      if (contract) {
        const h3s = contract.querySelectorAll("h3");
        const company = h3s[0] ? clean(h3s[0].textContent) : "";
        const ownH3 = el.closest("h3");
        let field = "";
        if (ownH3 && ownH3 === h3s[0]) field = "Company name";
        else if (ownH3) field = clean(ownH3.textContent).replace(/\d+/g, "#");
        else if (el.closest(".meta")) field = "Contract meta (" + (expr || "field") + ")";
        else if (el.closest(".thesis")) field = "Thesis";
        else if (el.closest("li")) field = "Kill criterion";
        else if (el.closest(".ev-link")) {
          if (el.closest(".d")) field = "Evidence link date";
          else if (expr.includes("s.label")) field = "Extra source label";
          else if (expr.includes("magnitude_text")) field = "Evidence link magnitude";
          else if (expr.includes("event_type")) field = "Evidence link event";
          else if (el.closest("a")) field = "Source link label";
          else field = "Evidence link text";
        } else if (el.closest(".kv")) {
          const kv = el.closest(".kv");
          const txt = clean(kv.textContent);
          if (/^Market cap:/.test(txt)) field = "Market cap";
          else if (/^Free float:/.test(txt)) field = "Free float";
          else if (/^Next review:/.test(txt)) field = "Next review";
          else if (/^Physical assets:/.test(txt)) field = "Physical assets / " + (expr || "value");
        } else field = clean(el.textContent) || expr;
        const kv = el.closest(".kv");
        let assetName = "";
        if (kv && /^Physical assets:/.test(clean(kv.textContent))) {
          const beforeText = clean(textBeforeIn(kv, node, matchStart));
          const m = beforeText.match(/(?:Physical assets:\s*|; )([^;:]+?):\s*free Sentinel-2 scenes available/);
          if (m) assetName = clean(m[1]);
          if (assetName) field = "Physical assets / " + assetName + " / window length (days)";
          else if (/in\s+\d+\s+days/.test(clean(fullText + (textAfterIn(kv, node, matchStart) || "")))) field = "Physical assets / scenes in window";
        }
        const ctxRoot = kv || contract;
        const before = clean(textBeforeIn(ctxRoot, node, matchStart)).slice(-90);
        const after = clean(textAfterIn(ctxRoot, node, matchStart + token.length)).slice(0, 90);
        return { label: "Contract " + company + " / " + field, assetName, before, after, around: clean((kv || el.closest(".ev-link") || el.closest("li") || el).textContent).slice(0, 240) };
      }
      const asset = el.closest(".asset");
      if (asset) {
        const nmEl = asset.querySelector(".name");
        const assetName = nmEl ? clean(nmEl.textContent) : "";
        let field = "";
        if (el.closest(".where")) field = "Company, ticker, type and location " + (expr ? "(" + expr + ")" : "");
        else if (el.closest(".small")) {
          const a = el.closest("a");
          if (a) field = "Asset source link label";
          else if (/Asset source:/.test(clean(el.parentElement.textContent))) field = "Asset source label";
          else if (expr.includes("matched")) field = "Geocoded place name";
          else field = "Asset note / " + (expr || "text");
        } else if (el.closest(".claim")) field = "Asset claim";
        else field = clean(el.textContent);
                  const smallEl = el.closest(".small");
          const before = smallEl ? clean(textBeforeIn(smallEl, node, matchStart)).slice(-120) : "";
          const after = smallEl ? clean(textAfterIn(smallEl, node, matchStart + token.length)).slice(0, 120) : "";
          return { label: "Asset " + assetName + " / " + field, assetName, around: clean((el.closest(".ob") || el.closest("div") || el).textContent).slice(0, 240), before, after };
      }
      const h = el.closest("h1,h2,h3,h4");
      if (h && !el.closest("tr")) {
        const ht = clean(h.textContent);
        const before = clean(textBeforeIn(h, node, matchStart));
        return { label: "Heading / " + ht.replace(/\d+/g, "#"), assetName: "", around: ht };
      }
      const kv = el.closest(".kv");
      if (kv) {
        const txt = clean(kv.textContent);
        let field = "Key value";
        if (/^Market cap:/.test(txt)) field = "Market cap";
        else if (/^Free float:/.test(txt)) field = "Free float";
        else if (/^Next review:/.test(txt)) field = "Next review";
        return { label: "KV / " + field, assetName: "", around: txt.slice(0, 200) };
      }
      const sec = el.closest(".pack-sec");
      if (sec) {
        const h2 = sec.querySelector("h2");
        const title = h2 ? clean(h2.textContent) : "Monday pack";
        let sub = "";
        const h3 = el.closest("div") && el.closest("div").previousElementSibling && el.closest("div").previousElementSibling.tagName === "H3" ? el.closest("div").previousElementSibling : null;
        if (h3) sub = clean(h3.textContent);
        const before = clean(textBeforeIn(el.closest(".note, .small, td, p") || sec, node, matchStart));
        return { label: "Monday pack / " + title + (sub ? " / " + sub : ""), assetName: "", around: clean(fullText), before };
      }
      const subEl = el.closest(".sub");
      if (subEl) {
        const h1 = el.closest("#view").querySelector("h1");
        const before = clean(textBeforeIn(subEl, node, matchStart));
        const after = clean(textAfterIn(subEl, node, matchStart + token.length));
        return { label: (h1 ? clean(h1.textContent) + " / " : "") + "Subtitle / " + before.slice(-70), assetName: "", around: clean(fullText), before, after };
      }
      const note = el.closest(".note, .panel, .small, p, li");
      if (note) {
        const h1 = el.closest("#view") ? el.closest("#view").querySelector("h1") : null;
        const before = clean(textBeforeIn(note, node, matchStart));
        const after = clean(textAfterIn(note, node, matchStart + token.length));
        return { label: (h1 ? clean(h1.textContent) + " / " : "") + "Text / " + (before.slice(-70) || after.slice(0, 70)), assetName: "", around: clean(note.textContent).slice(0, 260), before, after };
      }
      const viewEl = el.closest("#view");
      const vh = viewEl ? viewEl.querySelector("h1") : null;
      return { label: (vh ? clean(vh.textContent) + " / " : "") + "Text / " + clean(fullText).slice(0, 90), assetName: "", around: clean(fullText) };
    }
    const out = [];
    const root = document.querySelector("#app");
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const txt = node.nodeValue;
      if (!txt || !/[0-9]/.test(txt)) continue;
      const el = node.parentElement;
      if (!el) continue;
      if (el.closest("#modal") || el.closest("script") || el.closest("style")) continue;
      if (el.getClientRects().length === 0) continue;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      TOKEN_RE.lastIndex = 0;
      let m;
      while ((m = TOKEN_RE.exec(txt))) {
        const token = m[0];
        const marker = el.closest("[data-fi]");
        const fi = marker ? Number(marker.getAttribute("data-fi")) : null;
        const info = labelFor(el, token, txt, m.index, node);
        const aroundRaw = txt.slice(Math.max(0, m.index - 14), Math.min(txt.length, m.index + token.length + 14));
        const rawLead = txt.slice(Math.max(0, m.index - 16), m.index);
        const rawTrail = txt.slice(m.index + token.length, m.index + token.length + 16);
        const pvEl = el.closest("[data-prov]");
        out.push({
          view,
          token,
          fi,
          label: info.label || "Unlabelled",
          assetName: info.assetName || "",
          isSectionNo: !!info.isSectionNo,
          isBuildCommit: !!info.isBuildCommit,
          expr: fi != null ? (reg[fi] || {}).expr || "" : "",
          markerValue: fi != null ? (reg[fi] || {}).value || "" : "",
          markerActual: fi != null && marker ? String(marker.textContent || "") : "",
          zone: el.closest("#view") ? "view" : "chrome",
          provId: pvEl ? pvEl.getAttribute("data-prov") || "" : "",
          provFile: pvEl ? pvEl.getAttribute("data-file") || "" : "",
          provField: pvEl ? pvEl.getAttribute("data-field") || "" : "",
          provSha: pvEl ? pvEl.getAttribute("data-sha256") || "" : "",
          provFetched: pvEl ? pvEl.getAttribute("data-fetched") || "" : "",
          text: clean(txt).slice(0, 240),
          around: clean(aroundRaw),
          rawLead,
          rawTrail,
          pageAround: clean((info.around || "").slice(0, 260)),
          before: clean(info.before || "").slice(-90),
          after: clean(info.after || "").slice(0, 90),
        });
      }
    }
    return out;
  }, view);
};
