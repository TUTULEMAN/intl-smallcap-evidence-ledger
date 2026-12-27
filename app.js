/* Evidence Ledger open-source research tool. Vanilla JS, no dependencies, no network calls at runtime. */
(function () {
  "use strict";

  const STAC_SEARCH_URL = "https://earth-search.aws.element84.com/v1/search";

  const DECISIONS = [
    { key: "Enter", q: "Is this orphan quality before coverage and perception normalise, at a price offering the required three-year bear and base return?" },
    { key: "Hold", q: "Is quality persisting, reinvention real, capital allocation aligned, and governance not leaking value from minorities?" },
    { key: "Add", q: "Is there a perception or liquidity dislocation without a thesis break, with insider, major-holder, or buyback alignment and a wider valuation gap?" },
    { key: "Trim", q: "Has price run ahead of evidence, local retail euphoria risen, position liquidity risk grown, or lifecycle quality faded?" },
    { key: "Exit", q: "Did thesis evidence break, guidance credibility collapse, an auditor or governance red flag appear, a controlling holder expropriate minorities, the balance sheet weaken, or a tender or squeeze-out force a decision?" }
  ];

  /* RENDERED_TEXT_FIELDS_BEGIN */
  const RENDERED_TEXT_FIELDS = {
    "data/companies.json": ["name", "ticker", "exchange", "country", "sector", "lifecycle", "lifecycle_state", "from_pipeline_id", "exit_reason", "exit_date", "exit_source_title", "exit_source_url", "thesis", "kill_criteria", "market_cap.value", "market_cap.unit", "market_cap.as_of", "market_cap.note", "free_float.value", "free_float.note"],
    "data/assets.geo.json": ["name", "asset_type", "location", "source_note"],
    "data/evidence.json": ["date", "date_as_of", "category", "event_type", "source_type", "title_original", "summary_en", "magnitude_text", "confidence", "confidence_note", "thesis_effect", "decisions", "extra_sources.label", "source_url"],
    "data/physical_checks.json": ["method", "note", "point_source", "geocoded.matched", "coverage.classification.reason", "denominator_30d.note"],
    "data/ipo_pipeline.json": ["company", "country", "exchange", "status", "filing_date", "size_text", "size_value", "size_unit", "size_note", "source_title", "source_type", "source_url", "source_date", "approval_date", "approval_expiry", "approval_note", "staleness", "scheduled_listing_date", "lifecycle_state", "became_company_id", "approval_rule_note", "approval_rule_source_title", "approval_rule_source_url", "note", "as_of"]
  };
  /* RENDERED_TEXT_FIELDS_END */

  const STATE = {
    view: "overview",
    companyId: "",
    ledger: { decision: "All", country: "All", text: "", sort: "date", dir: -1 },
    triage: {},
    zoom: 1,
    expanded: "__first__",
    unknownHash: "",
    freshnessToday: ""
  };

  let D = null; // loaded data

  /* ---------- haptic sound layer ----------
     Continuous-UI reference: navigation should feel physical. Every sound is
     synthesized with WebAudio (no audio files, no network), starts only after
     a user gesture, stays quiet, and can be muted with the SOUND toggle in
     the altitude bar (persisted in localStorage). navigator.vibrate mirrors
     the same events on devices that support it. */
  const HAPTIC = (() => {
    let ctx = null, master = null, noiseBuf = null;
    let enabled = true;
    try { enabled = localStorage.getItem("smallcap-codex-sound") !== "off"; } catch (e) { /* private mode */ }
    function ensure() {
      if (!enabled) return null;
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      if (!ctx) {
        ctx = new AC();
        master = ctx.createGain();
        master.gain.value = 0.5;
        const comp = ctx.createDynamicsCompressor();
        master.connect(comp); comp.connect(ctx.destination);
        noiseBuf = ctx.createBuffer(1, ctx.sampleRate * 0.25, ctx.sampleRate);
        const ch = noiseBuf.getChannelData(0);
        for (let i = 0; i < ch.length; i++) ch[i] = (Math.random() * 2 - 1) * (1 - i / ch.length);
      }
      if (ctx.state === "suspended") ctx.resume();
      return ctx;
    }
    function env(gain, t, peak, dur) {
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(peak, t + 0.004);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    }
    function tone(freq, dur, peak, type, glideTo, delay) {
      const c = ensure(); if (!c) return;
      const t = c.currentTime + (delay || 0);
      const o = c.createOscillator(), g = c.createGain();
      o.type = type || "sine"; o.frequency.setValueAtTime(freq, t);
      if (glideTo) o.frequency.exponentialRampToValueAtTime(glideTo, t + dur);
      env(g, t, peak, dur); o.connect(g); g.connect(master);
      o.start(t); o.stop(t + dur + 0.02);
    }
    function click(freq, dur, peak, delay) {
      const c = ensure(); if (!c) return;
      const t = c.currentTime + (delay || 0);
      const src = c.createBufferSource(); src.buffer = noiseBuf;
      const f = c.createBiquadFilter(); f.type = "bandpass"; f.frequency.value = freq; f.Q.value = 7;
      const g = c.createGain(); env(g, t, peak, dur);
      src.connect(f); f.connect(g); g.connect(master);
      src.start(t); src.stop(t + dur + 0.02);
    }
    function buzz(pattern) {
      if (enabled && navigator.vibrate) { try { navigator.vibrate(pattern); } catch (e) { /* unsupported */ } }
    }
    const sounds = {
      tick() { click(3200, 0.035, 0.10); buzz(4); },
      detent(level) { /* altitude notch: pitch rises as you zoom in */
        const base = [520, 760, 1080][level] || 760;
        click(2400 + level * 700, 0.04, 0.12);
        tone(base, 0.09, 0.05, "triangle", base * 1.5);
        buzz(8);
      },
      expand() { click(2100, 0.04, 0.10); tone(440, 0.11, 0.045, "sine", 880); buzz(10); },
      collapse() { click(1700, 0.04, 0.09); tone(760, 0.10, 0.04, "sine", 380); buzz(6); },
      traverse() { click(2800, 0.035, 0.10); tone(660, 0.08, 0.04, "triangle", 990, 0.03); buzz([6, 24, 6]); },
      grab() { tone(180, 0.07, 0.07, "sine", 120); click(1200, 0.05, 0.08); buzz(12); },
      drop() { tone(140, 0.10, 0.09, "sine", 70); click(900, 0.05, 0.10, 0.01); buzz([14, 30, 8]); },
      resort() { click(3600, 0.025, 0.05); },
      triage() { click(3000, 0.035, 0.10); tone(880, 0.07, 0.04, "triangle"); buzz(8); },
      sort() { click(2600, 0.03, 0.08); click(3400, 0.03, 0.08, 0.045); buzz(5); },
      open() { tone(523, 0.09, 0.04, "sine", 784); buzz(8); },
      close() { tone(784, 0.09, 0.035, "sine", 523); buzz(5); }
    };
    return {
      play(name, arg) { if (enabled && sounds[name]) sounds[name](arg); },
      get enabled() { return enabled; },
      toggle() {
        enabled = !enabled;
        try { localStorage.setItem("smallcap-codex-sound", enabled ? "on" : "off"); } catch (e) { /* ignore */ }
        if (enabled) sounds.detent(1); else if (navigator.vibrate) navigator.vibrate(0);
        return enabled;
      }
    };
  })();
  function syncSoundToggle() {
    const b = $("#sound-toggle");
    if (!b) return;
    b.textContent = HAPTIC.enabled ? "SOUND ON" : "SOUND OFF";
    b.classList.toggle("on", HAPTIC.enabled);
    b.setAttribute("aria-pressed", HAPTIC.enabled ? "true" : "false");
  }


  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const dayMs = 86400000;
  const parseDate = (s) => new Date(s + "T00:00:00Z");
  const daysBetween = (a, b) => Math.round((parseDate(b) - parseDate(a)) / dayMs);

  function company(id) { return D.companies.find((c) => c.id === id); }
  function asset(id) { return D.assets.assets.find((a) => a.id === id); }
  function check(id) { return (D.checks.assets || {})[id] || null; }

  /* JSON field paths for the provenance stamp. These name the field inside the
     source data file that holds each rendered value. */
  function evRowPath(r) {
    let i = D.evidence.rows.indexOf(r);
    if (i < 0 && r && r.id != null) i = D.evidence.rows.findIndex((x) => x.id === r.id);
    return i < 0 ? "rows" : "rows[" + i + "]";
  }
  function evPath(r, suffix) {
    const base = evRowPath(r);
    return suffix ? base + "." + suffix : base;
  }
  function coPath(c, suffix) {
    const i = D.companies.indexOf(c);
    const base = i < 0 ? "companies" : "companies[" + i + "]";
    return suffix ? base + "." + suffix : base;
  }
  function asPath(a, suffix) {
    const i = D.assets.assets.indexOf(a);
    const base = i < 0 ? "assets" : "assets[" + i + "]";
    return suffix ? base + "." + suffix : base;
  }
  function ckPath(aid, suffix) {
    const base = "assets." + aid;
    return suffix ? base + "." + suffix : base;
  }
  function ipoPath(r, suffix) {
    let i = D.ipo && D.ipo.rows ? D.ipo.rows.indexOf(r) : -1;
    if (i < 0 && r && r.id != null && D.ipo && D.ipo.rows) i = D.ipo.rows.findIndex((x) => x.id === r.id);
    const base = i < 0 ? "rows" : "rows[" + i + "]";
    return suffix ? base + "." + suffix : base;
  }

  /* Deterministic ranking used for exception list and "what changed".
     score = 0.45 * recency + 0.35 * materiality + 0.10 * confidence + 0.10 * thesis effect */
  function rankScore(row) {
    const RANK_WEIGHTS = { recency: 0.45, materiality: 0.35, confidence: 0.10, thesis_effect: 0.10 };
    const days = Math.max(0, (parseDate(D.site.as_of) - parseDate(row.date)) / dayMs);
    const recency = Math.max(0, 1 - days / 365);
    const mat = { high: 1, medium: 0.6, low: 0.25 }[row.materiality] || 0.25;
    const conf = { High: 1, Medium: 0.6, Low: 0.3 }[row.confidence] || 0.3;
    const eff = { breaks: 0.3, watch: 0.15, confirms: 0.1, neutral: 0 }[row.thesis_effect] || 0;
    return RANK_WEIGHTS.recency * recency + RANK_WEIGHTS.materiality * mat + RANK_WEIGHTS.confidence * conf + RANK_WEIGHTS.thesis_effect * eff;
  }
  const withScore = (rows) => rows.map((r) => Object.assign({}, r, { _score: rankScore(r) })).sort((a, b) => b._score - a._score || (a.date < b.date ? 1 : -1));
  const newRows = () => D.evidence.rows.filter((r) => r.date > D.evidence.last_review_date);

  function chipsForRow(r) {
    let h = "";
    if (r.date > D.evidence.last_review_date) h += `<span class="chip new">NEW SINCE REVIEW</span>`;
    h += `<span class="chip ${r.thesis_effect}">THESIS: ${esc(r.thesis_effect.toUpperCase())}</span>`;
    h += `<span class="chip ${r.confidence === "High" ? "high" : r.confidence === "Medium" ? "med" : "low"}">CONFIDENCE: ${esc(r.confidence.toUpperCase())}</span>`;
    h += `<span class="chip ${r.materiality === "high" ? "high" : r.materiality === "medium" ? "med" : "low"}">MATERIALITY: ${esc(r.materiality.toUpperCase())}</span>`;
    (r.decisions || []).forEach((d) => { h += `<button type="button" class="chip dec" data-goto="dec-${esc(d)}" title="Traverse to the ${esc(d)} decision view">${esc(d)}</button>`; });
    return h;
  }

  function extraLinks(r) {
    return (r.extra_sources || []).map((s, j) => ` <a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"><span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "extra_sources[" + j + "].label"))}">${esc(s.label)}</span> ↗</a>`).join("");
  }

  function sourceLink(r) {
    return `<a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer"><span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "source_type"))}">${esc(r.source_type)}</span> ↗</a>${extraLinks(r)}`;
  }

  const GLYPH = { confirms: "◎", breaks: "◇", watch: "△", neutral: "∞" };
  function signalBars(score) {
    const lit = Math.max(1, Math.min(5, Math.round(score * 5)));
    let h = '<span class="bars" aria-hidden="true">';
    for (let i = 1; i <= 5; i++) h += `<i class="${i <= lit ? "on" : ""}" style="height:${3 + i * 2}px"></i>`;
    return h + "</span>";
  }

  function rankCard(r, idx) {
    const c = company(r.company_id);
    const expanded = STATE.expanded === r.id || (STATE.expanded === "__first__" && idx === 0 && STATE.zoom > 0);
    return `<article class="rank-card ${esc(r.thesis_effect)}${expanded ? " expanded" : ""}" draggable="true" data-row="${esc(r.id)}" tabindex="0" aria-expanded="${expanded ? "true" : "false"}" title="Click to expand. Drag to re-sort.">
      <div class="rank-num">${idx != null ? String(idx + 1).padStart(2, "0") : "+"}</div>
      <div class="rank-main">
        <div class="rank-head">
          <span class="glyph" aria-hidden="true">${GLYPH[r.thesis_effect] || "◇"}</span>
          <span class="tick" data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span>
          <span class="co">${esc(c.name)}</span>
          <span class="ev-inline" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc(r.event_type)}</span>
          <span class="score" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "rank_score"))}" title="Composite rank score: recency 45%, materiality 35%, confidence 10%, thesis effect 10%">σ ${r._score.toFixed(2)}</span>
          ${signalBars(r._score)}
        </div>
        <div class="rank-body">
          <div class="rank-meta"><span><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "exchange"))}">${esc(c.exchange)}</span> / <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "country"))}">${esc(c.country)}</span></span><span class="chip">${esc(r.category)}</span></div>
          <div class="ev-title" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "title_original"))}">${esc(r.title_original)}</div>
          <div class="ev-sum" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "summary_en"))}">${esc(r.summary_en)}</div>
          <div class="ev-mag">MAGNITUDE: <span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "magnitude_text"))}">${esc(r.magnitude_text)}</span></div>
          <div class="ev-foot">
            <span class="mono"><span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date"))}">${esc(r.date)}</span> · as-of: <span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date_as_of"))}">${esc(r.date_as_of)}</span></span>
            ${chipsForRow(r)}
            ${sourceLink(r)}
            <span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "rank_score"))}" title="Composite rank score: recency 45%, materiality 35%, confidence 10%, thesis effect 10%">rank ${r._score.toFixed(2)}</span>
          </div>
        </div>
      </div>
    </article>`;
  }

  /* ---------- views ---------- */

  function companySearch(query, companies) {
    const q = String(query == null ? "" : query).trim().toLowerCase();
    if (!q) return [];
    const list = Array.isArray(companies) ? companies : [];
    return list.map((c, idx) => {
      if (!c || typeof c !== "object") return null;
      const name = String(c.name || "").toLowerCase();
      const local = String(c.local_name || "").toLowerCase();
      const ticker = String(c.ticker || "").toLowerCase();
      const id = String(c.id || "").toLowerCase();
      let score = 0;
      if (name === q || local === q || ticker === q || id === q) score = 100;
      else if (name.startsWith(q) || local.startsWith(q)) score = 80;
      else if (name.split(/\s+/).some((w) => w.startsWith(q)) || ticker.startsWith(q) || id.startsWith(q)) score = 70;
      else if (name.includes(q) || local.includes(q) || ticker.includes(q) || id.includes(q)) score = 50;
      else if (String(c.sector || "").toLowerCase().includes(q) || String(c.country || "").toLowerCase().includes(q)) score = 20;
      else return null;
      return { c: c, score: score, idx: idx };
    }).filter(Boolean).sort((a, b) => b.score - a.score || a.idx - b.idx).map((x) => x.c);
  }

  function freshnessCompanyLink(r, i, base) {
    const label = `<span data-pf="data/freshness.json" data-pd="${esc(base + "rows[" + i + "].company")}">${esc(r.company)}</span>`;
    if (r.company_id) return `<a class="freshness-company" data-freshness-company="${esc(r.company_id)}" href="#company/${encodeURIComponent(r.company_id)}">${label}</a>`;
    return `<span class="freshness-company-plain" data-freshness-company="">${label}</span>`;
  }

  function freshnessDateHtml(r, i, base) {
    if (r.date) return `<span class="mono" data-pf="data/freshness.json" data-pd="${esc(base + "rows[" + i + "].date")}">${esc(r.date)}</span>`;
    return `<span class="mono freshness-muted">No date</span>`;
  }

  function freshnessAgeHtml(r, i, base) {
    if (r.age_days !== null && r.age_days !== undefined) return `<span data-pf="data/freshness.json" data-pd="${esc(base + "rows[" + i + "].age_days")}">${esc(r.age_days)}</span>`;
    return `<span class="freshness-muted">unknown</span>`;
  }

  function freshnessRow(r, i, base) {
    const p = (field) => esc(base + "rows[" + i + "]." + field);
    return `<tr class="freshness-row" data-freshness-row="${esc(r.id)}" data-freshness-status="${esc(r.status)}">
      <td class="fr-company">${freshnessCompanyLink(r, i, base)}</td>
      <td class="fr-kind">${esc(r.kind)}</td>
      <td class="fr-date">${freshnessDateHtml(r, i, base)}</td>
      <td class="fr-age">${freshnessAgeHtml(r, i, base)} days</td>
      <td class="fr-window"><span data-pf="data/freshness.json" data-pd="${p("window_days")}">${esc(r.window_days)}</span> days</td>
      <td class="fr-status"><span class="chip fresh-${esc(r.status)}">${esc(r.status)}</span></td>
      <td class="fr-source"><a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer"><span data-pf="data/freshness.json" data-pd="${p("source_title")}">${esc(r.source_title)}</span> ↗</a></td>
    </tr>`;
  }

  function freshnessRowsTable(tableId, rows, idxs, base) {
    return `<div class="table-wrap"><table class="freshness-table" id="${tableId}"><thead><tr>
      <th>Company</th><th>Kind</th><th>Date</th><th>Age</th><th>Window</th><th>Status</th><th>Source</th>
    </tr></thead><tbody>${idxs.map((i) => freshnessRow(rows[i], i, base)).join("")}</tbody></table></div>`;
  }

  function freshnessWindowTable() {
    return `<div class="table-wrap"><table class="freshness-table" id="freshness-window-table"><thead><tr>
      <th>Kind</th><th>Window (days)</th><th>Reason</th>
    </tr></thead><tbody>${D.freshness.window_table.map((win, idx) => `<tr data-freshness-kind="${esc(win.kind)}">
      <td><span data-pf="data/freshness.json" data-pd="window_table[${idx}].kind">${esc(win.kind)}</span></td>
      <td><span data-pf="data/freshness.json" data-pd="window_table[${idx}].days">${esc(win.days)}</span></td>
      <td><span data-pf="data/freshness.json" data-pd="window_table[${idx}].reason">${esc(win.reason)}</span></td>
    </tr>`).join("")}</tbody></table></div>`;
  }

  function viewFreshness() {
    const isPinned = !!(STATE.freshnessToday && D.freshness.pinned && STATE.freshnessToday === D.freshness.pinned.today);
    const F = isPinned ? D.freshness.pinned : D.freshness;
    const base = isPinned ? "pinned." : "";
    const rows = F.rows;
    const staleIdx = [];
    const unknownIdx = [];
    const datedIdx = [];
    rows.forEach((r, i) => {
      if (r.status === "stale") staleIdx.push(i);
      if (r.status === "unknown") unknownIdx.push(i);
      if (r.date) datedIdx.push(i);
    });
    datedIdx.sort((a, b) => rows[a].date < rows[b].date ? -1 : rows[a].date > rows[b].date ? 1 : (rows[a].id < rows[b].id ? -1 : 1));
    const oldestIdx = datedIdx.slice(0, D.freshness.oldest_limit);
    const nothingSentence = D.site.freshness_nothing_stale || "";
    const bandHtml = F.bands.map((b, idx) => `<div class="stat freshness-band" data-freshness-band="${esc(b.key)}"><div class="v"><span data-pf="data/freshness.json" data-pd="${base}bands[${idx}].count">${esc(b.count)}</span></div><div class="l"><span data-pf="data/freshness.json" data-pd="${base}bands[${idx}].label">${esc(b.label)}</span></div></div>`).join("");
    const statusLabels = { fresh: "Fresh", stale: "Stale", unknown: "Unknown" };
    const statusHtml = ["fresh", "stale", "unknown"].map((key) => `<div class="stat freshness-status fresh-${key}" data-freshness-status-card="${key}"><div class="v"><span data-pf="data/freshness.json" data-pd="${base}summary.status.${key}">${esc(F.summary.status[key])}</span></div><div class="l">${statusLabels[key]} rows</div></div>`).join("");
    let h = `<section class="freshness" data-view-section="freshness">
      <h1>Freshness</h1>
      <h2 class="freshness-count-head">Rows by age band</h2>
      <div class="stat-strip freshness-bands">${bandHtml}</div>
      <h2 class="freshness-count-head">Rows by status</h2>
      <div class="stat-strip freshness-statuses">${statusHtml}</div>`;
    if (isPinned) {
      h += `<p class="sub freshness-pin" id="freshness-pinned-note" data-freshness-pinned="true">Pinned no-stale scenario at <strong data-pf="data/freshness.json" data-pd="pinned.today">${esc(F.today)}</strong>. The default view uses today <strong data-pf="data/freshness.json" data-pd="today">${esc(D.freshness.today)}</strong>.</p>`;
    } else {
      h += `<p class="sub freshness-today">Ages are whole days from each row's own as-of date to <strong data-pf="data/freshness.json" data-pd="today">${esc(F.today)}</strong>. A row past its own kind's window is stale; a row with no date is unknown, and unknown is not stale.</p>`;
    }
    h += `<h2>Stale rows <span class="count"><span data-pf="data/freshness.json" data-pd="${base}summary.status.stale">${esc(F.summary.status.stale)}</span> stale</span></h2>`;
    if (staleIdx.length) {
      h += freshnessRowsTable("freshness-stale-table", rows, staleIdx, base);
    } else {
      h += `<div class="empty" id="freshness-nothing-stale" data-freshness-nothing-stale="true"><span data-pf="data/site.json" data-pd="freshness_nothing_stale">${esc(nothingSentence)}</span></div>`;
    }
    h += `<h2>Unknown rows <span class="count"><span data-pf="data/freshness.json" data-pd="${base}summary.status.unknown">${esc(F.summary.status.unknown)}</span> unknown</span></h2>`;
    if (unknownIdx.length) {
      h += freshnessRowsTable("freshness-unknown-table", rows, unknownIdx, base);
    } else {
      h += `<div class="empty">No row is missing a date; no unknown rows.</div>`;
    }
    h += `<h2>The <span data-pf="data/freshness.json" data-pd="oldest_limit">${esc(D.freshness.oldest_limit)}</span> oldest rows</h2>`;
    if (oldestIdx.length) {
      h += freshnessRowsTable("freshness-oldest-table", rows, oldestIdx, base);
    } else {
      h += `<div class="empty">No dated rows.</div>`;
    }
    h += `<h2>Refresh windows and reasons</h2>${freshnessWindowTable()}
      <p class="limits freshness-limits">Refresh windows match the overview limits line. A figure past its own window is stale; a figure with no date is unknown, and unknown is not stale.</p>
    </section>`;
    return h;
  }

  function viewOverview() {
    const checkedCount = D.assets.assets.filter((a) => (check(a.id) || {}).status === "checked").length;
    const commit = D.provenanceBuild && D.provenanceBuild.commit ? D.provenanceBuild.commit : "unknown";
    const commitBase = "https://github.com/TUTULEMAN/intl-smallcap-evidence-ledger/commit/";
    const companies = D.companies || [];
    return `<section class="overview" data-view-section="overview">
      <h1>Overview</h1>
      <p class="lead" id="overview-sentence" data-overview-sentence>${esc(D.site.overview_sentence || "")}</p>
      <div class="stat-strip">
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.length">${D.companies.length}</span></div><div class="l">Companies</div></div>
        <div class="stat"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.length">${D.evidence.rows.length}</span></div><div class="l">Evidence rows</div></div>
        <div class="stat"><div class="v"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${(D.ipo.rows || []).length}</span></div><div class="l">Pipeline rows</div></div>
        <div class="stat good"><div class="v"><span data-pf="data/physical_checks.json" data-pd="assets.checked_count">${checkedCount}</span> / <span data-pf="data/assets.geo.json" data-pd="assets.length">${D.assets.assets.length}</span></div><div class="l">Checked assets of registered total</div></div>
      </div>
      <div class="overview-meta">
        <span>As of <strong data-pf="data/site.json" data-pd="as_of">${esc(D.site.as_of)}</strong></span>
        <span>Build commit <a id="overview-build-commit-link" href="${commitBase}${esc(commit)}" target="_blank" rel="noopener noreferrer"><span id="overview-build-commit">${esc(commit)}</span></a></span>
      </div>
      <p class="limits" id="overview-limits" data-overview-limits>${esc(D.site.limits || "")}</p>
      <div class="overview-search">
        <label for="company-search">Search company by name or ticker</label>
        <form id="company-search-form" role="search">
          <input id="company-search" type="search" autocomplete="off" placeholder="Type a company name or ticker, then press Enter" aria-controls="company-search-results" aria-describedby="company-search-status">
          <button type="submit">Open company</button>
        </form>
        <div id="company-search-status" class="small" role="status" aria-live="polite"></div>
        <ul id="company-search-results" class="search-results" aria-label="Company search results"></ul>
      </div>
      <h2>Companies <span class="count"><span data-pf="data/companies.json" data-pd="companies.length">${companies.length}</span> company pages</span></h2>
      <div class="company-directory" id="company-directory">${companies.map((c) => `<a class="company-link" data-company-link="${esc(c.id)}" href="#company/${encodeURIComponent(c.id)}"><strong data-pf="data/companies.json" data-pd="${esc(coPath(c, "name"))}">${esc(c.name)}</strong> <span class="tick" data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span> <span class="loc" data-pf="data/companies.json" data-pd="${esc(coPath(c, "country"))}">${esc(c.country)}</span></a>`).join("")}</div>
    </section>`;
  }

  function companyEvidenceRow(r) {
    const p = (field) => esc(evPath(r, field));
    const link = `<a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer"><span data-pf="data/evidence.json" data-pd="${p("source_type")}">${esc(r.source_type)}</span> ↗</a>`;
    return `<div class="co-ev" data-evidence-id="${esc(r.id)}" data-evidence-date="${esc(r.date)}">
      <div class="co-ev-head">
        <span class="mono" data-pf="data/evidence.json" data-pd="${p("date")}">${esc(r.date)}</span>
        <span class="chip" data-pf="data/evidence.json" data-pd="${p("event_type")}">${esc(r.event_type)}</span>
        <span class="chip ${esc(r.thesis_effect)}">THESIS: <span data-pf="data/evidence.json" data-pd="${p("thesis_effect")}">${esc(String(r.thesis_effect || "").toUpperCase())}</span></span>
        <span class="mono">${esc(r.id)}</span>
      </div>
      <div class="ev-title" data-pf="data/evidence.json" data-pd="${p("title_original")}">${esc(r.title_original)}</div>
      <div class="ev-sum" data-pf="data/evidence.json" data-pd="${p("summary_en")}">${esc(r.summary_en)}</div>
      <div class="ev-mag">MAGNITUDE: <span data-pf="data/evidence.json" data-pd="${p("magnitude_text")}">${esc(r.magnitude_text)}</span></div>
      <div class="ev-foot">Source: ${link}${extraLinks(r)} · source URL <span class="mono">${esc(r.source_url)}</span></div>
    </div>`;
  }

  function companyPipelineHistory(c) {
    const rows = (D.ipo && Array.isArray(D.ipo.rows) ? D.ipo.rows : []).filter((r) => {
      if (!r || typeof r !== "object") return false;
      if (r.became_company_id === c.id) return true;
      return !!(c.from_pipeline_id && r.id === c.from_pipeline_id);
    });
    if (!rows.length) {
      return `<div class="empty" id="company-pipeline-empty" data-pipeline-count="0">No pipeline rows are linked to this company. A row would appear here when its became_company_id matches this company id or when the company names its from_pipeline_id.</div>`;
    }
    const cell = (r, field) => `<span data-pf="data/ipo_pipeline.json" data-pd="${esc(ipoPath(r, field))}">${esc(r[field] == null ? "" : r[field])}</span>`;
    return `<div class="table-wrap"><table class="company-pipeline" id="company-pipeline-table">
      <thead><tr><th>Pipeline row</th><th>State</th><th>Company</th><th>Exchange</th><th>Filing date</th><th>Size</th><th>Source</th></tr></thead>
      <tbody>${rows.map((r) => {
        const listed = r.became_company_id === c.id || (r.lifecycle_state && r.lifecycle_state !== "pipeline");
        return `<tr data-pipeline-id="${esc(r.id)}" data-pipeline-state="${listed ? "listed" : "pipeline"}">
          <td class="mono">${esc(r.id)}</td>
          <td><span class="chip">${listed ? "LISTED" : "PIPELINE"}</span> ${cell(r, "lifecycle_state")}${r.became_company_id ? ` → <a href="#company/${encodeURIComponent(r.became_company_id)}">${cell(r, "became_company_id")}</a>` : ""}</td>
          <td>${cell(r, "company")}</td>
          <td>${cell(r, "exchange")}</td>
          <td class="mono">${cell(r, "filing_date")}</td>
          <td>${cell(r, "size_text")}</td>
          <td><a href="${esc(r.source_url || "#")}" target="_blank" rel="noopener noreferrer">${cell(r, "source_title")} ↗</a><div class="small">${cell(r, "source_type")} · source date <span class="mono">${cell(r, "source_date")}</span></div></td>
        </tr>`;
      }).join("")}</tbody>
    </table></div>`;
  }

  function viewCompany(companyId) {
    const c = company(companyId);
    if (!c) return viewCompanyNotFound(companyId);
    const rows = D.evidence.rows.filter((r) => r.company_id === c.id);
    const assets = (c.assets || []).map((id) => asset(id)).filter(Boolean);
    const ident = (field) => `<span data-pf="data/companies.json" data-pd="${esc(coPath(c, field))}">${esc(c[field] == null ? "" : c[field])}</span>`;
    const pipelineCount = (D.ipo && Array.isArray(D.ipo.rows) ? D.ipo.rows : []).filter((r) => r && (r.became_company_id === c.id || (c.from_pipeline_id && r.id === c.from_pipeline_id))).length;
    return `<section class="company-page" data-company-id="${esc(c.id)}" data-company-view="company">
      <div class="company-head">
        <a class="back-link" href="#overview" id="company-back-link">← Back to overview</a>
        <h1><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "name"))}">${esc(c.name)}</span></h1>
        <div class="company-identity" id="company-identity">
          <strong>${ident("name")}</strong>${c.local_name ? ` · <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "local_name"))}">${esc(c.local_name)}</span>` : ""} · ticker ${ident("ticker")} · ${ident("exchange")} · ${ident("country")} · ${ident("region")} · ${ident("sector")} · lifecycle ${ident("lifecycle")} · universe state ${ident("lifecycle_state")}
        </div>
      </div>
      <div class="stat-strip">
        <div class="stat"><div class="v"><span id="company-evidence-count" data-company-evidence-count="${rows.length}" title="Counted from data/evidence.json rows where company_id is ${esc(c.id)}">${rows.length}</span></div><div class="l">Evidence rows shown</div></div>
        <div class="stat"><div class="v"><span id="company-asset-count" data-company-asset-count="${assets.length}">${assets.length}</span></div><div class="l">Registered physical assets</div></div>
        <div class="stat"><div class="v"><span id="company-pipeline-count" data-company-pipeline-count="${pipelineCount}">${pipelineCount}</span></div><div class="l">Linked pipeline rows</div></div>
      </div>
      <h2>Evidence rows <span class="count"><span id="company-row-count" data-company-row-count="${rows.length}">${rows.length}</span> rows shown</span></h2>
      <div class="small" id="company-count-note">Count of rows shown: <span id="company-row-count-inline">${rows.length}</span>, counted from data/evidence.json rows where company_id is <span class="mono">${esc(c.id)}</span>.</div>
      ${rows.length ? `<div class="company-evidence-list" id="company-evidence-list">${rows.map(companyEvidenceRow).join("")}</div>` : `<div class="empty" id="company-evidence-empty">No evidence rows appear for this company in data/evidence.json.</div>`}
      <h2>Physical assets <span class="count">${assets.length} registered</span></h2>
      ${assets.length ? `<div class="asset-grid company-assets" id="company-assets">${assets.map(assetCard).join("")}</div>` : `<div class="empty" id="company-assets-empty">No physical assets are registered for this company.</div>`}
      <h2>Pipeline history <span class="count">${pipelineCount} linked</span></h2>
      ${companyPipelineHistory(c)}
    </section>`;
  }

  function viewCompanyNotFound(companyId) {
    return `<section class="company-page not-found" data-company-not-found="${esc(companyId)}" data-company-view="not-found">
      <a class="back-link" href="#overview">← Back to overview</a>
      <h1>Company not found</h1>
      <div class="empty" id="company-not-found">No company matches “${esc(companyId)}”. No company in this ledger has that id; choose a company from the overview or search by name.</div>
    </section>`;
  }

  function viewChanged() {
    const news = withScore(newRows());
    const rows = D.evidence.rows;
    const physChecked = D.assets.assets.filter((a) => (check(a.id) || {}).status === "checked").length;
    const countries = Array.from(new Set(D.companies.map((c) => c.country)));
    const decNew = Array.from(new Set(news.flatMap((r) => r.decisions)));
    const totalRows = rows.length;

    let h = `<h1>What changed since the last review</h1>
    <p class="sub">Review window: <strong data-pf="data/evidence.json" data-pd="last_review_date">${esc(D.evidence.last_review_date)}</strong> to <strong data-pf="data/site.json" data-pd="as_of">${esc(D.site.as_of)}</strong>.
    Next Monday review pack: <strong data-pf="data/site.json" data-pd="next_review_label">${esc(D.site.next_review_label)}</strong>.
    This screen ranks the evidence rows filed after the last review and the physical-reality checks run today.</p>`;

    h += `<div class="stat-strip">
      <div class="stat"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.new_since_last_review.length">${news.length}</span></div><div class="l">New evidence rows since <span data-pf="data/evidence.json" data-pd="last_review_date">${esc(D.evidence.last_review_date)}</span></div></div>
      <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.length">${D.companies.length}</span></div><div class="l">Companies in starter universe</div></div>
      <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.countries.length">${countries.length}</span></div><div class="l">Countries covered</div></div>
      <div class="stat"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.length">${totalRows}</span></div><div class="l">Cited evidence rows in total</div></div>
      <div class="stat good"><div class="v"><span data-pf="data/physical_checks.json" data-pd="assets.checked_count">${physChecked}</span>/<span data-pf="data/assets.geo.json" data-pd="assets.length">${D.assets.assets.length}</span></div><div class="l">Registered assets with free Sentinel-2 scenes within about 650 m of a recorded point (last 90 days)</div></div>
      <div class="stat warn"><div class="v"><span data-pf="data/physical_checks.json" data-pd="physical_changes_claimed">${D.checks.physical_changes_claimed}</span></div><div class="l">Physical changes claimed (change analysis not run)</div></div>
    </div>`;

    h += `<h2>New evidence rows ranked <span class="count"><span data-pf="data/evidence.json" data-pd="rows.new_since_last_review.length">${news.length}</span> rows · ${esc(decNew.join(" / "))}</span></h2>`;
    if (!news.length) {
      h += `<div class="empty">No new evidence rows since ${esc(D.evidence.last_review_date)}.</div>`;
    } else {
      h += `<div class="rank-list">${news.map((r, i) => rankCard(r, i)).join("")}</div>`;
    }

    h += `<h2>Physical reality checks run on <span data-pf="data/site.json" data-pd="as_of">${esc(D.site.as_of)}</span></h2>
    <div class="panel">
      <div class="note" data-pf="data/physical_checks.json" data-pd="method">${esc(D.checks.method)}</div>
      <div class="note" style="margin-top:6px">Result: <strong><span data-pf="data/physical_checks.json" data-pd="assets.checked_count">${physChecked}</span> of <span data-pf="data/assets.geo.json" data-pd="assets.length">${D.assets.assets.length}</span></strong> registered assets have free Sentinel-2 L2A scenes within about 650 m of a recorded point in the last 90 days. The point source is named on each card: OpenStreetMap Nominatim, an official site map, public map place data, Global Energy Monitor wiki, GLEIF or a Géorisques regulator record. It is not the plant polygon for every asset.
      <strong>No change detection was run. No physical change is claimed on this screen.</strong> See the Physical Reality view for each asset.</div>
    </div>`;

    h += `<h2>Still missing this period</h2>
    <div class="panel">
      <ul style="margin:0 0 0 16px;padding:0">
        <li><strong>Trim inputs not checked:</strong> price-versus-evidence gap, local retail attention and crowding are not pulled. Trim rows here come from filed capital-return events only.</li>
        <li><strong>Free float not checked</strong> for most names. Where a magnitude is stated versus free float, the free float source is a third-party page and is marked as such.</li>
        <li><strong>Reporting calendar: not enough data.</strong> No verified upcoming results dates in this starter set.</li>
        <li><strong>Physical change: not checked.</strong> Only archive scene availability was checked. Cloud cover and revisit limits apply.</li>
        <li><strong>Market cap not verified</strong> for Ponsse and Danieli. Shown as <em>not verified</em>, not estimated.</li>
      </ul>
    </div>`;
    return h;
  }

  function viewDecision(key) {
    const def = DECISIONS.find((d) => d.key === key);
    const rows = withScore(D.evidence.rows.filter((r) => (r.decisions || []).includes(key)));
    const cos = Array.from(new Set(rows.map((r) => r.company_id))).map(company);
    let h = `<h1>Decision view: ${esc(key)}</h1>
    <p class="sub"><strong>Question the system answers:</strong> ${esc(def.q)}</p>`;

    h += `<div class="stat-strip">
      <div class="stat"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.length">${rows.length}</span></div><div class="l">Evidence rows touching ${esc(key)}</div></div>
      <div class="stat"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.companies.length">${cos.length}</span></div><div class="l">Companies touched</div></div>
      <div class="stat"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.new.length">${rows.filter((r) => r.date > D.evidence.last_review_date).length}</span></div><div class="l">Rows new since last review</div></div>
      <div class="stat ${rows.filter((r) => r.thesis_effect === "breaks").length ? "bad" : ""}"><div class="v"><span data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.breaks.length">${rows.filter((r) => r.thesis_effect === "breaks").length}</span></div><div class="l">Rows that break a thesis line</div></div>
    </div>`;

    if (key === "Trim") {
      h += `<div class="panel"><div class="note warn"><strong>Missing data warning.</strong> The Trim question depends on price versus evidence, local retail attention and position liquidity. This starter set has <strong>no verified price, attention or liquidity feed</strong> (free data only, not checked). The rows below are filed capital-return signals that touch Trim; they are not a complete Trim screen.</div></div>`;
    }
    if (key === "Enter") {
      h += `<div class="panel"><div class="note"><strong>Enter coverage:</strong> this tool shows evidence that touches the Enter question. Valuation, the three-year bear and base return test and price zones are <em>not checked</em>: the portfolio manager owns those assumptions and no target price is shown.</div></div>`;
    }
    if (key === "Hold") {
      h += `<div class="panel"><div class="note">Hold combines quality persistence, reinvention, capital allocation and minority treatment. Quality scores are <em>not computed</em> in this tool; each row below is filed evidence a reviewer can read at the source.</div></div>`;
    }

    h += `<h2>Evidence rows touching ${esc(key)} <span class="count" data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.length">${rows.length}</span></h2>`;
    if (!rows.length) {
      h += `<div class="empty">No cited evidence rows touch ${esc(key)} in this starter set.</div>`;
    } else {
      h += `<div class="rank-list">${rows.map((r) => rankCard(r)).join("")}</div>`;
    }

    if (cos.length) {
      h += `<h2>Companies touched</h2><div class="table-wrap"><table><thead><tr>
        <th>Company</th><th>Ticker</th><th>Country</th><th>Sector</th><th>Rows</th><th>Confirm / break / watch</th></tr></thead><tbody>`;
      cos.forEach((c) => {
        const cr = rows.filter((r) => r.company_id === c.id);
        const cf = cr.filter((r) => r.thesis_effect === "confirms").length;
        const br = cr.filter((r) => r.thesis_effect === "breaks").length;
        const wa = cr.filter((r) => r.thesis_effect === "watch").length;
        h += `<tr><td><span class="co">${esc(c.name)}</span></td><td class="num" data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</td><td>${esc(c.country)}</td><td>${esc(c.sector)}</td><td class="num" data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.companies.${esc(c.id)}.length">${cr.length}</td>
          <td class="num"><span class="chip confirms" data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.companies.${esc(c.id)}.confirms.length">${cf} confirm</span> <span class="chip breaks" data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.companies.${esc(c.id)}.breaks.length">${br} break</span> <span class="chip watch" data-pf="data/evidence.json" data-pd="rows.decisions.${esc(key)}.companies.${esc(c.id)}.watch.length">${wa} watch</span></td></tr>`;
      });
      h += `</tbody></table></div>`;
    }
    return h;
  }

  function filterSlug(value) {
    return String(value == null ? "" : value).toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  }

  function ledgerFilterField(decision, country, text, rows) {
    const hasText = Boolean(String(text == null ? "" : text).trim());
    const d = decision || "All";
    const c = country || "All";
    if (d === "All" && c === "All" && !hasText) return "rows.visible.length";
    if (d !== "All" && c === "All" && !hasText) return "rows.decisions." + d + ".length";
    const parts = ["rows", "filters"];
    if (d !== "All") parts.push("decision", d);
    if (c !== "All") parts.push("country", filterSlug(c));
    if (hasText) {
      const ids = Array.from(new Set(rows.map((r) => r.id))).sort().map((id) => String(id).toLowerCase());
      parts.push("text", ids.length ? ids.join("-") : "none");
    }
    parts.push("length");
    return parts.join(".");
  }

  function ledgerRows() {
    const L = STATE.ledger;
    const activeCompany = (id) => { const c = company(id); return !c || c.lifecycle_state !== "exited"; };
    let rows = withScore(D.evidence.rows.filter((r) => activeCompany(r.company_id)));
    if (L.decision !== "All") rows = rows.filter((r) => (r.decisions || []).includes(L.decision));
    if (L.country !== "All") rows = rows.filter((r) => company(r.company_id).country === L.country);
    if (L.text.trim()) {
      const q = L.text.trim().toLowerCase();
      rows = rows.filter((r) => {
        const c = company(r.company_id);
        return [c.name, c.ticker, c.sector, r.event_type, r.category, r.summary_en, r.magnitude_text, c.country, c.exchange].join(" ").toLowerCase().includes(q);
      });
    }
    if (L.sort !== "_score") {
      rows.sort((a, b) => {
        let va = L.sort === "company" ? company(a.company_id).name : a[L.sort];
        let vb = L.sort === "company" ? company(b.company_id).name : b[L.sort];
        if (L.sort === "decision") { va = a.decisions[0]; vb = b.decisions[0]; }
        if (L.sort === "confidence") { va = { High: 3, Medium: 2, Low: 1 }[a.confidence]; vb = { High: 3, Medium: 2, Low: 1 }[b.confidence]; }
        if (va < vb) return -1 * L.dir;
        if (va > vb) return 1 * L.dir;
        return 0;
      });
    }
    return rows;
  }

  function viewLedger() {
    const L = STATE.ledger;
    const rows = ledgerRows();
    const countMeta = { field: ledgerFilterField(L.decision, L.country, L.text, rows) };
    const countries = Array.from(new Set(D.companies.map((c) => c.country))).sort();
    let h = `<h1>Evidence Ledger</h1>
    <p class="sub">Starter set of <span data-pf="data/evidence.json" data-pd="rows.length">${D.evidence.rows.length}</span> cited rows across <span data-pf="data/companies.json" data-pd="companies.universe.length">${D.companies.filter((c) => c.lifecycle_state === "in-universe").length}</span> international small-cap companies.
    Each row: company, country, event, date, magnitude versus shares outstanding / free float / market cap, source link to the primary filing or notice, confidence, and the decision it touches.
    Magnitudes marked <em>derived</em> use only numbers stated in the cited sources; the inputs are in the magnitude text.
    Rows with no traceable magnitude say <em>not enough data</em>.</p>`;

    h += `<div class="filters">
      <label>Decision <select id="f-dec"><option value="All">All decisions</option>${DECISIONS.map((d) => `<option ${L.decision === d.key ? "selected" : ""}>${d.key}</option>`).join("")}</select></label>
      <label>Country <select id="f-country"><option value="All">All countries</option>${countries.map((c) => `<option ${L.country === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></label>
      <label>Search <input id="f-text" type="search" placeholder="company, sector, event, text…" value="${esc(L.text)}"></label>
      <span class="small">Showing <strong data-pf="data/evidence.json" data-pd="${esc(countMeta.field)}">${rows.length}</strong> of <span data-pf="data/evidence.json" data-pd="rows.length">${D.evidence.rows.length}</span> rows. Click a column header to sort.</span>
    </div>`;

    h += `<div class="table-wrap"><table><thead><tr>
      <th data-sort="date">Date</th><th data-sort="company">Company</th><th>Country</th><th data-sort="event_type">Event</th>
      <th>Magnitude vs float / market cap</th><th data-sort="decision">Decision</th><th data-sort="confidence">Confidence</th><th>Thesis</th><th>Primary source</th></tr></thead><tbody>`;
    rows.forEach((r) => {
      const c = company(r.company_id);
      h += `<tr data-row="${esc(r.id)}">
        <td class="date" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date"))}">${esc(r.date)}${r.date > D.evidence.last_review_date ? '<br><span class="chip new">NEW</span>' : ""}</td>
        <td><span class="co">${esc(c.name)}</span><br><span class="loc"><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span> · <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "exchange"))}">${esc(c.exchange)}</span></span></td>
        <td>${esc(c.country)}</td>
        <td class="sum"><strong data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc(r.event_type)}</strong><br><span class="small" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "title_original"))}">${esc(r.title_original)}</span><br><span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "summary_en"))}">${esc(r.summary_en)}</span></td>
        <td class="num" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "magnitude_text"))}" style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text)}</td>
        <td class="num">${(r.decisions || []).map((d) => `<span class="chip dec">${esc(d)}</span>`).join(" ")}</td>
        <td class="num"><span class="chip ${r.confidence === "High" ? "high" : r.confidence === "Medium" ? "med" : "low"}">${esc(r.confidence)}</span><br><span class="small" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "confidence_note"))}">${esc(r.confidence_note)}</span></td>
        <td class="num"><span class="chip ${r.thesis_effect}">${esc(r.thesis_effect)}</span></td>
        <td class="src">${sourceLink(r)}<br><span class="small src-url" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "source_url"))}">${esc(r.source_url)}</span></td>
      </tr>`;
    });
    h += `</tbody></table></div>`;
    if (!rows.length) h += `<div class="empty">No rows match these filters. Change a filter or clear the search to see more rows.</div>`;
    return h;
  }

  function viewContracts() {
    let h = `<h1>Thesis contracts</h1>
    <p class="sub">One card per company: the thesis in one line, the kill criteria agreed in advance, and the evidence rows that confirm, break or watch the thesis.
    Neutral research language only. These are research notes, not recommendations and not target prices.</p>
    <div class="contracts">`;
    D.companies.forEach((c) => {
      const rows = D.evidence.rows.filter((r) => r.company_id === c.id).sort((a, b) => (a.date < b.date ? 1 : -1));
      const cf = rows.filter((r) => r.thesis_effect === "confirms");
      const br = rows.filter((r) => r.thesis_effect === "breaks");
      const wa = rows.filter((r) => r.thesis_effect === "watch");
      const hasCheckedPhysical = c.assets.some((aid) => (check(aid) || {}).status === "checked");
      const assetBits = c.assets.map((aid) => {
        const a = asset(aid), ch = check(aid) || {};
        const st = ch.status === "checked" ? `free Sentinel-2 scenes available (${ch.stac.count_capped === true ? "at least " : ""}<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(aid, "stac.scenes_in_window"))}">${ch.stac.scenes_in_window}</span> in 90 days)` : "asset registered, no free image check yet";
        return `<span data-pf="data/assets.geo.json" data-pd="${esc(asPath(a, "name"))}">${esc(a.name)}</span>: ${st}`;
      });
      const linkRow = (r) => `<div class="ev-link"><span class="d" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date"))}">${esc(r.date)}</span><span class="chip ${r.thesis_effect}">${esc(r.thesis_effect)}</span><span><span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc(r.event_type)}</span>. <span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "magnitude_text"))}">${esc(r.magnitude_text)}</span> <a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">source ↗</a>${extraLinks(r)}</span></div>`;
      h += `<div class="contract">
        <div class="contract-top">
          <div><h3>${esc(c.name)}</h3><div class="meta"><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span> · <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "exchange"))}">${esc(c.exchange)}</span> · ${esc(c.country)} · ${esc(c.sector)} · lifecycle: ${esc(c.lifecycle)} · universe state: <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "lifecycle_state"))}">${esc(c.lifecycle_state)}</span>${c.from_pipeline_id ? ` · from pipeline: <a href="#pipeline"><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "from_pipeline_id"))}">${esc(c.from_pipeline_id)}</span></a>` : ""}</div></div>
          <div>${rows.map((r) => `<span class="chip ${r.thesis_effect}">${esc(r.thesis_effect)}</span>`).slice(0, 4).join(" ")}</div>
        </div>
        <div class="thesis"><strong>Thesis:</strong> <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "thesis"))}">${esc(c.thesis)}</span></div>
        <h3 style="margin-top:8px">Kill criteria</h3>
        <ul>${c.kill_criteria.map((k, ki) => `<li data-pf="data/companies.json" data-pd="${esc(coPath(c, "kill_criteria[" + ki + "]"))}">${esc(k)}</li>`).join("")}</ul>
        <h3>Evidence that confirms (<span data-pf="data/evidence.json" data-pd="rows.companies.${esc(c.id)}.confirms.length">${cf.length}</span>)</h3>
        ${cf.length ? cf.map(linkRow).join("") : '<div class="small">None in the starter set.</div>'}
        <h3>Evidence that breaks or challenges (<span data-pf="data/evidence.json" data-pd="rows.companies.${esc(c.id)}.breaks.length">${br.length}</span>)</h3>
        ${br.length ? br.map(linkRow).join("") : '<div class="small">None in the starter set.</div>'}
        <h3>Watch items (<span data-pf="data/evidence.json" data-pd="rows.companies.${esc(c.id)}.watch.length">${wa.length}</span>)</h3>
        ${wa.length ? wa.map(linkRow).join("") : '<div class="small">None in the starter set.</div>'}
        <div class="kv">
          <span>Market cap: <b>${c.market_cap.value ? `<span data-pf="data/companies.json" data-pd="${esc(coPath(c, "market_cap.value"))}">${esc(c.market_cap.value)}</span> <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "market_cap.unit"))}">${esc(c.market_cap.unit)}</span> at <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "market_cap.as_of"))}">${esc(c.market_cap.as_of)}</span>` : "not verified"}</b>${/^derived\b/i.test(c.market_cap.note || "") || /\(derived\)/i.test(c.market_cap.value || "") ? ' <span class="chip derived-label">derived</span>' : ""}${c.market_cap.note ? ` (<span data-pf="data/companies.json" data-pd="${esc(coPath(c, "market_cap.note"))}">${esc(c.market_cap.note)}</span>)` : ""}</span>
          <span>Free float: <b>${c.free_float.value ? `<span data-pf="data/companies.json" data-pd="${esc(coPath(c, "free_float.value"))}">${esc(c.free_float.value)}</span>` : "not checked"}</b>${/^derived\b/i.test(c.free_float.note || "") || /\(derived\)/i.test(c.free_float.value || "") ? ' <span class="chip derived-label">derived</span>' : ""}${c.free_float.note ? ` (<span data-pf="data/companies.json" data-pd="${esc(coPath(c, "free_float.note"))}">${esc(c.free_float.note)}</span>)` : ""}</span>
        </div>
        <div class="kv"><span>Physical assets: <b>${assetBits.join("; ")}</b></span></div>
        ${hasCheckedPhysical ? "" : '<div class="note">No physical check for this name yet. This view covers registered assets only.</div>'}
        <div class="kv"><span>Next review: <b><span data-pf="data/site.json" data-pd="next_review_label">${esc(D.site.next_review_label)}</span></b></span></div>
      </div>`;
    });
    h += `</div>`;
    return h;
  }

  function viewMonday() {
    const rows = D.evidence.rows;
    const news = withScore(newRows());
    const enterIdea = withScore(rows.filter((r) => (r.decisions || []).includes("Enter")));
    const breaks = rows.filter((r) => r.thesis_effect === "breaks");
    const byCountry = {}, bySector = {}, byLife = {};
    D.companies.forEach((c) => {
      byCountry[c.country] = (byCountry[c.country] || 0) + 1;
      byLife[c.lifecycle] = (byLife[c.lifecycle] || 0) + 1;
      const s = c.sector.split(/[,(]/)[0].trim();
      bySector[s] = (bySector[s] || 0) + 1;
    });
    const kv = (obj, group) => Object.keys(obj).sort((a, b) => obj[b] - obj[a]).map((k) => `<tr><td>${esc(k)}</td><td class="num" data-pf="data/companies.json" data-pd="companies.count_by_${group}.${esc(k)}.length">${obj[k]}</td></tr>`).join("");
    const physChecked = D.assets.assets.filter((a) => (check(a.id) || {}).status === "checked");
    const top3 = physChecked.slice().sort((a, b) => {
      const sa = check(a.id).stac, sb = check(b.id).stac;
      const da = sa.lowest_cloud_scene ? sa.lowest_cloud_scene.datetime : "";
      const db = sb.lowest_cloud_scene ? sb.lowest_cloud_scene.datetime : "";
      return db < da ? -1 : db > da ? 1 : 0;
    }).slice(0, 3);
    const newCos = new Set(news.map((r) => r.company_id));
    const newCountries = new Set(news.map((r) => company(r.company_id).country));

    let h = `<div class="pack">
      <div class="pack-head">
        <div><h1>Monday review pack</h1>
        <div class="small">Review date: <strong data-pf="data/site.json" data-pd="next_review_label">${esc(D.site.next_review_label)}</strong> · auto-drafted from the Evidence Ledger · window since <strong data-pf="data/evidence.json" data-pd="last_review_date">${esc(D.evidence.last_review_date)}</strong></div></div>
        <div><span class="pill warn">OPEN SOURCE · NOT INVESTMENT ADVICE</span> <span class="pill">MIT LICENSED</span></div>
      </div>

      <div class="pack-sec"><h2><span class="no">01</span>Review window and coverage</h2>
        <div class="note"><span data-pf="data/companies.json" data-pd="companies.length">${D.companies.length}</span> companies across <span data-pf="data/companies.json" data-pd="companies.countries.length">${Object.keys(byCountry).length}</span> countries (${Object.keys(byCountry).sort().join(", ")}).
        <span data-pf="data/evidence.json" data-pd="rows.length">${rows.length}</span> cited evidence rows. <strong data-pf="data/evidence.json" data-pd="rows.new_since_last_review.length">${news.length}</strong> new evidence rows since <span data-pf="data/evidence.json" data-pd="last_review_date">${esc(D.evidence.last_review_date)}</span>, touching <strong data-pf="data/evidence.json" data-pd="rows.new_since_last_review.companies.length">${newCos.size}</strong> companies
        (${Array.from(newCos).map((id) => esc(company(id).name)).join(", ")}) and <span data-pf="data/evidence.json" data-pd="rows.new_since_last_review.countries.length">${newCountries.size}</span> countries (${Array.from(newCountries).join(", ")}).</div>
      </div>

      <div class="pack-sec"><h2><span class="no">02</span>Exposures (starter universe, not a portfolio)</h2>
        <div class="grid2">
          <div><h3>By country</h3><table class="mini-table"><thead><tr><th>Country</th><th class="num">Names</th></tr></thead><tbody>${kv(byCountry, "country")}</tbody></table></div>
          <div><h3>By lifecycle stage</h3><table class="mini-table"><thead><tr><th>Stage</th><th class="num">Names</th></tr></thead><tbody>${kv(byLife, "lifecycle")}</tbody></table></div>
        </div>
        <div class="small" style="margin-top:6px">No portfolio weights, position sizes or prices are shown: this tool has <em>no position data and no price feed</em>. Exposures are counts of the starter universe only.</div>
      </div>

      <div class="pack-sec"><h2><span class="no">03</span>Holdings evidence changes (new since <span data-pf="data/evidence.json" data-pd="last_review_date">${esc(D.evidence.last_review_date)}</span>)</h2>
        ${news.length ? `<div class="rank-list">${news.map((r, i) => rankCard(r, i)).join("")}</div>` : '<div class="empty">No new evidence rows in this window.</div>'}
      </div>

      <div class="pack-sec"><h2><span class="no">04</span>Trends versus noise</h2>
        <div class="note">Trends that repeat across names: <strong>guidance credibility risk</strong> (<span data-pf="data/evidence.json" data-pd="rows.breaks.guidance_credibility.length">${breaks.filter((r) => r.category === "Guidance credibility").length}</span> break rows: Heidelberg, Wacker Neuson, Ponsse),
        <strong>buyback execution and cancellation</strong> (Nittetsu, Nippon Soda, Bekaert, Young Poong), and
        <strong>controlling-holder and treasury-share treatment</strong> (Taekwang, Dongkuk, Danieli).
        Single-name noise, not treated as a trend: the Nippon Soda contractor accident (no quantified financial impact reported) is a watch item only.
        A trend is asserted only where at least two independent companies file the same evidence type in this set.</div>
      </div>

      <div class="pack-sec"><h2><span class="no">05</span>Reporting calendar</h2>
        <div class="note warn">Not enough data. No verified upcoming results or filing dates are stored in this starter set. Marked missing, not guessed.</div>
      </div>

      <div class="pack-sec"><h2><span class="no">06</span>Idea pipeline: Enter research candidates</h2>
        <div class="note">Evidence touching the Enter question, ranked. Valuation, entry price ladder and three-year bear/base return are <em>not checked</em> (portfolio manager owns assumptions).</div>
        <table class="mini-table"><thead><tr><th>Company</th><th>Country</th><th>Evidence touching Enter</th><th>Date</th><th>Thesis</th></tr></thead><tbody>
        ${Array.from(new Set(enterIdea.map((r) => r.company_id))).map((id) => {
          const c = company(id); const rs = enterIdea.filter((r) => r.company_id === id);
          return `<tr><td><strong>${esc(c.name)}</strong> <span class="loc">(<span data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span>)</span></td><td>${esc(c.country)}</td><td>${rs.map((r) => `<span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc(r.event_type)}</span>`).join("; ")}</td><td class="num">${rs.map((r) => `<span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date"))}">${esc(r.date)}</span>`).join(", ")}</td><td><span class="chip ${rs[0].thesis_effect}">${esc(rs[0].thesis_effect)}</span></td></tr>`;
        }).join("")}
        </tbody></table>
      </div>

      <div class="pack-sec"><h2><span class="no">07</span>Top three physical-evidence cards (availability only)</h2>
        <div class="note warn">No physical change is claimed. Each card states only that free Sentinel-2 L2A scenes exist over the registered asset and shows the scene identifiers. Change detection has not been run.</div>
        <div class="asset-grid" style="margin-top:8px">${top3.map((a) => assetCard(a)).join("")}</div>
      </div>

      <div class="pack-sec"><h2><span class="no">08</span>Decision journal</h2>
        <div class="note">Not started. No portfolio-manager triage has been recorded. In the live loop each item is marked useful, noise, already knew, or acted, with the evidence link and date.</div>
      </div>

      <div class="pack-sec"><h2><span class="no">09</span>Read-across: peer and theme signposts</h2>
        <div class="note">Guidance cuts cluster in European industrial small caps in this set (Heidelberg, Wacker Neuson, Ponsse). Steel names show two different signals: Bekaert returns cash through a cancellation buyback, while Salzgitter ended takeover talks and relies on the P28 savings programme.
        Korea pairs show controlling-holder buying (Dongkuk) against treasury-share treatment risk (Taekwang). Read-across is a research prompt, not a conclusion.</div>
      </div>
    </div>`;
    return h;
  }

  function viewExceptions() {
    const items = withScore(newRows()).slice(0, 5);
    let h = `<h1>Daily exception list</h1>
    <p class="sub">Maximum five items. Only rows filed after the last review (<span data-pf="data/evidence.json" data-pd="last_review_date">${esc(D.evidence.last_review_date)}</span>) are eligible, ranked by recency, materiality, confidence and thesis effect.
    Silence is a feature for a patient holder: if nothing new is filed, the list stays empty.</p>`;
    if (!items.length) {
      h += `<div class="empty">No exceptions today. No evidence row is newer than the last review.</div>`;
      return h;
    }
    h += `<div class="exc rank-list">${items.map((r, i) => {
      const c = company(r.company_id);
      const cur = STATE.triage[r.id];
      const btn = (k) => `<button data-triage="${r.id}" data-val="${k}" class="${cur === k ? "on" : ""}">${k}</button>`;
      return `<div class="rank-card expanded" draggable="true" data-row="${esc(r.id)}">
        <div class="rank-num">${String(i + 1).padStart(2, "0")}</div>
        <div>
          <div class="rank-head">
            <span class="co">${esc(c.name)}</span><span class="tick"><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span> · <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "country"))}">${esc(c.country)}</span></span>
            <span class="chip" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc(r.event_type)}</span>
            ${(r.decisions || []).map((d) => `<span class="chip dec">${esc(d)}</span>`).join(" ")}
            <span class="score" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "rank_score"))}" title="Composite rank score: recency 45%, materiality 35%, confidence 10%, thesis effect 10%">σ ${r._score.toFixed(2)}</span>
            ${signalBars(r._score)}
          </div>
          <div class="ev-sum" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "summary_en"))}">${esc(r.summary_en)}</div>
          <div class="ev-mag">MAGNITUDE: <span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "magnitude_text"))}">${esc(r.magnitude_text)}</span></div>
          <div class="ev-foot">
            <span class="mono"><span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date"))}">${esc(r.date)}</span> · <span data-pf="data/evidence.json" data-pd="${esc(evPath(r, "date_as_of"))}">${esc(r.date_as_of)}</span></span>
            ${chipsForRow(r)}
            ${sourceLink(r)}
          </div>
          <div class="triage" aria-label="Triage">
            <span class="small" style="align-self:center">Triage (not saved, nothing sent):</span>
            ${btn("useful")}${btn("noise")}${btn("already knew")}${btn("acted")}
          </div>
        </div>
      </div>`;
    }).join("")}</div>
    <div class="panel" style="margin-top:12px"><div class="note">Triage buttons work in this browser tab only. This tool has no server and stores no decision journal. A real deployment would record the triage, reason, evidence link and date.</div></div>`;
    return h;
  }

  function assetCard(a) {
    const c = company(a.company_id);
    const ch = check(a.id) || { status: "not_geocoded" };
    const cls = ch.status === "checked" ? "checked" : "miss";
    let obs;
    if (ch.status === "checked") {
      const s = ch.stac;
      const latest = s.latest_scene || {};
      const low = s.lowest_cloud_scene;
      const coords = `<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "lat"))}">${ch.lat.toFixed(4)}</span>, <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "lon"))}">${ch.lon.toFixed(4)}</span>`;
      const pointSrc = ch.point_source || (ch.geocoded ? ch.geocoded.source : "source noted in the registry");
      const pointField = ch.point_source ? "point_source" : (ch.geocoded && ch.geocoded.source ? "geocoded.source" : "");
      const pointHtml = pointField ? `<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, pointField))}">${esc(pointSrc)}</span>` : esc(pointSrc);
      const matchedHtml = ch.geocoded && ch.geocoded.matched ? `<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "geocoded.matched"))}">${esc(ch.geocoded.matched)}</span>` : "";
      const geoNote = ch.geocoded ? `Point source: ${pointHtml} (street, locality or site centroid, not the plant polygon): ${matchedHtml}.` : `Point source: ${pointHtml} (not the plant polygon for every asset).`;
      const months = Array.isArray(s.monthly) ? s.monthly : [];
      const maxScenes = Math.max(1, ...months.map((m) => Number(m.scenes) || 0));
      const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
      const strip = months.map((m, i) => {
        const total = Number(m.scenes) || 0;
        const clear = Number(m.clear_scenes) || 0;
        const totalH = Math.round(total / maxScenes * 100);
        const clearH = Math.round(clear / maxScenes * 100);
        const title = `${m.month}: ${total} scenes, ${clear} clear scenes` + (m.latest_clear_date ? `, latest clear ${m.latest_clear_date}` : "");
        return `<div class="pf-month" data-month="${esc(m.month)}" data-scenes="${esc(total)}" data-clear="${esc(clear)}" title="${esc(title)}"><div class="pf-pair"><i class="pf-total" style="height:${totalH}%"></i><i class="pf-clear" style="height:${clearH}%"></i></div><span class="pf-ml">${esc(monthNames[i] || "")}</span></div>`;
      }).join("");
      const latestClear = s.latest_clear_date;
      const monthDetails = `<details class="pf-months" data-pf-asset="${esc(a.id)}">
        <summary>Monthly strip: scenes vs clear scenes · latest clear ${latestClear ? `<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.latest_clear_date"))}">${esc(latestClear)}</span>` : "none in the window"}</summary>
        <div class="pf-strip" role="img" aria-label="Monthly Sentinel-2 scenes and clear scenes for ${esc(a.name)}">${strip}</div>
        <div class="pf-legend"><span><i class="pf-key pf-key-total"></i>scenes</span><span><i class="pf-key pf-key-clear"></i>clear scenes</span><span class="pf-src">Source: <a href="${esc(a.source)}" target="_blank" rel="noopener noreferrer">cited asset source ↗</a> · <a href="${STAC_SEARCH_URL}" target="_blank" rel="noopener noreferrer">Earth Search STAC ↗</a></span></div>
      </details>`;
      obs = `<div class="obs">
        <div><span class="k">STATUS:</span> free Sentinel-2 L2A scenes exist over the registered point</div>
        <div><span class="k">SCENES IN 90-DAY WINDOW:</span> ${s.count_capped === true ? "at least " : ""}<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.scenes_in_window"))}">${s.scenes_in_window}</span> (${s.count_capped === true ? "at least " : ""}<span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.scenes_under_30pct_cloud"))}">${s.scenes_under_30pct_cloud}</span> with cloud cover under <span data-pf="data/physical_checks.json" data-pd="constants.cloud_cover_threshold_pct">${esc(D.checks.constants.cloud_cover_threshold_pct)}</span>%)</div>
        <div><span class="k">WINDOW:</span> <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.window_start"))}">${esc(s.window_start)}</span> to <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.window_end"))}">${esc(s.window_end)}</span></div>
        <div><span class="k">LATEST SCENE:</span> <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.latest_scene.datetime"))}">${esc((latest.datetime || "").slice(0, 10))}</span> · cloud <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.latest_scene.cloud_cover"))}">${latest.cloud_cover != null ? latest.cloud_cover.toFixed(1) + "%" : "n/a"}</span> · <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.latest_scene.id"))}">${esc(latest.id || "")}</span></div>
        ${low ? `<div><span class="k">CLEAREST SCENE:</span> <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.lowest_cloud_scene.datetime"))}">${esc((low.datetime || "").slice(0, 10))}</span> · cloud <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.lowest_cloud_scene.cloud_cover"))}">${low.cloud_cover.toFixed(1)}%</span> · <span data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "stac.lowest_cloud_scene.id"))}">${esc(low.id)}</span></div>` : `<div><span class="k">CLEAREST SCENE:</span> none under <span data-pf="data/physical_checks.json" data-pd="constants.cloud_cover_threshold_pct">${esc(D.checks.constants.cloud_cover_threshold_pct)}</span>% cloud in window</div>`}
        <div><span class="k">POINT:</span> ${coords}</div>
        <div><span class="k">CHECK AS-OF:</span> <span data-pf="data/physical_checks.json" data-pd="as_of">${esc(D.checks.as_of)}</span></div>
      </div>
      ${monthDetails}
      <div class="small">${geoNote} Scenes are counted within about 650 m of this point.</div>
      <div class="claim"><b>No physical change claimed.</b> Change detection (footprint, yard, stockpile, construction stage) was not run. A free image being available is not evidence of activity or idleness.</div>`;
    } else {
      obs = `<div class="obs"><div><span class="k">STATUS:</span> asset registered, no free image check yet</div><div><span class="k">REASON:</span> <span class="pf-reason" data-reason-code="${esc(ch.reason_code || "")}" data-pf="data/physical_checks.json" data-pd="${esc(ckPath(a.id, "note"))}">${esc(ch.note || "no verified address or coordinates")}</span></div></div>
      <div class="claim"><b>No physical observation.</b> The asset is registered from the cited source only. No image was checked, so nothing is claimed about the site.</div>`;
    }
    return `<div class="asset ${cls}" data-asset="${esc(a.id)}" data-status="${esc(ch.status || "")}">
      <div class="name"><span data-pf="data/assets.geo.json" data-pd="${esc(asPath(a, "name"))}">${esc(a.name)}</span></div>
      <div class="where"><span data-pf="data/companies.json" data-pd="${esc(coPath(c, "name"))}">${esc(c.name)}</span> (<span data-pf="data/companies.json" data-pd="${esc(coPath(c, "ticker"))}">${esc(c.ticker)}</span>, <span data-pf="data/companies.json" data-pd="${esc(coPath(c, "country"))}">${esc(c.country)}</span>) · <span data-pf="data/assets.geo.json" data-pd="${esc(asPath(a, "asset_type"))}">${esc(a.asset_type)}</span> · <span data-pf="data/assets.geo.json" data-pd="${esc(asPath(a, "location"))}">${esc(a.location)}</span></div>
      ${obs}
      <div class="small">Asset source: <a href="${esc(a.source)}" target="_blank" rel="noopener noreferrer"><span data-pf="data/assets.geo.json" data-pd="${esc(asPath(a, "source_note"))}">${esc(a.source_note)}</span> ↗</a></div>
    </div>`;
  }

  function viewPhysical() {
    const checked = D.assets.assets.filter((a) => (check(a.id) || {}).status === "checked").length;
    const cov = D.checks.coverage || {};
    const covCls = cov.classification || {};
    const denom = D.checks.denominator_30d || {};
    let h = `<h1>Physical Reality</h1>
    <p class="sub">Asset-heavy names only. This view does one thing with free data: it asks the open Sentinel-2 archive whether scenes exist within about 650 m of the recorded point for each registered asset.
    The point comes from OpenStreetMap Nominatim or from another published source named on the card (official site map, public map place data, Global Energy Monitor wiki, GLEIF or a Géorisques regulator record). It is not the plant polygon for every asset. That is an <strong>availability check</strong>, not change detection. <strong>No physical change is claimed anywhere on this page.</strong></p>
    <div class="panel">
      <div class="note"><strong>Method (as of <span data-pf="data/physical_checks.json" data-pd="as_of">${esc(D.checks.as_of)}</span>):</strong> <span data-pf="data/physical_checks.json" data-pd="method">${esc(D.checks.method)}</span></div>
      <div class="note" style="margin-top:6px"><strong>Result:</strong> <span data-pf="data/physical_checks.json" data-pd="assets.checked_count">${checked}</span> of <span data-pf="data/assets.geo.json" data-pd="assets.length">${D.assets.assets.length}</span> registered assets have free Sentinel-2 scenes within about 650 m of the recorded point in the last 90 days; the rest are marked <em>asset registered, no free image check yet</em> and each shows its named reason. The point is not the plant polygon for every asset; each checked card names the point source, shows the matched place name where OpenStreetMap Nominatim was used, and opens a month-by-month bar strip for the last calendar year with scenes, clear scenes and the latest clear scene date.</div>
      <div class="note" style="margin-top:6px"><strong>Coverage:</strong> <span data-pf="data/physical_checks.json" data-pd="coverage.checked">${esc(cov.checked)}</span> of <span data-pf="data/physical_checks.json" data-pd="coverage.total">${esc(cov.total)}</span> registered assets are checked; classification: <strong><span data-pf="data/physical_checks.json" data-pd="coverage.classification.label">${esc(covCls.label)}</span></strong>. <span data-pf="data/physical_checks.json" data-pd="coverage.classification.reason">${esc(covCls.reason)}</span></div>
      <div class="note" style="margin-top:6px"><strong>Last <span data-pf="data/physical_checks.json" data-pd="denominator_30d.window_days">${esc(denom.window_days)}</span> days, external denominator:</strong> <span data-pf="data/physical_checks.json" data-pd="denominator_30d.note">${esc(denom.note)}</span></div>
      <div class="note warn" style="margin-top:6px"><strong>What this is not:</strong> no footprint, yard, stockpile, ship or construction measurement was run. No claim is made that a plant is busy, idle, expanding or damaged. Free optical scenes are cloud dependent; the Sentinel-2 revisit is nominal at about <span data-pf="data/physical_checks.json" data-pd="constants.nominal_revisit_days">${esc(D.checks.constants.nominal_revisit_days)}</span> days, and cloud cover and high-latitude winter light can leave gaps. Commercial imagery (Planet, SkySat, SAR) was not bought or used.</div>
    </div>
    <h2>Registered assets <span class="count"><span data-pf="data/assets.geo.json" data-pd="assets.length">${D.assets.assets.length}</span> assets · <span data-pf="data/companies.json" data-pd="companies.length">${D.companies.length}</span> companies</span></h2>
    <div class="asset-grid">${D.assets.assets.map((a) => assetCard(a)).join("")}</div>`;
    return h;
  }

  function viewIpoPipeline() {
    const rows = D.ipo && Array.isArray(D.ipo.rows) ? D.ipo.rows : [];
    const countries = Array.from(new Set(rows.filter((r) => r && typeof r === "object" && r.country).map((r) => r.country))).sort();
    const total = rows.length;
    const form = (r, field) => `<span data-pf="data/ipo_pipeline.json" data-pd="${esc(ipoPath(r, field))}">${esc(r[field])}</span>`;
    const rowHtml = (r) => {
      if (!r || typeof r !== "object") return "";
      const approvalCell = r.approval_date
        ? `<div>Approval date <span class="mono">${form(r, "approval_date")}</span></div>
           <div>${r.approval_expiry ? `Expiry <span class="mono">${form(r, "approval_expiry")}</span>` : "Expiry not stated by the source"}</div>
           <div>${r.scheduled_listing_date ? `Scheduled listing <span class="mono">${form(r, "scheduled_listing_date")}</span>` : "No scheduled listing date stated by the source"}</div>
           <div class="small">Staleness: ${form(r, "staleness")}</div>`
        : `<div>Not an approval (filing)</div><div class="small">Staleness: ${form(r, "staleness")}</div>`;
      return `<tr>
        <td><strong>${form(r, "company")}</strong></td>
        <td>${form(r, "country")}</td>
        <td>${form(r, "exchange")}</td>
        <td>${form(r, "size_text")}${r.size_note ? `<div class="small">${form(r, "size_note")}</div>` : ""}</td>
        <td><span class="mono">${form(r, "filing_date")}</span></td>
        <td>${form(r, "status")}${r.approval_note ? `<div class="small">${form(r, "approval_note")}</div>` : ""}<div class="small">Lifecycle: ${form(r, "lifecycle_state")} · Ledger row: ${r.became_company_id ? `<a href="#universe">${form(r, "became_company_id")}</a>` : "not listed yet"}</div></td>
        <td>${approvalCell}</td>
        <td><a href="${esc(r.source_url || "#")}" target="_blank" rel="noopener noreferrer">${form(r, "source_title")} ↗</a><div class="small">${form(r, "source_type")} · source date <span class="mono">${form(r, "source_date")}</span></div></td>
      </tr>`;
    };
    let h = `<h1>IPO pipeline</h1>
    <p class="sub">Small companies with a filed or approved IPO. Each row names the exchange, the size or raise as filed, the filing date and the source with its date.</p>
    <div class="panel">
      <div class="note"><strong>Watch as of <span data-pf="data/ipo_pipeline.json" data-pd="as_of">${esc(D.ipo && D.ipo.as_of)}</span>.</strong> <span data-pf="data/ipo_pipeline.json" data-pd="note">${esc(D.ipo && D.ipo.note)}</span></div>
      <div class="stat-strip" style="margin-top:10px">
        <div class="stat"><div class="v"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${total}</span></div><div class="l">IPO pipeline rows</div></div>
        <div class="stat"><div class="v"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.countries.length">${countries.length}</span></div><div class="l">Countries with a filed or approved IPO</div></div>
      </div>
    </div>
    <h2>Filed or approved IPOs <span class="count"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${total}</span> rows · <span data-pf="data/ipo_pipeline.json" data-pd="ipo.countries.length">${countries.length}</span> countries</span></h2>
    ${D.ipo && D.ipo.approval_rule_note && D.ipo.approval_rule_source_url ? `<div class="note" style="margin:6px 0 10px"><strong>Approval expiry rule:</strong> <span data-pf="data/ipo_pipeline.json" data-pd="approval_rule_note">${esc(D.ipo.approval_rule_note)}</span> (<a href="${esc(D.ipo.approval_rule_source_url)}" target="_blank" rel="noopener noreferrer"><span data-pf="data/ipo_pipeline.json" data-pd="approval_rule_source_title">${esc(D.ipo.approval_rule_source_title)}</span> ↗</a>).</div>` : ""}
    <div class="table-wrap"><table>
      <thead><tr><th>Company</th><th>Country</th><th>Exchange</th><th>Size / raise as filed</th><th>Filing date</th><th>Status</th><th>Approval and expiry</th><th>Source and source date</th></tr></thead>
      <tbody>${rows.map(rowHtml).join("")}</tbody>
    </table></div>
    <div class="panel" style="margin-top:12px"><div class="note">Figures are shown as the filing states them, including ranges. Currencies are not converted unless the source gives both figures. A row is added only when a free primary source and its source date exist.</div></div>`;
    return h;
  }

  function viewUniverse() {
    const rows = D.companies.filter((c) => c.lifecycle_state === "in-universe");
    const total = rows.length;
    const pipelineTotal = (D.ipo && Array.isArray(D.ipo.rows) ? D.ipo.rows : []).length;
    const exitedTotal = D.companies.filter((c) => c.lifecycle_state === "exited").length;
    const form = (c, field) => `<span data-pf="data/companies.json" data-pd="${esc(coPath(c, field))}">${esc(c[field])}</span>`;
    let h = `<h1>Universe</h1>
    <p class="sub">Companies in the ledger with lifecycle state in-universe. An exited company drops out of this view and out of the default Evidence Ledger, and stays on the Exited view with its reason, date and source link. A company that came from the pipeline names the pipeline row it came from here; the pipeline row names the ledger row it became.</p>
    <div class="panel">
      <div class="stat-strip">
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.universe.length">${total}</span></div><div class="l">Universe companies</div></div>
        <div class="stat"><div class="v"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${pipelineTotal}</span></div><div class="l">Pipeline rows</div></div>
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.exited.length">${exitedTotal}</span></div><div class="l">Exited companies</div></div>
      </div>
    </div>
    <h2>Universe companies <span class="count"><span data-pf="data/companies.json" data-pd="companies.universe.length">${total}</span> companies</span></h2>`;
    if (!rows.length) {
      h += `<div class="empty">No company has lifecycle state in-universe.</div>`;
    } else {
      h += `<div class="table-wrap"><table>
      <thead><tr><th>Company</th><th>Ticker</th><th>Exchange</th><th>Country</th><th>Sector</th><th>Research lifecycle</th><th>Lifecycle state</th><th>From pipeline</th></tr></thead>
      <tbody>${rows.map((c) => `<tr data-company="${esc(c.id)}">
        <td><strong>${form(c, "name")}</strong></td>
        <td class="mono">${form(c, "ticker")}</td>
        <td>${form(c, "exchange")}</td>
        <td>${form(c, "country")}</td>
        <td>${form(c, "sector")}</td>
        <td>${form(c, "lifecycle")}</td>
        <td>${form(c, "lifecycle_state")}</td>
        <td>${c.from_pipeline_id ? `<a href="#pipeline">${form(c, "from_pipeline_id")}</a>` : "—"}</td>
      </tr>`).join("")}</tbody></table></div>`;
    }
    h += `<div class="panel" style="margin-top:12px"><div class="note">Every ledger company has one lifecycle_state: in-universe or exited. A company with an exit reason, exit date and source link is marked exited and moves to the Exited view; it is not shown in the default Evidence Ledger.</div></div>`;
    return h;
  }

  function viewPipeline() {
    const all = D.ipo && Array.isArray(D.ipo.rows) ? D.ipo.rows : [];
    const rows = all;
    const total = rows.length;
    const universeTotal = D.companies.filter((c) => c.lifecycle_state === "in-universe").length;
    const exitedTotal = D.companies.filter((c) => c.lifecycle_state === "exited").length;
    const form = (r, field) => `<span data-pf="data/ipo_pipeline.json" data-pd="${esc(ipoPath(r, field))}">${esc(r[field])}</span>`;
    let h = `<h1>Pipeline</h1>
    <p class="sub">The pipeline record: every pipeline row, including listed rows. A listed row stays on this view with a listed label and a link to the ledger row it became; the same company appears in Universe. A row with a scheduled listing date after the watch as-of date is waiting for a known day and stays open.</p>
    <div class="panel">
      <div class="stat-strip">
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.universe.length">${universeTotal}</span></div><div class="l">Universe companies</div></div>
        <div class="stat"><div class="v"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${total}</span></div><div class="l">Pipeline rows</div></div>
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.exited.length">${exitedTotal}</span></div><div class="l">Exited companies</div></div>
      </div>
    </div>
    <h2>Pipeline rows <span class="count"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${total}</span> pipeline rows</span></h2>`;
    if (!rows.length) {
      h += `<div class="empty">No pipeline row is recorded.</div>`;
    } else {
      h += `<div class="table-wrap"><table>
      <thead><tr><th>Company</th><th>Country</th><th>Exchange</th><th>Status</th><th>Filing date</th><th>Scheduled listing</th><th>Staleness</th><th>Lifecycle state</th><th>Ledger row</th></tr></thead>
      <tbody>${rows.map((r) => `<tr data-pipeline-row="${esc(r.id)}">
        <td><strong>${form(r, "company")}</strong></td>
        <td>${form(r, "country")}</td>
        <td>${form(r, "exchange")}</td>
        <td>${form(r, "status")}</td>
        <td class="mono">${form(r, "filing_date")}</td>
        <td>${r.scheduled_listing_date ? `<span class="mono">${form(r, "scheduled_listing_date")}</span>` : "No scheduled listing date stated by the source"}</td>
        <td>${form(r, "staleness")}</td>
        <td>${form(r, "lifecycle_state")}${r.became_company_id ? ` · <span class="chip">listed</span>` : ""}</td>
        <td>${r.became_company_id ? `<a href="#universe">${form(r, "became_company_id")}</a>` : "not listed yet"}</td>
      </tr>`).join("")}</tbody></table></div>`;
    }
    h += `<div class="panel" style="margin-top:12px"><div class="note">Every pipeline row stays on this view as its history: lifecycle_state pipeline while it is in the watch; when it lists, the new ledger company has from_pipeline_id and the pipeline row has became_company_id with lifecycle_state in-universe. Listed rows stay here with a listed label and their ledger link. The full filing detail stays on the IPO pipeline view.</div></div>`;
    return h;
  }

  function viewExited() {
    const rows = D.companies.filter((c) => c.lifecycle_state === "exited");
    const total = rows.length;
    const universeTotal = D.companies.filter((c) => c.lifecycle_state === "in-universe").length;
    const pipelineTotal = (D.ipo && Array.isArray(D.ipo.rows) ? D.ipo.rows : []).length;
    const form = (c, field) => `<span data-pf="data/companies.json" data-pd="${esc(coPath(c, field))}">${esc(c[field])}</span>`;
    let h = `<h1>Exited</h1>
    <p class="sub">Companies that left the universe by delisting, acquisition or going dark, with lifecycle state exited. They drop out of the default Evidence Ledger and stay on this view with the reason, the date and the source link.</p>
    <div class="panel">
      <div class="stat-strip">
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.universe.length">${universeTotal}</span></div><div class="l">Universe companies</div></div>
        <div class="stat"><div class="v"><span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${pipelineTotal}</span></div><div class="l">Pipeline rows</div></div>
        <div class="stat"><div class="v"><span data-pf="data/companies.json" data-pd="companies.exited.length">${total}</span></div><div class="l">Exited companies</div></div>
      </div>
    </div>
    <h2>Exited companies <span class="count"><span data-pf="data/companies.json" data-pd="companies.exited.length">${total}</span> companies</span></h2>`;
    if (!rows.length) {
      h += `<div class="empty">No company is marked exited. An exited company stays here with its reason, date and source link.</div>`;
    } else {
      h += `<div class="table-wrap"><table>
      <thead><tr><th>Company</th><th>Ticker</th><th>Exchange</th><th>Country</th><th>Lifecycle state</th><th>Exit reason</th><th>Exit date</th><th>Exit source</th><th>From pipeline</th></tr></thead>
      <tbody>${rows.map((c) => `<tr data-company="${esc(c.id)}">
        <td><strong>${form(c, "name")}</strong></td>
        <td class="mono">${form(c, "ticker")}</td>
        <td>${form(c, "exchange")}</td>
        <td>${form(c, "country")}</td>
        <td>${form(c, "lifecycle_state")}</td>
        <td>${form(c, "exit_reason")}</td>
        <td class="mono">${form(c, "exit_date")}</td>
        <td><a href="${esc(c.exit_source_url)}" target="_blank" rel="noopener noreferrer">${form(c, "exit_source_title")} ↗</a><div class="small src-url">${form(c, "exit_source_url")}</div></td>
        <td>${c.from_pipeline_id ? `<a href="#pipeline">${form(c, "from_pipeline_id")}</a>` : "—"}</td>
      </tr>`).join("")}</tbody></table></div>`;
    }
    h += `<div class="panel" style="margin-top:12px"><div class="note">An exited company carries exit_reason, exit_date, exit_source_title and exit_source_url. The checker fails if any of these is missing, if the state is unknown, or if a company is both in-universe and exited.</div></div>`;
    return h;
  }

  /* ---------- shell ---------- */

  /* ---------- provenance stamps ---------- */

  const TOKEN_RE = /(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:(?<![\w%.])-\d[\d,]*(?:\.\d+)?%?|\+?\d[\d,]*(?:\.\d+)?%?)/g;

  function fnv1a64(str) {
    let h = 0xcbf29ce484222325n;
    const bytes = new TextEncoder().encode(str);
    for (let i = 0; i < bytes.length; i++) {
      h ^= BigInt(bytes[i]);
      h = (h * 0x100000001b3n) & 0xffffffffffffffffn;
    }
    return h.toString(16).padStart(16, "0");
  }

  function figureId(file, field, value) {
    return "fig-" + fnv1a64(file + "\n" + field + "\n" + value);
  }

  function provFileMeta(file) {
    const files = D && D.provenance && D.provenance.files;
    return files && files[file] ? files[file] : null;
  }

  function sourceOf(el) {
    const s = el && el.closest ? el.closest("[data-pf][data-pd]") : null;
    if (!s) return null;
    return { file: s.getAttribute("data-pf"), field: s.getAttribute("data-pd") };
  }

  function stampTextNodes(root, skipView) {
    if (!D) return;
    const nodes = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const el = node.parentElement;
      if (!el) continue;
      if (el.closest("script,style,#modal,.pv")) continue;
      if (skipView && el.closest("#view")) continue;
      if (!skipView && !el.closest("#view")) continue;
      if (!/[0-9]/.test(node.nodeValue || "")) continue;
      if (el.getClientRects().length === 0) continue;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      nodes.push(node);
    }
    for (const txtNode of nodes) {
      const txt = txtNode.nodeValue || "";
      const parent = txtNode.parentElement;
      let last = 0;
      let frag = null;
      TOKEN_RE.lastIndex = 0;
      let m;
      while ((m = TOKEN_RE.exec(txt))) {
        const token = m[0];
        let src = sourceOf(parent);
        if (!src) {
          if (token === "650" && /650\s*m\b/.test(txt)) src = { file: "data/physical_checks.json", field: "method" };
          else if (token === "90" && /90[\s-]*(?:day|DAYS)|last\s+90\s+days/i.test(txt)) src = { file: "data/physical_checks.json", field: "method" };
          else continue;
        }
        const meta = provFileMeta(src.file);
        if (!meta) continue;
        if (!frag) frag = document.createDocumentFragment();
        if (m.index > last) frag.appendChild(document.createTextNode(txt.slice(last, m.index)));
        const id = figureId(src.file, src.field, token);
        const span = document.createElement("span");
        span.className = "pv";
        span.setAttribute("data-prov", id);
        span.setAttribute("data-file", src.file);
        span.setAttribute("data-sha256", meta.sha256 || "");
        span.setAttribute("data-field", src.field);
        span.setAttribute("data-fetched", meta.fetched || "");
        span.textContent = token;
        frag.appendChild(span);
        last = m.index + token.length;
      }
      if (frag) {
        if (last < txt.length) frag.appendChild(document.createTextNode(txt.slice(last)));
        txtNode.parentNode.replaceChild(frag, txtNode);
      }
    }
  }

  function stampViewProvenance() {
    const view = $("#view");
    if (view) stampTextNodes(view, false);
  }

  function stampChromeProvenance() {
    const app = $("#app");
    if (app) stampTextNodes(app, true);
  }

  function openProvNote(pv) {
    const modal = $("#modal"), body = $("#modal-body");
    if (!modal || !body) return;
    const value = pv.textContent || "";
    const file = pv.getAttribute("data-file") || "";
    const field = pv.getAttribute("data-field") || "";
    const fetched = pv.getAttribute("data-fetched") || "";
    const sha = pv.getAttribute("data-sha256") || "";
    const id = pv.getAttribute("data-prov") || "";
    const derived = D && D.provenance && D.provenance.derived && D.provenance.derived[field];
    const derivedNote = derived ? ` · derived value in data/provenance.json: ${esc(derived.formula || "")}` : "";
    body.innerHTML = `<div class="prov-note"><strong>${esc(value)}</strong> · source <span class="mono">${esc(file)}</span> · field <span class="mono">${esc(field)}</span>${derivedNote} · fetched <span class="mono">${esc(fetched)}</span> · sha256 <span class="mono">${esc(sha)}</span> · id <span class="mono">${esc(id)}</span></div>`;
    modal.hidden = false;
    HAPTIC.play("open");
  }

  function tabsHtml() {
    let h = `<button data-view="overview" class="${STATE.view === "overview" ? "active" : ""}">Overview</button>`;
    h += `<button data-view="changed" class="${STATE.view === "changed" ? "active" : ""}">What changed</button>`;
    h += `<span class="grp"><span class="grp-label">DECISIONS</span>`;
    DECISIONS.forEach((d) => {
      h += `<button class="dec ${STATE.view === "dec-" + d.key ? "active" : ""}" data-view="dec-${d.key}">${d.key}</button>`;
    });
    h += `</span>`;
    const rest = [["freshness", "Freshness"], ["ledger", "Evidence Ledger"], ["universe", "Universe"], ["pipeline", "Pipeline"], ["exited", "Exited"], ["contracts", "Thesis contracts"], ["monday", "Monday pack"], ["exceptions", "Daily exceptions"], ["physical", "Physical Reality"], ["ipo-pipeline", "IPO pipeline"]];
    rest.forEach(([k, label]) => { h += `<button data-view="${k}" class="${STATE.view === k ? "active" : ""}">${label}</button>`; });
    return h;
  }

  const ZOOM_TEXT = ["OVERVIEW · ranked signal only", "READ · evidence in context", "INSPECT · full filing detail"];
  function setZoom(z, rerender, silent) {
    const prevZoom = STATE.zoom;
    STATE.zoom = Math.max(0, Math.min(2, Number(z) || 0));
    document.body.dataset.zoom = String(STATE.zoom);
    $$("[data-zoom]").forEach((b) => b.classList.toggle("on", Number(b.getAttribute("data-zoom")) === STATE.zoom));
    const range = $("#zoom-range"); if (range) range.value = String(STATE.zoom);
    const read = $("#zoom-read"); if (read) read.textContent = ZOOM_TEXT[STATE.zoom];
    if (!silent && STATE.zoom !== prevZoom) HAPTIC.play("detent", STATE.zoom);
    if (rerender !== false && D) render();
  }

  function render() {
    $("#tabs").innerHTML = tabsHtml();
    const v = STATE.view;
    let html;
    if (v === "overview") html = viewOverview();
    else if (v === "freshness") html = viewFreshness();
    else if (v === "company") html = viewCompany(STATE.companyId);
    else if (v === "company-not-found") html = viewCompanyNotFound(STATE.companyId);
    else if (v === "changed") html = viewChanged();
    else if (v.startsWith("dec-")) html = viewDecision(v.slice(4));
    else if (v === "ledger") html = viewLedger();
    else if (v === "contracts") html = viewContracts();
    else if (v === "monday") html = viewMonday();
    else if (v === "exceptions") html = viewExceptions();
    else if (v === "physical") html = viewPhysical();
    else if (v === "ipo-pipeline") html = viewIpoPipeline();
    else if (v === "universe") html = viewUniverse();
    else if (v === "pipeline") html = viewPipeline();
    else if (v === "exited") html = viewExited();
    else html = viewChanged();
    if (STATE.unknownHash) html = `<div class="panel"><div class="note">Unknown link. Showing What changed instead.</div></div>` + html;
    $("#view").innerHTML = html;
    const sv = $("#status-view"); if (sv) sv.textContent = v === "company" ? "COMPANY / " + STATE.companyId : v.replace("dec-", "DECISION / ").replace(/-/g, " ").toUpperCase();
    bindView();
    stampViewProvenance();
    window.scrollTo(0, 0);
  }

  function bindView() {
    if (STATE.view === "overview") {
      const sf = $("#company-search-form"), si = $("#company-search"), sr = $("#company-search-results"), ss = $("#company-search-status");
      if (sf && si) {
        const paint = () => {
          const q = si.value.trim();
          if (!q) { if (ss) ss.textContent = ""; if (sr) sr.innerHTML = ""; return; }
          const hits = companySearch(q, D.companies);
          if (hits.length) {
            if (ss) ss.textContent = "";
            if (sr) sr.innerHTML = hits.slice(0, 8).map((c) => `<li><a data-search-result="${esc(c.id)}" href="#company/${encodeURIComponent(c.id)}">${esc(c.name)} <span class="tick">${esc(c.ticker)}</span></a></li>`).join("");
          } else {
            if (sr) sr.innerHTML = "";
            if (ss) ss.innerHTML = `<span class="empty-inline" id="company-search-empty">No company matches “${esc(q)}”.</span>`;
          }
        };
        si.oninput = paint;
        sf.onsubmit = (e) => {
          e.preventDefault();
          const q = si.value.trim();
          const hits = companySearch(q, D.companies);
          if (hits.length) {
            if (ss) ss.textContent = "";
            if (sr) sr.innerHTML = "";
            location.hash = "#company/" + encodeURIComponent(hits[0].id);
          } else {
            if (sr) sr.innerHTML = "";
            if (ss) ss.innerHTML = `<span class="empty-inline" id="company-search-empty">No company matches “${esc(q)}”. No company page was opened.</span>`;
          }
        };
      }
    }
    if (STATE.view === "ledger") {
      const fd = $("#f-dec"), fc = $("#f-country"), ft = $("#f-text");
      if (fd) fd.onchange = () => { STATE.ledger.decision = fd.value; syncLedgerHash(); render(); };
      if (fc) fc.onchange = () => { STATE.ledger.country = fc.value; syncLedgerHash(); render(); };
      if (ft) {
        ft.oninput = () => {
          STATE.ledger.text = ft.value;
          syncLedgerHash();
          const pos = ft.selectionStart;
          render();
          const el = $("#f-text"); if (el) { el.focus(); el.setSelectionRange(pos, pos); }
        };
      }
      $$("th[data-sort]").forEach((th) => {
        th.onclick = () => {
          const k = th.getAttribute("data-sort");
          if (STATE.ledger.sort === k) STATE.ledger.dir *= -1;
          else { STATE.ledger.sort = k; STATE.ledger.dir = k === "date" ? -1 : 1; }
          HAPTIC.play("sort"); render();
        };
      });
    }
    $$("[data-goto]").forEach((b) => {
      b.onclick = (e) => { e.stopPropagation(); HAPTIC.play("traverse"); setView(b.getAttribute("data-goto")); };
    });
    let dragEl = null;
    $$(".rank-card[data-row]").forEach((card) => {
      card.addEventListener("click", (e) => {
        if (e.target.closest("a,button,select,input,.pv")) return;
        const id = card.getAttribute("data-row");
        const wasExpanded = card.classList.contains("expanded");
        STATE.expanded = wasExpanded ? "" : id;
        HAPTIC.play(wasExpanded ? "collapse" : "expand");
        if (STATE.zoom === 0 && STATE.expanded) setZoom(new URLSearchParams(location.search).get("zoom") || 1, false, true);
        render();
      });
      card.addEventListener("keydown", (e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        if (e.target.closest("a,button,select,input,.pv")) return;
        e.preventDefault(); card.click();
      });
      card.addEventListener("dragstart", () => { dragEl = card; card.classList.add("dragging"); HAPTIC.play("grab"); });
      card.addEventListener("dragend", () => { card.classList.remove("dragging"); dragEl = null; HAPTIC.play("drop"); });
      card.addEventListener("dragover", (e) => {
        if (!dragEl || dragEl === card || dragEl.parentNode !== card.parentNode) return;
        e.preventDefault();
        const box = card.getBoundingClientRect();
        const after = e.clientY > box.top + box.height / 2;
        const before = dragEl.nextSibling;
        card.parentNode.insertBefore(dragEl, after ? card.nextSibling : card);
        if (dragEl.nextSibling !== before) HAPTIC.play("resort");
      });
    });
    $$("[data-triage]").forEach((b) => {
      b.onclick = () => { STATE.triage[b.getAttribute("data-triage")] = b.getAttribute("data-val"); HAPTIC.play("triage"); render(); };
    });
  }

  function validViews() {
    return ["overview", "freshness", "changed", "ledger", "universe", "pipeline", "exited", "contracts", "monday", "exceptions", "physical", "ipo-pipeline"].concat(DECISIONS.map((d) => "dec-" + d.key));
  }

  function ledgerHash() {
    const L = STATE.ledger;
    const parts = [];
    if (L.decision && L.decision !== "All") parts.push("decision=" + encodeURIComponent(L.decision));
    if (L.country && L.country !== "All") parts.push("country=" + encodeURIComponent(L.country));
    if (L.text && L.text.trim()) parts.push("text=" + encodeURIComponent(L.text));
    return "ledger" + (parts.length ? "?" + parts.join("&") : "");
  }

  function syncLedgerHash() {
    if (STATE.view !== "ledger") return;
    const h = "#" + ledgerHash();
    if (location.hash !== h) history.replaceState(null, "", h);
  }

  function freshnessHash() {
    return "freshness" + (STATE.freshnessToday ? "?today=" + encodeURIComponent(STATE.freshnessToday) : "");
  }

  function parseHash(raw) {
    const hash = String(raw || "").replace(/^#/, "");
    if (hash === "" || hash === "overview") {
      return { view: "overview", unknown: "", filters: null };
    }
    if (hash === "freshness") {
      return { view: "freshness", unknown: "", filters: null, today: "" };
    }
    if (hash.indexOf("freshness?") === 0) {
      const params = new URLSearchParams(hash.slice("freshness?".length));
      return { view: "freshness", unknown: "", filters: null, today: params.get("today") || "" };
    }
    if (hash.indexOf("company/") === 0) {
      let companyId = hash.slice("company/".length);
      try { companyId = decodeURIComponent(companyId); } catch (e) { companyId = ""; }
      return { view: "company", companyId: companyId, unknown: "", filters: null };
    }
    if (hash === "ledger") {
      return { view: "ledger", unknown: "", filters: { decision: "All", country: "All", text: "" } };
    }
    if (hash.indexOf("ledger?") === 0) {
      const params = new URLSearchParams(hash.slice("ledger?".length));
      return { view: "ledger", unknown: "", filters: { decision: params.get("decision") || "All", country: params.get("country") || "All", text: params.get("text") || "" } };
    }
    if (validViews().includes(hash)) return { view: hash, unknown: "", filters: null };
    return { view: "changed", unknown: hash, filters: null };
  }

  function resolveRoute(raw, companyIds) {
    const parsed = parseHash(raw);
    if (parsed.view === "company" && !((companyIds || []).includes(parsed.companyId))) {
      return { view: "company-not-found", companyId: parsed.companyId || "", unknown: "", filters: null };
    }
    return parsed;
  }

  function applyHash(raw) {
    const parsed = resolveRoute(raw, D.companies.map((c) => c.id));
    STATE.companyId = parsed.companyId || "";
    if (parsed.filters) {
      const countries = new Set(D.companies.map((c) => c.country));
      const decisions = new Set(["All"].concat(DECISIONS.map((d) => d.key)));
      STATE.ledger.decision = decisions.has(parsed.filters.decision) ? parsed.filters.decision : "All";
      STATE.ledger.country = (parsed.filters.country === "All" || countries.has(parsed.filters.country)) ? parsed.filters.country : "All";
      STATE.ledger.text = String(parsed.filters.text || "").slice(0, 200);
    }
    STATE.view = parsed.view;
    STATE.companyId = parsed.companyId || "";
    STATE.unknownHash = parsed.unknown;
    STATE.freshnessToday = parsed.view === "freshness" ? String(parsed.today || "") : "";
  }

  function setView(v) {
    STATE.view = v;
    STATE.companyId = "";
    STATE.unknownHash = "";
    STATE.freshnessToday = "";
    const target = "#" + (v === "ledger" ? ledgerHash() : v);
    if (location.hash !== target) history.replaceState(null, "", target);
    render();
  }

  function boot() {
    Promise.all([
      fetch("data/site.json").then((r) => r.json()),
      fetch("data/companies.json").then((r) => r.json()),
      fetch("data/evidence.json").then((r) => r.json()),
      fetch("data/assets.geo.json").then((r) => r.json()),
      fetch("data/physical_checks.json").then((r) => r.json()),
      fetch("data/ipo_pipeline.json").then((r) => (r && r.ok !== false ? r.json() : null)).catch(() => null),
      fetch("data/freshness.json").then((r) => (r && r.ok !== false ? r.json() : null)).catch(() => null),
      fetch("data/provenance.json").then((r) => (r && r.ok !== false ? r.json() : null)).catch(() => null),
      fetch("data/provenance_build.json").then((r) => (r && r.ok !== false ? r.json() : null)).catch(() => null)
    ]).then(([site, comp, ev, assets, checks, ipoRaw, freshness, prov, build]) => {
      D = { site, companies: comp.companies, evidence: ev, assets, checks, ipo: ipoRaw || { as_of: "", note: "", rows: [] }, provenance: prov || null, provenanceBuild: build || null };
      D.freshness = freshness || { schema: "", today: "", as_of: "", oldest_limit: 0, window_table: [], bands: [], summary: { bands: {}, status: {}, entries: { companies: {}, assets: {} } }, companies: [], assets: [], rows: [], pinned: null };
      D.assets.assets.forEach((a) => {
        const ch = (checks.assets || {})[a.id];
        if ((a.lat == null || a.lon == null) && ch && ch.lat != null) { a.lat = ch.lat; a.lon = ch.lon; }
      });
      const asofEl = $("#asof-date");
      asofEl.setAttribute("data-pf", "data/site.json");
      asofEl.setAttribute("data-pd", "as_of");
      $("#asof-date").textContent = D.site.as_of;
      $("#owner-line").textContent = `${D.site.owner} · ${D.site.owner_mailing_address}`;
      const commitBase = "https://github.com/TUTULEMAN/intl-smallcap-evidence-ledger/commit/";
      $("#foot-meta").innerHTML = `Universe: <span data-pf="data/companies.json" data-pd="companies.universe.length">${D.companies.filter((c) => c.lifecycle_state === "in-universe").length}</span> · Pipeline: <span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${D.ipo.rows.length}</span> · Exited: <span data-pf="data/companies.json" data-pd="companies.exited.length">${D.companies.filter((c) => c.lifecycle_state === "exited").length}</span> · Evidence rows: <span data-pf="data/evidence.json" data-pd="rows.length">${D.evidence.rows.length}</span> · IPO pipeline rows: <span data-pf="data/ipo_pipeline.json" data-pd="ipo.rows.length">${D.ipo.rows.length}</span> · Physical checks: <span data-pf="data/physical_checks.json" data-pd="as_of">${esc(D.checks.as_of)}</span> · Build commit: <a id="foot-build-link" href="${commitBase}${esc(D.provenanceBuild && D.provenanceBuild.commit ? D.provenanceBuild.commit : "")}" target="_blank" rel="noopener noreferrer"><span id="foot-build"></span></a>`;
      $("#foot-build").textContent = D.provenanceBuild && D.provenanceBuild.commit ? D.provenanceBuild.commit : "unknown";
      applyHash(location.hash);
      $$("[data-zoom]").forEach((b) => { b.onclick = () => setZoom(b.getAttribute("data-zoom")); });
      const zr = $("#zoom-range"); if (zr) zr.oninput = () => setZoom(zr.value);
      setZoom(new URLSearchParams(location.search).get("zoom") || 1, false, true);
      syncSoundToggle();
      const st = $("#sound-toggle"); if (st) st.onclick = () => { HAPTIC.toggle(); syncSoundToggle(); };
      $("#tabs").addEventListener("click", (e) => {
        const b = e.target.closest("button[data-view]");
        if (b && b.getAttribute("data-view") !== STATE.view) { HAPTIC.play("traverse"); setView(b.getAttribute("data-view")); }
      });
      render();
      stampChromeProvenance();
      const mclose = $("#modal-close");
      if (mclose) mclose.onclick = () => { $("#modal").hidden = true; HAPTIC.play("close"); };
      const modalEl = $("#modal");
      if (modalEl) modalEl.addEventListener("click", (e) => { if (e.target === modalEl) { modalEl.hidden = true; HAPTIC.play("close"); } });
    }).catch(() => {
      $("#view").innerHTML = `<div class="empty">Could not load data files. Check your connection, or open dist/smallcap-codex-offline.html from the project folder.</div>`;
    });
  }

  window.addEventListener("hashchange", () => {
    if (!D) return;
    const raw = location.hash;
    const current = "#" + (STATE.view === "ledger" ? ledgerHash() : STATE.view === "company" ? "company/" + STATE.companyId : STATE.view === "freshness" ? freshnessHash() : STATE.view);
    if (raw === current && !STATE.unknownHash) return;
    applyHash(raw);
    render();
  });

  document.addEventListener("click", (e) => {
    const t = e.target;
    const pv = t && t.closest ? t.closest(".pv[data-prov]") : null;
    if (!pv) return;
    e.preventDefault();
    e.stopPropagation();
    openProvNote(pv);
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      const m = $("#modal");
      if (m && !m.hidden) { m.hidden = true; HAPTIC.play("close"); }
    }
  });

  document.addEventListener("DOMContentLoaded", boot);
})();
