/* Macro Research › Recherche macro : éditeur de cartes causales (sans dépendance, sans build).
 *
 * Stockage : JSON Canvas 1.0 (jsoncanvas.org) + clé `horacle` (sens, preuve, état) — voir orchestrator/causal_maps.py.
 * Rendu : SVG, nœuds en <foreignObject> pour le texte. Couleur = signal : flèche + bleue, flèche − rouge, renvoi gris ;
 * trait plein épais = validé, plein fin = documenté, pointillé = hypothèse.
 *
 * Gestes : double-clic sur le fond = variable ; glisser un nœud = déplacer ; glisser une poignée = relier ;
 * glisser le fond = se déplacer ; Maj + glisser le fond = sélection ; molette = défiler, Cmd/Ctrl + molette = zoom ;
 * Suppr = supprimer ; Cmd+Z / Cmd+Maj+Z = annuler / rétablir ; Cmd+D = dupliquer ; Entrée = éditer ; Échap = quitter.
 * Coller une image ou la déposer sur la carte = nœud image ; déposer un article de la palette = nœud source.
 */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const PROOF = { valide: "validé", documente: "documenté", hypothese: "hypothèse" };
  const KIND = { variable: "Variable", instrument: "Instrument", note: "Note" };
  const STATE = { up: "↑", down: "↓", flat: "=" };
  // maillons vivants (moteur d'analyse, orchestrator/analysis_engine.py)
  const FACTS = { price: "Cours", trend: "Tendance", cot: "COT", surprise: "Surprise économique", news: "Sentiment des news", release: "Publication" };
  const ZONES = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "CNY"];
  const NEED = { price: ["symbol"], trend: ["symbol"], cot: ["code"], surprise: ["ccy"], news: ["zone"], release: ["ccy", "q"] };
  const DOMAINS = ["banques centrales", "inflation", "croissance", "emploi", "taux", "change", "matières premières", "géopolitique", "risque", "flux", "budget", "autre"];
  const ST_LABEL = { tenu: "tenu", rompu: "rompu", inconnu: "inconnu" };
  const uid = () => Math.random().toString(16).slice(2, 14);
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  let H = {}; // helpers fournis par app.js : esc, safeUrl, toast, mdInline

  // ── géométrie ────────────────────────────────────────────────────────────────────────────────────────
  const center = (n) => [n.x + n.width / 2, n.y + n.height / 2];
  function sideToward(a, b) {
    const [ax, ay] = center(a), [bx, by] = center(b);
    const dx = bx - ax, dy = by - ay;
    return Math.abs(dx) * a.height > Math.abs(dy) * a.width ? (dx > 0 ? "right" : "left") : (dy > 0 ? "bottom" : "top");
  }
  function anchor(n, side) {
    if (side === "left") return [n.x, n.y + n.height / 2, -1, 0];
    if (side === "right") return [n.x + n.width, n.y + n.height / 2, 1, 0];
    if (side === "top") return [n.x + n.width / 2, n.y, 0, -1];
    return [n.x + n.width / 2, n.y + n.height, 0, 1];
  }
  function edgeGeom(e, A, B) {
    const fs = e.fromSide || sideToward(A, B), ts = e.toSide || sideToward(B, A);
    const [x1, y1, nx1, ny1] = anchor(A, fs), [x2, y2, nx2, ny2] = anchor(B, ts);
    const d = Math.min(160, Math.max(40, Math.hypot(x2 - x1, y2 - y1) / 2.4));
    const c1 = [x1 + nx1 * d, y1 + ny1 * d], c2 = [x2 + nx2 * d, y2 + ny2 * d];
    const at = (t) => {
      const u = 1 - t;
      return [u * u * u * x1 + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * x2,
        u * u * u * y1 + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * y2];
    };
    return { path: `M${x1},${y1} C${c1[0]},${c1[1]} ${c2[0]},${c2[1]} ${x2},${y2}`, mid: at(0.5) };
  }
  const inside = (n, g) => n !== g && n.x >= g.x && n.y >= g.y && n.x + n.width <= g.x + g.width && n.y + n.height <= g.y + g.height;

  // ── aperçu statique (vue Thèses) ─────────────────────────────────────────────────────────────────────
  function preview(doc, w = 360, h = 180) {
    const esc = H.esc || ((s) => String(s));
    const ns = (doc && doc.nodes) || [];
    if (!ns.length) return `<svg class="cm-prev" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}"></svg>`;
    const minX = Math.min(...ns.map((n) => n.x)) - 20, minY = Math.min(...ns.map((n) => n.y)) - 20;
    const maxX = Math.max(...ns.map((n) => n.x + n.width)) + 20, maxY = Math.max(...ns.map((n) => n.y + n.height)) + 20;
    const by = Object.fromEntries(ns.map((n) => [n.id, n]));
    const edges = ((doc && doc.edges) || []).map((e) => {
      const A = by[e.fromNode], B = by[e.toNode];
      if (!A || !B) return "";
      const s = (e.horacle || {}).sign;
      return `<path d="${edgeGeom(e, A, B).path}" class="cm-pe ${s === "+" ? "p" : s === "-" ? "n" : ""} ${(e.horacle || {}).proof || ""}"/>`;
    }).join("");
    const nodes = ns.filter((n) => n.type !== "group").map((n) => {
      const k = (n.horacle || {}).kind;
      const label = n.type === "text" ? n.text : n.type === "link" ? ((n.horacle || {}).title || n.url) : n.type === "file" ? "image" : n.label;
      return `<g><rect x="${n.x}" y="${n.y}" width="${n.width}" height="${n.height}" class="cm-pn ${k}"/>
        <text x="${n.x + 10}" y="${n.y + 24}" class="cm-pt">${esc(String(label || "").replace(/[#*_`]/g, "").slice(0, 28))}</text></g>`;
    }).join("");
    return `<svg class="cm-prev" viewBox="${minX} ${minY} ${maxX - minX} ${maxY - minY}" width="${w}" height="${h}" preserveAspectRatio="xMidYMid meet">${edges}${nodes}</svg>`;
  }

  // ── éditeur ──────────────────────────────────────────────────────────────────────────────────────────
  function mount(root, opts) {
    H = opts.helpers || H;
    const esc = H.esc, toast = H.toast || (() => {});
    const st = {
      map: null, doc: { nodes: [], edges: [] }, version: 0, dirty: false, saving: false,
      view: { x: 0, y: 0, k: 1 }, sel: new Set(), selEdge: null, undo: [], redo: [],
      scenario: false, shocks: {}, result: null, editing: null, panel: "", destroyed: false, listQ: "", srcQ: "",
      live: null, facts: null, bindDraft: {},
    };
    const api = async (method, path, body) => {
      const r = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
      const t = await r.text();
      let d;
      try { d = JSON.parse(t); } catch { d = { ok: r.ok, text: t }; }
      if (!r.ok) { const err = new Error((d && d.detail) || `HTTP ${r.status}`); err.status = r.status; throw err; }
      return d;
    };

    root.innerHTML = `<div class="cm">
      <aside class="cm-side">
        <div class="cm-side-h"><b>Cartes</b><button class="btn btn-sm" data-cm="new">Nouvelle carte</button></div>
        <input class="input cm-q" id="cm-q" placeholder="Chercher une carte">
        <ul class="cm-list" id="cm-list"><li class="skeleton">Lecture…</li></ul>
        <div class="cm-side-h"><b>Sources</b><span class="muted">glisser sur la carte</span></div>
        <input class="input cm-q" id="cm-src-q" placeholder="Research Platform : Fed, carry, JPY…">
        <ul class="cm-src" id="cm-src"></ul>
      </aside>
      <section class="cm-main">
        <div class="cm-bar" id="cm-bar"></div>
        <div class="cm-stage" id="cm-stage" tabindex="0">
          <svg class="cm-svg" id="cm-svg"><defs>
            <marker id="cm-ar-p" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="cm-ah p"/></marker>
            <marker id="cm-ar-n" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="cm-ah n"/></marker>
            <marker id="cm-ar-o" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="cm-ah o"/></marker>
          </defs><g id="cm-vp"><g id="cm-groups"></g><g id="cm-edges"></g><g id="cm-nodes"></g><g id="cm-ghost"></g></g>
          <rect id="cm-marq" class="cm-marq" width="0" height="0" style="display:none"/></svg>
          <div class="cm-empty" id="cm-empty"></div>
          <div class="cm-zoom"><button data-cm="zin" title="Zoom avant">+</button><button data-cm="zout" title="Zoom arrière">−</button><button data-cm="fit" title="Tout voir">Ajuster</button></div>
        </div>
      </section>
      <aside class="cm-insp" id="cm-insp"></aside>
    </div>`;
    const $ = (s) => root.querySelector(s);
    const svg = $("#cm-svg"), vp = $("#cm-vp"), stage = $("#cm-stage");
    const byId = () => Object.fromEntries(st.doc.nodes.map((n) => [n.id, n]));

    // ── liste des cartes et palette de sources ──
    async function loadList() {
      try {
        const d = await api("GET", `/api/maps?q=${encodeURIComponent(st.listQ)}`);
        const ul = $("#cm-list");
        ul.innerHTML = d.maps.length ? d.maps.map((m) => `<li class="${st.map && st.map.id === m.id ? "on" : ""}" data-cm-open="${esc(m.id)}">
          <b>${esc(m.title)}</b><span class="muted">${esc([m.thesis, `${m.counts.causal} liens`, (m.updated_at || "").slice(0, 10)].filter(Boolean).join(" · "))}</span></li>`).join("")
          : `<li class="empty">Aucune carte. « Nouvelle carte » en crée une ; un agent aussi (outil causal_map_create).</li>`;
        return d.maps;
      } catch (e) { $("#cm-list").innerHTML = `<li class="note note-bad">${esc(e.message)}</li>`; return []; }
    }
    let srcT;
    async function loadSources() {
      const ul = $("#cm-src");
      try {
        const d = await api("GET", `/api/research/search?q=${encodeURIComponent(st.srcQ)}&days=${st.srcQ ? 60 : 2}&limit=25`);
        if (d.ok === false) throw new Error(d.error || "Research Platform indisponible");
        ul.innerHTML = (d.papers || []).map((p) => `<li draggable="true" data-ref="${esc(p.ref)}" data-title="${esc(p.title)}" data-url="${esc(p.url || "")}">
          <span class="cm-src-t">${esc(p.title)}</span><span class="muted">${esc([p.source, (p.published || "").slice(0, 10), p.ref].filter(Boolean).join(" · "))}</span>
          <button class="btn btn-ghost btn-xs" data-cm-add-src>Ajouter</button></li>`).join("") || `<li class="empty">Aucun article.</li>`;
      } catch (e) { ul.innerHTML = `<li class="note note-warn">${esc(e.message)}</li>`; }
    }

    // ── ouverture / sauvegarde ──
    async function open(id) {
      if (st.dirty) await save();
      try {
        const d = await api("GET", `/api/maps/${encodeURIComponent(id)}`);
        st.map = d.map; st.doc = d.map.doc; st.version = d.map.version; st.undo = []; st.redo = [];
        st.sel.clear(); st.selEdge = null; st.shocks = {}; st.result = null; st.scenario = false; st.panel = "";
        st.live = null; st.bindDraft = {};
        if (opts.onOpen) opts.onOpen(id);
        draw(); fit(); bar(); insp(); loadList(); scheduleLive(0);
      } catch (e) { toast(e.status === 404 ? "Carte introuvable" : e.message, true); }
    }
    // ── maillons vivants : fait du Hub du moment, tenu / rompu / inconnu ──
    const liveOf = (id) => st.live && (st.live.links || []).find((x) => x.node === id);
    const hasBind = () => st.doc.nodes.some((n) => (n.horacle || {}).bind);
    let liveT;
    function scheduleLive(ms) { clearTimeout(liveT); liveT = setTimeout(loadLive, ms == null ? 400 : ms); }
    async function loadLive() {
      if (!st.map || st.destroyed) return;
      if (!hasBind() && !st.doc.analysis) { st.live = null; return; }
      const id = st.map.id;
      try {
        const d = await api("GET", `/api/maps/${encodeURIComponent(id)}/live`);
        if (!st.map || st.map.id !== id) return;
        st.live = d; if (!drag && !st.editing) draw();
        const box = $("#cm-insp");
        if (!box.contains(document.activeElement)) insp();
      } catch { /* Hub muet : les badges restent */ }
    }
    async function loadFacts() {
      if (st.facts) return st.facts;
      try { st.facts = await api("GET", "/api/analysis/facts"); } catch { st.facts = { symbols: [], cot: [] }; }
      return st.facts;
    }
    const fmtV = (v) => (v == null ? "?" : `${v > 0 ? "+" : ""}${Math.abs(v) < 10 ? v.toFixed(2) : v.toFixed(1)}`.replace(".", ","));
    const factTxt = (f) => (f && f.ok ? `${f.label} ${fmtV(f.value)}${f.unit ? ` ${f.unit}` : ""}` : `${(f && f.label) || "fait"} : ${(f && f.error) || "indisponible"}`);

    async function create(title, thesis) {
      const d = await api("POST", "/api/maps", { title, thesis: thesis || "", doc: { nodes: [], edges: [] } });
      await open(d.map.id);
    }
    let saveT;
    function touch() {
      st.dirty = true; st.seq = (st.seq || 0) + 1; bar();
      clearTimeout(saveT); saveT = setTimeout(save, 900);
      if (st.scenario) runScenario();
    }
    async function save(extra) {
      if (!st.map || st.saving) return;
      clearTimeout(saveT);
      st.saving = true;
      const seq = st.seq;
      try {
        const d = await api("PUT", `/api/maps/${encodeURIComponent(st.map.id)}`, { doc: st.doc, version: st.version, author: "léo", ...(extra || {}) });
        st.map = d.map; st.version = d.map.version;
        // l'API normalise (ids, libellés des flèches) : on reprend sa copie si rien n'a bougé pendant l'envoi
        if (st.seq === seq) { st.dirty = false; if (!drag && !st.editing) { st.doc = d.map.doc; draw(); } }
        scheduleLive();
      } catch (e) {
        if (e.status === 409) { toast("La carte a été modifiée ailleurs (un agent ?) : rechargée.", true); st.dirty = false; st.saving = false; await open(st.map.id); return; }
        toast(`Carte non enregistrée : ${e.message}`, true);
      } finally { st.saving = false; bar(); }
      if (st.dirty) { clearTimeout(saveT); saveT = setTimeout(save, 600); }
    }
    // une modification d'agent arrive pendant que la carte est ouverte : on recharge si rien n'est en cours ici
    const poll = setInterval(async () => {
      if (st.destroyed || !root.isConnected) { clearInterval(poll); return; }
      if (!st.map || st.dirty || st.saving || st.editing || document.hidden) return;
      try {
        const d = await api("GET", `/api/maps?q=`);
        const m = d.maps.find((x) => x.id === st.map.id);
        if (m && m.version !== st.version) { await open(st.map.id); toast(`Carte mise à jour (v${m.version}${m.author ? `, ${m.author}` : ""})`); }
      } catch { /* hors ligne : on réessaie */ }
    }, 8000);
    const livePoll = setInterval(() => {
      if (st.destroyed || !root.isConnected) { clearInterval(livePoll); return; }
      if (!document.hidden) loadLive();
    }, 120000);

    function snapshot() { st.undo.push(clone(st.doc)); if (st.undo.length > 100) st.undo.shift(); st.redo = []; }
    function undo() { if (!st.undo.length) return; st.redo.push(clone(st.doc)); st.doc = st.undo.pop(); st.sel.clear(); st.selEdge = null; draw(); insp(); touch(); }
    function redo() { if (!st.redo.length) return; st.undo.push(clone(st.doc)); st.doc = st.redo.pop(); draw(); insp(); touch(); }

    // ── vue (pan / zoom) ──
    function applyView() { vp.setAttribute("transform", `translate(${st.view.x},${st.view.y}) scale(${st.view.k})`); stage.style.setProperty("--k", st.view.k); }
    function toWorld(cx, cy) { const r = svg.getBoundingClientRect(); return [(cx - r.left - st.view.x) / st.view.k, (cy - r.top - st.view.y) / st.view.k]; }
    function fit() {
      const ns = st.doc.nodes, r = svg.getBoundingClientRect();
      if (!ns.length || !r.width) { st.view = { x: r.width / 2 || 300, y: 120, k: 1 }; applyView(); return; }
      const minX = Math.min(...ns.map((n) => n.x)), minY = Math.min(...ns.map((n) => n.y));
      const maxX = Math.max(...ns.map((n) => n.x + n.width)), maxY = Math.max(...ns.map((n) => n.y + n.height));
      const k = clamp(Math.min((r.width - 80) / (maxX - minX || 1), (r.height - 80) / (maxY - minY || 1)), 0.25, 1.4);
      st.view = { k, x: (r.width - (maxX - minX) * k) / 2 - minX * k, y: (r.height - (maxY - minY) * k) / 2 - minY * k };
      applyView();
    }
    function zoomAt(f, cx, cy) {
      const r = svg.getBoundingClientRect();
      cx = cx ?? r.left + r.width / 2; cy = cy ?? r.top + r.height / 2;
      const k = clamp(st.view.k * f, 0.15, 3), px = cx - r.left, py = cy - r.top;
      st.view.x = px - (px - st.view.x) * (k / st.view.k); st.view.y = py - (py - st.view.y) * (k / st.view.k); st.view.k = k;
      applyView();
    }

    // ── rendu ──
    function el(tag, attrs, parent) {
      const x = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs || {})) x.setAttribute(k, v);
      if (parent) parent.appendChild(x);
      return x;
    }
    function nodeHtml(n) {
      const h = n.horacle || {}, r = st.result && st.result.nodes[n.id], shock = st.shocks[n.id];
      const stateBadge = h.state ? `<span class="cm-state ${h.state}">${STATE[h.state]}</span>` : "";
      const res = shock ? `<span class="cm-res shock ${shock > 0 ? "up" : "down"}">choc ${shock > 0 ? "↑" : "↓"}</span>`
        : r ? `<span class="cm-res ${r.direction}">${r.direction === "up" ? "↑ hausse" : r.direction === "down" ? "↓ baisse" : "? ambigu"}</span>` : "";
      if (n.type === "text") {
        const lines = String(n.text || "").split("\n");
        const body = lines.map((l) => {
          let t = H.mdInline ? H.mdInline(l) : esc(l);
          t = t.replace(/\[([^\]]+)\]\(((?:https?:\/\/|#)[^)\s]+)\)/g, (m, a, u) => `<a href="${u}" ${u.startsWith("#") ? "" : 'target="_blank" rel="noopener"'}>${a}</a>`);
          return `<div>${t || "&nbsp;"}</div>`;
        }).join("");
        const L = h.bind ? liveOf(n.id) : null;
        const live = !h.bind ? "" : L ? `<span class="cm-live ${L.status}" title="${esc(`${factTxt(L.fact)} · ${L.why}`)}">${ST_LABEL[L.status]} · ${esc(L.fact.ok ? `${fmtV(L.fact.value)}${L.fact.unit ? ` ${L.fact.unit}` : ""}` : "?")} · ${esc(FACTS[h.bind.type])}</span>`
          : `<span class="cm-live">${esc(FACTS[h.bind.type] || "fait")} · lecture…</span>`;
        return `<div class="cm-n-in">${stateBadge}${res}${live}<div class="cm-txt">${body || '<span class="faint">vide</span>'}</div>${h.note ? `<div class="cm-note">${esc(h.note)}</div>` : ""}</div>`;
      }
      if (n.type === "link") {
        const u = n.url || "", ref = h.ref;
        const href = u.startsWith("#") ? u : H.safeUrl(u) || "";
        let host = "";
        try { host = u.startsWith("http") ? new URL(u).hostname.replace(/^www\./, "") : u.startsWith("#") ? "Horacle" : ref || ""; } catch { host = ""; }
        return `<div class="cm-n-in cm-link">${res}<span class="cm-cap">source${ref ? ` · ${esc(ref)}` : ""}</span>
          <div class="cm-txt">${esc(h.title || u)}</div>${href ? `<a class="cm-open" href="${esc(href)}" ${href.startsWith("#") ? "" : 'target="_blank" rel="noopener"'}>${esc(host)} ↗</a>` : `<span class="muted">${esc(host)}</span>`}</div>`;
      }
      if (n.type === "file") return `<div class="cm-n-in cm-img"><img src="${esc(n.file)}" alt="" draggable="false"></div>`;
      return "";
    }
    function draw() {
      const gG = $("#cm-groups"), gE = $("#cm-edges"), gN = $("#cm-nodes");
      gG.innerHTML = ""; gE.innerHTML = ""; gN.innerHTML = "";
      const by = byId();
      for (const n of st.doc.nodes.filter((x) => x.type === "group")) {
        const g = el("g", { class: `cm-group ${st.sel.has(n.id) ? "sel" : ""}`, "data-id": n.id }, gG);
        el("rect", { x: n.x, y: n.y, width: n.width, height: n.height, class: "cm-g-box" }, g);
        const t = el("text", { x: n.x + 10, y: n.y - 8, class: "cm-g-label" }, g); t.textContent = n.label || "groupe";
        if (st.sel.has(n.id)) el("rect", { x: n.x + n.width - 6, y: n.y + n.height - 6, width: 12, height: 12, class: "cm-rs", "data-rs": n.id }, g);
      }
      for (const e of st.doc.edges) {
        const A = by[e.fromNode], B = by[e.toNode];
        if (!A || !B) continue;
        const h = e.horacle || {}, s = h.sign === "+" ? "p" : h.sign === "-" ? "n" : "o";
        const { path, mid } = edgeGeom(e, A, B);
        const g = el("g", { class: `cm-edge ${s} ${h.proof || ""} ${st.selEdge === e.id ? "sel" : ""}`, "data-eid": e.id }, gE);
        el("path", { d: path, class: "cm-hit" }, g);
        el("path", { d: path, class: "cm-line", "marker-end": e.toEnd === "none" ? "" : `url(#cm-ar-${s})` }, g);
        const lab = e.label || "";
        if (lab) {
          const txt = lab.length > 42 ? `${lab.slice(0, 41)}…` : lab;
          const w = Math.max(18, txt.length * 6.4 + 12);
          el("rect", { x: mid[0] - w / 2, y: mid[1] - 10, width: w, height: 20, class: "cm-lab-bg" }, g);
          const t = el("text", { x: mid[0], y: mid[1] + 4, class: "cm-lab", "text-anchor": "middle" }, g); t.textContent = txt;
        }
      }
      for (const n of st.doc.nodes.filter((x) => x.type !== "group")) {
        const h = n.horacle || {}, r = st.result && st.result.nodes[n.id];
        const lv = h.bind ? liveOf(n.id) : null;
        const cls = ["cm-node", n.type, h.kind || "", st.sel.has(n.id) ? "sel" : "", st.shocks[n.id] ? "shock" : "", r ? `r-${r.direction}` : "", lv ? `l-${lv.status}` : ""].join(" ");
        const g = el("g", { class: cls, "data-id": n.id }, gN);
        const fo = el("foreignObject", { x: n.x, y: n.y, width: n.width, height: n.height }, g);
        const div = document.createElement("div");
        div.className = "cm-n";
        div.innerHTML = nodeHtml(n);
        fo.appendChild(div);
        if (!st.scenario) for (const side of ["top", "right", "bottom", "left"]) {
          const [ax, ay] = anchor(n, side);
          el("rect", { x: ax - 5, y: ay - 5, width: 10, height: 10, class: "cm-h", "data-h": n.id, "data-side": side }, g);
        }
        if (st.sel.has(n.id) && st.sel.size === 1) el("rect", { x: n.x + n.width - 6, y: n.y + n.height - 6, width: 12, height: 12, class: "cm-rs", "data-rs": n.id }, g);
      }
      $("#cm-empty").innerHTML = !st.map ? `<div><b>Aucune carte ouverte.</b><p class="muted">Ouvrir une carte à gauche, ou en créer une. Une carte relie des variables par des flèches signées :
        « taux 2 ans US ↑ <b class="pos">+</b>→ carry USD/JPY <b class="pos">+</b>→ USDJPY ». Les agents la lisent et l'enrichissent (outils causal_map_*).</p></div>`
        : !st.doc.nodes.length ? `<div><b>Carte vide.</b><p class="muted">Double-cliquer sur le fond pour poser une variable, ou utiliser la barre. Glisser une poignée d'un nœud vers un autre pour les relier.</p></div>` : "";
      $("#cm-empty").style.display = !st.map || !st.doc.nodes.length ? "" : "none";
    }

    // ── barre d'outils ──
    function bar() {
      const b = $("#cm-bar");
      if (!st.map) { b.innerHTML = `<span class="muted">Recherche macro · cartes causales</span>`; return; }
      const saved = st.saving ? "enregistrement…" : st.dirty ? "modifié" : `enregistré · v${st.version}`;
      b.innerHTML = `<input class="cm-title" id="cm-title" value="${esc(st.map.title)}" aria-label="Titre de la carte">
        <input class="input cm-thesis" id="cm-thesis" value="${esc(st.map.thesis || "")}" placeholder="thèse liée (EURUSD, sujet…)" aria-label="Thèse liée">
        <span class="cm-tools">
          <button class="btn btn-ghost btn-sm" data-cm="add-variable" title="Variable (V)">Variable</button>
          <button class="btn btn-ghost btn-sm" data-cm="add-instrument" title="Instrument (I)">Instrument</button>
          <button class="btn btn-ghost btn-sm" data-cm="add-note" title="Note (N)">Note</button>
          <button class="btn btn-ghost btn-sm" data-cm="add-link" title="Lien">Lien</button>
          <label class="btn btn-ghost btn-sm cm-file">Image<input type="file" accept="image/*" id="cm-img" hidden></label>
          <button class="btn btn-ghost btn-sm" data-cm="add-group" title="Cadre autour de la sélection (G)">Cadre</button>
          <span class="cm-sep"></span>
          <button class="btn ${st.scenario ? "" : "btn-ghost"} btn-sm" data-cm="scenario" title="Si… alors… : cliquer un nœud pour lui donner un choc">Scénario</button>
          <button class="btn btn-ghost btn-sm" data-cm="undo" ${st.undo.length ? "" : "disabled"} title="Annuler (Cmd+Z)">Annuler</button>
          <button class="btn btn-ghost btn-sm" data-cm="redo" ${st.redo.length ? "" : "disabled"} title="Rétablir (Cmd+Maj+Z)">Rétablir</button>
          <button class="btn ${st.panel === "analysis" ? "" : "btn-ghost"} btn-sm" data-cm="analysis" title="Fiche de l'analyse, maillons vivants, passage à la thèse">Analyse${st.live && st.live.counts && st.live.counts.rompu ? ` <b class="neg">${st.live.counts.rompu}</b>` : ""}</button>
          <button class="btn btn-ghost btn-sm ${st.panel === "text" ? "on" : ""}" data-cm="text" title="Ce que lisent les agents">Lecture LLM</button>
          <button class="btn btn-ghost btn-sm ${st.panel === "hist" ? "on" : ""}" data-cm="hist">Historique</button>
          <a class="btn btn-ghost btn-sm" href="/api/maps/${esc(st.map.id)}?format=canvas" title="JSON Canvas, s'ouvre dans Obsidian">.canvas</a>
          <button class="btn btn-ghost btn-sm" data-cm="del-map">Supprimer</button>
        </span><span class="muted cm-saved">${esc(saved)}</span>`;
    }

    // ── inspecteur ──
    function insp() {
      const box = $("#cm-insp");
      if (!st.map) { box.innerHTML = ""; box.classList.remove("open"); return; }
      box.classList.add("open");
      if (st.panel === "text") return paintText(box);
      if (st.panel === "hist") return paintHist(box);
      if (st.panel === "analysis") return paintAnalysis(box);
      if (st.scenario) return paintScenario(box);
      const by = byId();
      const e = st.selEdge && st.doc.edges.find((x) => x.id === st.selEdge);
      if (e) {
        const h = e.horacle || {};
        box.innerHTML = `<h4>Flèche</h4><p class="muted">${esc(nodeName(by[e.fromNode]))} → ${esc(nodeName(by[e.toNode]))}</p>
          <label>Sens<div class="seg" id="ci-sign">${[["+", "+ même sens"], ["-", "− sens contraire"], ["", "renvoi"]].map(([k, l]) => `<button data-v="${k}" class="${(h.sign || "") === k ? "on" : ""}">${l}</button>`).join("")}</div></label>
          <label>Mécanisme<textarea class="input" id="ci-mech" rows="2" placeholder="écart de taux, flux de portage…">${esc(h.mechanism || "")}</textarea></label>
          <label>Preuve<div class="seg" id="ci-proof">${Object.entries(PROOF).map(([k, l]) => `<button data-v="${k}" class="${(h.proof || "hypothese") === k ? "on" : ""}" ${h.sign ? "" : "disabled"}>${l}</button>`).join("")}</div></label>
          <p class="muted cm-help">Validé : EF v2.1/DV3 (biais 21 j) ou M3 v4 (repricing 2 ans) seulement. Documenté : une source T1 ou une recherche signée lue. Sinon : hypothèse.</p>
          <label>Références<input class="input" id="ci-refs" value="${esc((h.refs || []).join(" "))}" placeholder="RP-xxxxxxxx model:EF https://…"></label>
          <label>Horizon<input class="input" id="ci-hz" value="${esc(h.horizon || "")}" placeholder="1-3 mois"></label>
          <div class="cm-row"><button class="btn btn-ghost btn-sm" data-cm="flip">Inverser</button><button class="btn btn-ghost btn-sm neg" data-cm="del">Supprimer</button></div>`;
        const set = (k, v) => { snapshot(); e.horacle = { ...(e.horacle || {}) }; if (v === "" || v == null || (Array.isArray(v) && !v.length)) delete e.horacle[k]; else e.horacle[k] = v; if (k === "sign" && v && !e.horacle.proof) e.horacle.proof = "hypothese"; e.label = edgeLabel(e.horacle); draw(); touch(); };
        box.querySelector("#ci-sign").onclick = (ev) => { const b = ev.target.closest("button"); if (b) { set("sign", b.dataset.v); insp(); } };
        box.querySelector("#ci-proof").onclick = (ev) => { const b = ev.target.closest("button"); if (b && !b.disabled) { set("proof", b.dataset.v); insp(); } };
        box.querySelector("#ci-mech").onchange = (ev) => set("mechanism", ev.target.value.trim());
        box.querySelector("#ci-refs").onchange = (ev) => set("refs", ev.target.value.split(/[\s,;]+/).filter(Boolean));
        box.querySelector("#ci-hz").onchange = (ev) => set("horizon", ev.target.value.trim());
        return;
      }
      if (st.sel.size === 1) {
        const n = by[[...st.sel][0]];
        if (!n) { box.innerHTML = ""; return; }
        const h = n.horacle || {};
        const common = `<label>Note (au survol des agents)<textarea class="input" id="ci-note" rows="2">${esc(h.note || "")}</textarea></label>
          <label>Lien attaché<input class="input" id="ci-link" value="${esc(h.link || "")}" placeholder="https://…, #macro/theses/EURUSD"></label>
          <div class="cm-row">${h.link ? `<a class="btn btn-ghost btn-sm" href="${esc(h.link.startsWith("#") ? h.link : H.safeUrl(h.link))}" ${h.link.startsWith("#") ? "" : 'target="_blank" rel="noopener"'}>Ouvrir le lien</a>` : ""}
          <button class="btn btn-ghost btn-sm" data-cm="dup">Dupliquer</button><button class="btn btn-ghost btn-sm neg" data-cm="del">Supprimer</button></div>`;
        const linked = st.doc.edges.filter((x) => x.fromNode === n.id || x.toNode === n.id);
        const links = linked.length ? `<h4>Liens</h4><ul class="cm-links">${linked.map((x) => `<li data-cm-edge="${esc(x.id)}">${x.fromNode === n.id ? "→" : "←"} ${esc(nodeName(by[x.fromNode === n.id ? x.toNode : x.fromNode]))} <span class="muted">${esc(x.label || "renvoi")}</span></li>`).join("")}</ul>` : "";
        if (n.type === "text") {
          box.innerHTML = `<h4>${esc(KIND[h.kind] || "Nœud")}</h4>
            <label>Texte<textarea class="input" id="ci-text" rows="4">${esc(n.text || "")}</textarea></label>
            <p class="muted cm-help">Markdown court : **gras**, [texte](https://…), [RP-xxxxxxxx].</p>
            <label>Nature<div class="seg" id="ci-kind">${Object.entries(KIND).map(([k, l]) => `<button data-v="${k}" class="${h.kind === k ? "on" : ""}">${l}</button>`).join("")}</div></label>
            ${h.kind !== "note" ? `<label>État affirmé<div class="seg" id="ci-state">${[["up", "↑ hausse"], ["down", "↓ baisse"], ["flat", "= stable"], ["", "—"]].map(([k, l]) => `<button data-v="${k}" class="${(h.state || "") === k ? "on" : ""}">${l}</button>`).join("")}</div></label>` : ""}
            ${h.kind !== "note" ? bindHtml(n) : ""}
            ${common}${links}`;
          if (h.kind !== "note") wireBind(box, n);
          box.querySelector("#ci-text").onchange = (ev) => { snapshot(); n.text = ev.target.value; draw(); touch(); };
          box.querySelector("#ci-kind").onclick = (ev) => { const b = ev.target.closest("button"); if (!b) return; snapshot(); n.horacle = { ...h, kind: b.dataset.v }; if (b.dataset.v === "note") delete n.horacle.state; draw(); touch(); insp(); };
          const sb = box.querySelector("#ci-state");
          if (sb) sb.onclick = (ev) => { const b = ev.target.closest("button"); if (!b) return; snapshot(); n.horacle = { ...h }; if (b.dataset.v) n.horacle.state = b.dataset.v; else delete n.horacle.state; draw(); touch(); insp(); };
        } else if (n.type === "link") {
          box.innerHTML = `<h4>Source</h4><label>Titre<input class="input" id="ci-title" value="${esc(h.title || "")}"></label>
            <label>Adresse<input class="input" id="ci-url" value="${esc(n.url || "")}" placeholder="https://…, RP-xxxxxxxx, #macro/…"></label>${common}${links}`;
          box.querySelector("#ci-title").onchange = (ev) => { snapshot(); n.horacle = { ...h, title: ev.target.value }; draw(); touch(); };
          box.querySelector("#ci-url").onchange = (ev) => { snapshot(); n.url = ev.target.value.trim(); draw(); touch(); };
        } else if (n.type === "group") {
          box.innerHTML = `<h4>Cadre</h4><label>Libellé<input class="input" id="ci-glabel" value="${esc(n.label || "")}"></label>
            <p class="muted cm-help">Déplacer le cadre déplace ce qu'il contient.</p><div class="cm-row"><button class="btn btn-ghost btn-sm neg" data-cm="del">Supprimer le cadre</button></div>`;
          box.querySelector("#ci-glabel").onchange = (ev) => { snapshot(); n.label = ev.target.value; draw(); touch(); };
          return;
        } else box.innerHTML = `<h4>Image</h4>${common}`;
        const nt = box.querySelector("#ci-note"), lk = box.querySelector("#ci-link");
        if (nt) nt.onchange = (ev) => { snapshot(); n.horacle = { ...(n.horacle || {}), note: ev.target.value.trim() }; if (!n.horacle.note) delete n.horacle.note; draw(); touch(); };
        if (lk) lk.onchange = (ev) => { snapshot(); n.horacle = { ...(n.horacle || {}), link: ev.target.value.trim() }; if (!n.horacle.link) delete n.horacle.link; touch(); insp(); };
        return;
      }
      if (st.sel.size > 1) { box.innerHTML = `<h4>${st.sel.size} nœuds</h4><div class="cm-row"><button class="btn btn-ghost btn-sm" data-cm="add-group">Encadrer</button><button class="btn btn-ghost btn-sm" data-cm="dup">Dupliquer</button><button class="btn btn-ghost btn-sm neg" data-cm="del">Supprimer</button></div>`; return; }
      const causal = st.doc.edges.filter((x) => (x.horacle || {}).sign);
      const cnt = (p) => causal.filter((x) => x.horacle.proof === p).length;
      box.innerHTML = `<h4>Carte</h4>
        <label>Résumé<textarea class="input" id="ci-sum" rows="3" placeholder="la question que la carte éclaire">${esc(st.map.summary || "")}</textarea></label>
        <div class="cm-stats"><span><b>${st.doc.nodes.length}</b> nœuds</span><span><b>${causal.length}</b> liens causaux</span>
          <span><b class="pos">${cnt("valide")}</b> validés</span><span><b>${cnt("documente")}</b> documentés</span><span><b class="warn">${cnt("hypothese")}</b> hypothèses</span></div>
        <h4>Lecture</h4><ul class="cm-legend"><li><i class="l p valide"></i>+ même sens · validé</li><li><i class="l n documente"></i>− sens contraire · documenté</li>
          <li><i class="l p hypothese"></i>hypothèse (pointillé)</li><li><i class="l o"></i>renvoi sans causalité</li></ul>
        <p class="muted cm-help">Une thèse est un chemin de la carte, d'un moteur à un instrument. Sa force est celle de son maillon le plus faible. Deux chemins de signes opposés ne s'annulent pas : la carte les montre (« ambigu »), à nous de dire lequel domine et pourquoi.</p>`;
      box.querySelector("#ci-sum").onchange = (ev) => { st.map.summary = ev.target.value; save({ summary: ev.target.value }); };
    }
    function bindHtml(n) {
      const h = n.horacle || {}, b = st.bindDraft[n.id] || h.bind || {}, x = h.expect || {}, t = b.type || "";
      const opt = (arr, v) => arr.map(([k, l]) => `<option value="${esc(k)}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("");
      const zones = ZONES.map((z) => [z, z]);
      const F = st.facts || { symbols: [], cot: [] };
      let p = "";
      if (t === "price" || t === "trend") p = `<label>Symbole<input class="input" data-b="symbol" value="${esc(b.symbol || "")}" list="cm-syms" placeholder="EURUSD, WTIUSD, XAUUSD…"></label>
        <datalist id="cm-syms">${(F.symbols || []).map((s) => `<option value="${esc(s)}">`).join("")}</datalist>`;
      if (t === "price") p += `<label>Horizon du rendement<select class="input" data-b="h">${opt([["d1", "1 jour"], ["w1", "1 semaine"], ["m1", "1 mois"], ["m3", "3 mois"]], b.h || "w1")}</select></label>`;
      if (t === "cot") p = `<label>Contrat<select class="input" data-b="code">${opt([["", "choisir…"], ...(F.cot || []).map((c) => [c.code, `${c.name || c.code} (${c.code})`])], b.code || "")}</select></label>
        <label>Mesure<select class="input" data-b="field">${opt([["chg4", "variation de la part longue sur 4 semaines"], ["pct", "percentile sur 3 ans"]], b.field || "chg4")}</select></label>`;
      if (t === "surprise") p = `<label>Zone<select class="input" data-b="ccy">${opt(zones, b.ccy || "USD")}</select></label>`;
      if (t === "news") p = `<label>Zone<select class="input" data-b="zone">${opt(zones, b.zone || "USD")}</select></label>
        <label>Mesure<select class="input" data-b="field">${opt([["rel", "fil du Hub, écart à la moyenne des zones"], ["rpz", "Research Platform, indicateur calibré (σ)"]], b.field || "rel")}</select></label>`;
      if (t === "release") p = `<label>Zone<select class="input" data-b="ccy">${opt(zones, b.ccy || "USD")}</select></label>
        <label>Indicateur (mot du titre)<input class="input" data-b="q" value="${esc(b.q || "")}" placeholder="CPI, Nonfarm, PMI…"></label>`;
      const L = liveOf(n.id), draft = !!st.bindDraft[n.id];
      return `<h4>Maillon vivant</h4>
        <p class="muted cm-help">Relie ce nœud à un fait du Hub. L'état affirmé (↑ ↓ =) ou le seuil est confronté au réel ; un maillon qui casse arrive dans la boîte d'alertes.</p>
        <label>Fait<select class="input" data-b="type">${opt([["", "aucun"], ...Object.entries(FACTS)], t)}</select></label>${p}
        ${t ? `<label>Seuil (facultatif, remplace l'état)<span class="cm-exp"><select class="input" data-x="op">${opt([["", "—"], [">", ">"], ["<", "<"], [">=", "≥"], ["<=", "≤"]], x.op || "")}</select><input class="input" data-x="value" value="${x.value == null ? "" : esc(String(x.value))}" inputmode="decimal" placeholder="valeur"></span></label>` : ""}
        ${draft ? `<p class="note note-warn cm-help">Liaison incomplète : ${esc((NEED[t] || []).join(", "))} à renseigner.</p>` : ""}
        ${L ? `<div class="cm-lv ${L.status}"><b>${ST_LABEL[L.status]}</b> · ${esc(factTxt(L.fact))}<br><span class="muted">${esc(L.why)}${L.fact.detail ? ` · ${esc(L.fact.detail)}` : ""}${L.fact.asof ? ` · ${esc(String(L.fact.asof))}` : ""}</span>
          ${L.fact.url ? `<br><a href="${esc(H.safeUrl(L.fact.url))}" target="_blank" rel="noopener">voir dans le Hub ↗</a>` : ""}</div>` : ""}`;
    }
    function wireBind(box, n) {
      if (!st.facts) loadFacts().then(() => { if (st.sel.has(n.id) && !box.contains(document.activeElement)) insp(); });
      box.querySelectorAll("[data-b],[data-x]").forEach((inp) => {
        inp.onchange = () => {
          const typeChanged = inp.dataset.b === "type";
          const nb = {};
          box.querySelectorAll("[data-b]").forEach((i) => { if (i.value.trim()) nb[i.dataset.b] = i.value.trim().toUpperCase ? (["q", "h", "field", "type"].includes(i.dataset.b) ? i.value.trim() : i.value.trim().toUpperCase()) : i.value; });
          const b = typeChanged ? { type: nb.type } : nb;
          if (typeChanged && b.type === "surprise") b.ccy = "USD";
          if (typeChanged && (b.type === "news" || b.type === "release")) { b[b.type === "news" ? "zone" : "ccy"] = "USD"; }
          const done = b.type && (NEED[b.type] || []).every((k) => b[k]);
          snapshot();
          n.horacle = { ...(n.horacle || {}) };
          delete st.bindDraft[n.id];
          if (!b.type) { delete n.horacle.bind; delete n.horacle.expect; }
          else if (!done) { st.bindDraft[n.id] = b; insp(); return; }
          else {
            n.horacle.bind = b;
            const op = box.querySelector('[data-x="op"]'), v = box.querySelector('[data-x="value"]');
            const num = v ? parseFloat(v.value.replace(",", ".")) : NaN;
            if (!typeChanged && op && op.value && !Number.isNaN(num)) n.horacle.expect = { op: op.value, value: num }; else delete n.horacle.expect;
          }
          draw(); touch(); insp();
        };
      });
    }
    // ── panneau Analyse : fiche, maillons vivants, passage à la thèse (sans prix) ──
    function paintAnalysis(box) {
      const a = st.doc.analysis || {}, L = st.live, by = byId();
      const bound = st.doc.nodes.filter((n) => (n.horacle || {}).bind);
      const c = (L && L.counts) || { tenu: 0, rompu: 0, inconnu: 0 };
      const vcls = !L ? "" : L.verdict === "invalidée" ? "neg" : L.verdict === "à revoir" ? "warn" : L.verdict === "tenue" ? "pos" : "";
      const ex = (a.expressions || []).map((e) => `${e.instrument}${e.direction ? ` ${e.direction}` : ""}`).join(", ");
      const opt = (arr, v) => arr.map(([k, l]) => `<option value="${esc(k)}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("");
      const br = a.base_rate;
      box.innerHTML = `<h4>Analyse</h4>
        <div class="cm-verdict ${vcls}"><b>${esc(L ? L.verdict : bound.length ? "lecture…" : "sans maillon vivant")}</b>
          <span>${c.tenu} tenu${c.tenu > 1 ? "s" : ""} · ${c.rompu} rompu${c.rompu > 1 ? "s" : ""} · ${c.inconnu} inconnu${c.inconnu > 1 ? "s" : ""}</span>
          ${L && L.checked_at ? `<span class="muted">relu ${esc(new Date(L.checked_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }))}</span>` : ""}</div>
        <label>Question<textarea class="input" data-a="question" rows="2" placeholder="Le pétrole poursuit-il sa baisse d'ici fin janvier ?">${esc(a.question || "")}</textarea></label>
        <label>Expressions<input class="input" data-a="expressions" value="${esc(ex)}" placeholder="WTIUSD short, AUDJPY short"></label>
        <label>Échéance<input class="input" type="date" data-a="horizon_date" value="${esc(a.horizon_date || "")}"></label>
        <label>Invalidation<textarea class="input" data-a="invalidation" rows="2" placeholder="ce qui, observé, rend la thèse fausse">${esc(a.invalidation || "")}</textarea></label>
        ${bound.length ? `<div class="cm-inv"><span class="muted">Maillons qui portent l'invalidation</span>${bound.map((n) => `<label class="cm-chk"><input type="checkbox" data-inv="${esc(n.id)}" ${(a.invalidation_nodes || []).includes(n.id) ? "checked" : ""}> ${esc(nodeName(n))}</label>`).join("")}</div>` : ""}
        ${br && br.p != null ? `<p class="cm-br">Taux de base conditionnel <b>${Math.round(br.p * 100)} %</b> sur ${br.n || 0} cas (sans condition ${Math.round((br.p0 || 0) * 100)} %, ${Math.round((br.lo || 0) * 100)}–${Math.round((br.hi || 0) * 100)} %)<br><span class="muted">${esc(br.method || "")}</span></p>` : ""}
        ${st.map && st.map.id ? `<h4>Confiance et risque</h4><div id="ca-score" class="muted">calcul…</div>` : ""}
        ${st.map && st.map.id ? `<h4>Preuves</h4><div id="ca-ev" class="muted">lecture…</div>` : ""}
        <h4>Maillons vivants</h4>
        ${bound.length ? `<ul class="cm-lvl">${bound.map((n) => { const x = liveOf(n.id); return `<li class="${x ? x.status : ""}" data-cm-node="${esc(n.id)}"><b>${x ? ST_LABEL[x.status] : "…"}</b> ${esc(nodeName(n))}<br><span class="muted">${x ? `${esc(factTxt(x.fact))} · ${esc(x.why)}` : "lecture…"}</span></li>`; }).join("")}</ul>`
          : `<p class="muted cm-help">Aucun maillon vivant. Sélectionner une variable ou un instrument, puis « Maillon vivant » dans l'inspecteur : cours, Tendance, COT, surprise, sentiment des news ou publication.</p>`}
        <h4>Thèse</h4>
        ${a.thesis_subject ? `<p>Thèse ouverte : <a href="#macro/theses/${esc(encodeURIComponent(a.thesis_subject))}"><b>${esc(a.thesis_subject)}</b></a></p>` : ""}
        ${a.thesis_subject ? "" : `<label>Sujet de la thèse<input class="input" id="ca-subj" placeholder="${esc(autoSubj())}" title="capitales, chiffres et tirets, 3 à 40 signes"></label>`}
        <label>Domaine<select class="input" id="ca-domain">${opt(DOMAINS.map((d) => [d, d]), a.domain || "matières premières")}</select></label>
        <label>Forme<select class="input" id="ca-form">${opt([["maintien", "maintien (un état dure jusqu'à l'échéance)"], ["résolution", "résolution (un événement tranche)"]], "maintien")}</select></label>
        <label>Attendu (résolution)<input class="input" id="ca-exp" placeholder="la BCE baisse ses taux le 18 décembre"></label>
        <div class="cm-row"><button class="btn btn-sm" data-cm="to-thesis" ${a.question ? "" : "disabled title=\"une question d'abord\""}>${a.thesis_subject ? "Mettre à jour la thèse" : "Créer la thèse"}</button></div>
        <p class="muted cm-help">La thèse reprend question, invalidation, échéance et expressions ; chaque maillon tenu va au POUR, chaque maillon rompu au CONTRE. Pas de prix, de stop ni d'objectif : l'entrée en position viendra après.</p>`;
      const set = (k, v) => { snapshot(); st.doc.analysis = { ...(st.doc.analysis || {}), [k]: v }; touch(); };
      box.querySelectorAll("[data-a]").forEach((i) => {
        i.onchange = () => {
          const k = i.dataset.a, v = i.value.trim();
          if (k === "expressions") set(k, v.split(/[,;]+/).map((x) => x.trim()).filter(Boolean).map((x) => { const [ins, dir] = x.split(/\s+/); return { instrument: ins.toUpperCase(), direction: /^(long|short)$/i.test(dir || "") ? dir.toLowerCase() : null }; }));
          else set(k, v || null);
          if (k === "question") paintAnalysis(box);
        };
      });
      box.querySelectorAll("[data-inv]").forEach((i) => {
        i.onchange = () => set("invalidation_nodes", [...box.querySelectorAll("[data-inv]:checked")].map((x) => x.dataset.inv));
      });
      box.querySelectorAll("[data-cm-node]").forEach((li) => {
        li.onclick = () => { st.panel = ""; st.sel = new Set([li.dataset.cmNode]); st.selEdge = null; bar(); draw(); insp(); };
      });
      if (st.map && st.map.id) { paintScore(box); paintEvidence(box); }
    }
    // confiance et risque : une mesure décomposée (docs/CONFIANCE_RISQUE.md), pas une règle
    async function paintScore(box) {
      const el = box.querySelector("#ca-score");
      if (!el) return;
      try {
        const r = await api("GET", `/api/maps/${encodeURIComponent(st.map.id)}/score`);
        const c = r.confidence, k = r.risk;
        const rc = k.level === "élevé" ? "neg" : k.level === "moyen" ? "warn" : "pos";
        el.className = "cm-score";
        el.innerHTML = `<div class="cm-sc-head"><span>Confiance <b>${c.pct} %</b></span><span>Risque <b class="${rc}">${esc(k.level)}</b> <span class="muted">${Math.round(k.score)}/100</span></span></div>
          <p class="muted">${esc(c.basis)}</p>
          <details><summary>Décomposition</summary>
            <ul class="cm-sc-parts">${c.parts.map((p) => `<li><span>${esc(p.what)}</span><b>${p.value != null ? `${Math.round(p.value * 100)} %` : `${p.logit > 0 ? "+" : ""}${p.logit.toFixed(2)}`}</b></li>`).join("")}</ul>
            <ul class="cm-sc-parts">${Object.entries(k.components).map(([n, v]) => `<li><span><b>${esc(n)}</b> · ${esc(v.why)}</span><b>${Math.round(v.score)}</b></li>`).join("")}</ul>
          </details>`;
      } catch (e) { el.textContent = `indisponible : ${e.message}`; }
    }
    let evTimer = null;
    async function paintEvidence(box) {
      const el = box.querySelector("#ca-ev");
      if (!el) return;
      clearTimeout(evTimer);
      const mid = st.map.id;
      let r;
      try { r = await api("GET", `/api/maps/${encodeURIComponent(mid)}/evidence`); } catch (e) { el.textContent = `indisponible : ${e.message}`; return; }
      const rows = (r.evidence || []).filter((e) => e.status !== "écartée");
      const n = (s) => rows.filter((e) => e.status === "retenue" && e.side === s).length;
      el.className = "cm-ev";
      el.innerHTML = `<div class="cm-ev-head"><span><b class="pos">${n("POUR")}</b> soutiennent · <b class="neg">${n("CONTRE")}</b> vont à l'encontre</span>
          <button class="btn btn-sm" data-ev="search" ${r.running ? "disabled" : ""}>${r.running ? "recherche…" : "Chercher des preuves"}</button></div>
        ${r.last && !r.last.ok ? `<p class="neg">${esc(r.last.error || "échec")}</p>` : ""}
        ${rows.length ? `<ul class="cm-ev-list">${rows.map((e) => `<li class="${e.side === "POUR" ? "pro" : "con"} ${e.status === "proposée" ? "prop" : ""}">
            <div class="cm-ev-meta"><span class="cm-ev-kind">${esc(e.kind_label)}</span><span>${esc(String(e.ts || "").slice(0, 16).replace("T", " "))}</span><span class="${e.side === "POUR" ? "pos" : "neg"}">${e.side} · ${"●".repeat(e.weight)}</span></div>
            <p>${esc(e.fact)}</p>${e.interpretation ? `<p class="cm-ev-int">${esc(e.interpretation)}</p>` : ""}
            <div class="cm-ev-foot">${e.source_url ? `<a href="${esc(H.safeUrl(e.source_url) || "")}" target="_blank" rel="noopener">${esc(e.source_origin || "source")}</a>` : `<span class="muted">${esc(e.source_origin || "")}</span>`}
              ${e.status === "proposée" ? `<button class="btn btn-sm" data-ev="retenue" data-id="${e.id}">Retenir</button><button class="btn btn-sm" data-ev="écartée" data-id="${e.id}">Écarter</button>` : `<span class="muted">retenue</span>`}</div></li>`).join("")}</ul>`
          : `<p class="muted">Aucune preuve. La recherche lit les dépêches de Research Platform, les briefs et les banques centrales proches de la question, puis range chaque pièce POUR ou CONTRE avec son interprétation (1 à 3 min).</p>`}`;
      el.querySelectorAll("[data-ev]").forEach((b) => {
        b.onclick = async () => {
          try {
            if (b.dataset.ev === "search") await api("POST", `/api/maps/${encodeURIComponent(mid)}/evidence`, { search: true });
            else await api("POST", `/api/maps/${encodeURIComponent(mid)}/evidence`, { id: Number(b.dataset.id), status: b.dataset.ev });
            paintEvidence(box); paintScore(box);
          } catch (e) { toast(e.message, true); }
        };
      });
      if (r.running) evTimer = setTimeout(() => { if (document.body.contains(el)) paintEvidence(box); }, 8000);
    }
    const autoSubj = () => String((st.map && st.map.title) || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toUpperCase().replace(/[^A-Z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
    async function toThesis() {
      const box = $("#cm-insp");
      const body = { domain: box.querySelector("#ca-domain").value, form: box.querySelector("#ca-form").value, agent: "léo" };
      const exp = box.querySelector("#ca-exp").value.trim();
      if (body.form === "résolution") { if (!exp) { toast("Résolution : dire l'attendu.", true); return; } body.expected = exp; }
      if (st.doc.analysis && st.doc.analysis.thesis_subject) body.subject = st.doc.analysis.thesis_subject;
      else { const sj = (box.querySelector("#ca-subj").value.trim() || autoSubj()).toUpperCase(); if (!/^[A-Z0-9][A-Z0-9-]{2,39}$/.test(sj)) { toast("Sujet : capitales, chiffres et tirets, 3 à 40 signes.", true); return; } body.subject = sj; }
      try {
        if (st.dirty) await save();
        const r = await api("POST", `/api/maps/${encodeURIComponent(st.map.id)}/thesis`, body);
        toast(`Thèse ${r.subject} ${r.created === false ? "mise à jour" : "ouverte"}`);
        await open(st.map.id); st.panel = "analysis"; bar(); insp();
      } catch (e) { toast(`Thèse refusée : ${e.message}`, true); }
    }
    async function paintText(box) {
      box.innerHTML = `<h4>Lecture LLM</h4><p class="muted cm-help">Texte exact que reçoivent les agents (outil analysis_context) : fiche, maillons vivants L1… avec la valeur du moment, puis la carte.</p><pre class="cm-pre skeleton">…</pre>`;
      try {
        if (st.dirty) await save();
        const t = await fetch(`/api/maps/${encodeURIComponent(st.map.id)}/context`).then((r) => r.text());
        const pre = box.querySelector(".cm-pre"); pre.classList.remove("skeleton"); pre.textContent = t;
      } catch (e) { box.querySelector(".cm-pre").textContent = e.message; }
    }
    async function paintHist(box) {
      box.innerHTML = `<h4>Historique</h4><ul class="cm-hist skeleton"><li>…</li></ul>`;
      const d = await api("GET", `/api/maps/${encodeURIComponent(st.map.id)}/versions`).catch(() => ({ versions: [] }));
      box.querySelector(".cm-hist").outerHTML = `<ul class="cm-hist">${d.versions.map((v) => `<li><b>v${v.version}</b> <span class="muted">${esc((v.created_at || "").slice(0, 16).replace("T", " "))} · ${esc(v.author || "")}</span>
        ${v.note ? `<div class="muted">${esc(v.note)}</div>` : ""}${v.version !== st.version ? `<button class="btn btn-ghost btn-xs" data-cm-restore="${v.version}">Restaurer</button>` : '<span class="badge ink">actuelle</span>'}</li>`).join("")}</ul>`;
    }
    function paintScenario(box) {
      const r = st.result, by = byId();
      const shocks = Object.entries(st.shocks);
      const rows = r ? Object.entries(r.nodes).sort((a, b) => (b[1].kind === "instrument") - (a[1].kind === "instrument")) : [];
      box.innerHTML = `<h4>Scénario « si… alors… »</h4>
        <p class="muted cm-help">Cliquer un nœud : hausse, puis baisse, puis rien. La carte suit les flèches signées ; un chemin vaut son maillon le plus faible.</p>
        ${shocks.length ? `<p>${shocks.map(([id, s]) => `<b>${esc(nodeName(by[id]))}</b> ${s > 0 ? '<span class="pos">↑</span>' : '<span class="neg">↓</span>'}`).join(" · ")}</p>` : '<p class="faint">Aucun choc posé.</p>'}
        ${rows.length ? `<ul class="cm-scn">${rows.map(([, x]) => `<li class="${x.kind === "instrument" ? "inst" : ""}"><b>${esc(x.name)}</b>
          <span class="${x.direction === "up" ? "pos" : x.direction === "down" ? "neg" : "warn"}">${x.direction === "up" ? "↑ hausse" : x.direction === "down" ? "↓ baisse" : "? ambigu"}</span>
          <div class="muted">${x.up_paths ? `${x.up_paths} chemin${x.up_paths > 1 ? "s" : ""} ↑ (${esc(PROOF[x.strongest_up] || "")})` : ""}${x.up_paths && x.down_paths ? " · " : ""}${x.down_paths ? `${x.down_paths} chemin${x.down_paths > 1 ? "s" : ""} ↓ (${esc(PROOF[x.strongest_down] || "")})` : ""}</div>
          ${x.paths.slice(0, 3).map((p) => `<div class="cm-path">${p.sign > 0 ? "↑" : "↓"} ${esc(p.names.join(" → "))} <span class="faint">· ${esc(PROOF[p.weakest])}</span></div>`).join("")}</li>`).join("")}</ul>` : ""}
        <div class="cm-row"><button class="btn btn-ghost btn-sm" data-cm="scn-clear">Effacer les chocs</button><button class="btn btn-ghost btn-sm" data-cm="scenario">Quitter</button></div>`;
    }
    async function runScenario() {
      if (!Object.keys(st.shocks).length) { st.result = null; draw(); insp(); return; }
      if (st.dirty) await save();
      try {
        st.result = await api("POST", `/api/maps/${encodeURIComponent(st.map.id)}/propagate`, { shocks: Object.fromEntries(Object.entries(st.shocks).map(([k, v]) => [k, v > 0 ? "up" : "down"])) });
      } catch (e) { toast(e.message, true); st.result = null; }
      draw(); insp();
    }

    const nodeName = (n) => (!n ? "?" : n.type === "text" ? String(n.text || "").replace(/[#*_`[\]]/g, "").split("\n")[0].slice(0, 60) || n.id
      : n.type === "link" ? (n.horacle || {}).title || n.url : n.type === "file" ? "image" : n.label || "cadre");
    const edgeLabel = (h) => [h.sign === "+" ? "+" : h.sign === "-" ? "−" : "", h.mechanism || ""].filter(Boolean).join(" ");

    // ── création ──
    function viewCenter() { const r = svg.getBoundingClientRect(); return toWorld(r.left + r.width / 2, r.top + r.height / 2); }
    function free(x, y, w, h) {
      for (let i = 0; i < 40; i++) {
        const hit = st.doc.nodes.some((n) => n.type !== "group" && x < n.x + n.width + 20 && n.x < x + w + 20 && y < n.y + n.height + 20 && n.y < y + h + 20);
        if (!hit) return [x, y];
        y += h + 30;
      }
      return [x, y];
    }
    function addNode(kind, at, extra) {
      if (!st.map) return null;
      snapshot();
      const [cx, cy] = at || viewCenter();
      const w = kind === "note" ? 240 : kind === "link" ? 260 : kind === "image" ? 280 : 220, hgt = kind === "note" ? 100 : kind === "link" ? 84 : kind === "image" ? 180 : 64;
      const [x, y] = at ? [Math.round(cx - w / 2), Math.round(cy - hgt / 2)] : free(Math.round(cx - w / 2), Math.round(cy - hgt / 2), w, hgt);
      let n;
      if (kind === "link") n = { id: uid(), type: "link", url: extra.url, x, y, width: w, height: hgt, horacle: { kind: "source", title: extra.title || "", ...(extra.ref ? { ref: extra.ref } : {}) } };
      else if (kind === "image") n = { id: uid(), type: "file", file: extra.file, x, y, width: w, height: hgt, horacle: { kind: "image" } };
      else n = { id: uid(), type: "text", text: extra && extra.text || (kind === "instrument" ? "EURUSD" : kind === "note" ? "" : "Nouvelle variable"), x, y, width: w, height: hgt, horacle: { kind } };
      st.doc.nodes.push(n);
      st.sel = new Set([n.id]); st.selEdge = null;
      draw(); insp(); touch();
      if (n.type === "text" && !(extra && extra.text)) setTimeout(() => editInline(n.id), 30);
      return n;
    }
    function addGroup() {
      const by = byId(), ns = [...st.sel].map((id) => by[id]).filter((n) => n && n.type !== "group");
      if (!ns.length) { toast("Sélectionner d'abord les nœuds à encadrer (Maj + glisser)"); return; }
      snapshot();
      const minX = Math.min(...ns.map((n) => n.x)) - 30, minY = Math.min(...ns.map((n) => n.y)) - 40;
      const maxX = Math.max(...ns.map((n) => n.x + n.width)) + 30, maxY = Math.max(...ns.map((n) => n.y + n.height)) + 30;
      const g = { id: uid(), type: "group", label: "Cadre", x: minX, y: minY, width: maxX - minX, height: maxY - minY, horacle: { kind: "group" } };
      st.doc.nodes.unshift(g);
      st.sel = new Set([g.id]);
      draw(); insp(); touch();
    }
    async function uploadImage(file, at) {
      if (!file || !st.map) return;
      try {
        const r = await fetch(`/api/maps/assets?name=${encodeURIComponent(file.name || "image.png")}`, { method: "POST", body: file });
        const d = await r.json();
        if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
        addNode("image", at, { file: d.file });
      } catch (e) { toast(`Image refusée : ${e.message}`, true); }
    }
    function removeSel() {
      if (!st.sel.size && !st.selEdge) return;
      snapshot();
      if (st.selEdge) st.doc.edges = st.doc.edges.filter((e) => e.id !== st.selEdge);
      const gone = new Set(st.sel);
      st.doc.nodes = st.doc.nodes.filter((n) => !gone.has(n.id));
      st.doc.edges = st.doc.edges.filter((e) => !gone.has(e.fromNode) && !gone.has(e.toNode));
      for (const id of gone) delete st.shocks[id];
      st.sel.clear(); st.selEdge = null;
      draw(); insp(); touch();
    }
    function duplicate() {
      const by = byId(), ns = [...st.sel].map((id) => by[id]).filter(Boolean);
      if (!ns.length) return;
      snapshot();
      const map = {};
      const copies = ns.map((n) => { const c = clone(n); c.id = uid(); c.x += 40; c.y += 40; map[n.id] = c.id; return c; });
      const es = st.doc.edges.filter((e) => map[e.fromNode] && map[e.toNode]).map((e) => ({ ...clone(e), id: uid(), fromNode: map[e.fromNode], toNode: map[e.toNode] }));
      st.doc.nodes.push(...copies); st.doc.edges.push(...es);
      st.sel = new Set(copies.map((c) => c.id));
      draw(); insp(); touch();
    }
    function editInline(id) {
      const n = byId()[id];
      if (!n || n.type !== "text") return;
      const g = svg.querySelector(`.cm-node[data-id="${CSS.escape(id)}"] .cm-n`);
      if (!g) return;
      st.editing = id;
      g.innerHTML = `<textarea class="cm-edit">${esc(n.text || "")}</textarea>`;
      const ta = g.querySelector("textarea");
      ta.focus(); ta.select();
      const done = (keep) => {
        if (st.editing !== id) return;
        st.editing = null;
        if (keep && ta.value !== n.text) { snapshot(); n.text = ta.value; touch(); }
        draw(); insp(); stage.focus();
      };
      ta.addEventListener("keydown", (ev) => {
        ev.stopPropagation();
        if (ev.key === "Escape") done(false);
        if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); done(true); }
      });
      ta.addEventListener("blur", () => done(true));
      ta.addEventListener("mousedown", (ev) => ev.stopPropagation());
    }

    // ── souris ──
    let drag = null;
    svg.addEventListener("mousedown", (ev) => {
      if (!st.map || ev.button !== 0 || ev.target.closest("a, textarea")) return;
      stage.focus();
      const [wx, wy] = toWorld(ev.clientX, ev.clientY);
      const h = ev.target.closest("[data-h]"), rs = ev.target.closest("[data-rs]");
      const nodeG = ev.target.closest(".cm-node, .cm-group"), edgeG = ev.target.closest(".cm-edge");
      if (rs) { const n = byId()[rs.dataset.rs]; snapshot(); drag = { kind: "resize", n, w0: n.width, h0: n.height, x0: wx, y0: wy }; return; }
      if (h) { drag = { kind: "link", from: h.dataset.h, side: h.dataset.side, x0: wx, y0: wy }; return; }
      if (nodeG) {
        const id = nodeG.dataset.id;
        if (st.scenario && nodeG.classList.contains("cm-node")) {
          const v = st.shocks[id];
          if (!v) st.shocks[id] = 1; else if (v > 0) st.shocks[id] = -1; else delete st.shocks[id];
          runScenario(); return;
        }
        if (ev.shiftKey || ev.metaKey) { st.sel.has(id) ? st.sel.delete(id) : st.sel.add(id); }
        else if (!st.sel.has(id)) st.sel = new Set([id]);
        st.selEdge = null;
        const by = byId();
        const moving = new Set(st.sel);
        for (const id2 of st.sel) { const g = by[id2]; if (g && g.type === "group") for (const n of st.doc.nodes) if (inside(n, g)) moving.add(n.id); }
        drag = { kind: "move", ids: [...moving], start: Object.fromEntries([...moving].map((i) => [i, [by[i].x, by[i].y]])), x0: wx, y0: wy, moved: false };
        draw(); insp(); return;
      }
      if (edgeG) { st.selEdge = edgeG.dataset.eid; st.sel.clear(); draw(); insp(); return; }
      if (ev.shiftKey) { drag = { kind: "marq", x0: wx, y0: wy }; return; }
      st.sel.clear(); st.selEdge = null; draw(); insp();
      drag = { kind: "pan", cx: ev.clientX, cy: ev.clientY, vx: st.view.x, vy: st.view.y };
      stage.classList.add("panning");
    });
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    function onMove(ev) {
      if (!drag || st.destroyed) return;
      const [wx, wy] = toWorld(ev.clientX, ev.clientY);
      if (drag.kind === "pan") { st.view.x = drag.vx + ev.clientX - drag.cx; st.view.y = drag.vy + ev.clientY - drag.cy; applyView(); return; }
      if (drag.kind === "move") {
        const dx = wx - drag.x0, dy = wy - drag.y0;
        if (!drag.moved && Math.hypot(dx, dy) < 3) return;
        if (!drag.moved) { snapshot(); drag.moved = true; }
        const by = byId();
        for (const id of drag.ids) { const n = by[id]; n.x = Math.round(drag.start[id][0] + dx); n.y = Math.round(drag.start[id][1] + dy); }
        draw(); return;
      }
      if (drag.kind === "resize") { drag.n.width = Math.max(80, Math.round(drag.w0 + wx - drag.x0)); drag.n.height = Math.max(40, Math.round(drag.h0 + wy - drag.y0)); draw(); return; }
      if (drag.kind === "link") {
        const n = byId()[drag.from], [ax, ay] = anchor(n, drag.side);
        $("#cm-ghost").innerHTML = `<path d="M${ax},${ay} L${wx},${wy}" class="cm-ghost-line"/>`;
        return;
      }
      if (drag.kind === "marq") {
        const m = $("#cm-marq"), r = svg.getBoundingClientRect();
        const x = Math.min(drag.x0, wx), y = Math.min(drag.y0, wy), w = Math.abs(wx - drag.x0), h = Math.abs(wy - drag.y0);
        Object.assign(drag, { x, y, w, h });
        m.style.display = "";
        m.setAttribute("x", x * st.view.k + st.view.x); m.setAttribute("y", y * st.view.k + st.view.y);
        m.setAttribute("width", w * st.view.k); m.setAttribute("height", h * st.view.k);
        void r;
      }
    }
    function onUp(ev) {
      if (!drag || st.destroyed) return;
      const d = drag; drag = null;
      stage.classList.remove("panning");
      if (d.kind === "move" && d.moved) touch();
      if (d.kind === "resize") touch();
      if (d.kind === "marq") {
        $("#cm-marq").style.display = "none";
        if (d.w > 4) st.sel = new Set(st.doc.nodes.filter((n) => n.type !== "group" && n.x >= d.x && n.y >= d.y && n.x + n.width <= d.x + d.w && n.y + n.height <= d.y + d.h).map((n) => n.id));
        draw(); insp();
      }
      if (d.kind === "link") {
        $("#cm-ghost").innerHTML = "";
        const t = document.elementFromPoint(ev.clientX, ev.clientY);
        const g = t && t.closest && t.closest(".cm-node");
        if (g && g.dataset.id !== d.from) {
          snapshot();
          const e = { id: uid(), fromNode: d.from, toNode: g.dataset.id, toEnd: "arrow", horacle: { sign: "+", proof: "hypothese", refs: [] } };
          e.label = edgeLabel(e.horacle);
          st.doc.edges.push(e);
          st.selEdge = e.id; st.sel.clear();
          draw(); insp(); touch();
        } else if (!g) {
          // lâché dans le vide : une nouvelle variable reliée
          const [wx, wy] = toWorld(ev.clientX, ev.clientY);
          if (Math.hypot(wx - d.x0, wy - d.y0) > 40) {
            const n = addNode("variable", [wx, wy], { text: "Nouvelle variable" });
            const e = { id: uid(), fromNode: d.from, toNode: n.id, toEnd: "arrow", horacle: { sign: "+", proof: "hypothese", refs: [] } };
            e.label = edgeLabel(e.horacle);
            st.doc.edges.push(e);
            draw(); touch(); setTimeout(() => editInline(n.id), 30);
          }
        }
      }
    }
    svg.addEventListener("dblclick", (ev) => {
      if (!st.map || st.scenario) return;
      const g = ev.target.closest(".cm-node");
      if (g) { editInline(g.dataset.id); return; }
      const gr = ev.target.closest(".cm-group");
      if (gr) return;
      addNode("variable", toWorld(ev.clientX, ev.clientY));
    });
    svg.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      if (ev.ctrlKey || ev.metaKey) zoomAt(Math.exp(-ev.deltaY * 0.0022), ev.clientX, ev.clientY);
      else { st.view.x -= ev.deltaX; st.view.y -= ev.deltaY; applyView(); }
    }, { passive: false });
    // dépôt : article de la palette ou image
    stage.addEventListener("dragover", (ev) => { ev.preventDefault(); });
    stage.addEventListener("drop", (ev) => {
      ev.preventDefault();
      if (!st.map) return;
      const at = toWorld(ev.clientX, ev.clientY);
      const f = ev.dataTransfer.files && ev.dataTransfer.files[0];
      if (f && f.type.startsWith("image/")) { uploadImage(f, at); return; }
      const raw = ev.dataTransfer.getData("application/x-horacle-src");
      if (raw) { const s = JSON.parse(raw); addNode("link", at, { url: s.url || s.ref, title: s.title, ref: s.ref }); return; }
      const url = ev.dataTransfer.getData("text/uri-list") || ev.dataTransfer.getData("text/plain");
      if (url && /^(https?:\/\/|#|RP-)/.test(url.trim())) addNode("link", at, { url: url.trim(), title: "" });
    });
    root.addEventListener("dragstart", (ev) => {
      const li = ev.target.closest && ev.target.closest("#cm-src li[data-ref]");
      if (li) ev.dataTransfer.setData("application/x-horacle-src", JSON.stringify({ ref: li.dataset.ref, title: li.dataset.title, url: li.dataset.url }));
    });
    const onPaste = (ev) => {
      if (!st.map || !root.isConnected || ev.target.closest("input, textarea")) return;
      const item = [...(ev.clipboardData || {}).items || []].find((i) => i.type.startsWith("image/"));
      if (item) { ev.preventDefault(); uploadImage(item.getAsFile()); return; }
      const t = (ev.clipboardData.getData("text/plain") || "").trim();
      if (/^(https?:\/\/\S+|RP-[0-9a-f]{8})$/.test(t)) { ev.preventDefault(); addNode("link", null, { url: t, title: "" }); }
    };
    document.addEventListener("paste", onPaste);

    // ── clavier ──
    stage.addEventListener("keydown", (ev) => {
      if (!st.map || st.editing || ev.target.closest("input, textarea")) return;
      const mod = ev.metaKey || ev.ctrlKey;
      if ((ev.key === "Delete" || ev.key === "Backspace") && (st.sel.size || st.selEdge)) { ev.preventDefault(); removeSel(); }
      else if (mod && ev.key.toLowerCase() === "z") { ev.preventDefault(); ev.shiftKey ? redo() : undo(); }
      else if (mod && ev.key.toLowerCase() === "d") { ev.preventDefault(); duplicate(); }
      else if (mod && ev.key.toLowerCase() === "a") { ev.preventDefault(); st.sel = new Set(st.doc.nodes.map((n) => n.id)); draw(); insp(); }
      else if (ev.key === "Enter" && st.sel.size === 1) { ev.preventDefault(); editInline([...st.sel][0]); }
      else if (ev.key === "Escape") { st.sel.clear(); st.selEdge = null; if (st.scenario) { st.scenario = false; st.result = null; st.shocks = {}; bar(); } draw(); insp(); }
      else if (!mod && ev.key.toLowerCase() === "v") addNode("variable");
      else if (!mod && ev.key.toLowerCase() === "i") addNode("instrument");
      else if (!mod && ev.key.toLowerCase() === "n") addNode("note");
      else if (!mod && ev.key.toLowerCase() === "g") addGroup();
      else if (ev.key.startsWith("Arrow") && st.sel.size) {
        ev.preventDefault();
        const s = ev.shiftKey ? 20 : 4, by = byId();
        snapshot();
        for (const id of st.sel) { const n = by[id]; if (ev.key === "ArrowLeft") n.x -= s; if (ev.key === "ArrowRight") n.x += s; if (ev.key === "ArrowUp") n.y -= s; if (ev.key === "ArrowDown") n.y += s; }
        draw(); touch();
      }
    });

    // ── boutons ──
    root.addEventListener("click", async (ev) => {
      const o = ev.target.closest("[data-cm-open]");
      if (o) { open(o.dataset.cmOpen); return; }
      const add = ev.target.closest("[data-cm-add-src]");
      if (add) { const li = add.closest("li"); addNode("link", null, { url: li.dataset.url || li.dataset.ref, title: li.dataset.title, ref: li.dataset.ref }); return; }
      const rv = ev.target.closest("[data-cm-restore]");
      if (rv) {
        const d = await api("GET", `/api/maps/${encodeURIComponent(st.map.id)}/versions?version=${rv.dataset.cmRestore}`);
        snapshot(); st.doc = d.doc; draw(); await save({ note: `restauration de la v${rv.dataset.cmRestore}` }); insp(); return;
      }
      const le = ev.target.closest("[data-cm-edge]");
      if (le) { st.selEdge = le.dataset.cmEdge; st.sel.clear(); draw(); insp(); return; }
      const b = ev.target.closest("[data-cm]");
      if (!b) return;
      const a = b.dataset.cm;
      if (a === "new") {
        const title = prompt("Titre de la carte (la question qu'elle éclaire) :", "");
        if (title && title.trim()) create(title.trim(), opts.thesis || "").catch((e) => toast(e.message, true));
      } else if (a.startsWith("add-")) {
        const k = a.slice(4);
        if (k === "group") addGroup();
        else if (k === "link") { const u = prompt("Adresse : https://…, RP-xxxxxxxx ou #macro/theses/EURUSD", ""); if (u && u.trim()) addNode("link", null, { url: u.trim(), title: "" }); }
        else addNode(k);
      } else if (a === "del") removeSel();
      else if (a === "dup") duplicate();
      else if (a === "flip") { const e = st.doc.edges.find((x) => x.id === st.selEdge); if (e) { snapshot(); [e.fromNode, e.toNode] = [e.toNode, e.fromNode]; delete e.fromSide; delete e.toSide; draw(); touch(); insp(); } }
      else if (a === "undo") undo();
      else if (a === "redo") redo();
      else if (a === "zin") zoomAt(1.2);
      else if (a === "zout") zoomAt(1 / 1.2);
      else if (a === "fit") fit();
      else if (a === "scenario") { st.scenario = !st.scenario; st.panel = ""; if (!st.scenario) { st.shocks = {}; st.result = null; } st.sel.clear(); st.selEdge = null; draw(); bar(); insp(); }
      else if (a === "scn-clear") { st.shocks = {}; st.result = null; draw(); insp(); }
      else if (a === "text" || a === "hist" || a === "analysis") { st.panel = st.panel === a ? "" : a; if (a === "analysis") st.scenario = false; bar(); insp(); }
      else if (a === "to-thesis") toThesis();
      else if (a === "del-map") {
        if (!confirm(`Supprimer la carte « ${st.map.title} » ? (archivée, récupérable en base)`)) return;
        await api("DELETE", `/api/maps/${encodeURIComponent(st.map.id)}`);
        st.map = null; st.doc = { nodes: [], edges: [] }; draw(); bar(); insp(); loadList();
        if (opts.onOpen) opts.onOpen(null);
      }
    });
    root.addEventListener("change", (ev) => {
      if (ev.target.id === "cm-title" && st.map) { st.map.title = ev.target.value.trim() || st.map.title; save({ title: st.map.title }).then(loadList); }
      if (ev.target.id === "cm-thesis" && st.map) { st.map.thesis = ev.target.value.trim(); save({ thesis: st.map.thesis }).then(loadList); }
      if (ev.target.id === "cm-img") uploadImage(ev.target.files[0]);
    });
    let listT;
    root.addEventListener("input", (ev) => {
      if (ev.target.id === "cm-q") { st.listQ = ev.target.value; clearTimeout(listT); listT = setTimeout(loadList, 200); }
      if (ev.target.id === "cm-src-q") { st.srcQ = ev.target.value.trim(); clearTimeout(srcT); srcT = setTimeout(loadSources, 350); }
    });
    const onResize = () => { if (root.isConnected && !st.map) applyView(); };
    window.addEventListener("resize", onResize);

    // ── démarrage ──
    applyView(); draw(); bar(); insp();
    loadSources();
    loadList().then(async (maps) => {
      if (opts.mapId && opts.mapId !== "new") open(opts.mapId);
      else if (opts.mapId === "new") {
        const title = opts.thesis ? `Chaîne causale : ${opts.thesis}` : "Nouvelle carte";
        create(title, opts.thesis || "").catch((e) => toast(e.message, true));
      } else if (maps[0]) open(maps[0].id);
    });

    return {
      destroy() {
        st.destroyed = true;
        if (st.dirty) save();
        clearInterval(poll);
        window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp);
        window.removeEventListener("resize", onResize); document.removeEventListener("paste", onPaste);
      },
    };
  }

  window.HoMap = { mount, preview, setHelpers: (h) => { H = h; } };
})();
