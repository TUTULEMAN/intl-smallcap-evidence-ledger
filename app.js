/* Evidence Ledger research demo. Vanilla JS, no dependencies, no network calls at runtime. */
(function () {
  "use strict";

  const DECISIONS = [
    { key: "Enter", q: "Is this orphan quality before coverage and perception normalise, at a price offering the required three-year bear and base return?" },
    { key: "Hold", q: "Is quality persisting, reinvention real, capital allocation aligned, and governance not leaking value from minorities?" },
    { key: "Add", q: "Is there a perception or liquidity dislocation without a thesis break, with insider, major-holder, or buyback alignment and a wider valuation gap?" },
    { key: "Trim", q: "Has price run ahead of evidence, local retail euphoria risen, position liquidity risk grown, or lifecycle quality faded?" },
    { key: "Exit", q: "Did thesis evidence break, guidance credibility collapse, an auditor or governance red flag appear, a controlling holder expropriate minorities, the balance sheet weaken, or a tender or squeeze-out force a decision?" }
  ];

  const STATE = {
    view: "changed",
    ledger: { decision: "All", country: "All", text: "", sort: "date", dir: -1 },
    triage: {},
    unknownHash: ""
  };

  let D = null; // loaded data

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const dayMs = 86400000;
  const parseDate = (s) => new Date(s + "T00:00:00Z");
  const daysBetween = (a, b) => Math.round((parseDate(b) - parseDate(a)) / dayMs);

  function company(id) { return D.companies.find((c) => c.id === id); }
  function asset(id) { return D.assets.assets.find((a) => a.id === id); }
  function check(id) { return (D.checks.assets || {})[id] || null; }

  /* Deterministic ranking used for exception list and "what changed".
     score = 0.45 * recency + 0.35 * materiality + 0.10 * confidence + 0.10 * thesis effect */
  function rankScore(row) {
    const days = Math.max(0, (parseDate(D.site.as_of) - parseDate(row.date)) / dayMs);
    const recency = Math.max(0, 1 - days / 365);
    const mat = { high: 1, medium: 0.6, low: 0.25 }[row.materiality] || 0.25;
    const conf = { High: 1, Medium: 0.6, Low: 0.3 }[row.confidence] || 0.3;
    const eff = { breaks: 0.3, watch: 0.15, confirms: 0.1, neutral: 0 }[row.thesis_effect] || 0;
    return 0.45 * recency + 0.35 * mat + 0.10 * conf + 0.10 * eff;
  }
  const withScore = (rows) => rows.map((r) => Object.assign({}, r, { _score: rankScore(r) })).sort((a, b) => b._score - a._score || (a.date < b.date ? 1 : -1));
  const newRows = () => D.evidence.rows.filter((r) => r.date > D.evidence.last_review_date);

  function chipsForRow(r) {
    let h = "";
    if (r.date > D.evidence.last_review_date) h += `<span class="chip new">NEW SINCE REVIEW</span>`;
    h += `<span class="chip ${r.thesis_effect}">THESIS: ${esc(r.thesis_effect.toUpperCase())}</span>`;
    h += `<span class="chip ${r.confidence === "High" ? "high" : r.confidence === "Medium" ? "med" : "low"}">CONFIDENCE: ${esc(r.confidence.toUpperCase())}</span>`;
    h += `<span class="chip ${r.materiality === "high" ? "high" : r.materiality === "medium" ? "med" : "low"}">MATERIALITY: ${esc(r.materiality.toUpperCase())}</span>`;
    (r.decisions || []).forEach((d) => { h += `<span class="chip dec">${esc(d)}</span>`; });
    return h;
  }

  function extraLinks(r) {
    return (r.extra_sources || []).map((s) => ` <a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.label)} ↗</a>`).join("");
  }

  function sourceLink(r) {
    return `<a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">${esc(r.source_type)} ↗</a>${extraLinks(r)}`;
  }

  function rankCard(r, idx) {
    const c = company(r.company_id);
    return `<div class="rank-card">
      <div class="rank-num">${idx != null ? String(idx + 1).padStart(2, "0") : "+"}</div>
      <div>
        <div class="rank-head">
          <span class="co">${esc(c.name)}</span>
          <span class="tick">${esc(c.ticker)} · ${esc(c.exchange)} · ${esc(c.country)}</span>
          <span class="chip">${esc(r.event_type)}</span>
          <span class="chip">${esc(r.category)}</span>
        </div>
        <div class="ev-title">${esc(r.title_original)}</div>
        <div class="ev-sum">${esc(r.summary_en)}</div>
        <div class="ev-mag">MAGNITUDE: ${esc(r.magnitude_text)}</div>
        <div class="ev-foot">
          <span class="mono">${esc(r.date)} · as-of: ${esc(r.date_as_of)}</span>
          ${chipsForRow(r)}
          ${sourceLink(r)}
          <span title="Composite rank score: recency 45%, materiality 35%, confidence 10%, thesis effect 10%">rank ${r._score.toFixed(2)}</span>
        </div>
      </div>
    </div>`;
  }

  /* ---------- views ---------- */

  function viewChanged() {
    const news = withScore(newRows());
    const rows = D.evidence.rows;
    const physChecked = D.assets.assets.filter((a) => (check(a.id) || {}).status === "checked").length;
    const countries = Array.from(new Set(D.companies.map((c) => c.country)));
    const decNew = Array.from(new Set(news.flatMap((r) => r.decisions)));
    const totalRows = rows.length;

    let h = `<h1>What changed since the last review</h1>
    <p class="sub">Review window: <strong>${esc(D.evidence.last_review_date)}</strong> to <strong>${esc(D.site.as_of)}</strong>.
    Next Monday review pack: <strong>${esc(D.site.next_review_label)}</strong>.
    This screen ranks the evidence rows filed after the last review and the physical-reality checks run today.</p>`;

    h += `<div class="stat-strip">
      <div class="stat"><div class="v">${news.length}</div><div class="l">New evidence rows since ${esc(D.evidence.last_review_date)}</div></div>
      <div class="stat"><div class="v">${D.companies.length}</div><div class="l">Companies in starter universe</div></div>
      <div class="stat"><div class="v">${countries.length}</div><div class="l">Countries covered</div></div>
      <div class="stat"><div class="v">${totalRows}</div><div class="l">Cited evidence rows in total</div></div>
      <div class="stat good"><div class="v">${physChecked}/${D.assets.assets.length}</div><div class="l">Registered assets with free Sentinel-2 scenes within about 650 m of a recorded point (last 90 days)</div></div>
      <div class="stat warn"><div class="v">${D.checks.physical_changes_claimed}</div><div class="l">Physical changes claimed (change analysis not run)</div></div>
    </div>`;

    h += `<h2>New evidence rows ranked <span class="count">${news.length} rows · ${esc(decNew.join(" / "))}</span></h2>`;
    if (!news.length) {
      h += `<div class="empty">No new evidence rows since ${esc(D.evidence.last_review_date)}.</div>`;
    } else {
      h += `<div class="rank-list">${news.map((r, i) => rankCard(r, i)).join("")}</div>`;
    }

    h += `<h2>Physical reality checks run on ${esc(D.site.as_of)}</h2>
    <div class="panel">
      <div class="note">${esc(D.checks.method)}</div>
      <div class="note" style="margin-top:6px">Result: <strong>${physChecked} of ${D.assets.assets.length}</strong> registered assets have free Sentinel-2 L2A scenes within about 650 m of a recorded point in the last 90 days. The point source is named on each card: OpenStreetMap Nominatim, or an official site map, public map place data, Global Energy Monitor wiki or GLEIF. It is not the plant polygon for every asset.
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
      <div class="stat"><div class="v">${rows.length}</div><div class="l">Evidence rows touching ${esc(key)}</div></div>
      <div class="stat"><div class="v">${cos.length}</div><div class="l">Companies touched</div></div>
      <div class="stat"><div class="v">${rows.filter((r) => r.date > D.evidence.last_review_date).length}</div><div class="l">Rows new since last review</div></div>
      <div class="stat ${rows.filter((r) => r.thesis_effect === "breaks").length ? "bad" : ""}"><div class="v">${rows.filter((r) => r.thesis_effect === "breaks").length}</div><div class="l">Rows that break a thesis line</div></div>
    </div>`;

    if (key === "Trim") {
      h += `<div class="panel"><div class="note warn"><strong>Missing data warning.</strong> The Trim question depends on price versus evidence, local retail attention and position liquidity. This starter set has <strong>no verified price, attention or liquidity feed</strong> (free data only, not checked). The rows below are filed capital-return signals that touch Trim; they are not a complete Trim screen.</div></div>`;
    }
    if (key === "Enter") {
      h += `<div class="panel"><div class="note"><strong>Enter coverage:</strong> this demo shows evidence that touches the Enter question. Valuation, the three-year bear and base return test and price zones are <em>not checked</em>: the portfolio manager owns those assumptions and no target price is shown.</div></div>`;
    }
    if (key === "Hold") {
      h += `<div class="panel"><div class="note">Hold combines quality persistence, reinvention, capital allocation and minority treatment. Quality scores are <em>not computed</em> in this demo; each row below is filed evidence a reviewer can read at the source.</div></div>`;
    }

    h += `<h2>Evidence rows touching ${esc(key)} <span class="count">${rows.length}</span></h2>`;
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
        h += `<tr><td><span class="co">${esc(c.name)}</span></td><td class="num">${esc(c.ticker)}</td><td>${esc(c.country)}</td><td>${esc(c.sector)}</td><td class="num">${cr.length}</td>
          <td class="num"><span class="chip confirms">${cf} confirm</span> <span class="chip breaks">${br} break</span> <span class="chip watch">${wa} watch</span></td></tr>`;
      });
      h += `</tbody></table></div>`;
    }
    return h;
  }

  function ledgerRows() {
    const L = STATE.ledger;
    let rows = withScore(D.evidence.rows);
    if (L.decision !== "All") rows = rows.filter((r) => (r.decisions || []).includes(L.decision));
    if (L.country !== "All") rows = rows.filter((r) => company(r.company_id).country === L.country);
    if (L.text.trim()) {
      const q = L.text.trim().toLowerCase();
      rows = rows.filter((r) => {
        const c = company(r.company_id);
        return [c.name, c.ticker, c.sector, r.event_type, r.category, r.summary_en, r.magnitude_text].join(" ").toLowerCase().includes(q);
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
    const countries = Array.from(new Set(D.companies.map((c) => c.country))).sort();
    let h = `<h1>Evidence Ledger</h1>
    <p class="sub">Starter set of ${D.evidence.rows.length} cited rows across ${D.companies.length} international small-cap companies.
    Each row: company, country, event, date, magnitude versus shares outstanding / free float / market cap, source link to the primary filing or notice, confidence, and the decision it touches.
    Magnitudes marked <em>derived</em> use only numbers stated in the cited sources; the inputs are in the magnitude text.
    Rows with no traceable magnitude say <em>not enough data</em>.</p>`;

    h += `<div class="filters">
      <label>Decision <select id="f-dec"><option value="All">All decisions</option>${DECISIONS.map((d) => `<option ${L.decision === d.key ? "selected" : ""}>${d.key}</option>`).join("")}</select></label>
      <label>Country <select id="f-country"><option value="All">All countries</option>${countries.map((c) => `<option ${L.country === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></label>
      <label>Search <input id="f-text" type="search" placeholder="company, sector, event, text…" value="${esc(L.text)}"></label>
      <span class="small">Showing <strong>${rows.length}</strong> of ${D.evidence.rows.length} rows. Click a column header to sort.</span>
    </div>`;

    h += `<div class="table-wrap"><table><thead><tr>
      <th data-sort="date">Date</th><th data-sort="company">Company</th><th>Country</th><th data-sort="event_type">Event</th>
      <th>Magnitude vs float / market cap</th><th data-sort="decision">Decision</th><th data-sort="confidence">Confidence</th><th>Thesis</th><th>Primary source</th></tr></thead><tbody>`;
    rows.forEach((r) => {
      const c = company(r.company_id);
      h += `<tr>
        <td class="date">${esc(r.date)}${r.date > D.evidence.last_review_date ? '<br><span class="chip new">NEW</span>' : ""}</td>
        <td><span class="co">${esc(c.name)}</span><br><span class="loc">${esc(c.ticker)} · ${esc(c.exchange)}</span></td>
        <td>${esc(c.country)}</td>
        <td class="sum"><strong>${esc(r.event_type)}</strong><br><span class="small">${esc(r.title_original)}</span><br>${esc(r.summary_en)}</td>
        <td class="num" style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text)}</td>
        <td class="num">${(r.decisions || []).map((d) => `<span class="chip dec">${esc(d)}</span>`).join(" ")}</td>
        <td class="num"><span class="chip ${r.confidence === "High" ? "high" : r.confidence === "Medium" ? "med" : "low"}">${esc(r.confidence)}</span><br><span class="small">${esc(r.confidence_note)}</span></td>
        <td class="num"><span class="chip ${r.thesis_effect}">${esc(r.thesis_effect)}</span></td>
        <td class="src">${sourceLink(r)}<br><span class="small">${esc(r.source_url).slice(0, 58)}…</span></td>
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
        const st = ch.status === "checked" ? `free Sentinel-2 scenes available (${ch.stac.count_capped === true ? "at least " : ""}${ch.stac.scenes_in_window} in 90 days)` : "asset registered, no free image check yet";
        return `${esc(a.name)}: ${st}`;
      });
      const linkRow = (r) => `<div class="ev-link"><span class="d">${esc(r.date)}</span><span class="chip ${r.thesis_effect}">${esc(r.thesis_effect)}</span><span>${esc(r.event_type)}. ${esc(r.magnitude_text)} <a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">source ↗</a>${extraLinks(r)}</span></div>`;
      h += `<div class="contract">
        <div class="contract-top">
          <div><h3>${esc(c.name)}</h3><div class="meta">${esc(c.ticker)} · ${esc(c.exchange)} · ${esc(c.country)} · ${esc(c.sector)} · lifecycle: ${esc(c.lifecycle)}</div></div>
          <div>${rows.map((r) => `<span class="chip ${r.thesis_effect}">${esc(r.thesis_effect)}</span>`).slice(0, 4).join(" ")}</div>
        </div>
        <div class="thesis"><strong>Thesis:</strong> ${esc(c.thesis)}</div>
        <h3 style="margin-top:8px">Kill criteria</h3>
        <ul>${c.kill_criteria.map((k) => `<li>${esc(k)}</li>`).join("")}</ul>
        <h3>Evidence that confirms (${cf.length})</h3>
        ${cf.length ? cf.map(linkRow).join("") : '<div class="small">None in the starter set.</div>'}
        <h3>Evidence that breaks or challenges (${br.length})</h3>
        ${br.length ? br.map(linkRow).join("") : '<div class="small">None in the starter set.</div>'}
        <h3>Watch items (${wa.length})</h3>
        ${wa.length ? wa.map(linkRow).join("") : '<div class="small">None in the starter set.</div>'}
        <div class="kv">
          <span>Market cap: <b>${c.market_cap.value ? esc(c.market_cap.value + " " + c.market_cap.unit) + " at " + esc(c.market_cap.as_of) : "not verified"}</b>${/third-party|quote page/i.test(c.market_cap.note || "") ? " (" + esc(c.market_cap.note) + ")" : ""}</span>
          <span>Free float: <b>${esc(c.free_float.value || "not checked")}</b>${/third-party|quote page/i.test(c.free_float.note || "") ? " (" + esc(c.free_float.note) + ")" : ""}</span>
        </div>
        <div class="kv"><span>Physical assets: <b>${assetBits.join("; ")}</b></span></div>
        ${hasCheckedPhysical ? "" : '<div class="note">No physical check for this name yet. This view covers registered assets only.</div>'}
        <div class="kv"><span>Next review: <b>${esc(D.site.next_review_label)}</b></span></div>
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
    const kv = (obj) => Object.keys(obj).sort((a, b) => obj[b] - obj[a]).map((k) => `<tr><td>${esc(k)}</td><td class="num">${obj[k]}</td></tr>`).join("");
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
        <div class="small">Review date: <strong>${esc(D.site.next_review_label)}</strong> · auto-drafted from the Evidence Ledger · window since <strong>${esc(D.evidence.last_review_date)}</strong></div></div>
        <div><span class="pill warn">RESEARCH DEMO · NOT INVESTMENT ADVICE</span> <span class="pill">NO CUSTOMER COMMITMENT</span></div>
      </div>

      <div class="pack-sec"><h2><span class="no">01</span>Review window and coverage</h2>
        <div class="note">${D.companies.length} companies across ${Object.keys(byCountry).length} countries (${Object.keys(byCountry).sort().join(", ")}).
        ${rows.length} cited evidence rows. <strong>${news.length}</strong> new evidence rows since ${esc(D.evidence.last_review_date)}, touching <strong>${newCos.size}</strong> companies
        (${Array.from(newCos).map((id) => esc(company(id).name)).join(", ")}) and ${newCountries.size} countries (${Array.from(newCountries).join(", ")}).</div>
      </div>

      <div class="pack-sec"><h2><span class="no">02</span>Exposures (starter universe, not a portfolio)</h2>
        <div class="grid2">
          <div><h3>By country</h3><table class="mini-table"><thead><tr><th>Country</th><th class="num">Names</th></tr></thead><tbody>${kv(byCountry)}</tbody></table></div>
          <div><h3>By lifecycle stage</h3><table class="mini-table"><thead><tr><th>Stage</th><th class="num">Names</th></tr></thead><tbody>${kv(byLife)}</tbody></table></div>
        </div>
        <div class="small" style="margin-top:6px">No portfolio weights, position sizes or prices are shown: this demo has <em>no position data and no price feed</em>. Exposures are counts of the starter universe only.</div>
      </div>

      <div class="pack-sec"><h2><span class="no">03</span>Holdings evidence changes (new since ${esc(D.evidence.last_review_date)})</h2>
        ${news.length ? `<div class="rank-list">${news.map((r, i) => rankCard(r, i)).join("")}</div>` : '<div class="empty">No new evidence rows in this window.</div>'}
      </div>

      <div class="pack-sec"><h2><span class="no">04</span>Trends versus noise</h2>
        <div class="note">Trends that repeat across names: <strong>guidance credibility risk</strong> (${breaks.filter((r) => r.category === "Guidance credibility").length} break rows: Heidelberg, Wacker Neuson, Ponsse),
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
          return `<tr><td><strong>${esc(c.name)}</strong> <span class="loc">(${esc(c.ticker)})</span></td><td>${esc(c.country)}</td><td>${rs.map((r) => esc(r.event_type)).join("; ")}</td><td class="num">${rs.map((r) => esc(r.date)).join(", ")}</td><td><span class="chip ${rs[0].thesis_effect}">${esc(rs[0].thesis_effect)}</span></td></tr>`;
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
    <p class="sub">Maximum five items. Only rows filed after the last review (${esc(D.evidence.last_review_date)}) are eligible, ranked by recency, materiality, confidence and thesis effect.
    Silence is a feature for a patient holder: if nothing new is filed, the list stays empty.</p>`;
    if (!items.length) {
      h += `<div class="empty">No exceptions today. No evidence row is newer than the last review.</div>`;
      return h;
    }
    h += `<div class="exc rank-list">${items.map((r, i) => {
      const c = company(r.company_id);
      const cur = STATE.triage[r.id];
      const btn = (k) => `<button data-triage="${r.id}" data-val="${k}" class="${cur === k ? "on" : ""}">${k}</button>`;
      return `<div class="rank-card">
        <div class="rank-num">${String(i + 1).padStart(2, "0")}</div>
        <div>
          <div class="rank-head">
            <span class="co">${esc(c.name)}</span><span class="tick">${esc(c.ticker)} · ${esc(c.country)}</span>
            <span class="chip">${esc(r.event_type)}</span>
            ${(r.decisions || []).map((d) => `<span class="chip dec">${esc(d)}</span>`).join(" ")}
          </div>
          <div class="ev-sum">${esc(r.summary_en)}</div>
          <div class="ev-mag">MAGNITUDE: ${esc(r.magnitude_text)}</div>
          <div class="ev-foot">
            <span class="mono">${esc(r.date)} · ${esc(r.date_as_of)}</span>
            ${chipsForRow(r)}
            ${sourceLink(r)}
          </div>
          <div class="triage" aria-label="Demo triage">
            <span class="small" style="align-self:center">Demo triage (not saved, nothing sent):</span>
            ${btn("useful")}${btn("noise")}${btn("already knew")}${btn("acted")}
          </div>
        </div>
      </div>`;
    }).join("")}</div>
    <div class="panel" style="margin-top:12px"><div class="note">Triage buttons work in this browser tab only. This demo has no server and stores no decision journal. A real deployment would record the triage, reason, evidence link and date.</div></div>`;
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
      const coords = `${ch.lat.toFixed(4)}, ${ch.lon.toFixed(4)}`;
      const pointSrc = ch.point_source || (ch.geocoded ? ch.geocoded.source : "source noted in the registry");
      const geoNote = ch.geocoded ? `Point source: ${esc(pointSrc)} (town or street centroid, not the plant polygon): ${esc(ch.geocoded.matched)}.` : `Point source: ${esc(pointSrc)} (not the plant polygon for every asset).`;
      obs = `<div class="obs">
        <div><span class="k">STATUS:</span> free Sentinel-2 L2A scenes exist over the registered point</div>
        <div><span class="k">SCENES IN 90-DAY WINDOW:</span> ${s.count_capped === true ? "at least " + s.scenes_in_window : s.scenes_in_window} (${s.count_capped === true ? "at least " + s.scenes_under_30pct_cloud : s.scenes_under_30pct_cloud} with cloud cover under 30%)</div>
        <div><span class="k">WINDOW:</span> ${esc(s.window_start)} to ${esc(s.window_end)}</div>
        <div><span class="k">LATEST SCENE:</span> ${esc((latest.datetime || "").slice(0, 10))} · cloud ${latest.cloud_cover != null ? latest.cloud_cover.toFixed(1) + "%" : "n/a"} · ${esc(latest.id || "")}</div>
        ${low ? `<div><span class="k">CLEAREST SCENE:</span> ${esc((low.datetime || "").slice(0, 10))} · cloud ${low.cloud_cover.toFixed(1)}% · ${esc(low.id)}</div>` : `<div><span class="k">CLEAREST SCENE:</span> none under 30% cloud in window</div>`}
        <div><span class="k">POINT:</span> ${coords}</div>
        <div><span class="k">CHECK AS-OF:</span> ${esc(D.checks.as_of)}</div>
      </div>
      <div class="small">${geoNote} Scenes are counted within about 650 m of this point.</div>
      <div class="claim"><b>No physical change claimed.</b> Change detection (footprint, yard, stockpile, construction stage) was not run. A free image being available is not evidence of activity or idleness.</div>`;
    } else {
      obs = `<div class="obs"><div><span class="k">STATUS:</span> asset registered, no free image check yet</div><div><span class="k">REASON:</span> ${esc(ch.note || "no verified address or coordinates")}</div></div>
      <div class="claim"><b>No physical observation.</b> The asset is registered from the cited source only. No image was checked, so nothing is claimed about the site.</div>`;
    }
    return `<div class="asset ${cls}">
      <div class="name">${esc(a.name)}</div>
      <div class="where">${esc(c.name)} (${esc(c.ticker)}, ${esc(c.country)}) · ${esc(a.asset_type)} · ${esc(a.location)}</div>
      ${obs}
      <div class="small">Asset source: <a href="${esc(a.source)}" target="_blank" rel="noopener noreferrer">${esc(a.source_note)} ↗</a></div>
    </div>`;
  }

  function viewPhysical() {
    const checked = D.assets.assets.filter((a) => (check(a.id) || {}).status === "checked").length;
    let h = `<h1>Physical Reality</h1>
    <p class="sub">Asset-heavy names only. This view does one thing with free data: it asks the open Sentinel-2 archive whether scenes exist within about 650 m of the recorded point for each registered asset.
    The point comes from OpenStreetMap Nominatim or from another published source named on the card (official site map, public map place data, Global Energy Monitor wiki or GLEIF). It is not the plant polygon for every asset. That is an <strong>availability check</strong>, not change detection. <strong>No physical change is claimed anywhere on this page.</strong></p>
    <div class="panel">
      <div class="note"><strong>Method (as of ${esc(D.checks.as_of)}):</strong> ${esc(D.checks.method)}</div>
      <div class="note" style="margin-top:6px"><strong>Result:</strong> ${checked} of ${D.assets.assets.length} registered assets have free Sentinel-2 scenes within about 650 m of the recorded point in the last 90 days; the rest are marked <em>asset registered, no free image check yet</em>. The point is not the plant polygon for every asset; each card names the point source and shows the matched place name where OpenStreetMap Nominatim was used.</div>
      <div class="note warn" style="margin-top:6px"><strong>What this is not:</strong> no footprint, yard, stockpile, ship or construction measurement was run. No claim is made that a plant is busy, idle, expanding or damaged. Free optical scenes are cloud dependent; the Sentinel-2 revisit is nominal at about 5 days, and cloud cover and high-latitude winter light can leave gaps. Commercial imagery (Planet, SkySat, SAR) was not bought or used.</div>
    </div>
    <h2>Registered assets <span class="count">${D.assets.assets.length} assets · ${D.companies.length} companies</span></h2>
    <div class="asset-grid">${D.assets.assets.map((a) => assetCard(a)).join("")}</div>`;
    return h;
  }

  /* ---------- shell ---------- */

  function tabsHtml() {
    let h = `<button data-view="changed" class="${STATE.view === "changed" ? "active" : ""}">What changed</button>`;
    h += `<span class="grp"><span class="grp-label">DECISIONS</span>`;
    DECISIONS.forEach((d) => {
      h += `<button class="dec ${STATE.view === "dec-" + d.key ? "active" : ""}" data-view="dec-${d.key}">${d.key}</button>`;
    });
    h += `</span>`;
    const rest = [["ledger", "Evidence Ledger"], ["contracts", "Thesis contracts"], ["monday", "Monday pack"], ["exceptions", "Daily exceptions"], ["physical", "Physical Reality"]];
    rest.forEach(([k, label]) => { h += `<button data-view="${k}" class="${STATE.view === k ? "active" : ""}">${label}</button>`; });
    return h;
  }

  function render() {
    $("#tabs").innerHTML = tabsHtml();
    const v = STATE.view;
    let html;
    if (v === "changed") html = viewChanged();
    else if (v.startsWith("dec-")) html = viewDecision(v.slice(4));
    else if (v === "ledger") html = viewLedger();
    else if (v === "contracts") html = viewContracts();
    else if (v === "monday") html = viewMonday();
    else if (v === "exceptions") html = viewExceptions();
    else if (v === "physical") html = viewPhysical();
    else html = viewChanged();
    if (STATE.unknownHash) html = `<div class="panel"><div class="note">Unknown link. Showing What changed instead.</div></div>` + html;
    $("#view").innerHTML = html;
    bindView();
    window.scrollTo(0, 0);
  }

  function bindView() {
    if (STATE.view === "ledger") {
      const fd = $("#f-dec"), fc = $("#f-country"), ft = $("#f-text");
      if (fd) fd.onchange = () => { STATE.ledger.decision = fd.value; render(); };
      if (fc) fc.onchange = () => { STATE.ledger.country = fc.value; render(); };
      if (ft) {
        ft.oninput = () => {
          STATE.ledger.text = ft.value;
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
          render();
        };
      });
    }
    $$("[data-triage]").forEach((b) => {
      b.onclick = () => { STATE.triage[b.getAttribute("data-triage")] = b.getAttribute("data-val"); render(); };
    });
  }

  function setView(v) {
    STATE.view = v;
    STATE.unknownHash = "";
    if (location.hash !== "#" + v) history.replaceState(null, "", "#" + v);
    render();
  }

  function boot() {
    Promise.all([
      fetch("data/site.json").then((r) => r.json()),
      fetch("data/companies.json").then((r) => r.json()),
      fetch("data/evidence.json").then((r) => r.json()),
      fetch("data/assets.geo.json").then((r) => r.json()),
      fetch("data/physical_checks.json").then((r) => r.json())
    ]).then(([site, comp, ev, assets, checks]) => {
      D = { site, companies: comp.companies, evidence: ev, assets, checks };
      D.assets.assets.forEach((a) => {
        const ch = (checks.assets || {})[a.id];
        if ((a.lat == null || a.lon == null) && ch && ch.lat != null) { a.lat = ch.lat; a.lon = ch.lon; }
      });
      $("#asof-date").textContent = D.site.as_of;
      $("#owner-line").textContent = `${D.site.owner} · ${D.site.owner_mailing_address}`;
      $("#foot-meta").textContent = `Evidence rows: ${D.evidence.rows.length} · Companies: ${D.companies.length} · Physical checks: ${D.checks.as_of}`;
      const hash = location.hash.replace("#", "");
      const valid = ["changed", "ledger", "contracts", "monday", "exceptions", "physical"].concat(DECISIONS.map((d) => "dec-" + d.key));
      STATE.unknownHash = hash && !valid.includes(hash) ? hash : "";
      STATE.view = valid.includes(hash) ? hash : "changed";
      $("#tabs").addEventListener("click", (e) => {
        const b = e.target.closest("button[data-view]");
        if (b) setView(b.getAttribute("data-view"));
      });
      render();
    }).catch(() => {
      $("#view").innerHTML = `<div class="empty">Could not load data files. Check your connection, or open dist/lizard-demo-offline.html from the project folder.</div>`;
    });
  }

  window.addEventListener("hashchange", () => {
    if (!D) return;
    const hash = location.hash.replace("#", "");
    if (!hash || hash === STATE.view) return;
    const ok = ["changed", "ledger", "contracts", "monday", "exceptions", "physical"].concat(DECISIONS.map((d) => "dec-" + d.key));
    if (ok.includes(hash)) {
      STATE.unknownHash = "";
      STATE.view = hash;
      render();
    } else {
      STATE.unknownHash = hash;
      STATE.view = "changed";
      render();
    }
  });

  document.addEventListener("DOMContentLoaded", boot);
})();
