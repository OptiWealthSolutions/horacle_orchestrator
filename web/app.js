/* Horacle Orchestrator — UI sans build. Vanilla JS, routage par hash, sondage léger.
   Toute chaîne externe passe par esc() ; toute URL externe par safeUrl(). */
"use strict";

// Navigation : une section par fonction du desk (et non plus un onglet par projet).
// `parts` = vues empilées dans la section ; `scene` = paysage de la bannière.
const SECTIONS = [
  { id: "overview", label: "Dashboard", scene: "overview" },
  { id: "macro", label: "Macro Research", parts: ["hub"], scene: "macro", sub: "thèses à venir en un coup d'œil, cartes causales de recherche ; le reste vit dans le Hub" },
  { id: "trading", label: "Trading", tabs: ["desk", "track", "trade_record", "fonds_propres", "edge", "thanos", "proplab", "vps"], scene: "track", sub: "desk d'exécution, comptes live, trade record FTMO réels, paniers Fonds propres, usure de l'alpha, backtests Thanos et PropFirm, VPS MetaTrader 5" },
  { id: "investissement", label: "Investissement", tabs: ["portefeuille", "capitalis", "equity", "doctrine_invest"], scene: "capitalis", sub: "plan du portefeuille face au détenu, propositions Capitalis, notes de recherche actions, doctrine" },
  { id: "perso", label: "Perso", tabs: ["agenda", "taches", "objectifs", "activity", "apply"], scene: "apply", sub: "agenda et révisions, tâches et capture, objectifs et habitudes, productivité (temps, écran, livrables), candidatures" },
  { id: "learning", label: "Learning", tabs: ["apprendre", "polyglot"], scene: "learning", sub: "hub d'apprentissage d'une idée (plan, ressources, questions, cartes), PolyGlot FR→EN/ES" },
  // Réglages : hors de la barre, ouvert par la roue crantée à droite
  { id: "reglages", label: "Réglages", tabs: ["general", "variables", "alert_rules", "surveillance", "code", "os"], scene: "proplab", sub: "apparence, variables de l'orchestrateur, règles d'alerte, surveillance des services, code et branches, Horacle OS", hidden: true },
];
const PART_TITLE = { desk: "Desk", alert_rules: "Alertes", portefeuille: "Portefeuille", edge: "Alpha & OOS", capitalis: "Capitalis", equity: "Analyses", doctrine_invest: "Doctrine", track: "Comptes live", trade_record: "Trade Record", fonds_propres: "Fonds propres", thanos: "Thanos", proplab: "PropFirm Lab",
  vps: "VPS & backtests", vps_bridge: "Connexion", vps_files: "Fichiers", vps_backtest: "Backtest MT5", vps_offload: "Tâches déléguées", vps_results: "Résultats",
  agenda: "Agenda", taches: "Tâches", objectifs: "Objectifs", activity: "Productivité", os: "Horacle OS", apply: "Apply Tracker", apprendre: "Apprendre", polyglot: "PolyGlot",
  general: "Général", variables: "Variables", surveillance: "Surveillance", code: "Code et branches", journal: "Actions, logs et sauvegardes" };
const VPS_TABS = ["vps_bridge", "vps_files", "vps_backtest", "vps_offload", "vps_results"];
// Anciennes adresses (#live, #strategies, #systeme, #vps/vps_results, #journal…) → nouvelle section/onglet
const SEC_LEGACY = { live: "trading", strategies: "trading", systeme: "reglages", vps: "trading", recherche: "macro" };
const PART_LEGACY = { journal: "surveillance" };
for (const v of VPS_TABS) PART_LEGACY[v] = "vps";
const ALIAS = {};
for (const sec of SECTIONS) for (const part of (sec.tabs || sec.parts || [])) ALIAS[part] = sec.id;
const sectionOf = (pid) => {
  const sec = SECTIONS.find((x) => (x.tabs || x.parts || []).includes(pid));
  const list = sec ? (sec.tabs || sec.parts || []) : [];
  if (!sec && pid === "research") return "macro/research";  // fiche Research Platform, rangée sous Macro Research
  if (!sec && pid === "hub") return "macro/theses";
  return sec ? (list.length > 1 ? `${sec.id}/${pid}` : sec.id) : "overview";
};
// Destination d'une tuile = celle de la barre : l'application elle-même (Stratégies, PropFirm, Recherche)
// ou la vue de l'orchestrateur. Application éteinte : sa fiche dans l'orchestrateur, pour la démarrer.
// Projets dont la barre mène à l'application elle-même ; l'adresse vient du registre (service « ui » avec `open`).
const APP_DIRECT = new Set(["thanos", "proplab", "research"]);
const svcOf = (pid, pred) => ((S.eco && S.eco.projects.find((p) => p.id === pid)) || { services: [] }).services.find(pred);
const appUrl = (pid) => (APP_DIRECT.has(pid) ? (svcOf(pid, (s) => s.role === "ui" && s.open) || {}).open : null);
const apiDocs = (pid) => { const s = svcOf(pid, (x) => x.role === "api" && x.port) || svcOf(pid, (x) => x.port); return s ? `http://127.0.0.1:${s.port}/docs` : null; };
const STATE_LABEL = { up: "en ligne", idle: "planifié", down: "arrêté", degraded: "dégradé",
  starting: "démarrage…", stopping: "arrêt…" };

const S = {
  eco: null, tab: null, timers: [], logSvc: null, secTab: {},
  fpData: null, fpCapital: 1000, fpVol: "reco", fpWorld: "central", fpCurveMode: "mc", fpSelected: "FP_OPT_6J",
  capAccount: "IBKR_30k",
  vpsJob: null, vpsProfile: "mt5_compile", vpsFilterKind: "", vpsFilterStatus: "", vpsHealth: null,
  vpsProcs: null, vpsFsPath: "", vpsFsFilter: "", vpsFsPreview: null, vpsBtExpert: "",
  actPeriod: "today",
  pgPreview: null, pgPreviewMeta: null, pgTheme: "macro", pgCatFilter: "",
};

// ── utilitaires ─────────────────────────────────────────────────────────────
const $ = (sel, el = document) => el.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (typeof u === "string" && /^https?:\/\//i.test(u) ? u : "");
const num = (v, d = 2) => (v == null || Number.isNaN(+v) ? "—" : (+v).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }));
const int = (v) => (v == null ? "—" : (+v).toLocaleString("fr-FR"));
const bytes = (v) => (v == null ? "—" : v >= 1048576 ? `${num(v / 1048576, 1)} Mo` : `${num(v / 1024, 0)} Ko`);
const pct = (v, d = 1) => (v == null ? "—" : `${num(v * 100, d)} %`);
const sign = (v) => (v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : "");

function ago(iso) {
  if (!iso) return "—";
  const t = typeof iso === "number" ? iso * 1000 : Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");
  if (Number.isNaN(t)) return esc(iso);
  const s = (Date.now() - t) / 1000;
  if (s < 60) return "à l'instant";
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
  if (s < 86400) return `il y a ${Math.round(s / 3600)} h`;
  if (s < 86400 * 30) return `il y a ${Math.round(s / 86400)} j`;
  return new Date(t).toLocaleDateString("fr-FR");
}
const day = (iso) => (iso ? new Date(Date.parse(iso)).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" }) : "—");

// Cache des lectures (GET) côté navigateur : revenir sur une vue est instantané, et deux vues qui lisent la même
// route partagent une seule requête en vol. Toute écriture (POST, DELETE…) vide le cache : l'état affiché suit
// toujours la dernière action. Les sondes (état des services, fraîcheur, positions) ne sont jamais mises en cache.
const API = { ttl: (() => { try { const v = localStorage.getItem("horacle.cacheTtl"); return v == null ? 30000 : +v * 1000; } catch { return 30000; } })() };
const API_NOCACHE = /^\/api\/(maps|cb\/|memory\/|morning|agenda|perso\/|learn\/|learn$|ecosystem|freshness|vps\/positions|events|alerts|today|scorecard|refresh(\/|$)|services\/[^/]+\/logs)/;
const apiCache = new Map();
const apiClear = () => apiCache.clear();
async function apiFetch(path, opts) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  let body = null;
  try { body = await r.json(); } catch { /* corps vide */ }
  if (!r.ok) throw new Error((body && body.detail) || `HTTP ${r.status}`);
  return body;
}
async function api(path, opts = {}) {
  const method = (opts.method || "GET").toUpperCase();
  if (method !== "GET") {
    try { return await apiFetch(path, opts); } finally { apiClear(); }
  }
  if (API_NOCACHE.test(path) || /[?&]refresh=(1|true)/.test(path)) return apiFetch(path, opts);
  const hit = apiCache.get(path);
  if (hit && Date.now() - hit.at < API.ttl) return hit.p;
  const p = apiFetch(path, opts);
  apiCache.set(path, { at: Date.now(), p });
  p.catch(() => apiCache.delete(path));
  return p;
}
const post = (path, body) => api(path, { method: "POST", ...(body ? { body: JSON.stringify(body) } : {}) });

let toastTimer;
function toast(msg, bad = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = `toast show${bad ? " bad" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = "toast"), bad ? 5000 : 2600);
}

const card = (title, body, { tag = "", actions = "", cls = "" } = {}) => `
  <section class="card ${cls}">
    <div class="card-head"><div class="card-title">${esc(title)}</div>
      <div class="card-actions">${tag ? `<span class="card-tag">${tag}</span>` : ""}${actions}</div></div>
    ${body}
  </section>`;
const kpis = (items, cls = "") => `<div class="kpi-grid ${cls}">${items.map(([n, v, sub = "", c = ""]) => `
  <div class="kpi"><div class="kpi-name">${esc(n)}</div><div class="kpi-value ${c}">${v}</div>${sub ? `<div class="kpi-sub">${sub}</div>` : ""}</div>`).join("")}</div>`;
const table = (head, rows, empty = "Rien à afficher.") => rows.length ? `
  <div class="tbl-wrap"><table class="tbl"><thead><tr>${head.map((h) => `<th class="${h.startsWith(">") ? "r" : ""}">${esc(h.replace(/^>/, ""))}</th>`).join("")}</tr></thead>
  <tbody>${rows.join("")}</tbody></table></div>` : `<div class="empty">${empty}</div>`;
const bar = (v) => `<div class="bar"><i style="width:${Math.max(0, Math.min(1, v || 0)) * 100}%"></i></div>`;
const link = (url, text) => (safeUrl(url) ? `<a href="${esc(safeUrl(url))}" target="_blank" rel="noopener">${text}</a>` : text);
const btn = (label, data, cls = "btn-ghost btn-sm", extra = "") =>
  `<button class="btn ${cls}" ${Object.entries(data).map(([k, v]) => `data-${k}="${esc(v)}"`).join(" ")} ${extra}>${esc(label)}</button>`;
const failed = (r, what) => (r && r.ok === false ? `<div class="note note-bad">${esc(what)} : ${esc(r.error)}</div>` : "");
const sentBadge = (s) => (s ? `<span class="badge ${s === "positive" ? "pos" : s === "negative" ? "neg" : ""}">${esc(s.slice(0, 3))}</span>` : "");

// ── services (rendu partagé, repeint à chaque sondage) ────────────────────────
function svcRow(s) {
  const st = s.status || { state: "down", detail: "" };
  const state = st.state;
  const busy = state === "starting" || state === "stopping";
  const meta = [STATE_LABEL[state] || state, st.detail, st.pid ? `PID ${st.pid}` : "", st.latency_ms != null ? `${Math.round(st.latency_ms)} ms` : ""]
    .filter(Boolean).join(" · ");
  const h = s.history;
  const strip = h ? `<div class="strip">${h.strip.map((x) => `<i class="${x || ""}"></i>`).join("")}</div>
    <div class="svc-meta">${h.uptime != null ? pct(h.uptime) : "—"} · 24 h</div>` : `<div class="svc-meta faint">pas d'historique</div>`;
  const live = state === "up" || state === "idle" || state === "degraded";
  const b = [];
  if (s.open && (state === "up" || state === "degraded")) b.push(btn("Ouvrir ↗", { act: "open", url: s.open }));
  if (s.kind === "job") {
    if (state === "down") b.push(btn("Activer", { act: "svc", id: s.id, action: "start" }, "btn btn-sm"));
    else {
      b.push(btn("Lancer", { act: "svc", id: s.id, action: "start" }, "btn-ghost btn-sm", busy ? "disabled" : ""));
      b.push(btn("Désactiver", { act: "svc", id: s.id, action: "stop" }, "btn-ghost btn-sm", busy ? "disabled" : ""));
    }
  } else if (live) {
    b.push(btn("Redémarrer", { act: "svc", id: s.id, action: "restart" }, "btn-ghost btn-sm", busy ? "disabled" : ""));
    b.push(btn("Arrêter", { act: "svc", id: s.id, action: "stop" }, "btn-ghost btn-sm", busy ? "disabled" : ""));
  } else {
    b.push(btn("Démarrer", { act: "svc", id: s.id, action: "start" }, "btn btn-sm", busy ? "disabled" : ""));
  }
  if (s.control !== "app") b.push(btn("Logs", { act: "log", id: s.id }));
  return `<div class="svc">
    <span class="dot ${state}" title="${esc(STATE_LABEL[state] || state)}"></span>
    <div style="min-width:0"><div class="svc-name">${esc(s.name)} <span class="role role-${esc(s.role)}">${esc(ROLE_LABEL[s.role] || s.role || "")}</span></div><div class="svc-meta">${esc(meta)}</div></div>
    <span class="svc-port">${s.port ? ":" + s.port : s.kind === "job" ? "job" : "app"}</span>
    <div class="strip-cell">${strip}</div>
    <div class="svc-actions">${b.join("")}</div>
  </div>`;
}

function project(id) { return S.eco && S.eco.projects.find((p) => p.id === id); }

function servicesCard(pid) {
  const p = project(pid);
  if (p && !p.services.some((s) => s.enabled !== false)) {
    return card("Services", `<div class="muted">Application désactivée (remplacée par Perso › Productivité).</div>`,
      { tag: p.path ? `<span class="mono" style="text-transform:none">${esc(p.path)}</span>` : "" });
  }
  const actions = btn("Tout démarrer", { act: "project", id: pid, action: "start" }) +
    btn("Tout arrêter", { act: "project", id: pid, action: "stop" });
  return card("Services", `<div data-services="${esc(pid)}">${p ? p.services.map(svcRow).join("") : '<div class="skeleton">Sondage…</div>'}</div>`,
    { actions, tag: p && p.path ? `<span class="mono" style="text-transform:none">${esc(p.path)}</span>` : "" });
}

function paintServices() {
  if (!S.eco) return;
  paintTiles();
  document.querySelectorAll("[data-services]").forEach((el) => {
    const p = project(el.dataset.services);
    if (p) setHtml(el, p.services.map(svcRow).join(""));
  });
  const activeProjects = S.eco.projects.filter((p) => p.services.some((s) => s.enabled !== false));
  const box = $("#ov-servers");
  if (box) {
    const bad = activeProjects.filter((p) => ["down", "degraded"].includes(coreState(p).state));
    const sum = $("#ov-servers-sum");
    if (sum) setHtml(sum, bad.length
      ? `<b class="neg">${int(bad.length)} projet${bad.length > 1 ? "s" : ""} à regarder</b> : ${bad.map((p) => esc(p.name)).join(" · ")}`
      : `${int(activeProjects.length)} projets en ligne · tâches de fond`);
    if (bad.length) box.dataset.foldForce = "open"; else delete box.dataset.foldForce;
    applyFolds(box.parentElement);
  }
  const c = S.eco.counts || {};
  const total = Object.values(c).reduce((a, b) => a + b, 0);
  const up = (c.up || 0) + (c.idle || 0);
  setHtml($("#summary"), `
    <span><i class="dot"></i>${up}/${total} en ligne</span>
    ${c.degraded ? `<span class="warn"><i class="dot degraded"></i>${c.degraded} dégradé</span>` : ""}
    ${c.down ? `<span class="neg"><i class="dot down"></i>${c.down} arrêté${c.down > 1 ? "s" : ""}</span>` : ""}`);
}

async function pollEco() {
  clearTimeout(S.ecoTimer);
  if (document.hidden) { S.ecoTimer = setTimeout(pollEco, 10000); return; }  // onglet caché : pas de sonde
  try {
    S.eco = await api("/api/ecosystem");
    paintServices();
  } catch (e) {
    setHtml($("#summary"), `<span class="neg">orchestrateur injoignable</span>`);
  }
  const pending = S.eco && S.eco.projects.some((p) => p.services.some((s) => ["starting", "stopping"].includes(s.status?.state)));
  clearTimeout(S.ecoTimer);
  S.ecoTimer = setTimeout(pollEco, pending ? 1000 : 10000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) pollEco(); });

// N'écrit le DOM que si le rendu a changé (évite de reconstruire les tuiles à chaque sonde).
function setHtml(node, html) { if (node && node._html !== html) { node.innerHTML = html; node._html = html; } }

// ── vues ────────────────────────────────────────────────────────────────────
const VIEWS = {};

const DESCR = {
  "research-ingest": "Collecte des flux (banques centrales, desks, arXiv) toutes les 30 min. Sans elle, la base ne bouge plus.",
  "hub-tradingview": "Synchronise la watchlist TradingView du Hub.",
  "hub-m3v4": "Recalcule le modèle M3 v4 en live, tâche planifiée.",
  "proplab-banc": "PropFirm Research Lab : banc IS / OOS, paniers, plans propfirm.",
  "apply-web": "Serveur Vite de développement (rechargement à chaud). L'interface de tous les jours est servie par :8002.",
};
const ROLE_LABEL = { ui: "UI", api: "API", app: "app", tool: "outil", dev: "dev", job: "tâche" };
const isOn = (s) => ["up", "idle", "degraded", "starting"].includes(s.status?.state);

// État d'un projet = état de son cœur (ui + api + app)
function coreState(p) {
  const core = p.services.filter((s) => ["ui", "api", "app"].includes(s.role));
  if (!core.length) return { core, on: 0, busy: false, state: "idle" };
  const states = core.map((s) => s.status?.state || "down");
  const busy = states.some((x) => x === "starting" || x === "stopping");
  const on = core.filter(isOn).length;
  const state = busy ? (states.includes("stopping") ? "stopping" : "starting")
    : on === 0 ? "down" : on < core.length || states.includes("degraded") ? "degraded" : "up";
  return { core, on, busy, state };
}

// ── paysages des tuiles : SVG génératif, une scène par application ─────────────
// Une photo déposée dans web/landscapes/<projet>.(jpg|jpeg|png|webp) remplace la scène (GET /api/landscapes).
const SCENES = {
  overview: { kind: "hills", sky: ["#d8ccf7", "#b8d4f4", "#e6eefc"], sun: "#ffffff", sunAt: [0.72, 0.32], layers: ["#a7cfa0", "#7eb47d", "#55915d", "#3a7146"] },
  learning: { kind: "hills", sky: ["#c7d2fe", "#dbeafe", "#f3e8ff"], sun: "#fffdf7", sunAt: [0.34, 0.34], layers: ["#93c5bd", "#64a59b", "#3f8177", "#275e56"] },
  thanos:   { kind: "peaks", sky: ["#1d2b53", "#6b3f8f", "#f0875a"], sun: "#ffd58a", sunAt: [0.72, 0.55], layers: ["#7a4a86", "#56346e", "#3a2452", "#1f1433"] },
  proplab:  { kind: "dunes", sky: ["#f9d976", "#f39f86"], sun: "#fff4c9", sunAt: [0.25, 0.42], layers: ["#eab06a", "#d98e4f", "#bd6c3c", "#93502e"] },
  hub:      { kind: "lake", sky: ["#7fb2f0", "#cfe6fb"], sun: "#ffffff", sunAt: [0.8, 0.28], layers: ["#8fa9c7", "#5f7f9f", "#3d5c78"], water: ["#4f7ea6", "#9cc3e0"] },
  research: { kind: "forest", sky: ["#b8d8c8", "#eef3e2"], sun: "#fffbe8", sunAt: [0.3, 0.3], layers: ["#8fb59a", "#5e8f6e", "#3c6b4e", "#23452f"], fog: true },
  track:    { kind: "night", sky: ["#070b1f", "#14244a", "#28566b"], sun: "#e8f1ff", sunAt: [0.78, 0.22], layers: ["#1e3550", "#152841", "#0c1a2c"], aurora: "#5ef0b0", stars: true },
  os:       { kind: "sea", sky: ["#ff9a8b", "#ffd3a5"], sun: "#fff1d6", sunAt: [0.5, 0.58], layers: ["#d9807a"], water: ["#4b6cb7", "#f6a38a"] },
  macro:    { kind: "lake", sky: ["#0f2b4c", "#2f6690", "#9ec5e8"], sun: "#ffe9b0", sunAt: [0.82, 0.42], layers: ["#4a7aa6", "#2f5c86", "#1d3f63"], water: ["#16324f", "#6a9cc8"] },
  capitalis:{ kind: "peaks", sky: ["#0d1b2a", "#1b3a4b", "#415a77"], sun: "#e0e1dd", sunAt: [0.8, 0.3], layers: ["#344e41", "#243b30", "#16261f"] },
  vps:      { kind: "night", sky: ["#091324", "#152b48", "#274c77"], sun: "#dbeafe", sunAt: [0.22, 0.28], layers: ["#1e3550", "#14273e", "#0b1726"], aurora: "#60a5fa", stars: true },
  apply:    { kind: "hills", sky: ["#fbc2eb", "#a6c1ee"], sun: "#fff6fb", sunAt: [0.68, 0.36], layers: ["#9fc79a", "#79ad7a", "#55915d", "#3b7448"] },
};

function rng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6d2b79f5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t ^= t + Math.imul(t ^ (t >>> 7), 61 | t); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const hashStr = (x) => [...x].reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 16777619), 2166136261);

function ridge(r, W, H, base, amp, kind, pad = 0) {
  const k = 320 / Math.max(W, 320) * (W > 320 ? 2.2 : 1);  // bannière large : relief plus étiré
  const f = [(0.012 + r() * 0.01) * k, (0.03 + r() * 0.02) * k, (0.07 + r() * 0.04) * k], ph = [r() * 6, r() * 6, r() * 6];
  const x0 = -pad, x1 = W + pad;
  let d = `M${x0} ${H}`;
  const step = Math.max(6, Math.round(W / 68));
  for (let x = x0; x <= x1 + step; x += step) {
    let y;
    if (kind === "peaks") y = base - amp * (Math.abs(Math.sin(x * f[0] + ph[0])) * 0.8 + Math.abs(Math.sin(x * f[1] + ph[1])) * 0.35 + Math.sin(x * f[2] + ph[2]) * 0.08);
    else if (kind === "dunes") y = base - amp * (Math.sin(x * f[0] + ph[0]) * 0.6 + Math.sin(x * f[1] * 0.6 + ph[1]) * 0.25);
    else if (kind === "forest") y = base - amp * (Math.sin(x * f[0] + ph[0]) * 0.4 + Math.abs(Math.sin(x * 0.45 * k + ph[2])) * 0.35 + r() * 0.15);
    else y = base - amp * (Math.sin(x * f[0] + ph[0]) * 0.55 + Math.sin(x * f[1] + ph[1]) * 0.2);
    d += ` L${x.toFixed(0)} ${y.toFixed(1)}`;
  }
  return d + ` L${x1 + step} ${H} Z`;
}

// Scène dessinée pour une tuile (320 × 180) ou pour une bannière animée GPU (1600 × 176).
const LAND_CACHE = {};
function landscape(pid, W = 320, H = 180, animated = false) {
  const key = `${pid}-${W}x${H}${animated ? "-anim" : ""}`;
  if (LAND_CACHE[key]) return LAND_CACHE[key];
  const r = rng(hashStr(pid)), k = H / 180, kx = W / 320, pad = animated ? 80 : 0;
  const sc = SCENES[pid] || { kind: "hills", sky: [`hsl(${hashStr(pid) % 360} 60% 70%)`, "#f4efe6"], sun: "#fff", sunAt: [0.7, 0.3], layers: ["#9aa", "#788", "#566"] };
  const id = `ls-${key}`;
  const stops = sc.sky.map((c, i) => `<stop offset="${(i / (sc.sky.length - 1)).toFixed(2)}" stop-color="${c}"/>`).join("");
  let g = `<defs><linearGradient id="${id}-s" x1="0" y1="0" x2="0" y2="1">${stops}</linearGradient>
    <radialGradient id="${id}-g"><stop offset="0" stop-color="${sc.sun}" stop-opacity=".6"/><stop offset="1" stop-color="${sc.sun}" stop-opacity="0"/></radialGradient>`;
  if (sc.water) g += `<linearGradient id="${id}-w" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sc.water[1]}"/><stop offset="1" stop-color="${sc.water[0]}"/></linearGradient>`;
  if (sc.aurora) g += `<linearGradient id="${id}-a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sc.aurora}" stop-opacity="0"/><stop offset=".6" stop-color="${sc.aurora}" stop-opacity=".48"/><stop offset="1" stop-color="${sc.aurora}" stop-opacity="0"/></linearGradient>`;
  g += `</defs><rect width="${W}" height="${H}" fill="url(#${id}-s)"/>`;
  if (sc.stars) {
    let stSvg = "";
    for (let i = 0; i < 42 * Math.max(1, kx / 2); i++) stSvg += `<circle cx="${(r() * W).toFixed(1)}" cy="${(r() * H * 0.55).toFixed(1)}" r="${(0.35 + r() * 0.85).toFixed(2)}" fill="#fff" opacity="${(0.45 + r() * 0.55).toFixed(2)}"/>`;
    g += animated ? `<g class="bn-stars">${stSvg}</g>` : stSvg;
  }
  if (sc.aurora) {
    let au = "";
    for (let i = 0; i < 3; i++) {
      const X = (v) => (v * kx).toFixed(1), Y = (v) => (v * k).toFixed(1);
      au += `<path d="M${X(-30 + i * 30)} ${Y(70 + i * 6)} C ${X(80 + i * 20)} ${Y(10 + i * 10)}, ${X(190 - i * 15)} ${Y(90 - i * 12)}, ${X(360)} ${Y(30 + i * 14)} L ${X(360)} ${Y(60 + i * 14)} C ${X(190 - i * 15)} ${Y(115 - i * 12)}, ${X(80 + i * 20)} ${Y(40 + i * 10)}, ${X(-30 + i * 30)} ${Y(95 + i * 6)} Z" fill="url(#${id}-a)" opacity="${0.8 - i * 0.2}"/>`;
    }
    g += animated ? `<g class="bn-aurora">${au}</g>` : au;
  }
  const [sx, sy] = [sc.sunAt[0] * W, sc.sunAt[1] * H];
  if (animated) {
    g += `<g class="bn-glow"><circle cx="${sx}" cy="${sy}" r="${52 * k}" fill="url(#${id}-g)"/></g><circle cx="${sx}" cy="${sy}" r="${(sc.kind === "night" ? 9 : 15) * k}" fill="${sc.sun}"/>`;
    if (sc.kind !== "night") {
      g += `<g class="bn-cloud-a" fill="#fff" opacity=".16"><ellipse cx="${(W * 0.22).toFixed(0)}" cy="${(H * 0.24).toFixed(0)}" rx="${(115 * k).toFixed(0)}" ry="${(12 * k).toFixed(0)}"/><ellipse cx="${(W * 0.62).toFixed(0)}" cy="${(H * 0.2).toFixed(0)}" rx="${(140 * k).toFixed(0)}" ry="${(14 * k).toFixed(0)}"/></g>
        <g class="bn-cloud-b" fill="#fff" opacity=".11"><ellipse cx="${(W * 0.42).toFixed(0)}" cy="${(H * 0.33).toFixed(0)}" rx="${(160 * k).toFixed(0)}" ry="${(11 * k).toFixed(0)}"/><ellipse cx="${(W * 0.85).toFixed(0)}" cy="${(H * 0.29).toFixed(0)}" rx="${(110 * k).toFixed(0)}" ry="${(10 * k).toFixed(0)}"/></g>`;
    }
  } else {
    g += `<circle cx="${sx}" cy="${sy}" r="${46 * k}" fill="url(#${id}-g)"/><circle cx="${sx}" cy="${sy}" r="${(sc.kind === "night" ? 9 : 15) * k}" fill="${sc.sun}"/>`;
  }
  const waterTop = sc.water ? (sc.kind === "sea" ? 112 : 128) * k : null;
  const n = sc.layers.length;
  sc.layers.forEach((c, i) => {
    const base = sc.water ? waterTop - 4 * k + i * 7 * k : (96 + i * 22) * k;
    const amp = (sc.kind === "sea" ? 6 : (sc.kind === "peaks" ? 58 : 30) * (1 - i / (n + 1.5))) * k;
    const path = `<path d="${ridge(r, W, H, base, amp, sc.kind, pad)}" fill="${c}"/>`;
    const mist = sc.fog && i < n - 1 ? `<rect x="${-pad}" y="${base - 10 * k}" width="${W + pad * 2}" height="${H}" fill="#fff" opacity=".13"/>` : "";
    g += animated ? `<g class="bn-layer bn-l${Math.min(i, 3)}">${path}${mist}</g>` : `${path}${mist}`;
  });
  if (sc.water) {
    g += `<rect y="${waterTop}" width="${W}" height="${H - waterTop}" fill="url(#${id}-w)"/>`;
    let gl = "";
    for (let i = 0; i < 9; i++) { const y = waterTop + (6 + i * 6.5) * k, w = (16 + r() * 50) * k; gl += `<rect x="${(sx - w / 2 + (r() - 0.5) * 30 * k).toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(0.6, 1.4 * k).toFixed(1)}" fill="${sc.sun}" opacity="${(0.55 - i * 0.05).toFixed(2)}"/>`; }
    g += animated ? `<g class="bn-glint">${gl}</g>` : gl;
  }
  return (LAND_CACHE[key] = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${g}</svg>`);
}

function svgUrl(inner, w = 480, h = 100) {
  const enc = encodeURIComponent(`<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${w} ${h}' preserveAspectRatio='none'>${inner}</svg>`)
    .replace(/'/g, "%27").replace(/\(/g, "%28").replace(/\)/g, "%29");
  return `url(data:image/svg+xml,${enc})`;
}

const SOLAR_KEYFRAMES = [
  { h: 0,  sky: ["#070716", "#13112d", "#261c47"], orb: "#e8e2ff", layers: ["#362c4a", "#28203a", "#1b152a", "#0f0b1a"], stars: 0.90, aurora: 0.24, cloud: 0.10 },
  { h: 5,  sky: ["#12102c", "#2b214d", "#5c3f6b"], orb: "#e2dcff", layers: ["#48374d", "#35273c", "#24192b", "#140d1a"], stars: 0.50, aurora: 0.12, cloud: 0.14 },
  { h: 6,  sky: ["#2d2452", "#6e4e7d", "#d89588"], orb: "#ffe0b5", layers: ["#b58b73", "#8e665c", "#644448", "#3d2833"], stars: 0.10, aurora: 0.00, cloud: 0.24 },
  { h: 8,  sky: ["#4b538a", "#837eb5", "#dcbec7"], orb: "#fff5de", layers: ["#dfb992", "#be8e6f", "#916259", "#5c3b42"], stars: 0.00, aurora: 0.00, cloud: 0.30 },
  { h: 10, sky: ["#445088", "#7976b0", "#d4b0bd"], orb: "#fff8e6", layers: ["#dcb58b", "#ba8869", "#8c5c54", "#57363e"], stars: 0.00, aurora: 0.00, cloud: 0.34 },
  { h: 12, sky: ["#3f4b82", "#7270ab", "#cfaab8"], orb: "#fffcf0", layers: ["#d8b084", "#b58263", "#86564f", "#52323a"], stars: 0.00, aurora: 0.00, cloud: 0.34 },
  { h: 15, sky: ["#322b63", "#6b4f8c", "#cc8f8d"], orb: "#ffe8c2", layers: ["#cfa077", "#a8705b", "#7a494b", "#492936"], stars: 0.00, aurora: 0.00, cloud: 0.30 },
  { h: 17, sky: ["#24194a", "#6d3b75", "#de7f6c"], orb: "#ffcb8c", layers: ["#c48768", "#995854", "#6b3844", "#3c1e2e"], stars: 0.06, aurora: 0.00, cloud: 0.26 },
  { h: 19, sky: ["#120e2e", "#392254", "#7b4062"], orb: "#f0b3c8", layers: ["#5c3d4e", "#432a3d", "#2c1b2c", "#180e1c"], stars: 0.48, aurora: 0.14, cloud: 0.15 },
  { h: 20, sky: ["#09091c", "#171438", "#2d2354"], orb: "#e8e2ff", layers: ["#3b3052", "#2c2240", "#1e162f", "#100c1c"], stars: 0.88, aurora: 0.22, cloud: 0.10 },
  { h: 23, sky: ["#070716", "#13112d", "#261c47"], orb: "#e8e2ff", layers: ["#362c4a", "#28203a", "#1b152a", "#0f0b1a"], stars: 0.90, aurora: 0.24, cloud: 0.10 },
];

function mixHex(a, b, t) {
  const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
  const c = (sh) => Math.round(((pa >> sh) & 255) * (1 - t) + ((pb >> sh) & 255) * t).toString(16).padStart(2, "0");
  return `#${c(16)}${c(8)}${c(0)}`;
}

function solarProfile(hour) {
  const h = ((Number(hour) % 24) + 24) % 24;
  let k0 = SOLAR_KEYFRAMES[0], k1 = SOLAR_KEYFRAMES[SOLAR_KEYFRAMES.length - 1];
  for (let i = 0; i < SOLAR_KEYFRAMES.length - 1; i++) {
    if (h >= SOLAR_KEYFRAMES[i].h && h <= SOLAR_KEYFRAMES[i + 1].h) { k0 = SOLAR_KEYFRAMES[i]; k1 = SOLAR_KEYFRAMES[i + 1]; break; }
  }
  const span = Math.max(1, k1.h - k0.h);
  const t = Math.max(0, Math.min(1, (h - k0.h) / span));
  const lerp = (a, b) => a * (1 - t) + b * t;
  const isDay = h >= 6 && h <= 19;
  let sx, sy;
  if (h >= 6 && h <= 18) {
    const u = (h - 6) / 12; // 6h=Est(12%), 12h=Zénith(50%, 18%), 18h=Ouest(88%)
    sx = 12 + u * 76;
    sy = 68 - 50 * Math.sin(u * Math.PI);
  } else if (h === 19) {
    sx = 92; sy = 76;
  } else {
    const nh = h >= 20 ? h - 20 : h + 4;
    const nu = nh / 9;
    sx = 15 + nu * 72;
    sy = 62 - 42 * Math.sin(nu * Math.PI);
  }
  return {
    h,
    isDay,
    sx: Math.round(sx),
    sy: Math.round(sy),
    sky: k0.sky.map((c, i) => mixHex(c, k1.sky[i], t)),
    orb: mixHex(k0.orb, k1.orb, t),
    layers: k0.layers.map((c, i) => mixHex(c, k1.layers[i], t)),
    stars: lerp(k0.stars, k1.stars),
    aurora: lerp(k0.aurora, k1.aurora),
    cloud: lerp(k0.cloud, k1.cloud),
  };
}

function sculptedCloudCluster(cx, cy, scale, rimColor, op) {
  const s = scale;
  const d = `M ${(cx - 72 * s).toFixed(1)} ${(cy + 6 * s).toFixed(1)} `
    + `C ${(cx - 76 * s).toFixed(1)} ${(cy - 2 * s).toFixed(1)}, ${(cx - 56 * s).toFixed(1)} ${(cy - 10 * s).toFixed(1)}, ${(cx - 38 * s).toFixed(1)} ${(cy - 7 * s).toFixed(1)} `
    + `C ${(cx - 32 * s).toFixed(1)} ${(cy - 20 * s).toFixed(1)}, ${(cx - 6 * s).toFixed(1)} ${(cy - 22 * s).toFixed(1)}, ${(cx + 6 * s).toFixed(1)} ${(cy - 11 * s).toFixed(1)} `
    + `C ${(cx + 22 * s).toFixed(1)} ${(cy - 20 * s).toFixed(1)}, ${(cx + 48 * s).toFixed(1)} ${(cy - 14 * s).toFixed(1)}, ${(cx + 54 * s).toFixed(1)} ${(cy - 3 * s).toFixed(1)} `
    + `C ${(cx + 70 * s).toFixed(1)} ${(cy - 2 * s).toFixed(1)}, ${(cx + 74 * s).toFixed(1)} ${(cy + 6 * s).toFixed(1)}, ${(cx + 62 * s).toFixed(1)} ${(cy + 7 * s).toFixed(1)} Z`;
  const under = `M ${(cx - 66 * s).toFixed(1)} ${(cy + 7 * s).toFixed(1)} Q ${cx.toFixed(1)} ${(cy + 12 * s).toFixed(1)} ${(cx + 60 * s).toFixed(1)} ${(cy + 7 * s).toFixed(1)} Q ${cx.toFixed(1)} ${(cy + 2 * s).toFixed(1)} ${(cx - 66 * s).toFixed(1)} ${(cy + 7 * s).toFixed(1)} Z`;
  return `<path d="${d}" fill="${rimColor}" opacity="${op.toFixed(2)}"/><path d="${under}" fill="#0a1628" opacity="${(op * 0.25).toFixed(2)}"/>`;
}

function waveBanner(hour = new Date().getHours()) {
  const p = solarProfile(hour);
  const key = `dunes-h${p.h}`;
  if (LAND_CACHE[key]) return LAND_CACHE[key];
  const r = rng(0x501a200 + p.h);
  const W = 480, H = 100;
  const makeWave = (color, base, a1, a2, ph1, ph2, highlight = false) => {
    const segs = 48;
    let d = `M0 ${H}`, crest = "";
    for (let i = 0; i <= segs; i++) {
      const t = i / segs, x = (t * W).toFixed(1), th = t * Math.PI * 2;
      const y = (base - a1 * Math.sin(th + ph1) - a2 * Math.sin(2 * th + ph2)).toFixed(1);
      d += ` L${x} ${y}`;
      crest += `${i === 0 ? "M" : "L"}${x} ${y}`;
    }
    const line = highlight ? `<path d="${crest}" fill="none" stroke="#f3e8ff" stroke-opacity=".2" stroke-width="1.3"/>` : "";
    return svgUrl(`<path d="${d} L${W} ${H} Z" fill="${color}"/>${line}`, W, H);
  };

  const skyBg = `linear-gradient(180deg, ${p.sky.join(", ")})`;
  const orbShadow = p.isDay
    ? `0 0 26px 10px ${p.orb}aa, 0 0 58px 20px #e9d5ff55`
    : `0 0 18px 6px ${p.orb}88, 0 0 42px 14px #a78bfa33`;
  let html = `<div class="bw-scene" style="background:${skyBg}">`;

  if (p.stars > 0.03) {
    let stars = "";
    for (let i = 0; i < 40; i++) stars += `<circle cx="${(r() * 480).toFixed(1)}" cy="${(r() * 74).toFixed(1)}" r="${(0.5 + r() * 1.1).toFixed(2)}" fill="#fff" opacity="${((0.35 + r() * 0.65) * p.stars).toFixed(2)}"/>`;
    html += `<div class="bw-track bw-sky-track bw-stars" style="background-image:${svgUrl(stars, 480, 100)}"></div>`;
  }
  if (p.aurora > 0.02) {
    const au = `<path d="M0 44 Q120 12 240 44 T480 44 L480 76 Q360 44 240 76 T0 76 Z" fill="#a78bfa" fill-opacity="${(p.aurora * 0.85).toFixed(2)}"/><path d="M0 28 Q120 56 240 28 T480 28 L480 54 Q360 78 240 54 T0 54 Z" fill="#818cf8" fill-opacity="${(p.aurora * 0.65).toFixed(2)}"/>`;
    html += `<div class="bw-track bw-aurora" style="background-image:${svgUrl(au, 480, 100)}"></div>`;
  }

  // Soleil / Lune positionné sur la trajectoire réelle de l'heure
  html += `<div class="bw-orb" style="left:${p.sx}%;top:${p.sy}%;background:${p.orb};box-shadow:${orbShadow}"></div>`;

  // Nuages multi-volumes en 2 profondeurs aux reflets lavande/coucher de soleil
  const rim = p.h >= 16 && p.h <= 19 ? "#ffe2d6" : (p.isDay ? "#f7efff" : "#c7bdf0");
  const farClouds = sculptedCloudCluster(150, 26, 1.05, rim, p.cloud * 0.58)
    + sculptedCloudCluster(430, 32, 0.92, rim, p.cloud * 0.50)
    + sculptedCloudCluster(730, 22, 1.15, rim, p.cloud * 0.55);
  const nearClouds = sculptedCloudCluster(210, 34, 1.12, rim, p.cloud)
    + sculptedCloudCluster(560, 28, 1.24, rim, p.cloud * 0.92);
  html += `<div class="bw-track bw-sky-track" style="background-image:${svgUrl(farClouds, 960, 100)}"></div>`
    + `<div class="bw-track bw-cloud-near" style="background-image:${svgUrl(nearClouds, 760, 100)}"></div>`;

  const presets = [
    { h: 78, a1: 23, a2: 8, cls: "bw-w0", ph1: 0.4, ph2: 1.1 },
    { h: 60, a1: 21, a2: 9, cls: "bw-w1", ph1: 2.1, ph2: 0.3 },
    { h: 44, a1: 19, a2: 7, cls: "bw-w2", ph1: 4.0, ph2: 2.5 },
    { h: 28, a1: 16, a2: 6, cls: "bw-w3", ph1: 1.3, ph2: 4.2 },
  ];
  p.layers.forEach((color, idx) => {
    const pr = presets[idx];
    html += `<div class="bw-track ${pr.cls}" style="height:${pr.h}%;background-image:${makeWave(color, 44, pr.a1, pr.a2, pr.ph1, pr.ph2, idx >= 2)}"></div>`;
  });
  html += `</div>`;
  return (LAND_CACHE[key] = html);
}

function syncAppBanner(force = false) {
  if (window.HoracleTheme && window.HoracleTheme.apply) window.HoracleTheme.apply();
  const host = $("#app-banner");
  if (!host) return;
  const h = new Date().getHours();
  if (!force && S.bannerHour === h && host.firstElementChild) return;
  S.bannerHour = h;
  host.innerHTML = waveBanner(h);
}

function landArt(key) {
  const photo = S.landscapes && S.landscapes[key];
  return photo ? `<img src="${esc(photo)}" alt="" loading="lazy">` : landscape(key);
}
function tileDest(p, up) {
  const url = appUrl(p.id);
  return url && up ? { act: "nav", url } : { act: "goto", tab: sectionOf(p.id) };
}
const destAttrs = (d) => d.act === "nav" ? `data-act="nav" data-url="${esc(d.url)}"` : `data-act="goto" data-tab="${esc(d.tab)}"`;
function landHtml(p, dest) {
  return `<div class="tile-shot land" ${destAttrs(dest)} title="${esc(p.name)}">${landArt(p.id)}</div>`;
}

function projectTile(p) {
  const cs = coreState(p);
  const ui = p.services.find((s) => s.role === "ui") || p.services.find((s) => s.role === "app") || cs.core[0];
  const on = cs.on > 0 || cs.state === "starting";
  const dest = tileDest(p, ["up", "degraded"].includes(cs.state));
  const f = S.facts ? S.facts[p.id] : null;
  const st = ui?.status || {};
  const label = cs.busy ? STATE_LABEL[cs.state] : cs.state === "degraded" && cs.on < cs.core.length ? `partiel ${cs.on}/${cs.core.length}` : STATE_LABEL[cs.state];
  const meta = [label, st.latency_ms != null && on ? `${Math.round(st.latency_ms)} ms` : ""].filter(Boolean).join(" · ");
  const ports = cs.core.map((s) => (s.port ? `:${s.port} ${ROLE_LABEL[s.role]}` : ROLE_LABEL[s.role])).join(" · ");
  const facts = f ? (f.error ? `<div class="tile-desc neg">${esc(f.error)}</div>` : `<div class="tile-facts">${f.facts.slice(0, 3).map((x) =>
    `<div title="${esc(x.sub || "")}"><b>${esc(typeof x.value === "number" ? int(x.value) : x.value)}</b><span>${esc(x.label)}</span></div>`).join("")}</div>`)
    : `<div class="tile-facts"><div><b class="faint">…</b><span>chargement</span></div></div>`;
  const h = ui?.history;
  const actions = [];
  if (ui?.open && ["up", "degraded"].includes(st.state)) actions.push(btn("Ouvrir ↗", { act: "open", url: ui.open }));
  if (on && !cs.busy && ui && ui.control !== "app") actions.push(btn("Redémarrer", { act: "svc", id: ui.id, action: "restart" }));
  return `<article class="tile project ${on ? "" : "off"}">
    ${landHtml(p, dest)}
    <div class="tile-body">
      <div class="tile-head"><span class="tile-project mono">${esc(ports)}</span>
        <button class="switch ${on ? "on" : ""} ${cs.busy ? "pending" : ""}" data-act="project" data-scope="core" data-id="${esc(p.id)}"
          data-action="${on ? "stop" : "start"}" title="${on ? "Éteindre" : "Allumer"} ${esc(p.name)}" aria-label="${on ? "Éteindre" : "Allumer"} ${esc(p.name)}" ${cs.busy ? "disabled" : ""}></button></div>
      <h3 class="tile-name" ${destAttrs(dest)}>${esc(p.name)}</h3>
      <div class="tile-sub"><span class="tile-status"><i class="dot ${cs.state}"></i>${esc(meta)}</span>${driftBadge(p)}</div>
      ${facts}
      <div class="tile-foot">
        ${h ? `<div class="strip" title="disponibilité 24 h : ${h.uptime != null ? pct(h.uptime) : "—"}">${h.strip.map((x) => `<i class="${x || ""}"></i>`).join("")}</div>` : ""}
        <div class="tile-actions">${actions.join("")}</div>
      </div>
    </div>
  </article>`;
}

function bgRow(p, s) {
  const st = s.status || { state: "down", detail: "" };
  const state = st.state;
  const busy = state === "starting" || state === "stopping";
  const on = isOn(s);
  const label = STATE_LABEL[state] || state;
  const detail = [label, st.detail && s.kind === "job" && st.detail !== label ? st.detail : "", st.pid ? `PID ${st.pid}` : ""].filter(Boolean).join(" · ");
  const h = s.history;
  const acts = [];
  if (s.open && (state === "up" || state === "degraded")) acts.push(btn("Ouvrir ↗", { act: "open", url: s.open }));
  if (s.kind === "job" && on && !busy) acts.push(btn("Lancer", { act: "svc", id: s.id, action: "start" }));
  if (s.control !== "app") acts.push(btn("Logs", { act: "log", id: s.id }));
  return `<tr class="${on ? "" : "off"}">
    <td><div class="bg-name"><i class="dot ${state}"></i>${esc(s.name)}</div>${DESCR[s.id] ? `<div class="meta">${esc(DESCR[s.id])}</div>` : ""}</td>
    <td class="nowrap"><a data-act="goto" data-tab="${esc(sectionOf(p.id))}">${esc(p.name)}</a><div class="meta">${esc(ROLE_LABEL[s.role] || s.role)} · ${s.port ? ":" + s.port : s.kind === "job" ? "launchd" : "process"}</div></td>
    <td class="muted">${esc(detail)}</td>
    <td>${h ? `<div class="strip" title="disponibilité 24 h : ${h.uptime != null ? pct(h.uptime) : "—"}">${h.strip.map((x) => `<i class="${x || ""}"></i>`).join("")}</div>` : ""}</td>
    <td class="r nowrap"><div class="bg-acts">${acts.join("")}
      <button class="switch ${on ? "on" : ""} ${busy ? "pending" : ""}" data-act="svc" data-id="${esc(s.id)}" data-action="${on ? "stop" : "start"}"
        title="${on ? (s.kind === "job" ? "Désactiver" : "Éteindre") : (s.kind === "job" ? "Activer" : "Allumer")}" aria-label="${on ? "Éteindre" : "Allumer"} ${esc(s.name)}" ${busy ? "disabled" : ""}></button></div></td>
  </tr>`;
}

function paintTiles() {
  const el = $("[data-tiles]");
  if (!el || !S.eco) return;
  const main = [], side = [];
  const activeProjects = S.eco.projects.filter((p) => p.services.some((s) => s.enabled !== false));
  for (const p of activeProjects) {
    main.push(projectTile(p));
    for (const s of p.services) {
      if (s.role === "tool" || s.role === "job" || (s.role === "dev" && isOn(s))) side.push(bgRow(p, s));
    }
  }
  setHtml(el, `<div class="tiles projects">${main.join("")}</div>
    <div class="bg-card">${card("Tâches de fond", `<div class="table-wrap"><table class="bg-table"><tbody>${side.join("")}</tbody></table></div>`,
      { tag: "outils, tâches planifiées, serveurs de dev en marche" })}</div>`);
  const box = $("#ov-servers");
  if (box) {
    const bad = activeProjects.filter((p) => ["down", "degraded"].includes(coreState(p).state));
    const sum = $("#ov-servers-sum");
    if (sum) setHtml(sum, bad.length
      ? `<b class="neg">${int(bad.length)} projet${bad.length > 1 ? "s" : ""} à regarder</b> : ${bad.map((p) => esc(p.name)).join(" · ")}`
      : `${int(activeProjects.length)} projets en ligne · tâches de fond`);
    if (bad.length) box.dataset.foldForce = "open"; else delete box.dataset.foldForce;
    applyFolds(box.parentElement);
  }
  const c = S.eco.counts || {};
  const total = Object.values(c).reduce((a, b) => a + b, 0);
  const st = $("#os-stats");
  if (st) setHtml(st, `<div class="os-stat"><b>${(c.up || 0) + (c.idle || 0)}/${total}</b><span>en ligne</span></div>
    <div class="os-stat"><b class="${c.down ? "neg" : ""}">${c.down || 0}</b><span>arrêtés</span></div>
    <div class="os-stat"><b class="${c.degraded ? "warn" : ""}">${c.degraded || 0}</b><span>dégradés</span></div>
    ${S.backups ? `<div class="os-stat" data-act="goto" data-tab="journal" style="cursor:pointer" title="sauvegardes des bases">
      <b class="${S.backups.ok ? "" : "warn"}">${S.backups.days[0] ? esc(ago(S.backups.days[0].at)) : "jamais"}</b><span>sauvegarde</span></div>` : ""}`);
}

function osClock() {
  const t = $("#os-time");
  if (!t) return;
  const d = new Date();
  t.textContent = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  $("#os-date").textContent = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

VIEWS.overview = async (el, opts = {}) => {
  el.innerHTML = `<div class="os-bar"><div><div class="os-time" id="os-time"></div><div class="os-date" id="os-date"></div></div>
      <div class="os-stats" id="os-stats"></div></div>
    ${stSlot()}
    <section id="ov-today" class="ov-today"><div class="skeleton">Lecture de la journée…</div></section>
    <section id="ov-agenda" class="ov-agenda"><div class="skeleton">Lecture de l'agenda…</div></section>
    <section id="ov-digest" class="ov-digest" data-fold="digest" data-fold-default="closed"><div class="skeleton">Lecture du Macro Digest…</div></section>
    <section id="ov-servers" data-fold="servers" data-fold-default="closed">
      <div class="block-head"><h3>Serveurs</h3><span class="muted" id="ov-servers-sum">projets de l'écosystème et tâches de fond</span><span class="refresh-state" id="ov-refresh"></span></div>
      <div data-tiles></div></section>`;
  osClock();
  paintStatus();
  S.timers.push(setInterval(osClock, 1000));
  loadToday(el);
  loadAgendaDash(el);
  S.timers.push(setInterval(() => { if (!document.hidden) loadToday(el); }, 60000));
  paintTiles();
  const loadFacts = async () => {
    try { S.facts = await api("/api/facts"); paintTiles(); } catch { /* tuiles sans chiffres */ }
  };
  if (!S.landscapes) api("/api/landscapes").then((x) => { S.landscapes = x; paintTiles(); }).catch(() => { S.landscapes = {}; });
  api("/api/backups").then((x) => { S.backups = x; paintTiles(); }).catch(() => {});
  loadFacts();
  S.timers.push(setInterval(loadFacts, 60000));
  // Actualisation commune : créneaux, dernier passage, prochain
  const loadRefresh = async () => {
    const host = $("#ov-refresh", el);
    if (!host) return;
    try {
      const r = await api("/api/refresh");
      const last = (r.runs || []).find((e) => e.target === "refresh");
      setHtml(host, `<span>actualisation commune ${r.hours.map((h) => `${String(h).padStart(2, "0")}:00`).join(" · ")}</span>
        <span class="muted">${r.running ? "en cours…" : last ? `dernière ${ago(last.ts)} (${esc(last.detail.split(" · ").slice(-1)[0])})` : "jamais lancée"} · prochaine ${esc((r.next || "—").slice(11))}${r.launchd.loaded ? "" : " · agent launchd absent"}</span>
        ${btn(r.running ? "En cours…" : "Tout actualiser", { act: "refresh-all" }, "btn btn-sm")}`);
    } catch { /* orchestrateur seul : rien à afficher */ }
  };
  loadRefresh();
  S.timers.push(setInterval(() => { if (!document.hidden) loadRefresh(); }, 30000));
  // Digest : repeint dès qu'il est régénéré (actualisation de 07:00, 12:00, 20:00 ou bouton)
  let dgStamp = null;
  const loadDigest = async (refresh = false) => {
    const host = $("#ov-digest", el);
    if (!host) return;
    try {
      const d = await api(`/api/digest${refresh ? "?refresh=1" : S.digestDay ? `?day=${S.digestDay}` : ""}`);
      if (d.generated_at === dgStamp && !refresh) return;
      dgStamp = d.generated_at;
      S.digestDays = await api("/api/digest/days").catch(() => S.digestDays || []);
      setHtml(host, digestHtml(d, S.digestDays));
      const sel = $("#digest-day", host);
      if (sel) sel.onchange = (e) => { S.digestDay = e.target.value === S.digestDays[0] ? null : e.target.value; dgStamp = null; loadDigest(); };
    } catch (e) { setHtml(host, `<div class="note note-bad">Digest indisponible : ${esc(e.message)}</div>`); }
  };
  await loadDigest(!!opts.refresh);
  S.timers.push(setInterval(() => { if (!document.hidden && !S.digestDay) loadDigest(); }, 60000));
};

function eventsTable(evs) {
  return table(["Quand", "Cible", "Action", "Résultat", "Détail"], evs.map((e) => `<tr>
    <td class="nowrap">${ago(e.ts)}</td><td class="nowrap mono">${esc(e.target)}</td><td>${esc(e.action)}</td>
    <td>${e.ok ? '<span class="badge ink">ok</span>' : '<span class="badge neg">échec</span>'}</td><td class="muted">${esc(e.detail)}</td></tr>`),
  "Aucune action encore.");
}

function paperList(papers, { showImpact = true } = {}) {
  if (!papers || !papers.length) return `<div class="empty">Rien sur la fenêtre.</div>`;
  return `<ul class="list">${papers.map((p) => `<li>
    ${link(p.url, esc(p.title))} ${p.pdf ? link(p.pdf, '<span class="badge ink">pdf</span>') : ""}
    <div class="meta">${esc(p.source)} · ${esc(p.zone || "")} · ${ago(p.published)} ${showImpact && p.impact != null ? `· impact ${num(p.impact, 0)}` : ""} ${sentBadge(p.sentiment)} <span class="mono faint">${esc(p.ref || "")}</span></div>
  </li>`).join("")}</ul>`;
}

function arxivList(papers) {
  if (!papers || !papers.length) return `<div class="empty">Aucun papier.</div>`;
  return `<ul class="list">${papers.map((p) => `<li>${link(p.url, esc(p.title))} ${link(p.pdf, '<span class="badge ink">pdf</span>')}
    <div class="meta">${esc(p.authors)} · ${esc(p.published)} · <span class="mono">${esc(p.category || "")}</span> ${(p.tags || []).slice(0, 4).map((t) => `<span class="badge">${esc(t)}</span>`).join(" ")}</div></li>`).join("")}</ul>`;
}

// ── Macro Digest du Dashboard : quatre blocs homogènes (même largeur, même hauteur), 100 % macro & analyse ──
const dgCard = (title, body, { meta = "", footLeft = "", footHref = "", footLabel = "" } = {}) => `
  <section class="dg-card">
    <div class="dg-card-head"><h4>${esc(title)}</h4><div class="dg-card-meta">${meta}</div></div>
    <div class="dg-card-body">${body}</div>
    ${footLeft || footHref ? `<div class="dg-card-foot"><span>${footLeft}</span>${footHref ? `<a href="${esc(footHref)}">${esc(footLabel || "Détails →")}</a>` : ""}</div>` : ""}
  </section>`;

const dgBias = (b) => {
  if (!b || !b.ok) return dgCard("Zones & biais macro", failed(b || {}, "Horacle Hub"), { footHref: "#macro/desk", footLabel: "Desk →" });
  const zones = (b.zones || []).slice(0, 3), pairs = (b.pairs || []).slice(0, 3);
  const maxZ = Math.max(1, ...zones.map((z) => Math.abs(z.expected_return_21j || 0)));
  const maxP = Math.max(1, ...pairs.map((p) => Math.abs(p.spread_21j_pb || 0)));
  const zone = (z) => {
    const v = z.expected_return_21j || 0, cls = v > 0 ? "bull" : v < 0 ? "bear" : "";
    return `<a class="bz ${cls}" data-act="goto" data-tab="macro/desk" title="voir le desk macro">
      <div class="bz-top"><b>${esc(z.zone)}</b><span>${esc(z.name || "")}</span><em>#${int(z.rang)}</em></div>
      <div class="bz-bias">${esc(z.bias || "")}</div>
      <div class="bz-val"><b>${signed(v, 1)}</b><span>pb · 21 j</span></div>
      <div class="bz-bar"><i style="width:${(Math.abs(v) / maxZ) * 100}%"></i></div>
      <div class="bz-pct"><span>infl. <b>${num(z.inflation_pct, 0)}</b></span><span>croiss. <b>${num(z.growth_pct, 0)}</b></span><span>emploi <b>${num(z.employment_pct, 0)}</b></span></div>
    </a>`;
  };
  const pair = (p) => {
    const v = p.spread_21j_pb || 0, long = v >= 0;
    const st = Math.abs(p.strategic_pb || 0), ta = Math.abs(p.tactical_pb || 0), tot = st + ta || 1;
    return `<div class="bp">
      <div class="bp-name"><b>${esc(p.base)}/${esc(p.quote)}</b><span class="bp-dir ${long ? "pos" : "neg"}">${long ? "ACHAT" : "VENTE"}</span>${p.accord ? '<span class="badge ink" title="stratégique et tactique dans le même sens">accord</span>' : ""}</div>
      <div class="bp-val ${long ? "pos" : "neg"}">${signed(v, 1)} <span>pb · 21 j</span></div>
      <div class="bp-bar" title="stratégique ${num(p.strategic_pb, 1)} pb · tactique ${num(p.tactical_pb, 1)} pb"><i class="st" style="width:${(st / tot) * (Math.abs(v) / maxP) * 100}%"></i><i class="ta" style="width:${(ta / tot) * (Math.abs(v) / maxP) * 100}%"></i></div>
      <div class="bp-meta"><span>strat. <b>${signed(p.strategic_pb, 1)}</b></span><span>tact. <b>${signed(p.tactical_pb, 1)}</b></span><span>conv. <b>${num(p.conviction, 2)}</b></span><span>score <b>${num(p.score_10, 1)}/10</b></span></div>
    </div>`;
  };
  return dgCard("Zones & biais macro",
    `<div class="bz-grid">${zones.map(zone).join("")}</div>
     <div class="dg-sub">Paires · écart de rendement attendu</div>
     <div class="bp-list">${pairs.map(pair).join("")}</div>`,
    {
      meta: `<span>au ${esc(b.as_of || "—")}</span>`,
      footLeft: "Modèle Zones monétaires (Hub)",
      footHref: "#macro/desk",
      footLabel: "Desk macro →",
    });
};

const dgAnalysis = (a) => {
  if (!a || !a.ok) return dgCard("Analyses & thèses macro", failed(a || {}, "Doctrine macro"), { footHref: "#macro/theses", footLabel: "Thèses →" });
  const n = a.note;
  const noteHtml = n
    ? `<div class="dg-daily">
        <div class="dg-daily-head"><span>Daily · ${esc(n.day || "—")}</span>${anDec(n.decision)}${n.grade != null ? `<span class="muted">${int(n.grade)}/100</span>` : ""}</div>
        ${n.regime ? `<div class="dg-regime" title="${esc(n.regime)}">${esc(n.regime)}</div>` : ""}
        ${n.verdict ? `<div class="dg-verdict" title="${esc(n.verdict)}">${esc(n.verdict)}</div>` : ""}
      </div>`
    : `<div class="empty">Aucun daily macro enregistré.</div>`;

  const act = (a.active || []).slice(0, 3);
  const mts = (a.macro_theses || []).slice(0, 2);
  const thesesRows = [
    ...act.map((x) => `<li class="dg-an-it">
      <a href="#macro/analyses/${int(x.id)}"><b>${esc(pairTxt(x.instrument))}</b> ${anDec(x.decision)} ${anDir(x.direction)}</a>
      <span class="nowrap ${sign(x.move_pct)}">${x.move_pct == null ? esc(x.day || "") : `${signed(x.move_pct, 2)} %`}</span>
    </li>`),
    ...mts.map((t) => {
      const meas = t.measure_now != null ? `${num(t.measure_now, 1)}${t.measure_unit || ""}${t.measure_target != null ? ` → ${num(t.measure_target, 1)}${t.measure_unit || ""}` : ""}` : "";
      return `<li class="dg-an-it">
        <a href="#macro/theses/${encodeURIComponent(t.subject)}" title="${esc(t.question || t.subject)}"><b>${esc(t.subject)}</b>${meas ? ` <span class="muted">${esc(meas)}</span>` : ""}</a>
        <span class="nowrap ${t.horizon_passed ? "warn" : "muted"}">${esc(t.horizon_date || "—")}</span>
      </li>`;
    }),
  ];
  const thesesHtml = `<div class="dg-sub">Thèses actives &amp; macro ouvertes</div>
    ${thesesRows.length ? `<ul class="dg-an-list">${thesesRows.join("")}</ul>` : `<div class="muted" style="font-size:12px">Aucune thèse instrument active.</div>`}`;

  const watch = (a.watch || []).slice(0, 3);
  const watchHtml = watch.length
    ? `<div class="dg-sub">Points de suivi prioritaires (${int(a.n_watch || watch.length)})</div>
       <ul class="dg-an-list">${watch.map((w) => `<li class="dg-an-it">
         <span class="dg-watch-txt" title="${esc(w.text)}"><b>${esc(w.instrument ? pairTxt(w.instrument) : w.subject || "Macro")}</b> · ${esc(w.text)}</span>
         <span class="nowrap ${w.due && a.today && w.due <= a.today ? "warn" : "muted"}">${esc(w.due || "—")}</span>
       </li>`).join("")}</ul>`
    : "";

  const metaTxt = n ? (a.late_days > 0 ? `<span class="warn">retard ${int(a.late_days)} j</span>` : `<span>${esc(n.day)}</span>`) : "";
  return dgCard("Analyses & thèses macro", `${noteHtml}${thesesHtml}${watchHtml}`, {
    meta: metaTxt,
    footLeft: `${int(act.length)} active(s) · ${int(mts.length)} thèse(s) macro${a.n_due ? ` · ${int(a.n_due)} suivi(s) échu(s)` : ""}`,
    footHref: "#macro/theses",
    footLabel: "Daily & thèses →",
  });
};

const dgNews = (n) => {
  if (!n || !n.ok) return dgCard("Publications clés · macro", failed(n || {}, "Research Platform"), { footHref: "#macro/theses", footLabel: "Thèses →" });
  const papers = (n.papers || []).slice(0, 5);
  const body = papers.length
    ? `<ol class="news dg-news">${papers.map((p) => `<li>
        <span class="news-t">${esc(ago(p.published))}${p.impact != null ? `<div class="faint">imp. ${num(p.impact, 0)}</div>` : ""}</span>
        <div class="news-b">${link(p.url, esc(p.title))}
          <div class="meta">${esc(p.source || "")}${p.zone ? ` · <b>${esc(p.zone)}</b>` : ""} ${sentBadge(p.sentiment)}</div>
        </div>
      </li>`).join("")}</ol>`
    : `<div class="empty">Aucune publication sur la fenêtre.</div>`;
  return dgCard("Publications clés · macro", body, {
    meta: `<span>${n.mode === "impact" ? "top impact · 24 h" : "dernières 48 h"}</span>`,
    footLeft: `${int(papers.length)} publication(s) sélectionnée(s)`,
    footHref: "#macro/theses",
    footLabel: "Ce matin →",
  });
};

const dgCalendar = (c) => {
  if (!c || !c.ok) return dgCard("Agenda macro · fort impact", failed(c || {}, "Calendrier économique"), { footHref: "http://127.0.0.1:8000/#/calendrier", footLabel: "Calendrier du Hub →" });
  const now = Date.now() / 1000;
  const evs = (c.events || []).slice(0, 6);
  const when = (e) => {
    const h = e.ts ? (e.ts - now) / 3600 : e.in_hours;
    const dt = e.ts ? `${new Date(e.ts * 1000).toLocaleDateString("fr-FR", { weekday: "short" })} ${lvTime(e.ts)}` : "";
    return `<b>${esc(lvIn(h))}</b>${dt ? `<div class="meta">${esc(dt)}</div>` : ""}`;
  };
  const valCell = (e) => {
    const u = `${e.scale || ""}${e.unit || ""}`;
    if (e.released) return `<b>${lvVal(e.actual, u)}</b> ${lvSurp(e.surprise, u)}`;
    const parts = [];
    if (e.forecast != null) parts.push(`cons. <b>${lvVal(e.forecast, u)}</b>`);
    if (e.previous != null) parts.push(`préc. ${lvVal(e.previous, u)}`);
    return parts.join(" · ") || `<span class="faint">—</span>`;
  };
  const body = evs.length
    ? `<table class="td-tbl dg-cal-tbl"><thead><tr><th>Quand</th><th>Zone</th><th>Événement</th><th class="r">Attendu / Publié</th></tr></thead>
        <tbody>${evs.map((e) => `<tr>
          <td class="nowrap">${when(e)}</td>
          <td><span class="badge">${esc(e.ccy || "—")}</span></td>
          <td class="dg-cal-title" title="${esc(e.title || "")}"><b>${esc(e.title || "—")}</b></td>
          <td class="r nowrap muted">${valCell(e)}</td>
        </tr>`).join("")}</tbody></table>`
    : `<div class="empty">Aucun événement à fort impact à venir.</div>`;
  return dgCard("Agenda macro · fort impact", body, {
    meta: `<span>${int(c.n_upcoming ?? evs.length)} à venir</span>`,
    footLeft: "Catalyseurs TradingView (impact fort)",
    footHref: "http://127.0.0.1:8000/#/calendrier",
    footLabel: "Calendrier →",
  });
};

// Une ligne lisible repliée : biais principal, décision daily, publications et catalyseurs (sans backtests/stratégies)
function digestSummary(d) {
  const p = d.bias?.pairs?.[0], dec = d.analysis?.note?.decision, parts = [];
  if (p) parts.push(`<b>${esc(p.base)}/${esc(p.quote)} ${(p.spread_21j_pb || 0) >= 0 ? "achat" : "vente"} ${signed(p.spread_21j_pb, 1)} pb</b>`);
  if (dec) parts.push(`daily ${esc(dec.replace(/_/g, " ").toLowerCase())}`);
  if (d.news?.papers?.length) parts.push(`${int(d.news.papers.length)} publications`);
  if (d.calendar?.events?.length) parts.push(`${int(d.calendar.n_upcoming ?? d.calendar.events.length)} catalyseurs`);
  return parts.length ? `${parts.join(" · ")} · ` : "";
}

function digestHtml(d, days) {
  const opts = days.map((x) => `<option value="${esc(x)}" ${x === d.day ? "selected" : ""}>${esc(new Date(x).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }))}</option>`).join("");
  const head = `<div class="block-head"><h3>Macro Digest du ${esc(new Date(d.day).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }))}</h3>
      <span class="muted">${digestSummary(d)}généré ${ago(d.generated_at)}</span>
      <div class="card-actions" style="margin-left:auto"><select class="input" id="digest-day">${opts}</select>${btn("Régénérer", { act: "digest-refresh" }, "btn btn-sm")}</div></div>`;
  if (d.version !== 3) return `${head}<div class="note">Ce digest date d'avant la nouvelle mise en forme Macro Digest : « Régénérer » reconstruit celui du jour.</div>`;
  return `${head}<div class="dg-grid">
    ${dgBias(d.bias)}
    ${dgAnalysis(d.analysis)}
    ${dgNews(d.news)}
    ${dgCalendar(d.calendar)}
  </div>`;
}

function stratPick(r, rank) {
  const m = r.metrics;
  const params = Object.entries(r.params || {}).map(([k, v]) => `${k}=${typeof v === "number" ? +v.toFixed(4) : v}`).join(" · ");
  const dsr = m.DSR;
  return `<article class="pick">
    <div class="pick-head"><span class="pick-rank">${rank}</span><span class="faint">${esc(r.kind)} · ${ago(r.at)}</span></div>
    <h3 class="pick-name">${esc(r.strategy)}<span class="faint">@${esc(r.version)}</span></h3>
    <div class="pick-sub">${esc(r.symbol)} <span class="faint">${esc(r.source)}</span> · <span class="mono">${esc(r.window[0])} → ${esc(r.window[1])}</span></div>
    <div class="pick-kpis">
      <div><b class="${sign(m.Sharpe)}">${num(m.Sharpe)}</b><span>Sharpe</span></div>
      <div><b class="${sign(m.CAGR)}">${pct(m.CAGR)}</b><span>CAGR</span></div>
      <div><b>${pct(m["Max drawdown"])}</b><span>Max DD</span></div>
      <div><b class="${dsr != null && dsr >= 0.95 ? "pos" : ""}">${dsr != null ? num(dsr) : "—"}</b><span>DSR</span></div>
    </div>
    ${params ? `<div class="pick-params mono" title="${esc(params)}">${esc(params)}</div>` : ""}
  </article>`;
}

// ── Moteur Edge : alpha decay & OOS vierge (docs/MOTEUR_EDGE.md) ─────────────────────────────────────────────
const EDGE_CLS = { intact: "pos", erosion: "warn", epuise: "neg", sans_avantage: "", insuffisant: "" };
const edgeBadge = (d, labels) => `<span class="badge ${EDGE_CLS[d?.status] ?? ""}">${esc((labels || {})[d?.status] || d?.status || "—")}</span>`;
const edgeSpark = (d) => sparkSvg((d?.spark || []).map((p) => p[1]).filter((v) => v != null), 140, 26);
const tStat = (t) => (t == null ? "—" : `<span class="${t < -1.65 ? "neg" : t > 1.65 ? "pos" : ""}">${num(t, 1)}</span>`);
const edgeWhy = (d) => `<div class="meta">${(d?.why || []).map(esc).join(" · ")}</div>`;

VIEWS.edge = async (el, { refresh = false } = {}) => {
  const gen = S.renderGen;
  el.innerHTML = `<div class="skeleton">Mesure de l'usure de l'alpha sur les trades du banc et les runs Thanos…</div>`;
  const [d, o] = await Promise.all([api(`/api/edge${refresh ? "?refresh=1" : ""}`), api("/api/edge/oos")]);
  if (gen !== S.renderGen) return;
  if (!d.ok) { el.innerHTML = failed(d, "Moteur Edge"); return; }
  const L = d.status_label || {};
  const c = d.counts || {};
  const lab = d.lab || {}, th = d.thanos || {};
  const basketRows = (lab.baskets || []).map((b) => {
    const x = b.decay || {};
    return `<tr><td><b>${esc(b.id)}</b><div class="meta">${esc(b.name || "")}</div></td>
      <td>${edgeBadge(x, L)}${edgeWhy(x)}</td>
      <td class="r">${num(x.sharpe_is, 2)}</td><td class="r">${num(x.sharpe_oos, 2)}</td><td class="r">${num(x.sharpe_12m, 2)}</td>
      <td class="r">${tStat(x.slope_t)}</td><td class="nowrap">${esc(x.break_date || "—")}</td>
      <td style="min-width:140px">${edgeSpark(x)}</td></tr>`;
  });
  const legRows = (lab.legs || []).map((g) => {
    const x = g.decay || {};
    return `<tr><td><b>${esc(g.id)}</b><div class="meta">${esc(g.name || "")}</div></td>
      <td class="nowrap">${esc(g.asset)} · ${esc(g.tf)}<div class="meta">${esc((g.baskets || []).join(", "))}</div></td>
      <td>${edgeBadge(x, L)}${edgeWhy(x)}</td>
      <td class="r">${int(x.n)}</td><td class="r">${num(x.e_is, 3)}</td><td class="r">${num(x.e_oos, 3)}</td><td class="r">${num(x.e_12m, 3)}</td>
      <td class="r">${tStat(x.slope_t)}</td><td class="nowrap">${esc(x.break_date || "—")}${x.end_date ? `<div class="meta">fin projetée ${esc(x.end_date)}</div>` : ""}</td>
      <td style="min-width:140px">${edgeSpark(x)}</td>
      <td class="faint">${esc(g.lab_status || "")}</td></tr>`;
  });
  const thRows = (th.strategies || []).map((t) => {
    const x = t.decay || {};
    return `<tr><td><b>${esc(t.strategy)}</b> <span class="faint">v${esc(t.version)}</span><div class="meta">${esc(t.symbol || "")} · run ${esc(t.run_id || "")}</div></td>
      <td>${edgeBadge(x, L)}${edgeWhy(x)}</td>
      <td class="r">${num(x.sharpe_is, 2)}</td><td class="r">${t.oos_start ? num(x.sharpe_oos, 2) : '<span class="faint">pas d’OOS</span>'}</td>
      <td class="r">${num(x.sharpe_12m, 2)}</td><td class="r">${tStat(x.slope_t)}</td><td class="nowrap">${esc(x.break_date || "—")}</td>
      <td style="min-width:140px">${edgeSpark(x)}</td><td class="r faint">${num(t.ledger_sharpe, 2)}</td></tr>`;
  });

  // Fenêtre OOS vierge : jambes × semaines
  const weeks = o.weeks || [];
  const cell = (cx) => {
    if (!cx) return `<td class="r faint">·</td>`;
    if (cx.status === "done") return `<td class="r ${cx.R_sum > 0 ? "pos" : cx.R_sum < 0 ? "neg" : ""}" title="${int(cx.trades)} trade(s) · ${num(cx.pnl, 0)} $">${cx.contaminated ? "* " : ""}${num(cx.R_sum, 2)} R</td>`;
    if (cx.status === "skipped") return `<td class="r faint" title="${esc(cx.error || "")}">hors MT5</td>`;
    if (cx.status === "failed") return `<td class="r neg" title="${esc(cx.error || "")}">échec</td>`;
    return `<td class="r warn">${esc(cx.status)}</td>`;
  };
  const oosLegRows = (o.legs || []).map((g) => `<tr><td><b>${esc(g.id)}</b><div class="meta">${esc(g.symbol || "")} · ${esc(g.timeframe || "")}${g.enabled ? "" : ` · ${esc(g.note || "désactivée")}`}</div></td>
      ${weeks.map((w) => cell((g.cells || {})[w])).join("")}
      <td class="r"><b>${num(g.R_sum, 2)} R</b><div class="meta">${int(g.n)} trade(s)</div></td>
      <td class="r">${num(g.e, 3)}<div class="meta">IS ${num(g.e_is, 3)}</div></td>
      <td>${g.verdict ? `<span class="badge ${g.verdict.startsWith("conforme") ? "pos" : "neg"}">${esc(g.verdict)}</span><div class="meta">z = ${num(g.z_vs_is, 1)}</div>` : '<span class="faint">≥ 5 trades requis</span>'}</td></tr>`);
  const oosBasketRows = (o.baskets || []).map((b) => `<tr><td><b>${esc(b.id)}</b><div class="meta">${esc((b.legs || []).join(" + "))}</div></td>
      ${b.weekly.map((w) => `<td class="r ${w.R > 0 ? "pos" : w.R < 0 ? "neg" : ""}">${w.complete ? "" : '<span class="faint" title="jambes manquantes">~</span>'}${num(w.R, 2)}</td>`).join("")}
      <td class="r"><b>${num(b.R_sum, 2)} R</b></td></tr>`);
  const nr = o.next_run;
  const oosBody = weeks.length
    ? `${table(["Jambe", ...weeks.map((w) => `>${w.slice(5)}`), ">Cumul OOS vierge", ">E[R] OOS / IS", "Verdict"], oosLegRows)}
       <div class="block-head">Paniers (R pondéré, semaines complètes)</div>
       ${table(["Panier", ...weeks.map((w) => `>${w.slice(5)}`), ">Cumul"], oosBasketRows)}`
    : `<div class="empty">Fenêtre ouverte le <b>${esc(o.start)}</b> : aucune semaine close pour l'instant.
        ${nr ? `Première passe le <b>${esc(nr.at.replace("T", " à "))}</b> (semaine du ${esc(nr.week)}), une jambe à la fois sur le VPS.` : ""}</div>
       ${table(["Jambe", "Expert", "Symbole", "UT", "État"], (o.legs || []).map((g) => `<tr><td><b>${esc(g.id)}</b></td><td class="mono">${esc(g.expert || "—")}</td>
         <td class="mono">${esc(g.symbol || "")}</td><td>${esc(g.timeframe || "")}</td><td>${g.enabled ? '<span class="badge pos">prête</span>' : `<span class="faint">${esc(g.note || "désactivée")}</span>`}</td></tr>`))}`;

  el.innerHTML = `
    ${kpis([
      ["Intact", int(c.intact || 0), "pas d'écart significatif à l'IS", "pos"],
      ["Érosion", int(c.erosion || 0), "un signe d'usure significatif", (c.erosion ? "warn" : "")],
      ["Épuisé", int(c.epuise || 0), "12 mois ≤ 0 et usure confirmée", (c.epuise ? "neg" : "")],
      ["Sans avantage IS", int(c.sans_avantage || 0), "rien à user"],
      ["OOS vierge", esc(o.start || "—"), nr ? `prochaine passe ${esc(nr.at.replace("T", " "))}` : ""],
      ["Dernier trade du banc", esc(lab.last_trade || "—"), esc(lab.source || "")],
    ])}
    <details class="card edge-method"><summary class="card-title">Méthode (docs/MOTEUR_EDGE.md)</summary>
      <ul class="list">
        <li><b>Référence</b> : IS du laboratoire (2022 → 2025) ; OOS du laboratoire = 2026 → dernier trade. Thanos : <span class="mono">oos_start</span> du run, sinon tout l'historique.</li>
        <li><b>Signes d'usure</b>, comptés seulement s'ils sont significatifs (z ou t &lt; −1,65) : OOS sous la moitié de l'IS ; douze derniers mois sous la moitié de l'IS ; pente de l'espérance (trades) ou des rendements quotidiens (paniers, Thanos) ; rupture CUSUM en cours sur le segment surveillé (z ≥ 2,5).</li>
        <li><b>Statut</b> : intact (aucun signe), érosion (au moins un), épuisé (douze mois nuls ou négatifs et un signe significatif), sans avantage (IS ≤ 0). Calibré sur tirages simulés : ≈ 10 % de fausses alertes, ≥ 90 % des avantages disparus signalés.</li>
        <li><b>OOS vierge</b> : ouverte le ${esc(o.start || "")} pour toutes les stratégies. Chaque samedi 06:00, la semaine close est rejouée dans le Strategy Tester MT5 du VPS (ticks réels, réglages gelés, risque fixe ${esc(o.risk_pct)} % par trade sur ${int(o.deposit)} $ : 1 R = ${num((o.deposit || 0) * (o.risk_pct || 0) / 100, 0)} $). Registre en ajout seul ; un réglage modifié marque les semaines suivantes (*) et les sort du cumul.</li>
        <li>Ces mesures sont celles du moteur Edge de l'orchestrateur : elles ne remplacent pas le statut que le laboratoire donne à une ligne (colonne « labo »).</li>
      </ul></details>
    ${card("Paniers actifs", table(["Panier", "Usure", ">Sharpe IS", ">OOS labo", ">12 mois", ">Pente t", "Rupture", "Sharpe glissant 1 an"], basketRows), { tag: "R quotidien pondéré · banc PropFirm" })}
    ${card("Jambes des paniers", table(["Jambe", "Actif · paniers", "Usure", ">Trades", ">E[R] IS", ">OOS labo", ">12 mois", ">Pente t", "Rupture", "Espérance glissante", "labo"], legRows), { tag: esc(lab.source || "") })}
    ${card("Fenêtre OOS vierge", oosBody, { tag: "MT5 Strategy Tester · VPS · data/edge/oos_ledger.jsonl" })}
    ${card("Stratégies Thanos", (th.ok === false ? failed(th, "Thanos") : table(["Stratégie", "Usure", ">Sharpe IS", ">OOS", ">12 mois", ">Pente t", "Rupture", "Sharpe glissant", ">Sharpe ledger"], thRows)),
      { tag: "dernier run enregistré par version · runs/ledger.jsonl" })}
    <div class="note note-info">${esc(o.thanos_note || "")}</div>`;
};

VIEWS.thanos = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("thanos") + `<div id="v-body" class="skeleton">Lecture du dépôt…</div>`;
  paintServices();
  const d = await api(`/api/thanos${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "Thanos"); return; }
  const st = Object.entries(d.hypothesis_status).map(([k, v]) => `${v} ${k}`).join(" · ");
  $("#v-body", el).outerHTML = `
    ${kpis([["Stratégies", int(d.strategies.length), "versionnées dans strategies/"], ["Hypothèses", int(d.n_hypotheses), esc(st)],
      ["Runs au ledger", int(d.n_runs ?? d.runs.length), d.runs[0] ? `dernier ${ago(d.runs[0].at)}` : ""],
      ["Fichiers modifiés", d.dirty == null ? "—" : int(d.dirty), d.git[0] ? `dernier commit ${ago(d.git[0].at)}` : ""]])}
    ${(() => {
      const b = d.best || {};
      const same = (b.overall || []).map((r) => r.run_id).join() === (b.latest || []).map((r) => r.run_id).join();
      const picks = (lst) => `<div class="picks">${lst.map((r, i) => stratPick(r, i + 1)).join("")}</div>`;
      const note = `<div class="note">Sharpe d'un backtest sur tout l'échantillon, lu tel quel dans le ledger (meilleur run par stratégie × actif). Ce n'est pas un hors-échantillon : un DSR sous 0,95 veut dire que le Sharpe ne résiste pas au nombre d'essais.</div>`;
      if (!b.overall || !b.overall.length) return "";
      return card(same ? `Les plus rentables · dernier lot du ${esc(b.latest_day)} = meilleurs du ledger` : "Les plus rentables du ledger", picks(b.overall), { tag: `${int(b.n)} runs` }) +
        (same ? "" : card(`Dernier lot testé · ${esc(b.latest_day)}`, picks(b.latest), { tag: `${int(b.latest_n)} runs ce jour-là` })) + note;
    })()}
    <div class="grid-2">
      ${card("Stratégies", table(["Stratégie", "Versions", "Dernière note"], d.strategies.map((s) => `<tr>
        <td class="nowrap">${esc(s.name)}</td><td class="nowrap mono">${s.versions.map(esc).join(", ")}</td>
        <td class="muted">${s.changed ? `<span class="mono">${esc(s.changed)}</span> ` : ""}${esc(s.note)}</td></tr>`)), { tag: "strategies/" })}
      ${card("Hypothèses", table(["ID", "Titre", "Statut", "Màj"], d.hypotheses.map((h) => `<tr>
        <td class="mono nowrap">${esc(h.id)}</td><td>${esc(h.title)}${h.conclusion ? `<div class="muted">${esc(h.conclusion)}</div>` : ""}</td>
        <td><span class="badge ${h.status === "promoted" ? "pos" : h.status === "rejected" ? "neg" : ""}">${esc(h.status)}</span></td>
        <td class="nowrap muted">${ago(h.updated)}</td></tr>`)), { tag: "knowledge/hypotheses" })}
    </div>
    ${card("Runs (ledger)", table(["Quand", "Type", "Stratégie", "Actif", "Fenêtre", ">Sharpe", ">CAGR", ">Max DD", ">Essais"], d.runs.map((r) => `<tr>
      <td class="nowrap">${ago(r.at)}</td><td class="muted">${esc(r.kind)}</td><td class="nowrap">${esc(r.strategy)}@${esc(r.version)}</td>
      <td class="nowrap">${esc(r.symbol)} <span class="faint">${esc(r.source)}</span></td><td class="nowrap mono">${esc(r.window[0])} → ${esc(r.window[1])}</td>
      <td class="r ${sign(r.metrics.Sharpe)}">${num(r.metrics.Sharpe)}</td><td class="r ${sign(r.metrics.CAGR)}">${pct(r.metrics.CAGR)}</td>
      <td class="r">${pct(r.metrics["Max drawdown"])}</td><td class="r">${int(r.n_trials)}</td></tr>`)),
      { tag: "chiffres lus tels quels dans runs/ledger.jsonl" })}
    <div class="grid-2">
      ${card("Leçons récentes", d.lessons.length ? `<ul class="list">${d.lessons.map((l) => `<li>${esc(l.title)}<div class="meta">${esc(l.date)}</div></li>`).join("")}</ul>` : '<div class="empty">—</div>', { tag: "knowledge/lessons.md" })}
      ${card("Commits", `<ul class="list">${d.git.map((c) => `<li><span class="mono">${esc(c.hash)}</span> ${esc(c.subject)}<div class="meta">${ago(c.at)}</div></li>`).join("")}</ul>`)}
    </div>`;
};

function sparkSvg(v, w = 220, h = 36) {
  if (!Array.isArray(v) || v.length < 2) return "";
  const lo = Math.min(...v), hi = Math.max(...v), k = hi - lo || 1;
  const pts = v.map((y, i) => `${((i / (v.length - 1)) * w).toFixed(1)},${(h - ((y - lo) / k) * h).toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" width="100%" height="${h}"><polyline fill="none" stroke="${v[v.length - 1] >= v[0] ? "var(--ho-pos)" : "var(--ho-neg)"}" stroke-width="1.2" points="${pts}"/></svg>`;
}

const money = (v, cur = "$") => (v == null ? "—" : `${num(v, 0)} ${cur}`);

function basketCard(b) {
  const o3 = b.oos["3 mois"] || {}, o6 = b.oos["6 mois"] || {}, s = b.setting || {};
  const years = Object.entries(b.sharpe_years || {}).map(([y, v]) => `<span class="${sign(v)}">${esc(y)} ${num(v)}</span>`).join(" · ");
  const row = (label, x) => `<tr><td>${label}</td><td class="r ${sign(x.net)}">${money(x.net)}</td><td class="r ${sign(x.net_med)}">${money(x.net_med)}</td><td class="r">${pct(x.p_pos, 0)}</td><td class="r">${pct(x.p_funded, 0)}</td><td class="r faint">${int(x.n)}</td></tr>`;
  return card(b.name, `
    <div class="pick-sub">${(b.legs || []).map((l) => `<span class="mono">${esc(l)}</span>${b.weights && b.weights[l] != null && b.weights[l] !== 1 ? ` ×${num(b.weights[l])}` : ""}`).join(" · ")}</div>
    <div class="pick-kpis six">
      <div><b class="${sign(b.sharpe_is)}">${num(b.sharpe_is)}</b><span>Sharpe IS</span></div>
      <div><b class="${sign(b.sharpe_oos)}">${num(b.sharpe_oos)}</b><span>Sharpe OOS</span></div>
      <div><b>${num(b.r_is, 1)}</b><span>R/an IS</span></div>
      <div><b>${num(b.r_oos, 1)}</b><span>R/an OOS</span></div>
      <div><b>${num(b.dd_r, 1)}</b><span>Creux max R</span></div>
      <div><b>${num(b.trades_month, 1)}</b><span>Trades/mois</span></div>
    </div>
    ${sparkSvg(b.spark)}
    <table class="tbl"><thead><tr><th></th><th class="r">Net moyen</th><th class="r">Net médian</th><th class="r">P(net &gt; 0)</th><th class="r">P(financé)</th><th class="r">n</th></tr></thead><tbody>
      <tr><td>IS · 1 an</td><td class="r ${sign(b.is.net)}">${money(b.is.net)}</td><td class="r ${sign(b.is.net_med)}">${money(b.is.net_med)}</td><td class="r">${pct(b.is.p_pos, 0)}</td><td class="r">${pct(b.is.p_funded, 0)}</td><td class="r faint">—</td></tr>
      ${row("OOS · 3 mois", o3)}${row("OOS · 6 mois", o6)}
    </tbody></table>
    <div class="muted">Réglage IS : éval ${pct(s["risque éval"], 2)} · financé ${pct(s["risque financé"], 2)} · frais ${money(b.fees)} · cassé 1 an IS ${pct(b.is.broken, 0)} · ${int(b.oos.starts)} départs OOS</div>
    ${years ? `<div class="muted">Sharpe par année : ${years}</div>` : ""}
    ${b.note ? `<div class="muted">${esc(b.note)}</div>` : ""}`, { tag: esc(b.created || ""), cls: "basket" });
}

function purchaseHtml(p) {
  if (!p) return "";
  const pickRow = (c) => `<tr><td class="mono nowrap">${esc(c.plan)}</td><td>${esc(c["marché"])}</td><td>${esc(c.panier)}</td><td class="nowrap">${esc(c["réglage"])}</td>
    <td class="r">${money(c["coût €"], "€")}</td><td class="r ${sign(c["EV 1 an IS €"])}">${money(c["EV 1 an IS €"], "€")}</td><td class="r">${pct(c["P(financé) IS"], 0)}</td>
    <td class="r ${sign(c["EV 6 mois OOS €"])}">${money(c["EV 6 mois OOS €"], "€")}</td><td class="r">${pct(c["P(net>0) 6 mois OOS"], 0)}</td></tr>`;
  const head = ["Plan", "Marché", "Panier", "Réglage", ">Coût", ">EV 1 an IS", ">P(financé) IS", ">EV 6 m OOS", ">P(net>0) 6 m OOS"];
  const sol = (title, s) => card(`${title} · ${money(s.cost, "€")} → EV ${money(s.ev, "€")}`, table(head, s.picks.map(pickRow), "Aucun compte."));
  return `<div class="baskets-title"><span>Plan d'achat 1 500 €</span><span class="faint mono">research/banc/achat_1500.json · ${ago(p.mtime)} · ${int(p.n_candidates)} candidats</span></div>
    ${sol("Solution qui maximise l'EV 1 an IS", p.is_1y)}
    ${sol("Solution qui maximise l'EV 6 mois OOS", p.oos_6m)}
    ${p.rules ? `<details class="card"><summary class="card-title">Règles fixées avant le calcul</summary><pre class="pre">${esc(p.rules)}</pre></details>` : ""}`;
}

VIEWS.proplab = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("proplab") + `<div id="v-body" class="skeleton">Lecture du banc…</div>`;
  paintServices();
  const q = refresh ? "?refresh=1" : "";
  const [d, bk] = await Promise.all([api(`/api/proplab${q}`),
    api(`/api/proplab/baskets${q}`).catch((e) => ({ ok: false, error: e.message }))]);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "PropFirm Research Lab"); return; }
  const src = d.source === "live" ? "" : d.source === "cache"
    ? `<div class="note note-warn">Banc éteint : chiffres du dernier passage (${ago(d.at)}). Allumer « PropFirm Research Lab » pour les rafraîchir.</div>`
    : `<div class="note note-warn">Banc éteint et aucune lecture en cache : allumer « PropFirm Research Lab » ci-dessus.</div>`;
  const stale = d.version && d.version["périmé"] ? `<div class="note note-warn">Le code du banc a changé depuis son lancement : le redémarrer.</div>` : "";
  const rec = bk.ok && bk.recommendation;
  const catRow = (c) => `<tr><td class="mono nowrap">${esc(c.ligne)}</td><td>${esc(c.nom)}</td><td class="nowrap">${esc(c.actif)} · ${esc(c.UT)}</td>
    <td><span class="badge">${esc(c.statut)}</span>${c["étages échoués"] ? ` <span class="muted">${esc(c["étages échoués"])}</span>` : ""}</td>
    <td class="r ${sign(c["Sharpe IS"])}">${num(c["Sharpe IS"])}</td><td class="r ${sign(c["Sharpe OOS"])}">${num(c["Sharpe OOS"])}</td>
    <td class="r">${num(c["R/an"], 1)}</td><td class="r">${num(c["creux max R"], 1)}</td><td class="r">${num(c["trades/mois"], 1)}</td>
    <td class="r">${pct(c["taux de gain"], 0)}</td><td class="r">${num(c["profit factor"])}</td></tr>`;
  $("#v-body", el).outerHTML = `${src}${stale}
    ${kpis([["Stratégies au catalogue", int(d.n_strategies), `${int(d.n_visible)} visibles`],
      ["Recommandables", int(d.n_passing), "selon les étages du banc"],
      ["Paniers mesurés", int(bk.ok ? bk.baskets.length : null), bk.plan || ""],
      ["Dépôt", d.dirty != null ? `${int(d.dirty)} modif.` : "—", d.git[0] ? `dernier commit ${ago(d.git[0].at)}` : ""]])}
    <div class="note note-info">Candidat ≠ recommandation. Chiffres du banc (ticks MT5 réels, IS 2022 → 2025, OOS 2026 → aujourd'hui), affichés tels quels.</div>
    ${rec ? card("Recommandation du banc", `<p class="md-p">${esc(rec.verdict)}</p>
      <div class="muted">Panier CFD : ${(rec.cfd || []).map(esc).join(", ")} · Sharpe IS ${num(rec.sharpe_cfd && rec.sharpe_cfd.IS)} / OOS ${num(rec.sharpe_cfd && rec.sharpe_cfd.OOS)}</div>
      <div class="muted">Panier futures : ${(rec.futures || []).map(esc).join(", ")} · Sharpe IS ${num(rec.sharpe_futures && rec.sharpe_futures.IS)} / OOS ${num(rec.sharpe_futures && rec.sharpe_futures.OOS)}</div>`,
      { tag: `research/banc/recommandation.json · ${ago(rec.mtime)}` }) : ""}
    ${bk.ok && bk.baskets.length ? `<div class="baskets-title"><span>Paniers · ${esc(bk.plan)}</span><span class="faint mono">/api/paniers</span></div>
      <div class="grid-2">${bk.baskets.map(basketCard).join("")}</div>` : bk.ok ? "" : failed(bk, "Paniers")}
    ${bk.ok ? purchaseHtml(bk.purchase) : ""}
    <div class="baskets-title"><span>Catalogue</span><span class="faint mono">/api/catalogue · lignes visibles</span></div>
    ${card("Stratégies visibles", table(["Ligne", "Nom", "Actif", "Statut", ">Sharpe IS", ">OOS", ">R/an", ">Creux R", ">Trades/mois", ">Gain", ">PF"], d.catalogue.map(catRow), d.catalogue_error || "Banc jamais lu."), { tag: "classer par Sharpe ne prédit rien" })}
    ${card("Commits", `<ul class="list">${d.git.map((c) => `<li><span class="mono">${esc(c.hash)}</span> ${esc(c.subject)}<div class="meta">${ago(c.at)}</div></li>`).join("")}</ul>`)}`;
};

// ── Fonds propres (Live) ─────────────────────────────────────────────────────────────────────
const FP_WORLDS = [
  ["central", "Central (×0,42)"],
  ["moitie", "Avantage ÷ 2"],
  ["prudent", "Prudent (×0,25)"],
  ["sans_avantage", "Sans avantage"],
  ["backtest", "Intact (backtest — irréaliste)"],
];
const fpEur = (v) => (v == null || !Number.isFinite(v) ? "—" : `${Math.round(v).toLocaleString("fr-FR")} €`);
const fpEurDec = (v) => (v == null || !Number.isFinite(v) ? "—" : `${Number(v).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} €`);
const fpVolKey = (p) => (S.fpVol === "reco" ? String(p.vol_reco_pct) : String(S.fpVol));

function fpMcConeSvg(p, volKey, cap, world, h = 160) {
  const v = (p.vols || {})[volKey] || {};
  const mObj = (v.mondes || {})[world] || {};
  const cone = mObj.cone;
  if (!cone || !cone.p50 || cone.p50.length < 2) return `<div class="empty">Cône Monte-Carlo indisponible.</div>`;
  const toEur = (arr) => arr.map((x) => x * cap);
  const p5 = toEur(cone.p5), p25 = toEur(cone.p25), p50 = toEur(cone.p50), p75 = toEur(cone.p75), p95 = toEur(cone.p95);
  const paths = (cone.paths || []).map(toEur);
  const w = 620, padT = 8, padB = 18;
  const lo = Math.min(cap * 0.85, ...p5);
  const hi = Math.max(cap * 1.15, ...p95);
  const span = hi - lo || 1;
  const n = p50.length - 1;
  const X = (i) => (i / n) * w;
  const Y = (val) => padT + (h - padT - padB) * (1 - (val - lo) / span);
  const bandPts = (up, dn) => [
    ...up.map((val, i) => `${X(i).toFixed(1)},${Y(val).toFixed(1)}`),
    ...dn.slice().reverse().map((val, ri) => `${X(n - ri).toFixed(1)},${Y(val).toFixed(1)}`),
  ].join(" ");
  const medPts = p50.map((val, i) => `${X(i).toFixed(1)},${Y(val).toFixed(1)}`).join(" ");
  const pathLines = paths.map((arr) =>
    `<polyline fill="none" stroke="rgba(17,17,17,0.14)" stroke-width="1" vector-effect="non-scaling-stroke" points="${arr.map((val, i) => `${X(i).toFixed(1)},${Y(val).toFixed(1)}`).join(" ")}"/>`
  ).join("");
  const col = p50[n] >= cap ? "var(--pos)" : "var(--neg)";
  const baseY = Y(cap);
  const markers = [6, 12, 24].map((mi) =>
    `<line x1="${X(mi).toFixed(1)}" x2="${X(mi).toFixed(1)}" y1="0" y2="${h - padB}" stroke="var(--line2)" stroke-dasharray="2 3"/>`
  ).join("");
  const payload = esc(JSON.stringify({ kind: "mc", p5, p25, p50, p75, p95, cap }));
  return `<div class="fp-eq" data-eq="${payload}">
    <div class="fp-eq-head">
      <span class="muted">Projection Monte-Carlo 36 mois (${int(S.fpData.n_chemins)} chemins · vol ${volKey} % · ${esc(FP_WORLDS.find(([k]) => k === world)?.[1] || world)})</span>
      <span class="fp-eq-read mono">3 ans : méd. <b class="${p50[n] >= cap ? "pos" : "neg"}">${fpEur(p50[n])}</b> · P25–P75 ${fpEur(p25[n])}–${fpEur(p75[n])} · P5–P95 ${fpEur(p5[n])}–${fpEur(p95[n])}</span>
    </div>
    <svg class="fp-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" width="100%" height="${h}">
      ${markers}
      <polygon points="${bandPts(p95, p5)}" fill="#f2f2f2"/>
      <polygon points="${bandPts(p75, p25)}" fill="#e4e4e4"/>
      ${pathLines}
      <line x1="0" x2="${w}" y1="${baseY.toFixed(1)}" y2="${baseY.toFixed(1)}" stroke="var(--muted)" stroke-dasharray="2 3"/>
      <polyline fill="none" stroke="${col}" stroke-width="2" vector-effect="non-scaling-stroke" points="${medPts}"/>
      <line class="fp-xhair" x1="0" x2="0" y1="0" y2="${h - padB}" stroke="var(--ink)" stroke-width="1" visibility="hidden"/>
      <circle class="fp-xdot" cx="0" cy="0" r="3" fill="${col}" visibility="hidden"/>
    </svg>
    <div class="fp-eq-axis"><span>M0 (départ)</span><span>6 mois</span><span>1 an</span><span>2 ans</span><span>3 ans (M36)</span></div>
  </div>`;
}

function fpEquitySvg(p, volKey, cap, mode, h = 148) {
  const eq = p.equity_hist || {};
  const dates = eq.dates || [];
  const raw = mode === "fix" ? ((eq.fixe_by_vol || {})[volKey] || []).map((m) => m * cap) : (eq.cum_r || []);
  if (raw.length < 2) return `<div class="empty">Courbe indisponible.</div>`;
  const w = 620, padT = 8, padB = 18;
  const base = mode === "fix" ? cap : 0;
  const lo = Math.min(base, ...raw), hi = Math.max(base, ...raw), span = hi - lo || 1;
  const n = raw.length - 1;
  const X = (i) => (i / n) * w;
  const Y = (v) => padT + (h - padT - padB) * (1 - (v - lo) / span);
  const oosIdx = Math.max(0, Math.min(n, eq.oos_idx ?? n));
  const oosX = X(oosIdx);
  const pts = raw.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ");
  const col = raw[n] >= raw[0] ? "var(--pos)" : "var(--neg)";
  const baseY = Y(base);
  let peaks = [], pk = -Infinity;
  for (const v of raw) { pk = Math.max(pk, v); peaks.push(pk); }
  const dds = raw.map((v, i) => (mode === "fix" ? (peaks[i] > 0 ? (1 - v / peaks[i]) * 100 : 0) : peaks[i] - v));
  const lastStr = mode === "fix" ? fpEur(raw[n]) : `${signed(raw[n], 1)} R`;
  const maxStr = mode === "fix" ? fpEur(hi) : `${num(hi, 1)} R`;
  const minStr = mode === "fix" ? fpEur(lo) : `${num(lo, 1)} R`;
  const payload = esc(JSON.stringify({ kind: "hist", dates, vals: raw, dds, mode, oosIdx, base }));
  return `<div class="fp-eq" data-eq="${payload}">
    <div class="fp-eq-head">
      <span class="muted">${mode === "fix" ? `Backtest à risque fixe non composé (${int(cap)} € · vol ${volKey} %)` : "R cumulés bruts de levier (2022–2026)"}</span>
      <span class="fp-eq-read mono">Fin <b class="${raw[n] >= raw[0] ? "pos" : "neg"}">${lastStr}</b> · min ${minStr} · max ${maxStr}</span>
    </div>
    <svg class="fp-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" width="100%" height="${h}">
      <rect x="${oosX.toFixed(1)}" y="0" width="${(w - oosX).toFixed(1)}" height="${h}" fill="var(--soft)"/>
      <line x1="0" x2="${w}" y1="${baseY.toFixed(1)}" y2="${baseY.toFixed(1)}" stroke="var(--line)" stroke-dasharray="2 3"/>
      <line x1="${oosX.toFixed(1)}" x2="${oosX.toFixed(1)}" y1="0" y2="${h - padB}" stroke="var(--muted)" stroke-dasharray="3 3" stroke-width="1"/>
      <polyline fill="none" stroke="${col}" stroke-width="1.6" vector-effect="non-scaling-stroke" points="${pts}"/>
      <line class="fp-xhair" x1="0" x2="0" y1="0" y2="${h - padB}" stroke="var(--ink)" stroke-width="1" visibility="hidden"/>
      <circle class="fp-xdot" cx="0" cy="0" r="3" fill="${col}" visibility="hidden"/>
    </svg>
    <div class="fp-eq-axis"><span>${esc((dates[0] || "").slice(0, 7))} (IS biaisé)</span><span>OOS ${esc((dates[oosIdx] || "").slice(0, 7))}</span><span>${esc((dates[n] || "").slice(0, 7))}</span></div>
  </div>`;
}

function fpBasketCard(p, { focused = false } = {}) {
  const vk = fpVolKey(p);
  const v = (p.vols || {})[vk] || Object.values(p.vols || {})[0];
  const world = S.fpWorld;
  const cap = S.fpCapital;
  const m = ((v.mondes || {})[world] || {}).horizons || {};
  const h6 = m["6 mois"] || {}, h1 = m["1 an"] || {}, h3 = m["3 ans"] || {};
  const use10k = cap > 3000;
  const bt = use10k ? v.backtest_10000 : v.backtest_1000;
  const exLabel = use10k ? "10 000 €" : "1 000 €";
  const risques = v.risques_pct || {};
  const legRows = (p.jambes || []).map((j) => {
    const rPct = risques[j.ligne] ?? 0;
    const rEur = cap * rPct / 100;
    return `<tr>
      <td class="nowrap"><b>${esc(j.ligne)}</b><div class="meta">${esc(j.nom)}</div></td>
      <td class="nowrap">${esc(j.actif)} · ${esc(j.ut)}</td>
      <td class="r nowrap">${pct(j.poids, 1)}<div class="bar"><i style="width:${Math.min(100, j.poids * 100 * 2).toFixed(0)}%"></i></div></td>
      <td class="r">${num(rPct, 2)} %</td>
      <td class="r">${fpEurDec(rEur)}</td>
      <td class="r nowrap"><span class="${sign(j.sharpe_is)}">${num(j.sharpe_is)}</span> → <span class="${sign(j.sharpe_oos)}">${num(j.sharpe_oos)}</span></td>
      <td class="r ${j.pire_trade_R < -1.5 ? "neg" : ""}">${num(j.pire_trade_R, 2)} R</td>
    </tr>`;
  }).join("");

  const hRows = (S.fpData.horizons || ["1 mois", "3 mois", "6 mois", "1 an", "2 ans", "3 ans"]).map((hl) => {
    const r = m[hl];
    if (!r) return "";
    const vpsVal = cap <= 3000 ? r.vps15_1000_med_eur : r.vps15_10000_med_eur;
    const vpsTxt = world === "central" && vpsVal != null
      ? `<div class="meta">VPS 15€/${use10k ? "10k" : "1k"} : ${fpEur(vpsVal)}</div>` : "";
    return `<tr>
      <td class="nowrap"><b>${esc(hl)}</b></td>
      <td class="r nowrap"><b class="${r.mult_med >= 1 ? "pos" : "neg"}">${fpEur(r.mult_med * cap)}</b>${vpsTxt}</td>
      <td class="r ${sign(r.rend_med_pct)}">${signed(r.rend_med_pct, 1)} %</td>
      <td class="r">${fpEur(r.mult_pfu * cap)}</td>
      <td class="r nowrap">${fpEur(r.mult_p5 * cap)} / ${fpEur(r.mult_p95 * cap)}</td>
      <td class="r">${pct(r.p_perte, 1)}</td>
      <td class="r">${pct(r.p_x2, 1)}</td>
      <td class="r nowrap">${pct(r.creux_med, 1)} / <span class="${r.creux_p95 > 0.5 ? "neg" : ""}">${pct(r.creux_p95, 1)}</span></td>
    </tr>`;
  }).join("");

  const annRows = (bt.annuel || []).map((a) => `<tr>
    <td class="nowrap"><b>${a.an}</b>${a.oos ? ' <span class="badge ink">OOS</span>' : ' <span class="faint">IS</span>'}</td>
    <td class="r">${int(a.pris)}/${int(a.trades)}</td>
    <td class="r nowrap"><b class="${a.rend_pct >= 0 ? "pos" : "neg"}">${fpEur(a.solde_fin_eur)}</b></td>
    <td class="r ${sign(a.rend_pct)}">${signed(a.rend_pct, 1)} %</td>
    <td class="r">${num(a.creux_max_pct, 1)} %</td>
    <td class="r nowrap">${num(a.saut_pct_t15, 0)} % / ${num(a.saut_pct_t10, 0)} %</td>
    <td class="r">${num(a.marge_max_pct, 1)} %</td>
  </tr>`).join("");

  const vr = v.var || {};
  const badgeHtml = `<span class="badge ${esc(p.badge_tone || "")}">${esc(p.badge)}</span>`;
  const tiersBadge = p.respecte_tiers ? `<span class="badge pos">≤ 1/3 actif</span>` : `<span class="badge warn">Max actif ${pct(p.max_part_actif, 0)}</span>`;
  const ctrlBadge = vr.risque_controle_ok ? `<span class="badge pos">Risque contrôlé</span>` : `<span class="badge warn">Vol agressive</span>`;
  const selectBtn = focused ? `<span class="badge ink">Sélectionné</span>`
    : btn("Analyser en tête", { act: "fp-select", id: p.id }, "btn-ghost btn-sm");
  const chartHtml = S.fpCurveMode === "mc"
    ? fpMcConeSvg(p, vk, cap, world, focused ? 174 : 138)
    : fpEquitySvg(p, vk, cap, S.fpCurveMode, focused ? 168 : 130);

  return card(p.nom, `
    <div class="fp-card-top">
      <div class="fp-sub">${esc(p.sous_titre)}</div>
      <div class="fp-badges">${badgeHtml} ${tiersBadge} ${ctrlBadge} ${selectBtn}</div>
    </div>
    <div class="pick-kpis six fp-kpis">
      <div><b class="${sign(p.sharpe_is)}">${num(p.sharpe_is)} → ${num(p.sharpe_oos)}</b><span>Sharpe IS → OOS</span></div>
      <div><b>${int(v.vol_pct)} %${v.vol_pct === p.vol_reco_pct ? " · contrôlé" : ""}</b><span>Volatilité (${esc(p.mode_pond)})</span></div>
      <div><b class="${(h6.mult_med || 1) >= 1 ? "pos" : "neg"}">${fpEur((h6.mult_med || 1) * cap)}</b><span>Médiane 6m (${signed(h6.rend_med_pct, 1)} %)</span></div>
      <div><b class="${(h1.mult_med || 1) >= 1 ? "pos" : "neg"}">${fpEur((h1.mult_med || 1) * cap)}</b><span>Médiane 1a (${signed(h1.rend_med_pct, 1)} %)</span></div>
      <div><b class="${(h3.mult_med || 1) >= 1 ? "pos" : "neg"}">${fpEur((h3.mult_med || 1) * cap)}</b><span>Médiane 3a (${signed(h3.rend_med_pct, 1)} %)</span></div>
      <div><b class="${bt.exec_ok ? "pos" : "neg"}">${num(bt.oos_saut_t15, 1)} %</b><span>Saut OOS 26 (${exLabel}, tol 1,5×)</span></div>
    </div>
    ${chartHtml}
    <div class="fp-split">
      <div>
        <div class="section fp-sec">Pondérations & risque par trade (${fpEur(cap)})</div>
        <div class="tbl-wrap"><table class="tbl fp-tbl">
          <thead><tr><th>Algo</th><th>Marché</th><th class="r">Poids</th><th class="r">Risque %</th><th class="r">Risque €</th><th class="r">Sh IS→OOS</th><th class="r">Pire R</th></tr></thead>
          <tbody>${legRows}</tbody>
        </table></div>
      </div>
      <div>
        <div class="section fp-sec">Projections Monte-Carlo · ${esc(FP_WORLDS.find(([k]) => k === world)?.[1] || world)} · VPS 0 €</div>
        <div class="tbl-wrap"><table class="tbl fp-tbl">
          <thead><tr><th>Horizon</th><th class="r">Médiane</th><th class="r">Rend.</th><th class="r">Après PFU</th><th class="r">P5 / P95</th><th class="r">P(perte)</th><th class="r">P(×2)</th><th class="r">Creux P50/P95</th></tr></thead>
          <tbody>${hRows}</tbody>
        </table></div>
      </div>
    </div>
    <div class="fp-bt-block">
      <div class="section fp-sec">Vrai backtest annuel · départ frais chaque année de <b>${exLabel}</b> (ESMA 1:20 · sans boule de neige)</div>
      <div class="tbl-wrap"><table class="tbl fp-tbl">
        <thead><tr><th>Année</th><th class="r">Pris</th><th class="r">Solde fin</th><th class="r">Rendement</th><th class="r">Creux max</th><th class="r">Saut (1,5× / 1,0×)</th><th class="r">Marge max</th></tr></thead>
        <tbody>${annRows}</tbody>
      </table></div>
      <div class="muted fp-bt-note">Continu 2022–2026 à <b>risque fixe non composé</b> (${exLabel}) : <b>${fpEur(bt.fixe_22_26.solde_fin_eur)}</b> (${signed(bt.fixe_22_26.rend_pct, 1)} %, creux ${num(bt.fixe_22_26.creux_max_pct, 1)} %). Les rendements 2022–2024 reflètent le biais de sélection IS ; 2025–2026 reflètent le régime réel.</div>
    </div>
    <div class="fp-foot muted">
      <span><b>Risque jour :</b> VaR 95 % ${num(vr.var95_j_pct, 2)} % (${fpEurDec((vr.var95_j_pct || 0) * cap / 100)}) · VaR 99 % ${num(vr.var99_j_pct, 2)} % (${fpEurDec((vr.var99_j_pct || 0) * cap / 100)}) · CVaR 99 % ${num(vr.cvar99_j_pct, 2)} % · P(creux ≥ 30 % en 1a) = ${pct(vr.p_creux30_1an, 1)} · Kupiec OOS p=${num(vr.kupiec_95_p, 3)} / ${num(vr.kupiec_99_p, 3)}</span>
    </div>
    ${p.note ? `<div class="muted fp-note">${esc(p.note)}</div>` : ""}`,
  { tag: `${int(p.nb_jambes)} jambes · ${int(p.nb_actifs)} actifs · ρ max ${num(p.corr_max, 2)}`, cls: `basket ${focused ? "fp-focused" : ""}` });
}

function fpPaint(body) {
  const d = S.fpData;
  if (!d || !d.ok) { body.innerHTML = failed(d || { error: "Données absentes" }, "Fonds propres"); return; }
  const paniers = d.paniers || [];
  const sel = paniers.find((x) => x.id === S.fpSelected) || paniers[0];
  const cap = Math.max(100, Number(S.fpCapital) || 1000);
  S.fpCapital = cap;
  const world = S.fpWorld;
  const selVk = fpVolKey(sel);
  const selV = (sel.vols || {})[selVk] || {};
  const selH = ((selV.mondes || {})[world] || {}).horizons || {};
  const selH6 = selH["6 mois"] || {}, selH1 = selH["1 an"] || {}, selH3 = selH["3 ans"] || {};
  const selBt = cap > 3000 ? selV.backtest_10000 : selV.backtest_1000;
  const exLabel = cap > 3000 ? "10 000 €" : "1 000 €";
  const vpsAlert = cap <= 1500
    ? `<div class="note note-warn">Capital ≤ 1 500 € : un VPS dédié à 15 €/mois (180 €/an = ${num(18000 / cap, 0)} %/an) absorbe le rendement à risque contrôlé — mutualiser sur un VPS existant (0 € marginal). Aux prix 2026, un micro-lot 0,01 sur GOLD risque ~27,5 € : en dessous de 40 % de vol sur 1 000 €, préférer le panier sans GOLD.</div>`
    : "";

  const cmpRows = paniers.map((p) => {
    const vk = fpVolKey(p);
    const v = (p.vols || {})[vk] || {};
    const hm = ((v.mondes || {})[world] || {}).horizons || {};
    const h6 = hm["6 mois"] || {}, h1 = hm["1 an"] || {}, h3 = hm["3 ans"] || {};
    const b1k = v.backtest_1000 || {}, b10k = v.backtest_10000 || {};
    const on = p.id === sel.id;
    return `<tr class="fp-cmp-row ${on ? "on" : ""}" data-fp-id="${esc(p.id)}">
      <td class="nowrap"><b>${esc(p.nom)}</b><div class="meta">${esc(p.mode_pond)} · ${int(p.nb_jambes)} jambes / ${int(p.nb_actifs)} actifs</div></td>
      <td><span class="badge ${esc(p.badge_tone || "")}">${esc(p.badge)}</span></td>
      <td class="r nowrap"><span class="${sign(p.sharpe_is)}">${num(p.sharpe_is)}</span> → <span class="${sign(p.sharpe_oos)}">${num(p.sharpe_oos)}</span></td>
      <td class="r">${int(v.vol_pct)} %</td>
      <td class="r nowrap"><b class="${(h6.mult_med || 1) >= 1 ? "pos" : "neg"}">${fpEur((h6.mult_med || 1) * cap)}</b> <span class="muted">(${signed(h6.rend_med_pct, 1)} %)</span></td>
      <td class="r nowrap"><b class="${(h1.mult_med || 1) >= 1 ? "pos" : "neg"}">${fpEur((h1.mult_med || 1) * cap)}</b> <span class="muted">(${signed(h1.rend_med_pct, 1)} %)</span></td>
      <td class="r nowrap"><b class="${(h3.mult_med || 1) >= 1 ? "pos" : "neg"}">${fpEur((h3.mult_med || 1) * cap)}</b> <span class="muted">(${signed(h3.rend_med_pct, 1)} %)</span></td>
      <td class="r">${pct(h1.p_perte, 1)}</td>
      <td class="r">${pct(h1.creux_p95, 1)}</td>
      <td class="r nowrap">${num(b1k.oos_saut_t15, 0)} % / ${num(b10k.oos_saut_t15, 0)} %</td>
    </tr>`;
  }).join("");

  const others = paniers.filter((x) => x.id !== sel.id);
  const seg = (name, opts, cur) => `<div class="seg" data-fp-seg="${esc(name)}">${opts.map(([val, lbl]) =>
    `<button type="button" class="${String(cur) === String(val) ? "on" : ""}" data-val="${esc(val)}">${esc(lbl)}</button>`).join("")}</div>`;

  body.innerHTML = `
    <div class="note note-info">Paniers <b>Compte Propre</b> calibrés sur ticks MT5 réels (${esc(d.fenetres.is)} · OOS ${esc(d.fenetres.oos)}, ${int(d.n_chemins)} chemins blocs ${num(d.bloc_jours, 0)} j, ρ central mesuré = ${num(d.rho_central, 3)}, contrôle Kelly ≤ ${num(d.max_ecart_kelly_pct, 2)} %). Aucune stratégie du dépôt ne passe le DSR : statut <b>candidates</b>.</div>
    ${vpsAlert}
    <div class="card fp-ctrl-card">
      <div class="fp-controls">
        <div class="fp-ctrl"><span>Capital (€)</span><div class="fp-cap-row">
          ${seg("cap", [["1000", "1 000 €"], ["2500", "2 500 €"], ["5600", "5 600 €"], ["10000", "10 000 €"]], cap)}
          <input type="number" class="input fp-cap-input" min="200" max="1000000" step="100" value="${cap}" aria-label="Capital en euros">
        </div></div>
        <div class="fp-ctrl"><span>Volatilité cible</span>
          ${seg("vol", [["reco", "Contrôlée (25 %)"], ...(d.vols_disponibles || []).map((x) => [String(x), `${x} %`])], S.fpVol)}
        </div>
        <div class="fp-ctrl"><span>Monde d'espérance</span>
          ${seg("world", FP_WORLDS, world)}
        </div>
        <div class="fp-ctrl"><span>Graphique</span>
          ${seg("curve", [["mc", "Monte-Carlo (3 ans)"], ["fix", "Backtest risque fixe (€)"], ["r", "Backtest R cumulés"]], S.fpCurveMode)}
        </div>
      </div>
    </div>
    ${kpis([
      ["Panier focalisé", esc(sel.id), `${int(sel.nb_jambes)} jambes · vol ${selVk} %`],
      ["Médiane 6m / 1a", `${fpEur((selH6.mult_med || 1) * cap)} / ${fpEur((selH1.mult_med || 1) * cap)}`, `1a : ${signed(selH1.rend_med_pct, 1)} % · P(perte) ${pct(selH1.p_perte, 1)}`, (selH1.mult_med || 1) >= 1 ? "pos" : "neg"],
      ["Médiane 3 ans (MC)", fpEur((selH3.mult_med || 1) * cap), `${signed(selH3.rend_med_pct, 1)} % · P5 ${fpEur((selH3.mult_p5 || 1) * cap)} / P95 ${fpEur((selH3.mult_p95 || 1) * cap)}`, (selH3.mult_med || 1) >= 1 ? "pos" : "neg"],
      ["Backtest 2026 OOS", `${signed(selBt?.oos_rend_pct, 1)} %`, `Base ${exLabel} → ${fpEur(selBt?.oos_solde_eur)} · saut ${num(selBt?.oos_saut_t15, 0)} %`, (selBt?.oos_rend_pct || 0) >= 0 ? "pos" : "neg"],
    ])}
    ${card("Comparatif des paniers compte propre", table(
      ["Panier", "Statut", ">Sharpe IS→OOS", ">Vol", ">Médiane 6m", ">Médiane 1a", ">Médiane 3a", ">P(perte) 1a", ">Creux P95 1a", ">Saut OOS (1k / 10k)"],
      [cmpRows]
    ), { tag: `cliquer une ligne pour focaliser · ${esc(FP_WORLDS.find(([k]) => k === world)?.[1] || world)}` })}
    <div class="baskets-title"><span>Panier sélectionné</span><span class="faint mono">${esc(sel.id)} · vol ${selVk} %</span></div>
    ${fpBasketCard(sel, { focused: true })}
    <div class="baskets-title"><span>Autres paniers compte propre</span><span class="faint mono">${others.length} variantes</span></div>
    <div class="grid-2">${others.map((p) => fpBasketCard(p)).join("")}</div>`;

  body.querySelectorAll("[data-fp-seg]").forEach((g) => {
    g.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-val]");
      if (!b) return;
      const k = g.dataset.fpSeg;
      if (k === "cap") S.fpCapital = Number(b.dataset.val) || 1000;
      else if (k === "vol") S.fpVol = b.dataset.val;
      else if (k === "world") S.fpWorld = b.dataset.val;
      else if (k === "curve") S.fpCurveMode = b.dataset.val;
      fpPaint(body);
    });
  });
  const inp = $(".fp-cap-input", body);
  if (inp) {
    inp.addEventListener("change", () => { S.fpCapital = Math.max(200, Number(inp.value) || 1000); fpPaint(body); });
  }
  body.querySelectorAll(".fp-cmp-row[data-fp-id]").forEach((tr) => {
    tr.addEventListener("click", () => { S.fpSelected = tr.dataset.fpId; fpPaint(body); });
  });
  body.querySelectorAll(".fp-eq").forEach((box) => {
    const svg = $(".fp-svg", box), xh = $(".fp-xhair", box), xd = $(".fp-xdot", box), read = $(".fp-eq-read", box);
    if (!svg || !xh || !xd || !read) return;
    const info = JSON.parse(box.dataset.eq || "{}");
    const baseHtml = read.innerHTML;
    const w = 620, h = Number(svg.getAttribute("height") || 148), padT = 8, padB = 18;
    if (info.kind === "mc") {
      const p5 = info.p5 || [], p25 = info.p25 || [], p50 = info.p50 || [], p75 = info.p75 || [], p95 = info.p95 || [];
      const n = p50.length - 1, lo = Math.min(info.cap * 0.85, ...p5), hi = Math.max(info.cap * 1.15, ...p95), span = hi - lo || 1;
      svg.addEventListener("mousemove", (ev) => {
        const rect = svg.getBoundingClientRect();
        if (!rect.width || n < 1) return;
        const idx = Math.round(Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width)) * n);
        const x = (idx / n) * w, y = padT + (h - padT - padB) * (1 - (p50[idx] - lo) / span);
        xh.setAttribute("x1", x.toFixed(1)); xh.setAttribute("x2", x.toFixed(1)); xh.setAttribute("visibility", "visible");
        xd.setAttribute("cx", x.toFixed(1)); xd.setAttribute("cy", y.toFixed(1)); xd.setAttribute("visibility", "visible");
        read.innerHTML = `M${idx} · Méd. <b>${fpEur(p50[idx])}</b> · P25–P75 ${fpEur(p25[idx])}–${fpEur(p75[idx])} · P5–P95 ${fpEur(p5[idx])}–${fpEur(p95[idx])}`;
      });
    } else {
      const vals = info.vals || [], dates = info.dates || [], dds = info.dds || [];
      const n = vals.length - 1, lo = Math.min(info.base ?? 0, ...vals), hi = Math.max(info.base ?? 0, ...vals), span = hi - lo || 1;
      svg.addEventListener("mousemove", (ev) => {
        const rect = svg.getBoundingClientRect();
        if (!rect.width || n < 1) return;
        const idx = Math.round(Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width)) * n);
        const x = (idx / n) * w, y = padT + (h - padT - padB) * (1 - (vals[idx] - lo) / span);
        xh.setAttribute("x1", x.toFixed(1)); xh.setAttribute("x2", x.toFixed(1)); xh.setAttribute("visibility", "visible");
        xd.setAttribute("cx", x.toFixed(1)); xd.setAttribute("cy", y.toFixed(1)); xd.setAttribute("visibility", "visible");
        const vTxt = info.mode === "fix" ? fpEur(vals[idx]) : `${signed(vals[idx], 1)} R`;
        const ddTxt = info.mode === "fix" ? `−${num(dds[idx], 1)} %` : `−${num(dds[idx], 1)} R`;
        read.innerHTML = `${esc(dates[idx] || "")} (${idx >= info.oosIdx ? "OOS" : "IS"}) · <b>${vTxt}</b> · creux ${ddTxt}`;
      });
    }
    svg.addEventListener("mouseleave", () => {
      xh.setAttribute("visibility", "hidden"); xd.setAttribute("visibility", "hidden"); read.innerHTML = baseHtml;
    });
  });
}

VIEWS.fonds_propres = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="fp-body" class="skeleton">Chargement des paniers Fonds propres…</div>`;
  const q = refresh ? "?refresh=1" : "";
  const d = await api(`/api/proplab/fonds-propres${q}`);
  S.fpData = d;
  fpPaint($("#fp-body", el));
};

const BIAS_CLS = (b) => /bull|buy|long|hauss|achat/i.test(b || "") ? "pos" : /bear|sell|short|baiss|vente/i.test(b || "") ? "neg" : "";
const HUB_NAMES = { monetary_zones: "Zones monétaires" };
const signed = (v, d = 1) => (v == null ? "—" : `${v > 0 ? "+" : ""}${num(v, d)}`);

// ── texte du daily macro : markdown léger du Hub (gras, italique, `chiffres`, [RP-…], listes) ──────────────
// Tout est échappé d'abord ; seules les balises posées ici sont du HTML.
function mdInline(text, refs) {
  let h = esc(text);
  h = h.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  h = h.replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,;:]|$)/g, "$1<em>$2</em>");
  h = h.replace(/`([^`]+)`/g, '<span class="fig">$1</span>');
  h = h.replace(/\[(RP-[0-9a-f]{6,})\]/g, (m, id) => {
    const r = refs && refs[id];
    if (!r) return "";
    S.refOrder = S.refOrder || {};
    if (!S.refOrder[id]) S.refOrder[id] = Object.keys(S.refOrder).length + 1;
    const tip = esc([r.institution || r.source, r.title].filter(Boolean).join(" · "));
    const n = S.refOrder[id];
    return safeUrl(r.url) ? `<a class="ref" href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener" title="${tip}">${n}</a>` : `<span class="ref" title="${tip}">${n}</span>`;
  });
  return h;
}
function mdBlock(text, refs) {
  const lines = String(text || "").split(/\n+/).map((l) => l.trim()).filter(Boolean);
  let out = "", list = [];
  const flush = () => { if (list.length) { out += `<ul class="dm-list">${list.map((l) => `<li>${mdInline(l, refs)}</li>`).join("")}</ul>`; list = []; } };
  for (const l of lines) {
    if (/^[-•*]\s+/.test(l)) list.push(l.replace(/^[-•*]\s+/, ""));
    else { flush(); out += `<p>${mdInline(l, refs)}</p>`; }
  }
  flush();
  return out;
}
const NUM_CELL = /^[+\-−]?[\d\s.,]+\s?(%|pb|bp|σ|R|\$\/bbl|\$\/lb)?$/;
function dmTable(t, refs) {
  const right = t.headers.map((_, i) => t.rows.length && t.rows.every((r) => NUM_CELL.test(String(r[i] ?? "").replace(/`/g, "").trim())));
  return `<div class="tbl-wrap dm-tbl"><table class="tbl"><thead><tr>${t.headers.map((h, i) => `<th class="${right[i] ? "r" : ""}">${mdInline(h, refs)}</th>`).join("")}</tr></thead>
    <tbody>${t.rows.map((r) => `<tr>${r.map((c, i) => {
      const raw = String(c ?? "");
      const tone = right[i] ? (/^[+]/.test(raw.replace(/`/g, "")) ? "pos" : /^[-−]/.test(raw.replace(/`/g, "")) ? "neg" : "") : "";
      return `<td class="${right[i] ? "r nowrap" : ""} ${tone}">${mdInline(raw, refs)}</td>`;
    }).join("")}</tr>`).join("")}</tbody></table></div>`;
}
// ── graphiques (SVG, chiffres du Hub tels quels) ───────────────────────────────────────────────────────────
function lineChart(s, { w = 260, h = 64, color = "var(--ink)", axis = true } = {}) {
  const pts = (s.values || []).map((v, i) => [i, v]).filter(([, v]) => v != null);
  if (pts.length < 2) return `<div class="chart-empty">série absente</div>`;
  const ys = pts.map(([, v]) => v), lo = Math.min(...ys), hi = Math.max(...ys), span = hi - lo || 1, n = s.values.length - 1;
  const X = (i) => (i / n) * w, Y = (v) => 4 + (h - 8) * (1 - (v - lo) / span);
  const line = pts.map(([i, v]) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ");
  const zero = lo < 0 && hi > 0 ? `<line x1="0" x2="${w}" y1="${Y(0).toFixed(1)}" y2="${Y(0).toFixed(1)}" stroke="var(--line)" stroke-dasharray="2 3"/>` : "";
  const [li, lv] = pts[pts.length - 1];
  return `<svg class="lchart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" width="100%" height="${h}" role="img"
      aria-label="${esc(s.label)} : dernier ${num(lv, 2)} ${esc(s.unit || "")}">${zero}
    <polyline fill="none" stroke="${color}" stroke-width="1.5" vector-effect="non-scaling-stroke" points="${line}"/>
    <circle cx="${X(li).toFixed(1)}" cy="${Y(lv).toFixed(1)}" r="2.6" fill="${color}"/>
    <title>${esc(s.label)} · ${esc((s.dates || [])[0] || "")} → ${esc((s.dates || [])[n] || "")} · min ${num(lo, 2)} · max ${num(hi, 2)}</title></svg>
    ${axis ? `<div class="lchart-axis"><span>${esc((s.dates || [])[0] || "").slice(0, 7)}</span><span>min ${num(lo, 2)} · max ${num(hi, 2)}</span><span>${esc((s.dates || [])[n] || "").slice(0, 7)}</span></div>` : ""}`;
}
// ── thèses du Hub ──────────────────────────────────────────────────────────────────────────────────────────
const TH_STATUS = { EN_COURS: ["en cours", "ink"], EN_ATTENTE: ["en attente", "warn"], INVALIDE: ["invalidée", "neg"], ECHUE: ["échue", ""],
  ATTEINTE: ["objectif atteint", "pos"], CLOTUREE: ["clôturée", ""] };
const px = (v, ref) => (v == null ? "—" : (+v).toFixed(String(ref ?? v).split(".")[1]?.length > 3 ? 5 : 3));
function thesisCard(t) {
  const long = /bull|achat|long/i.test(t.direction || "");
  const [stLabel, stCls] = TH_STATUS[t.status] || [String(t.status || "").toLowerCase(), ""];
  const conf = t.confidence_pct;
  const pair = esc(t.ticker || "");
  const title = esc(String(t.title || "").replace(/^[A-Z]{3}\/?[A-Z]{3}\s*:\s*/, ""));
  return `<article class="th-card">
    <div class="th-hero ${long ? "long" : "short"}">
      <div class="th-top"><span class="th-pair">${pair.length === 6 ? `${pair.slice(0, 3)}/${pair.slice(3)}` : pair}</span>
        <span class="th-dir">${long ? "ACHAT" : "VENTE"}</span></div>
      <div class="th-title">${title}</div>
      <div class="th-meta"><span class="th-st">${esc(stLabel)}</span><span>${esc(t.horizon || "")}</span></div>
    </div>
    <div class="th-body">
      <div class="th-levels">
        <div><span>Entrée</span><b>${px(t.entry_price)}</b>${t.entry_zone_low != null ? `<i>${px(t.entry_zone_low)}–${px(t.entry_zone_high)}</i>` : ""}</div>
        <div><span>Stop</span><b class="neg">${px(t.invalidation_price)}</b></div>
        <div><span>Objectif 1</span><b class="pos">${px(t.target_price)}</b></div>
        <div><span>Objectif 2</span><b class="pos">${px(t.target_price_2)}</b></div>
        <div><span>Spot</span><b>${px(t.spot_live)}</b></div>
        <div><span>R:R</span><b>${t.r_multiple != null ? num(t.r_multiple, 1) : "—"}</b></div>
      </div>
      ${conf != null ? `<div class="th-conf"><span>${esc(t.confidence_label || "Conviction")}</span><span class="th-conf-bar"><i style="width:${Math.max(0, Math.min(100, conf))}%"></i></span><b>${num(conf, 0)} %</b></div>` : ""}
      ${t.macro_pure ? `<p class="th-why"><span>Macro</span>${esc(String(t.macro_pure).replace(/\s*\[RP-[0-9a-f]+\]/g, ""))}</p>` : ""}
      ${t.conclusion ? `<p class="th-why"><span>Plan</span>${esc(t.conclusion)}</p>` : ""}
      <div class="th-foot"><span>ouverte ${esc(day(t.created_at))}</span><span>échéance ${esc(day(t.target_date))}</span>
        ${t.macro_quality_score != null ? `<span>qualité macro ${num(t.macro_quality_score, 0)}/100</span>` : ""}</div>
    </div></article>`;
}

// ── scoreboard des zones : cartes façon Hub (piliers, percentiles, séries 3 ans) ───────────────────────────
function pillarRow(label, score, pctile) {
  const p = pctile == null ? null : Math.round(pctile);
  return `<div class="zp-row"><span class="zp-name">${label}</span>
    <span class="zp-track" title="percentile ${p ?? "—"}"><i style="width:${p ?? 0}%"></i><b style="left:50%"></b></span>
    <span class="zp-val ${sign(score)}">${signed(score, 2)}</span>
    <span class="zp-pct ${p == null ? "" : p >= 90 ? "hi" : p <= 10 ? "lo" : ""}">${p == null ? "—" : `P${p}`}</span></div>`;
}
function zoneCard(z, maxEr) {
  const tone = /hauss/i.test(z.bias || "") ? "bull" : /baiss/i.test(z.bias || "") ? "bear" : "flat";
  const er = z.expected_return_21j;
  const w = maxEr ? Math.max(4, (Math.abs(er || 0) / maxEr) * 100) : 0;
  const sr = z.series || {};
  const hs = /robust/i.test(z.health_status || "") ? "pos" : /fragil/i.test(z.health_status || "") ? "neg" : "";
  const chart = (key, color) => sr[key] ? `<div class="zc-chart"><div class="zc-chart-head"><span>${esc(sr[key].label)}</span>
      <b>${num(sr[key].values[sr[key].values.length - 1], 2)} %</b></div>${lineChart(sr[key], { h: 40, color, axis: false })}<div class="zc-span">3 ans</div></div>` : `<div class="zc-chart"><div class="zc-chart-head"><span>${key === "RATE" ? "Taux directeur" : "Inflation a/a"}</span><b class="faint">absent</b></div></div>`;
  return `<article class="zc ${tone}">
    <div class="zc-hero">
      <div class="zc-top"><span class="zc-code">${esc(z.zone)}</span><span class="zc-rank">#${int(z.rang)}</span><span class="zc-name">${esc(z.name || "")}</span></div>
      <div class="zc-bias">${esc(z.bias || "—")}</div>
      <div class="zc-er"><b>${signed(er, 1)}</b><span>pb · attendu 21 j</span><em>${signed(z.expected_return_5j, 1)} pb à 5 j</em></div>
      <div class="zc-bar"><i style="width:${w.toFixed(0)}%"></i></div>
    </div>
    <div class="zc-body">
      ${pillarRow("Inflation", z.inflation_score, z.inflation_pct)}
      ${pillarRow("Croissance", z.growth_score, z.growth_pct)}
      ${pillarRow("Emploi", z.employment_score, z.employment_pct)}
      <div class="zc-health"><span>Santé économique</span><span><b class="${sign(z.health_score)}">${signed(z.health_score, 2)}</b> <span class="badge ${hs}">${esc(z.health_status || "—")}</span></span></div>
      <div class="zc-split"><span>stratégique <b class="${sign(z.strategic_pb)}">${signed(z.strategic_pb, 1)}</b></span><span>tactique <b class="${sign(z.tactical_pb)}">${signed(z.tactical_pb, 1)}</b> pb</span></div>
      <div class="zc-charts">${chart("CPI_YOY", "var(--neg)")}${chart("RATE", "var(--pos)")}</div>
    </div></article>`;
}
function zonesCompare(zones) {
  const last = (z, k) => { const s = (z.series || {})[k]; return s ? s.values[s.values.length - 1] : null; };
  const cols = [["CPI_YOY", "Inflation a/a"], ["RATE", "Taux directeur"], ["REAL_RATE", "Taux réel"]];
  const max = Object.fromEntries(cols.map(([k]) => [k, Math.max(0.5, ...zones.map((z) => Math.abs(last(z, k) ?? 0)))]));
  const cell = (z, k) => {
    const v = last(z, k);
    if (v == null) return `<td class="cmp"><span class="faint">absent</span></td>`;
    const w = (Math.abs(v) / max[k]) * 50;
    return `<td class="cmp"><span class="cmp-track"><i class="${v >= 0 ? "pos" : "neg"}" style="${v >= 0 ? "left:50%" : "right:50%"};width:${w.toFixed(1)}%"></i></span><b class="${k === "REAL_RATE" ? sign(v) : ""}">${num(v, 2)} %</b></td>`;
  };
  return `<div class="tbl-wrap"><table class="tbl cmp-tbl"><thead><tr><th>Zone</th>${cols.map(([, l]) => `<th>${l}</th>`).join("")}</tr></thead>
    <tbody>${zones.map((z) => `<tr><td class="nowrap"><b class="mono">${esc(z.zone)}</b> <span class="muted">${esc(z.name || "")}</span></td>${cols.map(([k]) => cell(z, k)).join("")}</tr>`).join("")}</tbody></table></div>`;
}

// ── vue Macro ──────────────────────────────────────────────────────────────────────────────────────────────
function macroStamp(d) {
  const g = d.digest || {};
  return JSON.stringify([g.date, (g.available_dates || [])[0], g.title, g.generated_utc, (d.zones || {}).as_of, (d.trend || {}).asof,
    (d.models || []).map((m) => m.computed_at), ((d.theses || {}).theses || []).map((t) => `${t.id}:${t.status}:${t.updated_at || ""}`)]);
}

// Piliers de la Tendance du Hub (clés → libellés)
const EF_DRIVER = { macro: "Macro", pos: "Positionnement", risk: "Régime de risque", flow: "Flux", trend: "Tendance", seas: "Saisonnalité", cot: "COT", crowd: "Foule", gdp: "PIB", growth_surp: "Surprise croiss.",
  cpi: "CPI", inf_surp: "Surprise infl.", jobs: "Emploi", m1_rev: "Révision M1", cb_signal: "Banque centrale", carry: "Carry",
  yield_slope: "Pente des taux", fx_factor: "Facteur FX", ml_signal: "ML", fair_value: "Juste valeur", decote_21j: "Décote 21 j",
  pos_cftc: "Position CFTC", mom: "Momentum", regime: "Régime", fincond: "Cond. financières", liquidite: "Liquidité",
  croissance: "Croissance", inflation: "Inflation", emploi: "Emploi", ton_bc: "Ton BC", taux_reels: "Taux réels" };
const EF_CLASS = { fx_major: "FX majeure", fx_cross: "FX croisée", index: "Indice", commodity: "Matière", crypto: "Crypto" };
const EV_CLS = { SAFE: "", CAUTION: "warn", DANGER: "neg" };
const ELSM_PIL = ["Inflation", "Croissance", "Emploi", "Taux", "Confiance"];
const sgn = (v, d = 2) => (v == null ? "—" : `<span class="${sign(v)}">${v > 0 ? "+" : ""}${num(v, d)}</span>`);
const delta = (v) => (v == null || v === 0 ? `<span class="faint">0</span>` : sgn(v, 0));
const SIG = (v) => (v > 0 ? `<span class="badge pos">long</span>` : v < 0 ? `<span class="badge neg">short</span>` : `<span class="faint">—</span>`);
const MACRO_TABS = [["theses", "Thèses"], ["recherche", "Analyse"], ["memoire", "Briefs et BC"]];
// sous-pages de l'onglet Analyses (barre secondaire) : routine du matin, daily, weekly, fil des analyses, bilan
const MR_SEG = [["analyses", "Ce matin"], ["daily", "Daily"], ["weekly", "Weekly"], ["fil", "Fil des analyses"], ["bilan", "Bilan"]];
// rapport du Hub rangé sous Daily macro ; fil des analyses et guide de lecture rangés sous Thèses (vue unique)
// le scoreboard vit dans le desk (rail « Zones monétaires ») ; le détail des modèles reste sous #macro/modeles
const MACRO_HIDDEN = { research: "recherche" };
// anciennes adresses de l'onglet Recherche (#recherche/veille…) et du Desk, passé dans Trading
// vues retirées le 2026-12-11 (analyses, daily, weekly, news et calendrier : le Hub les porte) → Thèses
const MACRO_LEGACY = { veille: "theses", alertes: "theses", scoreboard: "theses", analyses: "theses", daily: "theses", weekly: "theses",
  fil: "theses", bilan: "theses", news: "theses", hubdaily: "theses", guide: "theses", modeles: "theses" };

const TR_CLASS = { fx: "FX", index: "Indice", indices: "Indice", commodity: "Matière", commodities: "Matière", rates: "Taux", crypto: "Crypto" };
// Tendance du Hub : score global −100..+100 et ses quatre piliers, valeurs telles quelles (bande neutre ±20)
function trendTable(tr) {
  const pil = (tr.pillars || []).map((p) => [p.id, p.label]);
  return table(["Actif", "Lecture", ">Global", ">Δ 5 j", ...pil.map(([, l]) => `>${l}`), "Quadrant", ">Accords"], (tr.rows || []).map((x) => `<tr>
    <td class="nowrap"><b>${esc(x.symbol)}</b><div class="meta">${esc(x.name || "")} · ${esc(TR_CLASS[x.cls] || x.cls || "")}</div></td>
    <td><span class="bias ${BIAS_CLS(x.verdict)}">${esc(x.verdict || "—")}</span></td>
    <td class="r ${sign(x.global)}"><b>${signed(x.global, 0)}</b></td><td class="r">${sgn(x.d5, 1)}</td>
    ${pil.map(([id]) => `<td class="r">${x.pillars?.[id] == null ? '<span class="faint">—</span>' : sgn(x.pillars[id], 0)}</td>`).join("")}
    <td>${esc(x.quadrant || "—")}</td><td class="r muted">${x.n_agree == null ? "—" : `${int(x.n_agree)}/4`}</td></tr>`), "Tendance indisponible.");
}

// ── Daily macro : structure d'analyse (synthèse → marchés → taux → corrélations → lecture → agenda) ─────────
// Chaque bloc n'apparaît que si le Hub fournit sa donnée ce jour-là ; chiffres repris tels quels.
// Infobulles : tout élément [data-tip] (texte échappé, affiché par textContent).
function ensureTip() {
  if (document.getElementById("ho-tip")) return;
  const tip = document.createElement("div");
  tip.id = "ho-tip";
  tip.className = "ho-tip";
  document.body.appendChild(tip);
  const move = (e) => {
    const t = e.target.closest && e.target.closest("[data-tip]");
    if (!t) { tip.style.display = "none"; return; }
    tip.textContent = t.getAttribute("data-tip");
    tip.style.display = "block";
    const r = tip.getBoundingClientRect();
    tip.style.left = `${Math.min(innerWidth - r.width - 8, e.clientX + 14)}px`;
    tip.style.top = `${Math.max(8, e.clientY - r.height - 12)}px`;
  };
  document.addEventListener("mousemove", move, { passive: true });
  document.addEventListener("scroll", () => { tip.style.display = "none"; }, { passive: true });
}

const MV_CLASSES = [
  ["fx", "Devises", (n) => /^[A-Z]{3}\/[A-Z]{3}$/.test(n) || n === "DXY"],
  ["taux", "Taux et crédit", (n) => /bond|UST|TLT|MOVE/i.test(n)],
  ["mat", "Matières", (n) => /gold|silver|copper|platinum|brent|wti|gas|oil|rbob|corn|wheat/i.test(n)],
  ["crypto", "Crypto", (n) => /bitcoin|ether/i.test(n)],
  ["vol", "Volatilité", (n) => /^VIX/.test(n)],
  ["actions", "Actions", () => true],
];
const mvClass = (n) => MV_CLASSES.find(([, , f]) => f(n))[0];

function mvChart(movers, cls, metric) {
  let rows = movers.filter((x) => cls === "all" || mvClass(x.name) === cls);
  const val = (x) => (metric === "z" ? x.z : x.pct);
  rows = rows.slice().sort((a, b) => Math.abs(val(b)) - Math.abs(val(a))).slice(0, cls === "all" ? 18 : 24);
  if (!rows.length) return '<div class="empty">Rien dans cette classe.</div>';
  const m = Math.max(metric === "z" ? 2 : 0.5, ...rows.map((x) => Math.abs(val(x))));
  return `<div class="mvx">${rows.map((x) => {
    const v = val(x), w = (Math.abs(v) / m) * 50;
    return `<div class="mvx-row" data-tip="${esc(`${x.name} · ${signed(x.pct, 2)} % · ${signed(x.z, 2)} σ`)}">
      <span class="mvx-name">${esc(x.name)}</span>
      <span class="mvx-track"><i class="${v >= 0 ? "pos" : "neg"}" style="${v >= 0 ? "left:50%" : "right:50%"};width:${w.toFixed(1)}%"></i></span>
      <span class="mvx-val ${sign(v)}">${metric === "z" ? `${signed(v, 1)} σ` : `${signed(v, 2)} %`}</span></div>`;
  }).join("")}</div>`;
}

function hbars(entries, { unit = "", digits = 2, tip = (k, v) => `${k} · ${signed(v, digits)} ${unit}` } = {}) {
  if (!entries.length) return "";
  const m = Math.max(...entries.map(([, v]) => Math.abs(v || 0))) || 1;
  return `<div class="hb">${entries.map(([k, v]) => `<div class="hb-row" data-tip="${esc(tip(k, v))}">
    <span class="hb-k">${esc(k)}</span><span class="hb-track"><i class="${v >= 0 ? "pos" : "neg"}" style="${v >= 0 ? "left:50%" : "right:50%"};width:${((Math.abs(v || 0) / m) * 50).toFixed(1)}%"></i></span>
    <span class="hb-v ${sign(v)}">${signed(v, digits)}${unit ? ` ${esc(unit)}` : ""}</span></div>`).join("")}</div>`;
}

function regimeCard(a) {
  const p = a.posture, R = a.regimes;
  if (!p && !R) return "";
  const rb = p && p.risk_bias != null ? Math.max(-1, Math.min(1, p.risk_bias)) : null;
  return `<div class="dm-panel dm-regime">
    <div class="dm-ptitle">Régime de marché <span>M2${p && p.asof ? ` · ${esc(p.asof)}` : ""}</span></div>
    ${p ? `<div class="rg-posture ${BIAS_CLS(/on/i.test(p.posture || "") ? "long" : /off/i.test(p.posture || "") ? "short" : "")}">${esc(p.posture || "—")}</div>` : ""}
    ${rb != null ? `<div class="rg-gauge" data-tip="${esc(`biais de risque ${signed(p.risk_bias, 3)} (−1 refuges · +1 risque)`)}">
      <span>refuges</span><div class="rg-track"><i style="left:${((rb + 1) / 2) * 100}%"></i></div><span>risque</span></div>` : ""}
    ${R ? `<div class="rg-list">${Object.entries(R).map(([k, r]) => {
      const lab = r.zone || k.replace(/^Indice Devise\s*/, "");
      return `<div class="rg-row" data-tip="${esc(`${k} · ${r.regime} · on ${pct(r.p_on, 0)} · neutre ${pct(r.p_neut, 0)} · off ${pct(r.p_off, 0)}`)}">
        <span class="rg-k">${esc(lab)}</span>
        <span class="rg-bar"><i class="on" style="width:${(r.p_on || 0) * 100}%"></i><i class="ne" style="width:${(r.p_neut || 0) * 100}%"></i><i class="off" style="width:${(r.p_off || 0) * 100}%"></i></span>
        <span class="rg-r ${/on/i.test(r.regime) ? "pos" : /off/i.test(r.regime) ? "neg" : ""}">${esc(r.regime || "")}</span></div>`;
    }).join("")}</div><div class="rg-legend"><span><i class="on"></i>risk-on</span><span><i class="ne"></i>neutre</span><span><i class="off"></i>risk-off</span></div>` : ""}
  </div>`;
}

function kpiStrip(a) {
  const rc = a.rates_context || {}, out = [];
  const ctx = (k, label) => { const r = rc[k]; if (r && r.last != null) out.push([label, `${num(r.last, 2)} %`, r.pctile != null ? `percentile ${num(r.pctile, 0)} depuis ${esc(String(r.since || "").slice(0, 4))}` : "", `${k} · dernier ${r.last} au ${r.date} · max ${r.max} le ${r.max_date}`]); };
  ctx("UST 10Y", "US 10 ans"); ctx("2s10s", "Pente 2s10s"); ctx("TIPS 10Y real", "Taux réel 10 ans");
  const c = a.cpi_last; if (c) out.push(["Inflation sous-jacente", `${signed(c.core_mom, 2)} % m/m`, `globale ${signed(c.headline_mom, 2)} % · ${esc(String(c.month || "").slice(0, 7))}`, "CPI US, dernier mois publié"]);
  const l = a.net_liquidity_tn; if (l) out.push(["Liquidité nette Fed", `${num(l.last, 2)} Tn$`, `${signed(l.chg_13w_bn, 1)} Md$ sur 13 sem.`, `au ${l.date}`]);
  const sb = a.stock_bond_corr_63d; if (sb) out.push(["Corr. actions / obligations", num(sb.last, 2), `il y a 1 mois ${num(sb["1m_ago"], 2)} · 1 an ${num(sb["1y_ago"], 2)}`, `63 j · positive ${num(sb.share_positive_since_2016_pct, 0)} % du temps depuis 2016`]);
  const o = a.oil_physical_premium; if (o && o.brent_dated_eia != null) out.push(["Brent daté (EIA)", `${num(o.brent_dated_eia, 2)} $`, `future le même jour ${num(o.brent_fut_same_day, 2)} $`, `au ${o.brent_dated_date}`]);
  if (!out.length) return "";
  return `<div class="dm-kpis">${out.map(([k, v, sub, tip]) => `<div class="dm-kpi" data-tip="${esc(tip)}"><span>${esc(k)}</span><b>${v}</b><em>${sub}</em></div>`).join("")}</div>`;
}

function leadTiles(t, refs) {
  // tableau « Actif · Clôture · Séance · Depuis janvier » → tuiles ; reconnu par ses en-têtes
  const H = t.headers.map((h) => String(h));
  const iS = H.findIndex((h) => /s[ée]ance|jour|var/i.test(h)), iY = H.findIndex((h) => /janvier|ytd|depuis/i.test(h)), iC = H.findIndex((h) => /cl[ôo]ture|niveau|dernier/i.test(h));
  if (iS < 0) return dmTable(t, refs);
  const tone = (s) => (/^[+]/.test(String(s).replace(/`/g, "").trim()) ? "pos" : /^[-−]/.test(String(s).replace(/`/g, "").trim()) ? "neg" : "");
  return `<div class="dm-tiles">${t.rows.map((r) => `<div class="dm-tile">
    <span class="dm-tile-k">${mdInline(r[0], refs)}</span>
    ${iC >= 0 ? `<b>${mdInline(r[iC], refs)}</b>` : ""}
    <span class="dm-tile-v ${tone(r[iS])}">${mdInline(r[iS], refs)}<em>séance</em></span>
    ${iY >= 0 ? `<span class="dm-tile-y ${tone(r[iY])}">${mdInline(r[iY], refs)}<em>depuis janvier</em></span>` : ""}</div>`).join("")}</div>`;
}

function keyPoints(lead, refs) {
  // « L'essentiel » : chaque titre en gras ouvre un point clé numéroté
  const txt = (lead.callouts || []).join("\n");
  const parts = txt.replace(/(^|[.!?»)\]]\s+)\*\*/g, "$1\u0000**").split("\u0000").map((x) => x.trim()).filter(Boolean);
  if (parts.length < 2) return `<div class="dm-text">${mdBlock(txt, refs)}</div>`;
  return `<ol class="kp">${parts.map((p) => {
    const m = p.match(/^\*\*(.+?)\*\*\s*[:.]?\s*([\s\S]*)$/);
    return `<li><b>${mdInline(m ? m[1] : "", refs)}</b>${m ? `<p>${mdInline(m[2], refs)}</p>` : mdBlock(p, refs)}</li>`;
  }).join("")}</ol>`;
}

function curvePanel(a, c) {
  if (!c || !c.end) return "";
  const keys = Object.keys(c.end), w = 320, h = 178, pad = 26, base0 = h - 38;
  const all = keys.flatMap((k) => [c.end[k], (c.base || {})[k]]).filter((v) => v != null);
  const lo = Math.min(...all) - 0.04, hi = Math.max(...all) + 0.04;
  const X = (i) => pad + (i / (keys.length - 1)) * (w - 2 * pad), Y = (v) => 20 + (h - 84) * (1 - (v - lo) / (hi - lo));
  const poly = (o) => keys.map((k, i) => (o[k] == null ? null : `${X(i).toFixed(1)},${Y(o[k]).toFixed(1)}`)).filter(Boolean).join(" ");
  const ch = c.chg_bp || {}, mc = Math.max(1, ...keys.map((k) => Math.abs(ch[k] || 0)));
  return `<div class="dm-panel"><div class="dm-ptitle">Courbe des taux US <span>${esc(c.base_date || "")} → ${esc(c.end_date || "")}</span></div>
    <svg class="curve2" viewBox="0 0 ${w} ${h}" width="100%" role="img" aria-label="Courbe des taux US">
      ${c.base ? `<polyline fill="none" stroke="var(--faint)" stroke-width="1.2" stroke-dasharray="3 3" points="${poly(c.base)}"/>` : ""}
      <polyline fill="none" stroke="var(--ink)" stroke-width="2" points="${poly(c.end)}"/>
      <line x1="${pad - 12}" x2="${w - pad + 12}" y1="${base0}" y2="${base0}" stroke="var(--line)"/>
      ${keys.map((k, i) => {
        const v = ch[k] || 0, bh = (Math.abs(v) / mc) * 13;
        return `<g data-tip="${esc(`${k} · ${c.end[k]} % · ${signed(ch[k], 0)} pb (base ${(c.base || {})[k] ?? "—"} %)`)}">
          <rect x="${X(i) - 16}" y="0" width="32" height="${h}" fill="transparent"/>
          <circle cx="${X(i)}" cy="${Y(c.end[k])}" r="3.4" fill="var(--ink)"/>
          <text x="${X(i)}" y="${Y(c.end[k]) - 8}" text-anchor="middle" class="cv-v">${num(c.end[k], 2)}</text>
          <rect x="${X(i) - 6}" y="${v >= 0 ? base0 - bh : base0}" width="12" height="${Math.max(1, bh)}" fill="${v >= 0 ? "var(--pos)" : "var(--neg)"}"/>
          <text x="${X(i)}" y="${h - 14}" text-anchor="middle" class="cv-k">${esc(k.replace("US ", ""))}</text>
          <text x="${X(i)}" y="${h - 2}" text-anchor="middle" class="cv-k ${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${signed(ch[k], 0)}</text></g>`;
      }).join("")}
    </svg><div class="dm-legend"><span><i class="ln"></i>${esc(c.end_date || "fin")}</span><span><i class="ln dash"></i>${esc(c.base_date || "base")}</span><span><i class="sq"></i>variation (pb)</span></div></div>`;
}
function decompPanel(a) {
  const d = a.decomposition_bp;
  if (!d) return "";
  const rows = Object.entries(d), m = Math.max(1, ...rows.flatMap(([, v]) => [v.nominal, v.real, v.breakeven].map((x) => Math.abs(x || 0))));
  const bar = (v, cls, lab, k) => `<div class="dc-b" data-tip="${esc(`${k} · ${lab} ${signed(v, 0)} pb`)}"><span>${esc(lab)}</span><span class="dc-track"><i class="${cls} ${v >= 0 ? "up" : "dn"}" style="${v >= 0 ? "left:50%" : "right:50%"};width:${((Math.abs(v || 0) / m) * 50).toFixed(1)}%"></i></span><b class="${sign(v)}">${signed(v, 0)}</b></div>`;
  return `<div class="dm-panel"><div class="dm-ptitle">Nominal = réel + inflation anticipée <span>pb</span></div>
    ${rows.map(([k, v]) => `<div class="dc"><div class="dc-k">${esc(k)}</div>${bar(v.nominal, "nom", "nominal", k)}${bar(v.real, "rea", "réel", k)}${bar(v.breakeven, "bei", "point mort", k)}</div>`).join("")}</div>`;
}

function ratesContext(a) {
  const rc = a.rates_context;
  if (!rc) return "";
  return `<div class="dm-panel"><div class="dm-ptitle">Niveaux dans l'histoire <span>percentile depuis le début de la série</span></div>
    <div class="pc">${Object.entries(rc).map(([k, r]) => `<div class="pc-row" data-tip="${esc(`${k} · ${r.last} au ${r.date} · max ${r.max} le ${r.max_date} · dernier niveau plus haut ${r.last_time_higher || "—"}`)}">
      <span class="pc-k">${esc(k)}</span><span class="pc-v">${num(r.last, 2)}</span>
      <span class="pc-track"><i style="left:${Math.max(0, Math.min(100, r.pctile || 0))}%" class="${(r.pctile || 0) >= 90 ? "hi" : (r.pctile || 0) <= 10 ? "lo" : ""}"></i></span>
      <span class="pc-p">${num(r.pctile, 0)}<em>e</em></span></div>`).join("")}</div></div>`;
}

function corrPanel(a) {
  const cc = a.cross_correlations;
  if (!cc) return "";
  const X = (v) => ((Math.max(-1, Math.min(1, v || 0)) + 1) / 2) * 100;
  return `<div class="dm-panel"><div class="dm-ptitle">Corrélations croisées <span>26 sem. · 52 sem. · 5 ans</span></div>
    <div class="cc">${Object.entries(cc).map(([k, r]) => `<div class="cc-row" data-tip="${esc(`${k} · 26 sem. ${num(r.corr_26w, 2)} · 52 sem. ${num(r.corr_52w, 2)} · 5 ans ${num(r.corr_5y, 2)} · bêta 26 sem. ${num(r.beta_x_on_y_26w, 3)} (${r.unit || ""})`)}">
      <span class="cc-k">${esc(k)}</span><span class="cc-track"><b></b>
        <i class="y5" style="left:${X(r.corr_5y)}%"></i><i class="w52" style="left:${X(r.corr_52w)}%"></i><i class="w26 ${(r.corr_26w || 0) >= 0 ? "pos" : "neg"}" style="left:${X(r.corr_26w)}%"></i></span>
      <span class="cc-v ${sign(r.corr_26w)}">${num(r.corr_26w, 2)}</span></div>`).join("")}</div>
    <div class="dm-legend"><span><i class="dot"></i>26 sem.</span><span><i class="dot hollow"></i>52 sem.</span><span><i class="dot sqr"></i>5 ans</span><span>−1 · 0 · +1</span></div></div>`;
}

const SEAS_LABEL = { next_2w_all: "2 semaines · tout l'historique", next_2w_last20y: "2 semaines · 20 ans", to_year_end_all: "fin d'année · tout", to_year_end_midterm: "fin d'année · années de mi-mandat" };
function seasChart(se, h) {
  const rows = Object.entries(se.assets).map(([k, v]) => [k, v[h]]).filter(([, v]) => v && v.hit_rate_pct != null);
  if (!rows.length) return '<div class="empty">—</div>';
  return `<div class="ss">${rows.map(([k, v]) => `<div class="ss-row" data-tip="${esc(`${k} · ${SEAS_LABEL[h] || h} · moyenne ${signed(v.mean, 2)} % · médiane ${signed(v.median, 2)} % · ${v.hit_rate_pct} % de hausses sur ${v.n} ans (${v.first_year}–${v.last_year}) · t ${num(v.t_stat, 2)}`)}">
    <span class="ss-k">${esc(k)}</span><span class="ss-track"><b></b><i class="${v.hit_rate_pct >= 50 ? "pos" : "neg"}" style="width:${v.hit_rate_pct}%"></i></span>
    <span class="ss-h">${num(v.hit_rate_pct, 0)} %</span><span class="ss-m ${sign(v.mean)}">${signed(v.mean, 2)} %</span></div>`).join("")}</div>`;
}
function seasPanel(a) {
  const se = a.seasonality;
  if (!se || !se.assets) return "";
  const hs = [...new Set(Object.values(se.assets).flatMap((v) => Object.keys(v)))];
  const cur = hs.includes(S.dmSeas) ? S.dmSeas : hs[0];
  return `<div class="dm-panel"><div class="dm-ptitle">Saisonnalité <span>${se.window_2w ? `fenêtre ${esc(se.window_2w.join(" → "))}` : ""}</span></div>
    <div class="seg" data-seg="seas">${hs.map((h) => `<button class="${h === cur ? "on" : ""}" data-val="${esc(h)}">${esc(SEAS_LABEL[h] || h)}</button>`).join("")}</div>
    <div data-slot="seas">${seasChart(se, cur)}</div>
    <div class="dm-legend"><span>barre : part des années en hausse (ligne = 50 %)</span><span>à droite : rendement moyen</span></div></div>`;
}

function extremePanel(a) {
  const ex = a.extreme_move_study;
  if (!ex || !Object.keys(ex).length) return "";
  return `<div class="dm-panel dm-wide"><div class="dm-ptitle">Après un mouvement extrême <span>ce qui a suivi historiquement</span></div>
    <div class="xm">${Object.entries(ex).map(([k, st]) => `<div class="xm-card"><div class="xm-h"><b>${esc(k)}</b><span>seuil ${signed(st.threshold_pct, 2)} % · ${int(st.n_raw_hits)} cas</span></div>
      ${Object.entries(st).filter(([, v]) => v && typeof v === "object").map(([hz, v]) => `<div class="xm-row" data-tip="${esc(`${k} · ${hz.replace("fwd_", "")} · moyenne ${signed(v.mean, 2)} % · médiane ${signed(v.median, 2)} % · ${v.hit_rate_pct} % positifs · n ${v.n} · t ${num(v.t_stat, 2)}`)}">
        <span>${esc(hz.replace("fwd_", "+").replace("d", " j"))}</span><span class="xm-track"><i class="${(v.mean || 0) >= 0 ? "pos" : "neg"}" style="width:${Math.min(100, v.hit_rate_pct || 0)}%"></i></span>
        <b class="${sign(v.mean)}">${signed(v.mean, 2)} %</b></div>`).join("")}</div>`).join("")}</div></div>`;
}

function dmTimeline(t, refs) {
  return `<ol class="tl">${t.rows.map((r) => `<li><span class="tl-t">${mdInline(r[0], refs)}</span><div class="tl-b">
    <div class="tl-h">${mdInline(r[1] || "", refs)}</div>${r.slice(2).filter((c) => String(c || "").trim() && String(c).trim() !== "—").map((c, i) => `<div class="tl-d"><em>${mdInline(t.headers[i + 2] || "", refs)}</em> ${mdInline(c, refs)}</div>`).join("")}</div></li>`).join("")}</ol>`;
}
function dmRisks(t, refs) {
  const iP = t.headers.findIndex((h) => /probabilit/i.test(h));
  return `<div class="rk">${t.rows.map((r) => {
    const p = String(r[iP] || "");
    const lvl = /[ée]lev|haute|forte|high/i.test(p) ? "neg" : /moyen|mod[ée]r|medium/i.test(p) ? "warn" : "";
    return `<div class="rk-card ${lvl ? `rk-${lvl}` : ""}"><div class="rk-h"><b>${mdInline(r[0], refs)}</b>${iP >= 0 ? `<span class="badge ${lvl}">${mdInline(p, refs)}</span>` : ""}</div>
      ${r.map((c, i) => (i === 0 || i === iP || !String(c || "").trim() ? "" : `<div class="rk-d"><em>${mdInline(t.headers[i], refs)}</em>${mdInline(c, refs)}</div>`)).join("")}</div>`;
  }).join("")}</div>`;
}
// Tableau d'une section : chronologie / agenda → frise ; risques (Risque · Probabilité …) → cartes ; sinon tableau
const dmSmartTable = (t, refs) => (/heure|date/i.test(t.headers[0] || "") && t.headers.length >= 2 ? dmTimeline(t, refs)
  : /risque/i.test(t.headers[0] || "") && t.headers.some((h) => /probabilit/i.test(h)) ? dmRisks(t, refs) : dmTable(t, refs));

function readCard(sec, refs, featured = false) {
  const paras = sec.paragraphs || [], tables = sec.tables || [];
  const first = paras[0] || (sec.callouts || [])[0] || "";
  const rest = [...(sec.callouts || []).slice(paras.length ? 0 : 1).map((c) => `<div class="dm-callout">${mdBlock(c, refs)}</div>`),
    ...paras.slice(1).map((p) => `<div class="dm-text">${mdBlock(p, refs)}</div>`), ...tables.map((t) => dmSmartTable(t, refs)),
    ...(sec.subsections || []).map((s) => `<div class="dm-sub"><h4>${mdInline(s.title || "", refs)}</h4>${(s.paragraphs || []).map((p) => `<div class="dm-text">${mdBlock(p, refs)}</div>`).join("")}${(s.tables || []).map((t) => dmSmartTable(t, refs)).join("")}</div>`),
    ...(sec.sources_notes || []).map((n) => `<div class="dm-note">${mdInline(n, refs)}</div>`)].join("");
  const title = String(sec.title || "").replace(/^Th[eè]me du jour\s*:\s*/i, "");
  return `<article class="rd ${featured ? "rd-feat" : ""}">
    <div class="rd-eyebrow">${featured ? "Thème du jour" : `Section ${int(sec.number)}`}</div>
    <h4>${mdInline(title, refs)}</h4>
    ${first ? `<div class="rd-lead">${mdBlock(first, refs)}</div>` : ""}
    ${rest ? (featured || !first ? rest : `<details class="rd-more"><summary>Lire la suite</summary>${rest}</details>`) : ""}</article>`;
}

function dailyMacro(g) {
  const secs = g.sections || [], a = g.analytics || {}, refs = g.refs;
  const find = (re) => secs.find((s) => re.test(s.title || ""));
  const lead = find(/essentiel|en bref|synth[eè]se/i) || secs[0];
  const agenda = find(/agenda|calendrier/i), risks = find(/risque/i), seance = find(/s[ée]ance|en chiffres/i), sources = find(/^sources|r[ée]f[ée]rences/i);
  const theme = find(/th[eè]me du jour/i), thesesSec = find(/th[eè]ses/i);
  const used = new Set([lead, agenda, risks, seance, sources, theme, thesesSec].filter(Boolean));
  const narrative = secs.filter((s) => !used.has(s));
  const opts = (g.available_dates || []).map((x) => `<option value="${esc(x)}" ${x === g.date ? "selected" : ""}>${esc(new Date(x).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }))}</option>`).join("");
  const leadTables = lead ? (lead.tables || []) : [];
  const tilesT = leadTables.find((t) => t.headers.some((h) => /s[ée]ance/i.test(h)));
  const movers = g.movers || [];
  const classes = MV_CLASSES.filter(([k]) => movers.some((x) => mvClass(x.name) === k));
  const cls = S.dmCls && (S.dmCls === "all" || classes.some(([k]) => k === S.dmCls)) ? S.dmCls : "all";
  const metric = S.dmMetric || "z";
  const fx = a.fx_vs_usd_pct ? Object.entries(a.fx_vs_usd_pct).sort((x, y) => y[1] - x[1]) : [];
  const g10 = a.global_10y_last ? Object.entries(a.global_10y_last).map(([k, v]) => [k, v.value, v.date]) : [];
  const section = (title, sub, body) => (body.trim() ? `<section class="dm-block"><div class="dm-h"><h4>${esc(title)}</h4><span>${esc(sub)}</span></div>${body}</section>` : "");

  return `<section class="dm dm2">
    <header class="dm-head">
      <div><div class="dm-eyebrow">Daily macro · Horacle Hub${g.window ? ` · ${esc(g.window.mode === "daily" ? "séance du" : "fenêtre")} ${esc(g.window.end || "")}` : ""}</div><h3>${esc(g.title || "Daily macro")}</h3><p>${esc(g.subtitle || "")}</p></div>
      <label class="dm-date"><span>Édition</span><select class="input" id="dm-date">${opts}</select></label>
    </header>
    <div class="dm-body">
      <div class="dm-synth">
        <div class="dm-panel dm-essentiel"><div class="dm-ptitle">L'essentiel</div>${lead ? keyPoints(lead, refs) : ""}
          ${leadTables.filter((t) => t !== tilesT).map((t) => `<div class="dm-ptitle sub">Positions du jour</div>${dmTable(t, refs)}`).join("")}</div>
        ${regimeCard(a)}
      </div>
      ${tilesT ? leadTiles(tilesT, refs) : ""}
      ${kpiStrip(a)}
      ${section("Marchés", "plus forts écarts de la séance · survoler pour le détail", `
        <div class="dm-grid2">
          <div class="dm-panel"><div class="dm-ptitle">Écarts de la séance</div>
            <div class="seg-row"><div class="seg" data-seg="cls"><button class="${cls === "all" ? "on" : ""}" data-val="all">Tout</button>${classes.map(([k, l]) => `<button class="${cls === k ? "on" : ""}" data-val="${k}">${esc(l)}</button>`).join("")}</div>
              <div class="seg" data-seg="metric"><button class="${metric === "z" ? "on" : ""}" data-val="z">z-score</button><button class="${metric === "pct" ? "on" : ""}" data-val="pct">variation %</button></div></div>
            <div data-slot="movers">${mvChart(movers, cls, metric)}</div>
            ${seance && (seance.paragraphs || []).length ? `<div class="dm-note-box">${(seance.paragraphs || []).map((p) => mdBlock(p, refs)).join("")}</div>` : ""}</div>
          <div class="dm-stack">
            ${fx.length ? `<div class="dm-panel"><div class="dm-ptitle">Devises contre dollar <span>% sur la fenêtre</span></div>${hbars(fx, { unit: "%", digits: 2 })}</div>` : ""}
            ${g10.length ? `<div class="dm-panel"><div class="dm-ptitle">Taux à 10 ans dans le monde <span>%</span></div>
              <div class="g10">${g10.map(([k, v, dt]) => `<div class="g10-row" data-tip="${esc(`${k} · ${v} % au ${dt}`)}"><span>${esc(k)}</span><span class="g10-track"><i style="width:${(v / Math.max(...g10.map((x) => x[1]))) * 100}%"></i></span><b>${num(v, 2)}</b></div>`).join("")}</div></div>` : ""}
          </div>
        </div>`)}
      ${section("Taux", "courbe, décomposition et niveaux historiques", `<div class="dm-grid3">${curvePanel(a, g.ust_curve)}${decompPanel(a)}${ratesContext(a)}</div>`)}
      ${section("Corrélations et saisonnalité", "relations entre actifs et tendances calendaires", `<div class="dm-grid2">${corrPanel(a)}${seasPanel(a)}</div>${extremePanel(a)}`)}
      ${section("Lecture du jour", "analyse du Hub", `${theme ? readCard(theme, refs, true) : ""}<div class="rd-grid">${narrative.map((s) => readCard(s, refs)).join("")}${thesesSec ? readCard(thesesSec, refs) : ""}</div>`)}
      ${section("Agenda et risques", "ce qui peut faire bouger la journée", `<div class="dm-grid2">
        ${agenda ? `<div class="dm-panel"><div class="dm-ptitle">${mdInline(agenda.title, refs)}</div>${(agenda.tables || []).map((t) => dmSmartTable(t, refs)).join("")}</div>` : ""}
        ${risks ? `<div class="dm-panel"><div class="dm-ptitle">${mdInline(risks.title, refs)}</div>${(risks.tables || []).map((t) => dmSmartTable(t, refs)).join("")}</div>` : ""}</div>`)}
      ${sources ? `<details class="dm-sources"><summary>${mdInline(sources.title, refs)} · ${int(Object.keys(S.refOrder || {}).length)} références citées</summary>${(sources.tables || []).map((t) => dmTable(t, refs)).join("")}${(sources.paragraphs || []).map((p) => `<div class="dm-note">${mdInline(p, refs)}</div>`).join("")}</details>` : ""}
    </div></section>`;
}

function bindDaily(root, g) {
  ensureTip();
  root.querySelectorAll(".seg[data-seg]").forEach((seg) => {
    seg.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-val]");
      if (!b) return;
      seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
      const kind = seg.dataset.seg, v = b.dataset.val;
      if (kind === "cls") S.dmCls = v;
      if (kind === "metric") S.dmMetric = v;
      if (kind === "seas") { S.dmSeas = v; const slot = root.querySelector('[data-slot="seas"]'); if (slot) slot.innerHTML = seasChart(g.analytics.seasonality, v); return; }
      const slot = root.querySelector('[data-slot="movers"]');
      if (slot) slot.innerHTML = mvChart(g.movers || [], S.dmCls || "all", S.dmMetric || "z");
    });
  });
}

// ── Desk macro : les limites de risque (doctrine générale §5.5) appliquées aux données du jour ────────────────────
// Six étapes : analyse → thèses → niveaux et checklist → exécution (journal) → suivi → clôture.
const fmtH = (h) => (h == null ? "—" : h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : `${num(h, h < 10 ? 1 : 0)} h`);
const ageTxt = (h) => (h == null ? "date absente" : h < 1 / 60 ? "à l'instant" : h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${num(h, h < 10 ? 1 : 0)} h` : `${Math.round(h / 24)} j`);
const okBadge = (ok) => (ok === true ? `<span class="badge pos">oui</span>` : ok === false ? `<span class="badge neg">non</span>` : `<span class="badge warn">?</span>`);
const dirBadge = (d) => `<span class="badge ${d === "long" ? "pos" : "neg"}">${d === "long" ? "achat" : "vente"}</span>`;
const pairTxt = (s) => (s && s.length === 6 ? `${s.slice(0, 3)}/${s.slice(3)}` : s || "");
const IMPACT = { red: "neg", ora: "warn" };
const EXIT_REASONS = ["stop", "objectif 1", "objectif 2", "invalidation macro", "signal inversé", "durée maximale", "décision manuelle"];

function deskStamp(d) {
  return JSON.stringify([d.plan, d.account, d.candidates, d.theses.map((t) => [t.id, t.price, t.checklist.ok, t.size.lots]),
    d.positions.map((p) => [p.id, p.price, p.stop, p.flags]), d.journal.map((t) => t.id), d.agenda.map((e) => e.event + e.date),
    d.freshness.map((f) => f.at), d.alerts.length]);
}

function deskFresh(d) {
  const stale = d.freshness.filter((f) => f.stale);
  return `<div class="dk-fresh">${d.freshness.map((f) => `<span class="dk-src ${f.stale ? "stale" : ""}" title="${esc(f.note || f.at || "")}">
      <b>${esc(f.name)}</b>${f.read ? "lu" : "daté"} ${esc(ageTxt(f.age_h))}${f.empty ? " · vide" : f.stale ? " · périmé" : ""}
      ${f.stale && f.model ? btn("Recalculer", { act: "hub-refresh", model: f.model }, "btn-ghost btn-xs") : ""}</span>`).join("")}</div>
    ${stale.length ? `<div class="note note-warn">${stale.length} source${stale.length > 1 ? "s" : ""} au-delà de ${num(d.plan.fraicheur_max_h, 0)} h : vérifier avant toute décision.</div>` : ""}`;
}

function deskAccount(d) {
  const a = d.account, p = d.plan;
  return kpis([
    ["Capital", `${num(a.equity, 0)} €`, `plan ${num(a.capital_plan, 0)} € + journal`],
    ["P&L journal", `<span class="${sign(a.pnl)}">${signed(a.pnl, 0)} €</span>`, `${int(d.stats.n)} trade${d.stats.n > 1 ? "s" : ""} clos`],
    ["Drawdown", `<span class="${a.dd_pct < 0 ? "neg" : ""}">${num(a.dd_pct, 1)} %</span>`, a.breaker ? `<span class="neg">disjoncteur : taille ÷ 2</span>` : `disjoncteur à −${num(p.disjoncteur_dd_pct, 0)} %`],
    ["Risque par trade", `${num(a.risk_eur, 0)} €`, `${num(a.risk_pct, 2)} % du capital`],
    ["Risque ouvert", `<span class="${a.open_risk_eur > a.open_risk_max_eur ? "neg" : ""}">${num(a.open_risk_eur, 0)} €</span>`, `max ${num(a.open_risk_max_eur, 0)} € · ${int(a.n_open)}/${int(a.positions_max)} positions`],
  ], "kpi-grid-5");
}

function candTable(d) {
  return table(["Paire", "Biais", ">Score", ">Δ 1 j", ">Δ 1 sem.", "Moteurs", "Prochain événement", "État"], d.candidates.map((x) => {
    const ev = x.next_event || {};
    return `<tr><td class="nowrap"><b>${esc(pairTxt(x.symbol))}</b>${x.validated ? ` <span class="badge ink">validé</span>` : ""}</td>
      <td><span class="bias ${BIAS_CLS(x.bias)}">${esc(x.bias || "—")}</span></td>
      <td class="r ${sign(x.score)}"><b>${signed(x.score, 0)}</b></td><td class="r">${delta(x.d1)}</td><td class="r">${delta(x.d1w)}</td>
      <td><div class="drvs">${(x.drivers || []).map(([k, v]) => `<span class="drv"><i>${esc(EF_DRIVER[k] || k)}</i>${sgn(v)}</span>`).join("") || '<span class="faint">—</span>'}</div></td>
      <td class="nowrap">${ev.next_event ? `<span class="${EV_CLS[ev.level] || ""}">${esc(ev.next_event)}</span> <span class="muted">${esc(ev.next_zone || "")} · ${fmtH(ev.next_hours)}</span>` : '<span class="faint">—</span>'}</td>
      <td class="nowrap">${x.is_open ? `<span class="badge ink">ouverte</span>` : x.has_thesis ? `<span class="badge">thèse</span>` : `<span class="faint">à analyser</span>`}</td></tr>`;
  }), "Aucune paire FX notée aujourd'hui.");
}

function agendaList(evs) {
  if (!evs.length) return `<div class="empty">Aucune publication rouge ou orange sur 48 h.</div>`;
  return `<ul class="list dk-agenda">${evs.map((e) => `<li><span class="dk-when">${fmtH(e.hours)}</span>
    <span><b class="mono">${esc(e.ccy)}</b> <span class="${IMPACT[e.impact] || ""}">${esc(e.event)}</span>
    ${e.forecast != null || e.previous != null ? `<div class="meta">prévu ${esc(e.forecast ?? "—")} · précédent ${esc(e.previous ?? "—")}</div>` : ""}</span></li>`).join("")}</ul>`;
}

function consensusLine(c) {
  if (!c) return "";
  const arrow = (z) => { const s = (z.dirs || []).reduce((a, b) => a + (b || 0), 0); return s > 0 ? ["pos", "haussier"] : s < 0 ? ["neg", "baissier"] : ["", "neutre"]; };
  return `<div class="dk-cons">${c.zones.map((z) => { const [cls, txt] = arrow(z); return `<span class="dk-zone" title="accord ${pct(z.agreement, 0)} · ${int(z.n)} modèles · au ${esc(z.asof)}">
    <b class="mono">${esc(z.zone)}</b><span class="${cls}">${txt}</span><i>${pct(z.agreement, 0)}</i></span>`; }).join("")}</div>
    <div class="muted">${esc(c.regime?.label || "")} · consensus ELSM et zones monétaires · au ${esc(String(c.asof || "").replace("T", " ").slice(0, 16))}</div>`;
}

function thesisDesk(t, d) {
  const cl = t.checklist, sz = t.size || {};
  const zone = t.entry_zone_low != null && t.entry_zone_low !== t.entry_zone_high ? `${px(t.entry_zone_low)}–${px(t.entry_zone_high)}` : "";
  const data = { act: "desk-open", symbol: t.symbol, direction: t.direction, entry: t.price ?? t.entry_price, stop: t.invalidation_price,
    tp1: t.target_price ?? "", tp2: t.target_price_2 ?? "", lots: sz.lots ?? "", thesis: t.id, score: t.score ?? "", plan: cl.ok ? 1 : 0,
    checklist: JSON.stringify(Object.fromEntries(cl.items.map((i) => [i.key, i.ok]))) };
  return `<article class="dk-th">
    <div class="dk-th-head"><span class="dk-pair">${esc(pairTxt(t.symbol))}</span>${dirBadge(t.direction)}
      ${t.source === "analyse" ? `${anDec(t.status)}<a class="badge" href="#macro/analyses/${int(t.analysis_id)}">analyse ${int(t.analysis_id)}${t.grade != null ? ` · ${int(t.grade)}/100` : ""}</a>` : `<span class="badge ${(TH_STATUS[t.status] || [])[1] || ""}">${esc((TH_STATUS[t.status] || [t.status])[0])}</span><span class="badge">Hub</span>`}
      <span class="dk-th-title">${esc(String(t.title || "").replace(/^[A-Z]{3}\/?[A-Z]{3}\s*:\s*/, ""))}</span></div>
    <div class="th-levels dk-levels">
      <div><span>Entrée thèse</span><b>${px(t.entry_price)}</b>${zone ? `<i>${zone}</i>` : ""}</div>
      <div><span>Cours</span><b>${px(t.price, t.entry_price)}</b><i>${cl.gap_atr != null ? `${num(cl.gap_atr, 2)} ATR` : ""}</i></div>
      <div><span>Stop</span><b class="neg">${px(t.invalidation_price)}</b></div>
      <div><span>Objectif 1</span><b class="pos">${px(t.target_price)}</b><i>${t.r_multiple != null ? `${num(t.r_multiple, 1)} R` : ""}</i></div>
      <div><span>Objectif 2</span><b class="pos">${px(t.target_price_2)}</b></div>
      <div><span>Taille au cours</span><b>${sz.ok ? `${num(sz.lots, 2)} lot` : "—"}</b><i>${sz.ok ? `risque ${num(sz.risk_actual, 0)} €` : esc(sz.error || sz.status || "")}</i></div>
    </div>
    <div class="dk-check">${cl.items.map((i) => `<div>${okBadge(i.ok)}<span>${esc(i.label)}</span><i>${esc(i.why)}</i></div>`).join("")}</div>
    ${t.analysis ? `<p class="th-why"><span>Dernière analyse</span><a href="#macro/analyses/${int(t.analysis.id)}">${esc(t.analysis.day)}</a> ${anDec(t.analysis.decision)}${t.analysis.direction && t.analysis.direction !== t.direction ? ` <b class="neg">sens ${esc(t.analysis.direction)}, contraire à la thèse</b>` : ""} · note ${t.analysis.grade == null ? "—" : int(t.analysis.grade)} · solde ${t.analysis.balance == null ? "—" : signed(t.analysis.balance, 1)}${t.analysis.watch_open ? ` · ${int(t.analysis.watch_open)} point(s) de suivi ouverts` : ""}${t.analysis.verdict ? `<br>${esc(t.analysis.verdict)}` : ""}</p>` : `<p class="th-why"><span>Dernière analyse</span>aucune enregistrée</p>`}
    ${t.conclusion ? `<p class="th-why"><span>${t.source === "analyse" ? "Résumé" : "Plan du Hub"}</span>${esc(t.conclusion)}</p>` : ""}
    ${t.levels_basis ? `<p class="th-why"><span>Niveaux</span>${esc(t.levels_basis)}</p>` : ""}
    ${t.inval_potential ? `<p class="th-why"><span>Invalidation</span>${esc(t.inval_potential)}</p>` : ""}
    <div class="dk-th-foot"><span class="muted">ouverte ${esc(day(t.created_at))} · échéance ${esc(day(t.target_date))} · cours au ${esc(t.price_asof || "—")}</span>
      ${t.is_open ? `<span class="badge ink">position ouverte</span>` : cl.ok ? btn("Ouvrir au journal", data, "btn btn-sm") : btn("Hors plan : ouvrir quand même", { ...data, offplan: 1 }, "btn-ghost btn-sm")}</div>
  </article>`;
}

function positionsTable(d) {
  return table(["Paire", "Sens", ">Lots", ">Entrée", ">Stop", ">Objectif 1", ">Cours", ">R", ">Jours", ">Score", "48 h", "À voir", ""], d.positions.map((p) => `<tr>
    <td class="nowrap"><b>${esc(pairTxt(p.symbol))}</b>${p.thesis_id ? `<div class="meta">${esc(p.thesis_id)}</div>` : ""}</td><td>${dirBadge(p.direction)}</td>
    <td class="r">${num(p.lots, 2)}</td><td class="r">${px(p.entry)}</td>
    <td class="r">${px(p.stop)}${p.stop !== p.stop_initial ? `<div class="meta">initial ${px(p.stop_initial)}</div>` : ""}</td>
    <td class="r">${px(p.tp1)}</td><td class="r">${px(p.price, p.entry)}<div class="meta">${esc(p.price_asof || "")}</div></td>
    <td class="r ${sign(p.r_live)}"><b>${p.r_live == null ? "—" : signed(p.r_live, 2)}</b></td>
    <td class="r ${p.days >= d.plan.time_stop_j ? "warn" : ""}">${num(p.days, 0)}/${int(d.plan.time_stop_j)}</td>
    <td class="r">${p.score_at_entry != null ? `${signed(p.score_at_entry, 0)} → ` : ""}<b class="${sign(p.score_now)}">${signed(p.score_now, 0)}</b></td>
    <td class="nowrap">${p.events.length ? p.events.slice(0, 2).map((e) => `<div><span class="${IMPACT[e.impact] || ""}">${esc(e.ccy)} ${esc(e.event)}</span> <span class="muted">${fmtH(e.hours)}</span></div>`).join("") : '<span class="faint">—</span>'}</td>
    <td>${p.flags.map((f) => `<span class="badge ${/stop|inversé/.test(f) ? "neg" : /objectif/.test(f) ? "pos" : "warn"}">${esc(f)}</span>`).join(" ") || '<span class="faint">rien</span>'}</td>
    <td class="nowrap">${p.stop !== p.entry ? btn("Stop à l'entrée", { act: "desk-be", id: p.id, entry: p.entry }) : ""} ${btn("Clôturer", { act: "desk-close", id: p.id, price: p.price ?? "" })}</td></tr>`),
  "Aucune position ouverte.");
}

function journalBlock(d) {
  const s = d.stats;
  return `${kpis([["Trades clos", int(s.n)], ["Réussite", s.hit_pct == null ? "—" : `${num(s.hit_pct, 0)} %`],
    ["R moyen", `<span class="${sign(s.avg_r)}">${signed(s.avg_r, 2)}</span>`], ["R cumulé", `<span class="${sign(s.sum_r)}">${signed(s.sum_r, 2)}</span>`],
    ["Plan respecté", s.plan_pct == null ? "—" : `${num(s.plan_pct, 0)} %`]], "kpi-grid-5")}
    ${table(["Clos", "Paire", "Sens", ">Entrée", ">Sortie", "Motif", ">R", ">P&L", "Plan", "Leçon"], d.journal.map((t) => `<tr>
      <td class="nowrap muted">${esc(day(new Date(t.closed_at * 1000).toISOString()))}</td><td class="nowrap"><b>${esc(pairTxt(t.symbol))}</b></td><td>${dirBadge(t.direction)}</td>
      <td class="r">${px(t.entry)}</td><td class="r">${px(t.exit_price, t.entry)}</td><td>${esc(t.exit_reason || "—")}</td>
      <td class="r ${sign(t.r_result)}"><b>${signed(t.r_result, 2)}</b></td><td class="r ${sign(t.pnl_eur)}">${t.pnl_eur == null ? "—" : `${signed(t.pnl_eur, 0)} €`}</td>
      <td>${okBadge(t.followed_plan == null ? null : !!t.followed_plan)}</td><td>${esc(t.lesson || "")}</td></tr>`), "Journal vide : la première position clôturée apparaîtra ici.")}`;
}

function liveQuality(d) {
  const tk = d.theses_kpis;
  return `<div class="dk-quality">
    ${tk ? `<div><span>Thèses du Hub closes</span><b class="${sign(tk.expectancy_r)}">${signed(tk.expectancy_r, 2)} R</b><i>espérance · ${int(tk.n_closed)} closes · réussite ${num(tk.hit_rate_pct, 0)} % · PF ${num(tk.profit_factor, 2)}</i></div>` : ""}
    <div><span>Ce compte</span><b class="${sign(d.stats.avg_r)}">${d.stats.avg_r == null ? "—" : `${signed(d.stats.avg_r, 2)} R`}</b><i>${int(d.stats.n)} trades journalisés · la mesure qui compte</i></div>
  </div>`;
}

function macroUnifiedHtml(u) {
  if (!u || !u.ok) return "";
  const IND_LBL = {
    policy_rate: "Taux", cpi_yoy: "CPI a/a", core_cpi_yoy: "Core CPI", pce_yoy: "PCE a/a",
    gdp_yoy: "PIB a/a", gdp_qoq: "PIB t/t", unemployment: "Chômage",
    pmi_mfg: "PMI Mfg", pmi_svc: "PMI Svc", retail_sales: "Ventes détail",
  };
  const warns = [];
  if (!u.hub_ok) warns.push(`Hub : ${u.hub_error || "indisponible"}`);
  if (!u.research_ok) warns.push(`Research : ${u.research_error || "indisponible"}`);
  const agreeBadge = (a, signals) => {
    if (a == null) return '<span class="muted">—</span>';
    if (typeof a === "number") {
      const net = (signals || []).reduce((s, x) => s + (Number(x.direction) || 0), 0);
      if (a >= 0.99) {
        const cls = net > 0 ? "pos" : (net < 0 ? "neg" : "ink");
        const dirTxt = net > 0 ? " · haussier" : (net < 0 ? " · baissier" : "");
        return `<span class="badge ${cls}">Accord ${Math.round(a * 100)} %${dirTxt}</span>`;
      }
      if (a > 0) return `<span class="badge warn">Partiel ${Math.round(a * 100)} %</span>`;
      return '<span class="badge warn">Divergence</span>';
    }
    const cls = /bull|hauss|long/i.test(a) ? "pos" : (/bear|baiss|short/i.test(a) ? "neg" : (/split|div/i.test(a) ? "warn" : ""));
    return `<span class="badge ${cls}">${esc(a)}</span>`;
  };
  const rows = (u.zones || []).map((z) => {
    const sigs = (z.signals || []).map((s) => {
      const dir = s.direction > 0 ? "pos" : (s.direction < 0 ? "neg" : "");
      const dirTxt = s.direction > 0 ? "▲" : (s.direction < 0 ? "▼" : "•");
      const val = s.score != null ? ` ${num(s.score, 2)}` : "";
      return `<span class="badge ${dir}">${esc(s.model)} ${dirTxt}${esc(val)}</span>`;
    }).join(" ") || '<span class="muted">—</span>';
    const facts = (z.facts || []).map((f) => {
      const la = f.last_actual || {};
      const geoPrefix = (f.geo && f.geo !== z.zone) ? `${f.geo} · ` : "";
      const lbl = `${geoPrefix}${IND_LBL[f.indicator] || f.indicator}`;
      const decVal = (f.decision && typeof f.decision === "object" && f.decision.value != null)
        ? `${num(f.decision.value, 2)}${f.decision.unit ? ` ${f.decision.unit}` : ""}`
        : (typeof f.decision === "string" ? f.decision : "—");
      const val = la.value != null ? `${num(la.value, 2)}${f.unit ? ` ${f.unit}` : ""}` : decVal;
      const per = la.period ? ` (${la.period})` : "";
      const surp = f.surprise != null ? ` · surp. ${f.surprise >= 0 ? "+" : ""}${num(f.surprise, 2)}` : "";
      const txt = `${lbl} : ${val}${per}${surp}`;
      const item = la.url ? link(la.url, esc(txt)) : esc(txt);
      return `<div style="font-size:12px;line-height:1.35">${item}</div>`;
    }).join("") || '<span class="muted">Aucun fait daté</span>';
    return `<tr>
      <td><b>${esc(z.zone)}</b></td>
      <td>${agreeBadge(z.agreement, z.signals)}</td>
      <td>${sigs}</td>
      <td>${facts}</td>
    </tr>`;
  });
  const regTxt = u.regime?.label ? ` · régime ${u.regime.label}` : "";
  return card(
    "Modèles × Faits par zone (D4)",
    `${warns.length ? `<div class="note note-warn">${esc(warns.join(" · "))}</div>` : ""}${table(["Zone", "Consensus Hub", "Signaux (ELSM · Zones)", `Faits datés (${int(u.window_days || 14)} j)`], rows, "Aucune zone.")}`,
    { tag: `${int(u.facts_in_window || 0)} faits${regTxt}${u.asof ? ` · au ${u.asof}` : ""}` }
  );
}

function deskHtml(d) {
  const errs = Object.entries(d.errors || {});
  const nPub = d.publications.length, nNews = d.news.length;
  return `
    ${d.plan_error ? `<div class="note note-bad">Plan : ${esc(d.plan_error)} (valeurs par défaut appliquées)</div>` : ""}
    ${errs.length ? `<div class="note note-warn">Sources indisponibles : ${errs.map(([k, v]) => `${esc(k)} (${esc(v)})`).join(" · ")}</div>` : ""}
    ${deskAccount(d)}
    ${d.alerts.length ? d.alerts.map((a) => `<div class="note note-warn"><b>${esc(pairTxt(a.ticker))}</b> · ${esc(a.message)}</div>`).join("") : ""}
    <div class="dk-layout">
      <div class="dk-main">
        <div class="dk-sec"><h3>Thèses et checklist</h3><span class="muted">niveaux de l'analyse · taille pour ${num(d.account.risk_eur, 0)} € de risque · une condition vide = pas de trade</span>
          <span class="dk-head-act">${btn("Saisir une position", { act: "desk-open", plan: 0 }, "btn-ghost btn-sm")}</span></div>
        ${d.theses.length ? `<div class="dk-th-grid">${d.theses.map((t) => thesisDesk(t, d)).join("")}</div>` : `<div class="empty">Aucune thèse : elles naissent des analyses ex ante (décision PRENDRE ou ATTENDRE avec niveaux, <a href="#macro/analyses">vue Analyses</a>).</div>`}
        <div class="dk-sec"><h3>Positions ouvertes</h3><span class="muted">${int(d.positions.length)}/${int(d.plan.positions_max)} · R sur le stop initial · stop au prix d'entrée après l'objectif 1</span></div>
        ${d.positions.length ? card("Positions", positionsTable(d)) : `<div class="empty">Aucune position ouverte.</div>`}
        <div class="dk-sec"><h3>Candidats</h3><span class="muted">paires FX classées par |Tendance| · ${int(d.n_candidates)} aujourd'hui · régime ${esc(d.regime || "—")}</span></div>
        ${card("Tendance (Hub)", candTable(d), { tag: "−100..+100 · tel quel" })}
      </div>
      ${deskRailHtml()}
    </div>
    <div class="tp-folds">
      <details class="tp-fold"><summary><b>Fraîcheur des sources</b><span class="muted">${int(d.freshness.filter((f) => f.stale).length)} périmée(s) sur ${int(d.freshness.length)}</span></summary>
        <div class="tp-fold-body">${deskFresh(d)}</div></details>
      <details class="tp-fold"><summary><b>Banques centrales et fil macro</b><span class="muted">Research Platform · ${int(nPub)} publication(s) sur 7 j · ${int(nNews)} article(s) sur 2 j</span></summary>
        <div class="tp-fold-body grid-2">
          ${card("Banques centrales et desks", nPub ? paperList(d.publications, { showImpact: false }) : `<div class="empty">Aucune publication sur ces devises depuis 7 jours.</div>`, { tag: "7 j" })}
          ${card("Fil macro", nNews ? paperList(d.news, { showImpact: true }) : `<div class="empty">Rien sur ces devises depuis 2 jours.</div>`, { tag: "2 j · par impact" })}</div></details>
      <details class="tp-fold"><summary><b>Journal et mesure live</b><span class="muted">${int(d.stats.n)} trade(s) clos · R × risque engagé = P&L</span></summary>
        <div class="tp-fold-body">${card("Trades clos", journalBlock(d))}${card("Mesure live", liveQuality(d), { tag: "thèses closes et journal de ce compte" })}</div></details>
      <details class="tp-fold"><summary><b>Modèles × Faits par zone (D4)</b><span class="muted">consensus Hub face aux derniers indicateurs Research (14 j)</span></summary>
        <div class="tp-fold-body" id="dk-unified"><div class="skeleton">Chargement de la vue unifiée…</div></div></details>
      <details class="tp-fold"><summary><b>Modèles détaillés</b><span class="muted">scoreboard des zones, Tendance</span></summary>
        <div class="tp-fold-body"><a class="btn btn-ghost btn-sm" href="#macro/modeles">Ouvrir les modèles du Hub</a></div></details>
    </div>
    <div class="muted dk-plan">Plan v${esc(d.plan.version)} · <a href="/api/desk/plan" target="_blank" rel="noopener">doctrine générale §5.5</a> · modifié ${d.plan_mtime ? ago(d.plan_mtime) : "—"}
      · doctrine générale docs/DOCTRINE_GENERALE.md</div>`;
}

// Fenêtre de saisie (ouverture, clôture) : un seul <dialog>, construit à la demande
function deskDialog(html, onSubmit) {
  let dlg = $("#dk-dlg");
  if (!dlg) { dlg = document.createElement("dialog"); dlg.id = "dk-dlg"; dlg.className = "dk-dlg"; document.body.appendChild(dlg); }
  dlg.innerHTML = html;
  const form = $("form", dlg);
  $("[data-cancel]", dlg).onclick = () => dlg.close();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const sub = $("button[type=submit]", form);
    sub.classList.add("busy");
    try { await onSubmit(Object.fromEntries(new FormData(form)), form); dlg.close(); }
    catch (err) { toast(err.message, true); }
    finally { sub.classList.remove("busy"); }
  };
  dlg.showModal();
  return dlg;
}
const field = (label, name, value = "", attrs = "") => `<label class="dk-f"><span>${esc(label)}</span><input class="input" name="${esc(name)}" value="${esc(value)}" ${attrs}></label>`;

function openTradeForm(t) {
  const ds = t.dataset;
  if (ds.offplan && !confirm("La checklist n'est pas complète : ce trade sera journalisé hors plan. Continuer ?")) return;
  const dlg = deskDialog(`<form class="dk-form">
    <div class="card-head"><div class="card-title">${ds.thesis ? `Ouvrir ${esc(pairTxt(ds.symbol))} au journal` : "Saisir une position"}</div></div>
    <div class="dk-fields">
      ${field("Paire", "symbol", ds.symbol || "", 'required placeholder="EURUSD"')}
      <label class="dk-f"><span>Sens</span><select class="input" name="direction"><option value="long" ${ds.direction !== "short" ? "selected" : ""}>achat</option><option value="short" ${ds.direction === "short" ? "selected" : ""}>vente</option></select></label>
      ${field("Prix d'entrée exécuté", "entry", ds.entry || "", 'required inputmode="decimal"')}
      ${field("Stop", "stop", ds.stop || "", 'required inputmode="decimal"')}
      ${field("Objectif 1", "tp1", ds.tp1 || "", 'inputmode="decimal"')}
      ${field("Objectif 2", "tp2", ds.tp2 || "", 'inputmode="decimal"')}
      ${field("Lots", "lots", ds.lots || "", 'required inputmode="decimal"')}
      <div class="dk-f"><span>Taille du plan</span><div class="dk-size muted">—</div></div>
    </div>
    <label class="dk-f wide"><span>Note (pourquoi maintenant)</span><input class="input" name="note"></label>
    <div class="dk-form-foot"><span class="muted">${ds.plan === "1" ? "checklist complète" : "hors plan ou saisie libre"}</span>
      <button type="button" class="btn btn-ghost btn-sm" data-cancel>Annuler</button><button type="submit" class="btn btn-sm">Journaliser</button></div>
  </form>`, async (v) => {
    const r = await post("/api/desk/trades", { ...v, thesis_id: ds.thesis || null, score_at_entry: ds.score ? +ds.score : null,
      plan_ok: ds.plan === "1", checklist: ds.checklist ? JSON.parse(ds.checklist) : {} });
    toast(`${pairTxt(r.trade.symbol)} journalisée`);
    render();
  });
  const f = $("form", dlg);
  const resize = async () => {
    const box = $(".dk-size", f), s = f.symbol.value, e = f.entry.value, st = f.stop.value;
    if (!s || !e || !st) { box.textContent = "—"; return; }
    try {
      const r = await api(`/api/desk/size?symbol=${encodeURIComponent(s)}&entry=${encodeURIComponent(e)}&stop=${encodeURIComponent(st)}`);
      box.innerHTML = r.ok ? `${num(r.lots, 2)} lot · risque ${num(r.risk_actual, 0)} € <a data-lots="${esc(r.lots)}">appliquer</a>` : esc(r.error || r.status || "calcul impossible");
      const a = $("[data-lots]", box);
      if (a) a.onclick = () => { f.lots.value = a.dataset.lots; };
      if (!f.lots.value && r.ok) f.lots.value = r.lots;
    } catch (err) { box.textContent = err.message; }
  };
  ["symbol", "entry", "stop"].forEach((n) => f[n].addEventListener("change", resize));
  resize();
}

function closeTradeForm(t) {
  const id = t.dataset.id;
  deskDialog(`<form class="dk-form">
    <div class="card-head"><div class="card-title">Clôturer la position</div></div>
    <div class="dk-fields">
      ${field("Prix de sortie exécuté", "exit_price", t.dataset.price || "", 'required inputmode="decimal"')}
      <label class="dk-f"><span>Motif</span><select class="input" name="exit_reason">${EXIT_REASONS.map((x) => `<option>${esc(x)}</option>`).join("")}</select></label>
      ${field("R (si sortie partielle)", "r_result", "", 'inputmode="decimal" placeholder="calculé sur le stop initial"')}
      <label class="dk-f dk-cb"><input type="checkbox" name="followed_plan" value="1" checked><span>Plan respecté</span></label>
    </div>
    <label class="dk-f wide"><span>Leçon en une phrase</span><input class="input" name="lesson"></label>
    <div class="dk-form-foot"><span></span><button type="button" class="btn btn-ghost btn-sm" data-cancel>Annuler</button><button type="submit" class="btn btn-sm">Clôturer</button></div>
  </form>`, async (v) => {
    const r = await post(`/api/desk/trades/${encodeURIComponent(id)}/close`, { ...v, followed_plan: v.followed_plan === "1" });
    toast(`Clôturée : ${signed(r.trade.r_result, 2)} R`);
    render();
  });
}

async function deskView(el, nav) {
  el.innerHTML = `<div id="v-body">${nav("")}<div class="subtab-body"><div class="skeleton">Lecture du Hub et de Research Platform…</div></div></div>`;
  const load = (refresh = false) => api(`/api/desk${refresh ? "?refresh=1" : ""}`);
  let d, stamp;
  const right = () => `<span class="muted dk-read">lu ${d ? ago(d.read_at) : "—"} · relu toutes les 60 s</span>${btn("Relire maintenant", { act: "desk-reload" }, "btn-ghost btn-sm")}`;
  const paint = () => {
    const body = $("#v-body", el);
    if (!body) return;
    const y = window.scrollY;
    body.innerHTML = `${nav(right())}<div class="subtab-body">${d.ok === false ? failed(d, "Desk") : deskHtml(d)}</div>`;
    paintServices();
    window.scrollTo(0, y);
    if (d.ok !== false) {
      deskRailFill(el, d).catch(() => {});
      api("/api/macro/unified").then((u) => { const bx = $("#dk-unified", el); if (bx) bx.innerHTML = macroUnifiedHtml(u) || '<div class="empty">Vue unifiée indisponible.</div>'; }).catch(() => {});
    }
  };
  d = await load(); stamp = deskStamp(d.ok === false ? { plan: 0, account: 0, candidates: [], theses: [], positions: [], journal: [], agenda: [], freshness: [], alerts: [] } : d);
  paint();
  S.deskReload = async () => { d = await load(true); stamp = d.ok === false ? "" : deskStamp(d); paint(); toast("Desk relu, caches contournés"); };
  S.timers.push(setInterval(async () => {
    if (document.hidden || $("#dk-dlg")?.open) return;
    try {
      const nd = await load();
      if (nd.ok === false) return;
      const ns = deskStamp(nd);
      d = nd;
      if (ns !== stamp) { stamp = ns; paint(); } else { const r = $(".dk-read", el); if (r) r.textContent = `lu ${ago(d.read_at)} · relu toutes les 60 s`; }
    } catch { /* source injoignable : on garde l'affichage */ }
  }, 60000));
  S.timers.push(setInterval(() => { const r = $(".dk-read", el); if (r && d) r.textContent = `lu ${ago(d.read_at)} · relu toutes les 60 s`; }, 10000));
  S.timers.push(setInterval(() => { if (!document.hidden && d && d.ok !== false) deskRailFill(el, d).catch(() => {}); }, 30000));
}


// ── mémoire des analyses : ce que les LLM ont conclu, jour après jour ─────────────────────────
const AN_DEC = { PRENDRE: ["prendre", "pos"], ATTENDRE: ["attendre", "warn"], NE_PAS_PRENDRE: ["ne pas prendre", "neg"], PAS_DE_THESE: ["pas de thèse", ""],
  OUVERTE: ["ouverte", "ink"], CLOSE: ["close", ""] };
const AN_KIND = { daily: "daily", weekly: "weekly", these: "thèse", revue: "revue", these_macro: "thèse macro" };
const AN_WATCH = { open: ["ouvert", "warn"], pending: ["en attente", "warn"], confirmed: ["confirmé", "pos"], invalidated: ["infirmé", "neg"], expired: ["caduc", ""], dropped: ["abandonné", ""] };
const anDec = (d) => `<span class="badge ${(AN_DEC[d] || [])[1] || ""}">${esc((AN_DEC[d] || [d])[0])}</span>`;
const anDir = (d) => (d ? dirBadge(d) : '<span class="faint">—</span>');
const anWatchBadge = (st) => `<span class="badge ${(AN_WATCH[st] || [])[1] || ""}">${esc((AN_WATCH[st] || [st])[0])}</span>`;
const anDay = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" }) : "—");
const anTime = (ts) => (ts ? new Date(ts * 1000).toLocaleString("fr-FR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");

// markdown des analyses : titres, tableaux, listes, paragraphes ; tout est échappé par mdInline
function mdDoc(text) {
  const lines = String(text || "").split("\n");
  let out = "", para = [], list = [], tbl = [];
  const flushP = () => { if (para.length) { out += `<p>${mdInline(para.join(" "))}</p>`; para = []; } };
  const flushL = () => { if (list.length) { out += `<ul class="dm-list">${list.map((l) => `<li>${mdInline(l)}</li>`).join("")}</ul>`; list = []; } };
  const flushT = () => {
    if (!tbl.length) return;
    const rows = tbl.filter((r) => !/^\|?\s*:?-{2,}/.test(r)).map((r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
    if (rows.length) out += dmTable({ headers: rows[0], rows: rows.slice(1) });
    tbl = [];
  };
  const flush = () => { flushP(); flushL(); flushT(); };
  for (const raw of lines) {
    const l = raw.trim();
    if (!l) { flush(); continue; }
    if (l.startsWith("|")) { flushP(); flushL(); tbl.push(l); continue; }
    flushT();
    const h = l.match(/^(#{1,6})\s+(.*)$/);
    if (h) { flushP(); flushL(); out += `<h4 class="an-h an-h${Math.min(h[1].length, 4)}">${mdInline(h[2])}</h4>`; continue; }
    const li = l.match(/^(?:[-•*]|\d+[.)])\s+(.*)$/);
    if (li) { flushP(); list.push(li[1]); continue; }
    flushL(); para.push(l);
  }
  flush();
  return out;
}

function anList(rows, sel) {
  return table(["Date", "Instrument", "Type", "Décision", "Sens", ">Solde", ">Note", ">Depuis", ">Suivi"], rows.map((a) => `
    <tr class="an-row ${a.id === sel ? "on" : ""}" data-href="#macro/analyses/${int(a.id)}">
      <td class="nowrap muted">${esc(anDay(a.created_at))}</td>
      <td class="nowrap"><b>${esc(a.instrument ? pairTxt(a.instrument) : a.subject || "toutes")}</b></td>
      <td>${esc(AN_KIND[a.kind] || a.kind)}</td><td>${anDec(a.decision)}${(a.warnings || []).length ? ' <span class="badge warn" title="la décision contredit le tableau">!</span>' : ""}</td>
      <td>${anDir(a.direction)}</td>
      <td class="r ${sign(a.balance)}">${a.balance == null ? "—" : signed(a.balance, 1)}${a.veto ? ' <span class="neg">veto</span>' : ""}</td>
      <td class="r">${a.grade == null ? "—" : int(a.grade)}</td>
      <td class="r ${sign(a.move_pct)}" title="mouvement du cours depuis l'analyse, signé par son sens">${a.move_pct == null ? "—" : `${signed(a.move_pct, 2)} %`}</td>
      <td class="r">${a.watch_open ? int(a.watch_open) : '<span class="faint">0</span>'}</td></tr>`),
  "Aucune analyse enregistrée pour ce filtre.");
}

function anWatchTable(items, { actions = true } = {}) {
  return table(["Point de suivi", "Type", "Échéance", "Statut", actions ? "" : "Résolution"], items.map((w) => `<tr>
    <td>${esc(w.text)}${w.resolution && actions ? `<div class="meta">${esc(w.resolution)}</div>` : ""}</td><td class="muted">${esc(w.kind || "—")}</td>
    <td class="nowrap ${w.due && w.due <= new Date().toISOString().slice(0, 10) && ["open", "pending"].includes(w.status) ? "warn" : "muted"}">${esc(w.due || "—")}</td>
    <td>${anWatchBadge(w.status)}</td>
    <td class="nowrap">${actions ? (["open", "pending"].includes(w.status) ? ["confirmé", "infirmé", "caduc"].map((st) => btn(st, { act: "an-watch", id: w.id, status: st }, "btn-ghost btn-xs")).join(" ") : "") : esc(w.resolution || "")}</td></tr>`),
  "Aucun point de suivi.");
}

function anDetail(r) {
  const a = r.analysis, pc = a.pros_cons || [];
  const sum = (side) => pc.filter((x) => x.side === side && x.weight !== "veto").length;
  const chain = r.chain || [];
  return `<article class="an-doc">
    <div class="dk-th-head"><span class="dk-pair">${esc(a.instrument ? pairTxt(a.instrument) : a.subject || "Daily")}</span>${anDir(a.direction)}${anDec(a.decision)}
      ${a.subject ? `<a class="badge ink" href="#macro/theses/${encodeURIComponent(a.subject)}">${a.kind === "these_macro" ? "fiche de la thèse macro" : `exprime ${esc(a.subject)}`}</a>` : ""}
      <span class="badge">${esc(AN_KIND[a.kind] || a.kind)}</span>${a.conviction ? `<span class="badge">conviction ${esc(a.conviction)}</span>` : ""}
      ${a.review ? `<span class="badge ${a.review === "acceptee" ? "ink" : a.review === "rejetee" ? "neg" : "warn"}">contradicteur : ${esc(a.review.replace("_", " "))}</span>` : ""}</div>
    ${a.verdict ? `<p class="an-verdict">${mdInline(a.verdict)}</p>` : ""}
    ${(a.warnings || []).map((w) => `<div class="note note-warn">${esc(w)}</div>`).join("")}
    <div class="th-levels dk-levels">
      <div><span>Solde</span><b class="${sign(a.balance)}">${a.balance == null ? "—" : signed(a.balance, 1)}</b><i>${a.veto ? "veto présent" : `${sum("POUR")} pour · ${sum("CONTRE")} contre`}</i></div>
      <div><span>Note</span><b>${a.grade == null ? "—" : `${int(a.grade)}/100`}</b><i>seuil 70</i></div>
      <div><span>Tendance</span><b class="${sign(a.ef_score)}">${a.ef_score == null ? "—" : signed(a.ef_score, 0)}</b><i>à l'enregistrement</i></div>
      <div><span>Cours</span><b>${px(a.price)}</b><i>${esc(a.price_asof || "")}</i></div>
      <div><span>Depuis</span><b class="${sign(a.move_pct)}">${a.move_pct == null ? "—" : `${signed(a.move_pct, 2)} %`}</b><i>${a.price_now != null ? `cours ${px(a.price_now, a.price)}` : ""}</i></div>
      <div><span>Horizon</span><b>${esc(a.horizon_date || "—")}</b><i>${esc(a.regime || "")}</i></div>
    </div>
    ${chain.length || (r.next || []).length ? `<div class="an-chain"><span>Fil</span>${chain.slice().reverse().map((c) => `<a href="#macro/analyses/${int(c.id)}">${esc(anDay(c.created_at) !== "—" ? anDay(c.created_at) : c.day)} ${anDec(c.decision)}${c.direction ? ` ${esc(c.direction)}` : ""}</a>`).join("<i>→</i>")}
      ${chain.length ? "<i>→</i>" : ""}<b>${esc(a.day)} ${anDec(a.decision)}</b>${(r.next || []).map((n) => `<i>→</i><a href="#macro/analyses/${int(n.id)}">${esc(n.day)} ${anDec(n.decision)}</a>`).join("")}</div>` : ""}
    ${a.summary ? `<p class="th-why an-sum"><span>Résumé</span>${esc(a.summary)}</p>` : ""}
    ${(a.reviewed || []).length ? `<h4 class="an-h an-h3">Points revus dans cette analyse</h4>${anWatchTable(a.reviewed, { actions: false })}` : ""}
    <h4 class="an-h an-h3">Points de suivi laissés</h4>${anWatchTable(a.watch || [])}
    ${pc.length ? `<h4 class="an-h an-h3">Tableau POUR / CONTRE final</h4>${table(["Raison", "Sens", "Catégorie", ">Poids", "Pricé", "Horizon", "Renvoi"], pc.map((x) => `<tr>
      <td>${mdInline(x.reason)}</td><td><span class="badge ${x.side === "POUR" ? "pos" : "neg"}">${esc(x.side.toLowerCase())}</span></td>
      <td class="muted">${esc(x.category || "")}</td><td class="r">${x.weight === "veto" ? '<b class="neg">veto</b>' : int(x.weight)}</td>
      <td>${esc(x.priced || "—")}</td><td class="muted">${esc(x.horizon || "")}</td><td class="muted">${esc(x.ref || "")}</td></tr>`))}` : ""}
    ${a.body_md ? `<h4 class="an-h an-h3">Analyse complète</h4><div class="an-body">${mdDoc(a.body_md)}</div>` : '<div class="empty">Texte complet non enregistré.</div>'}
    ${(a.sources || []).length ? `<h4 class="an-h an-h3">Sources</h4><ol class="an-src">${a.sources.map((x) => `<li value="${esc(String(x.n || "").replace(/\D/g, "") || "")}">${link(x.url, esc(x.title || x.url || "—"))} <span class="muted">${esc([x.origin, x.date].filter(Boolean).join(" · "))}</span></li>`).join("")}</ol>` : ""}
    <div class="dk-th-foot"><span class="muted">enregistrée ${esc(anTime(a.created_at))} · ${esc([a.model, a.agent].filter(Boolean).join(" · ") || "modèle non précisé")}${a.thesis_id ? ` · thèse du Hub ${esc(a.thesis_id)}` : ""}</span></div>
    <h4 class="an-h an-h3">Composants du Hub</h4>
    <div id="an-hub" data-aid="${int(a.id)}"><div class="skeleton">Lecture du Hub (Tendance, COT, agenda, articles)…</div></div>
  </article>`;
}

// ── pont analyses ↔ Hub : graphiques, positionnement, agenda, articles et idées tirés du Hub ────────────────
const HUB_WEB = "http://127.0.0.1:8000";
function hubSeries(ser, label, unit = "") {
  return { values: (ser && ser.y) || [], dates: (ser && ser.x) || [], label, unit };
}
function hubCtxHtml(c) {
  if (!c || c.ok === false) return `<div class="note note-warn">Hub : ${esc((c && c.error) || "indisponible")}</div>`;
  const t = c.trend, row = (t && t.row) || {};
  const head = c.symbol
    ? `<b>${esc(pairTxt(c.symbol))}</b> <span class="muted">${esc(row.name || "")}</span>${row.global != null ? ` <span class="badge ${sign(row.global)}">Tendance ${signed(row.global, 0)} · ${esc(row.verdict || "")}</span>` : ""}`
    : `<b>« ${esc(c.q || c.query || "")} »</b>`;
  const charts = t ? `<div class="hb-charts">
      <div><div class="hb-cap">Cours · ${esc((t.price_meta || {}).source || "Hub")}</div>${lineChart(hubSeries(t.price_series, "Cours"), { h: 90 })}</div>
      <div><div class="hb-cap">Tendance globale (−100..+100)</div>${lineChart(hubSeries(t.global_series, "Tendance"), { h: 90, color: "var(--pos)" })}</div>
    </div>
    ${table(["Pilier", ">Valeur", ">Δ 5 j", ">Percentile"], (t.pillars || []).map((p) => `<tr><td>${esc(p.label)}</td>
      <td class="r">${sgn(p.v, 0)}</td><td class="r">${sgn(p.d5, 1)}</td><td class="r muted">${p.p == null ? "—" : int(p.p)}</td></tr>`))}` : "";
  const cot = (c.cot || []).map((x) => `<div class="hb-cot"><div class="hb-cap">COT ${esc(x.name)} · net ${signed(x.net, 0)} % des positions spéculatives · percentile ${esc(x.pct ?? "—")} · rapport du ${esc(x.date || "—")}</div>
      ${lineChart({ values: x.net_series || [], dates: [], label: `COT ${x.name}`, unit: "%" }, { h: 56, axis: false })}</div>`).join("");
  const ideas = (c.ideas || []).length ? `<ul class="list hb-ideas">${c.ideas.map((i) => `<li><span class="badge">${esc(i.kind)}</span> ${esc(i.text)} <span class="muted">${esc(i.source)}</span></li>`).join("")}</ul>` : "";
  const evs = (c.events || []).length ? `<ul class="list hb-evs">${c.events.map((e) => `<li><span class="mono">${esc(e.date || "")}</span> <b>${esc(e.ccy || "")}</b> ${esc(e.event || "")}
      <span class="muted">${e.actual != null ? `publié ${esc(e.actual)}` : e.upcoming ? "à venir" : ""}${e.forecast != null ? ` · consensus ${esc(e.forecast)}` : ""}${e.z != null ? ` · surprise z ${num(e.z, 1)}` : ""}</span></li>`).join("")}</ul>` : `<div class="empty">Aucune publication des devises concernées sur la fenêtre.</div>`;
  const news = (c.news || []).length ? `<ol class="an-src">${c.news.map((n) => `<li>${link(n.url, esc(n.title || n.url || "—"))} <span class="muted">${esc([n.source, (n.t || "").slice(0, 10), n.ref].filter(Boolean).join(" · "))}</span></li>`).join("")}</ol>`
    : `<div class="empty">Aucun article proche${c.news_error ? ` (${esc(c.news_error)})` : ""}.</div>`;
  return `<div class="hb-ctx">
    <div class="hb-head">${head}<a class="muted" href="${esc(safeUrl(c.hub_url) || HUB_WEB)}" target="_blank" rel="noopener">ouvrir dans le Hub</a></div>
    ${ideas ? `<div class="hb-cap">Idées tirées du Hub</div>${ideas}` : ""}
    ${charts}${cot}
    <div class="hb-cols"><div><div class="hb-cap">Agenda (Hub · calendrier)</div>${evs}</div>
      <div><div class="hb-cap">Articles proches · Research Platform (embeddings) · « ${esc(c.query || "")} »</div>${news}</div></div>
  </div>`;
}
async function paintAnHub(root) {
  const box = root && root.querySelector("#an-hub");
  if (!box) return;
  try {
    const d = await api(`/api/analyses/${int(box.dataset.aid)}/hub`);
    box.innerHTML = d.contexts && d.contexts.length ? d.contexts.map(hubCtxHtml).join("")
      : `<div class="empty">${esc(d.hint || "Aucun composant du Hub.")}</div>`;
  } catch (e) { box.innerHTML = `<div class="note note-warn">Hub : ${esc(String(e))}</div>`; }
}
async function paintHubFree(root, q) {
  const box = root && root.querySelector("#an-hub-free");
  if (!box || !q) return;
  box.innerHTML = `<div class="skeleton">Lecture du Hub…</div>`;
  const isSym = /^[A-Za-z]{3}\/?[A-Za-z]{3}$|^[A-Za-z0-9]{2,8}$/.test(q.trim()) && !/\s/.test(q.trim());
  try {
    const d = await api(`/api/hub/context?${isSym ? "symbol" : "q"}=${encodeURIComponent(q.trim())}`);
    box.innerHTML = card("Composants du Hub", hubCtxHtml(d), { tag: "à joindre à une analyse : champ hub [{type, symbol, q}]" });
  } catch (e) { box.innerHTML = `<div class="note note-warn">Hub : ${esc(String(e))}</div>`; }
}

async function analysesView(el, nav, selId) {
  el.innerHTML = `<div id="v-body">${nav("")}<div class="subtab-body"><div class="skeleton">Lecture de la mémoire des analyses…</div></div></div>`;
  const instr = S.anInstr || "";
  const [list, one] = await Promise.all([
    api(`/api/analyses?days=365${instr ? `&instrument=${encodeURIComponent(instr)}` : ""}`),
    selId ? api(`/api/analyses/${encodeURIComponent(selId)}`) : Promise.resolve(null)]);
  const rows = list.analyses || [];
  const sel = one && one.ok ? one : null;
  const watch = list.open_watch || [];
  const today = new Date().toISOString().slice(0, 10);
  const due = watch.filter((w) => w.due && w.due <= today);
  const all = S.anAll || rows;
  if (!instr) S.anAll = rows;
  const instruments = [...new Set(all.map((a) => a.instrument).filter(Boolean))].sort();
  const body = $("#v-body", el);
  if (!body) return;
  body.innerHTML = `${nav(`<a class="muted" href="/api/desk/method" target="_blank" rel="noopener">méthode d'analyse</a>`)}<div class="subtab-body thx">
    ${list.ok === false ? failed(list, "Analyses") : ""}
    <div class="an-filter"><a class="${instr ? "" : "on"}" data-act="an-instr" data-instr="">tous</a>${instruments.map((i) => `<a class="${i === instr ? "on" : ""}" data-act="an-instr" data-instr="${esc(i)}">${esc(pairTxt(i))}</a>`).join("")}
      <form id="an-hub-form" class="hb-form"><input name="q" placeholder="Hub : actif (EURUSD, XAUUSD) ou question" autocomplete="off"><button class="btn btn-ghost btn-sm">Composants du Hub</button></form></div>
    <div id="an-hub-free"></div>
    ${rows.length || sel ? `<div class="an-grid">
      <div>${card("Fil des analyses", anList(rows, sel ? sel.analysis.id : null), { tag: "plus récentes d'abord · « depuis » = mouvement signé par le sens" })}
        ${due.length ? card("Échus, à trancher", anWatchTable(due)) : ""}</div>
      <div>${sel ? anDetail(sel) : `<div class="empty">Choisir une analyse dans le fil.</div>`}</div>
    </div>` : `<div class="card"><div class="empty">Aucune analyse enregistrée. Les LLM les enregistrent selon la méthode (docs/macroanalysis.md) : outil MCP
      <span class="mono">analysis_save</span> ou <span class="mono">POST /api/analyses</span>, après avoir lu <span class="mono">analysis_memory</span>.</div></div>`}
  </div>`;
  body.querySelectorAll(".an-row").forEach((tr) => tr.addEventListener("click", () => { location.hash = tr.dataset.href; }));
  const hf = $("#an-hub-form", body);
  if (hf) hf.addEventListener("submit", (ev) => { ev.preventDefault(); paintHubFree(body, hf.q.value); });
  if (sel) paintAnHub(body);
}

// ── daily et weekly macro de la doctrine : la note du jour (ou de la semaine) et ce qu'elle fait résonner ──────
const MACRO_NOTE = {
  daily: { label: "Daily macro", hours: 24, what: "le daily du jour", none: "Aucun daily enregistré." },
  weekly: { label: "Weekly macro", hours: 168, what: "le weekly de la semaine", none: "Aucun weekly enregistré." },
};
const longDay = (d) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : "—");

function macroPosition(p) {
  const today = p.today, th = p.theses || [], mt = p.macro_theses || [];
  const active = p.active || th.filter((a) => ["PRENDRE", "ATTENDRE"].includes(a.decision));
  const dropped = th.filter((a) => !["PRENDRE", "ATTENDRE"].includes(a.decision));
  const rowHtml = (a) => `
      <tr class="an-row" data-href="#macro/analyses/${int(a.id)}"><td class="nowrap"><b>${esc(pairTxt(a.instrument))}</b></td>
      <td>${anDec(a.decision)}</td><td>${anDir(a.direction)}</td><td class="r">${a.grade == null ? "—" : int(a.grade)}</td>
      <td class="r ${sign(a.move_pct)}">${a.move_pct == null ? "—" : `${signed(a.move_pct, 2)} %`}</td><td class="nowrap muted">${esc(a.day)}</td></tr>`;
  return `${card("Thèses macro", mt.length ? table(["Thèse", "Statut", ">Mesure", "Échéance"], mt.map((t) => {
      const m = t.macro || {}, me = m.measure || {};
      return `<tr class="an-row" data-href="#macro/theses/${encodeURIComponent(t.subject)}"><td>${esc(m.question || t.subject)}<div class="meta">${esc([m.domain, m.form, (m.zones || []).join(" ")].filter(Boolean).join(" · "))}</div></td>
        <td>${mtStatus(m)}</td><td class="r nowrap">${me.now != null ? `${num(me.now, 1)}${esc(me.unit || "")}` : "—"}${me.target != null ? `<div class="meta">cible ${num(me.target, 1)}${esc(me.unit || "")}</div>` : ""}</td>
        <td class="nowrap ${t.horizon_passed ? "warn" : "muted"}">${esc(t.horizon_date || "—")}</td></tr>`; })) : `<div class="empty">Aucune thèse macro ouverte. Les idées du daily deviennent des thèses macro.</div>`,
    { tag: `la macro avant le ticker · ${int(mt.filter((t) => (t.macro || {}).status === "ouverte").length)} ouvertes` })}
    ${card(`Position du jour`, active.length ? table(["Instrument", "Décision", "Sens", ">Note", ">Depuis", "Analysée"], active.map(rowHtml))
      : `<div class="empty">Aucune position active (à prendre ou en attente) sur ${int(p.days)} jours.</div>`,
    { tag: `${int(p.days)} j · ${int(active.length)} active${active.length > 1 ? "s" : ""}` })}
    ${dropped.length ? `<details class="tp-fold"><summary><b>Analyses écartées</b><span class="muted">${int(dropped.length)} · hors suivi actif (${int(p.days)} j)</span></summary>
      <div class="tp-fold-body"><div class="card">${table(["Instrument", "Décision", "Sens", ">Note", ">Depuis", "Analysée"], dropped.map(rowHtml))}</div></div></details>` : ""}
    ${(p.due || []).length ? card("À trancher", anWatchTable(p.due), { tag: `${int(p.due.length)} échu${p.due.length > 1 ? "s" : ""} · confirmé, infirmé ou caduc` }) : ""}`;
}

function macroDoc(n, kind) {
  return `<article class="an-doc">
    <div class="dk-th-head"><span class="dk-pair">${esc(MACRO_NOTE[kind].label)}</span><span class="muted">${esc(longDay(n.day))}</span>${anDec(n.decision)}
      ${n.review ? `<span class="badge ${n.review === "acceptee" ? "ink" : n.review === "rejetee" ? "neg" : "warn"}">contradicteur : ${esc(n.review.replace("_", " "))}${n.grade != null ? ` · ${int(n.grade)}/100` : ""}</span>` : ""}</div>
    ${n.verdict ? `<p class="an-verdict">${mdInline(n.verdict)}</p>` : ""}
    ${n.regime ? `<p class="th-why"><span>Régime</span>${esc(n.regime)}</p>` : ""}
    ${n.summary ? `<p class="th-why an-sum"><span>Résumé</span>${esc(n.summary)}</p>` : ""}
    ${(n.reviewed || []).length ? `<h4 class="an-h an-h3">Points revus</h4>${anWatchTable(n.reviewed, { actions: false })}` : ""}
    ${(n.watch || []).length ? `<h4 class="an-h an-h3">Points de suivi laissés</h4>${anWatchTable(n.watch)}` : ""}
    ${n.body_md ? `<div class="an-body">${mdDoc(n.body_md)}</div>` : '<div class="empty">Texte complet non enregistré.</div>'}
    ${(n.sources || []).length ? `<h4 class="an-h an-h3">Sources</h4><ol class="an-src">${n.sources.map((x) => `<li>${link(x.url, mdInline(x.title || x.url || "—"))} <span class="muted">${esc([x.origin, x.date].filter(Boolean).join(" · "))}</span></li>`).join("")}</ol>` : ""}
    <div class="dk-th-foot"><span class="muted">enregistrée ${esc(anTime(n.created_at))} · ${esc([n.model, n.agent].filter(Boolean).join(" · ") || "modèle non précisé")} </span></div>
  </article>`;
}

async function macroNoteView(el, nav, kind, selId) {
  el.innerHTML = `<div id="v-body">${nav("")}<div class="subtab-body"><div class="skeleton">Lecture de ${esc(MACRO_NOTE[kind].what)}…</div></div></div>`;
  const d = await api(`/api/macro/${kind}${selId ? `?id=${encodeURIComponent(selId)}` : ""}`);
  const body = $("#v-body", el);
  if (!body) return;
  const M = MACRO_NOTE[kind], hist = d.history || [], n = d.note;
  const opts = hist.map((h) => `<option value="${int(h.id)}" ${n && h.id === n.id ? "selected" : ""}>${esc(new Date(`${h.day}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }))}</option>`).join("");
  const csv = `/api/research/articles?hours=${M.hours}&format=csv`;
  const right = `${hist.length > 1 ? `<select class="dm-date" aria-label="Note affichée">${opts}</select>` : ""}
    <a class="muted" href="${csv}" title="catalogue Research Platform : rang, score, type, zones, accès, titre, url">articles ${int(M.hours)} h (CSV)</a>
`;
  const late = kind === "daily" && d.late_days > 0 && !selId
    ? `<div class="note note-warn">Dernier daily rédigé ${esc(longDay(hist[0].day))} : ${int(d.late_days)} jour${d.late_days > 1 ? "s" : ""} de retard. La tâche planifiée le rédige les jours ouvrés, Mac allumé ; sinon le demander à un agent.</div>` : "";
  body.innerHTML = `${nav(right)}<div class="subtab-body">
    ${d.ok === false ? failed(d, M.label) : ""}${late}
    <div class="mn-grid">
      <div>${n ? macroDoc(n, kind) : `<div class="card"><div class="empty">${esc(M.none)} Un agent le rédige et l'enregistre par
        <span class="mono">analysis_save</span> (kind ${esc(kind)}).</div></div>`}</div>
      <div>${d.position ? macroPosition(d.position) : ""}</div>
    </div></div>`;
  const sel = $(".dm-date", body);
  if (sel) sel.onchange = (e) => { location.hash = `#macro/${kind}/${e.target.value}`; };
  body.querySelectorAll(".an-row").forEach((tr) => tr.addEventListener("click", () => { location.hash = tr.dataset.href; }));
}

// ── thèses macro : la macro avant le ticker ; une question, une mesure, une invalidation ──────
const MT_STATUS = { ouverte: ["ouverte", "ink"], close: ["close", ""], "écartée": ["écartée", ""] };
const MT_OUTCOME = { "gagnée": ["gagnée", "pos"], perdue: ["perdue", "neg"], "non concluante": ["non concluante", ""] };
const mtStatus = (m) => (m.status === "close" && m.outcome
  ? `<span class="badge ${(MT_OUTCOME[m.outcome] || [])[1] || ""}">${esc((MT_OUTCOME[m.outcome] || [m.outcome])[0])}</span>`
  : `<span class="badge ${(MT_STATUS[m.status] || [])[1] || ""}">${esc((MT_STATUS[m.status] || [m.status || "—"])[0])}</span>`);
const mtVal = (v, me) => (v == null ? "—" : `${num(v, 1)}${me && me.unit ? `<small>${esc(me.unit)}</small>` : ""}`);
const mtHead = (t) => {
  const m = t.macro || {};
  return `<div class="mt-kicker">${["thèse macro", m.domain, m.form, m.risk ? `risque ${m.risk}` : ""].filter(Boolean).map(esc).join(" · ")}</div>`;
};
function mtMeasure(m, big = false) {
  const me = m.measure;
  if (!me) return "";
  const pr = m.progress;
  return `<div class="mt-meas ${big ? "big" : ""}">
    <div class="mt-meas-name">${esc(me.name || "mesure")}<span class="muted">${esc([me.source, me.asof ? `relevé le ${me.asof}` : ""].filter(Boolean).map((x) => ` · ${x}`).join(""))}</span></div>
    <div class="mt-meas-row"><span><i>Entrée</i><b>${mtVal(me.entry, me)}</b></span><span><i>Dernier relevé</i><b>${mtVal(me.now, me)}</b></span>
      <span><i>Cible</i><b>${mtVal(me.target, me)}</b></span>${me.stop == null ? "" : `<span><i>Invalidation</i><b>${mtVal(me.stop, me)}</b></span>`}<span><i>Parcouru</i><b class="${pr == null ? "" : pr >= 0 ? "pos" : "neg"}">${pr == null ? "—" : `${signed(pr, 0)} %`}</b></span></div>
    ${pr != null ? bar(pr / 100) : ""}</div>`;
}
function mtCard(t, exHtml = "") {
  const m = t.macro || {};
  const ex = (m.expressions || []).map((e) => `${esc(e.class || pairTxt(e.instrument))}${e.direction ? ` ${esc(e.direction)}` : ""}`).join(", ");
  return `<article class="mt-card" data-href="#macro/theses/${encodeURIComponent(t.subject)}">
    <div class="mt-top">${mtHead(t)}${mtStatus(m)}</div>
    <div class="mt-q">${esc(m.question || t.subject)}</div>
    ${mtMeasure(m)}
    ${t.verdict ? `<p class="th-why">${mdInline(t.verdict)}</p>` : ""}
    ${m.status === "close" && m.closure ? `<p class="th-why"><span>Clôture</span>${esc(m.closure)}</p>` : ""}
    <div class="mt-foot"><span>ouverte ${esc(m.opened || t.day)}</span><span class="${t.horizon_passed ? "warn" : ""}">échéance ${esc(t.horizon_date || "—")}${t.horizon_passed ? " dépassée" : ""}</span>
      ${(m.zones || []).length ? `<span>${esc(m.zones.join(" · "))}</span>` : ""}
      <span><b class="pos">${int(t.pro_count)}+</b> / <b class="neg">${int(t.con_count)}−</b> preuves</span><span>${int(t.watch_open)} à surveiller</span>
      <span>${int(t.log_count)} au journal</span>${t.linked_count ? `<span>${int(t.linked_count)} analyse${t.linked_count > 1 ? "s" : ""} par ticker</span>` : ""}
      ${ex && !exHtml ? `<span>expressions : ${ex}</span>` : ""}</div>
    ${exHtml ? `<div class="mt-exprs"><div class="mt-exprs-h">Tickers désignés <span>${esc(ex)}</span></div>${exHtml}</div>` : ""}</article>`;
}
function mtLedger(rows) {
  const col = (side, label) => {
    const xs = rows.map((x, i) => [x, i + 1]).filter(([x]) => x.side === side);
    return `<div class="mt-led-col"><div class="mt-led-h ${side === "POUR" ? "pos" : "neg"}">${label}<span>${int(xs.length)}</span></div>
      ${xs.length ? xs.map(([x, n]) => `<div class="mt-ex"><div class="mt-ex-h"><b>${String(n).padStart(2, "0")}</b>${esc(x.category || "preuve")}${x.date ? ` · ${esc(x.date)}` : ""}
        <span>${x.weight === "veto" ? '<b class="neg">veto</b>' : `poids ${int(x.weight)}`}${x.priced ? ` · pricé ${esc(x.priced)}` : ""}</span></div>
        <div>${mdInline(x.reason)}</div>${x.added ? `<div class="meta">ajoutée ${esc(x.added)}${x.ref ? ` · ${esc(x.ref)}` : ""}</div>` : x.ref ? `<div class="meta">${esc(x.ref)}</div>` : ""}</div>`).join("")
        : '<div class="empty">Rien.</div>'}</div>`;
  };
  return `<div class="mt-led">${col("POUR", "Soutient la thèse")}${col("CONTRE", "La contredit")}</div>`;
}
const pc0 = (v) => (v == null ? "—" : `${num(v * 100, 0)} %`);
const mtBase = (b) => `${pc0(b.p)} sur ${b.n == null ? "—" : int(b.n)} cas (intervalle ${pc0(b.lo)} à ${pc0(b.hi)}) ; taux brut ${pc0(b.p0)}${b.n != null && b.n < 30 ? ' <b class="warn">fragile</b>' : ""}${b.method ? ` · <span class="muted">${esc(b.method)}</span>` : ""}`;
function mtDetail(d) {
  const t = d.thesis, m = t.macro || {};
  const ex = (m.expressions || []);
  return `<article class="an-doc mt-doc">
    <div class="mt-top"><a class="muted" href="#macro/theses">← toutes les thèses</a>${mtHead(t)}${mtStatus(m)}<span class="mono muted">${esc(t.subject)}</span></div>
    <h2 class="mt-q big">${esc(m.question || t.subject)}</h2>
    <div class="th-levels dk-levels">
      <div><span>Ouverte</span><b>${esc(m.opened || "—")}</b><i>${m.closed ? `close ${esc(m.closed)}` : `échéance ${esc(t.horizon_date || "—")}`}</i></div>
      <div><span>Conviction</span><b>${esc(t.conviction || "—")}</b><i>${m.confidence != null ? `confiance ${int(m.confidence)} % · ${esc(m.confidence_basis || "")}` : ""}</i></div>
      <div><span>Risque</span><b>${esc(m.risk || "—")}</b><i>${esc((m.zones || []).join(" · "))}</i></div>
      <div><span>Attendu</span><b>${esc(m.expected || "—")}</b><i>${esc(m.form || "")}</i></div>
      <div><span>Contradicteur</span><b>${t.grade == null ? "—" : `${int(t.grade)}/100`}</b><i>${esc((t.review || "").replace("_", " "))}</i></div>
      <div><span>Preuves</span><b>${int((t.pros_cons || []).filter((x) => x.side === "POUR").length)}+ / ${int((t.pros_cons || []).filter((x) => x.side === "CONTRE").length)}−</b><i>registre cumulé, jamais réécrit</i></div>
    </div>
    ${m.status === "close" ? `<div class="mt-closure"><span>Note de clôture</span>${mtStatus(m)}<p>${esc(m.closure || "")}</p></div>` : ""}
    ${mtMeasure(m, true)}
    ${t.verdict ? `<p class="an-verdict">${mdInline(t.verdict)}</p>` : ""}
    ${m.trigger ? `<p class="th-why"><span>Déclencheur</span>${esc(m.trigger)}</p>` : ""}
    ${m.priced ? `<p class="th-why"><span>Pricé contre nous</span>${esc(m.priced)}</p>` : ""}
    ${m.base_rate && m.base_rate.p != null ? `<p class="th-why"><span>Taux de base</span>${mtBase(m.base_rate)}</p>` : ""}
    ${m.invalidation ? `<p class="th-why"><span>Invalidation</span>${esc(m.invalidation)}</p>` : ""}
    ${ex.length ? `<p class="th-why"><span>Expressions</span>${ex.map((e) => `<b>${esc(e.class || pairTxt(e.instrument))}</b>${e.direction ? ` ${esc(e.direction)}` : ""}${e.note ? ` (${esc(e.note)})` : ""}`).join(" · ")} : pistes ; chacune devient une thèse par ticker</p>` : ""}
    ${(t.warnings || []).map((w) => `<div class="note note-warn">${esc(w)}</div>`).join("")}
    <h4 class="an-h an-h3">Registre des preuves</h4>${mtLedger(t.pros_cons || [])}
    <h4 class="an-h an-h3">Ce qui changerait l'avis</h4>${anWatchTable(d.watch || [])}
    <h4 class="an-h an-h3">Journal</h4>${table(["Date", "Entrée", ">Mesure", ">Note"], (d.log || []).map((l) => `<tr class="an-row" data-href="#macro/analyses/${int(l.id)}">
      <td class="nowrap muted">${esc(anTime(l.created_at))}</td><td>${anDec(l.decision)} ${esc(l.summary || "")}</td>
      <td class="r nowrap">${l.measure && l.measure.now != null ? num(l.measure.now, 1) : "—"}${l.progress != null ? `<div class="meta">${signed(l.progress, 0)} %</div>` : ""}</td>
      <td class="r">${l.grade == null ? "—" : int(l.grade)}</td></tr>`), "Journal vide.")}
    ${(d.linked || []).length ? `<h4 class="an-h an-h3">Analyses par ticker qui l'expriment</h4>${anList(d.linked, null)}` : ""}
    ${t.body_md ? `<h4 class="an-h an-h3">Dernière analyse complète</h4><div class="an-body">${mdDoc(t.body_md)}</div>` : ""}
    ${(t.sources || []).length ? `<h4 class="an-h an-h3">Sources</h4><ol class="an-src">${t.sources.map((x) => `<li>${link(x.url, mdInline(x.title || x.url || "—"))} <span class="muted">${esc([x.origin, x.date].filter(Boolean).join(" · "))}</span></li>`).join("")}</ol>` : ""}
    <div class="dk-th-foot"><span class="muted">dernière entrée ${esc(anTime(t.created_at))} · ${esc([t.model, t.agent].filter(Boolean).join(" · ") || "modèle non précisé")}</span></div>
  </article>`;
}

// ── Thèses : cartes en un coup d'œil (comme un track record), « Ouvrir » mène au dossier dans le Hub ───────────
const HUB_UI = "http://127.0.0.1:8000";
const TC_STATUS = { "en attente": ["à venir", "warn"], ouverte: ["ouverte", "pos"], close: ["close", ""], "écartée": ["écartée", ""], "sans thèse": ["écartée", ""] };
function tcSpark(ch, entry, dir) {
  const ys = (ch && ch.y) || [];
  const pts = ys.map((v, i) => [i, v]).filter(([, v]) => v != null);
  if (pts.length < 2) return `<div class="tc-spark empty">pas de cours</div>`;
  const vals = pts.map(([, v]) => v).concat(entry != null ? [entry] : []);
  const lo = Math.min(...vals), hi = Math.max(...vals), W = 300, Hh = 46, n = ys.length - 1 || 1;
  const X = (i) => (i / n) * W, Y = (v) => Hh - 3 - ((v - lo) / (hi - lo || 1)) * (Hh - 6);
  const last = pts[pts.length - 1][1];
  const good = entry == null ? null : (dir === "short" ? last <= entry : last >= entry);
  const col = good == null ? "var(--ink)" : good ? "var(--pos)" : "var(--neg)";
  return `<svg class="tc-spark" viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none">${entry != null ? `<line x1="0" x2="${W}" y1="${Y(entry).toFixed(1)}" y2="${Y(entry).toFixed(1)}" class="tc-entry"/>` : ""}
    <polyline fill="none" stroke="${col}" stroke-width="1.4" points="${pts.map(([i, v]) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")}"/></svg>`;
}
function tcCard(t, d) {
  const st = TC_STATUS[(t.status || "").toLowerCase()] || [t.status || "—", ""];
  const inst = (t.instruments || [])[0] || { symbol: t.instrument, direction: t.direction };
  const ch = ((d && d.charts) || [])[0] || {};
  const lv = (d && d.levels) || t.levels || {};
  const entry = ch.entry != null ? ch.entry : lv.entry;
  const mv = ch.move_pct != null ? ch.move_pct : t.move_pct;
  const signedMv = mv == null ? null : (inst.direction === "short" ? -mv : mv);
  const ev = (d && d.evidence) || {};
  const nPro = (ev.support || []).length, nCon = (ev.against || []).length;
  const nWatch = ((d && d.watch) || []).filter((w) => w.status !== "confirmed" && w.status !== "invalidated").length;
  const nLog = 1 + ((d && d.chain) || []).length;
  const q = (t.kind === "these_macro" ? t.question : t.verdict || t.question || "").replace(/^ESSAI · /, "");
  const essai = /^ESSAI/.test(t.verdict || "");
  return `<article class="tc-card">
    <div class="tc-top"><span class="tc-dot ${st[1]}"></span><b>${esc(st[0])}</b><span>thèse</span>${essai ? '<span class="badge warn">essai</span>' : ""}${t.conviction ? `<span>conviction ${esc(t.conviction)}</span>` : ""}
      <span class="tc-when">${t.horizon ? `échéance ${esc(t.horizon)}` : esc(t.day || "")}</span></div>
    <p class="tc-q">${esc(q)}</p>
    <div class="tc-px"><div><div class="tc-inst">${esc(pairTxt(inst.symbol || "—"))} <b>${esc((inst.direction || "").toUpperCase())}</b></div>
      <div class="tc-lv"><span>${entry != null ? num(entry, entry > 100 ? 2 : 4) : "—"}<small>entrée</small></span><i>→</i><span>${ch.last != null ? num(ch.last, ch.last > 100 ? 2 : 4) : "—"}<small>dernier</small></span></div></div>
      <div class="tc-mv ${signedMv == null ? "" : sign(signedMv)}">${signedMv == null ? "—" : `${signedMv > 0 ? "▲ +" : signedMv < 0 ? "▼ " : ""}${num(signedMv, 2)} %`}<small>${signedMv == null ? "" : "dans le sens de la thèse"}</small></div></div>
    ${tcSpark(ch, entry, inst.direction)}
    <div class="tc-meta">${lv.stop != null ? `stop <b>${num(lv.stop, lv.stop > 100 ? 2 : 4)}</b>` : ""}${lv.tp1 != null ? ` · objectif <b>${num(lv.tp1, lv.tp1 > 100 ? 2 : 4)}</b>` : ""}${lv.tp2 != null ? ` · <b>${num(lv.tp2, lv.tp2 > 100 ? 2 : 4)}</b>` : ""}${t.days_left != null ? ` · ${int(t.days_left)} j restants` : ""}</div>
    ${d && d.summary ? `<div class="tc-note"><span>Note</span><p>${esc(d.summary)}</p></div>` : ""}
    <div class="tc-foot"><span><b class="pos">${int(nPro)}+</b> / <b class="neg">${int(nCon)}−</b> preuves</span><span>${int(nWatch)} à surveiller</span><span>${int(nLog)} journal</span>
      <a href="${HUB_UI}/#/theses?id=${int(t.id)}" target="_blank" rel="noopener">Ouvrir →</a></div>
  </article>`;
}
// Macro › Briefs et BC : historique des briefs du Hub, lectures des banques centrales, mémoire de l'analyse
async function memoryView(el, nav) {
  el.innerHTML = `${nav(`${btn("Relire les banques centrales", { act: "cb-scan" }, "btn-ghost btn-sm")}`)}<div class="subtab-body mem-grid">
    <section id="mem-briefs" class="skeleton">Lecture des briefs…</section><section id="mem-cb" class="skeleton">Lecture des banques centrales…</section></div>
    <div class="subtab-body">${card("Mémoire", `<form id="mem-q" class="mem-q"><input class="input" name="q" placeholder="ce que l'analyse cherche : « BNS franc fort inflation importée »"><button class="btn btn-sm">Chercher</button></form><div id="mem-hits" class="muted">Seuls les passages assez proches (similarité ≥ 0,5) remontent : une analyse ne relit pas tout.</div>`, { tag: "briefs, banques centrales, preuves · qwen3-embedding local" })}</div>`;
  const [b, c] = await Promise.allSettled([api("/api/memory/briefs"), api("/api/cb/reads?limit=30")]);
  const bx = $("#mem-briefs", el), cx = $("#mem-cb", el);
  if (bx) {
    bx.classList.remove("skeleton");
    const L = b.status === "fulfilled" ? b.value.briefs || [] : [];
    bx.innerHTML = card("Briefs du matin", b.status !== "fulfilled" ? `<p class="neg">${esc(b.reason.message)}</p>`
      : `${L.length < 2 ? `<div class="note">L'historique se remplit chaque jour (week-end compris) : ${int(L.length)} brief${L.length > 1 ? "s" : ""} à ce jour, la comparaison commence au deuxième.</div>` : ""}
        <ul class="mem-list">${L.map((x) => `<li><div class="mem-meta"><b>${esc(new Date(x.date + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }))}</b><span class="muted">${esc(x.engine || "")}</span></div>
          <a href="http://127.0.0.1:8000/#/desk?d=${esc(x.date)}" target="_blank" rel="noopener">${esc(x.title || "brief")}</a>
          <ul class="mem-axes">${(x.axes || []).map((a) => `<li>${esc(a)}</li>`).join("")}</ul></li>`).join("")}</ul>`,
      { tag: "Hub · un par jour · relu par la routine du week-end" });
  }
  if (cx) {
    cx.classList.remove("skeleton");
    const R = c.status === "fulfilled" ? c.value.reads || [] : [];
    const tone = (t) => (t === "restrictif" ? "neg" : t === "accommodant" ? "pos" : "");
    cx.innerHTML = card("Banques centrales", c.status !== "fulfilled" ? `<p class="neg">${esc(c.reason.message)}</p>`
      : R.length ? `<ul class="mem-list">${R.map((r) => { const d = r.digest || {}; return `<li>
          <div class="mem-meta"><b>${esc(r.zone || "")}</b><span>${esc(r.bank || "")}</span><span class="muted">${esc(String(r.published || "").slice(0, 16).replace("T", " "))}</span>
            ${r.status === "lue" ? `<span class="${tone(d.tone)}">${esc(d.decision || "")}${d.rate ? ` · ${esc(d.rate)}` : ""} · ${esc(d.tone || "")} · ${esc(d.shift || "")}</span>` : `<span class="warn">${esc(r.status)}${r.error ? ` : ${esc(r.error)}` : ""}</span>`}</div>
          <p><b>${esc(d.headline || r.title)}</b></p>
          ${r.status === "lue" ? `<details><summary>Points clés, suite, lecture de marché</summary><ul>${(d.key_points || []).map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
            ${d.guidance ? `<p><span class="muted">Suite</span> ${esc(d.guidance)}</p>` : ""}${d.risks ? `<p><span class="muted">Risques</span> ${esc(d.risks)}</p>` : ""}
            ${d.market_read ? `<p><span class="muted">Lecture</span> ${esc(d.market_read)}</p>` : ""}
            ${(d.quotes || []).map((q) => `<blockquote>${esc(q)}</blockquote>`).join("")}</details>` : ""}
          ${r.url ? `<a class="muted" href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener">${esc(r.title)} ↗</a>` : ""}</li>`; }).join("")}</ul>`
        : `<p class="muted">Aucune lecture encore. Les communiqués, évaluations, conférences et minutes sont lus dès que Research Platform les ingère (passage toutes les 10 min).</p>`,
      { tag: "lus dès parution · texte intégral Research · LLM local" });
  }
  const f = $("#mem-q", el);
  if (f) f.onsubmit = async (e) => {
    e.preventDefault();
    const q = f.q.value.trim(), out = $("#mem-hits", el);
    if (!q) return;
    out.textContent = "recherche…";
    try {
      const r = await api(`/api/memory/search?q=${encodeURIComponent(q)}&k=8`);
      out.innerHTML = !r.ok ? `<p class="neg">${esc(r.error)}</p>` : r.hits.length ? `<ul class="mem-list">${r.hits.map((h) => `<li><div class="mem-meta"><b>${esc(h.kind === "cb" ? "Banque centrale" : h.kind === "brief" ? "Brief" : "Preuve")}</b><span>${esc(h.day)}</span><span class="muted">similarité ${num(h.similarity, 2)}</span></div><p><b>${esc(h.title)}</b></p><p class="muted mem-txt">${esc(h.text.slice(0, 600))}</p></li>`).join("")}</ul>`
        : `<p class="muted">Rien d'assez proche dans ${int(r.searched)} passages.</p>`;
    } catch (err) { out.innerHTML = `<p class="neg">${esc(err.message)}</p>`; }
  };
}

async function thesesCardsView(el, nav) {
  const right = `<a class="muted" href="${HUB_UI}/#/theses" target="_blank" rel="noopener">Thèses du Hub ↗</a>`;
  el.innerHTML = `<div id="v-body">${nav(right)}<div class="subtab-body"><div class="skeleton">Lecture des thèses…</div></div></div>`;
  const lst = await api("/api/hub/intel/theses?days=365").catch((e) => ({ ok: false, error: e.message }));
  const body = $(".subtab-body", el);
  if (!body) return;
  if (!lst || lst.ok === false) { body.innerHTML = failed(lst || {}, "Thèses du Hub"); return; }
  const rows = lst.theses || [];
  const future = rows.filter((t) => (t.status || "").toLowerCase() === "en attente"), open = rows.filter((t) => (t.status || "").toLowerCase() === "ouverte");
  const closed = rows.filter((t) => !future.includes(t) && !open.includes(t));
  const dets = await Promise.all(rows.map((t) => api(`/api/hub/intel/theses/${int(t.id)}`).catch(() => null)));
  const det = Object.fromEntries(rows.map((t, i) => [t.id, dets[i]]));
  const grid = (title, list, empty) => `<div class="block-head"><h3>${esc(title)}</h3><span class="muted">${int(list.length)}</span></div>
    ${list.length ? `<div class="tc-grid">${list.map((t) => tcCard(t, det[t.id])).join("")}</div>` : `<div class="empty">${esc(empty)}</div>`}`;
  body.innerHTML = `${kpis([["À venir", int(future.length), "thèses préparées, pas encore ouvertes"], ["Ouvertes", int(open.length), "en cours"],
      ["Closes", int(closed.length), "gagnées, perdues ou écartées"], ["Total", int(rows.length), "sur 365 jours"]], "kpi-grid-4")}
    ${grid("Thèses à venir", future, "Aucune thèse à venir pour l'instant.")}
    ${open.length ? grid("Thèses ouvertes", open, "") : ""}
    ${closed.length ? grid("Thèses closes", closed, "") : ""}
    <p class="muted small">Chaque carte reprend la thèse telle qu'écrite (Hub, à partir des analyses de l'orchestrateur) et le cours de son instrument ;
    « Ouvrir » affiche le dossier complet dans le Hub, dans une nouvelle fenêtre.</p>`;
}

async function macroThesesView(el, nav, sel) {
  el.innerHTML = `<div id="v-body">${nav("")}<div class="subtab-body"><div class="skeleton">Lecture des thèses macro…</div></div></div>`;
  const [reg, one] = await Promise.all([api("/api/theses_macro?status=all"), sel ? api(`/api/theses_macro/${encodeURIComponent(sel)}`) : Promise.resolve(null)]);
  const body = $("#v-body", el);
  if (!body) return;
  const rows = reg.theses || [], c = reg.counts || {};
  const open = rows.filter((t) => (t.macro || {}).status === "ouverte"), done = rows.filter((t) => !open.includes(t));
  const won = done.filter((t) => (t.macro || {}).outcome === "gagnée").length, closed = done.filter((t) => (t.macro || {}).status === "close").length;
  const right = `<a class="muted" href="/api/desk/method" target="_blank" rel="noopener">méthode</a> <a class="muted" href="/api/desk/doctrine" target="_blank" rel="noopener">doctrine générale</a>`;
  const bind = () => {
    body.querySelectorAll(".mt-card, .an-row, .tp-row[data-href]").forEach((x) => x.addEventListener("click", (e) => {
      if (!e.target.closest("a, button") && x.dataset.href) location.hash = x.dataset.href; })); // un lien dans la ligne garde sa cible
  };
  if (sel) {
    body.innerHTML = `${nav(right)}<div class="subtab-body thx">${one && one.ok !== false && one.thesis ? mtDetail(one) : `<div class="note note-bad">Thèse macro ${esc(sel)} introuvable. <a href="#macro/theses">Revenir au registre</a></div>`}</div>`;
    return bind();
  }
  return thesesBoard(body, nav, right, rows, bind);
}

// ── vue unique des thèses : macro → classes → tickers, classées ─────────────────────────────
const TB_STAGE = { PRENDRE: "pos", ATTENDRE: "warn", A_ANALYSER: "ink", A_REVOIR: "warn", ECARTEE: "" };
const tbRead = (ok, label, title) => `<span class="rd ${ok === true ? "yes" : ok === false ? "no" : ""}" title="${esc(title)}">${label}</span>`;
function tbReads(r, sig) {
  const macro = r.macro.length ? [...new Set(r.macro.map((m) => m.via))].join(", ") : "";
  return `<div class="rds">${tbRead(r.reads.macro, "macro", macro ? `thèse macro via ${macro}` : "aucune thèse macro ne l'exprime")}
    ${tbRead(null, `Tendance ${r.ef_score == null ? "—" : signed(r.ef_score, 0)}`, `Tendance du Hub (${sig.trend_asof || "date inconnue"}) : score global −100..+100, quatre piliers, bande neutre ±20. Information, ni veto ni seuil.`)}</div>`;
}
const tbHref = (r) => (r.analysis ? `#macro/analyses/${int(r.analysis.id)}` : r.macro.length ? `#macro/theses/${encodeURIComponent(r.macro[0].subject)}` : "");
function tbTable(rows, sig) {
  return table(["Rang", "Ticker", "Étape", "Lectures (macro · Tendance · foule)", ">Accords", ">Note", "Vient de", ">Depuis"], rows.map((r) => {
    const a = r.analysis || {}, h = tbHref(r);
    const from = [...new Set(r.macro.map((m) => m.subject))].map((x) => `<a href="#macro/theses/${encodeURIComponent(x)}">${esc(x)}</a>`);
    const via = [...new Set(r.macro.map((m) => m.via).filter((v) => v.includes("/")))];
    return `<tr class="${h ? "an-row" : ""} tb-${r.stage.toLowerCase()}" ${h ? `data-href="${h}"` : ""}>
      <td class="r tb-rank">${int(r.rank)}</td>
      <td class="nowrap"><b class="tb-pair">${esc(pairTxt(r.instrument))}</b> ${r.direction ? dirBadge(r.direction) : '<span class="faint">sens ?</span>'}</td>
      <td class="nowrap"><span class="badge ${TB_STAGE[r.stage] || ""}">${esc(r.stage_label)}</span>${a.decision ? `<div class="meta">analyse du ${esc(a.day)}</div>` : r.hub ? '<div class="meta">thèse du Hub</div>' : ""}</td>
      <td>${tbReads(r, sig)}</td>
      <td class="r nowrap"><b class="pos">${int(r.agree)}</b> <span class="faint">/</span> <b class="${r.against ? "neg" : "faint"}">${int(r.against)}</b></td>
      <td class="r">${a.grade == null ? "—" : int(a.grade)}</td>
      <td>${from.join(", ") || (r.hub ? "Hub" : '<span class="faint">analyse seule</span>')}${via.length ? `<div class="meta">classe ${esc(via.join(", "))}</div>` : ""}</td>
      <td class="r ${sign(a.move_pct)}">${a.move_pct == null ? "—" : `${signed(a.move_pct, 2)} %`}</td></tr>`;
  }), "Aucune thèse : ni thèse macro avec expressions, ni analyse par ticker, ni thèse du Hub.");
}
function tbExpressions(t, rows) {
  const mine = rows.filter((r) => r.macro.some((m) => m.subject === t.subject));
  if (!mine.length) return '<div class="empty">Aucune expression : la thèse ne dit pas encore par quel ticker elle passerait.</div>';
  return `<div class="tb-ex">${mine.map((r) => `<a href="${tbHref(r) || "#"}" class="tb-ex-i">
    <span class="tb-ex-r">${int(r.rank)}</span><b>${esc(pairTxt(r.instrument))}</b>${r.direction ? dirBadge(r.direction) : ""}<span class="badge ${TB_STAGE[r.stage] || ""}">${esc(r.stage_label)}</span>
    </a>`).join("")}</div>`;
}
const TB_HOWTO = [
  ["1", "La question", "Une thèse macro pose une question fermée et datée sur l'économie ou une banque centrale, avec une mesure suivie et ce qui l'invaliderait."],
  ["2", "Les expressions", "Chaque thèse macro dit par quels tickers elle passerait : un ticker, ou une classe (EUR/XXX = l'euro contre toutes les devises)."],
  ["3", "Le classement", "Une ligne par ticker : étape d'abord, puis accords moins désaccords entre la thèse macro, la Tendance et la foule."],
  ["4", "Le desk", "Seule une analyse par ticker « prendre », avec des niveaux, entre au desk. Léo décide."],
];

// Vue Thèses : l'essentiel d'abord. Nos thèses macro, les tickers rattachés à chacune et ce qu'on en fait
// (niveaux ou phrase d'action). Le classement complet, le Hub, les points échus et les thèses closes sont repliés.
const tbFirst = (txt, n = 200) => { const t = String(txt || "").replace(/\s+/g, " ").trim(); const i = t.search(/[.;:](\s|$)/); const x = i > 40 ? t.slice(0, i) : t; return x.length > n ? `${x.slice(0, n - 1)}…` : x; };
function tbLevels(L) {
  if (!L) return "";
  const ent = L.entry_low != null && L.entry_high != null ? `${px(L.entry_low)} à ${px(L.entry_high)}` : px(L.entry);
  return `<div class="tp-lv"><span><i>Entrée</i><b>${ent}</b></span><span><i>Stop</i><b class="neg">${px(L.stop)}</b></span>
    <span><i>Objectif</i><b class="pos">${px(L.tp1)}${L.tp2 != null ? ` · ${px(L.tp2)}` : ""}</b></span>${L.r1 != null ? `<span><i>Gain / risque</i><b>${num(L.r1, 1)} R</b></span>` : ""}</div>`;
}
function tbAction(r) {
  const a = r.analysis || {};
  if (r.stage === "PRENDRE") return a.levels ? tbLevels(a.levels) : `<p class="tp-act">Prendre : les niveaux ne sont pas encore posés dans l'analyse.</p>`;
  if (r.stage === "ATTENDRE") return `<p class="tp-act">${a.levels ? "" : "Attendre : "}${esc(tbFirst(a.verdict || "déclencheur à préciser dans l'analyse"))}</p>${a.levels ? tbLevels(a.levels) : ""}`;
  if (r.stage === "A_ANALYSER") return `<p class="tp-act">À analyser : la thèse désigne ce ticker, aucune analyse à jour.${r.macro[0] && r.macro[0].note ? ` <span class="faint">${esc(tbFirst(r.macro[0].note, 140))}</span>` : ""}</p>`;
  if (r.stage === "A_REVOIR") return `<p class="tp-act">À revoir : l'échéance de l'analyse (${esc(a.horizon_date || "—")}) est passée.</p>`;
  return `<p class="tp-act muted">Écartée : ${esc(tbFirst(a.verdict || "décidée non"))}</p>`;
}
function tbTicker(r, sig) {
  const h = tbHref(r);
  return `<div class="tp-row tp-${r.stage.toLowerCase()} ${h ? "an-row" : ""}" ${h ? `data-href="${h}"` : ""}>
    <div class="tp-id"><b class="tb-pair">${esc(pairTxt(r.instrument))}</b>${r.direction ? dirBadge(r.direction) : '<span class="faint">sens ?</span>'}
      <span class="badge ${TB_STAGE[r.stage] || ""}">${esc(r.stage_label)}</span>${r.analysis && r.analysis.grade != null ? `<span class="faint">note ${int(r.analysis.grade)}</span>` : ""}</div>
    ${tbAction(r)}
    ${tbReads(r, sig)}</div>`;
}
function tbToday(mine) {
  const take = mine.filter((r) => r.stage === "PRENDRE"), wait = mine.filter((r) => r.stage === "ATTENDRE"), todo = mine.filter((r) => r.stage === "A_ANALYSER");
  const names = (xs) => xs.map((r) => pairTxt(r.instrument)).join(", ");
  if (take.length) return `<b class="pos">À jouer :</b> ${esc(names(take))}, aux niveaux ci-dessous.`;
  if (wait.length) return `<b class="warn">En attente :</b> ${esc(names(wait))}, le déclencheur n'est pas là.`;
  if (todo.length) return `<b>À faire :</b> analyser ${esc(names(todo))} avant tout ordre.`;
  if (mine.length) return `<b>Rien à jouer.</b> Aucun ticker ne passe le filtre ; la thèse se suit par sa mesure.`;
  return `<b>Aucun ticker désigné.</b> La thèse doit dire par quel instrument elle passerait.`;
}
function tbMap(t, mine, maps) {
  const keys = new Set([t.subject, ...mine.map((r) => r.instrument)].filter(Boolean).map((x) => String(x).toUpperCase()));
  const m = (maps || []).find((x) => x.thesis && keys.has(String(x.thesis).toUpperCase()));
  if (!m) return `<div class="tp-map"><a class="btn btn-ghost btn-sm" href="#macro/recherche/new?thesis=${encodeURIComponent(t.subject)}">Tracer la chaîne causale</a>
    <span class="muted">Aucune carte ne porte cette thèse : moteur → canaux → instrument, flèches signées, preuve par flèche.</span></div>`;
  const prev = window.HoMap ? window.HoMap.preview(m.doc, 260, 120) : "";
  return `<div class="tp-map"><a href="#macro/recherche/${encodeURIComponent(m.id)}" title="ouvrir la carte">${prev}</a>
    <span class="muted"><a href="#macro/recherche/${encodeURIComponent(m.id)}"><b>${esc(m.title)}</b></a><br>${int(m.counts.causal)} liens causaux · v${int(m.version)} · ${esc((m.updated_at || "").slice(0, 10))}</span></div>`;
}
function tbMacroBlock(t, rows, sig, maps) {
  const m = t.macro || {};
  const mine = rows.filter((r) => r.macro.some((x) => x.subject === t.subject));
  return `<article class="tp-block">
    <div class="tp-left">
      <div class="mt-top">${mtHead(t)}${mtStatus(m)}<a class="muted tp-more" href="#macro/theses/${encodeURIComponent(t.subject)}">dossier complet →</a></div>
      <div class="mt-q">${esc(m.question || t.subject)}</div>
      ${mtMeasure(m)}
      ${t.verdict ? `<p class="tp-txt"><span>Notre lecture</span>${mdInline(t.verdict)}</p>` : ""}
      ${m.invalidation ? `<p class="tp-txt"><span>Ce qui l'invalide</span>${esc(m.invalidation)}</p>` : ""}
      ${tbMap(t, mine, maps)}
      <div class="mt-foot"><span>ouverte ${esc(m.opened || t.day)}</span><span class="${t.horizon_passed ? "warn" : ""}">échéance ${esc(t.horizon_date || "—")}${t.horizon_passed ? " dépassée" : ""}</span>
        <span>conviction ${esc(t.conviction || "—")}</span><span><b class="pos">${int(t.pro_count)}+</b> / <b class="neg">${int(t.con_count)}−</b> preuves</span></div>
    </div>
    <div class="tp-right">
      <div class="tp-h">Comment en tirer profit</div>
      <div class="tp-today">${tbToday(mine)}</div>
      ${mine.map((r) => tbTicker(r, sig)).join("")}
    </div></article>`;
}

async function thesesBoard(body, nav, right, macroRows, bind) {
  body.innerHTML = `${nav(right)}<div class="subtab-body"><div class="skeleton">Lecture des thèses…</div></div>`;
  const [b, mp] = await Promise.all([api("/api/theses/board"), apiFetch("/api/maps?docs=1").catch(() => ({ maps: [] }))]);
  if (!body.isConnected) return;
  const rows = b.rows || [], sig = b.signals || {}, err = b.errors || {}, maps = mp.maps || [];
  const open = macroRows.filter((t) => (t.macro || {}).status === "ouverte"), done = macroRows.filter((t) => !open.includes(t));
  const activeOrphans = rows.filter((r) => !r.macro.length && r.stage !== "ECARTEE");
  const H = b.hub || {}, T = H.theses || [];
  const live = T.filter((t) => ["EN_COURS", "EN_ATTENTE"].includes(t.status));
  const due = b.watch_due || [];
  const fold = (title, sub, inner) => `<details class="tp-fold"><summary><b>${esc(title)}</b><span class="muted">${sub}</span></summary><div class="tp-fold-body">${inner}</div></details>`;
  body.innerHTML = `${nav(`${right} <a class="muted" href="#macro/fil">fil des analyses</a>`)}<div class="subtab-body thx">
    ${b.ok === false ? failed(b, "Thèses") : ""}
    ${Object.entries(err).filter(([k]) => k !== "retail").map(([k, v]) => `<div class="note note-warn">${esc({ trend: "Tendance", hub_theses: "Thèses du Hub" }[k] || k)} indisponible : ${esc(v)}.</div>`).join("")}
    ${due.length ? card("À trancher aujourd'hui", anWatchTable(due.slice(0, 5)) + (due.length > 5
        ? `<details class="tp-fold"><summary><b>${int(due.length - 5)} autres</b><span class="muted">les plus anciens d'abord</span></summary><div class="tp-fold-body">${anWatchTable(due.slice(5))}</div></details>` : ""), { tag: `${int(due.length)} point${due.length > 1 ? "s" : ""} arrivé${due.length > 1 ? "s" : ""} à échéance · confirmé, infirmé ou caduc` }) : ""}
    ${open.length ? open.map((t) => tbMacroBlock(t, rows, sig, maps)).join("") : `<div class="card"><div class="empty">Aucune thèse macro ouverte. Une idée tracée dans
      <a href="#macro/recherche">Recherche macro</a> devient une thèse macro : <span class="mono">analysis_save</span> avec kind <span class="mono">these_macro</span>, une question, une mesure, une invalidation.</div></div>`}
    ${activeOrphans.length ? `<div class="block-head"><h3>Tickers sans thèse macro</h3><span class="muted">analyses actives qui ne se rattachent à aucune question macro</span></div>
      <div class="card tp-orph">${activeOrphans.map((r) => tbTicker(r, sig)).join("")}</div>` : ""}
    ${live.length ? `<div class="block-head"><h3>Thèses du Hub en cours</h3></div><div class="th-grid">${live.map(thesisCard).join("")}</div>` : ""}
    ${done.length ? `<div class="tp-folds">${fold("Thèses macro closes et écartées", `${int(done.length)} · figées, perdues comme gagnées`, `<div class="mt-grid">${done.map((t) => mtCard(t)).join("")}</div>`)}</div>` : ""}
  </div>`;
  bind();
}

async function macroGuideView(el, nav) {
  el.innerHTML = `<div id="v-body">${nav("")}<div class="subtab-body"><div class="skeleton">Lecture du guide…</div></div></div>`;
  const md = await fetch("/api/desk/guide").then((r) => (r.ok ? r.text() : Promise.reject(new Error(`guide : HTTP ${r.status}`))));
  const body = $("#v-body", el);
  if (!body) return;
  body.innerHTML = `${nav('<a class="muted" href="#macro/theses">← retour aux thèses</a> <a class="muted" href="/api/desk/doctrine" target="_blank" rel="noopener">doctrine</a>')}
    <div class="subtab-body"><article class="an-doc guide-doc"><div class="an-body">${mdDoc(md)}</div></article></div>`;
}

VIEWS.hub = async (el, { refresh = false } = {}) => {
  const raw = location.hash.slice(1).split("/");
  let sub = raw[1] || "";
  if (raw[0] === "recherche") sub = sub === "research" ? "research" : "recherche";
  sub = MACRO_LEGACY[sub] || sub;
  if (sub === "desk") { location.replace("#trading/desk"); return; }
  // #macro/analyses/<id> = une analyse du fil ; #macro/analyses seul = la routine du matin
  const tab = MACRO_TABS.some(([k]) => k === sub) || MACRO_HIDDEN[sub] ? sub : (S.macroTab || "theses");
  S.macroTab = MACRO_TABS.some(([k]) => k === tab) ? tab : MACRO_HIDDEN[tab] || "theses";
  const onTab = MACRO_HIDDEN[tab] || tab;
  const selId = raw[2];
  const anSel = tab === "analyses" && selId ? "fil" : tab;
  if (tab !== "modeles" && tab !== "hubdaily") {
    const seg = "";
    const nav = (rightHtml) => `<div class="subtabs"><nav>${MACRO_TABS.map(([k, label]) => `<a href="#macro/${k}" class="${k === onTab ? "on" : ""}">${esc(label)}</a>`).join("")}</nav>
      <div class="subtabs-right">${rightHtml} <a class="muted" href="/monitor" target="_blank" rel="noopener">World Monitor ↗</a></div></div>${seg}`;
    if (tab === "theses") return thesesCardsView(el, nav);
    if (tab === "recherche") return researchMapView(el, nav, selId && decodeURIComponent(selId));
    if (tab === "memoire") return memoryView(el, nav);
    if (tab === "research") { el.innerHTML = `${nav('<a class="muted" href="#macro/recherche">← Recherche macro</a>')}<div class="subtab-body" id="mr-rp"></div>`; return VIEWS.research($("#mr-rp", el), { refresh }); }
    return thesesCardsView(el, nav);
  }
  el.innerHTML = `<div id="v-body" class="skeleton">Lecture du Hub…</div>`;
  const load = () => api(`/api/hub?${refresh ? "refresh=1&" : ""}${S.macroDate ? `date=${encodeURIComponent(S.macroDate)}` : ""}`);
  const paint = (d) => {
    const body = $("#v-body", el);
    if (!body) return;
    if (!d.ok) { body.outerHTML = `<div id="v-body">${failed(d, "Horacle Hub")}${servicesCard("hub")}</div>`; paintServices(); return; }
    S.hubLast = d;
    S.refOrder = {};
    const g = d.digest || {}, tr = d.trend, z = d.zones;
    const status = (m) => `<span class="badge ${m.status === "ready" ? "ink" : m.status === "computing" ? "warn" : "neg"}">${esc(HUB_NAMES[m.id] || m.id)} · ${esc({ ready: "prêt", computing: "calcul…", error: "erreur" }[m.status] || m.status || "?")}${m.cache_age_hours != null ? ` · ${num(m.cache_age_hours, 1)} h` : ""}</span>`;
    const count = {};
    const tabs = `<div class="subtabs">
      <nav>${MACRO_TABS.map(([k, label]) => `<a href="#macro/${k}" class="${k === onTab ? "on" : ""}">${esc(label)}${count[k] ? `<span>${int(count[k])}</span>` : ""}</a>`).join("")}</nav>
      <div class="subtabs-right"><span class="macro-sync">${d.models.map(status).join(" ")}<span class="muted">synchronisé avec le Hub · 60 s</span></span>
        ${btn("Recalculer les modèles", { act: "hub-refresh-all" }, "btn-ghost btn-sm")}</div></div>`;

    let content = "";
    if (tab === "hubdaily") {
      if (g.ok) {
        content = `<div class="note">Rapport de recherche du Hub (gabarit du Hub, rédigé à part). La note de la doctrine est sous <a href="#macro/daily">Daily macro</a>.</div>${dailyMacro(g)}`;
      } else content = `<div class="note note-bad">Daily macro du Hub indisponible : ${esc(g.error || "—")}</div>`;
    } else {
      const zones = z ? z.zones : [];
      const maxEr = Math.max(1, ...zones.map((x) => Math.abs(x.expected_return_21j || 0)));
      const zk = (z && z.kpis) || {};
      const zoneBlock = z ? `
        <div class="note">Détail des modèles du Hub. L'essentiel (zones, candidats, publications) est sur le <a href="#macro/desk">Desk</a>.</div>
        <div class="block-head"><h3>Scoreboard des ${int(zones.length)} zones monétaires</h3><span class="muted">rendement attendu 21 j (pb) · piliers inflation, croissance, emploi (score et percentile) · santé · au ${esc(z.as_of || "—")}</span></div>
        ${kpis([["Régime", esc(zk["Regime Label"] || "—"), `probabilité ${esc(zk["Regime Prob"] || "—")} · ${esc(zk["Regime Zones On"] || "")} zones actives`],
          ["Plus haussière", esc(zk["Top Bull Zone"] || "—"), esc(zk["Top Bull Val"] || ""), "pos"], ["Plus baissière", esc(zk["Top Bear Zone"] || "—"), esc(zk["Top Bear Val"] || ""), "neg"],
          ["Santé", esc(zk["Health Summary"] || "—")]])}
        <div class="zc-grid">${zones.map((x) => zoneCard(x, maxEr)).join("")}</div>
        ${card("Inflation, taux directeur et taux réel par zone", zonesCompare(zones), { tag: "dernière valeur · monetary_zones" })}` : `<div class="note note-bad">Zones monétaires non prêtes.</div>`;
      const sm = (tr && tr.summary) || {};
      const trCard = tr ? card("Tendance", `
        ${kpis([["Régime", esc(sm.regime || "—"), sm.regime_p != null ? `percentile ${num(sm.regime_p, 0)}` : ""],
          ["Haussiers", int(sm.up), "", "pos"], ["Baissiers", int(sm.down), "", "neg"], ["Neutres", int(sm.neutral), `bande ±${int(sm.neutral_band || 20)}`],
          ["Piliers alignés", int(sm.aligned), `${int(sm.renforce)} se renforcent · ${int(sm.aggrave)} s'aggravent`]], "kpi-grid-5")}
        ${trendTable(tr)}`, { tag: `${(tr.rows || []).length} plus forts |score| sur ${int(tr.n)} · au ${esc(tr.asof || "—")}` }) : `<div class="note note-bad">Tendance du Hub indisponible.</div>`;
      content = `${zoneBlock}
        <div id="hub-unified"></div>
        <div class="block-head"><h3>Tendance</h3><span class="muted">score global −100..+100 et quatre piliers, chiffres du Hub tels quels · <a href="http://127.0.0.1:8000/#tendance" target="_blank" rel="noopener">ouvrir dans le Hub</a></span></div>
        ${trCard}${servicesCard("hub")}`;
    }
    body.outerHTML = `<div id="v-body">${tabs}<div class="subtab-body">${content}</div></div>`;
    paintServices();
    const hubUni = $("#hub-unified", el);
    if (hubUni) api(`/api/macro/unified${refresh ? "?refresh=1" : ""}`).then((u) => { const bx = $("#hub-unified", el); if (bx) bx.innerHTML = macroUnifiedHtml(u); }).catch(() => {});
    const dm = $(".dm2", el);
    if (dm) bindDaily(dm, g);
    const sel = $("#dm-date", el);
    if (sel) sel.onchange = (e) => { S.macroDate = e.target.value === (g.available_dates || [])[0] ? null : e.target.value; render(); };
  };
  // Changer de sous-onglet repeint aussitôt depuis la dernière lecture (même édition), puis relit le Hub.
  const key = S.macroDate || "";
  const cachedOk = S.hubLast && S.hubKey === key && !refresh;
  let d = cachedOk ? S.hubLast : await load();
  paint(d);
  S.hubKey = key;
  let stamp = macroStamp(d);
  if (cachedOk) load().then((nd) => { if (macroStamp(nd) !== stamp) { stamp = macroStamp(nd); d = nd; paint(nd); } }).catch(() => {});
  // Synchro : le Hub (ou Gemini, ou une session) régénère le digest, les modèles ou les thèses → la vue suit.
  S.timers.push(setInterval(async () => {
    if (document.hidden) return;
    try {
      const nd = await load();
      const ns = macroStamp(nd);
      if (ns !== stamp) { stamp = ns; d = nd; const y = window.scrollY; paint(nd); window.scrollTo(0, y); toast("Macro mise à jour depuis le Hub"); }
    } catch { /* Hub injoignable : on garde l'affichage */ }
  }, 60000));
};

// ── Trading › Desk : l'exécution (positions, ticket, journal), sortie de Macro Research ──────────────────────
VIEWS.desk = (el) => deskView(el, (right) => (right ? `<div class="seg-row"><span></span><span>${right}</span></div>` : ""));

// ── Macro Research › Recherche macro : cartes causales (web/canvas.js) ──────────────────────────────────────
async function researchMapView(el, nav, mapId) {
  if (S.cmEditor) { try { S.cmEditor.destroy(); } catch { /* déjà détruit */ } S.cmEditor = null; }
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  el.innerHTML = `${nav('<a class="muted" href="#macro/research" title="Research Platform : sources, ingestion, service">Research Platform</a> <span class="muted">les agents lisent et écrivent ces cartes (outils causal_map_*)</span>')}
    <div class="subtab-body" id="cm-root"></div>`;
  if (!window.HoMap) { $("#cm-root", el).innerHTML = '<div class="note note-bad">Éditeur de cartes non chargé (web/canvas.js).</div>'; return; }
  S.cmEditor = window.HoMap.mount($("#cm-root", el), {
    mapId: mapId ? mapId.split("?")[0] : null,
    thesis: q.get("thesis") || "",
    helpers: { esc, safeUrl, toast, mdInline },
    // l'adresse suit la carte ouverte, sans repeindre la vue
    onOpen: (id) => { const h = id ? `#macro/recherche/${encodeURIComponent(id)}` : "#macro/recherche"; if (location.hash !== h) history.replaceState(null, "", h); },
  });
  const stop = () => { if (!$("#cm-root")) { try { S.cmEditor && S.cmEditor.destroy(); } catch { /* */ } S.cmEditor = null; window.removeEventListener("hashchange", stop); } };
  window.addEventListener("hashchange", stop);
}

// ── Macro Research › News & Calendrier : boîte d'alertes à traiter, fil temps réel et calendrier ─────────────
async function newsView(el, nav) {
  AL.status = AL.status || "open";
  el.innerHTML = `${nav('<a class="muted" href="#reglages/alert_rules">règles d\'alerte</a>')}
    <div class="subtab-body"><div id="nw-live"></div><details class="tp-fold nw-al" open><summary><b>À traiter</b><span class="muted" id="nw-al-n">boîte d'alertes</span></summary>
      <div class="tp-fold-body" id="nw-al"></div></details></div>`;
  const alBox = $("#nw-al", el), live = $("#nw-live", el);
  const paintAl = async () => {
    await VIEWS.alertes(alBox);
    const n = alBox.querySelectorAll(".al-it.new").length;
    const lab = $("#nw-al-n", el);
    if (lab) lab.textContent = n ? `${n} nouvelle${n > 1 ? "s" : ""} · squawk, presse, données fortes` : "rien de nouveau · squawk, presse, données fortes";
  };
  await Promise.all([VIEWS.veille(live), paintAl()]);
  S.timers.push(setInterval(() => { if (!document.hidden) paintAl().catch(() => {}); }, 30000));
}

// ── Macro Research › Analyses › Ce matin : lectures obligatoires, avis de Léo, idées clés, l'essentiel du jour ──
const MR_STANCE = [["accord", "D'accord"], ["nuance", "Nuancé"], ["desaccord", "Pas d'accord"]];
function mrRead(r) {
  const when = r.published ? new Date(r.published).toLocaleString("fr-FR", { weekday: "short", hour: "2-digit", minute: "2-digit" }) : "";
  const done = !!(r.opinion || "").trim();
  return `<div class="mr-read ${done ? "done" : ""}" data-ref="${esc(r.ref)}">
    <div class="mr-read-h">${link(r.url, esc(r.title))}${r.slot === "ing" ? '<span class="badge ink">lecture fixe</span>' : ""}</div>
    <div class="meta">${esc([r.source, when, (r.zones || []).join(" "), r.ref].filter(Boolean).join(" · "))}</div>
    <textarea placeholder="Mon avis : ce que je retiens, ce que je conteste, ce que ça change pour nos thèses">${esc(r.opinion || "")}</textarea>
    <div class="mr-acts"><div class="seg">${MR_STANCE.map(([k, l]) => `<button data-mr-stance="${k}" class="${r.stance === k ? "on" : ""}">${l}</button>`).join("")}</div>
      <button class="btn btn-sm" data-mr-save>Enregistrer</button>${done ? `<span class="muted">avis enregistré${r.updated_at ? ` · ${esc(String(r.updated_at).slice(11, 16))} UTC` : ""}</span>` : ""}</div></div>`;
}
function mrIdea(i) {
  return `<div class="mr-read ${i.stance ? "done" : ""}" data-idea="${int(i.id)}">
    <div class="mr-read-h"><b>${esc(i.text)}</b><span class="muted">${esc(i.source || "")}</span></div>
    ${(i.refs || []).length ? `<div class="meta">${esc(i.refs.join(" · "))}</div>` : ""}
    <textarea placeholder="Pourquoi">${esc(i.opinion || "")}</textarea>
    <div class="mr-acts"><div class="seg">${MR_STANCE.map(([k, l]) => `<button data-mr-istance="${k}" class="${i.stance === k ? "on" : ""}">${l}</button>`).join("")}</div></div></div>`;
}
async function morningView(el, nav) {
  el.innerHTML = `${nav("")}<div class="subtab-body"><div class="skeleton">Lectures du matin…</div></div>`;
  const [b, cal, note, al, sc] = await Promise.all([
    apiFetch("/api/morning").catch((e) => ({ ok: false, error: e.message })),
    apiFetch("/api/live/calendar?days_back=0&days_ahead=1").catch(() => ({ ok: false })),
    api("/api/macro/daily").catch(() => ({ ok: false })),
    apiFetch("/api/alerts?status=new&limit=6&days=2").catch(() => ({ ok: false })),
    apiFetch("/api/scorecard").catch(() => ({ ok: false }))]);
  const body = $(".subtab-body", el);
  if (!body) return;
  if (b.ok === false) { body.innerHTML = failed(b, "Routine du matin"); return; }
  const [rd, rn] = b.progress.reads, [id, inn] = b.progress.ideas;
  const now = Date.now() / 1000;
  const evs = ((cal && cal.events) || []).filter((e) => e.importance === 1 && e.ts && e.ts > now - 6 * 3600 && e.ts < now + 30 * 3600);
  const n = note && note.note;
  const status = b.complete ? '<b class="pos">Routine faite.</b> Les agents partent de mes avis pour le daily.'
    : `<b class="warn">À faire avant le daily.</b> ${int(rn - rd)} lecture${rn - rd > 1 ? "s" : ""} et ${int(inn - id)} idée${inn - id > 1 ? "s" : ""} sans avis ; sans eux, pas de daily.`;
  body.innerHTML = `<div class="note">${status}</div>
    <div class="mr-grid">
      <div>${card(`Lectures du ${esc(longDay(b.day))}`, b.reads.length ? b.reads.map(mrRead).join("")
          : '<div class="empty">Aucune lecture trouvée : Research Platform injoignable ou rien de publié depuis 24 h.</div>',
        { tag: `${int(rd)}/${int(rn)} avis · ING Think FX Daily puis les 3 meilleurs articles du jour`, actions: btn("Rechoisir", { act: "mr-refresh" }, "btn-ghost btn-sm") })}
        ${card("Idées clés à trancher", `${b.ideas.length ? b.ideas.map(mrIdea).join("") : '<div class="empty">Aucune idée proposée. Les agents en proposent (outil morning_idea_add) ; je peux noter la mienne.</div>'}
          <div class="mr-idea-add"><input class="input" id="mr-idea" placeholder="Mon idée du jour, une phrase falsifiable"><button class="btn btn-sm" data-mr-add>Ajouter</button></div>`,
        { tag: `${int(id)}/${int(inn)} tranchées` })}</div>
      <div>${card("Publications fortes", evs.length ? `<ul class="mr-ev">${evs.map((e) => `<li><span class="t">${lvTime(e.ts)}</span><b class="mono">${esc(e.ccy || e.country || "")}</b>
          <span>${esc(e.title)}${e.released ? ` · <b>${lvVal(e.actual, e.unit)}</b> ${lvSurp(e.surprise, e.unit)}` : e.forecast != null ? ` <span class="faint">attendu ${lvVal(e.forecast, e.unit)}</span>` : ""}</span></li>`).join("")}</ul>`
          : '<div class="empty">Aucune publication forte dans les 30 h.</div>', { tag: "dernières 6 h et 30 h à venir", actions: '<a class="muted" href="http://127.0.0.1:8000/#/calendrier" target="_blank" rel="noopener">calendrier du Hub →</a>' })}
        ${card("Alertes nouvelles", (al.items || []).length ? `<ul class="mr-ev">${al.items.map((x) => `<li><span class="t">${lvTime(x.ts)}</span><span>${link(x.url, esc(x.title))}</span></li>`).join("")}</ul>`
          : '<div class="empty">Rien de nouveau.</div>', { tag: `${int((al.counts || {}).new || 0)} à lire`, actions: '<a class="muted" href="http://127.0.0.1:8000/#/infos" target="_blank" rel="noopener">infos du Hub →</a>' })}
        ${card("Dernier daily", n ? `<p><b>${esc(longDay(n.day))}</b> ${anDec(n.decision)}</p>${n.verdict ? `<p>${mdInline(n.verdict)}</p>` : ""}<a class="muted" href="http://127.0.0.1:8000/#/brief" target="_blank" rel="noopener">Brief du Hub →</a>`
          : '<div class="empty">Aucun daily enregistré.</div>')}
        ${sc && sc.ok !== false ? card("Bilan", `<p>${int(sc.n_judged)} analyse${sc.n_judged > 1 ? "s" : ""} jugée${sc.n_judged > 1 ? "s" : ""} sur ${int(sc.n)}${sc.hit_rate != null ? ` · réussite ${pct(sc.hit_rate, 0)}` : ""}.</p><a class="muted" href="#macro/bilan">détail →</a>`) : ""}</div>
    </div>`;
  const reload = () => morningView(el, nav);
  const send = async (path, payload, ok) => { try { await post(path, payload); if (ok) toast(ok); reload(); } catch (e) { toast(e.message, true); } };
  body.onclick = async (ev) => {
    const st = ev.target.closest("[data-mr-stance]");
    if (st) { st.parentElement.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === st)); return; }
    const save = ev.target.closest("[data-mr-save]");
    if (save) {
      const box = save.closest(".mr-read"), on = box.querySelector("[data-mr-stance].on");
      await send("/api/morning/read", { day: b.day, ref: box.dataset.ref, opinion: box.querySelector("textarea").value, stance: on ? on.dataset.mrStance : null }, "Avis enregistré");
      return;
    }
    const is = ev.target.closest("[data-mr-istance]");
    if (is) {
      const box = is.closest(".mr-read");
      await send(`/api/morning/ideas/${box.dataset.idea}`, { stance: is.dataset.mrIstance, opinion: box.querySelector("textarea").value });
      return;
    }
    if (ev.target.closest("[data-mr-add]")) {
      const t = $("#mr-idea", body).value.trim();
      if (!t) return;
      await send("/api/morning/ideas", { text: t, source: "léo", day: b.day });
      return;
    }
    if (ev.target.closest('[data-act="mr-refresh"]')) {
      ev.stopPropagation();
      await apiFetch("/api/morning?refresh=1");
      reload();
    }
  };
}

VIEWS.research = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("research") + `<div id="v-body" class="skeleton">Interrogation de la plateforme…</div>`;
  paintServices();
  const load = (r) => api(`/api/research${r ? "?refresh=1" : ""}`);
  const paint = (d) => {
  const o = d.overview;
  const b = d.board;
  const w = d.windows || {};
  const body = $("#v-body", el);
  if (!body) return;
  body.outerHTML = `<div id="v-body">
    ${o.ok ? kpis([["Documents", int(o.total), `${int(o.with_full_text)} en texte intégral`], ["Nouveaux 24 h", int(o.in_24h), "compteur de la plateforme"],
      ["Santé des sources", esc(o.health.overall), `${o.health.counts.ingested_sources} sources ingérées · ${o.health.counts.portal} portails`, o.health.overall === "ok" ? "" : "warn"],
      ["Sources en erreur", int(o.health.counts.error), `${o.health.counts.warning} en alerte`, o.health.counts.error ? "neg" : ""],
      [`Sentiment global ${int(w.board_days)} j`, b.ok ? esc(b.global?.regime || "—") : "—", b.ok ? `score ${num(b.global?.raw_score, 3)} · pct ${num(b.global?.historical_percentile, 1)}` : ""]], "kpi-grid-5") : failed(o, "Research Platform")}
    <div class="card-head" style="margin:-4px 0 14px"><span></span><div class="card-actions">
      ${btn("Lancer une ingestion", { act: "ingest" }, "btn btn-sm")}${(apiDocs("research") ? btn("API ↗", { act: "open", url: apiDocs("research") }) : "")}</div></div>
    ${b.ok ? card(`Sentiment par bloc · ${int(w.board_days)} j`, table(["Bloc", ">Docs", ">Score", "Régime", ">Positifs", ">Négatifs"], b.blocs.map((x) => `<tr>
      <td class="mono">${esc(x.bloc)}</td><td class="r">${int(x.count)}</td><td class="r ${sign(x.score)}">${num(x.score, 3)}</td><td>${esc(x.regime)}</td>
      <td class="r">${int(x.positive)}</td><td class="r">${int(x.negative)}</td></tr>`)), { tag: "FinBERT : ton du texte, pas un signal" }) : ""}
    <div class="grid-2">
      ${card(`Impact ${int(w.top_hours)} h`, failed(d.top, "Research") + paperList(d.top.papers))}
      ${card(`Banques centrales & institutions · ${int(w.institutional_days)} j`, failed(d.institutional, "Research") + paperList(d.institutional.papers, { showImpact: false }))}
    </div>
    <div class="grid-2">
      ${card("arXiv q-fin · derniers PDF", failed(d.arxiv, "arXiv") + arxivList(d.arxiv.papers))}
      <div>
        ${card("Agenda", d.events.ok && d.events.events.length ? `<ul class="list">${d.events.events.map((e) => `<li>${esc(e.title || e.event || "")}<div class="meta">${esc(e.country || e.currency || "")} · ${esc(e.date || e.time || "")} · ${esc(e.impact || "")}</div></li>`).join("")}</ul>`
          : `<div class="empty">${esc(d.events.error || "Aucun événement à fort impact dans le flux ForexFactory.")}</div>`)}
        ${o.ok ? card("Sources en erreur", table(["Source", "Statut", ">Jours"], o.failing.map((s) => `<tr><td>${esc(s.name)}</td><td><span class="badge neg">${esc(s.status)}</span></td><td class="r">${int(s.days_since_last)}</td></tr>`), "Aucune.")) : ""}
      </div>
    </div></div>`;
  };
  // Réactif : relu toutes les 60 s (le cache du pont dure 30 s) ; repeint seulement si le flux a bougé.
  const stamp = (d) => JSON.stringify([d.overview && d.overview.total, d.overview && d.overview.in_24h, ((d.top || {}).papers || []).map((p) => p.ref || p.url),
    ((d.institutional || {}).papers || []).slice(0, 5).map((p) => p.ref || p.url), ((d.arxiv || {}).papers || []).slice(0, 3).map((p) => p.url),
    (d.board || {}).global, ((d.events || {}).events || []).length]);
  let d = await load(refresh);
  paint(d);
  let st = stamp(d);
  S.timers.push(setInterval(async () => {
    if (document.hidden) return;
    try { const nd = await load(); const ns = stamp(nd); if (ns !== st) { st = ns; d = nd; const y = window.scrollY; paint(nd); paintServices(); window.scrollTo(0, y); } } catch { /* plateforme injoignable */ }
  }, 60000));
};

function actDur(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  if (s === 0) return "0 min";
  const h = Math.floor(s / 3600);
  const m = Math.round((s % 3600) / 60);
  if (h === 0) return `${Math.max(1, m)} min`;
  return m ? `${h} h ${String(m).padStart(2, "0")}` : `${h} h`;
}

VIEWS.activity = async (el, { refresh = false } = {}) => {
  const gen = S.renderGen;
  const period = S.actPeriod || "today";
  el.innerHTML = `<div class="skeleton">Agrégation du temps Mac, Temps d'écran iPhone, GitHub et livrables…</div>`;
  const d = await api(`/api/activity?period=${encodeURIComponent(period)}${refresh ? "&refresh=1" : ""}`);
  if (gen !== S.renderGen) return;
  if (!d.ok) { el.innerHTML = failed(d, "Productivité & Rendement"); return; }

  const k = d.kpis || {};
  const sn = d.sensors || {};
  const st = sn.screentime || {};
  const gh = d.github || {};
  const cat = d.catalog || [];
  const projOpts = (selected) => cat.map((p) => `<option value="${esc(p.id)}" ${p.id === selected ? "selected" : ""}>${esc(p.name)}</option>`).join("");

  const sensorDot = (ok, warn = false) => `<i class="act-dot ${ok ? "ok" : warn ? "warn" : "bad"}"></i>`;
  const macOk = sn.mac_tracker?.active;
  const axOk = sn.mac_tracker?.accessibility_ok;
  const stOk = st.ok;
  const ghOk = sn.github?.ok;

  const permBanner = st.permission_required ? `
    <div class="act-perm">
      <div class="act-perm-title">Temps d'écran Mac + iPhone bloqué par macOS (Accès complet au disque requis)</div>
      <div>Pour importer automatiquement tes usages Mac &amp; iPhone (<code>knowledgeC.db</code>), autorise le binaire Python de l'orchestrateur dans <b>Réglages Système → Confidentialité et sécurité → Accès complet au disque</b> :</div>
      <code>${esc(st.grant_binary || "")}</code>
      <div class="vps-actions" style="margin-top:8px">
        ${btn("Ouvrir Réglages Disque", { act: "act-open-settings", pane: "full_disk" }, "btn btn-sm")}
        ${btn("Retester la lecture", { act: "act-sync" }, "btn-ghost btn-sm")}
        ${!axOk ? btn("Ouvrir Accessibilité (titres fenêtres)", { act: "act-open-settings", pane: "accessibility" }, "btn-ghost btn-sm") : ""}
      </div>
    </div>` : "";

  const gaps = d.pending_gaps || [];
  const gapsCard = gaps.length ? card("Absences à qualifier (retour d'inactivité Mac)", gaps.map((g) => `
    <div class="act-gap">
      <div>
        <b>${esc(g.day)} · ${esc(g.start_hm)} → ${esc(g.end_hm)}</b> (${esc(actDur(g.duration_s))})
        ${g.suggested_label ? `<span class="badge ink" style="margin-left:8px">Agenda : ${esc(g.suggested_label)}</span>` : ""}
      </div>
      <div class="act-gap-actions">
        ${g.suggested_project ? btn(`Valider ${g.suggested_label || g.suggested_project}`, { act: "act-gap", id: g.id, project: g.suggested_project, kind: "VALUE", note: g.suggested_label || "", status: "resolved" }, "btn btn-sm") : ""}
        ${btn("EDHEC", { act: "act-gap", id: g.id, project: "edhec", kind: "VALUE", note: "Cours / Révisions hors-Mac", status: "resolved" }, "btn-ghost btn-sm")}
        ${btn("Trading / Desk", { act: "act-gap", id: g.id, project: "trading", kind: "VALUE", note: "Analyse / Marché hors-Mac", status: "resolved" }, "btn-ghost btn-sm")}
        ${btn("Admin / Perso", { act: "act-gap", id: g.id, project: "perso", kind: "VALUE", note: "Hors-Mac", status: "resolved" }, "btn-ghost btn-sm")}
        ${btn("Pause / Neutre", { act: "act-gap", id: g.id, project: "neutral", kind: "NEUTRAL", note: "Pause / Repas", status: "resolved" }, "btn-ghost btn-sm")}
        ${btn("Ignorer", { act: "act-gap", id: g.id, project: "neutral", kind: "NEUTRAL", note: "", status: "ignored" }, "btn-ghost btn-sm")}
      </div>
    </div>`).join(""), { tag: `${gaps.length} en attente` }) : "";

  const sigBadge = (s) => {
    if (s === "high_output") return '<span class="badge pos">Fort rendement</span>';
    if (s === "low_output") return '<span class="badge warn">Temps sans output</span>';
    if (s === "waste") return '<span class="badge neg">Waste</span>';
    return '<span class="badge">Nominal</span>';
  };

  const projRows = (d.projects || []).map((p) => {
    const dels = (p.deliverables || []).map((x) => `<span class="act-chip">${esc(x.label)}</span>`).join("") || '<span class="muted">—</span>';
    const topTopics = (p.topics || []).slice(0, 2).map((t) => esc(t)).join(" · ");
    const ghCell = p.commits || p.prs
      ? `${int(p.commits)} commit${p.commits > 1 ? "s" : ""}<div class="muted">+${int(p.insertions)} / -${int(p.deletions)}${p.prs ? ` · ${int(p.prs)} PR` : ""}</div>`
      : '<span class="muted">—</span>';
    return `<tr>
      <td><b>${esc(p.name)}</b><div class="muted">${esc(p.kind)}${topTopics ? ` · ${topTopics}` : ""}</div></td>
      <td class="r num"><b>${esc(actDur(p.total_s))}</b></td>
      <td style="min-width:110px">${bar(p.share)}<div class="muted">${pct(p.share, 0)}</div></td>
      <td class="r num muted">${esc(actDur(p.mac_s))}</td>
      <td class="r num muted">${esc(actDur(p.ios_s))}</td>
      <td class="r num muted">${esc(actDur(p.offmac_s))}</td>
      <td class="r num">${p.deep_work_s ? `${esc(actDur(p.deep_work_s))}<div class="muted">${int(p.deep_blocks)} bloc${p.deep_blocks > 1 ? "s" : ""}</div>` : "—"}</td>
      <td>${ghCell}</td>
      <td>${dels}</td>
      <td>${sigBadge(p.signal)}</td>
    </tr>`;
  });

  const workItems = (d.work_summary || []).map((p) => {
    const subParts = [];
    if (p.mac_s) subParts.push(`Mac ${actDur(p.mac_s)}`);
    if (p.ios_s) subParts.push(`iPhone ${actDur(p.ios_s)}`);
    if (p.offmac_s) subParts.push(`Hors-Mac ${actDur(p.offmac_s)}`);
    const topicsHtml = (p.topics || []).length
      ? `<ul class="act-work-topics">${p.topics.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`
      : '<div class="muted">Activité mesurée sans note/commit rattaché sur cette fenêtre.</div>';
    const delHtml = (p.deliverables || []).length
      ? `<div style="margin-top:auto;padding-top:4px">${p.deliverables.map((x) => `<span class="act-chip">${esc(x.label)}</span>`).join("")}</div>`
      : "";
    return `<div class="act-work-item">
      <div class="act-work-head">
        <div><b>${esc(p.name)}</b> <span class="muted num">(${pct(p.share, 0)})</span></div>
        <div class="num"><b>${esc(actDur(p.total_s))}</b> ${sigBadge(p.signal)}</div>
      </div>
      <div class="muted">${esc(subParts.join(" · ") || "Livrables sans temps capteur")}</div>
      ${topicsHtml}
      ${delHtml}
    </div>`;
  });
  const workCard = card(
    "Sur quoi j'ai travaillé (Chantiers & Projets)",
    workItems.length ? `<div class="act-work-grid">${workItems.join("")}</div>` : '<div class="empty">Aucun chantier actif sur cette période.</div>',
    { tag: `${workItems.length} projet(s)` }
  );

  const hours = d.timeline?.hours || [];
  const maxHr = Math.max(1800, ...hours.map((h) => h.value_s + h.waste_s + h.neutral_s));
  const timelineHtml = `
    <div class="act-timeline">${hours.map((h) => {
      const tot = h.value_s + h.waste_s + h.neutral_s;
      const hv = Math.round((h.value_s / maxHr) * 48);
      const hw = Math.round((h.waste_s / maxHr) * 48);
      const hn = Math.round((h.neutral_s / maxHr) * 48);
      const tip = `${String(h.hour).padStart(2, "0")}h · ${actDur(tot)}${h.top_project ? ` (${h.top_project})` : ""}`;
      return `<div class="act-hr" title="${esc(tip)}">
        ${hn ? `<div class="act-hr-neu" style="height:${hn}px"></div>` : ""}
        ${hw ? `<div class="act-hr-wst" style="height:${hw}px"></div>` : ""}
        ${hv ? `<div class="act-hr-val" style="height:${hv}px"></div>` : ""}
      </div>`;
    }).join("")}</div>
    <div class="act-hr-axis"><span>00h</span><span>04h</span><span>08h</span><span>12h</span><span>16h</span><span>20h</span></div>
    <div class="section">Derniers blocs (${esc(d.timeline?.day || "")})</div>
    ${table(["Début", "Durée", "Projet", "Appareil", "Contexte"],
      (d.timeline?.blocks || []).slice(-12).reverse().map((b) => `<tr>
        <td class="nowrap mono">${esc(b.start_hm)}–${esc(b.end_hm)}</td>
        <td class="nowrap num">${esc(actDur(b.duration_s))}</td>
        <td class="nowrap"><select class="act-sel" data-act-block-reclassify="1" data-day="${esc(d.timeline?.day || "")}" data-start="${esc(b.start_ts)}" data-end="${esc(b.end_ts)}">${projOpts(b.project)}</select> <span class="badge ${b.kind === "WASTE" ? "neg" : b.kind === "VALUE" ? "pos" : ""}">${esc(b.kind)}</span></td>
        <td class="nowrap muted">${esc(b.device)}</td>
        <td class="muted">${esc(b.window_title || b.app_name || "—")}</td>
      </tr>`), "Aucun bloc enregistré sur ce jour.")}`;

  const trend = d.daily_trend || [];
  const maxDay = Math.max(3600, ...trend.map((x) => x.value_s + x.waste_s + x.neutral_s));
  const trendSlice = trend.slice(-14);
  const trendHtml = `
    <div class="act-trend" style="grid-template-columns:repeat(${Math.max(1, trendSlice.length)}, minmax(0, 1fr))">
      ${trendSlice.map((x) => {
        const hv = Math.round((x.value_s / maxDay) * 68);
        const hw = Math.round((x.waste_s / maxDay) * 68);
        const hn = Math.round((x.neutral_s / maxDay) * 68);
        const lb = x.day.slice(5);
        return `<div class="col" style="text-align:center" title="${esc(`${x.day} · Value ${actDur(x.value_s)} · Waste ${actDur(x.waste_s)} · ${x.commits} commits`)}">
          <div class="muted" style="font-size:10px;margin-bottom:3px">${x.commits ? `${x.commits}c` : ""}</div>
          <div class="act-stack">
            ${hn ? `<div class="act-hr-neu" style="height:${hn}px"></div>` : ""}
            ${hw ? `<div class="act-hr-wst" style="height:${hw}px"></div>` : ""}
            ${hv ? `<div class="act-hr-val" style="height:${hv}px"></div>` : ""}
          </div>
          <div class="muted" style="font-size:10px;margin-top:4px">${esc(lb)}</div>
        </div>`;
      }).join("")}
    </div>
    <div class="muted" style="margin-top:10px">Noir = Value · Rouge = Waste · Gris = Neutre · Label haut = commits Git</div>`;

  const devCards = (d.devices || []).map((dev) => `
    <div style="margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px">
        <b>${esc(dev.device)}</b>
        <span class="num muted">${esc(actDur(dev.total_s))} (Value ${esc(actDur(dev.value_s))} · Waste ${esc(actDur(dev.waste_s))})</span>
      </div>
      ${table(["Application", ">Durée", "Projet assigné"], (dev.top_apps || []).slice(0, 8).map((a) => `<tr>
        <td>${esc(a.app_name)}<div class="muted mono" style="font-size:10.5px">${esc(a.bundle_id)}</div></td>
        <td class="r num">${esc(actDur(a.seconds))}</td>
        <td><select class="act-sel" data-act-reclassify="1" data-bundle="${esc(a.bundle_id)}" data-app="${esc(a.app_name)}">${projOpts(a.project)}</select></td>
      </tr>`), "Aucune app.")}
    </div>`).join("") || '<div class="empty">Aucune donnée Temps d\'écran ou capteur sur cette période.</div>';

  const hmDays = gh.daily || [];
  const ghLevel = (c) => (c >= 10 ? "l4" : c >= 5 ? "l3" : c >= 2 ? "l2" : c >= 1 ? "l1" : "");
  const ghHtml = `
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:4px">
      <span class="muted">30 derniers jours (${int(gh.total_commits)} commits · +${int(gh.total_insertions)} / -${int(gh.total_deletions)} lignes)</span>
      <span class="badge ${gh.streak_days ? "pos" : ""}">Streak ${int(gh.streak_days)} j</span>
    </div>
    <div class="act-hm">${hmDays.map((x) => `<div class="act-hm-cell ${ghLevel(x.commits)}" title="${esc(`${x.day} : ${x.commits} commit(s), ${x.pushes} push(s)`)}">${x.commits || ""}</div>`).join("")}</div>
    ${table(["Dépôt", "Projet", "Dernier push", "Statut"], (gh.repos || []).slice(0, 8).map((r) => `<tr>
      <td>${link(r.url, esc(r.name))}</td>
      <td class="muted">${esc(r.project)}</td>
      <td class="nowrap muted">${esc(ago(r.pushed_at))}</td>
      <td><span class="badge">${r.is_private ? "privé" : "public"}</span></td>
    </tr>`), "Aucun dépôt GitHub détecté.")}
    ${(gh.recent_commits || []).length ? `<div class="section">Derniers commits</div>${table(["Projet", "Branche", "Message", "Agent"], (gh.recent_commits || []).slice(0, 8).map((c) => `<tr>
      <td class="nowrap"><b>${esc(c.project)}</b></td>
      <td class="mono muted">${esc(c.branch)}</td>
      <td>${esc(c.subject)} <span class="muted">(${int(c.files)}f)</span></td>
      <td class="nowrap muted">${esc(c.agent)} · ${esc(ago(c.at))}</td>
    </tr>`))}` : ""}`;

  const userRules = (d.rules || []).filter((r) => !r.builtin);
  const todayIso = d.day_to || new Date().toISOString().slice(0, 10);

  el.innerHTML = `
    <div class="act-bar">
      <div class="act-seg">
        ${btn("Aujourd'hui", { act: "act-period", period: "today" }, period === "today" ? "btn btn-sm" : "btn-ghost btn-sm")}
        ${btn("7 jours", { act: "act-period", period: "7d" }, period === "7d" ? "btn btn-sm" : "btn-ghost btn-sm")}
        ${btn("30 jours", { act: "act-period", period: "30d" }, period === "30d" ? "btn btn-sm" : "btn-ghost btn-sm")}
      </div>
      <div class="act-sensors">
        <span class="act-sensor">${sensorDot(macOk)} Capteur Mac</span>
        <span class="act-sensor">${sensorDot(axOk, macOk)} Titres fenêtres</span>
        <span class="act-sensor">${sensorDot(stOk, st.permission_required)} Temps d'écran (${stOk ? esc((st.devices || []).join("+") || "Mac") : "bloqué"})</span>
        <span class="act-sensor">${sensorDot(ghOk, true)} GitHub (${ghOk ? "sync" : "local seul"})</span>
        ${btn("Synchroniser", { act: "act-sync" }, "btn-ghost btn-sm")}
      </div>
    </div>
    ${permBanner}
    ${gapsCard}
    ${kpis([
      ["Temps actif", esc(actDur(k.total_s)), `Mac ${actDur(k.mac_s)} · iPhone ${actDur(k.ios_s)} · Hors-Mac ${actDur(k.offmac_s)}`],
      ["Value ratio", pct(k.value_ratio, 0), `${actDur(k.value_s)} value · ${actDur(k.waste_s)} waste`],
      ["Deep Work (>=45m)", esc(actDur(k.deep_work_s)), k.deep_work_pct != null ? `${pct(k.deep_work_pct, 0)} du temps Value` : "—"],
      ["Fragmentation", `${num(k.switches_per_hour, 1)} / h`, "changements de projet / h"],
      ["GitHub", `${int(k.commits)} commits`, `${int(k.prs)} PRs · streak ${int(k.streak_days)} j`],
      ["Livrables métier", int(k.deliverables_count), "commits + backtests + analyses + Anki"],
    ], "kpi-grid-6")}
    ${workCard}
    ${card("Allocation & Rendement par projet", table(
      ["Projet", ">Temps total", "Part", ">Mac", ">iPhone", ">Hors-Mac", ">Deep Work", "GitHub", "Résultats / Livrables", "Signal"],
      projRows,
      "Aucune activité mesurée sur cette période."
    ), { tag: `${esc(d.day_from)} → ${esc(d.day_to)}` })}
    <div class="grid-2">
      ${card("Timeline du jour (00h–24h)", timelineHtml, { tag: esc(d.timeline?.day || "") })}
      ${card("Tendance Value vs Waste & Commits", trendHtml, { tag: `${trendSlice.length} jours` })}
    </div>
    <div class="grid-2">
      ${card("Temps d'écran · Mac & iPhone", devCards, { tag: stOk ? esc((st.devices || []).join(" · ")) : "permission requise" })}
      ${card("Avancement GitHub", ghHtml, { tag: esc(gh.owner || "OptiWealthSolutions") })}
    </div>
    <details class="card" style="padding:14px 18px">
      <summary style="cursor:pointer;font-size:11.5px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase">
        Saisie hors-Mac & Règles de classement (${int(userRules.length)} règle(s) perso · ${int((d.unclassified || []).length)} non classée(s))
      </summary>
      <div class="section">Ajouter un bloc hors-Mac (cours, lecture papier, réunion)</div>
      <form id="act-manual-form" class="act-form">
        <label>Jour<input class="input" type="date" name="day" value="${esc(todayIso)}" required></label>
        <label>Début<input class="input" type="time" name="start_time" value="09:00" required></label>
        <label>Durée (min)<input class="input" type="number" name="duration_min" min="1" max="960" value="60" style="width:90px" required></label>
        <label>Projet<select class="act-sel" name="project">${projOpts("edhec")}</select></label>
        <label>Note<input class="input" type="text" name="note" placeholder="Cours EDHEC / Lecture…" style="min-width:180px"></label>
        <button class="btn btn-sm" type="submit">Ajouter</button>
      </form>
      <div class="section">Créer une règle automatique (titre fenêtre / bundle ID → projet)</div>
      <form id="act-rule-form" class="act-form">
        <label>Type<select class="act-sel" name="match_type">
          <option value="title_contains">Titre contient</option>
          <option value="bundle_id">Bundle ID exact</option>
          <option value="bundle_title">Bundle + titre contient</option>
          <option value="app_name">Nom app contient</option>
        </select></label>
        <label>Bundle ID (opt.)<input class="input" type="text" name="bundle_id" placeholder="com.brave.Browser"></label>
        <label>Mot-clé<input class="input" type="text" name="pattern" placeholder="thanos, blackboard…"></label>
        <label>Projet<select class="act-sel" name="project">${projOpts("thanos")}</select></label>
        <button class="btn btn-sm" type="submit">Enregistrer règle</button>
      </form>
      ${userRules.length ? table(["Type", "Bundle", "Mot-clé", "Projet", "Hits", ""], userRules.map((r) => `<tr>
        <td class="mono">${esc(r.match_type)}</td>
        <td class="mono muted">${esc(r.bundle_id || "—")}</td>
        <td>${esc(r.pattern || "—")}</td>
        <td><b>${esc(r.project)}</b></td>
        <td class="r num">${int(r.hits)}</td>
        <td class="r">${btn("Supprimer", { act: "act-rule-del", id: r.id }, "btn-ghost btn-sm")}</td>
      </tr>`)) : '<div class="muted">Aucune règle personnalisée. Change un projet dans « Temps d\'écran · Mac & iPhone » pour en créer une en 1 clic.</div>'}
    </details>`;

  // Liaisons formulaires et sélecteurs de reclassement
  $("#act-manual-form", el)?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.currentTarget);
    try {
      await post("/api/activity/manual", {
        day: fd.get("day"),
        start_time: fd.get("start_time"),
        duration_min: Number(fd.get("duration_min")),
        project: fd.get("project"),
        note: fd.get("note"),
      });
      toast("Bloc hors-Mac enregistré");
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  $("#act-rule-form", el)?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.currentTarget);
    try {
      const r = await post("/api/activity/rules", {
        match_type: fd.get("match_type"),
        bundle_id: fd.get("bundle_id"),
        pattern: fd.get("pattern"),
        project: fd.get("project"),
        reclassify: true,
      });
      toast(`Règle enregistrée (${int(r.reclassified)} reclassé(s))`);
      render();
    } catch (err) {
      toast(err.message, true);
    }
  });

  el.querySelectorAll("[data-act-reclassify]").forEach((sel) => {
    sel.addEventListener("change", async () => {
      const bundle = sel.dataset.bundle || "";
      const appName = sel.dataset.app || "";
      const project = sel.value;
      try {
        const r = await post("/api/activity/rules", {
          match_type: bundle ? "bundle_id" : "app_name",
          bundle_id: bundle,
          pattern: bundle ? "" : appName,
          project,
          reclassify: true,
        });
        toast(`${appName || bundle} → ${project} (${int(r.reclassified)} mis à jour)`);
        render();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });

  el.querySelectorAll("[data-act-block-reclassify]").forEach((sel) => {
    sel.addEventListener("change", async () => {
      const dayVal = sel.dataset.day || "";
      const startTs = Number(sel.dataset.start);
      const endTs = Number(sel.dataset.end);
      const project = sel.value;
      try {
        const r = await post("/api/activity/block-reclassify", {
          day: dayVal,
          start_ts: startTs,
          end_ts: endTs,
          project,
        });
        toast(`Bloc reclassé → ${project} (${int(r.updated)} échantillon(s))`);
        render();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });
};

VIEWS.os = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("os") + `<div id="v-body" class="skeleton">Lecture de la base Horacle OS…</div>`;
  paintServices();
  const d = await api(`/api/os${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "Horacle OS"); return; }
  const maxF = Math.max(60, ...d.focus_week.map((f) => f.minutes));
  const wd = (k) => new Date(k).toLocaleDateString("fr-FR", { weekday: "short" });
  const ck = d.checkin;
  $("#v-body", el).outerHTML = `
    <div class="note note-info">Lecture seule : la base appartient à l'app (migrations versionnées). Saisie et modification dans Horacle OS.</div>
    ${kpis([["Value ratio", pct(d.ratio_today.ratio, 0), `${d.ratio_today.value} value · ${d.ratio_today.waste} waste`],
      ["Créneaux loggés", `${d.ratio_today.logged} / 48`, "demi-heures"], ["Tâches", `${d.tasks.done_today} faites`, `${d.tasks.open} ouvertes`],
      ["Anki à réviser", int(d.anki.due), `${d.anki.reviews_today} révisions aujourd'hui · ${d.anki.new} nouvelles`],
      ["Curriculum quant", `${d.quant.done}/${d.quant.total}`, pct(d.quant.total ? d.quant.done / d.quant.total : null, 0)],
      ["Maîtrise EDHEC", d.edhec.mean_mastery != null ? `${num(d.edhec.mean_mastery, 1)} / 5` : "—", `${d.edhec.due.length} chapitres à revoir`]], "kpi-grid-6")}
    <div class="grid-2">
      ${card("Value ratio · 7 jours", `<div class="bars">${d.ratio_week.map((r) => `<div class="col"><span>${r.ratio != null ? Math.round(r.ratio * 100) : "—"}</span>
        <i class="${r.ratio == null ? "empty" : ""}" style="height:${(r.ratio || 0) * 70}px"></i><span>${wd(r.day)}</span></div>`).join("")}</div>`, { tag: "value ÷ (value + waste)" })}
      ${card("Focus · 7 jours", `<div class="bars">${d.focus_week.map((f) => `<div class="col"><span>${f.minutes || ""}</span>
        <i class="${f.minutes ? "" : "empty"}" style="height:${(f.minutes / maxF) * 70}px"></i><span>${wd(f.day)}</span></div>`).join("")}</div>`, { tag: "minutes" })}
    </div>
    <div class="grid-2">
      ${card("Objectifs", d.goals.map((g) => `<div style="display:grid;grid-template-columns:1fr 140px 48px;gap:12px;align-items:center;padding:7px 0;border-top:1px solid var(--line2);font-size:13px">
        <div>${esc(g.title)}<div class="muted">${esc(g.domain)} · ${esc(g.horizon)} · échéance ${esc(g.due_day || "—")}</div></div>${bar(g.progress)}<span class="num muted" style="text-align:right">${pct(g.progress, 0)}</span></div>`).join("") || '<div class="empty">—</div>')}
      ${card("Tâches ouvertes", table(["Tâche", "Quadrant", "Échéance"], d.tasks.top.map((t) => `<tr><td>${esc(t.title)}</td><td class="mono">${esc(t.quadrant)}</td><td class="nowrap muted">${esc(t.due_date || "—")}</td></tr>`), "Aucune."))}
    </div>
    <div class="grid-2">
      ${card("Curriculum quant", d.quant.blocks.map((q) => `<div style="display:grid;grid-template-columns:1fr 140px 48px;gap:12px;align-items:center;padding:6px 0;font-size:12.5px">
        <span>${esc(q.title)}</span>${bar(q.n ? q.done / q.n : 0)}<span class="num muted" style="text-align:right">${q.done || 0}/${q.n}</span></div>`).join("") || '<div class="empty">—</div>', { tag: "quant_learning" })}
      ${card("EDHEC · chapitres", table(["Cours", "Chapitre", ">Poids", ">Maîtrise", ">Page blanche", "Revoir"], d.edhec.chapters.map((c) => `<tr>
        <td class="nowrap muted">${esc(c.course)}</td><td>${esc(c.chapter_code)} ${esc(c.title)}</td><td class="r">${num(c.exam_weight, 1)}</td>
        <td class="r">${int(c.mastery_level)}</td><td class="r">${c.blank_page_pct != null ? c.blank_page_pct + " %" : "—"}</td><td class="nowrap muted">${esc(c.next_review_day || "—")}</td></tr>`)))}
    </div>
    <div class="grid-2">
      ${card("Habitudes · 7 jours", table(["Habitude", "Pilier", ">Fait / cible"], d.habits.map((h) => `<tr><td>${esc(h.name)}</td><td class="muted">${esc(h.pillar)}</td>
        <td class="r ${h.done >= h.target ? "pos" : ""}">${h.done} / ${h.target}</td></tr>`), "Aucune."))}
      ${card("Check-in du jour", ck ? kpis([["Sommeil", `${num(ck.sleep_hours, 1)} h`], ["Énergie", `${ck.energy}/5`], ["Clarté", `${ck.clarity}/5`], ["Stress", `${ck.stress}/5`]]) : '<div class="empty">Pas encore de check-in aujourd\'hui.</div>')}
    </div>`;
};

VIEWS.polyglot = async (el) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Chargement du hub Learning › PolyGlot…</div>`;
  const d = await api("/api/learning/polyglot");
  const st = d.stats || {};
  const hl = d.hub_links || {};
  const prod = hl.productivity || {};
  const ap = hl.apply || {};
  const daily = d.daily || [];
  const domains = [...new Set((d.catalog || []).map((x) => x.domain))].sort();
  const catFiltered = (d.catalog || []).filter((x) => !S.pgCatFilter || x.domain === S.pgCatFilter);

  const prodTxt = prod.available ? `${int(prod.focus_minutes)} min` : "—";
  const prodSub = prod.available
    ? `${prod.value_ratio != null ? pct(prod.value_ratio, 0) : "—"} valeur · <a href="#perso/activity">Productivité →</a>`
    : `<a href="#perso/activity">Ouvrir Productivité →</a>`;
  const appTxt = ap.available ? `${ap.sent_today}/${ap.daily_target}` : "—";
  const appSub = ap.available
    ? `${int(ap.eligible_count)} offres 2027 · <a href="#perso/apply">Apply Tracker →</a>`
    : `<a href="#perso/apply">Ouvrir Apply Tracker →</a>`;

  const srcBadge = (src) => ({ wikipedia: "Wikipédia live", custom: "Perso", curated_new: "Nouveau lot", legacy: "Catalogue" }[src] || src);
  const previewPane = () => {
    const pv = S.pgPreview;
    const meta = S.pgPreviewMeta;
    if (!meta) {
      return `<div class="pg-preview"><div class="card-title">Aperçu Wikipédia</div>
        <p class="muted" style="font-size:12.5px;margin-top:8px">Clique sur <b>Aperçu FR / EN / ES</b> sur un sujet pour lire son résumé sans quitter l'orchestrateur, puis lance ton sparring IA.</p></div>`;
    }
    if (!pv) {
      return `<div class="pg-preview"><div class="card-title">Aperçu (${esc((meta.lang || "").toUpperCase())})</div>
        <div class="muted" style="margin-top:8px">Chargement de <b>${esc(meta.title)}</b>…</div></div>`;
    }
    if (pv.error) {
      return `<div class="pg-preview"><div class="card-head"><div class="card-title">${esc(meta.title)}</div>
        <button class="btn btn-ghost btn-sm" id="pg-pv-close">Fermer</button></div>
        <div class="note note-bad">${esc(pv.error)}</div></div>`;
    }
    return `<div class="pg-preview">
      <div class="card-head">
        <div><span class="badge">${esc((pv.lang || "").toUpperCase())}</span> <b>${esc(pv.title)}</b></div>
        <button class="btn btn-ghost btn-sm" id="pg-pv-close">Fermer</button>
      </div>
      ${pv.description ? `<div class="muted" style="font-size:11.5px;margin-top:4px">${esc(pv.description)}</div>` : ""}
      ${pv.thumbnail_url ? `<img src="${esc(safeUrl(pv.thumbnail_url))}" alt="">` : ""}
      <div class="pg-preview-extract">${esc(pv.extract || "Aucun extrait disponible.")}</div>
      ${safeUrl(pv.page_url) ? `<a class="btn btn-sm" href="${esc(safeUrl(pv.page_url))}" target="_blank" rel="noopener">Lire l'article complet (${esc((pv.lang || "").toUpperCase())}) ↗</a>` : ""}
    </div>`;
  };

  const renderCard = (art) => {
    const isFr = art.current_step === "fr";
    const stepLbl = isFr ? "Étape 1 · Lecture FR" : `Étape 2 · Sparring ${String(art.current_step || "en").toUpperCase()}`;
    return `<article class="pg-card" data-pg-id="${art.id}">
      <div class="pg-card-head">
        <div class="pg-links">
          <span class="badge">${esc(art.domain)}</span>
          <span class="badge ${art.source === "wikipedia" || art.source === "curated_new" ? "pos" : ""}">${esc(srcBadge(art.source))}</span>
          <span class="muted" style="font-size:11.5px">${esc(art.importance)} · ${int(art.review_count)} rév.</span>
        </div>
        <span class="badge">${esc(stepLbl)}</span>
      </div>
      <h3 class="pg-card-title">${esc(art.title)}</h3>
      ${art.why_to_read ? `<div class="pg-card-why">${esc(art.why_to_read)}</div>` : ""}
      <div class="pg-links">
        ${art.url_fr ? `<button type="button" class="btn btn-ghost btn-sm pg-pv-btn" data-url="${esc(art.url_fr)}" data-lang="fr" data-title="${esc(art.title)}">Aperçu FR</button>` : ""}
        ${art.url_en ? `<button type="button" class="btn btn-ghost btn-sm pg-pv-btn" data-url="${esc(art.url_en)}" data-lang="en" data-title="${esc(art.title)}">Aperçu EN</button>` : ""}
        ${art.url_es ? `<button type="button" class="btn btn-ghost btn-sm pg-pv-btn" data-url="${esc(art.url_es)}" data-lang="es" data-title="${esc(art.title)}">Aperçu ES</button>` : ""}
        <span class="muted" style="margin-left:auto;font-size:11.5px">
          ${safeUrl(art.url_fr) ? `<a href="${esc(safeUrl(art.url_fr))}" target="_blank" rel="noopener">FR ↗</a>` : ""}
          ${safeUrl(art.url_en) ? ` · <a href="${esc(safeUrl(art.url_en))}" target="_blank" rel="noopener">EN ↗</a>` : ""}
          ${safeUrl(art.url_es) ? ` · <a href="${esc(safeUrl(art.url_es))}" target="_blank" rel="noopener">ES ↗</a>` : ""}
        </span>
      </div>
      <div class="pg-prompts">
        <div class="pg-prompt-box">
          <div class="card-head"><b>Sparring EN</b>
            <div class="pg-links">
              <button type="button" class="btn btn-ghost btn-sm pg-toggle-p">Tout voir</button>
              <button type="button" class="btn btn-sm pg-copy-p" data-lang="en">Copier EN</button>
            </div>
          </div>
          <div class="pg-prompt-txt">${esc(art.prompt_en)}</div>
        </div>
        <div class="pg-prompt-box">
          <div class="card-head"><b>Sparring ES</b>
            <div class="pg-links">
              <button type="button" class="btn btn-ghost btn-sm pg-toggle-p">Tout voir</button>
              <button type="button" class="btn btn-sm pg-copy-p" data-lang="es">Copier ES</button>
            </div>
          </div>
          <div class="pg-prompt-txt">${esc(art.prompt_es)}</div>
        </div>
      </div>
      <div class="pg-actions">
        <button type="button" class="btn btn-ghost btn-sm pg-skip-btn" data-id="${art.id}">Passer (nouveau sujet)</button>
        <div class="pg-links">
          ${isFr
            ? `<select class="act-sel pg-target-lang" data-id="${art.id}">
                 ${art.url_en ? `<option value="en">Ensuite : Anglais (EN)</option>` : ""}
                 ${art.url_es ? `<option value="es">Ensuite : Espagnol (ES)</option>` : ""}
               </select>
               <button type="button" class="btn btn-sm pg-complete-btn" data-id="${art.id}" data-step="fr">Valider lecture FR →</button>`
            : `<label class="muted" style="font-size:11px">Oral <select class="act-sel pg-oral" data-id="${art.id}">${[5, 4, 3, 2, 1].map((n) => `<option value="${n}" ${n === 4 ? "selected" : ""}>${n}/5</option>`).join("")}</select></label>
               <label class="muted" style="font-size:11px">Écrit <select class="act-sel pg-written" data-id="${art.id}">${[5, 4, 3, 2, 1].map((n) => `<option value="${n}" ${n === 4 ? "selected" : ""}>${n}/5</option>`).join("")}</select></label>
               <button type="button" class="btn btn-sm pg-complete-btn" data-id="${art.id}" data-step="${esc(art.current_step)}">Valider &amp; planifier SRS</button>`}
        </div>
      </div>
    </article>`;
  };

  $("#v-body", el).outerHTML = `
    ${kpis([
      ["Série PolyGlot", `${int(d.streak)} j`, `record ${int(d.best_streak)} j`, d.streak ? "pos" : ""],
      ["Évaluations", int(st.evaluations), `${int(st.scheduled)} planifiés SRS`],
      ["Catalogue sujets", int(st.total), `${int(st.new)} inédits prêts`],
      ["Vocabulaire", int(st.vocab), "mots & tournures"],
      ["Focus aujourd'hui", prodTxt, prodSub],
      ["Apply Tracker", appTxt, appSub],
    ], "kpi-grid-6")}

    <div class="pg-toolbar">
      <div class="pg-toolbar-grp">
        <button type="button" class="btn btn-sm" id="pg-draw-btn">🎲 Tirer 3 sujets inédits</button>
        <select class="act-sel" id="pg-theme-sel">
          ${(d.themes || []).map((t) => `<option value="${esc(t.id)}" ${t.id === S.pgTheme ? "selected" : ""}>${esc(t.label)}</option>`).join("")}
        </select>
        <button type="button" class="btn btn-sm" id="pg-discover-btn">🌐 Découvrir 3 nouveaux sujets (Wikipédia)</button>
      </div>
      <button type="button" class="btn btn-ghost btn-sm" id="pg-toggle-add">+ Ajouter un sujet perso</button>
    </div>

    <div id="pg-add-wrap" hidden style="margin-bottom:16px">
      ${card("Ajouter un sujet PolyGlot", `<form id="pg-add-form" class="act-form">
        <label style="flex:1 1 220px">Titre (ex. Effet Cantillon)<input class="input" name="title" required maxlength="140" placeholder="Titre de l'article Wikipédia"></label>
        <label>Domaine<input class="input" name="domain" value="Macroéconomie" maxlength="60"></label>
        <label style="flex:1 1 260px">Pourquoi le lire<input class="input" name="why_to_read" maxlength="300" placeholder="Enjeu clé / question pour le sparring"></label>
        <label>URL EN (opt.)<input class="input" name="url_en" placeholder="https://en.wikipedia.org/wiki/..."></label>
        <button type="submit" class="btn btn-sm">Ajouter &amp; enfiler</button>
      </form>`, { tag: "prompts EN/ES générés automatiquement" })}
    </div>

    <div class="pg-layout">
      <div class="pg-queue">
        ${daily.length ? daily.map(renderCard).join("") : `<div class="note">Aucun sujet en attente : clique sur <b>Découvrir 3 nouveaux sujets (Wikipédia)</b>.</div>`}
      </div>
      <div id="pg-pv-slot">${previewPane()}</div>
    </div>

    <div class="grid-2">
      ${card("Carnet de vocabulaire", `<form id="pg-vocab-form" class="act-form">
        <label style="flex:1 1 150px">Mot / Expression<input class="input" name="word" required maxlength="120" placeholder="e.g. tail risk"></label>
        <label style="flex:1 1 170px">Traduction / Sens<input class="input" name="translation" required maxlength="200" placeholder="risque extrême"></label>
        <label>Langue<select class="act-sel" name="lang"><option value="en">EN</option><option value="es">ES</option></select></label>
        <button type="submit" class="btn btn-sm">Ajouter</button>
      </form>
      ${table(["Mot", "Traduction", "Langue", ""], (d.vocab || []).map((v) => `<tr>
        <td><b>${esc(v.word)}</b></td><td>${esc(v.translation)}</td><td><span class="badge">${esc(v.lang.toUpperCase())}</span></td>
        <td class="r"><button type="button" class="btn btn-ghost btn-sm pg-del-v" data-id="${v.id}">×</button></td></tr>`), "Aucun mot enregistré.")}`,
        { tag: `${int((d.vocab || []).length)} entrées` })}

      ${card("Progression par domaine & Catalogue", `
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px">
          ${(d.domains || []).slice(0, 10).map((dm) => `<span class="act-chip">${esc(dm.domain)} · ${dm.evals} éval${dm.avg_score != null ? ` (${dm.avg_score}/5)` : ""}</span>`).join("")}
        </div>
        <div class="j-filter" style="margin-bottom:8px">
          <select class="input" id="pg-cat-dom"><option value="">Tous les domaines (${int((d.catalog || []).length)})</option>
            ${domains.map((dm) => `<option value="${esc(dm)}" ${dm === S.pgCatFilter ? "selected" : ""}>${esc(dm)}</option>`).join("")}
          </select>
        </div>
        ${table(["Sujet", "Domaine", "Statut", ""], catFiltered.slice(0, 40).map((a) => `<tr>
          <td><b>${esc(a.title)}</b><div class="muted">${esc(srcBadge(a.source))} · ${int(a.review_count)} rév.</div></td>
          <td class="muted">${esc(a.domain)}</td>
          <td><span class="badge">${esc(a.status)}</span></td>
          <td class="r">${a.status !== "QUEUED" ? `<button type="button" class="btn btn-ghost btn-sm pg-enq-btn" data-id="${a.id}">Enfiler</button>` : '<span class="muted">En file</span>'}</td>
        </tr>`), "Catalogue vide.")}`, { tag: `${int(st.total)} sujets` })}
    </div>

    ${(d.history || []).length ? card("Historique des séances PolyGlot", table(["Date", "Sujet", "Domaine", "Langue", ">Oral", ">Écrit"],
      d.history.map((h) => `<tr><td class="nowrap muted">${esc(h.day_key)}</td><td>${esc(h.title)}</td><td class="muted">${esc(h.domain)}</td>
        <td><span class="badge">${esc(String(h.lang || "").toUpperCase())}</span></td><td class="r">${int(h.oral_score)}/5</td><td class="r">${int(h.written_score)}/5</td></tr>`)),
      { tag: "SRS 7 → 30 → 90 → 180 → 365 j" }) : ""}`;

  const byId = new Map(daily.map((a) => [String(a.id), a]));
  const refreshPv = () => {
    const slot = $("#pg-pv-slot", el);
    if (slot) slot.innerHTML = previewPane();
    const clsBtn = $("#pg-pv-close", el);
    if (clsBtn) clsBtn.onclick = () => { S.pgPreview = null; S.pgPreviewMeta = null; refreshPv(); };
  };
  const clsBtn = $("#pg-pv-close", el);
  if (clsBtn) clsBtn.onclick = () => { S.pgPreview = null; S.pgPreviewMeta = null; refreshPv(); };

  $("#pg-draw-btn", el).onclick = async () => {
    try {
      const r = await post("/api/learning/polyglot/draw", {});
      if (!r.ok) { toast(r.error || "Aucun nouveau sujet disponible", true); return; }
      toast("3 nouveaux sujets tirés !");
      render();
    } catch (err) { toast(err.message, true); }
  };

  $("#pg-theme-sel", el).onchange = (e) => { S.pgTheme = e.target.value; };

  $("#pg-discover-btn", el).onclick = async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    b.textContent = "Recherche Wikipédia…";
    try {
      const r = await post("/api/learning/polyglot/discover", { theme: $("#pg-theme-sel", el).value, count: 3 });
      if (!r.ok) { toast(r.error || "Aucun sujet trouvé", true); }
      else { toast(`${(r.added || []).length} nouveau(x) sujet(s) ajouté(s) (${r.domain}) !`); }
      render();
    } catch (err) {
      toast(err.message, true);
      b.disabled = false;
      b.textContent = "🌐 Découvrir 3 nouveaux sujets (Wikipédia)";
    }
  };

  $("#pg-toggle-add", el).onclick = () => {
    const w = $("#pg-add-wrap", el);
    w.hidden = !w.hidden;
  };

  $("#pg-add-form", el).onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      await post("/api/learning/polyglot/topics", {
        title: f.get("title"),
        domain: f.get("domain"),
        why_to_read: f.get("why_to_read"),
        url_en: f.get("url_en"),
        queue_now: true,
      });
      toast("Sujet ajouté et mis en file !");
      render();
    } catch (err) { toast(err.message, true); }
  };

  el.querySelectorAll(".pg-pv-btn").forEach((b) => {
    b.onclick = async () => {
      S.pgPreviewMeta = { title: b.dataset.title, lang: b.dataset.lang, url: b.dataset.url };
      S.pgPreview = null;
      refreshPv();
      try {
        S.pgPreview = await api(`/api/learning/polyglot/preview?url=${encodeURIComponent(b.dataset.url)}`);
      } catch (err) {
        S.pgPreview = { error: err.message };
      }
      refreshPv();
    };
  });

  el.querySelectorAll(".pg-toggle-p").forEach((b) => {
    b.onclick = () => {
      const box = b.closest(".pg-prompt-box");
      if (!box) return;
      box.classList.toggle("open");
      b.textContent = box.classList.contains("open") ? "Réduire" : "Tout voir";
    };
  });

  el.querySelectorAll(".pg-copy-p").forEach((b) => {
    b.onclick = async () => {
      const cardEl = b.closest("[data-pg-id]");
      const art = byId.get(cardEl?.dataset.pgId);
      if (!art) return;
      const txt = b.dataset.lang === "es" ? art.prompt_es : art.prompt_en;
      try {
        await navigator.clipboard.writeText(txt);
        toast(`Prompt ${b.dataset.lang.toUpperCase()} copié !`);
      } catch { toast("Copie impossible dans ce navigateur", true); }
    };
  });

  el.querySelectorAll(".pg-skip-btn").forEach((b) => {
    b.onclick = async () => {
      try {
        await post(`/api/learning/polyglot/articles/${b.dataset.id}/skip`, {});
        toast("Sujet remplacé");
        render();
      } catch (err) { toast(err.message, true); }
    };
  });

  el.querySelectorAll(".pg-complete-btn").forEach((b) => {
    b.onclick = async () => {
      const id = b.dataset.id;
      const step = b.dataset.step;
      const targetLang = $(`.pg-target-lang[data-id="${id}"]`, el)?.value || "en";
      const oral = $(`.pg-oral[data-id="${id}"]`, el)?.value || 4;
      const written = $(`.pg-written[data-id="${id}"]`, el)?.value || 4;
      try {
        const r = await post(`/api/learning/polyglot/articles/${id}/complete`, {
          target_lang: targetLang, oral_score: +oral, written_score: +written,
        });
        toast(step === "fr" ? `Passage à l'étape ${String(r.next_step || "").toUpperCase()}` : `Séance validée · révision le ${r.next_review}`);
        render();
      } catch (err) { toast(err.message, true); }
    };
  });

  $("#pg-vocab-form", el).onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      await post("/api/learning/polyglot/vocab", { word: f.get("word"), translation: f.get("translation"), lang: f.get("lang") });
      toast("Mot ajouté au carnet");
      render();
    } catch (err) { toast(err.message, true); }
  };

  el.querySelectorAll(".pg-del-v").forEach((b) => {
    b.onclick = async () => {
      try {
        await api(`/api/learning/polyglot/vocab/${b.dataset.id}`, { method: "DELETE" });
        toast("Mot supprimé");
        render();
      } catch (err) { toast(err.message, true); }
    };
  });

  $("#pg-cat-dom", el).onchange = (e) => {
    S.pgCatFilter = e.target.value;
    render();
  };

  el.querySelectorAll(".pg-enq-btn").forEach((b) => {
    b.onclick = async () => {
      try {
        await post(`/api/learning/polyglot/articles/${b.dataset.id}/enqueue`, {});
        toast("Sujet mis en file d'attente");
        render();
      } catch (err) { toast(err.message, true); }
    };
  });
};

const offerRows = (lst) => lst.map((o) => `<tr>
  <td>${link(o.url, esc(o.title))}<div class="muted">${esc(o.company)} · ${esc(o.location || "")}</div></td>
  <td class="muted">${esc(o.desk || "")}</td><td class="nowrap muted">${esc(o.contract || "")}</td>
  <td class="r">${num(o.score, 1)}</td><td class="nowrap"><span class="badge">${esc(o.fresh || "")}</span></td>
  <td class="nowrap muted">${esc(o.platform || "")}${o.login ? " · login" : ""}</td></tr>`);
const OFFER_HEAD = ["Offre", "Desk", "Contrat", ">Score", "Fraîcheur", "Plateforme"];
const APP_STATUS = { saved: "à postuler", applied: "postulé", follow_up_needed: "relance", interviewing: "entretien",
  offer_received: "offre", rejected: "refusé", withdrawn: "retiré" };

VIEWS.apply = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("apply") + `<div id="v-body" class="skeleton">Interrogation de l'Apply Tracker…</div>`;
  paintServices();
  const [d, rem] = await Promise.all([
    api(`/api/apply${refresh ? "?refresh=1" : ""}`),
    api(`/api/apply/reminder${refresh ? "?refresh=1" : ""}`).catch(() => ({ ok: false })),
  ]);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "Apply Tracker (démarre l'API :8002)"); return; }
  const a = d.analytics || {};
  const rcfg = rem.config || { enabled: true, daily_target: 2, offers_per_day: 3, spontaneous_per_day: 2, morning_hour: 9, evening_hour: 18 };
  const picks = rem.picks || [];
  const spont = rem.spontaneous_picks || [];
  const spontRows = spont.map((s) => `<tr>
    <td>${link(s.url, esc(s.name))}<div class="muted">${esc(s.location || "")} · ${esc(s.category || "")}</div></td>
    <td>${esc(s.target_role || "Stage Finance")}<div class="muted">${esc((s.angle || "").slice(0, 90))}</div></td>
    <td class="mono">${s.email ? `<a href="mailto:${esc(s.email)}">${esc(s.email)}</a>` : `<span class="muted">Portail / LinkedIn</span>`}</td>
  </tr>`);
  const reminderCard = rem.ok ? card(
    `Rappel quotidien · Objectif ${int(rem.applied_today)}/${int(rem.daily_target)} candidature(s) aujourd'hui`,
    `<div style="display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;margin-bottom:10px">
      <div class="muted" style="font-size:12px">
        Créneaux automatiques : <b>${String(rcfg.morning_hour).padStart(2, "0")} h ${String(rcfg.morning_minute || 0).padStart(2, "0")}</b> (${int(rcfg.offers_per_day || 3)} offres + ${int(rcfg.spontaneous_per_day ?? 2)} spontanées)
        + <b>${String(rcfg.evening_hour).padStart(2, "0")} h ${String(rcfg.evening_minute || 0).padStart(2, "0")}</b> si objectif non atteint ·
        <b>${int((rem.due_follow_ups || []).length)}</b> relance(s) due(s)
      </div>
      <div class="vps-actions" style="margin:0">
        <label class="vps-cb" style="margin:0"><input type="checkbox" id="apply-rem-en" ${rcfg.enabled ? "checked" : ""}> <span>Rappel actif</span></label>
        <button class="btn btn-sm" type="button" id="apply-rem-send">Envoyer sur Telegram maintenant</button>
      </div>
    </div>`
    + table(OFFER_HEAD, offerRows(picks), "Aucune offre sélectionnée.")
    + (spont.length ? `<div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--line2)"><div class="muted" style="font-size:11.5px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;margin-bottom:6px">Candidatures spontanées du jour (${int(spont.length)} boutiques)</div>${table(["Entreprise", "Poste cible & angle", "Contact direct"], spontRows, "")}</div>` : ""),
    { tag: rcfg.enabled ? "Telegram + macOS" : "en pause" }
  ) : "";

  $("#v-body", el).outerHTML = `
    ${kpis([["Offres disponibles", int(d.total_offers), `${int(d.no_login)} sans login`], [`Nouvelles · ${d.window_days} j`, int(d.new_offers)],
      ["Candidatures", int(a.total_applications), `entretiens ${esc(a.interview_conversion_rate || "—")} · offres ${esc(a.offer_rate || "—")}`],
      ["Relances dues", int(d.follow_ups), `${int(d.interviews)} entretiens actifs`, d.follow_ups ? "warn" : ""],
      ["Moteur", esc(d.ollama ? "Ollama actif" : "Ollama inactif"), esc(d.engine || ""), d.ollama ? "" : "neg"]], "kpi-grid-5")}
    <div class="card-head" style="margin:-4px 0 14px"><span class="muted">Cible : début ${esc(d.target || "—")}</span><div class="card-actions">
      ${(apiDocs("apply") ? btn("API ↗", { act: "open", url: apiDocs("apply") }) : "")}</div></div>
    ${reminderCard}
    ${card("Meilleures offres (score Qwen)", table(OFFER_HEAD, offerRows(d.top), "Aucune."), { tag: "lu tel quel dans /api/digest" })}
    <div class="grid-2">
      ${card("Pépites (desks adjacents)", table(OFFER_HEAD.slice(0, 4), d.gems.map((o) => `<tr><td>${link(o.url, esc(o.title))}<div class="muted">${esc(o.company)}</div></td>
        <td class="muted">${esc(o.desk || "")}</td><td class="nowrap muted">${esc(o.contract || "")}</td><td class="r">${num(o.score, 1)}</td></tr>`), "Aucune."))}
      ${card("Candidatures", table(["Entreprise", "Poste", "Statut", "Postulé", "Relance"], d.applications.map((x) => `<tr>
        <td>${link(x.application_url, esc(x.company))}</td><td>${esc(x.job_title)}<div class="muted">${esc(x.desk || "")}</div></td>
        <td><span class="badge ${x.status === "offer_received" ? "pos" : x.status === "rejected" ? "neg" : "ink"}">${esc(APP_STATUS[x.status] || x.status)}</span></td>
        <td class="nowrap muted">${esc((x.applied_date || "—").slice(0, 10))}</td><td class="nowrap muted">${esc((x.follow_up_date || "—").slice(0, 10))}</td></tr>`), "Aucune candidature."))}
    </div>
    <div class="grid-2">
      ${card("Dernières offres", table(OFFER_HEAD, offerRows(d.latest), "Aucune."))}
      ${card("Plateformes", table(["Plateforme", ">Offres"], Object.entries(d.platforms).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="r">${int(v)}</td></tr>`)))}
    </div>`;

  if ($("#apply-rem-en", el)) {
    $("#apply-rem-en", el).onchange = async (e) => {
      try {
        await post("/api/apply/reminder", { enabled: e.target.checked });
        toast(e.target.checked ? "Rappel quotidien activé" : "Rappel quotidien mis en pause");
        render();
      } catch (err) { toast(err.message, true); }
    };
  }
  if ($("#apply-rem-send", el)) {
    $("#apply-rem-send", el).onclick = async () => {
      try {
        const r = await post("/api/apply/reminder/send", {});
        toast(r.telegram?.ok ? "Rappel envoyé sur Telegram" : "Rappel affiché (Telegram non actif)");
      } catch (err) { toast(err.message, true); }
    };
  }
};

// ── Live : Track Record (relevés MT5 du VPS) ──────────────────────────────────
const PHASE = { challenge_1: "phase 1", challenge_2: "phase 2", funded: "financé", personal: "compte propre", demo: "démo" };
const ageBadge = (a) => a.age_sec == null ? `<span class="badge neg">aucun relevé</span>`
  : `<span class="badge ${a.stale ? "neg" : "ink"}" title="dernier relevé">${a.stale ? "muet · " : ""}${esc(ago(a.written_utc))}</span>`;
const ruleCell = (r, key) => {
  const x = r && r[key];
  if (!x) return `<td class="r faint">—</td>`;
  return `<td class="r nowrap ${x.breached ? "neg" : x.distance_pct < 0.01 ? "warn" : ""}">${x.breached ? "violée · " : ""}${pct(x.distance_pct, 2)}</td>`;
};

function trackRows(accs) {
  return accs.map((a) => {
    const r = a.rules || {};
    const tgt = r.target ? `${bar(r.target.progress)}<div class="muted">${pct(r.target.progress, 0)}</div>` : `<span class="faint">—</span>`;
    const diff = a.reconciliation && a.reconciliation.diff;
    return `<tr>
      <td><a href="#track" data-act="track-acc" data-login="${esc(a.login)}">${esc(a.label)}</a>
        ${a.synthetic ? ` <span class="badge warn">synthétique</span>` : ""}${a.kind === "tester" ? ` <span class="badge warn">testeur</span>` : ""}
        <div class="muted mono">${esc(a.login)} · ${esc(a.source || "")}</div></td>
      <td class="nowrap">${esc(a.firm || a.company || "—")}<div class="muted">${esc(PHASE[a.phase] || a.phase || a.trade_mode || "")}</div></td>
      <td class="nowrap">${ageBadge(a)}</td>
      <td class="r nowrap">${num(a.balance)}<div class="muted">${esc(a.currency || "")}</div></td>
      <td class="r nowrap">${num(a.equity)}<div class="muted">${int(a.positions)} pos.</div></td>
      <td class="r nowrap ${sign(a.day && a.day.pnl)}">${num(a.day && a.day.pnl)}</td>
      <td class="r nowrap ${sign(a.twr)}">${pct(a.twr, 2)}</td>
      <td class="r nowrap neg">${pct(a.dd_balance && a.dd_balance.pct, 2)}</td>
      ${ruleCell(r, "daily")}${ruleCell(r, "max")}
      <td style="min-width:90px">${tgt}</td>
      <td class="r ${diff ? "warn" : "faint"}" title="solde du relevé − solde reconstruit depuis les transactions">${num(diff)}</td>
    </tr>`;
  });
}

async function trackDetail(login) {
  const box = $("#track-detail");
  if (!box) return;
  box.innerHTML = `<div class="skeleton">Compte ${esc(login)}…</div>`;
  const d = await api(`/api/track/accounts/${encodeURIComponent(login)}`);
  if (!d.ok) { box.innerHTML = failed(d, "Compte"); return; }
  const pos = (d.open_positions || []).map((p) => `<tr><td>${esc(p.symbol)}</td><td>${esc(p.type)}</td><td class="r">${num(p.volume)}</td>
    <td class="r">${num(p.price_open, 2)}</td><td class="r">${num(p.sl, 2)}</td><td class="r">${num(p.tp, 2)}</td>
    <td class="r ${sign(p.profit)}">${num(p.profit)}</td><td class="mono muted">${esc(p.magic)}</td></tr>`);
  const days = (d.days || []).slice(-15).reverse().map((x) => `<tr><td class="nowrap">${esc(x.date)}</td><td class="r">${num(x.start)}</td>
    <td class="r ${sign(x.flows)}">${x.flows ? num(x.flows) : "—"}</td><td class="r ${sign(x.pnl)}">${num(x.pnl)}</td>
    <td class="r ${sign(x.ret)}">${pct(x.ret, 2)}</td><td class="r">${num(x.end)}</td></tr>`);
  const strat = (d.strategies || []).map((x) => `<tr><td class="mono">${esc(x.strategy)}</td><td class="r">${int(x.trades)}</td>
    <td class="r ${sign(x.net)}">${num(x.net)}</td><td class="r">${pct(x.win_rate, 0)}</td><td class="r">${num(x.profit_factor)}</td></tr>`);
  box.innerHTML = `${card(`${d.label} · ${d.login}`, `
    ${kpis([["Solde", num(d.balance), esc(d.currency || "")], ["Équité", num(d.equity), `flottant ${num(d.floating)}`, sign(d.floating)],
      ["Rendement (TWR)", pct(d.twr, 2), `depuis le ${esc(d.first_day || "—")}`, sign(d.twr)],
      ["Creux", pct(d.dd_balance && d.dd_balance.pct, 2), `équité ${pct(d.dd_equity && d.dd_equity.pct, 2)}`, "neg"],
      ["Trades", int(d.stats.trades), `gain ${pct(d.stats.win_rate, 0)} · PF ${num(d.stats.profit_factor)}`],
      ["Jours tradés", int(d.trading_days), `flux ${num(d.flows)}`]], "kpi-grid-6")}
    <div class="grid-2">
      ${card("Positions ouvertes", table(["Symbole", "Sens", ">Lots", ">Ouverture", ">SL", ">TP", ">P&L", "Magic"], pos, "Aucune position."))}
      ${card("Stratégies (par magic)", table(["Stratégie", ">Trades", ">Net", ">Gagnants", ">PF"], strat, "Aucun trade."), { tag: "config/strategies.yaml" })}
    </div>
    ${card("15 dernières journées (heure serveur)", table(["Jour", ">Ouverture", ">Flux", ">P&L", ">Rendement", ">Clôture"], days, "Aucune journée."))}`,
    { tag: esc(`${d.server || ""} · ${d.reporter ? "reporter " + d.reporter : ""}`) })}`;
}

function fmtMetric(val, suffix = "", digits = 2) {
  if (val == null || Number.isNaN(Number(val))) return "—";
  return `${num(val, digits)}${suffix}`;
}

function fmtPf(m) {
  if (!m) return "—";
  if (m.pf_infinite) return "∞";
  return m.profit_factor != null ? num(m.profit_factor, 2) : "—";
}

const TRACK_VOLETS_KEY = "horacle.trackVolets";
function loadTrackVolets() {
  try { return JSON.parse(lsGet(TRACK_VOLETS_KEY, "{}")) || {}; } catch { return {}; }
}
function saveTrackVolet(login, isOpen) {
  const cur = loadTrackVolets();
  cur[String(login)] = !!isOpen;
  lsSet(TRACK_VOLETS_KEY, JSON.stringify(cur));
}

function isFtmoAccount(acc) {
  return String(acc.category || "").startsWith("ftmo") || /ftmo/i.test(`${acc.label || ""} ${acc.server || ""}`);
}

function renderFtmoRulesHtml(r, ccy) {
  if (!r) return "";
  const dPct = Math.min(100, (r.daily_loss_pct / r.max_daily_loss_pct) * 100);
  const tPct = Math.min(100, (r.total_loss_pct / r.max_total_loss_pct) * 100);
  const dCls = r.daily_loss_pct >= 4 ? "neg" : r.daily_loss_pct >= 3 ? "warn" : "";
  const tCls = r.total_loss_pct >= 8 ? "neg" : r.total_loss_pct >= 6 ? "warn" : "";
  const pRatio = r.target_applicable ? Math.max(0, Math.min(100, (r.profit_pct / r.profit_target_pct) * 100)) : 0;
  const alertsHtml = (r.alerts || []).map((a) => `<div class="note ${a.level === "warn" ? "note-warn" : "note-bad"}">${esc(a.message)}</div>`).join("");
  return `${alertsHtml}<div class="tr-ftmo-grid">
    <div class="tr-ftmo-box">
      <div class="tr-ftmo-top"><span>Perte du jour</span><span>max ${num(r.max_daily_loss_pct, 0)} %</span></div>
      <div class="tr-ftmo-val ${dCls}">${num(r.daily_loss_pct, 2)} % · P&L jour ${r.daily_pnl >= 0 ? "+" : ""}${num(r.daily_pnl, 2)} ${esc(ccy)}</div>
      <div class="tr-ftmo-bar"><div class="tr-ftmo-fill ${dCls}" style="width:${num(dPct, 1)}%"></div></div>
      <div class="tr-ftmo-sub">Marge restante : <b>${num(r.daily_remaining_usd, 0)} ${esc(ccy)}</b> / ${num(r.daily_limit_usd, 0)} ${esc(ccy)}</div>
    </div>
    <div class="tr-ftmo-box">
      <div class="tr-ftmo-top"><span>Perte totale</span><span>max ${num(r.max_total_loss_pct, 0)} %</span></div>
      <div class="tr-ftmo-val ${tCls}">${num(r.total_loss_pct, 2)} %</div>
      <div class="tr-ftmo-bar"><div class="tr-ftmo-fill ${tCls}" style="width:${num(tPct, 1)}%"></div></div>
      <div class="tr-ftmo-sub">Marge restante : <b>${num(r.total_remaining_usd, 0)} ${esc(ccy)}</b> / ${num(r.total_limit_usd, 0)} ${esc(ccy)}</div>
    </div>
    <div class="tr-ftmo-box">
      <div class="tr-ftmo-top"><span>${r.target_applicable ? "Objectif Challenge" : "Rendement FTMO"}</span><span>${r.target_applicable ? `+${num(r.profit_target_pct, 0)} %` : "Funded / Live"}</span></div>
      <div class="tr-ftmo-val ${sign(r.profit_pct)}">${r.profit_pct >= 0 ? "+" : ""}${num(r.profit_pct, 2)} %</div>
      ${r.target_applicable ? `<div class="tr-ftmo-bar"><div class="tr-ftmo-fill pos" style="width:${num(pRatio, 1)}%"></div></div>` : ""}
      <div class="tr-ftmo-sub">${r.target_applicable ? `Progression ${num(pRatio, 0)} % vers l'objectif` : "Seuil de perte statique sur capital initial"}</div>
    </div>
  </div>`;
}

function renderEquitySvg(curve, initBal, ccy) {
  if (!curve || curve.length < 2) return '<div class="empty">Historique insuffisant pour tracer la courbe.</div>';
  const vals = curve.map((p) => Number(p.equity));
  if (initBal) vals.push(Number(initBal));
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = Math.max(1, maxV - minV);
  const padY = span * 0.12;
  const lo = minV - padY, hi = maxV + padY;
  const W = 640, H = 130, L = 12, R = 12, T = 14, B = 22;
  const xAt = (i) => L + (i / (curve.length - 1)) * (W - L - R);
  const yAt = (v) => T + ((hi - v) / (hi - lo)) * (H - T - B);
  const pts = curve.map((p, i) => `${xAt(i).toFixed(1)},${yAt(Number(p.equity)).toFixed(1)}`).join(" ");
  const yBase = initBal ? yAt(Number(initBal)) : null;
  const last = curve[curve.length - 1];
  const color = (last.equity >= (initBal || curve[0].equity)) ? "var(--pos)" : "var(--neg)";
  const maxDd = Math.max(0, ...curve.map((p) => Number(p.dd_pct || 0)));
  return `<svg class="tr-eq-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-label="Courbe d'équité">
    ${yBase != null ? `<line x1="${L}" y1="${yBase.toFixed(1)}" x2="${W - R}" y2="${yBase.toFixed(1)}" stroke="var(--line)" stroke-dasharray="4 3" stroke-width="1"/>` : ""}
    <polyline fill="none" stroke="${color}" stroke-width="2" points="${pts}"/>
    <circle cx="${xAt(curve.length - 1).toFixed(1)}" cy="${yAt(Number(last.equity)).toFixed(1)}" r="3" fill="${color}"/>
  </svg>
  <div class="muted mono" style="display:flex;justify-content:space-between;font-size:11px;margin-top:4px">
    <span>${esc(curve[0].date)} (${num(curve[0].equity, 0)} ${esc(ccy)})</span>
    <span>Min ${num(minV, 0)} · Max ${num(maxV, 0)} · DD max -${num(maxDd, 2)} %</span>
    <span>${esc(last.date)} (<b>${num(last.equity, 2)} ${esc(ccy)}</b>)</span>
  </div>`;
}

function liveAccountVoletHtml(acc, isOpen) {
  const m = acc.metrics || {};
  const ccy = acc.currency || "USD";
  const posRows = (acc.open_positions || []).map((p) => `<tr>
    <td><b>${esc(p.symbol)}</b></td><td>${esc(p.type)}</td><td class="r">${num(p.volume, 2)}</td>
    <td class="r">${esc(p.price_open)}</td><td class="r">${esc(p.price_current)}</td>
    <td class="r">${esc(p.sl || "—")} / ${esc(p.tp || "—")}</td>
    <td class="r ${sign(p.profit)}">${num(p.profit, 2)} ${esc(ccy)}</td>
    <td class="muted">${esc(p.strategy_name || p.comment || (p.magic ? `magic:${p.magic}` : "—"))}</td>
  </tr>`);
  const stratRows = (m.strategies || []).map((s) => `<tr>
    <td><b>${esc(s.strategy)}</b></td><td class="r">${int(s.trades)}</td>
    <td class="r ${sign(s.net)}">${num(s.net, 2)}</td>
    <td class="r">${s.win_rate_pct != null ? `${num(s.win_rate_pct, 1)}%` : "—"}</td>
    <td class="r">${s.profit_factor === "∞" ? "∞" : (s.profit_factor != null ? num(s.profit_factor, 2) : "—")}</td>
  </tr>`);
  const tradeRows = (acc.recent_trades || []).map((t) => `<tr>
    <td class="nowrap muted">${esc(t.date || "—")}</td>
    <td><b>${esc(t.symbol)}</b></td><td>${esc(t.type)}</td><td class="r">${num(t.volume, 2)}</td>
    <td class="r ${sign(t.net)}">${t.net >= 0 ? "+" : ""}${num(t.net, 2)}</td>
    <td class="muted">${esc(t.strategy_name || t.comment || (t.magic ? `magic:${t.magic}` : "—"))}</td>
  </tr>`);

  const retStr = m.return_pct != null ? ` (${m.return_pct >= 0 ? "+" : ""}${num(m.return_pct, 2)}%)` : "";
  const ftmoStatus = acc.ftmo_rules?.status;
  const ftmoBadge = ftmoStatus && ftmoStatus !== "ok"
    ? `<span class="badge ${ftmoStatus === "warn" ? "warn" : "neg"}">FTMO ${esc(ftmoStatus)}</span>`
    : "";
  return `<details class="card tr-volet" id="tr-volet-${esc(acc.login)}" data-login="${esc(acc.login)}"${isOpen ? " open" : ""}>
    <summary class="card-head tr-volet-head">
      <div class="card-title">${esc(acc.label)} (#${esc(acc.login)})</div>
      <div class="tr-volet-meta">
        ${ftmoBadge}
        <span class="badge ${acc.account_type === "Réel" ? "pos" : ""}">${esc(acc.account_type || "Démo")}</span>
        <span class="badge ${acc.online ? "pos" : "warn"}">${acc.online ? "En ligne" : "Terminal fermé"}</span>
        <span class="muted">${esc(acc.server || "MT5")}</span>
        <span class="tr-volet-stat">Équité <b>${num(m.equity, 2)} ${esc(ccy)}</b></span>
        <span class="tr-volet-stat ${sign(m.net_profit)}"><b>${m.net_profit >= 0 ? "+" : ""}${num(m.net_profit, 2)} ${esc(ccy)}</b>${esc(retStr)}</span>
        <span class="muted">${int(m.trades_count)} trade${(m.trades_count || 0) > 1 ? "s" : ""} · PF ${fmtPf(m)}</span>
      </div>
    </summary>
    <div class="tr-volet-body">
      ${kpis([
        ["Solde / Équité", `${num(m.balance, 2)} ${ccy}`, `équité ${num(m.equity, 2)} · fl. ${num(m.floating, 2)}`, sign(m.floating)],
        ["Net Profit", `${m.net_profit >= 0 ? "+" : ""}${num(m.net_profit, 2)} ${ccy}`, `rendement ${m.return_pct != null ? `${m.return_pct >= 0 ? "+" : ""}${num(m.return_pct, 2)}%` : "—"}`, sign(m.net_profit)],
        ["Profit Factor", fmtPf(m), `${int(m.trades_count)} trades · win ${m.win_rate_pct != null ? `${num(m.win_rate_pct, 1)}%` : "—"}`],
        ["Sharpe / Sortino", fmtMetric(m.sharpe), `Sortino ${fmtMetric(m.sortino)} · Calmar ${fmtMetric(m.calmar)}`],
        ["Max Drawdown", m.max_dd_pct ? `-${num(m.max_dd_pct, 2)}%` : "0.00%", `-${num(m.max_dd_usd, 2)} ${ccy} · Recov. ${fmtMetric(m.recovery_factor)}`, m.max_dd_pct > 0 ? "neg" : ""],
        ["VaR 95% (1j) / CVaR", m.var_95_usd != null ? `-${num(m.var_95_usd, 2)} ${ccy}` : "—", `VaR95 ${fmtMetric(m.var_95_pct, "%")} · VaR99 ${fmtMetric(m.var_99_pct, "%")} · CVaR ${fmtMetric(m.cvar_95_pct, "%")}`, m.var_95_usd ? "warn" : ""],
      ], "kpi-grid-6")}
      <div class="muted" style="font-size:12px;margin:-4px 0 12px">
        Capital initial : <b>${num(m.initial_balance, 2)} ${esc(ccy)}</b> ·
        Gross Profit : <b class="pos">+${num(m.gross_profit, 2)}</b> ·
        Gross Loss : <b class="neg">${num(m.gross_loss, 2)}</b> ·
        Gain moy. : <b>${fmtMetric(m.avg_win)}</b> · Perte moy. : <b>${fmtMetric(m.avg_loss)}</b> ·
        Payoff : <b>${fmtMetric(m.payoff_ratio)}</b> · Expectancy : <b>${fmtMetric(m.expectancy)}</b> ·
        Volatilité ann. : <b>${fmtMetric(m.volatility_ann_pct, "%")}</b>
        ${m.trading_days < 2 ? ` · <span class="warn">Sharpe/VaR disponibles dès ≥ 2 jours tradés (${int(m.trading_days)} actuellement)</span>` : ""}
      </div>
      ${renderFtmoRulesHtml(acc.ftmo_rules, ccy)}
      ${(m.equity_curve || []).length >= 2 ? card("Courbe d'équité", renderEquitySvg(m.equity_curve, m.initial_balance, ccy), { tag: `${int(m.equity_curve.length)} pts` }) : ""}
      <div class="grid-2">
        ${card("Positions ouvertes", table(["Symbole", "Sens", ">Lots", ">Entrée", ">Actuel", ">SL / TP", ">P&L", "Stratégie"], posRows, "Aucune position ouverte."))}
        ${card("Performance par stratégie (EA / magic)", table(["Stratégie", ">Trades", ">Net", ">Win %", ">PF"], stratRows, "Aucun trade clôturé."))}
      </div>
      ${card("20 derniers trades clôturés", table(["Date", "Symbole", "Sens", ">Lots", ">Net", "Stratégie"], tradeRows, "Aucun trade clôturé enregistré."))}
    </div>
  </details>`;
}

function renderLiveAccountVolets(box, accs) {
  if (!box) return;
  const openMap = loadTrackVolets();
  const ftmoReal = accs.filter((a) => isFtmoAccount(a) && a.account_type === "Réel");
  const ftmoDemo = accs.filter((a) => isFtmoAccount(a) && a.account_type !== "Réel");
  const extras = accs.filter((a) => !isFtmoAccount(a) && (
    (a.metrics?.trades_count || 0) > 0 || (a.open_positions || []).length > 0 || String(a.login) === String(S.trackLogin)
  ));
  const list = [...ftmoReal, ...ftmoDemo, ...extras];
  if (!list.length) {
    box.innerHTML = "";
    return;
  }
  box.innerHTML = `<div class="section" style="margin:6px 0 10px">Détail par compte</div>`
    + list.map((a) => liveAccountVoletHtml(a, Boolean(openMap[String(a.login)]))).join("");
  box.querySelectorAll("details.tr-volet").forEach((det) => {
    det.ontoggle = () => {
      saveTrackVolet(det.dataset.login, det.open);
      if (det.open) window.dispatchEvent(new Event("resize"));
    };
  });
}

VIEWS.track = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("track") + `<div id="v-body" class="skeleton">Calcul du Track Record multi-comptes…</div><div id="track-detail"></div>`;
  paintServices();
  const d = await api(`/api/track/live${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "Track Record Live"); return; }

  const accs = d.accounts || [];
  const gl = d.global || {};
  const gm = gl.metrics || {};

  const accRows = accs.map((a) => {
    const m = a.metrics || {};
    const statusBadge = a.online
      ? `<span class="badge pos">En ligne</span>`
      : `<span class="badge warn">Terminal fermé</span>`;
    const typeBadge = `<span class="badge ${a.account_type === "Réel" ? "pos" : ""}">${esc(a.account_type || "Démo")}</span>`;
    return `<tr>
      <td><a href="#track" class="tr-pick" data-login="${esc(a.login)}"><b>${esc(a.label)}</b></a>
        <div class="muted mono">#${esc(a.login)} · ${esc(a.server || "—")}</div></td>
      <td>${typeBadge} ${statusBadge}</td>
      <td class="r mono">${num(m.initial_balance, 0)} <span class="muted">${esc(a.currency)}</span></td>
      <td class="r mono"><b>${num(m.equity, 2)}</b><div class="muted" style="font-size:11px">Solde ${num(m.balance, 2)}</div></td>
      <td class="r mono ${sign(m.net_profit)}"><b>${m.net_profit >= 0 ? "+" : ""}${num(m.net_profit, 2)}</b>
        <div class="muted" style="font-size:11px">${m.return_pct != null ? `${m.return_pct >= 0 ? "+" : ""}${num(m.return_pct, 2)}%` : "—"}</div></td>
      <td class="r mono">${int(m.trades_count)}<div class="muted" style="font-size:11px">${m.win_rate_pct != null ? `${num(m.win_rate_pct, 0)}% win` : "—"}</div></td>
      <td class="r mono"><b>${fmtPf(m)}</b></td>
      <td class="r mono">${fmtMetric(m.sharpe)}<div class="muted" style="font-size:11px">Sort. ${fmtMetric(m.sortino)}</div></td>
      <td class="r mono ${m.max_dd_pct > 0 ? "neg" : ""}">${m.max_dd_pct ? `-${num(m.max_dd_pct, 2)}%` : "0.00%"}</td>
      <td class="r mono">${m.var_95_usd != null ? `-${num(m.var_95_usd, 0)}` : "—"}<div class="muted" style="font-size:11px">${fmtMetric(m.var_95_pct, "%")} · CVaR ${fmtMetric(m.cvar_95_pct, "%")}</div></td>
    </tr>`;
  });

  const importForm = `<form id="tr-import-form" style="display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end">
    <label class="vps-field"><span>Compte</span>
      <select class="input" name="login">
        ${accs.map((a) => `<option value="${esc(a.login)}">${esc(a.label)} (#${esc(a.login)})</option>`).join("")}
      </select>
    </label>
    <label class="vps-field"><span>Relevé MT5 (.html / .xml / .csv)</span>
      <input class="input" type="file" name="file" accept=".html,.htm,.xml,.csv">
    </label>
    <button class="btn btn-sm" type="submit">Importer l'historique</button>
  </form>`;

  const expList = gl.net_exposure || [];
  const expRows = expList.map((e) => `<tr>
    <td><b>${esc(e.symbol)}</b></td>
    <td><span class="badge ${e.direction === "LONG" ? "pos" : e.direction === "SHORT" ? "neg" : ""}">${esc(e.direction)}</span></td>
    <td class="r mono"><b>${e.net_lots >= 0 ? "+" : ""}${num(e.net_lots, 2)}</b></td>
    <td class="r muted mono">${num(e.long_lots, 2)} / ${num(e.short_lots, 2)}</td>
    <td class="muted">${esc((e.accounts || []).join(", "))}</td>
    <td class="r mono ${sign(e.floating_pnl)}">${e.floating_pnl >= 0 ? "+" : ""}${num(e.floating_pnl, 2)}</td>
    <td>${e.warning ? `<span class="badge warn">${esc(e.warning)}</span>` : '<span class="muted">—</span>'}</td>
  </tr>`);
  const expCard = expList.length
    ? card("Exposition nette consolidée (tous comptes)", table(["Symbole", "Sens", ">Net lots", ">Long / Short", "Comptes", ">Flottant", "Alerte"], expRows), { tag: `${int(expList.length)} symbole(s)` })
    : "";

  $("#v-body", el).outerHTML = `
    <div class="card-head" style="margin:0 0 10px">
      <span class="muted">Agrégation temps réel : <b>${int(gl.online_count)}/${int(gl.accounts_count)}</b> compte(s) en ligne · <b>${int(gl.open_positions_count)}</b> position(s) ouverte(s)</span>
      <div class="card-actions"><button class="btn btn-sm btn-ghost" type="button" id="tr-refresh-btn">Actualiser historique MT5 (--history)</button></div>
    </div>
    ${kpis([
      ["Équité Globale", num(gm.equity, 2), `capital départ ${num(gm.initial_balance, 0)} · fl. ${num(gm.floating, 2)}`, sign(gm.floating)],
      ["Net Profit Global", `${gm.net_profit >= 0 ? "+" : ""}${num(gm.net_profit, 2)}`, `rendement ${gm.return_pct != null ? `${gm.return_pct >= 0 ? "+" : ""}${num(gm.return_pct, 2)}%` : "—"}`, sign(gm.net_profit)],
      ["Profit Factor Global", fmtPf(gm), `${int(gm.trades_count)} trades · win ${gm.win_rate_pct != null ? `${num(gm.win_rate_pct, 1)}%` : "—"}`],
      ["Sharpe Global", fmtMetric(gm.sharpe), `Sortino ${fmtMetric(gm.sortino)} · Calmar ${fmtMetric(gm.calmar)}`],
      ["Max Drawdown Global", gm.max_dd_pct ? `-${num(gm.max_dd_pct, 2)}%` : "0.00%", `-${num(gm.max_dd_usd, 2)} · Recov. ${fmtMetric(gm.recovery_factor)}`, gm.max_dd_pct > 0 ? "neg" : ""],
      ["VaR 95% (1j) / CVaR", gm.var_95_usd != null ? `-${num(gm.var_95_usd, 2)}` : "—", `VaR95 ${fmtMetric(gm.var_95_pct, "%")} · VaR99 ${fmtMetric(gm.var_99_pct, "%")} · CVaR ${fmtMetric(gm.cvar_95_pct, "%")}`, gm.var_95_usd ? "warn" : ""],
    ], "kpi-grid-6")}
    ${card("Track Record par compte (Fond propre, FTMO Free Trial, FTMO 100k × 2)",
      table(["Compte", "Type · État", ">Départ", ">Équité / Solde", ">Net Profit", ">Trades", ">PF", ">Sharpe", ">Max DD", ">VaR 95% (1j)"], accRows, "Aucun compte."),
      { tag: `cliquer un compte pour le détail · mis à jour ${ago(d.updated_at)}` })}
    ${expCard}
    ${card("Importer un relevé MT5 pour un compte hors ligne (ex. Fond propre Blueberry)", importForm, { tag: "HTML / XML / CSV MT5" })}`;

  const detailBox = $("#track-detail", el);
  renderLiveAccountVolets(detailBox, accs);

  el.querySelectorAll(".tr-pick").forEach((a) => {
    a.onclick = (e) => {
      e.preventDefault();
      const login = a.dataset.login;
      S.trackLogin = login;
      saveTrackVolet(login, true);
      let det = detailBox.querySelector(`details.tr-volet[data-login="${CSS.escape(String(login))}"]`);
      if (!det) {
        renderLiveAccountVolets(detailBox, accs);
        det = detailBox.querySelector(`details.tr-volet[data-login="${CSS.escape(String(login))}"]`);
      } else {
        det.open = true;
      }
      if (det) det.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };
  });

  $("#tr-refresh-btn", el).onclick = () => render({ refresh: true });

  S.trdFilter = S.trdFilter || { login: "", symbol: "", strategy: "", outcome: "" };
  $("#tr-import-form", el).onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const file = fd.get("file");
    if (!file || !file.name) { toast("Sélectionnez un relevé MT5 (.html, .xml ou .csv)", true); return; }
    try {
      const content = await file.text();
      await post("/api/track/live/import", { login: fd.get("login"), filename: file.name, content });
      toast("Relevé importé dans le Track Record");
      S.trackLogin = fd.get("login");
      saveTrackVolet(S.trackLogin, true);
      render();
    } catch (err) { toast(err.message, true); }
  };
};

function fmtDurSec(sec) {
  if (sec == null || Number.isNaN(Number(sec))) return "—";
  const s = Math.max(0, Math.round(Number(sec)));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  const rm = m % 60;
  if (h < 24) return rm ? `${h}h ${String(rm).padStart(2, "0")}` : `${h}h`;
  const j = Math.floor(h / 24);
  const rh = h % 24;
  return rh ? `${j}j ${rh}h` : `${j}j`;
}

VIEWS.trade_record = async (el, { refresh = false } = {}) => {
  S.trdFilter = S.trdFilter || { login: "", symbol: "", strategy: "", outcome: "" };
  const gen = S.renderGen;
  el.innerHTML = `<div id="v-body" class="skeleton">Chargement du Trade Record FTMO réels…</div>`;

  const load = async (force = false) => {
    const f = S.trdFilter;
    const qs = new URLSearchParams();
    if (force) qs.set("refresh", "1");
    if (f.login) qs.set("login", f.login);
    if (f.symbol) qs.set("symbol", f.symbol);
    if (f.strategy) qs.set("strategy", f.strategy);
    if (f.outcome) qs.set("outcome", f.outcome);
    const q = qs.toString();
    return api(`/api/trading/trade-record${q ? `?${q}` : ""}`);
  };

  const paint = (d) => {
    if (gen !== S.renderGen) return;
    const body = $("#v-body", el);
    if (!body) return;
    if (!d || d.ok === false) {
      body.outerHTML = `<div id="v-body">${failed(d, "Trade Record FTMO réels")}</div>`;
      return;
    }

    const s = d.summary || {};
    const accs = d.accounts || [];
    const trades = d.trades || [];
    const openPos = d.open_positions || [];
    const fo = d.filter_options || {};
    const f = S.trdFilter;
    const fees = (Number(s.total_commission) || 0) + (Number(s.total_swap) || 0);

    const accCards = accs.map((a) => {
      const m = a.metrics || {};
      const r = a.ftmo_rules || {};
      const on = f.login === String(a.login);
      const retTxt = m.return_pct != null ? `${m.return_pct >= 0 ? "+" : ""}${num(m.return_pct, 2)}%` : "—";
      return `<button type="button" class="trd-acc ${on ? "on" : ""}" data-trd-login="${esc(a.login)}">
        <div class="trd-acc-head">
          <div><b>${esc(a.label)}</b> <span class="muted mono">#${esc(a.login)}</span></div>
          <div><span class="badge ${a.online ? "pos" : "warn"}">${a.online ? "En ligne" : "Fermé"}</span></div>
        </div>
        <div class="trd-acc-num">
          <span style="font-size:17px;font-weight:700">${num(m.equity, 2)} ${esc(a.currency)}</span>
          <span class="${sign(m.net_profit)}"><b>${m.net_profit >= 0 ? "+" : ""}${num(m.net_profit, 2)}</b> (${esc(retTxt)})</span>
        </div>
        <div class="muted" style="font-size:11.5px;display:flex;justify-content:space-between;gap:8px">
          <span>${int(m.trades_count)} trades · PF ${fmtPf(m)} · ${int(a.open_count)} pos.</span>
          <span>Jour ${num(r.daily_loss_pct || 0, 2)}%/5% · Total ${num(r.total_loss_pct || 0, 2)}%/10%</span>
        </div>
      </button>`;
    }).join("");

    const statPairs = [
      ["Gain moyen", s.avg_win != null ? `+${num(s.avg_win, 2)} USD` : "—", "pos"],
      ["Perte moyenne", s.avg_loss != null ? `${num(s.avg_loss, 2)} USD` : "—", "neg"],
      ["Meilleur trade", s.best_trade != null ? `${s.best_trade >= 0 ? "+" : ""}${num(s.best_trade, 2)} USD` : "—", sign(s.best_trade)],
      ["Pire trade", s.worst_trade != null ? `${s.worst_trade >= 0 ? "+" : ""}${num(s.worst_trade, 2)} USD` : "—", sign(s.worst_trade)],
      ["Payoff Ratio", fmtMetric(s.payoff_ratio), ""],
      ["Expectancy", s.expectancy != null ? `${s.expectancy >= 0 ? "+" : ""}${num(s.expectancy, 2)} USD` : "—", sign(s.expectancy)],
      ["Série gains max", s.max_win_streak != null ? `${int(s.max_win_streak)}` : "—", ""],
      ["Série pertes max", s.max_loss_streak != null ? `${int(s.max_loss_streak)}` : "—", ""],
      ["Durée moyenne", fmtDurSec(s.avg_duration_s), ""],
      ["Volatilité ann.", fmtMetric(s.volatility_ann_pct, " %"), ""],
      ["Recovery / Calmar", `${fmtMetric(s.recovery_factor)} / ${fmtMetric(s.calmar)}`, ""],
      ["VaR 95% / CVaR (1j)", s.var_95_usd != null ? `-${num(s.var_95_usd, 0)} / -${num(s.cvar_95_usd, 0)} USD` : "—", ""],
    ];

    const openHtml = openPos.length ? card(
      `Positions ouvertes en cours (${int(openPos.length)})`,
      table(
        ["Compte", "Symbole", "Sens", ">Lots", ">Entrée", ">Actuel", ">SL / TP", ">Flottant", "Stratégie (EA)"],
        openPos.map((p) => `<tr>
          <td><b>${esc(p.account_label)}</b></td>
          <td><b>${esc(p.symbol)}</b></td>
          <td><span class="badge ${/buy/i.test(p.type) ? "pos" : "neg"}">${esc(p.type)}</span></td>
          <td class="r">${num(p.volume, 2)}</td>
          <td class="r mono">${esc(p.price_open)}</td>
          <td class="r mono">${esc(p.price_current)}</td>
          <td class="r mono muted">${esc(p.sl || "—")} / ${esc(p.tp || "—")}</td>
          <td class="r mono ${sign(p.profit)}"><b>${p.profit >= 0 ? "+" : ""}${num(p.profit, 2)} ${esc(p.currency)}</b></td>
          <td class="muted">${esc(p.strategy_name || "—")}</td>
        </tr>`)
      ),
      { tag: "temps réel · mis à jour à la clôture" }
    ) : "";

    const stratRows = (s.strategies || []).map((st) => `<tr>
      <td><b>${esc(st.strategy)}</b></td>
      <td class="r">${int(st.trades)}</td>
      <td class="r mono ${sign(st.net)}"><b>${st.net >= 0 ? "+" : ""}${num(st.net, 2)}</b></td>
      <td class="r">${st.win_rate_pct != null ? `${num(st.win_rate_pct, 1)} %` : "—"}</td>
      <td class="r">${st.profit_factor === "∞" ? "∞" : (st.profit_factor != null ? num(st.profit_factor, 2) : "—")}</td>
    </tr>`);

    const symRows = (d.by_symbol || []).map((sy) => `<tr>
      <td><b>${esc(sy.symbol)}</b></td>
      <td class="r">${int(sy.trades)}</td>
      <td class="r">${num(sy.lots, 2)}</td>
      <td class="r mono ${sign(sy.net)}"><b>${sy.net >= 0 ? "+" : ""}${num(sy.net, 2)}</b></td>
      <td class="r">${sy.win_rate_pct != null ? `${num(sy.win_rate_pct, 1)} %` : "—"}</td>
    </tr>`);

    const tradeRows = trades.map((t) => {
      const hasPx = t.open_price != null && t.close_price != null;
      const pxCell = hasPx
        ? `<span class="mono">${esc(t.open_price)} → ${esc(t.close_price)}</span>`
        : `<span class="mono">${esc(t.close_price ?? "—")}</span>`;
      const ptsCell = t.points != null ? `${t.points >= 0 ? "+" : ""}${num(t.points, Math.abs(t.points) < 10 ? 4 : 2)}` : "—";
      const frais = (Number(t.commission) || 0) + (Number(t.swap) || 0);
      return `<tr>
        <td class="nowrap mono muted" title="${esc(t.open_at ? `Ouvert ${t.open_at}` : "")}">${esc(t.close_at || t.date || "—")}</td>
        <td class="nowrap">${esc(t.account_label)}</td>
        <td><b>${esc(t.symbol)}</b></td>
        <td><span class="badge ${t.type === "BUY" ? "pos" : "neg"}">${esc(t.type)}</span></td>
        <td class="r mono">${num(t.volume, 2)}</td>
        <td class="nowrap r">${pxCell}</td>
        <td class="r mono ${sign(t.points)}">${esc(ptsCell)}</td>
        <td class="nowrap r muted">${esc(fmtDurSec(t.duration_s))}</td>
        <td class="r mono ${sign(t.profit)}">${t.profit >= 0 ? "+" : ""}${num(t.profit, 2)}</td>
        <td class="r mono muted" title="Comm. ${num(t.commission, 2)} · Swap ${num(t.swap, 2)}">${frais ? num(frais, 2) : "0,00"}</td>
        <td class="r mono ${sign(t.net)}"><b>${t.net >= 0 ? "+" : ""}${num(t.net, 2)}</b></td>
        <td class="r mono ${sign(t.return_pct)}">${t.return_pct != null ? `${t.return_pct >= 0 ? "+" : ""}${num(t.return_pct, 2)} %` : "—"}</td>
        <td class="r mono muted">${num(t.balance_after, 2)}</td>
        <td class="muted">${esc(t.strategy_name || "—")}</td>
      </tr>`;
    });

    const filtersBar = `<div class="trd-filters">
      <select class="input" id="trd-f-login">
        <option value="">Tous les FTMO réels</option>
        ${(fo.accounts || []).map((a) => `<option value="${esc(a.login)}" ${f.login === String(a.login) ? "selected" : ""}>${esc(a.label)} (#${esc(a.login)})</option>`).join("")}
      </select>
      <select class="input" id="trd-f-sym">
        <option value="">Tous symboles</option>
        ${(fo.symbols || []).map((sy) => `<option value="${esc(sy)}" ${f.symbol === sy ? "selected" : ""}>${esc(sy)}</option>`).join("")}
      </select>
      <select class="input" id="trd-f-strat">
        <option value="">Toutes stratégies</option>
        ${(fo.strategies || []).map((st) => `<option value="${esc(st)}" ${f.strategy === st ? "selected" : ""}>${esc(st)}</option>`).join("")}
      </select>
      <select class="input" id="trd-f-out">
        <option value="">Tous résultats</option>
        <option value="win" ${f.outcome === "win" ? "selected" : ""}>Gagnants uniquement</option>
        <option value="loss" ${f.outcome === "loss" ? "selected" : ""}>Perdants uniquement</option>
      </select>
      ${(f.login || f.symbol || f.strategy || f.outcome) ? btn("Réinitialiser", { act: "trd-reset" }, "btn-ghost btn-sm") : ""}
    </div>`;

    body.outerHTML = `<div id="v-body">
      <div class="card-head" style="margin:0 0 12px">
        <span class="muted">Comptes FTMO réels uniquement (${accs.map((a) => `${esc(a.label)} #${esc(a.login)}`).join(" · ") || "—"}) · actualisé ${ago(d.updated_at)}</span>
        <div class="card-actions">${btn("Actualiser MT5 (--history)", { act: "trd-refresh" }, "btn btn-sm btn-ghost")}</div>
      </div>
      <div class="trd-accs">${accCards}</div>
      ${kpis([
        ["Capital / Équité", `${num(s.equity, 2)} USD`, `départ ${num(s.initial_balance, 0)} · fl. ${s.floating >= 0 ? "+" : ""}${num(s.floating, 2)}`, sign(s.floating)],
        ["Net Profit", `${s.net_profit >= 0 ? "+" : ""}${num(s.net_profit, 2)} USD`, `rendement ${s.return_pct != null ? `${s.return_pct >= 0 ? "+" : ""}${num(s.return_pct, 2)} %` : "—"}`, sign(s.net_profit)],
        ["Trades · Win Rate", `${int(s.trades_count)}`, `${int(s.wins)} G · ${int(s.losses)} P · ${s.win_rate_pct != null ? `${num(s.win_rate_pct, 1)} %` : "—"}`],
        ["Profit Factor", fmtPf(s), `expectancy ${s.expectancy != null ? `${s.expectancy >= 0 ? "+" : ""}${num(s.expectancy, 2)} USD` : "—"}`, sign(s.expectancy)],
        ["Max Drawdown", s.max_dd_pct ? `-${num(s.max_dd_pct, 2)} %` : "0,00 %", `-${num(s.max_dd_usd, 2)} USD · Sharpe ${fmtMetric(s.sharpe)}`, s.max_dd_pct > 0 ? "neg" : ""],
        ["Volume · Frais", `${num(s.total_lots, 2)} lots`, `comm. ${num(s.total_commission, 2)} · swap ${num(s.total_swap, 2)} (net ${num(fees, 2)})`],
      ], "kpi-grid-6")}
      <div class="grid-2">
        ${card("Courbe d'équité · FTMO réels", renderEquitySvg(s.equity_curve, s.initial_balance, "USD"), { tag: `${int((s.equity_curve || []).length)} pts` })}
        ${card("Statistiques détaillées", `<div class="trd-stat-grid">${statPairs.map(([k, v, cls]) => `<div class="trd-stat-row"><span>${esc(k)}</span><b class="${cls}">${esc(v)}</b></div>`).join("")}</div>`, { tag: `${int(s.trading_days)} jour(s) tradé(s)` })}
      </div>
      ${openHtml}
      <div class="grid-2">
        ${card("Performance par stratégie (EA)", table(["Stratégie", ">Trades", ">Net", ">Win %", ">PF"], stratRows, "Aucun trade."))}
        ${card("Performance par instrument", table(["Symbole", ">Trades", ">Lots", ">Net", ">Win %"], symRows, "Aucun trade."))}
      </div>
      ${card(
        `Journal des trades (${int(trades.length)})`,
        `${filtersBar}${table(
          ["Clôture", "Compte", "Symbole", "Sens", ">Lots", ">Ouverture → Sortie", ">Pts", ">Durée", ">Brut", ">Frais", ">Net", ">Rend.", ">Solde", "Stratégie (EA)"],
          tradeRows,
          "Aucun trade clôturé pour cette sélection."
        )}`,
        { tag: "actualisation auto à la clôture" }
      )}
    </div>`;

    el.querySelectorAll("[data-trd-login]").forEach((b) => {
      b.onclick = () => {
        S.trdFilter.login = S.trdFilter.login === b.dataset.trdLogin ? "" : b.dataset.trdLogin;
        load().then(paint);
      };
    });
    const bindSel = (id, key) => {
      const sel = $(id, el);
      if (sel) sel.onchange = () => { S.trdFilter[key] = sel.value; load().then(paint); };
    };
    bindSel("#trd-f-login", "login");
    bindSel("#trd-f-sym", "symbol");
    bindSel("#trd-f-strat", "strategy");
    bindSel("#trd-f-out", "outcome");
    const resetBtn = $('[data-act="trd-reset"]', el);
    if (resetBtn) resetBtn.onclick = () => { S.trdFilter = { login: "", symbol: "", strategy: "", outcome: "" }; load().then(paint); };
    const refBtn = $('[data-act="trd-refresh"]', el);
    if (refBtn) refBtn.onclick = async () => { refBtn.disabled = true; try { paint(await load(true)); toast("Trade Record actualisé depuis MT5"); } catch (e) { toast(e.message, true); } };
  };

  let d = await load(refresh);
  paint(d);
  let stamp = JSON.stringify([d.updated_at, d.last_closed_at, (d.trades || []).length, (d.open_positions || []).length, (d.summary || {}).equity]);
  S.timers.push(setInterval(async () => {
    if (document.hidden || S.tab !== "trading" || S.secTab.trading !== "trade_record") return;
    try {
      const nd = await load(false);
      const ns = JSON.stringify([nd.updated_at, nd.last_closed_at, (nd.trades || []).length, (nd.open_positions || []).length, (nd.summary || {}).equity]);
      if (ns !== stamp) {
        stamp = ns;
        d = nd;
        const y = window.scrollY;
        paint(nd);
        window.scrollTo(0, y);
      }
    } catch { /* orchestrateur occupé */ }
  }, 15000));
};

// ── Investissement : Allocations, Monte Carlo, Positions & Veille hebdo ─────
const PICK_STATUS_LABEL = { new: "À étudier", watch: "Suivi", bought: "Acheté", passed: "Écarté" };
const PICK_FIN_LABEL = {
  price: "Cours", market_cap: "Cap.", revenue_growth: "Croiss. CA", gross_margin: "Marge brute",
  operating_margin: "Marge op.", fcf: "FCF", pe: "P/E", ev_ebitda: "EV/EBITDA", ev_sales: "EV/CA",
  net_debt: "Dette nette", as_of: "Date",
};
const DONUT_PALETTE = ["#111111", "#2563eb", "#0f766e", "#b45309", "#6d28d9", "#be123c", "#475569", "#94a3b8"];

function capDonut(title, rawObj) {
  const entries = Object.entries(rawObj || {})
    .filter(([, v]) => v != null && +v > 0)
    .map(([k, v]) => [k, +v])
    .sort((a, b) => b[1] - a[1]);
  if (!entries.length) {
    return `<div style="border:1px solid var(--line2);padding:12px"><div style="font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:600;margin-bottom:8px">${esc(title)}</div><div class="empty">Donnée absente.</div></div>`;
  }
  const total = entries.reduce((s, [, v]) => s + v, 0) || 1;
  const norm = entries.map(([k, v]) => [k, v / total]);
  const slices = [];
  let rest = 0;
  for (const [k, v] of norm) {
    if (slices.length < 7 && v >= 0.02) slices.push([k, v]);
    else rest += v;
  }
  if (rest > 0.001) slices.push(["Autres", rest]);

  const r = 38;
  const circ = 2 * Math.PI * r;
  let cum = 0;
  const rings = slices.map(([k, v], i) => {
    const color = DONUT_PALETTE[i % DONUT_PALETTE.length];
    const dash = v * circ;
    const off = -cum * circ;
    cum += v;
    return `<circle cx="60" cy="60" r="${r}" fill="none" stroke="${color}" stroke-width="18"
      stroke-dasharray="${dash.toFixed(2)} ${circ.toFixed(2)}" stroke-dashoffset="${off.toFixed(2)}"
      transform="rotate(-90 60 60)"><title>${esc(k)} : ${num(v * 100, 1)} %</title></circle>`;
  }).join("");

  const legend = slices.map(([k, v], i) => {
    const color = DONUT_PALETTE[i % DONUT_PALETTE.length];
    return `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:12px;padding:2px 0">
      <span style="display:flex;align-items:center;gap:6px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
        <i style="display:inline-block;width:9px;height:9px;background:${color};flex-shrink:0"></i>${esc(k)}
      </span>
      <span class="mono muted" style="flex-shrink:0">${num(v * 100, 1)} %</span>
    </div>`;
  }).join("");

  return `<div style="border:1px solid var(--line2);padding:12px">
    <div style="font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:600;margin-bottom:10px">${esc(title)}</div>
    <div style="display:grid;grid-template-columns:112px 1fr;gap:12px;align-items:center">
      <svg viewBox="0 0 120 120" width="112" height="112" role="img" aria-label="${esc(title)}">
        <circle cx="60" cy="60" r="${r}" fill="none" stroke="#f1f5f9" stroke-width="18"/>
        ${rings}
      </svg>
      <div style="min-width:0">${legend}</div>
    </div>
  </div>`;
}

function capMonteCarloSvg(mcRebal, capital) {
  const cap = capital || 10000;
  const hKeys = ["1", "3", "5"].filter((k) => mcRebal && mcRebal[k]);
  if (!hKeys.length) return '<div class="empty">Simulation Monte Carlo indisponible.</div>';

  const pts = [{ yr: 0, p01: cap, p05: cap, p50: cap, p95: cap }];
  for (const k of hKeys) {
    const h = mcRebal[k];
    pts.push({
      yr: Number(k),
      p01: cap * (1 + (h.p01 ?? 0)),
      p05: cap * (1 + (h.p05 ?? 0)),
      p50: cap * (1 + (h.mediane ?? 0)),
      p95: cap * (1 + (h.p95 ?? 0)),
    });
  }
  const allVals = pts.flatMap((p) => [p.p01, p.p05, p.p50, p.p95, cap]);
  const lo = Math.min(...allVals) * 0.94;
  const hi = Math.max(...allVals) * 1.04;
  const span = hi - lo || 1;
  const maxYr = pts[pts.length - 1].yr || 5;
  const w = 540, h = 185, padL = 56, padR = 56, padT = 16, padB = 26;
  const gx = (yr) => padL + (yr / maxYr) * (w - padL - padR);
  const gy = (val) => padT + (1 - (val - lo) / span) * (h - padT - padB);
  const line = (key) => pts.map((p, i) => `${i ? "L" : "M"}${gx(p.yr).toFixed(1)} ${gy(p[key]).toFixed(1)}`).join(" ");
  const cone = [
    ...pts.map((p, i) => `${i ? "L" : "M"}${gx(p.yr).toFixed(1)} ${gy(p.p95).toFixed(1)}`),
    ...pts.slice().reverse().map((p) => `L${gx(p.yr).toFixed(1)} ${gy(p.p05).toFixed(1)}`),
    "Z",
  ].join(" ");
  const last = pts[pts.length - 1];
  const y0 = gy(cap).toFixed(1);

  return `<div>
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="185" role="img" aria-label="Simulation Monte Carlo">
      <line x1="${padL}" y1="${y0}" x2="${w - padR}" y2="${y0}" stroke="#cbd5e1" stroke-dasharray="3 3"/>
      <text x="${padL - 6}" y="${Number(y0) + 4}" text-anchor="end" font-size="10" fill="#64748b">${int(Math.round(cap))} €</text>
      <path d="${cone}" fill="rgba(37, 99, 235, 0.12)"/>
      <path d="${line("p01")}" fill="none" stroke="#dc2626" stroke-width="1.2" stroke-dasharray="4 3"/>
      <path d="${line("p05")}" fill="none" stroke="#64748b" stroke-width="1.2"/>
      <path d="${line("p95")}" fill="none" stroke="#2563eb" stroke-width="1.3"/>
      <path d="${line("p50")}" fill="none" stroke="#111111" stroke-width="2.2"/>
      ${pts.map((p) => `<g>
        <line x1="${gx(p.yr).toFixed(1)}" y1="${padT}" x2="${gx(p.yr).toFixed(1)}" y2="${h - padB}" stroke="#f1f5f9"/>
        <circle cx="${gx(p.yr).toFixed(1)}" cy="${gy(p.p50).toFixed(1)}" r="3" fill="#111111"/>
        <text x="${gx(p.yr).toFixed(1)}" y="${h - 8}" text-anchor="middle" font-size="10.5" fill="#475569">${p.yr === 0 ? "Départ" : `${p.yr} an${p.yr > 1 ? "s" : ""}`}</text>
      </g>`).join("")}
      <text x="${gx(last.yr) + 6}" y="${gy(last.p95).toFixed(1)}" font-size="10" fill="#2563eb">P95 ${int(Math.round(last.p95))} €</text>
      <text x="${gx(last.yr) + 6}" y="${gy(last.p50).toFixed(1)}" font-size="10.5" font-weight="700" fill="#111111">Méd. ${int(Math.round(last.p50))} €</text>
      <text x="${gx(last.yr) + 6}" y="${gy(last.p05).toFixed(1)}" font-size="10" fill="#64748b">P5 ${int(Math.round(last.p05))} €</text>
      <text x="${gx(last.yr) + 6}" y="${(gy(last.p01) + 4).toFixed(1)}" font-size="10" fill="#dc2626">P1 ${int(Math.round(last.p01))} €</text>
    </svg>
    <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#475569;margin-top:4px">
      <span><b style="color:#111111">━━</b> Médiane (P50)</span>
      <span><b style="color:#2563eb">━━</b> Bande P5–P95</span>
      <span><b style="color:#dc2626">- -</b> Pire 1 % (P1)</span>
    </div>
  </div>`;
}

function capMdInline(raw) {
  let s = esc(raw);
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, (_, label, url) => {
    const clean = safeUrl(url.replace(/&amp;/g, "&"));
    return clean ? `<a href="${esc(clean)}" target="_blank" rel="noopener">${label}</a>` : label;
  });
  s = s.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  s = s.replace(/`([^`]+)`/g, '<span class="mono">$1</span>');
  return s;
}

function capRenderMd(md) {
  const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let inList = false;
  let tblRows = [];
  const flushList = () => { if (inList) { out.push("</ul>"); inList = false; } };
  const flushTable = () => {
    if (!tblRows.length) return;
    const head = tblRows[0];
    const body = tblRows.slice(1).map((r) => `<tr>${r.map((c) => `<td>${capMdInline(c)}</td>`).join("")}</tr>`);
    out.push(table(head, body));
    tblRows = [];
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    if (line.startsWith("|")) {
      flushList();
      const cells = line.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
      if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;
      tblRows.push(cells);
      continue;
    }
    flushTable();
    if (!line.trim()) { flushList(); continue; }
    if (line.startsWith("### ")) { flushList(); out.push(`<div style="font-weight:600;font-size:13px;margin:10px 0 4px">${capMdInline(line.slice(4))}</div>`); continue; }
    if (line.startsWith("## ")) { flushList(); out.push(`<div style="font-weight:700;font-size:13.5px;margin:12px 0 4px;border-bottom:1px solid var(--line2);padding-bottom:3px">${capMdInline(line.slice(3))}</div>`); continue; }
    if (line.startsWith("# ")) { flushList(); continue; }
    if (line.startsWith("> ")) { flushList(); out.push(`<div class="note note-info" style="margin:6px 0">${capMdInline(line.slice(2))}</div>`); continue; }
    if (line.startsWith("- ") || line.startsWith("* ")) {
      if (!inList) { out.push('<ul style="margin:6px 0 6px 18px;padding:0;font-size:13px">'); inList = true; }
      out.push(`<li style="margin:3px 0">${capMdInline(line.slice(2))}</li>`);
      continue;
    }
    flushList();
    out.push(`<p style="margin:6px 0;font-size:13px">${capMdInline(line)}</p>`);
  }
  flushList();
  flushTable();
  return out.join("");
}

// ── Investissement › Analyses : notes de recherche actions (docs/DOCTRINE_INVESTISSEMENT.md) ─────────────────────
// Chiffres de la note tels que publiés (manifeste) et séries Capitalis ; les curseurs ne font qu'appliquer les
// formules de la doctrine (BPA × P/E, DCF inversé, règle des 2 % de perte de queue) à d'autres hypothèses.
const EQ = { mode: "lecture", range: "3A", metric: 0, fin: "revenue", sim: "jump", note: null, val: {}, rdcf: {}, size: {} };
const EQH = new WeakMap();
const eqUsd = (v, d = 2) => (v == null ? "—" : `${num(v, d)} $`);
const eqGap = (v, ref) => (v == null || !ref ? "—" : `${signed((v / ref - 1) * 100, 0)} %`);
const eqScale = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / ((d1 - d0) || 1)) * (r1 - r0);
function eqTicks(lo, hi, n = 4) {
  const span = hi - lo || 1, raw = span / n, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || mag * 10;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}
const eqPath = (pts) => pts.filter(([, y]) => y != null && Number.isFinite(y)).map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
const eqYAxis = (ticks, y, L, W, R, fmt = (v) => num(v, 0)) => ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${y(t).toFixed(1)}" y2="${y(t).toFixed(1)}" stroke="var(--line2)"/>
  <text x="${L - 6}" y="${(y(t) + 3.5).toFixed(1)}" text-anchor="end" class="eq-ax">${fmt(t)}</text>`).join("");
// Survol : un guide vertical et une info-bulle, l'indice le plus proche de la souris parmi `xs` (coordonnées du viewBox).
const eqChart = (svg, hover) => { const id = `eqc${Math.random().toString(36).slice(2, 9)}`; if (hover) EQ._pending = (EQ._pending || []).concat([[id, hover]]);
  return `<div class="eq-chart" id="${id}">${svg}<div class="eq-tip" hidden></div></div>`; };
function eqBindHovers(root) {
  for (const [id, h] of EQ._pending || []) {
    const wrap = root.querySelector(`#${id}`);
    if (!wrap) continue;
    EQH.set(wrap, h);
    const svg = wrap.querySelector("svg"), tip = wrap.querySelector(".eq-tip"), guide = svg.querySelector(".eq-guide");
    const move = (e) => {
      const r = svg.getBoundingClientRect(), vx = ((e.clientX - r.left) / r.width) * h.W;
      let i = 0, best = Infinity;
      h.xs.forEach((x, k) => { const d = Math.abs(x - vx); if (d < best) { best = d; i = k; } });
      if (guide) { guide.setAttribute("x1", h.xs[i]); guide.setAttribute("x2", h.xs[i]); guide.style.display = ""; }
      tip.innerHTML = h.tip(i);
      tip.hidden = false;
      const px = (h.xs[i] / h.W) * r.width;
      tip.style.left = `${Math.min(Math.max(px + 12, 0), r.width - tip.offsetWidth - 4)}px`;
      if (px + 12 + tip.offsetWidth > r.width) tip.style.left = `${Math.max(px - tip.offsetWidth - 12, 0)}px`;
    };
    svg.addEventListener("mousemove", move);
    svg.addEventListener("mouseleave", () => { tip.hidden = true; if (guide) guide.style.display = "none"; });
  }
  EQ._pending = [];
}

// 1 · cours, moyenne 200 jours, zones de la note
function eqPrice(p, n) {
  if (!p || !p.dates || p.dates.length < 10) return `<div class="empty">Historique de cours absent (data/investment/notes_data/hist).</div>`;
  const W = 1100, H = 300, L = 48, R = 150, T = 12, B = 26;
  const yrs = { "1A": 1, "3A": 3, "5A": 5, "10A": 10 }[EQ.range] || 3;
  const last = new Date(p.dates[p.dates.length - 1]), cut = new Date(last);
  cut.setFullYear(cut.getFullYear() - yrs);
  const i0 = Math.max(0, p.dates.findIndex((d) => new Date(d) >= cut));
  const D = p.dates.slice(i0), C = p.close.slice(i0), M = p.sma200.slice(i0);
  const lv = [[n.entry_capitalis, "Zone d'entrée Capitalis", "var(--warn)", "4 3"], [n.buy_below, "Zone d'achat Horacle", "var(--pos)", "4 3"], [n.central_value, "Valeur centrale Horacle", "var(--ink)", "1 3"]].filter((x) => x[0] != null);
  const all = [...C, ...M.filter((v) => v != null), ...lv.map((x) => x[0])];
  let lo = Math.min(...all), hi = Math.max(...all);
  const pad = (hi - lo) * 0.05; lo -= pad; hi += pad;
  const x = (i) => L + (i / (D.length - 1)) * (W - L - R), y = eqScale(lo, hi, H - B, T);
  const xt = [0, 0.2, 0.4, 0.6, 0.8, 1].map((f) => Math.round(f * (D.length - 1)));
  const svg = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px" role="img" aria-label="Cours de ${esc(n.name)}">
    ${eqYAxis(eqTicks(lo, hi, 5), y, L, W, R)}
    ${xt.map((i) => `<text x="${x(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" class="eq-ax">${esc(D[i].slice(5, 7))}/${esc(D[i].slice(2, 4))}</text>`).join("")}
    ${lv.map(([v, lab, col, dash]) => `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="${col}" stroke-dasharray="${dash}"/>
      <text x="${W - R + 6}" y="${(y(v) + 3.5).toFixed(1)}" class="eq-lab" fill="${col}">${esc(lab)} ${num(v, 0)}</text>`).join("")}
    <path d="${eqPath(M.map((v, i) => [x(i), v == null ? null : y(v)]))}" fill="none" stroke="var(--faint)" stroke-dasharray="5 3"/>
    <path d="${eqPath(C.map((v, i) => [x(i), y(v)]))}" fill="none" stroke="var(--ink)" stroke-width="1.3"/>
    <circle cx="${x(D.length - 1).toFixed(1)}" cy="${y(C[C.length - 1]).toFixed(1)}" r="3" fill="var(--ink)"/>
    <line class="eq-guide" y1="${T}" y2="${H - B}" stroke="var(--muted)" style="display:none"/></svg>`;
  const xs = D.map((_, i) => x(i));
  return eqChart(svg, { W, xs, tip: (i) => `<b>${esc(D[i])}</b><br>Clôture ${eqUsd(C[i])}<br>Moyenne 200 j ${eqUsd(M[i])}${n.entry_capitalis ? `<br>vs zone Capitalis ${eqGap(C[i], n.entry_capitalis)}` : ""}` });
}

// 2 · ratios face aux pairs : une mesure à la fois, médiane des pairs en trait
function eqPeers(pe, n) {
  if (!pe || !pe.metrics || !pe.metrics.length) return `<div class="empty">Panel de pairs absent du manifeste.</div>`;
  const m = pe.metrics[Math.min(EQ.metric, pe.metrics.length - 1)];
  const vals = m.values.map((v) => (v == null ? null : +v));
  const fin = vals.filter((v) => v != null).concat([m.median]);
  const lo = Math.min(0, ...fin), hi = Math.max(0, ...fin);
  const W = 620, rowH = 24, L = 70, R = 70, H = pe.tickers.length * rowH + 26;
  const x = eqScale(lo, hi, L, W - R);
  const order = vals.map((v, i) => [v, i]).filter(([v]) => v != null).sort((a, b) => (m.better === "low" ? a[0] - b[0] : b[0] - a[0]));
  const rank = order.findIndex(([, i]) => i === 0) + 1;
  const svg = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px" role="img" aria-label="${esc(m.label)}">
    <line x1="${x(0).toFixed(1)}" x2="${x(0).toFixed(1)}" y1="4" y2="${H - 22}" stroke="var(--line)"/>
    ${pe.tickers.map((t, i) => {
      const v = vals[i], yy = 6 + i * rowH, me = i === 0;
      if (v == null) return `<text x="${L - 8}" y="${yy + 13}" text-anchor="end" class="eq-ax ${me ? "eq-me" : ""}">${esc(t)}</text><text x="${x(0) + 6}" y="${yy + 13}" class="eq-ax">n.s.</text>`;
      const x0 = Math.min(x(0), x(v)), w = Math.max(1, Math.abs(x(v) - x(0)));
      return `<text x="${L - 8}" y="${yy + 13}" text-anchor="end" class="eq-ax ${me ? "eq-me" : ""}">${esc(t)}</text>
        <rect x="${x0.toFixed(1)}" y="${yy + 3}" width="${w.toFixed(1)}" height="${rowH - 9}" fill="${me ? "var(--ink)" : "#c7c7cc"}"><title>${esc(t)} : ${num(v, 1)}</title></rect>
        <text x="${(v >= 0 ? x(v) + 5 : x(v) - 5).toFixed(1)}" y="${yy + 13}" text-anchor="${v >= 0 ? "start" : "end"}" class="eq-ax ${me ? "eq-me" : ""}">${num(v, v % 1 ? 1 : 0)}</text>`;
    }).join("")}
    <line x1="${x(m.median).toFixed(1)}" x2="${x(m.median).toFixed(1)}" y1="2" y2="${H - 22}" stroke="var(--warn)" stroke-dasharray="4 3"/>
    <text x="${x(m.median).toFixed(1)}" y="${H - 8}" text-anchor="middle" class="eq-lab" fill="var(--warn)">${esc(pe.median_label || "médiane")} ${num(m.median, 1)}</text></svg>`;
  const opts = pe.metrics.map((mm, i) => `<option value="${i}" ${i === EQ.metric ? "selected" : ""}>${esc(mm.label)}</option>`).join("");
  const me = vals[0];
  const vsMed = me == null ? "non significatif" : `${m.better === "low" ? (me <= m.median ? "sous" : "au-dessus de") : (me >= m.median ? "au-dessus de" : "sous")} la médiane (${num(me, 1)} contre ${num(m.median, 1)})`;
  const good = me != null && (m.better === "low" ? me <= m.median : me >= m.median);
  return `<div class="eq-ctrl"><select data-eq="metric">${opts}</select>
      <span class="muted">${esc(n.ticker)} : <b class="${good ? "pos" : "neg"}">${esc(vsMed)}</b>${rank ? ` · ${rank}<sup>e</sup> sur ${order.length} (${m.better === "low" ? "plus bas" : "plus haut"} = mieux)` : ""}</span></div>
    <div class="eq-two"><div>${svg}</div><div>${table(["", ...pe.tickers.map((t) => `>${t}`), `>${pe.median_label || "Médiane"}`], pe.metrics.map((mm, i) => `<tr class="${i === EQ.metric ? "eq-on" : ""}"><td>${esc(mm.label)}</td>${mm.values.map((v, j) => `<td class="r ${j === 0 ? "eq-me-c" : ""}">${v == null ? "n.s." : num(v, Math.abs(v) < 10 && v % 1 ? 2 : 1)}</td>`).join("")}<td class="r"><b>${num(mm.median, 1)}</b></td></tr>`))}</div></div>
    <p class="muted">${esc(pe.caption || "")} Source : Capitalis, fondamentaux à la date de la note.</p>`;
}

// 2 bis · états financiers : exercices et trimestres, marges en lignes
const EQ_FIN = [["revenue", "Chiffre d'affaires"], ["operating_income", "Résultat opérationnel"], ["net_income", "Résultat net"], ["ebitda", "EBITDA"], ["free_cash_flow", "Flux de trésorerie disponible"]];
function eqFinancials(f) {
  if (!f || !f.annual) return `<div class="empty">États financiers absents.</div>`;
  const big = Math.max(...(f.annual.revenue || []).filter((v) => v != null)) > 5e9;
  const unit = big ? 1e9 : 1e6, ul = big ? "Mds $" : "M$";
  const bars = (blk, key, quarterly) => {
    const idx = blk.dates.map((_, i) => i).filter((i) => blk[key] && blk[key][i] != null);
    if (!idx.length) return `<div class="empty">Série absente.</div>`;
    const W = 560, H = 240, L = 44, R = quarterly ? 40 : 10, T = 14, B = 24;
    const vals = idx.map((i) => blk[key][i] / unit);
    const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals) * 1.12 || 1;
    const y = eqScale(lo, hi, H - B, T), bw = (W - L - R) / idx.length;
    const mg = quarterly ? [["gross_margin", "var(--pos)", "Marge brute"], ["operating_margin", "var(--warn)", "Marge opé."]] : [];
    const mv = mg.flatMap(([k]) => idx.map((i) => blk[k] && blk[k][i]).filter((v) => v != null));
    const ym = mv.length ? eqScale(Math.min(0, ...mv), Math.max(...mv) * 1.1, H - B, T) : null;
    return `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px">
      ${eqYAxis(eqTicks(lo, hi, 4), y, L, W, R)}
      <line x1="${L}" x2="${W - R}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="var(--ink)" stroke-width="0.6"/>
      ${idx.map((i, k) => { const v = blk[key][i] / unit, x0 = L + k * bw + bw * 0.18;
        const lab = quarterly ? `${blk.dates[i].slice(5, 7)}/${blk.dates[i].slice(2, 4)}` : blk.dates[i].slice(0, 4);
        return `<rect x="${x0.toFixed(1)}" y="${Math.min(y(v), y(0)).toFixed(1)}" width="${(bw * 0.64).toFixed(1)}" height="${Math.max(1, Math.abs(y(v) - y(0))).toFixed(1)}" fill="${v < 0 ? "var(--neg)" : "#c9d3e0"}" stroke="var(--ink)" stroke-width="0.5"><title>${esc(blk.dates[i])} : ${num(v, 2)} ${ul}</title></rect>
          <text x="${(x0 + bw * 0.32).toFixed(1)}" y="${(Math.min(y(v), y(0)) - 3).toFixed(1)}" text-anchor="middle" class="eq-ax">${num(v, big ? 1 : 0)}</text>
          <text x="${(x0 + bw * 0.32).toFixed(1)}" y="${H - 8}" text-anchor="middle" class="eq-ax">${esc(lab)}</text>`; }).join("")}
      ${ym ? mg.map(([k, col, lab], j) => { const pts = idx.map((i, kk) => [L + kk * bw + bw / 2, blk[k] && blk[k][i] != null ? ym(blk[k][i]) : null]);
        return `<path d="${eqPath(pts)}" fill="none" stroke="${col}" stroke-width="1.4"/>${pts.filter(([, yy]) => yy != null).map(([xx, yy], q) => `<circle cx="${xx.toFixed(1)}" cy="${yy.toFixed(1)}" r="2.6" fill="${col}"><title>${esc(lab)} ${num(blk[k][idx[q]], 1)} %</title></circle>`).join("")}
          <text x="${W - R + 3}" y="${T + 10 + j * 12}" class="eq-lab" fill="${col}">${esc(lab.split(" ")[1] || lab)}</text>`; }).join("") : ""}
    </svg>`;
  };
  const seg = `<div class="seg">${EQ_FIN.map(([k, l]) => `<button data-eq="fin" data-v="${k}" class="${EQ.fin === k ? "on" : ""}">${esc(l)}</button>`).join("")}</div>`;
  return `<div class="eq-ctrl">${seg}<span class="muted">en ${ul}</span></div>
    <div class="eq-two"><div><div class="eq-sub">Exercices annuels</div>${bars(f.annual, EQ.fin, false)}</div>
    <div><div class="eq-sub">Trimestres, avec marges brute et opérationnelle (%)</div>${bars(f.quarterly, EQ.fin, true)}</div></div>
    <p class="muted">Source : Capitalis, états financiers (dernier trimestre disponible dans Capitalis, qui peut précéder celui commenté dans la note).</p>`;
}

// 3 · valorisation : grille BPA × P/E et curseurs, DCF inversé, fourchettes
function eqGridValue(sc, eps, pe, r = sc.discount_rate || 0) { return (eps * pe) / (1 + r) ** (sc.years || 0); }
function eqValuation(n) {
  const sc = n.scenarios;
  if (!sc) return `<div class="empty">Scénarios absents du manifeste.</div>`;
  const st = EQ.val[n.id] || (EQ.val[n.id] = { eps: sc.rows[sc.central[0]].eps, pe: sc.pe[sc.central[1]], g: (sc.rows[sc.central[0]].growth ?? null), r: sc.discount_rate || 0 });
  const px = n.price_ref;
  const grid = sc.rows.map((row) => sc.pe.map((p) => eqGridValue(sc, row.eps, p)));
  const growthMode = sc.base_eps != null;
  const head = `<tr><th>${esc(sc.row_label)}</th>${sc.pe.map((p, j) => `<th class="r">P/E de ${int(p)}${sc.pe_labels && sc.pe_labels[j] ? `<div class="meta">${esc(sc.pe_labels[j])}</div>` : ""}</th>`).join("")}</tr>`;
  const body = sc.rows.map((row, i) => `<tr><td>${esc(row.label)} <span class="faint">(BPA ${num(row.eps, 2)} $)</span></td>${grid[i].map((v, j) => {
    const central = i === sc.central[0] && j === sc.central[1];
    return `<td class="r eq-cell ${central ? "eq-central" : ""} ${v >= px ? "pos" : "neg"}" data-eq="cell" data-eps="${row.eps}" data-pe="${sc.pe[j]}" data-g="${row.growth ?? ""}" title="Reprendre ces hypothèses dans les curseurs">${num(v, 0)}<div class="meta">${eqGap(v, px)}</div></td>`;
  }).join("")}</tr>`).join("");
  const [er, ec] = growthMode ? [[0, 0.8], [sc.pe_range[0], sc.pe_range[1]]] : [sc.eps_range, sc.pe_range];
  const sliders = `<div class="eq-sliders">
    ${growthMode
      ? `<label>Croissance du BPA sur deux ans <b data-eq-out="g">${num(st.g * 100, 0)} %/an</b><input type="range" min="${er[0]}" max="${er[1]}" step="0.01" value="${st.g}" data-eq="vg"></label>`
      : `<label>BPA retenu <b data-eq-out="eps">${num(st.eps, 2)} $</b><input type="range" min="${er[0]}" max="${er[1]}" step="0.05" value="${st.eps}" data-eq="veps"></label>`}
    <label>Multiple (P/E) <b data-eq-out="pe">${num(st.pe, 1)}</b><input type="range" min="${ec[0]}" max="${ec[1]}" step="0.5" value="${st.pe}" data-eq="vpe"></label>
    ${growthMode ? `<label>Actualisation sur ${int(sc.years)} ans <b data-eq-out="r">${num(st.r * 100, 1)} %</b><input type="range" min="0.06" max="0.18" step="0.005" value="${st.r}" data-eq="vr"></label>` : ""}
  </div>`;
  return `<p class="muted">${esc(sc.caption)} Case encadrée : valeur centrale de la note. Cliquer une case reprend ses hypothèses.</p>
    <div class="tbl-wrap"><table class="tbl eq-grid"><thead>${head}</thead><tbody>${body}</tbody></table></div>
    <div class="eq-two eq-sim"><div>${sliders}</div><div id="eq-val-out">${eqValOut(n)}</div></div>`;
}
function eqValOut(n) {
  const sc = n.scenarios, st = EQ.val[n.id], px = n.price_ref;
  const eps = sc.base_eps != null ? sc.base_eps * (1 + st.g) ** 2 : st.eps;
  const v = eqGridValue(sc, eps, st.pe, sc.base_eps != null ? st.r : 0);
  const central = eqGridValue(sc, sc.rows[sc.central[0]].eps, sc.pe[sc.central[1]]);
  const adverse = eqGridValue(sc, sc.rows[0].eps, sc.pe[0]);
  const asym = (x) => (px - adverse > 0 ? (x - px) / (px - adverse) : null);
  const a = asym(v), a0 = asym(central);
  const rule = (x) => (x == null ? "—" : x >= 1.45 ? "achat possible dès maintenant, une demi-position" : x >= 1 ? "achat au repli seulement, vers la zone d'entrée" : "aucun achat au-dessus du haut de la ligne centrale");
  return kpis([
    ["Valeur, vos hypothèses", `<span class="${v >= px ? "pos" : "neg"}">${eqUsd(v, 0)}</span>`, `${eqGap(v, px)} vs cours de référence ${eqUsd(px)}${sc.base_eps != null ? ` · BPA à 3 ans ${num(eps, 2)} $` : ""}`],
    ["Asymétrie, vos hypothèses", a == null ? "—" : num(a, 2), `gain vers votre valeur ÷ perte vers le scénario défavorable (${eqUsd(adverse, 0)}) : ${esc(rule(a))}`],
    ["Asymétrie de la note", a0 == null ? "—" : num(a0, 2), `valeur centrale ${eqUsd(central, 0)} · ${esc(rule(a0))} (doctrine §3)`],
  ], "eq-kpis");
}
// DCF inversé : croissance g sur 5 ans, ramenée linéairement à la croissance terminale sur 5 ans, valeur terminale de Gordon
function eqPv(cf0, g, r, gt) {
  let v = 0, cf = cf0;
  for (let t = 1; t <= 10; t++) { const gr = t <= 5 ? g : g + ((gt - g) * (t - 5)) / 5; cf *= 1 + gr; v += cf / (1 + r) ** t; }
  return v + (cf * (1 + gt)) / (r - gt) / (1 + r) ** 10;
}
function eqImplied(cf0, ev, r, gt) {
  if (!(cf0 > 0) || !(ev > 0) || r <= gt) return null;
  let lo = -0.5, hi = 2.0;
  if (eqPv(cf0, hi, r, gt) < ev) return null;
  for (let k = 0; k < 80; k++) { const m = (lo + hi) / 2; if (eqPv(cf0, m, r, gt) < ev) lo = m; else hi = m; }
  return (lo + hi) / 2;
}
function eqRdcf(n) {
  const d = n.rdcf;
  if (!d) return `<div class="empty">DCF inversé absent du manifeste.</div>`;
  const st = EQ.rdcf[n.id] || (EQ.rdcf[n.id] = { r: d.central_rate, gt: d.terminal, px: n.price_ref });
  return `<p class="muted">Croissance annuelle du ${esc(d.cf_label)} (${num(d.cf0, d.cf0 < 5 ? 3 : 1)} ${esc(d.unit)}) que le cours suppose sur cinq ans, ramenée ensuite à la croissance terminale sur cinq autres années. Valeur d'entreprise ${num(d.ev, 1)} ${esc(d.unit)} au cours de référence. Taux de la note : ${esc(d.rate_note || "")}.</p>
    <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Taux d'actualisation</th>${d.rates.map((r) => `<th class="r">${num(r * 100, 0)} %</th>`).join("")}</tr></thead>
      <tbody><tr><td>Croissance implicite (note)</td>${d.implied.map((g, i) => `<td class="r ${d.rates[i] === d.central_rate ? "eq-central" : ""}">${int(g)} %</td>`).join("")}</tr>
      <tr><td class="muted">Recalcul ici, même méthode</td>${d.rates.map((r) => { const g = eqImplied(d.cf0, d.ev, r, d.terminal); return `<td class="r muted">${g == null ? "—" : `${num(g * 100, 1)} %`}</td>`; }).join("")}</tr></tbody></table></div>
    <div class="eq-two eq-sim"><div class="eq-sliders">
      <label>Taux d'actualisation <b data-eq-out="dr">${num(st.r * 100, 1)} %</b><input type="range" min="0.07" max="0.16" step="0.0025" value="${st.r}" data-eq="dr"></label>
      <label>Croissance terminale <b data-eq-out="dg">${num(st.gt * 100, 2)} %</b><input type="range" min="0.01" max="0.045" step="0.0025" value="${st.gt}" data-eq="dg"></label>
      <label>Cours testé <b data-eq-out="dp">${num(st.px, 2)} $</b><input type="range" min="${(n.price_ref * 0.4).toFixed(2)}" max="${(n.price_ref * 1.8).toFixed(2)}" step="0.5" value="${st.px}" data-eq="dp"></label>
    </div><div id="eq-rdcf-out">${eqRdcfOut(n)}</div></div>`;
}
function eqRdcfOut(n) {
  const d = n.rdcf, st = EQ.rdcf[n.id];
  const ev = d.ev + (n.mcap_bn || 0) * (st.px / n.price_ref - 1);
  const g = eqImplied(d.cf0, ev, st.r, st.gt);
  const rs = []; for (let r = 0.08; r <= 0.1501; r += 0.0025) rs.push(r);
  const gs = rs.map((r) => eqImplied(d.cf0, ev, r, st.gt));
  const W = 560, H = 210, L = 38, R = 10, T = 10, B = 22;
  const ok = gs.filter((v) => v != null);
  if (!ok.length) return `<div class="empty">Hypothèses hors domaine (le taux doit dépasser la croissance terminale).</div>`;
  const lo = Math.min(0, ...ok), hi = Math.max(...ok) * 1.1;
  const x = eqScale(rs[0], rs[rs.length - 1], L, W - R), y = eqScale(lo, hi, H - B, T);
  const svg = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px">${eqYAxis(eqTicks(lo * 100, hi * 100, 4).map((t) => t / 100), y, L, W, R, (v) => `${num(v * 100, 0)}`)}
    ${[0.08, 0.1, 0.12, 0.14].map((r) => `<text x="${x(r).toFixed(1)}" y="${H - 6}" text-anchor="middle" class="eq-ax">${num(r * 100, 0)} %</text>`).join("")}
    <path d="${eqPath(rs.map((r, i) => [x(r), gs[i] == null ? null : y(gs[i])]))}" fill="none" stroke="var(--ink)" stroke-width="1.3"/>
    ${d.rates.map((r, i) => `<circle cx="${x(r).toFixed(1)}" cy="${y(d.implied[i] / 100).toFixed(1)}" r="3" fill="var(--warn)"><title>note : ${d.implied[i]} % à ${num(r * 100, 0)} %</title></circle>`).join("")}
    ${g != null && st.r >= rs[0] && st.r <= rs[rs.length - 1] ? `<circle cx="${x(st.r).toFixed(1)}" cy="${y(g).toFixed(1)}" r="4" fill="none" stroke="var(--pos)" stroke-width="1.6"/>` : ""}</svg>`;
  return `${kpis([["Croissance implicite", g == null ? "—" : `${num(g * 100, 1)} %/an`, g == null ? "" : `flux multiplié par ${num((1 + g) ** 5, 1)} en cinq ans`],
    ["Valeur d'entreprise testée", `${num(ev, 1)} ${esc(d.unit)}`, `au cours de ${eqUsd(st.px)}`]], "eq-kpis")}
    ${svg}<p class="muted">Courbe : croissance implicite selon le taux, au cours testé. Points ambre : table de la note. Cercle bleu : vos hypothèses.</p>`;
}
function eqFootball(n) {
  const rows = n.football || [];
  if (!rows.length) return `<div class="empty">Fourchettes absentes du manifeste.</div>`;
  const marks = [[n.price_ref, "Cours", "var(--neg)", ""], [n.entry_capitalis, "Zone Capitalis", "var(--warn)", "4 3"], [n.buy_below, "Zone d'achat Horacle", "var(--pos)", "4 3"]].filter((m) => m[0] != null);
  const hi = Math.max(...rows.map((r) => r[2]), ...marks.map((m) => m[0])) * 1.06;
  const W = 1100, L = 270, R = 40, rowH = 34, H = rows.length * rowH + 40;
  const x = eqScale(0, hi, L, W - R);
  const svg = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px">
    ${eqTicks(0, hi, 6).map((t) => `<line x1="${x(t).toFixed(1)}" x2="${x(t).toFixed(1)}" y1="4" y2="${H - 30}" stroke="var(--line2)"/><text x="${x(t).toFixed(1)}" y="${H - 16}" text-anchor="middle" class="eq-ax">${num(t, 0)}</text>`).join("")}
    ${rows.map(([lab, lo, top, mid], i) => { const yy = 8 + i * rowH;
      return `<text x="${L - 10}" y="${yy + 15}" text-anchor="end" class="eq-ax">${esc(lab)}</text>
        <rect x="${x(lo).toFixed(1)}" y="${yy + 4}" width="${(x(top) - x(lo)).toFixed(1)}" height="16" fill="#c9d3e0" stroke="var(--ink)" stroke-width="0.6"><title>${esc(lab)} : ${num(lo, 0)} à ${num(top, 0)}${mid != null ? `, centre ${num(mid, 0)}` : ""}</title></rect>
        <text x="${(x(lo) - 4).toFixed(1)}" y="${yy + 16}" text-anchor="end" class="eq-ax">${num(lo, 0)}</text>
        <text x="${(x(top) + 4).toFixed(1)}" y="${yy + 16}" class="eq-ax">${num(top, 0)}</text>
        ${mid != null ? `<line x1="${x(mid).toFixed(1)}" x2="${x(mid).toFixed(1)}" y1="${yy + 1}" y2="${yy + 23}" stroke="var(--ink)" stroke-width="2.4"/><text x="${x(mid).toFixed(1)}" y="${yy}" text-anchor="middle" class="eq-lab">${num(mid, 0)}</text>` : ""}`; }).join("")}
    ${marks.map(([v, lab, col, dash]) => `<line x1="${x(v).toFixed(1)}" x2="${x(v).toFixed(1)}" y1="2" y2="${H - 30}" stroke="${col}" stroke-dasharray="${dash}" stroke-width="1.2"><title>${esc(lab)} ${num(v, 2)} $</title></line>`).join("")}</svg>`;
  const legend = marks.map(([v, lab, col, dash]) => `<span class="eq-leg"><i style="background:${dash ? "none" : col};border-top:2px ${dash ? "dashed" : "solid"} ${col};height:0"></i>${esc(lab)} ${eqUsd(v)}</span>`).join("");
  return `${svg}<div class="eq-legend">${legend}</div><p class="muted">Trait épais : valeur centrale de chaque méthode. Source : Capitalis (cours, objectifs des analystes, simulation à sauts de Merton) et calculs Horacle Capital.</p>`;
}

// 4 · régimes de taux (refaits sur les historiques Capitalis, même règle que la note)
function eqRegimes(rg, n) {
  if (!rg || !rg.series || !rg.series.length) return `<div class="empty">Historiques ^TNX ou du titre absents.</div>`;
  const labels = (n.regimes && n.regimes.labels) || rg.series.map((s) => s.ticker);
  const W = 560, H = 250, L = 40, R = 8, T = 16, B = 40;
  const all = rg.series.flatMap((s) => s.mean.filter((v) => v != null));
  const lo = Math.min(0, ...all) * 1.15, hi = Math.max(0, ...all) * 1.15 || 1;
  const y = eqScale(lo, hi, H - B, T), gw = (W - L - R) / 3, bw = (gw * 0.7) / rg.series.length;
  const cols = ["var(--ink)", "var(--warn)", "var(--faint)"];
  const bars = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px">${eqYAxis(eqTicks(lo, hi, 4), y, L, W, R)}
    <line x1="${L}" x2="${W - R}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="var(--ink)" stroke-width="0.6"/>
    ${rg.cats.map((c, ci) => rg.series.map((s, si) => { const v = s.mean[ci]; if (v == null) return ""; const x0 = L + ci * gw + gw * 0.15 + si * bw;
      return `<rect x="${x0.toFixed(1)}" y="${Math.min(y(v), y(0)).toFixed(1)}" width="${(bw - 2).toFixed(1)}" height="${Math.max(1, Math.abs(y(v) - y(0))).toFixed(1)}" fill="${cols[si]}"><title>${esc(labels[si])}, ${esc(c)} : ${signed(v, 1)} % annualisé sur ${int(s.count[ci])} mois</title></rect>
        <text x="${(x0 + bw / 2 - 1).toFixed(1)}" y="${(v >= 0 ? y(v) - 3 : y(v) + 11).toFixed(1)}" text-anchor="middle" class="eq-ax">${signed(v, 0)}</text>`; }).join("")
      + `<text x="${(L + ci * gw + gw / 2).toFixed(1)}" y="${H - 22}" text-anchor="middle" class="eq-ax">${esc(c)}</text><text x="${(L + ci * gw + gw / 2).toFixed(1)}" y="${H - 9}" text-anchor="middle" class="eq-ax faint">n = ${int(rg.series[0].count[ci])} mois</text>`).join("")}</svg>`;
  const t = rg.tnx || { dates: [], values: [] };
  let line = "";
  if (t.values.length > 2) {
    const W2 = 560, lo2 = Math.min(...t.values) * 0.9, hi2 = Math.max(...t.values) * 1.05;
    const x2 = (i) => L + (i / (t.values.length - 1)) * (W2 - L - 10), y2 = eqScale(lo2, hi2, H - B, T);
    const svg2 = `<svg viewBox="0 0 ${W2} ${H}" class="eq-svg" style="max-width:${W2}px">${eqYAxis(eqTicks(lo2, hi2, 4), y2, L, W2, 10, (v) => num(v, 1))}
      ${[0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * (t.dates.length - 1))).map((i) => `<text x="${x2(i).toFixed(1)}" y="${H - 22}" text-anchor="middle" class="eq-ax">${esc(t.dates[i].slice(0, 4))}</text>`).join("")}
      <path d="${eqPath(t.values.map((v, i) => [x2(i), y2(v)]))}" fill="none" stroke="var(--ink)" stroke-width="1.2"/>
      <line class="eq-guide" y1="${T}" y2="${H - B}" stroke="var(--muted)" style="display:none"/></svg>`;
    line = eqChart(svg2, { W: W2, xs: t.values.map((_, i) => x2(i)), tip: (i) => `<b>${esc(t.dates[i])}</b><br>10 ans US ${num(t.values[i], 2)} %` });
  }
  const leg = rg.series.map((s, si) => `<span class="eq-leg"><i style="background:${cols[si]}"></i>${esc(labels[si])}</span>`).join("");
  return `<div class="eq-two"><div><div class="eq-sub">Rendement mensuel moyen annualisé (%) selon la variation du 10 ans sur les trois mois précédents ${leg}</div>${bars}</div>
    <div><div class="eq-sub">Rendement du Treasury 10 ans (%)</div>${line}</div></div>
    <p class="muted">${esc(rg.start || "")} à ${esc(rg.end || "")}. Régime connu au début de chaque mois, sans information future. Calcul refait ici sur les historiques Capitalis, même règle que la note.</p>`;
}

// 5 · Monte-Carlo, distribution par modèle, taille conseillée
function eqMonteCarlo(c, n) {
  const mc = c.mc, sims = c.sims || [];
  let cone = `<div class="empty">Cône Monte-Carlo absent.</div>`;
  if (mc && mc.percentiles && mc.days) {
    const P = mc.percentiles, k = 1000, days = mc.days;
    const W = 560, H = 250, L = 40, R = 8, T = 10, B = 26;
    const lo = Math.min(...P.p5) / k * 0.95, hi = Math.max(...P.p95) / k * 1.03;
    const x = eqScale(0, days[days.length - 1], L, W - R), y = eqScale(lo, hi, H - B, T);
    const band = (a, b) => `M${days.map((d, i) => `${x(d).toFixed(1)},${y(P[a][i] / k).toFixed(1)}`).join("L")}L${days.slice().reverse().map((d, i) => `${x(d).toFixed(1)},${y(P[b][days.length - 1 - i] / k).toFixed(1)}`).join("L")}Z`;
    const svg = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px">${eqYAxis(eqTicks(lo, hi, 5), y, L, W, R)}
      ${[0, 63, 126, 189, 252].map((d) => `<text x="${x(d).toFixed(1)}" y="${H - 8}" text-anchor="middle" class="eq-ax">${d}</text>`).join("")}
      <path d="${band("p5", "p95")}" fill="#c9d3e0" opacity="0.45"/><path d="${band("p25", "p75")}" fill="#c9d3e0"/>
      <path d="${eqPath(days.map((d, i) => [x(d), y(P.p50[i] / k)]))}" fill="none" stroke="var(--ink)" stroke-width="1.3"/>
      <line x1="${L}" x2="${W - R}" y1="${y((mc.capital || 100000) / k).toFixed(1)}" y2="${y((mc.capital || 100000) / k).toFixed(1)}" stroke="var(--ink)" stroke-width="0.5"/>
      <line class="eq-guide" y1="${T}" y2="${H - B}" stroke="var(--muted)" style="display:none"/></svg>`;
    cone = `<div class="eq-sub">Valeur de 100 000 $ investis (milliers), ${int(mc.n)} trajectoires, jours de bourse</div>` + eqChart(svg, { W, xs: days.map((d) => x(d)),
      tip: (i) => `<b>jour ${int(days[i])}</b><br>95 % ${num(P.p95[i] / k, 0)}<br>75 % ${num(P.p75[i] / k, 0)}<br><b>médiane ${num(P.p50[i] / k, 0)}</b><br>25 % ${num(P.p25[i] / k, 0)}<br>5 % ${num(P.p5[i] / k, 0)}` });
  }
  const sel = sims.find((s) => s.key === EQ.sim) || sims[0];
  let dist = `<div class="empty">Simulations par modèle absentes.</div>`;
  if (sel && sel.distribution.length) {
    const D = sel.distribution, cap = sel.kpis.initial_capital || 100000, k = 1000;
    const W = 560, H = 250, L = 34, R = 8, T = 10, B = 26;
    const x = eqScale(D[0].lo / k, D[D.length - 1].hi / k, L, W - R), y = eqScale(0, Math.max(...D.map((b) => b.pct)) * 1.1, H - B, T);
    const p5 = sel.kpis.worst_case_p05;
    const svg = `<svg viewBox="0 0 ${W} ${H}" class="eq-svg" style="max-width:${W}px">${eqYAxis(eqTicks(0, Math.max(...D.map((b) => b.pct)) * 1.1, 4), y, L, W, R)}
      ${D.map((b) => `<rect x="${x(b.lo / k).toFixed(1)}" y="${y(b.pct).toFixed(1)}" width="${Math.max(1, x(b.hi / k) - x(b.lo / k) - 1).toFixed(1)}" height="${(y(0) - y(b.pct)).toFixed(1)}" fill="${b.c < cap ? "var(--neg)" : "var(--ink)"}" opacity="0.8"><title>${num(b.lo / k, 0)} à ${num(b.hi / k, 0)} k$ : ${num(b.pct, 1)} % des trajectoires</title></rect>`).join("")}
      ${eqTicks(D[0].lo / k, D[D.length - 1].hi / k, 5).map((t) => `<text x="${x(t).toFixed(1)}" y="${H - 8}" text-anchor="middle" class="eq-ax">${num(t, 0)}</text>`).join("")}
      <line x1="${x(cap / k).toFixed(1)}" x2="${x(cap / k).toFixed(1)}" y1="${T}" y2="${H - B}" stroke="var(--ink)"/>
      ${p5 ? `<line x1="${x(p5 / k).toFixed(1)}" x2="${x(p5 / k).toFixed(1)}" y1="${T}" y2="${H - B}" stroke="var(--warn)" stroke-dasharray="4 3"/><text x="${(x(p5 / k) + 4).toFixed(1)}" y="${T + 10}" class="eq-lab" fill="var(--warn)">quantile 5 % : ${num(p5 / k, 0)}</text>` : ""}</svg>`;
    dist = `<div class="eq-sub">${esc(sel.label)} : valeur à un an (milliers, rouge = perte), % des trajectoires</div>${svg}`;
  }
  const seg = `<div class="seg">${sims.map((s) => `<button data-eq="sim" data-v="${esc(s.key)}" class="${sel && s.key === sel.key ? "on" : ""}">${esc(s.label)}</button>`).join("")}</div>`;
  const used = new Set(((n.sizing || {}).models || []));
  const rows = sims.map((s) => { const q = s.kpis; const retained = used.has(s.type);
    return `<tr class="${sel && s.key === sel.key ? "eq-on" : ""}"><td>${esc(s.label)}${retained ? "" : ` <span class="faint">${(n.sizing && n.sizing.excluded && n.sizing.excluded[s.type]) ? "· exclu de la taille" : "· non retenu pour la taille"}</span>`}</td>
      <td class="r">${num(q.prob_profit_pct, 1)} %</td><td class="r ${q.median_return_pct >= 0 ? "pos" : "neg"}">${signed(q.median_return_pct, 1)} %</td>
      <td class="r">${num(q.var_95_pct, 1)} %</td><td class="r"><b>${num(q.cvar_95_pct, 1)} %</b></td><td class="r">${num(q.median_sim_dd_pct, 1)} %</td><td class="r faint">${int(s.n)}</td></tr>`; });
  return `<div class="eq-two"><div>${cone}</div><div><div class="eq-ctrl">${seg}</div>${dist}</div></div>
    ${table(["Modèle", ">Prob. de gain", ">Rendement médian", ">VaR 95 %", ">CVaR 95 %", ">Repli médian", ">Trajectoires"], rows)}
    <p class="muted">Source : Capitalis, simulations sur un an. Lire pour le risque, pas pour le rendement : la tendance estimée sur l'historique d'un titre qui a monté est trop haute.</p>`;
}
function eqSizing(c, n) {
  const sz = n.sizing || {}, sims = c.sims || [];
  const st = EQ.size[n.id] || (EQ.size[n.id] = { pf: 100000, budget: sz.tail_budget_pct || 2, models: (sz.models || []).slice() });
  const boxes = sims.map((s) => `<label class="eq-check"><input type="checkbox" data-eq="szm" value="${esc(s.type)}" ${st.models.includes(s.type) ? "checked" : ""}> ${esc(s.label)} <span class="faint">CVaR ${num(s.kpis.cvar_95_pct, 1)} %</span></label>`).join("");
  return `<div class="eq-two eq-sim"><div class="eq-sliders">
      <label>Valeur du portefeuille <b data-eq-out="pf">${num(st.pf, 0)} $</b><input type="range" min="10000" max="2000000" step="10000" value="${st.pf}" data-eq="pf"></label>
      <label>Budget de perte de queue par ligne <b data-eq-out="bud">${num(st.budget, 1)} %</b><input type="range" min="0.5" max="5" step="0.1" value="${st.budget}" data-eq="bud"></label>
      <div class="eq-checks"><div class="eq-sub">Modèles retenus pour la CVaR</div>${boxes}</div>
    </div><div id="eq-size-out">${eqSizeOut(c, n)}</div></div>`;
}
function eqSizeOut(c, n) {
  const sz = n.sizing || {}, st = EQ.size[n.id];
  const cv = (c.sims || []).filter((s) => st.models.includes(s.type)).map((s) => s.kpis.cvar_95_pct).filter((v) => v > 0);
  if (!cv.length) return `<div class="empty">Cocher au moins un modèle.</div>`;
  const lo = Math.min(...cv), hi = Math.max(...cv);
  const eMin = (st.budget / hi) * 100, eMax = (st.budget / lo) * 100;
  const ret = sz.retained_pct;
  return `${kpis([
    ["Exposition maximale", `${num(eMin, 1)} à ${num(eMax, 1)} %`, `${esc(num(st.budget, 1))} % ÷ CVaR 95 % de ${num(lo, 1)} à ${num(hi, 1)} %`],
    ["Retenu par la note", ret == null ? "—" : `${num(ret, 1)} %`, ret == null ? "" : `soit ${eqUsd((ret / 100) * st.pf, 0)} · perte de queue ${eqUsd((ret / 100) * st.pf * (hi / 100), 0)}`],
    ["Au bas de la fourchette", eqUsd((eMin / 100) * st.pf, 0), `pour ${eqUsd(st.pf, 0)} de portefeuille`],
  ], "eq-kpis")}
  <p><b>Construction</b> : ${esc(sz.tranches || "—")}</p>
  <p class="muted">Règle de la doctrine (§3, section 5) : perte de queue d'une ligne limitée à ${num(sz.tail_budget_pct || 2, 0)} % du portefeuille ; retenir le bas de la fourchette, l'abaisser si la gouvernance ou le bilan l'exigent.</p>`;
}

function eqMonitor(n) {
  const tone = (a) => (/sortie/i.test(a) ? "neg" : /réduction|report/i.test(a) ? "warn" : "pos");
  const rows = (n.monitor || []).map(([ind, cur, thr, act]) => `<tr><td><b>${esc(ind)}</b></td><td class="nowrap">${esc(cur)}</td><td>${esc(thr)}</td><td><span class="badge ${tone(act)}">${esc(act)}</span></td></tr>`);
  return `<div class="eq-two"><div><div class="eq-sub">Signaux qui rendraient le régime favorable</div><ul class="dm-list">${(n.signals || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
    <div><div class="eq-sub">Invalidation : nous sortons si</div><ul class="dm-list">${(n.invalidation || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div></div>
    ${table(["Indicateur", "Niveau à la date de la note", "Seuil", "Action"], rows)}
    <p class="muted">Niveaux au ${esc(n.prices_asof || "")}. Source : Capitalis, Horacle Hub et presse financière.</p>`;
}

function eqPdf(n, h = "calc(100vh - 230px)") {
  const src = `/api/equity/${encodeURIComponent(n.id)}/pdf`;
  return `<div class="eq-pdf"><div class="eq-ctrl"><span class="muted">Note publiée (PDF)</span><span>
      <a class="btn btn-ghost btn-sm" href="${src}" target="_blank" rel="noopener">Ouvrir dans un onglet</a>
      <a class="btn btn-ghost btn-sm" href="${src}" download>Télécharger</a></span></div>
    <iframe src="${src}#view=FitH&toolbar=1" title="${esc(n.name || n.id)}" style="height:${h}"></iframe></div>`;
}

function eqHeader(n) {
  const gapC = n.central_value != null ? eqGap(n.central_value, n.price_ref) : "—";
  return `<div class="eq-head">
    <div class="eq-lead"><div class="eq-kicker">${esc(n.exchange || "")} : ${esc(n.ticker || n.id)} · ${esc(n.sector || "")} · ${esc(n.country || "")}</div>
      <h3 class="eq-title">${esc(n.name)}</h3>
      <div class="muted">Note mise à jour le ${esc(n.published || "")} avec les cours de clôture du ${esc(n.prices_asof || "")}.</div>
      <p><b>Notre lecture.</b> ${esc(n.reading || "")}</p><p><b>Notre position.</b> ${esc(n.position || "")}</p></div>
    <div class="eq-keys">${kpis([
      ["Cours de référence", eqUsd(n.price_ref), ""],
      ["Valeur centrale", `<span class="${n.central_value >= n.price_ref ? "pos" : "neg"}">${eqUsd(n.central_value, 0)}</span>`, `${gapC} vs cours`],
      ["Zone d'entrée Capitalis", eqUsd(n.entry_capitalis), n.buy_below != null ? `zone d'achat Horacle : sous ${eqUsd(n.buy_below, 0)}` : ""],
      ["Risque conseillé", n.risk_max_pct != null ? `${num(n.risk_max_pct, 1)} %` : "—", "du portefeuille, au maximum"],
    ], "eq-kpis")}
    <div class="tbl-wrap"><table class="tbl eq-kv"><tbody>${(n.header || []).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="r">${esc(v)}</td></tr>`).join("")}</tbody></table></div></div></div>`;
}

function eqChain(ch) {
  if (!ch || !ch.rows) return "";
  const rows = ch.rows.map(([seg, soc, pe, g, m, dd]) => `<tr><td>${esc(seg)}</td><td>${esc(soc)}</td><td class="r">${num(pe, 1)}</td><td class="r pos">+${int(g)} %</td><td class="r">${num(m, 1)} %</td><td class="r neg">${num(dd, 1)} %</td></tr>`);
  return `${table(["Segment", "Société", ">P/E attendu", ">Croiss. CA", ">Marge opé.", ">Depuis plus haut"], rows)}
    ${ch.ideas ? `<p><b>Idées retenues</b> : ${esc(ch.ideas)}</p>` : ""}<p class="muted">${esc(ch.caption || "")} Source : Capitalis.</p>`;
}

function eqInteractive(n, c) {
  const sec = (num_, title, body, tag = "") => card(`${num_}. ${title}`, body, { tag });
  return `${eqHeader(n)}
    ${sec(1, "Cours et zones de la note", `<div class="eq-ctrl"><div class="seg">${["1A", "3A", "5A", "10A"].map((r) => `<button data-eq="range" data-v="${r}" class="${EQ.range === r ? "on" : ""}">${r}</button>`).join("")}</div><span class="muted">clôture, moyenne mobile 200 jours (tirets), zones de la note</span></div><div id="eq-price">${eqPrice(c.price, n)}</div>`, "Capitalis")}
    ${n.chain ? sec(1, "Secteurs rattachés", eqChain(n.chain)) : ""}
    ${sec(2, "Ratios face au secteur", `<div id="eq-peers">${eqPeers(n.peers, n)}</div>`)}
    ${sec(2, "Chiffre d'affaires, résultats et marges", `<div id="eq-fin">${eqFinancials(c.financials)}</div>`, "Capitalis")}
    ${sec(3, "Valorisation : scénarios de bénéfice et de multiple", `<div id="eq-val">${eqValuation(n)}</div>`, "interactif")}
    ${sec(3, "Ce que le cours suppose : le DCF inversé", `<div id="eq-rdcf">${eqRdcf(n)}</div>`, "interactif")}
    ${sec(3, "Synthèse des fourchettes", eqFootball(n))}
    ${sec(4, "Régime macro : rendement selon les taux", eqRegimes(c.regimes, n), "calcul refait")}
    ${sec(5, "Simulations de Monte-Carlo", `<div id="eq-mc">${eqMonteCarlo(c, n)}</div>`, "Capitalis")}
    ${sec(5, "Risque conseillé : la taille de la ligne", `<div id="eq-size">${eqSizing(c, n)}</div>`, "interactif")}
    ${sec(6, "Suivi de la position", eqMonitor(n))}`;
}

VIEWS.equity = async (el) => {
  const gen = S.renderGen;
  el.innerHTML = `<div class="skeleton">Lecture des notes de recherche…</div>`;
  const list = await api("/api/equity");
  if (gen !== S.renderGen) return;
  if (!list.ok) { el.innerHTML = failed(list, "Notes de recherche"); return; }
  const notes = list.notes || [];
  const want = location.hash.slice(1).split("/")[2];
  const cur = notes.find((x) => x.id === want) || notes.find((x) => x.id === EQ.note) || notes[0];
  EQ.note = cur ? cur.id : null;
  const chips = notes.map((x) => `<a href="#investissement/equity/${encodeURIComponent(x.id)}" class="eq-note ${cur && x.id === cur.id ? "on" : ""}">
      <b>${esc(x.ticker || x.id)}</b> <span>${esc(x.name || "")}</span>${x.structured ? `<em>${esc(x.stance || "")}</em>` : `<em>PDF seul</em>`}</a>`).join("");
  const modes = [["lecture", "Lecture interactive"], ["pdf", "Note PDF"], ["split", "Côte à côte"]];
  const bar = `<div class="eq-bar"><div class="eq-notes">${chips || '<span class="muted">Aucune note.</span>'}</div>
    <div class="eq-actions"><div class="seg">${modes.map(([k, l]) => `<button data-eq="mode" data-v="${k}" class="${EQ.mode === k ? "on" : ""}">${esc(l)}</button>`).join("")}</div>
      <label class="btn btn-ghost btn-sm eq-up">Déposer une note PDF<input type="file" accept="application/pdf" data-eq="upload" hidden></label>
      <a class="btn btn-ghost btn-sm" href="#investissement/doctrine_invest">Doctrine</a></div></div>`;
  if (!cur) { el.innerHTML = `${bar}<div class="card"><div class="empty">Aucune note dans data/investment/notes/. Déposer un PDF ou suivre la doctrine.</div></div>`; eqBind(el, null, null); return; }
  const d = await api(`/api/equity/${encodeURIComponent(cur.id)}`);
  if (gen !== S.renderGen) return;
  if (!d.ok) { el.innerHTML = bar + failed(d, cur.id); eqBind(el, null, null); return; }
  const n = d.note, c = d.charts || {};
  EQ._pending = [];
  let main;
  if (!n.structured) main = n.has_pdf ? eqPdf(n) : `<div class="empty">PDF absent.</div>`;
  else if (EQ.mode === "pdf") main = n.has_pdf ? eqPdf(n) : `<div class="note note-warn">PDF absent de data/investment/notes/.</div>`;
  else if (EQ.mode === "split") main = `<div class="eq-split"><div class="eq-split-l">${eqInteractive(n, c)}</div><div class="eq-split-r">${n.has_pdf ? eqPdf(n, "calc(100vh - 120px)") : ""}</div></div>`;
  else main = eqInteractive(n, c);
  el.innerHTML = `${bar}<div class="eq-body${n.structured && EQ.mode !== "pdf" && EQ.mode !== "split" ? " eq-cards" : ""}">${main}</div>`;
  eqBindHovers(el);
  eqBind(el, n, c);
};

function eqBind(el, n, c) {
  const repaint = (id, html) => { const box = $(`#${id}`, el); if (box) { EQ._pending = []; box.innerHTML = html; eqBindHovers(box); } };
  const out = (k, v) => { const b = el.querySelector(`[data-eq-out="${k}"]`); if (b) b.textContent = v; };
  el.onclick = (e) => {
    const t = e.target.closest("[data-eq]");
    if (!t || t.tagName === "INPUT" || t.tagName === "SELECT") return;
    const k = t.dataset.eq, v = t.dataset.v;
    if (k === "mode") { EQ.mode = v; VIEWS.equity(el); return; }
    if (!n) return;
    if (k === "range") { EQ.range = v; el.querySelectorAll('[data-eq="range"]').forEach((b) => b.classList.toggle("on", b.dataset.v === v)); repaint("eq-price", eqPrice(c.price, n)); }
    if (k === "fin") { EQ.fin = v; repaint("eq-fin", eqFinancials(c.financials)); }
    if (k === "sim") { EQ.sim = v; repaint("eq-mc", eqMonteCarlo(c, n)); }
    if (k === "cell") {
      const st = EQ.val[n.id];
      st.pe = +t.dataset.pe;
      if (t.dataset.g !== "") st.g = +t.dataset.g; else st.eps = +t.dataset.eps;
      st.r = n.scenarios.discount_rate || 0;
      repaint("eq-val", eqValuation(n));
    }
  };
  el.oninput = (e) => {
    const t = e.target, k = t.dataset && t.dataset.eq;
    if (!k || !n) return;
    const v = +t.value;
    const vs = EQ.val[n.id], rd = EQ.rdcf[n.id], sz = EQ.size[n.id];
    if (k === "veps") { vs.eps = v; out("eps", `${num(v, 2)} $`); }
    if (k === "vg") { vs.g = v; out("g", `${num(v * 100, 0)} %/an`); }
    if (k === "vpe") { vs.pe = v; out("pe", num(v, 1)); }
    if (k === "vr") { vs.r = v; out("r", `${num(v * 100, 1)} %`); }
    if (["veps", "vg", "vpe", "vr"].includes(k)) repaint("eq-val-out", eqValOut(n));
    if (k === "dr") { rd.r = v; out("dr", `${num(v * 100, 1)} %`); }
    if (k === "dg") { rd.gt = v; out("dg", `${num(v * 100, 2)} %`); }
    if (k === "dp") { rd.px = v; out("dp", `${num(v, 2)} $`); }
    if (["dr", "dg", "dp"].includes(k)) repaint("eq-rdcf-out", eqRdcfOut(n));
    if (k === "pf") { sz.pf = v; out("pf", `${num(v, 0)} $`); }
    if (k === "bud") { sz.budget = v; out("bud", `${num(v, 1)} %`); }
    if (["pf", "bud"].includes(k)) repaint("eq-size-out", eqSizeOut(c, n));
  };
  el.onchange = async (e) => {
    const t = e.target, k = t.dataset && t.dataset.eq;
    if (k === "metric" && n) { EQ.metric = +t.value; repaint("eq-peers", eqPeers(n.peers, n)); }
    if (k === "szm" && n) {
      const sz = EQ.size[n.id];
      sz.models = [...el.querySelectorAll('[data-eq="szm"]:checked')].map((x) => x.value);
      repaint("eq-size-out", eqSizeOut(c, n));
    }
    if (k === "upload" && t.files && t.files[0]) {
      const f = t.files[0];
      try {
        const r = await api(`/api/equity/upload?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f, headers: { "Content-Type": "application/pdf" } });
        toast(`Note déposée : ${r.id}`);
        location.hash = `#investissement/equity/${encodeURIComponent(r.id)}`;
      } catch (err) { toast(err.message, true); }
      t.value = "";
    }
  };
}

VIEWS.doctrine_invest = async (el) => {
  const gen = S.renderGen;
  el.innerHTML = `<div class="skeleton">Lecture de la doctrine…</div>`;
  const r = await fetch("/api/equity/doctrine");
  if (gen !== S.renderGen) return;
  if (!r.ok) { el.innerHTML = `<div class="note note-bad">Doctrine introuvable (docs/DOCTRINE_INVESTISSEMENT.md).</div>`; return; }
  const md = await r.text();
  el.innerHTML = `<div class="eq-bar"><span class="muted">docs/DOCTRINE_INVESTISSEMENT.md · doctrine d'investissement (comptes IBKR)</span>
      <div class="eq-actions"><a class="btn btn-ghost btn-sm" href="#investissement/equity">Notes publiées</a>
      <a class="btn btn-ghost btn-sm" href="/api/equity/doctrine" target="_blank" rel="noopener">Texte brut</a></div></div>
    <article class="an-doc guide-doc"><div class="an-body">${mdDoc(md)}</div></article>`;
};

VIEWS.capitalis = async (el, { refresh = false } = {}) => {
  el.innerHTML = servicesCard("capitalis") + `<div id="v-body" class="skeleton">Lecture des positions, simulations et veille…</div>`;
  paintServices();
  const q = refresh ? "?refresh=1" : "";
  const [d, pk] = await Promise.all([
    api(`/api/capitalis${q}`),
    api("/api/capitalis/picks").catch(() => ({ ok: false, domains: [], picks: [], md_files: [] })),
  ]);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "Capitalis"); return; }

  const trackers = d.tracker_portfolios || [];
  let activePortfolios = trackers.filter((p) => p.has_mandate);
  if (!activePortfolios.length) activePortfolios = trackers.filter((p) => p.entered_positions > 0);
  if (!activePortfolios.some((p) => p.name === S.capAccount) && activePortfolios.length) {
    S.capAccount = activePortfolios[0].name;
  }
  const selPf = activePortfolios.find((p) => p.name === S.capAccount) || activePortfolios[0];
  const analytics = d.analytics || {};
  const accStats = (selPf && (analytics.accounts || {})[selPf.name]) || {};
  const m = selPf && selPf.mandate;
  const cap = (m && m.cash_balance) || accStats.capital || 0;
  const gbm = accStats.gbm || {};
  const bl = accStats.bl || {};
  const mcRebal = (accStats.monte_carlo || {}).rebalance || {};
  const mc5 = mcRebal["5"] || {};

  const accTabs = activePortfolios.map((p) => {
    const pm = p.mandate;
    const pc = (pm && pm.cash_balance) || ((analytics.accounts || {})[p.name] || {}).capital;
    const label = pc ? `${p.name} · ${int(pc)} €` : p.name;
    return btn(label, { act: "cap-acc", name: p.name }, p.name === S.capAccount ? "btn btn-sm" : "btn-ghost btn-sm");
  }).join("");

  const posRows = (selPf ? selPf.positions || [] : []).map((x) => `<tr>
    <td class="mono"><b>${esc(x.ticker)}</b></td>
    <td class="r">${x.weight != null ? pct(x.weight, 2) : "—"}</td>
    <td class="r">${x.shares ? num(x.shares, 2) : "—"}</td>
    <td class="r">${x.entry_price ? num(x.entry_price, 2) : "—"}</td>
    <td class="nowrap"><span class="badge ${x.is_entered ? "pos" : ""}">${x.is_entered ? "entré" : "cible"}</span></td>
    <td class="muted">${esc(x.notes || "")}</td>
  </tr>`);

  const mcRows = ["1", "3", "5"].filter((k) => mcRebal[k]).map((k) => {
    const r = mcRebal[k];
    return `<tr>
      <td><b>${k} an${k === "1" ? "" : "s"}</b></td>
      <td class="r pos"><b>${pct(r.mediane, 1)}</b></td>
      <td class="r ${sign(r.p05)}">${pct(r.p05, 1)}</td>
      <td class="r neg">${pct(r.p01, 1)}</td>
      <td class="r pos">${pct(r.p95, 1)}</td>
      <td class="r">${pct(r.prob_perte, 1)}</td>
      <td class="r neg">${pct(r.perte_max_mediane, 1)}</td>
    </tr>`;
  });

  const domains = pk.domains || [];
  const picks = pk.picks || [];
  const mdFiles = pk.md_files || [];

  const weekList = [...mdFiles.map(wpFromMd), ...picks.map(wpFromPick)];
  const picksBody = wpWeek(weekList, domains);

  $("#v-body", el).outerHTML = `
    <div class="card-head" style="margin:-4px 0 14px">
      <div class="svc-actions">${accTabs || '<span class="muted">Aucun portefeuille sous mandat</span>'}</div>
      <div class="card-actions">${(apiDocs("capitalis") ? btn("API ↗", { act: "open", url: apiDocs("capitalis") }) : "")}</div>
    </div>
    ${kpis([
      ["Capital & Enveloppe", cap ? `${int(cap)} €` : "—", `${esc((m && m.envelope) || "CTO")} · ${int((selPf && selPf.n_positions) || 0)} lignes`],
      ["Rendement attendu (GBM / BL)", gbm.rendement != null ? pct(gbm.rendement, 1) : "—", `BL : ${bl.rendement != null ? pct(bl.rendement, 1) : "—"} · ${esc(analytics.vol_genere_le || "—")}`],
      ["Volatilité & Bêta", gbm.vol != null ? pct(gbm.vol, 1) : "—", `cible ${(m && m.target_vol != null) ? pct(m.target_vol, 0) : "—"} · β ${gbm.beta != null ? num(gbm.beta, 2) : "—"}`],
      ["Sharpe (GBM / BL)", gbm.sharpe != null ? num(gbm.sharpe, 2) : "—", `BL : ${bl.sharpe != null ? num(bl.sharpe, 2) : "—"}`],
      ["Monte Carlo 5 ans", mc5.mediane != null ? pct(mc5.mediane, 0) : "—", `prob. perte ${mc5.prob_perte != null ? pct(mc5.prob_perte, 1) : "—"} · P5 ${mc5.p05 != null ? pct(mc5.p05, 0) : "—"}`],
    ], "kpi-grid-5")}
    <div class="dk-sec"><h3>Proposition de la semaine</h3><span class="muted">${int(mdFiles.length)} fiche(s) .md · ${int(picks.length)} en base · publiée le dimanche à 10 h</span></div>
    ${picksBody}
    <div class="dk-sec"><h3>Portefeuille suivi dans Capitalis</h3><span class="muted">tracker ${esc(selPf ? selPf.name : "—")} · le plan du socle est sous <a href="#investissement/portefeuille">Portefeuille</a></span></div>
    ${card(`Allocation — ${selPf ? selPf.name : "Portefeuille"}`,
      `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px">
        ${capDonut("Secteurs GICS", accStats.secteur_gics)}
        ${capDonut("Pays", accStats.pays_classement)}
        ${capDonut("Devises (marché)", accStats.devise_marche)}
      </div>`,
      { tag: `exposures.json · au ${esc(analytics.exposures_as_of || "—")}` })}
    ${card(`Simulations de Monte Carlo — ${selPf ? selPf.name : "Portefeuille"}`,
      `<div class="grid-2" style="align-items:center">
        <div>${capMonteCarloSvg(mcRebal, cap)}</div>
        <div>${table(["Horizon", ">Médiane", ">Pire 5 %", ">Pire 1 %", ">Meilleur 5 %", ">Prob. perte", ">Creux méd."], mcRows, "Aucune simulation.")}</div>
      </div>`,
      { tag: `20 000 trajectoires GBM · maj ${esc(analytics.vol_genere_le || "—")}` })}
    ${card(`Positions actuelles — ${selPf ? selPf.name : "Portefeuille"}`,
      table(["Ticker", ">Poids cible", ">Actions", ">Prix d'entrée", "Statut", "Notes"], posRows, "Aucune position."),
      { tag: `${int((selPf && selPf.entered_positions) || 0)}/${int((selPf && selPf.n_positions) || 0)} entrées` })}
    `;
};

// ── Veille temps réel : fil d'annonces (squawk + presse du Hub), calendrier économique, alertes ──────────────
// Sources lues par bridges/live.py ; ici seulement l'affichage, les filtres et la détection des nouveautés.
const LV = {
  filter: "tout", q: "", seen: null, calImp: 0, calCcy: "", feed: null, cal: null,
  notify: (() => { try { return localStorage.getItem("horacle.lvNotify") === "1"; } catch { return false; } })(),
};
const LV_FILTERS = [["tout", "Tout"], ["alertes", "Alertes"], ["squawk", "Squawk"], ["donnees", "Chiffres publiés"], ["cot", "COT"], ["news", "Presse"]];
const LV_CCY = ["USD", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "CNY"];
const lvTime = (ts) => (ts ? new Date(ts * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "—");
const lvDayKey = (ts) => new Date(ts * 1000).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
const lvVal = (v, unit = "") => (v == null ? "—" : `${(+v).toLocaleString("fr-FR", { maximumFractionDigits: 2 })}${unit ? ` ${esc(unit)}` : ""}`);
const lvIn = (h) => {
  if (h == null) return "—";
  const a = Math.abs(h), txt = a < 1 ? `${Math.max(1, Math.round(a * 60))} min` : a < 48 ? `${Math.floor(a)} h ${String(Math.round((a % 1) * 60)).padStart(2, "0")}` : `${Math.round(a / 24)} j`;
  return h >= 0 ? `dans ${txt}` : `il y a ${txt}`;
};
const lvSurp = (s, unit = "") => (s == null ? "" : `<span class="lv-surp" title="écart au consensus">${s > 0 ? "▲" : s < 0 ? "▼" : "="} ${s > 0 ? "+" : ""}${lvVal(s, unit)}</span>`);
const lvImp = (i) => `<span class="lv-imp i${i == null ? -1 : i}" title="importance ${esc(CAL_IMP_TXT[i] || "—")}"><i></i><i></i><i></i></span>`;
const CAL_IMP_TXT = { "-1": "faible", 0: "moyenne", 1: "forte" };

function lvMatch(x) {
  if (LV.filter === "alertes" && !x.alert) return false;
  if (LV.filter === "squawk" && x.kind !== "squawk") return false;
  if (LV.filter === "donnees" && !x.data) return false;
  if (LV.filter === "news" && x.kind !== "news") return false;
  return !LV.q || (x.title || "").toLowerCase().includes(LV.q);
}
function lvItem(x, fresh = false) {
  const dt = x.data;
  const data = dt ? `<span class="lv-data">publié <b>${lvVal(dt.actual, dt.unit)}</b>${dt.forecast != null ? ` · consensus ${lvVal(dt.forecast, dt.unit)}` : ""}${dt.previous != null ? ` · précédent ${lvVal(dt.previous, dt.unit)}` : ""} ${lvSurp(dt.surprise, dt.unit)}</span>` : "";
  return `<li class="lv-it${x.alert ? " alert" : ""}${fresh ? " fresh" : ""}">
    <span class="lv-t" title="${esc(x.ts ? new Date(x.ts * 1000).toLocaleString("fr-FR") : "")}">${lvTime(x.ts)}</span>
    <div class="lv-main"><div class="lv-title">${link(x.url, esc(x.title))}</div>
      <div class="lv-meta"><span class="lv-src ${x.kind === "squawk" ? "sq" : ""}">${esc(x.source || "")}</span>${(x.tags || []).map((t) => `<span class="lv-tag">${esc(t)}</span>`).join("")}${data}</div></div></li>`;
}
function lvList(items, fresh = new Set(), limit = 200) {
  const rows = items.filter(lvMatch).slice(0, limit);
  return rows.length ? rows.map((x) => lvItem(x, fresh.has(x.id))).join("") : `<li class="empty">Rien pour ce filtre.</li>`;
}

// Calendrier : lignes groupées par jour ; un filet « maintenant » sépare le publié de l'attendu.
function calTable(events, { ccys = null, minImp = -1, from = null, to = null, compact = false } = {}) {
  const now = Date.now() / 1000;
  const evs = events.filter((e) => e.ts && (e.importance ?? -1) >= minImp && (!ccys || ccys.includes(e.ccy))
    && (from == null || e.ts >= now + from * 3600) && (to == null || e.ts <= now + to * 3600));
  if (!evs.length) return `<div class="empty">Aucune publication dans cette fenêtre.</div>`;
  let out = "", lastDay = "", nowDone = false;
  const nextHigh = evs.find((e) => e.importance === 1 && !e.released && e.ts > now - 900);
  for (const e of evs) {
    const dk = lvDayKey(e.ts);
    if (dk !== lastDay) { out += `<tr class="cal-day"><td colspan="${compact ? 4 : 7}">${esc(dk)}</td></tr>`; lastDay = dk; }
    if (!nowDone && e.ts > now) { out += `<tr class="cal-now"><td colspan="${compact ? 4 : 7}"><span>maintenant · ${lvTime(now)}</span></td></tr>`; nowDone = true; }
    const cls = [e.released ? "done" : "", e === nextHigh ? "next" : "", e.importance === 1 ? "hi" : ""].join(" ");
    const res = e.released ? `<b>${lvVal(e.actual, e.unit)}</b> ${lvSurp(e.surprise, e.unit)}` : e === nextHigh ? `<span class="cal-cd" data-ts="${e.ts}">${lvIn((e.ts - now) / 3600)}</span>` : `<span class="faint">${lvIn((e.ts - now) / 3600)}</span>`;
    out += compact
      ? `<tr class="${cls}"><td class="nowrap cal-h">${lvTime(e.ts)}</td><td class="nowrap"><b class="mono">${esc(e.ccy || e.country)}</b> ${lvImp(e.importance)}</td>
          <td>${esc(e.title)}${e.forecast != null || e.previous != null ? `<div class="meta">cons. ${lvVal(e.forecast, e.unit)} · préc. ${lvVal(e.previous, e.unit)}</div>` : ""}</td><td class="r nowrap">${res}</td></tr>`
      : `<tr class="${cls}"><td class="nowrap cal-h">${lvTime(e.ts)}</td><td class="nowrap"><b class="mono">${esc(e.ccy || e.country)}</b></td><td>${lvImp(e.importance)}</td>
          <td>${esc(e.title)} <span class="muted">${esc(e.period || "")}</span></td><td class="r nowrap">${res}</td>
          <td class="r nowrap">${lvVal(e.forecast, e.unit)}</td><td class="r nowrap muted">${lvVal(e.previous, e.unit)}</td></tr>`;
  }
  const head = compact ? "" : `<thead><tr><th>Heure</th><th>Devise</th><th>Imp.</th><th>Publication</th><th class="r">Publié</th><th class="r">Consensus</th><th class="r">Précédent</th></tr></thead>`;
  return `<div class="tbl-wrap"><table class="tbl cal-tbl${compact ? " compact" : ""}">${head}<tbody>${out}</tbody></table></div>`;
}

function lvNotify(items) {
  if (!items.length) return;
  const x = items[0];
  toast(`${items.length > 1 ? `${items.length} alertes · ` : "Alerte · "}${x.title.slice(0, 120)}`);
  if (LV.notify && "Notification" in window && Notification.permission === "granted") {
    try { new Notification(`Horacle · ${(x.tags || [])[0] || "alerte"}`, { body: x.title, tag: x.id, silent: false }); } catch { /* navigateur sans notifications */ }
  }
}
// Nouveautés depuis la dernière lecture (la première lecture ne sonne pas).
function lvDiff(items) {
  const fresh = new Set();
  if (LV.seen) for (const x of items) if (!LV.seen.has(x.id)) fresh.add(x.id);
  LV.seen = new Set(items.map((x) => x.id));
  return fresh;
}
// Hors de la vue Temps réel : sondage léger toutes les 30 s, seulement si les alertes partout sont activées.
setInterval(async () => {
  if (!LV.notify || document.hidden || /^#(macro\/news|recherche\/veille)/.test(location.hash)) return;
  try {
    const d = await apiFetch("/api/live/feed?limit=80");
    const fresh = lvDiff(d.items || []);
    lvNotify((d.items || []).filter((x) => fresh.has(x.id) && x.alert));
  } catch { /* source injoignable : rien à signaler */ }
}, 30000);

VIEWS.veille = async (el) => {
  el.innerHTML = `<div id="lv-top"></div>
    <div class="lv-grid">
      <section class="lv-col">
        <div class="lv-head"><h3>Fil d'annonces</h3><span class="muted" id="lv-src"></span>
          <div class="lv-ctrl"><div class="seg" id="lv-f">${LV_FILTERS.map(([k, l]) => `<button data-lv="${k}" class="${LV.filter === k ? "on" : ""}">${l}</button>`).join("")}</div>
            <input class="input lv-q" id="lv-q" placeholder="Filtrer (Fed, oil, JPY…)" value="${esc(LV.q)}">
            <button class="btn ${LV.notify ? "" : "btn-ghost"} btn-sm" id="lv-notify" title="toast et notification macOS à chaque alerte, quelle que soit la vue">${LV.notify ? "Alertes partout : oui" : "Alertes partout : non"}</button></div></div>
        <ul class="lv-list" id="lv-list"><li class="skeleton">Lecture du squawk et du flux du Hub…</li></ul>
      </section>
      <section class="lv-col">
        <div class="lv-head"><h3>Calendrier économique</h3><span class="muted" id="lv-cal-src"></span>
          <div class="lv-ctrl"><div class="seg" id="lv-imp">${[[-1, "Tout"], [0, "Moyen et fort"], [1, "Fort"]].map(([k, l]) => `<button data-imp="${k}" class="${LV.calImp === k ? "on" : ""}">${l}</button>`).join("")}</div>
            <select class="input" id="lv-ccy"><option value="">Toutes devises</option>${LV_CCY.map((c) => `<option ${LV.calCcy === c ? "selected" : ""}>${c}</option>`).join("")}</select></div></div>
        <div id="lv-cal" class="skeleton">Lecture du calendrier…</div>
      </section>
    </div>`;
  let freshIds = new Set();
  const paintTop = () => {
    const top = $("#lv-top", el);
    if (!top) return;
    const f = LV.feed || {}, c = LV.cal || {}, items = f.items || [], now = Date.now() / 1000;
    const last = items[0], nh = c.next_high;
    const day = items.filter((x) => x.ts && now - x.ts < 86400);
    const released = (c.events || []).filter((e) => e.released && e.ts && now - e.ts < 86400 && e.importance === 1);
    top.innerHTML = kpis([
      ["Dernière annonce", last ? lvTime(last.ts) : "—", last ? esc(ago(last.ts)) + ` · ${esc(last.source || "")}` : ""],
      ["Alertes 24 h", int(day.filter((x) => x.alert).length), `${int(day.length)} annonces lues sur 24 h`, day.some((x) => x.alert) ? "warn" : ""],
      ["Prochaine publication forte", nh ? `<span class="mono">${esc(nh.ccy)}</span> ${esc(nh.title)}` : "—", nh ? `<span class="cal-cd" data-ts="${nh.ts}">${lvIn((nh.ts - now) / 3600)}</span> · ${lvTime(nh.ts)}` : ""],
      ["Publiées 24 h (fortes)", int(released.length), released.slice(-2).map((e) => `${esc(e.ccy)} ${esc(e.title)} ${lvVal(e.actual, e.unit)}`).join(" · ")],
    ], "kpi-grid-4");
  };
  const paintFeed = () => {
    const ul = $("#lv-list", el);
    if (!ul || !LV.feed) return;
    ul.innerHTML = lvList(LV.feed.items || [], freshIds);
    const s = LV.feed.sources || {};
    $("#lv-src", el).innerHTML = `${s.squawk?.ok ? "squawk relu toutes les 20 s" : `<span class="neg">squawk : ${esc(s.squawk?.error || "injoignable")}</span>`} · ${s.hub?.ok ? (s.hub.asof ? `presse du Hub au ${esc(String(s.hub.asof).slice(11, 16))} UTC` : `presse du Hub : ${esc(s.hub.status || "collecte en cours")}`) : `<span class="warn">Hub : ${esc(s.hub?.error || "injoignable")}</span>`}`;
  };
  const paintCal = () => {
    const box = $("#lv-cal", el);
    if (!box || !LV.cal) return;
    box.classList.remove("skeleton");
    if (!LV.cal.ok) { box.innerHTML = failed(LV.cal, "Calendrier"); return; }
    box.innerHTML = calTable(LV.cal.events, { minImp: LV.calImp, ccys: LV.calCcy ? [LV.calCcy] : null });
    $("#lv-cal-src", el).textContent = `${LV.cal.source} · relu toutes les 60 s`;
    const nowRow = $(".cal-now", box);
    if (nowRow && !box.dataset.scrolled) { box.dataset.scrolled = "1"; box.scrollTop += nowRow.getBoundingClientRect().top - box.getBoundingClientRect().top - 140; }
  };
  const loadFeed = async () => {
    const d = await apiFetch("/api/live/feed?limit=200");
    const fresh = lvDiff(d.items || []);
    freshIds = fresh;
    lvNotify((d.items || []).filter((x) => fresh.has(x.id) && x.alert));
    LV.feed = d; paintFeed(); paintTop();
  };
  const loadCal = async () => { LV.cal = await apiFetch("/api/live/calendar?days_back=1&days_ahead=7"); paintCal(); paintTop(); };
  el.onclick = async (e) => {
    const f = e.target.closest("[data-lv]"), imp = e.target.closest("[data-imp]");
    if (f) { LV.filter = f.dataset.lv; $("#lv-f", el).querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === f)); paintFeed(); }
    if (imp) { LV.calImp = +imp.dataset.imp; $("#lv-imp", el).querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === imp)); paintCal(); }
    if (e.target.id === "lv-notify") {
      LV.notify = !LV.notify;
      if (LV.notify && "Notification" in window && Notification.permission === "default") { try { await Notification.requestPermission(); } catch { /* refusé */ } }
      try { localStorage.setItem("horacle.lvNotify", LV.notify ? "1" : "0"); } catch { /* stockage indisponible */ }
      e.target.textContent = LV.notify ? "Alertes partout : oui" : "Alertes partout : non";
      e.target.classList.toggle("btn-ghost", !LV.notify);
    }
  };
  $("#lv-q", el).oninput = (e) => { LV.q = e.target.value.trim().toLowerCase(); paintFeed(); };
  $("#lv-ccy", el).onchange = (e) => { LV.calCcy = e.target.value; paintCal(); };
  await Promise.all([loadFeed().catch((err) => { $("#lv-list", el).innerHTML = `<li class="note note-bad">${esc(err.message)}</li>`; }),
    loadCal().catch((err) => { const b = $("#lv-cal", el); if (b) b.innerHTML = `<div class="note note-bad">${esc(err.message)}</div>`; })]);
  S.timers.push(setInterval(() => { if (!document.hidden) loadFeed().catch(() => {}); }, 15000));
  S.timers.push(setInterval(() => { if (!document.hidden) loadCal().catch(() => {}); }, 60000));
  S.timers.push(setInterval(() => { document.querySelectorAll(".cal-cd").forEach((n) => { n.textContent = lvIn((+n.dataset.ts - Date.now() / 1000) / 3600); }); }, 20000));
};

// ── Desk : rail de droite (publications, zones, squawk), relu à part toutes les 30 s ────────────────────────
function zonesMini(z, cons) {
  if (!z || !(z.zones || []).length) return `<div class="empty">Zones monétaires non prêtes.</div>`;
  const zs = z.zones.slice().sort((a, b) => (a.rang ?? 99) - (b.rang ?? 99));
  const max = Math.max(1, ...zs.map((x) => Math.abs(x.expected_return_21j || 0)));
  const consBy = Object.fromEntries(((cons || {}).zones || []).map((c) => [c.zone, c]));
  return `<div class="zm">${zs.map((x) => {
    const er = x.expected_return_21j || 0, w = (Math.abs(er) / max) * 50;
    const c = consBy[x.zone], s = c ? (c.dirs || []).reduce((a, b) => a + (b || 0), 0) : null;
    return `<div class="zm-row" title="${esc(x.name || "")} · santé ${esc(x.health_status || "—")}${c ? ` · consensus ${pct(c.agreement, 0)}` : ""}">
      <span class="zm-rk">${int(x.rang)}</span><b class="mono">${esc(x.zone)}</b>
      <span class="zm-bias ${BIAS_CLS(x.bias)}">${esc(x.bias || "—")}</span>
      <span class="zm-bar"><i class="${er >= 0 ? "pos" : "neg"}" style="${er >= 0 ? "left:50%" : "right:50%"};width:${w.toFixed(1)}%"></i></span>
      <span class="zm-er ${sign(er)}">${signed(er, 0)}</span>
      <span class="zm-cons ${s > 0 ? "pos" : s < 0 ? "neg" : "faint"}">${s == null ? "" : s > 0 ? "▲" : s < 0 ? "▼" : "·"}</span></div>`;
  }).join("")}</div>
  <div class="muted zm-foot">rendement attendu 21 j (pb) · ▲▼ consensus des modèles · au ${esc(z.as_of || "—")} · <a href="#macro/modeles">modèles détaillés</a></div>`;
}
function deskRailHtml() {
  return `<aside class="dk-rail">
    <section class="card dk-rail-card"><div class="card-head"><div class="card-title">Publications</div><div class="card-actions"><a class="card-tag" href="#macro/news">calendrier complet</a></div></div><div id="dk-cal">${S.dkRail?.cal || `<div class="skeleton">Lecture…</div>`}</div></section>
    <section class="card dk-rail-card"><div class="card-head"><div class="card-title">Zones monétaires</div></div><div id="dk-zones">${S.dkRail?.zones || `<div class="skeleton">Lecture du Hub…</div>`}</div></section>
    <section class="card dk-rail-card"><div class="card-head"><div class="card-title">Alertes squawk</div><div class="card-actions"><a class="card-tag" href="#macro/news">fil complet</a></div></div><ul class="lv-list compact" id="dk-sq">${S.dkRail?.sq || `<li class="skeleton">Lecture…</li>`}</ul></section>
  </aside>`;
}
async function deskRailFill(el, d) {
  S.dkRail = S.dkRail || {};
  const ccys = (d && d.focus && d.focus.length) ? d.focus : null;
  const put = (id, k, html) => { S.dkRail[k] = html; const n = $(`#${id}`, el); if (n) n.innerHTML = html; };
  await Promise.all([
    apiFetch("/api/live/calendar?days_back=0&days_ahead=3").then((c) => put("dk-cal", "cal", c.ok
      ? calTable(c.events, { ccys, minImp: 0, from: -6, to: 48, compact: true }) + (ccys ? `<div class="muted zm-foot">devises du desk : ${esc(ccys.join(" · "))}</div>` : "")
      : `${failed(c, "Calendrier")}${agendaList(d.agenda || [])}`)).catch(() => put("dk-cal", "cal", agendaList(d.agenda || []))),
    api("/api/hub").then((h) => put("dk-zones", "zones", zonesMini(h.zones, d.consensus))).catch((e) => put("dk-zones", "zones", `<div class="note note-bad">${esc(e.message)}</div>`)),
    apiFetch("/api/live/feed?limit=150").then((f) => {
      const al = (f.items || []).filter((x) => x.alert || x.data).slice(0, 8);
      put("dk-sq", "sq", al.length ? al.map((x) => lvItem(x)).join("") : `<li class="empty">Aucune alerte récente.</li>`);
    }).catch((e) => put("dk-sq", "sq", `<li class="note note-bad">${esc(e.message)}</li>`)),
  ]);
}

// ── Investissement › Portefeuille : plan du socle Capitalis face au détenu ─────────────────────────────────
const PF = { acc: "tous" };
const eur = (v, d = 0) => (v == null ? "—" : `${num(v, d)} €`);
const PF_STATUS = { "en place": "pos", partiel: "warn", "à acheter": "", suspendu: "neg" };
const PF_LEVEL = { ACTION: "ink", ALERTE: "warn", INFO: "" };
function pfAggregate(accs) {
  const lines = new Map(), pockets = new Map();
  for (const a of accs) {
    for (const l of a.lines) {
      const k = `${l.block}|${l.role}|${l.symbol}`;
      const x = lines.get(k) || { ...l, target_eur: 0, held_eur: 0, gap_eur: 0, statuses: new Set() };
      x.target_eur += l.target_eur; x.held_eur += l.held_eur; x.gap_eur += l.gap_eur; x.statuses.add(l.status);
      lines.set(k, x);
    }
    for (const p of a.pockets) {
      const x = pockets.get(p.pocket) || { ...p, target_eur: 0, held_eur: 0, gap_eur: 0, n_done: 0 };
      x.target_eur += p.target_eur; x.held_eur += p.held_eur; x.gap_eur += p.gap_eur; x.n_done += p.n_done;
      pockets.set(p.pocket, x);
    }
  }
  const cap = accs.reduce((s, a) => s + a.capital_eur, 0);
  const ls = [...lines.values()].map((l) => ({ ...l, progress: l.target_eur ? l.held_eur / l.target_eur : null,
    status: l.statuses.size === 1 ? [...l.statuses][0] : l.statuses.has("en place") || l.statuses.has("partiel") ? "partiel" : [...l.statuses][0] }));
  const ps = [...pockets.values()].map((p) => ({ ...p, progress: p.target_eur ? p.held_eur / p.target_eur : null, weight: cap ? p.target_eur / cap : null }));
  return { name: "tous", capital_eur: cap, target_eur: ls.reduce((s, l) => s + l.target_eur, 0), held_eur: ls.reduce((s, l) => s + Math.min(l.held_eur, l.target_eur * 1.5), 0),
    extra_eur: accs.reduce((s, a) => s + a.extra_eur, 0), lines: ls, pockets: ps, extra: accs.flatMap((a) => a.extra.map((x) => ({ ...x, account: a.name }))),
    holdings_asof: accs.map((a) => a.holdings_asof).filter(Boolean).sort().pop() || null };
}
function pfPocketBar(p, cap) {
  const share = cap ? p.target_eur / cap : 0, prog = Math.max(0, Math.min(1, p.progress || 0));
  return `<div class="pf-pk">
    <div class="pf-pk-name"><b>${esc(p.label)}</b><span>${esc((p.roles || []).join(" · "))}</span></div>
    <div class="pf-pk-w">${pct(share, 0)}<i>du capital</i></div>
    <div class="pf-pk-track" title="${pct(prog, 0)} détenu"><i style="width:${(prog * 100).toFixed(1)}%"></i><span>${pct(prog, 0)}</span></div>
    <div class="pf-pk-num"><b>${eur(p.held_eur)}</b> / ${eur(p.target_eur)}<i>${int(p.n_done)}/${int(p.n)} lignes en place</i></div>
    <div class="pf-pk-gap ${p.gap_eur > 1 ? "" : "pos"}">${p.gap_eur > 1 ? `reste ${eur(p.gap_eur)}` : "complète"}</div>
    ${PF.acc !== "tous" && p.gap_eur > 1 ? `<div>${btn("Déclarer achetée", { act: "pf-pocket", pocket: p.pocket }, "btn-ghost btn-xs")}</div>` : "<div></div>"}
  </div>`;
}
function pfActions(d, a) {
  const out = [];
  if (d.plan.stale) out.push(["ACTION", "Plan du mois", `Le dernier plan date du ${esc(d.plan.date)} (clôtures de ${esc(d.plan.month)}). Le plan du mois en cours, sur les clôtures de fin de mois, n'est pas encore produit par Capitalis : à lancer avant tout achat (quadrant et cibles peuvent changer).`]);
  for (const p of a.pockets) {
    if (p.gap_eur <= 1) continue;
    const todo = a.lines.filter((l) => l.pocket === p.pocket && l.gap_eur > 1);
    const susp = todo.filter((l) => l.status === "suspendu");
    const buy = todo.filter((l) => l.status !== "suspendu");
    if (buy.length) out.push(["ACTION", p.label, `${buy.length > 4 ? `${int(buy.length)} lignes` : buy.map((l) => `<b class="mono">${esc(l.symbol)}</b> ${eur(l.gap_eur)}`).join(" · ")} : ${eur(buy.reduce((s, l) => s + l.gap_eur, 0))} à placer selon le plan${p.pocket === "satellites" ? `, en tranches (${esc((d.plan.tranche_dates || []).join(", "))})` : ""}.`]);
    if (susp.length) out.push(["ALERTE", p.label, `${susp.map((l) => `<b class="mono">${esc(l.symbol)}</b>`).join(" · ")} : tranches suspendues par la veille (${eur(susp.reduce((s, l) => s + l.gap_eur, 0))} en attente).`]);
  }
  if (a.extra.length) out.push(["INFO", "Hors plan", `${a.extra.map((x) => `<b class="mono">${esc(x.symbol)}</b> ${eur(x.held_eur)}`).join(" · ")} : détenu sans cible dans le plan du mois.`]);
  for (const it of (d.veille || {}).items || []) out.push([it.level, `Veille · ${esc(it.subject)}`, `${esc(it.text)}${it.rule ? ` <span class="muted">${esc(it.rule)}</span>` : ""}`]);
  return out;
}
VIEWS.portefeuille = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Lecture du plan Capitalis et du détenu…</div>`;
  const d = await apiFetch(`/api/portfolio${refresh ? "?refresh=1" : ""}`).catch((e) => ({ ok: false, error: e.message }));
  if (!d.ok) { $("#v-body", el).outerHTML = `<div id="v-body">${failed(d, "Portefeuille")}</div>`; return; }
  const accs = d.accounts;
  if (PF.acc !== "tous" && !accs.some((a) => a.name === PF.acc)) PF.acc = "tous";
  const a = PF.acc === "tous" ? pfAggregate(accs) : accs.find((x) => x.name === PF.acc);
  S.pf = { d, a };
  const p = d.plan, held = a.held_eur, tgt = a.target_eur, cap = a.capital_eur;
  const noHold = accs.every((x) => !x.holdings_asof);
  const acts = pfActions(d, a);
  const pockOrder = ["croissance", "antifragile", "cash", "satellites"];
  const byPocket = pockOrder.map((k) => [k, a.lines.filter((l) => l.pocket === k)]).filter(([, ls]) => ls.length);
  const lineRow = (l) => `<tr>
    <td class="nowrap"><b class="mono">${esc(l.symbol)}</b></td><td class="muted">${esc(l.role_label)}</td>
    <td class="r">${eur(l.target_eur)}</td><td class="r">${l.held_eur ? eur(l.held_eur) : '<span class="faint">0 €</span>'}</td>
    <td class="pf-prog"><span class="pf-mini"><i style="width:${Math.min(100, (l.progress || 0) * 100).toFixed(0)}%"></i></span></td>
    <td class="r">${l.gap_eur > 1 ? eur(l.gap_eur) : '<span class="faint">—</span>'}</td>
    <td><span class="badge ${PF_STATUS[l.status] || ""}">${esc(l.status)}</span></td>
    <td class="r nowrap muted">${l.price != null ? `${num(l.price, 2)} ${esc(l.currency || "")}` : "—"}${l.max_price ? `<div class="meta">prix max ${num(l.max_price, 0)}</div>` : ""}</td>
    <td class="muted">${esc(l.source || "")}</td>
    <td class="nowrap r">${PF.acc !== "tous" ? btn("Déclarer", { act: "pf-line", symbol: l.symbol, target: l.target_eur }, "btn-ghost btn-xs") : ""}</td></tr>`;
  const srcs = [...new Set(accs.map((x) => x.holdings_source).filter(Boolean))];
  const asofs = accs.map((x) => x.holdings_asof).filter(Boolean).sort();
  setPageStatus([
    { key: "pf-plan", label: "Plan Capitalis", value: `du ${esc(p.date || "—")}${p.stale ? " · plan du mois absent" : ""}`, tone: p.stale ? "warn" : "",
      detail: p.stale ? `Le plan mensuel suivant n'est pas encore produit dans Capitalis. Les cibles ci-dessous sont celles du ${esc(p.date)} (clôtures ${esc(p.month)}). <a href="#investissement/capitalis">Capitalis</a>` : "" },
    { key: "pf-hold", label: "Détenu", tone: noHold ? "warn" : "pos",
      value: noHold ? "non relevé" : `${esc(srcs.join(", "))} · ${esc(asofs[asofs.length - 1] || "")}`,
      detail: noHold ? `Aucun détenu enregistré. Déclarer une poche achetée (bouton par poche, compte choisi), ou faire relever le compte par un agent : connecteur IBKR de Claude puis outil MCP <span class="mono">portfolio_holdings_save</span>.` : "" },
  ].map((x) => (x.detail === "" ? { ...x, detail: null } : x)));
  $("#v-body", el).outerHTML = `<div id="v-body">
    <div class="pf-plan">
      <div><span>Quadrant</span><b>${esc(p.quadrant_label || "—")}</b><i>plan du ${esc(p.date || "—")} · clôtures ${esc(p.month || "—")}</i></div>
      <div><span>Antifragile</span><b>${esc(p.antifragile === "gold" ? "Or" : p.antifragile === "bonds" ? "Obligations" : p.antifragile || "—")}</b><i>règle R4</i></div>
      <div><span>Poche satellite active</span><b>${esc(ROLE_TXT[p.pocket] || p.pocket || "—")}</b><i>selon le quadrant (R6)</i></div>
      <div><span>Tranches satellites</span><b>${int((p.tranche_dates || []).length)}</b><i>${esc((p.tranche_dates || []).map((x) => x.slice(5)).join(" · "))}</i></div>
      <div><span>Veille</span><b>${esc((d.veille || {}).date || "—")}</b><i>${int(((d.veille || {}).items || []).length)} constats</i></div>
    </div>
    <div class="pf-bar"><div class="seg">${[["tous", `Tous · ${num(accs.reduce((s, x) => s + x.capital_eur, 0), 0)} €`], ...accs.map((x) => [x.name, `${x.name} · ${num(x.capital_eur, 0)} €`])].map(([k, l]) => `<button data-act="pf-acc" data-acc="${esc(k)}" class="${PF.acc === k ? "on" : ""}">${esc(l)}</button>`).join("")}</div>
      <span class="muted">détenu ${a.holdings_asof ? `au ${esc(a.holdings_asof)}` : "non relevé"}</span></div>
    ${kpis([["Capital", eur(cap), PF.acc === "tous" ? `${int(accs.length)} comptes` : esc(PF.acc)],
      ["Cible investie", eur(tgt), `${pct(cap ? tgt / cap : null, 0)} du capital · le reste en tampon cash`],
      ["Détenu dans le plan", eur(held), `${pct(tgt ? held / tgt : null, 0)} de la cible${a.extra_eur ? ` · ${eur(a.extra_eur)} hors plan` : ""}`, held ? "pos" : ""],
      ["Reste à placer", eur(Math.max(0, tgt - held)), `${int(a.lines.filter((l) => l.gap_eur > 1).length)} lignes ouvertes`, tgt - held > 1 ? "warn" : ""]], "kpi-grid-4")}
    <div class="pf-grid">
      <section class="card"><div class="card-head"><div class="card-title">Poches du plan</div><div class="card-actions"><span class="card-tag">cible et détenu par poche</span></div></div>
        <div class="pf-alloc">${a.pockets.map((x) => `<i class="pf-a-${esc(x.pocket)}" style="width:${(cap ? (x.target_eur / cap) * 100 : 0).toFixed(1)}%" title="${esc(x.label)} ${pct(cap ? x.target_eur / cap : 0, 0)}"><b style="width:${Math.min(100, (x.progress || 0) * 100).toFixed(0)}%"></b></i>`).join("")}<i class="pf-a-rest" style="width:${(cap ? Math.max(0, 1 - tgt / cap) * 100 : 0).toFixed(1)}%" title="tampon cash"></i></div>
        <div class="pf-legend">${a.pockets.map((x) => `<span><i class="pf-a-${esc(x.pocket)}"></i>${esc(x.label)} ${pct(cap ? x.target_eur / cap : 0, 0)}</span>`).join("")}<span><i class="pf-a-rest"></i>tampon ${pct(cap ? Math.max(0, 1 - tgt / cap) : 0, 0)}</span><span><i class="pf-a-held"></i>détenu</span></div>
        <div class="pf-pks">${a.pockets.map((x) => pfPocketBar(x, cap)).join("")}</div></section>
      <section class="card"><div class="card-head"><div class="card-title">Ce qu'il reste à faire</div><div class="card-actions"><span class="card-tag">plan et veille Capitalis</span></div></div>
        <ul class="pf-acts">${acts.map(([lv, subj, txt]) => `<li class="pf-act ${esc(lv.toLowerCase())}"><span class="badge ${PF_LEVEL[lv] || ""}">${esc(lv.toLowerCase())}</span><div><b>${subj}</b><p>${txt}</p></div></li>`).join("") || `<li class="empty">Rien d'ouvert.</li>`}</ul></section>
    </div>
    <div class="tp-folds">${byPocket.map(([k, ls]) => `<details class="tp-fold" ${k === "croissance" ? "" : "open"}><summary><b>${esc(POCKET_TXT[k] || k)}</b><span class="muted">${int(ls.length)} lignes · cible ${eur(ls.reduce((s, l) => s + l.target_eur, 0))} · détenu ${eur(ls.reduce((s, l) => s + l.held_eur, 0))}</span></summary>
      <div class="tp-fold-body">${table(["Titre", "Rôle", ">Cible", ">Détenu", "Avancement", ">Reste", "Statut", ">Cours du plan", "Source", ""], ls.map(lineRow))}</div></details>`).join("")}</div>
    <div class="muted dk-plan">Cibles reprises du socle par régimes de Capitalis (<span class="mono">${esc(p.dir || "")}</span>), outil de décision : aucun ordre n'est envoyé d'ici. Ce tableau applique le plan, il ne constitue pas un conseil en investissement.</div>
  </div>`;
};
const ROLE_TXT = { defense: "Défense", qualite_croissance: "Qualité-croissance", actifs_reels: "Actifs réels", defensif: "Défensif" };
const POCKET_TXT = { croissance: "Croissance (monde et énergie)", antifragile: "Antifragile", cash: "Cash monétaire", satellites: "Satellites" };

// ── Capitalis › proposition hebdomadaire : fiche visuelle (fichiers .md et propositions en base) ────────────
const WP_CONV = { faible: 1, moyenne: 2, moyen: 2, forte: 3, fort: 3 };
// « Moyenne / Forte » : niveau le plus haut cité
const wpLvl = (c) => Math.max(0, ...String(c || "").toLowerCase().split(/[^a-zà-ÿ]+/).map((w) => WP_CONV[w] || 0));
function wpFromMd(f) {
  const md = String(f.content || "").replace(/\r\n/g, "\n");
  const title = (md.match(/^#\s+(.*)$/m) || [, ""])[1];
  const t = title.replace(/^\[TEST\]\s*/i, "").match(/^([A-Z0-9.\-]+)\s+[—–-]\s+(.*?)(?:\s*\(([^)]*)\))?$/) || [];
  const meta = (md.match(/^>\s*(.*)$/m) || [, ""])[1];
  const pick = (rx) => ((meta.match(rx) || [])[1] || "").replace(/[*`]/g, "").trim();
  const secs = {};
  let cur = null;
  for (const raw of md.split("\n")) {
    const h = raw.match(/^##\s+(.*)$/);
    if (h) { cur = h[1].trim(); secs[cur] = []; continue; }
    if (cur) secs[cur].push(raw);
  }
  const find = (rx) => Object.entries(secs).find(([k]) => rx.test(k))?.[1] || [];
  const bullets = (ls) => ls.filter((l) => /^\s*[-*]\s+/.test(l)).map((l) => l.replace(/^\s*[-*]\s+/, ""));
  const these = bullets(find(/justif|thèse|these/i));
  const tag = (rx) => these.filter((b) => rx.test(b)).map((b) => b.replace(rx, "").replace(/^\s*:\s*/, ""));
  const catRx = /^\*\*Catalyseurs?\*\*\s*/i, riskRx = /^\*\*Risques?\*\*\s*/i;
  const kv = find(/données|chiffres|clés/i).filter((l) => l.trim().startsWith("|")).map((l) => l.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()))
    .filter((r) => !r.every((c) => /^:?-{2,}:?$/.test(c))).slice(1).map(([k, v, n]) => ({ k, v, n }));
  const links = [...find(/source/i).join("\n").matchAll(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g)].map((m) => ({ title: m[1], url: m[2] }));
  return { ticker: t[1] || f.filename, company: t[2] || "", domain: pick(/Domaine\s*:\s*([^·]+)/i) || t[3] || "", week: pick(/Semaine\s*([^·]+)/i),
    conviction: pick(/Conviction\s*:\s*([^·]+)/i), horizon: pick(/Horizon\s*:\s*([^·]+)/i), test: /\[TEST\]/i.test(title) || f.is_test,
    kv, macro: bullets(find(/macro/i)), these: these.filter((b) => !catRx.test(b) && !riskRx.test(b)), cat: tag(catRx), risk: tag(riskRx),
    sources: links, file: f.filename, mtime: f.mtime };
}
function wpFromPick(p) {
  const split = (s) => String(s || "").split(/\n|;\s+(?=[A-ZÀ-Ý])/).map((x) => x.replace(/^\s*[-•]\s*/, "").trim()).filter(Boolean);
  return { ticker: p.ticker, company: p.company, domain: p.domain, week: p.week, conviction: p.conviction || "", horizon: p.horizon || "",
    kv: Object.entries(p.financials || {}).filter(([, v]) => v != null && v !== "").map(([k, v]) => ({ k: PICK_FIN_LABEL[k] || k, v: String(v) })),
    macro: split(p.macro_context), these: split(p.thesis), cat: split(p.catalysts), risk: split(p.risks), sources: p.sources || [], pick: p };
}
function wpCard(w) {
  const lv = wpLvl(w.conviction);
  const sec = (cls, title, items) => items.length ? `<section class="wp-sec ${cls}"><h5>${title}</h5><ul>${items.map((b) => `<li>${capMdInline(b)}</li>`).join("")}</ul></section>` : "";
  const p = w.pick;
  return `<article class="wp">
    <header class="wp-head">
      <span class="wp-tk">${esc(w.ticker)}</span>
      <div class="wp-id"><b>${esc(w.company)}</b><span>${esc([w.domain, w.horizon && `horizon ${w.horizon}`].filter(Boolean).join(" · "))}</span></div>
      ${w.test ? '<span class="badge warn">fiche de test</span>' : ""}
      <div class="wp-conv c${lv}"><span>conviction</span><span class="wp-meter"><i></i><i></i><i></i></span><b>${esc(w.conviction || "—")}</b></div>
    </header>
    ${w.kv.length ? `<div class="wp-kv">${w.kv.map((x) => `<div><span>${esc(x.k)}</span><b>${capMdInline(x.v)}</b>${x.n ? `<i>${capMdInline(x.n)}</i>` : ""}</div>`).join("")}</div>` : ""}
    <div class="wp-cols">${sec("macro", "Contexte macro", w.macro)}${sec("these", "Thèse", w.these)}${sec("cat", "Catalyseurs", w.cat)}${sec("risk", "Risques", w.risk)}</div>
    <footer class="wp-foot">${w.sources.length ? `<span class="muted">Sources</span>${w.sources.map((s) => link(s.url, esc(s.title || s.url))).join("")}` : '<span class="faint">aucune source</span>'}
      ${p ? `<span class="wp-st">${Object.entries(PICK_STATUS_LABEL).map(([st, lab]) => btn(lab, { act: "pick-status", id: p.id, status: st }, p.status === st ? "btn btn-xs" : "btn-ghost btn-xs")).join("")}</span>` : w.file ? `<span class="wp-st muted mono">${esc(w.file)}</span>` : ""}</footer>
  </article>`;
}
function wpWeek(list, domains) {
  if (!list.length) return `<div class="empty">Aucune proposition pour le moment. Le cron hebdomadaire (dimanche 10 h) publiera ici 2 à 3 entreprises avec appui macro, chiffres et liens.</div>`;
  const weeks = [...new Set(list.map((w) => w.week).filter(Boolean))].sort().reverse();
  const cover = Object.fromEntries(domains.map((d) => [d, list.filter((w) => (w.domain || "").toLowerCase() === d.toLowerCase())]));
  return `<div class="wp-sum">
      <div class="wp-sum-head"><b>${esc(weeks[0] || "semaine en cours")}</b><span class="muted">${int(list.length)} proposition${list.length > 1 ? "s" : ""} · ${int(Object.values(cover).filter((x) => x.length).length)}/${int(domains.length)} domaines couverts</span></div>
      <div class="wp-dom">${domains.map((d) => `<div class="${cover[d].length ? "on" : ""}"><span>${esc(d)}</span><b>${cover[d].map((w) => esc(w.ticker)).join(" · ") || "—"}</b></div>`).join("")}</div>
      <table class="tbl wp-tbl"><tbody>${list.map((w) => `<tr><td><b class="mono">${esc(w.ticker)}</b></td><td>${esc(w.company)}</td><td class="muted">${esc(w.domain)}</td>
        <td><span class="wp-conv c${wpLvl(w.conviction)}"><span class="wp-meter"><i></i><i></i><i></i></span></span> ${esc(w.conviction || "—")}</td><td class="muted">${esc(w.horizon || "")}</td>
        <td>${w.pick ? `<span class="badge ${w.pick.status === "bought" ? "pos" : w.pick.status === "passed" ? "" : "ink"}">${esc(PICK_STATUS_LABEL[w.pick.status] || w.pick.status || "")}</span>` : w.test ? '<span class="badge warn">test</span>' : ""}</td></tr>`).join("")}</tbody></table>
    </div>
    <div class="wp-grid">${list.map(wpCard).join("")}</div>`;
}

// ── VPS : pont SSH sécurisé, backtests MT5, tâches déléguées, résultats ──────
const VPS_STATE_LABEL = { unconfigured: "non configuré", disabled: "prêt (hors ligne)", ready: "prêt SSH" };
const VPS_STATE_CLS = { unconfigured: "", disabled: "warn", ready: "pos" };
const VPS_JOB_CLS = { prepared: "", queued: "warn", running: "warn", completed: "pos", failed: "neg", cancelled: "" };
const VPS_JOB_LABEL = { prepared: "préparé (dry-run)", queued: "en file", running: "en cours", completed: "terminé", failed: "échec", cancelled: "annulé" };
const VPS_TUN_CLS = { stopped: "", running: "pos", error: "neg" };

function vpsHeaderKpis(d) {
  const st = d.status || {};
  const stats = d.stats || {};
  const state = st.connection_state || "unconfigured";
  return kpis([
    ["État du pont", `<span class="badge ${VPS_STATE_CLS[state] || ""}">${esc(VPS_STATE_LABEL[state] || state)}</span>`, esc(st.os_type || "windows")],
    ["Cible SSH", `<span class="mono">${esc(st.target_display || "non configuré")}</span>`, st.identity_exists ? "clé présente" : "clé non vérifiée"],
    ["Tunnels SSH", int(stats.tunnels_running || 0), `${int((d.tunnels || []).length)} configuré(s)`],
    ["Jobs VPS", int(stats.total || 0), `${int(stats.completed || 0)} terminé(s) · ${int(stats.prepared || 0)} préparé(s)`],
  ], "kpi-grid-4");
}

VIEWS.vps_bridge = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Lecture de la configuration SSH locale…</div>`;
  const [d, tgRes, posRes, nodesRes] = await Promise.all([
    api(`/api/vps${refresh ? "?refresh=1" : ""}`),
    api("/api/vps/telegram").catch(() => ({ telegram: {} })),
    api(`/api/vps/positions${refresh ? "?refresh=true" : ""}`).catch(() => ({ accounts: [], totals: {} })),
    api("/api/vps/nodes").catch(() => ({ nodes: [], ovh_setup_command: "" })),
  ]);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "VPS"); return; }
  const cfg = d.config || {};
  const tg = tgRes.telegram || {};
  const accounts = posRes.accounts || [];
  const totals = posRes.totals || {};
  const nodes = nodesRes.nodes || [];
  const ovhNode = nodes.find((n) => n.id === "ovh") || { id: "ovh", label: "OVHCloud VPS (FTMO Réel)", host: "100.115.89.1", port: 22, user: "Administrator", identity_file: "~/.ssh/honor_horacle", poll_seconds: 300, expected_accounts: 2, account_labels: ["OVH · FTMO Réel #1 (100k)", "OVH · FTMO Réel #2 (100k)"], enabled: true };
  const ovhSetupCmd = nodesRes.ovh_setup_command || "";
  const st = d.status || {};
  const env = d.ssh_env || {};
  const tunnels = d.tunnels || [];

  const aliasPills = (env.aliases || []).length
    ? `<div class="vps-pills">${env.aliases.map((a) => `<button type="button" class="vps-pill" data-act="vps-pick-alias" data-val="${esc(a)}">${esc(a)}</button>`).join("")}</div>`
    : `<div class="muted" style="font-size:11px;margin-top:4px">Aucun alias détecté dans ~/.ssh/config</div>`;
  const keyPills = (env.keys || []).length
    ? `<div class="vps-pills">${env.keys.map((k) => `<button type="button" class="vps-pill" data-act="vps-pick-key" data-val="${esc(k.path)}">${esc(k.name)}${k.has_pub ? " (.pub)" : ""}</button>`).join("")}</div>`
    : `<div class="muted" style="font-size:11px;margin-top:4px">Aucune clé détectée dans ~/.ssh/</div>`;

  const bannerNote = st.connection_state === "ready"
    ? `<div class="note note-info">Pont SSH activé et prêt pour <b>${esc(st.target_display)}</b>. Les appels ne sont lancés que sur action explicite.</div>`
    : `<div class="note note-warn"><b>Aucune connexion active :</b> configuration prête pour le branchement SSH (${esc((st.warnings || []).join(" · ") || "mode hors ligne")}). Tous les dry-runs, générations .ini et imports JSON/CSV fonctionnent déjà localement.</div>`;

  const cfgForm = `<form id="vps-cfg-form">
    <div class="vps-form-grid">
      <label class="vps-field"><span>Nom du serveur</span><input class="input" name="label" value="${esc(cfg.label)}"></label>
      <label class="vps-field"><span>OS du VPS</span>
        <select class="input" name="os_type">
          <option value="windows" ${cfg.os_type === "windows" ? "selected" : ""}>Windows Server (MT5 natif)</option>
          <option value="linux" ${cfg.os_type === "linux" ? "selected" : ""}>Linux (Wine / Python)</option>
        </select>
      </label>
      <label class="vps-field"><span>Alias ~/.ssh/config (optionnel)</span>
        <input class="input mono" id="vps-in-alias" name="ssh_alias" placeholder="ex: vps-nord" value="${esc(cfg.ssh_alias)}">
        ${aliasPills}
      </label>
      <label class="vps-field"><span>Clé privée SSH</span>
        <input class="input mono" id="vps-in-key" name="identity_file" placeholder="~/.ssh/id_ed25519_vps" value="${esc(cfg.identity_file)}">
        ${keyPills}
      </label>
      <label class="vps-field"><span>Hôte / IP (si pas d'alias)</span><input class="input mono" name="host" placeholder="ex: 203.0.113.10" value="${esc(cfg.host)}"></label>
      <label class="vps-field"><span>Utilisateur SSH</span><input class="input mono" name="user" placeholder="Administrator" value="${esc(cfg.user)}"></label>
      <label class="vps-field"><span>Port SSH</span><input class="input mono" type="number" name="port" min="1" max="65535" value="${esc(cfg.port ?? 22)}"></label>
      <label class="vps-field"><span>Vérification clé d'hôte</span>
        <select class="input" name="strict_host_key">
          <option value="yes" ${cfg.strict_host_key === "yes" ? "selected" : ""}>StrictHostKeyChecking=yes (recommandé)</option>
          <option value="accept-new" ${cfg.strict_host_key === "accept-new" ? "selected" : ""}>accept-new (premier branchement)</option>
        </select>
      </label>
      <label class="vps-field"><span>Timeout connexion (s)</span><input class="input mono" type="number" name="connect_timeout" min="2" max="60" value="${esc(cfg.connect_timeout ?? 10)}"></label>
      <label class="vps-field"><span>Timeout job distant (s)</span><input class="input mono" type="number" name="command_timeout" min="30" max="14400" value="${esc(cfg.command_timeout ?? 900)}"></label>
      <label class="vps-field full"><span>Chemin terminal64.exe (MT5)</span><input class="input mono" name="mt5_terminal_path" value="${esc(cfg.mt5_terminal_path)}"></label>
      <label class="vps-field full"><span>Chemin metaeditor64.exe</span><input class="input mono" name="mt5_metaeditor_path" value="${esc(cfg.mt5_metaeditor_path)}"></label>
      <label class="vps-field full"><span>Dossier Common\\Files MT5</span><input class="input mono" name="mt5_data_dir" value="${esc(cfg.mt5_data_dir)}"></label>
      <label class="vps-field"><span>Workspace distant VPS</span><input class="input mono" name="remote_work_dir" value="${esc(cfg.remote_work_dir)}"></label>
      <label class="vps-field"><span>Python distant</span><input class="input mono" name="remote_python" value="${esc(cfg.remote_python)}"></label>
      <label class="vps-field full"><span>Notes</span><input class="input" name="notes" placeholder="Ex: VPS Nord MT5 · 8 vCPU · 16 Go RAM" value="${esc(cfg.notes)}"></label>
    </div>
    <label class="vps-cb"><input type="checkbox" name="enabled" ${cfg.enabled ? "checked" : ""}> <span>Activer les appels SSH vers le VPS (décoché = préparation locale uniquement)</span></label>
    <div class="vps-actions">
      <button class="btn" type="submit">Enregistrer la configuration</button>
      ${btn("Tester SSH", { act: "vps-test" }, "btn-ghost")}
      ${btn("Sonde santé VPS", { act: "vps-health" }, "btn-ghost")}
      ${btn("Initialiser workspace & MT5", { act: "vps-bootstrap" }, "btn-ghost")}
      ${btn("Processus MT5 / Python", { act: "vps-processes" }, "btn-ghost")}
    </div>
  </form>`;

  const healthBox = S.vpsHealth
    ? card("Dernière sonde VPS", S.vpsHealth.ok
        ? `<pre class="vps-pre">${esc(JSON.stringify(S.vpsHealth.metrics, null, 2))}</pre><div class="muted" style="margin-top:6px;font-size:11.5px">Sondé ${esc(ago(S.vpsHealth.checked_at))}</div>`
        : `<div class="note note-bad">${esc(S.vpsHealth.error || "échec sonde")}</div>`, { tag: "diagnostic" })
    : "";

  const procBox = S.vpsProcs
    ? card("Processus distants (MT5 / Python / Syncthing)", S.vpsProcs.ok
        ? table(["PID", "Processus", ">RAM", ">CPU (s)", "Fenêtre"],
            (S.vpsProcs.processes || []).map((p) => `<tr><td class="mono">${int(p.pid)}</td><td class="mono"><b>${esc(p.name)}</b></td><td class="r">${num(p.mem_mb, 1)} Mo</td><td class="r">${num(p.cpu_s, 1)}</td><td class="muted">${esc(p.title || "—")}</td></tr>`),
            "Aucun processus MT5, Python ou Syncthing détecté.")
        : `<div class="note note-bad">${esc(S.vpsProcs.error || "échec lecture processus")}</div>`, { tag: "ssh" })
    : "";

  const tunRows = tunnels.map((t) => `<tr>
    <td><b>${esc(t.name)}</b>${t.note ? `<div class="muted" style="font-size:11px">${esc(t.note)}</div>` : ""}</td>
    <td class="mono">127.0.0.1:${int(t.local_port)} → ${esc(t.remote_host)}:${int(t.remote_port)}</td>
    <td><span class="badge ${VPS_TUN_CLS[t.status] || ""}">${esc(t.status)}</span></td>
    <td class="mono">${t.pid ? int(t.pid) : "—"}</td>
    <td class="r nowrap">
      ${t.status === "running"
        ? btn("Arrêter", { act: "vps-tunnel-stop", id: t.id }, "btn-ghost btn-sm")
        : btn("Démarrer", { act: "vps-tunnel-start", id: t.id }, "btn btn-sm")}
      ${t.status !== "running" ? btn("Supprimer", { act: "vps-tunnel-del", id: t.id }, "btn-ghost btn-sm") : ""}
    </td>
  </tr>`);

  const tunForm = `<form id="vps-tun-form" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--line2)">
    <div class="vps-form-grid">
      <label class="vps-field"><span>Nom du tunnel</span><input class="input" name="name" placeholder="ex: MT5 Reporter / DB" required></label>
      <label class="vps-field"><span>Port local Mac (1024-65535)</span><input class="input mono" type="number" name="local_port" min="1024" max="65535" value="18840" required></label>
      <label class="vps-field"><span>Hôte côté VPS</span><input class="input mono" name="remote_host" value="127.0.0.1" required></label>
      <label class="vps-field"><span>Port côté VPS</span><input class="input mono" type="number" name="remote_port" min="1" max="65535" value="8840" required></label>
    </div>
    <button class="btn btn-sm" type="submit">Ajouter un tunnel</button>
  </form>`;

  const tgForm = `<form id="vps-tg-form" style="margin-top:8px">
    <div class="vps-form-grid">
      <label class="vps-field full"><span>Bot Token (@BotFather)</span><input class="input mono" name="bot_token" placeholder="123456789:AA..." value="${esc(tg.token_preview || "")}"></label>
      <label class="vps-field full"><span>Chat ID (laisser vide pour auto-détection après un message au bot)</span><input class="input mono" name="chat_id" placeholder="ex: 123456789" value="${esc(tg.chat_id || "")}"></label>
    </div>
    <label class="vps-cb"><input type="checkbox" name="enabled" ${tg.enabled ? "checked" : ""}> <span>Activer les notifications Telegram</span></label>
    <label class="vps-cb"><input type="checkbox" name="notify_open" ${tg.notify_open !== false ? "checked" : ""}> <span>Notifier à l'ouverture d'une position</span></label>
    <label class="vps-cb"><input type="checkbox" name="notify_close" ${tg.notify_close !== false ? "checked" : ""}> <span>Notifier à la clôture d'une position</span></label>
    <label class="vps-cb"><input type="checkbox" name="notify_watchdog" ${tg.notify_watchdog !== false ? "checked" : ""}> <span>Watchdog MT5 / AutoTrading / SSH</span></label>
    <label class="vps-cb"><input type="checkbox" name="notify_daily" ${tg.notify_daily !== false ? "checked" : ""}> <span>Résumé quotidien à 22 h 15</span></label>
    <label class="vps-cb"><input type="checkbox" name="notify_jobs" ${tg.notify_jobs !== false ? "checked" : ""}> <span>Fin de backtest / compilation MT5</span></label>
    <div class="vps-actions">
      <button class="btn btn-sm" type="submit">Enregistrer Telegram</button>
      <button class="btn btn-sm btn-ghost" type="button" id="vps-tg-test">Tester Telegram</button>
    </div>
  </form>`;

  const accRows = accounts.map((a) => {
    const typeCls = a.account_type === "Réel" ? "pos" : "";
    const statusBadge = a.online
      ? `<span class="badge pos">En ligne</span>`
      : `<span class="badge warn" title="${esc(a.error || "")}">Hors ligne</span>`;
    const balTxt = a.balance != null ? `${num(a.balance, 2)} $` : "—";
    const eqTxt = a.equity != null ? `${num(a.equity, 2)} $` : "—";
    const fl = Number(a.floating_pnl || 0);
    const flCls = fl > 0 ? "pos" : fl < 0 ? "neg" : "muted";
    const posList = (a.positions || []).length
      ? a.positions.map((p) => `<div><b>${esc(p.symbol)}</b> ${esc(p.type)} ${num(p.volume, 2)} · <span class="${p.profit >= 0 ? "pos" : "neg"}">${p.profit >= 0 ? "+" : ""}${num(p.profit, 2)} $</span></div>`).join("")
      : `<span class="muted">${a.online ? "Aucune position" : esc((a.error || "en attente SSH").slice(0, 55))}</span>`;
    const cad = a.poll_seconds >= 60 ? `${Math.round(a.poll_seconds / 60)} min` : `${int(a.poll_seconds)} s`;
    const atTxt = a.online ? (a.trade_allowed ? "AutoTrading OUI" : `<span class="neg">AutoTrading NON</span>`) : "—";
    return `<tr>
      <td><b>${esc(a.label || a.node_label)}</b><div class="muted" style="font-size:11px">${esc(a.node_label)} · poll ${esc(cad)}</div></td>
      <td class="mono">${a.login ? `#${esc(a.login)}` : "—"}<div class="muted" style="font-size:11px">${esc(a.server || "—")}</div></td>
      <td><span class="badge ${typeCls}">${esc(a.account_type || "Démo")}</span></td>
      <td class="r mono"><b>${esc(eqTxt)}</b><div class="muted" style="font-size:11px">Solde ${esc(balTxt)}</div></td>
      <td class="r mono ${flCls}">${a.online ? `${fl >= 0 ? "+" : ""}${num(fl, 2)} $` : "—"}</td>
      <td>${posList}</td>
      <td>${statusBadge}<div class="muted" style="font-size:11px">${atTxt}</div></td>
    </tr>`;
  });

  const accountsCard = card(
    "Statut de tous les comptes MT5 (Honor + OVHCloud)",
    `<div class="vps-actions" style="margin-bottom:10px;justify-content:space-between;align-items:center">
      <div class="muted" style="font-size:12px">
        <b>${int(totals.online_count || 0)}/${int(totals.accounts_count || accounts.length)}</b> compte(s) en ligne ·
        Solde total : <b>${num(totals.balance || 0, 2)} $</b> ·
        Équité totale : <b>${num(totals.equity || 0, 2)} $</b> ·
        Positions : <b>${int(totals.positions_count || 0)}</b>
      </div>
      <button class="btn btn-sm btn-ghost" type="button" id="vps-refresh-accounts">Actualiser les comptes</button>
    </div>`
    + table(["Compte / VPS", "Numéro & Serveur", "Type", ">Équité / Solde", ">PnL flottant", "Positions en cours", "État"], accRows, "Aucun compte MT5 détecté."),
    { tag: `vérifié ${ago(posRes.checked_at)}` }
  );

  const ovhForm = `<form id="vps-ovh-form" style="margin-top:6px">
    <div class="vps-form-grid">
      <label class="vps-field"><span>Nom du nœud</span><input class="input" name="label" value="${esc(ovhNode.label)}"></label>
      <label class="vps-field"><span>Hôte Tailscale / IP</span><input class="input mono" name="host" value="${esc(ovhNode.host)}"></label>
      <label class="vps-field"><span>Utilisateur SSH Windows</span><input class="input mono" name="user" value="${esc(ovhNode.user)}"></label>
      <label class="vps-field"><span>Cadence d'actualisation</span>
        <select class="input" name="poll_seconds">
          <option value="300" ${Number(ovhNode.poll_seconds) === 300 ? "selected" : ""}>Toutes les 5 min (300 s)</option>
          <option value="600" ${Number(ovhNode.poll_seconds) === 600 ? "selected" : ""}>Toutes les 10 min (600 s)</option>
          <option value="60" ${Number(ovhNode.poll_seconds) === 60 ? "selected" : ""}>Toutes les 60 s</option>
        </select>
      </label>
      <label class="vps-field"><span>Clé privée SSH</span><input class="input mono" name="identity_file" value="${esc(ovhNode.identity_file)}"></label>
      <label class="vps-field"><span>Nb instances MT5 attendues</span><input class="input mono" type="number" name="expected_accounts" min="1" max="10" value="${esc(ovhNode.expected_accounts ?? 2)}"></label>
      <label class="vps-field full"><span>Noms des comptes (séparés par virgule)</span><input class="input" name="account_labels" value="${esc((ovhNode.account_labels || []).join(", "))}"></label>
    </div>
    <label class="vps-cb"><input type="checkbox" name="enabled" ${ovhNode.enabled ? "checked" : ""}> <span>Activer la surveillance SSH du VPS OVHCloud</span></label>
    <div class="vps-actions">
      <button class="btn btn-sm" type="submit">Enregistrer OVHCloud</button>
      <button class="btn btn-sm btn-ghost" type="button" id="vps-ovh-test">Tester SSH OVHCloud</button>
    </div>
    ${ovhSetupCmd ? `<details style="margin-top:10px"><summary class="muted" style="cursor:pointer;font-size:11.5px">Script PowerShell d'installation (1 seule fois en RDP sur OVHCloud)</summary><pre class="vps-pre" style="margin-top:6px;font-size:11px">${esc(ovhSetupCmd)}</pre></details>` : ""}
  </form>`;

  $("#v-body", el).outerHTML = `
    ${vpsHeaderKpis(d)}
    ${accountsCard}
    ${bannerNote}
    <div class="vps-grid">
      <div>
        ${card("Configuration du pont SSH (Honor principal)", cfgForm, { tag: "data/vps/config.json · 0o600" })}
        ${card("VPS OVHCloud · 2 comptes FTMO Réel 100k", ovhForm, { tag: ovhNode.host })}
      </div>
      <div>
        ${card("Commande SSH durcie & environnement local", `
          <div class="muted" style="font-size:12px;margin-bottom:8px">Binaire : <span class="mono">${esc(env.ssh_bin || "absent")}</span> ·
            scp : <span class="mono">${esc(env.scp_bin || "absent")}</span> ·
            known_hosts : <span class="mono">${env.known_hosts_exists ? "présent" : "absent"}</span></div>
          <pre class="vps-pre">${esc(st.ssh_cmd_sample || "")}</pre>
          <div class="muted" style="font-size:11.5px;margin-top:8px">BatchMode=yes · PasswordAuthentication=no · IdentitiesOnly=yes · aucune commande shell libre exposée.</div>
        `, { tag: "OpenSSH" })}
        ${healthBox}
        ${procBox}
        ${card("Alertes Telegram · Multi-comptes (@honorvpsbot)", tgForm, { tag: tg.ready ? "actif" : "à configurer" })}
        <div id="vps-sentinel">${card("Veille Telegram sur les VPS", `<div class="skeleton">Lecture des veilles…</div>`)}</div>
        ${card("Tunnels Port-Forwarding (ssh -N -L)",
          table(["Tunnel", "Redirection", "État", "PID", ">Actions"], tunRows, "Aucun tunnel configuré.") + tunForm,
          { tag: "127.0.0.1 uniquement" })}
      </div>
    </div>`;

  sentinelPaint();
  $("#vps-cfg-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      label: fd.get("label"), os_type: fd.get("os_type"), ssh_alias: fd.get("ssh_alias"),
      identity_file: fd.get("identity_file"), host: fd.get("host"), user: fd.get("user"),
      port: Number(fd.get("port") || 22), strict_host_key: fd.get("strict_host_key"),
      connect_timeout: Number(fd.get("connect_timeout") || 10), command_timeout: Number(fd.get("command_timeout") || 900),
      mt5_terminal_path: fd.get("mt5_terminal_path"), mt5_metaeditor_path: fd.get("mt5_metaeditor_path"),
      mt5_data_dir: fd.get("mt5_data_dir"), remote_work_dir: fd.get("remote_work_dir"),
      remote_python: fd.get("remote_python"), notes: fd.get("notes"),
      enabled: e.target.querySelector('[name="enabled"]').checked,
    };
    try {
      await post("/api/vps/config", payload);
      toast("Configuration VPS enregistrée");
      render({ refresh: true });
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-tun-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await post("/api/vps/tunnels", {
        name: fd.get("name"), local_port: Number(fd.get("local_port")),
        remote_host: fd.get("remote_host"), remote_port: Number(fd.get("remote_port")),
      });
      toast("Tunnel ajouté");
      render({ refresh: true });
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-tg-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const r = await post("/api/vps/telegram", {
        bot_token: fd.get("bot_token"),
        chat_id: fd.get("chat_id"),
        enabled: e.target.querySelector('[name="enabled"]').checked,
        notify_open: e.target.querySelector('[name="notify_open"]').checked,
        notify_close: e.target.querySelector('[name="notify_close"]').checked,
        notify_watchdog: e.target.querySelector('[name="notify_watchdog"]').checked,
        notify_daily: e.target.querySelector('[name="notify_daily"]').checked,
        notify_jobs: e.target.querySelector('[name="notify_jobs"]').checked,
      });
      toast(r.telegram?.ready ? "Telegram configuré et prêt" : "Configuration Telegram enregistrée");
      render({ refresh: true });
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-tg-test").onclick = async () => {
    try {
      await post("/api/vps/telegram/test", {});
      toast("Message test envoyé sur Telegram");
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-refresh-accounts").onclick = async () => {
    toast("Actualisation des comptes VPS en cours…");
    await render({ refresh: true });
  };

  $("#vps-ovh-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const labels = String(fd.get("account_labels") || "").split(",").map((s) => s.trim()).filter(Boolean);
    try {
      await post("/api/vps/nodes", {
        id: "ovh",
        label: fd.get("label"),
        host: fd.get("host"),
        user: fd.get("user"),
        poll_seconds: Number(fd.get("poll_seconds") || 300),
        identity_file: fd.get("identity_file"),
        expected_accounts: Number(fd.get("expected_accounts") || 2),
        account_labels: labels,
        enabled: e.target.querySelector('[name="enabled"]').checked,
      });
      toast("Configuration OVHCloud enregistrée");
      render({ refresh: true });
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-ovh-test").onclick = async () => {
    try {
      const r = await post("/api/vps/nodes/ovh/test", {});
      toast(r.ok ? `OVHCloud SSH OK (${r.latency_ms} ms)` : `OVHCloud SSH : ${r.detail}`, !r.ok);
      if (r.ok) await render({ refresh: true });
    } catch (err) { toast(err.message, true); }
  };
};

VIEWS.vps_files = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Lecture de l'explorateur VPS via SSH…</div>`;
  const d = await api(`/api/vps${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "VPS"); return; }
  const cfg = d.config || {};
  const ready = d.status?.connection_state === "ready";
  const targetPath = S.vpsFsPath || cfg.remote_work_dir || "";

  let fs = null;
  let fsErr = "";
  if (ready) {
    try {
      fs = await api(`/api/vps/fs${targetPath ? `?path=${encodeURIComponent(targetPath)}` : ""}`);
      S.vpsFsPath = fs.path;
    } catch (err) {
      fsErr = err.message;
    }
  } else {
    fsErr = "Pont SSH désactivé ou non configuré : activez-le dans Connexion & Tunnels SSH pour explorer le VPS.";
  }

  const shortcuts = (fs && fs.shortcuts) || [
    { label: "Workspace VPS", path: cfg.remote_work_dir || "" },
    { label: "MT5 Common\\Files", path: cfg.mt5_data_dir || "" },
  ];
  const shortcutPills = shortcuts.filter((s) => s.path).map((s) =>
    `<button type="button" class="vps-pill" data-act="vps-fs-go" data-path="${esc(s.path)}">${esc(s.label)}</button>`).join("");

  const q = (S.vpsFsFilter || "").trim().toLowerCase();
  const entries = ((fs && fs.entries) || []).filter((e) => !q || String(e.name || "").toLowerCase().includes(q));
  const entryRows = entries.map((e) => {
    const ext = (e.name || "").split(".").pop().toLowerCase();
    const canAnalyze = !e.is_dir && ["json", "csv", "xml", "html", "htm"].includes(ext);
    const isEx5 = !e.is_dir && ext === "ex5";
    const acts = e.is_dir
      ? btn("Ouvrir", { act: "vps-fs-go", path: e.full_path }, "btn-ghost btn-sm")
      : [
          btn("Aperçu", { act: "vps-fs-preview", path: e.full_path }, "btn-ghost btn-sm"),
          `<a class="btn btn-ghost btn-sm" href="/api/vps/fs/download?path=${encodeURIComponent(e.full_path)}" download>Télécharger</a>`,
          canAnalyze ? btn("Analyser", { act: "vps-fs-import", path: e.full_path }, "btn-ghost btn-sm") : "",
          isEx5 ? btn("Backtester", { act: "vps-fs-backtest", path: e.full_path, name: e.name }, "btn-ghost btn-sm") : "",
          btn("Supprimer", { act: "vps-fs-del", path: e.full_path, name: e.name }, "btn-ghost btn-sm"),
        ].filter(Boolean).join(" ");
    return `<tr>
      <td class="mono">${e.is_dir ? "[DIR]" : "FILE"}</td>
      <td class="mono">${e.is_dir ? `<a href="javascript:void(0)" data-act="vps-fs-go" data-path="${esc(e.full_path)}"><b>${esc(e.name)}</b></a>` : esc(e.name)}</td>
      <td class="r">${e.is_dir ? "—" : bytes(e.size)}</td>
      <td class="nowrap">${ago(e.mtime)}</td>
      <td class="r nowrap">${acts}</td>
    </tr>`;
  });

  const navBar = `
    <div class="vps-pills" style="margin-bottom:10px">${shortcutPills}</div>
    <form id="vps-fs-nav" class="vps-pathbar">
      <input class="input mono" id="vps-fs-input" value="${esc(S.vpsFsPath || targetPath)}" placeholder="Chemin sur le VPS">
      <button class="btn btn-sm" type="submit">Ouvrir</button>
      ${fs && fs.parent ? btn("Remonter", { act: "vps-fs-go", path: fs.parent }, "btn-ghost btn-sm") : ""}
      ${btn("Nouveau dossier", { act: "vps-fs-mkdir" }, "btn-ghost btn-sm")}
      <input class="input" id="vps-fs-filter" style="max-width:200px" placeholder="Filtrer…" value="${esc(S.vpsFsFilter)}">
    </form>`;

  const uploadForm = `<form id="vps-up-form">
    <div class="vps-form-grid">
      <label class="vps-field full"><span>Dossier destination sur le VPS</span>
        <input class="input mono" id="vps-up-dir" name="remote_dir" value="${esc(S.vpsFsPath || cfg.remote_work_dir || "")}" required>
      </label>
      <div class="vps-field full"><span>AirDrop Mac → Honor (tout type de fichier, sélection multiple, max 50 Mo/fichier)</span>
        <div class="vps-drop" id="vps-drop-zone">Cliquez ou déposez un ou plusieurs fichiers ici (binaires, .ex5, .mq5, .zip, images, PDF, .py, .set, .csv, .json…)
          <div id="vps-up-chosen" class="mono" style="margin-top:6px;color:var(--ink)"></div>
        </div>
        <input type="file" id="vps-up-file" multiple style="display:none">
      </div>
      <label class="vps-field full"><span>Ou chemin direct d'un fichier ou dossier sur ce Mac (SCP récursif)</span>
        <input class="input mono" name="local_path" placeholder="ex: ~/Projets/propfirm research hub/research/ea/propfirm">
      </label>
    </div>
    <div class="vps-actions">
      <button class="btn" type="submit" id="vps-up-btn" ${ready ? "" : "disabled"}>Envoyer vers le VPS via SSH</button>
      <span class="muted" id="vps-up-status" style="font-size:12px"></span>
    </div>
  </form>`;

  const prevCard = S.vpsFsPreview
    ? card(`Aperçu : ${S.vpsFsPreview.name}`, `
        <div class="muted" style="font-size:11.5px;margin-bottom:8px">${esc(S.vpsFsPreview.path)} · ${bytes(S.vpsFsPreview.size)}${S.vpsFsPreview.truncated ? " (tronqué à 128 Ko)" : ""}</div>
        <pre class="vps-pre">${esc(S.vpsFsPreview.content || "(vide)")}</pre>
      `, { tag: "lecture SSH", actions: `<a class="btn btn-ghost btn-sm" href="/api/vps/fs/download?path=${encodeURIComponent(S.vpsFsPreview.path)}" download>Télécharger</a>` })
    : "";

  $("#v-body", el).outerHTML = `
    ${vpsHeaderKpis(d)}
    ${fsErr ? `<div class="note note-bad">${esc(fsErr)}</div>` : ""}
    <div class="vps-grid">
      <div>
        ${card("Explorateur de fichiers du VPS", navBar + table(["Type", "Nom", ">Taille", "Modifié", ">Actions"], entryRows, fsErr ? "Explorateur indisponible." : "Dossier vide."), { tag: fs ? fs.os_type : "ssh" })}
        ${prevCard}
      </div>
      ${card("AirDrop Mac → Honor VPS (SCP)", uploadForm, { tag: "tous types · multi-fichiers" })}
    </div>`;

  $("#vps-fs-nav").onsubmit = (e) => {
    e.preventDefault();
    S.vpsFsPath = $("#vps-fs-input").value.trim();
    S.vpsFsPreview = null;
    render();
  };
  $("#vps-fs-filter").oninput = (e) => { S.vpsFsFilter = e.target.value; render(); };

  const drop = $("#vps-drop-zone");
  const fileIn = $("#vps-up-file");
  let pickedFiles = [];
  const setPicked = (fileList) => {
    pickedFiles = fileList ? Array.from(fileList) : [];
    const totalBytes = pickedFiles.reduce((acc, f) => acc + (f.size || 0), 0);
    $("#vps-up-chosen").textContent = pickedFiles.length
      ? `${pickedFiles.length} fichier(s) prêt(s) · ${bytes(totalBytes)} : ${pickedFiles.map((f) => f.name).join(", ")}`
      : "";
  };
  drop.onclick = () => fileIn.click();
  fileIn.onchange = (e) => setPicked(e.target.files);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    if (e.dataTransfer?.files?.length) setPicked(e.dataTransfer.files);
  };

  $("#vps-up-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const remoteDir = String(fd.get("remote_dir") || "").trim();
    const localPath = String(fd.get("local_path") || "").trim();
    const stEl = $("#vps-up-status");
    const submitBtn = $("#vps-up-btn");
    if (!pickedFiles.length && !localPath) { toast("Choisissez au moins un fichier ou indiquez un chemin Mac", true); return; }
    submitBtn.disabled = true;
    try {
      if (localPath) {
        stEl.textContent = "Transfert SCP en cours…";
        const res = await post("/api/vps/fs/upload", { remote_dir: remoteDir, local_path: localPath });
        toast(res.files_count != null
          ? `Dossier envoyé (${res.files_count} fichiers, ${res.elapsed_ms} ms)`
          : `Envoyé vers ${res.remote_path} (${res.elapsed_ms} ms)`);
      } else {
        for (let idx = 0; idx < pickedFiles.length; idx += 1) {
          const f = pickedFiles[idx];
          stEl.textContent = `Envoi ${idx + 1}/${pickedFiles.length} : ${f.name}…`;
          const b64 = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onerror = () => reject(new Error(`lecture impossible : ${f.name}`));
            reader.onload = () => {
              const s = String(reader.result || "");
              resolve(s.includes(",") ? s.split(",", 2)[1] : s);
            };
            reader.readAsDataURL(f);
          });
          await post("/api/vps/fs/upload", { remote_dir: remoteDir, filename: f.name, content_b64: b64 });
        }
        toast(`${pickedFiles.length} fichier(s) envoyé(s) vers ${remoteDir}`);
      }
      S.vpsFsPath = remoteDir;
      render({ refresh: true });
    } catch (err) {
      stEl.textContent = err.message;
      toast(err.message, true);
    } finally {
      submitBtn.disabled = false;
    }
  };
};

VIEWS.vps_backtest = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Chargement du lanceur MT5…</div>`;
  const d = await api(`/api/vps${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "VPS"); return; }
  const ready = d.status?.connection_state === "ready";

  const tfOpts = ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN1"].map((tf) =>
    `<option value="${tf}" ${tf === "H1" ? "selected" : ""}>${tf}</option>`).join("");

  const formHtml = `<form id="vps-bt-form">
    <div class="vps-form-grid">
      <label class="vps-field full"><span>Expert MT5 (.ex5 relatif à MQL5\\Experts)</span>
        <input class="input mono" name="expert" value="${esc(S.vpsBtExpert || "Horacle\\TrendBreakout.ex5")}" required></label>
      <label class="vps-field"><span>ID stratégie (Thanos / PropLab)</span>
        <input class="input mono" name="strategy_id" placeholder="ex: STRAT_EURUSD_H1_V2"></label>
      <label class="vps-field"><span>Titre du run (optionnel)</span>
        <input class="input" name="title" placeholder="ex: EURUSD H1 ticks réels 2024-2025"></label>
      <label class="vps-field"><span>Symbole</span>
        <input class="input mono" name="symbol" value="EURUSD" required></label>
      <label class="vps-field"><span>Timeframe</span>
        <select class="input mono" name="timeframe">${tfOpts}</select></label>
      <label class="vps-field"><span>Modélisation MT5</span>
        <select class="input" name="model">
          <option value="4" selected>4 — Chaque tick basé sur ticks réels</option>
          <option value="0">0 — Chaque tick</option>
          <option value="1">1 — OHLC 1 minute</option>
          <option value="2">2 — Prix d'ouverture seulement</option>
          <option value="3">3 — Calculs mathématiques</option>
        </select>
      </label>
      <label class="vps-field"><span>Latence d'exécution (ms)</span>
        <input class="input mono" type="number" name="execution_mode" min="0" max="5000" value="0"></label>
      <label class="vps-field"><span>Date de début</span>
        <input class="input mono" type="date" name="from_date" value="2024-01-01" required></label>
      <label class="vps-field"><span>Date de fin</span>
        <input class="input mono" type="date" name="to_date" value="2025-12-31" required></label>
      <label class="vps-field"><span>Dépôt initial</span>
        <input class="input mono" type="number" name="deposit" min="100" step="100" value="100000" required></label>
      <label class="vps-field"><span>Devise & Levier</span>
        <div style="display:flex;gap:8px">
          <select class="input mono" name="currency"><option>USD</option><option>EUR</option><option>GBP</option><option>CHF</option></select>
          <input class="input mono" type="number" name="leverage" min="1" max="2000" value="100" title="Levier 1:N">
        </div>
      </label>
      <label class="vps-field"><span>Optimisation</span>
        <select class="input" name="optimization">
          <option value="0" selected>0 — Backtest simple</option>
          <option value="1">1 — Complète lente</option>
          <option value="2">2 — Génétique rapide</option>
          <option value="3">3 — Tous les symboles du Market Watch</option>
        </select>
      </label>
      <label class="vps-field"><span>Forward Walk</span>
        <select class="input" name="forward_mode">
          <option value="0" selected>0 — Désactivé</option>
          <option value="1">1 — 1/2</option>
          <option value="2">2 — 1/3</option>
          <option value="3">3 — 1/4</option>
          <option value="4">4 — Date personnalisée</option>
        </select>
      </label>
      <label class="vps-field full"><span>Paramètres [TesterInputs] (une ligne par cle=valeur)</span>
        <textarea name="inputs" rows="4" placeholder="RiskPct=1.0&#10;AtrPeriod=14&#10;MagicNumber=202601"></textarea>
      </label>
    </div>
    <div class="vps-actions">
      <button class="btn-ghost btn" type="button" id="vps-bt-preview-btn">Mettre à jour l'aperçu</button>
      <button class="btn" type="submit" data-mode="dry">Préparer (dry-run local)</button>
      <button class="btn-ghost btn" type="button" id="vps-bt-run-btn" ${ready ? "" : 'title="Activez SSH dans Connexion pour exécuter"'}>Lancer sur le VPS</button>
    </div>
  </form>`;

  $("#v-body", el).outerHTML = `
    ${vpsHeaderKpis(d)}
    <div class="vps-grid">
      ${card("Paramètres Strategy Tester MetaTrader 5", formHtml, { tag: "terminal64.exe /config" })}
      <div>
        ${card("Aperçu tester.ini généré", `<pre class="vps-pre" id="vps-ini-pre">…</pre>`, { tag: "INI" })}
        ${card("Commandes SSH / SCP prévues", `<pre class="vps-pre" id="vps-cmd-pre">…</pre>`, { tag: "OpenSSH" })}
      </div>
    </div>`;

  const readParams = () => {
    const fd = new FormData($("#vps-bt-form"));
    const opt = Number(fd.get("optimization") || 0);
    return {
      kind: opt > 0 ? "mt5_optimization" : "mt5_backtest",
      title: String(fd.get("title") || ""),
      strategy_id: String(fd.get("strategy_id") || ""),
      params: {
        expert: fd.get("expert"), strategy_id: fd.get("strategy_id"),
        symbol: fd.get("symbol"), timeframe: fd.get("timeframe"),
        model: Number(fd.get("model") || 4), execution_mode: Number(fd.get("execution_mode") || 0),
        from_date: fd.get("from_date"), to_date: fd.get("to_date"),
        deposit: Number(fd.get("deposit") || 100000), currency: fd.get("currency"),
        leverage: Number(fd.get("leverage") || 100), optimization: opt,
        forward_mode: Number(fd.get("forward_mode") || 0), inputs: fd.get("inputs"),
      },
    };
  };

  const refreshPreview = async () => {
    try {
      const p = readParams();
      const prev = await post("/api/vps/preview", { kind: p.kind, params: p.params });
      $("#vps-ini-pre").textContent = prev.ini_content || "—";
      $("#vps-cmd-pre").textContent = prev.command_preview || "—";
    } catch (err) {
      $("#vps-ini-pre").textContent = `Validation : ${err.message}`;
    }
  };

  const submitBt = async (dryRun) => {
    try {
      const p = readParams();
      const res = await post("/api/vps/jobs", { ...p, dry_run: dryRun });
      S.vpsJob = res.job.job_uid;
      toast(dryRun ? `Backtest préparé (${res.job.job_uid})` : `Backtest mis en file sur le VPS (${res.job.job_uid})`);
      location.hash = "trading/vps/vps_results";
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-bt-preview-btn").onclick = refreshPreview;
  $("#vps-bt-form").onchange = refreshPreview;
  $("#vps-bt-form").onsubmit = (e) => { e.preventDefault(); submitBt(true); };
  $("#vps-bt-run-btn").onclick = () => submitBt(false);
  refreshPreview();
};

VIEWS.vps_offload = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Chargement du catalogue de tâches…</div>`;
  const d = await api(`/api/vps${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "VPS"); return; }
  const profiles = d.profiles || [];
  if (!profiles.some((p) => p.id === S.vpsProfile) && profiles.length) S.vpsProfile = profiles[0].id;
  const sel = profiles.find((p) => p.id === S.vpsProfile) || profiles[0];
  const ready = d.status?.connection_state === "ready";

  const cardsHtml = profiles.map((p) => `
    <button type="button" class="vps-prof ${p.id === sel.id ? "on" : ""}" data-act="vps-select-profile" data-id="${esc(p.id)}">
      <div class="vps-prof-head"><span class="vps-prof-name">${esc(p.name)}</span><span class="badge">${esc(p.category)}</span></div>
      <div class="vps-prof-desc">${esc(p.summary)}</div>
      <div class="vps-prof-out">Sorties : ${esc((p.outputs || []).join(", "))}</div>
    </button>`).join("");

  const fieldInput = (f) => {
    if (f.type === "select") {
      return `<select class="input mono" name="${esc(f.key)}">${(f.options || []).map((o) => `<option ${o === f.default ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    }
    if (f.type === "textarea") {
      return `<textarea name="${esc(f.key)}" rows="3">${esc(f.default || "")}</textarea>`;
    }
    return `<input class="input mono" type="${esc(f.type || "text")}" name="${esc(f.key)}" value="${esc(f.default ?? "")}">`;
  };

  const fieldsHtml = (sel.fields || []).length
    ? `<div class="vps-form-grid">${sel.fields.map((f) => `<label class="vps-field ${f.type === "textarea" ? "full" : ""}"><span>${esc(f.label)}</span>${fieldInput(f)}</label>`).join("")}</div>`
    : `<div class="note note-info">Cette tâche ne requiert aucun paramètre supplémentaire.</div>`;

  const recentRows = (d.jobs || []).slice(0, 10).map((j) => `<tr class="vps-row" data-act="vps-select-job" data-id="${esc(j.job_uid)}">
    <td class="nowrap">${ago(j.created_at)}</td>
    <td class="mono">${esc(j.kind)}</td>
    <td>${esc(j.title)}</td>
    <td><span class="badge ${VPS_JOB_CLS[j.status] || ""}">${esc(VPS_JOB_LABEL[j.status] || j.status)}</span></td>
  </tr>`);

  $("#v-body", el).outerHTML = `
    ${vpsHeaderKpis(d)}
    <div class="vps-profiles">${cardsHtml}</div>
    <div class="vps-grid">
      ${card(sel.name, `
        <p class="muted" style="margin:0 0 12px">${esc(sel.benefit || sel.summary)}</p>
        <form id="vps-off-form">
          <label class="vps-field" style="margin-bottom:12px"><span>Titre du job (optionnel)</span><input class="input" name="title" placeholder="${esc(sel.name)}"></label>
          ${fieldsHtml}
          <div class="vps-actions">
            <button class="btn-ghost btn" type="button" id="vps-off-prev-btn">Aperçu commande</button>
            <button class="btn" type="submit">Préparer (dry-run local)</button>
            <button class="btn-ghost btn" type="button" id="vps-off-run-btn" ${ready ? "" : 'title="Activez SSH dans Connexion pour exécuter"'}>Lancer sur le VPS</button>
          </div>
        </form>
      `, { tag: sel.id })}
      <div>
        ${card("Aperçu SSH / SCP", `<pre class="vps-pre" id="vps-off-pre">…</pre>`, { tag: "dry-run" })}
        ${card("Dernières tâches déléguées", table(["Quand", "Profil", "Titre", "Statut"], recentRows, "Aucune tâche enregistrée."), { tag: "cliquer pour inspecter" })}
      </div>
    </div>`;

  const readOff = () => {
    const fd = new FormData($("#vps-off-form"));
    const params = {};
    for (const f of sel.fields || []) params[f.key] = fd.get(f.key);
    return { kind: sel.id, title: String(fd.get("title") || ""), params };
  };

  const refreshOffPreview = async () => {
    try {
      const p = readOff();
      const prev = await post("/api/vps/preview", p);
      $("#vps-off-pre").textContent = (prev.ini_content ? `${prev.ini_content}\n` : "") + (prev.command_preview || "—");
    } catch (err) { $("#vps-off-pre").textContent = `Validation : ${err.message}`; }
  };

  const submitOff = async (dryRun) => {
    try {
      const p = readOff();
      const res = await post("/api/vps/jobs", { ...p, dry_run: dryRun });
      S.vpsJob = res.job.job_uid;
      toast(dryRun ? `Tâche préparée (${res.job.job_uid})` : `Tâche lancée (${res.job.job_uid})`);
      location.hash = "trading/vps/vps_results";
    } catch (err) { toast(err.message, true); }
  };

  $("#vps-off-prev-btn").onclick = refreshOffPreview;
  $("#vps-off-form").onchange = refreshOffPreview;
  $("#vps-off-form").onsubmit = (e) => { e.preventDefault(); submitOff(true); };
  $("#vps-off-run-btn").onclick = () => submitOff(false);
  refreshOffPreview();
};

VIEWS.vps_results = async (el, { refresh = false } = {}) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Lecture des résultats VPS et imports locaux…</div>`;
  const d = await api(`/api/vps${refresh ? "?refresh=1" : ""}`);
  if (!d.ok) { $("#v-body", el).outerHTML = failed(d, "VPS"); return; }
  const allJobs = d.jobs || [];
  const filtered = allJobs.filter((j) =>
    (!S.vpsFilterKind || j.kind === S.vpsFilterKind) && (!S.vpsFilterStatus || j.status === S.vpsFilterStatus));
  if (!S.vpsJob || !allJobs.some((j) => j.job_uid === S.vpsJob)) {
    S.vpsJob = filtered[0]?.job_uid || allJobs[0]?.job_uid || null;
  }

  let detail = null;
  if (S.vpsJob) {
    try { detail = (await api(`/api/vps/jobs/${encodeURIComponent(S.vpsJob)}`)).job; } catch { detail = null; }
  }

  const kinds = [...new Set(allJobs.map((j) => j.kind))];
  const filtersHtml = `<div class="j-filter" style="margin-bottom:10px">
    <select class="input" id="vps-f-kind"><option value="">Tous les types</option>${kinds.map((k) => `<option value="${esc(k)}" ${S.vpsFilterKind === k ? "selected" : ""}>${esc(k)}</option>`).join("")}</select>
    <select class="input" id="vps-f-status"><option value="">Tous les statuts</option>${Object.entries(VPS_JOB_LABEL).map(([k, lab]) => `<option value="${esc(k)}" ${S.vpsFilterStatus === k ? "selected" : ""}>${esc(lab)}</option>`).join("")}</select>
  </div>`;

  const jobRows = filtered.map((j) => {
    const sm = j.summary || {};
    return `<tr class="vps-row ${j.job_uid === S.vpsJob ? "on" : ""}" data-act="vps-select-job" data-id="${esc(j.job_uid)}">
      <td class="nowrap">${ago(j.created_at)}</td>
      <td class="mono">${esc(j.kind)}</td>
      <td>${esc(j.title)}</td>
      <td class="mono">${esc(j.symbol || "—")}${j.timeframe ? " · " + esc(j.timeframe) : ""}</td>
      <td><span class="badge ${VPS_JOB_CLS[j.status] || ""}">${esc(VPS_JOB_LABEL[j.status] || j.status)}</span></td>
      <td class="r ${sign(sm.net_profit)}">${sm.net_profit != null ? num(sm.net_profit, 2) : "—"}</td>
      <td class="r">${sm.sharpe_ratio != null ? num(sm.sharpe_ratio, 2) : "—"}</td>
      <td class="r">${sm.total_trades != null ? int(sm.total_trades) : "—"}</td>
    </tr>`;
  });

  let detailHtml = `<div class="empty">Sélectionnez un job dans le tableau ou importez un fichier JSON / CSV / XML MT5 ci-dessous.</div>`;
  if (detail) {
    const sm = detail.summary || {};
    const tp = detail.trades_preview || { headers: [], rows: [], total_rows: 0 };
    const metricItems = [
      ["Profit net", sm.net_profit != null ? `<span class="${sign(sm.net_profit)}">${num(sm.net_profit, 2)}</span>` : "—"],
      ["Sharpe", sm.sharpe_ratio != null ? num(sm.sharpe_ratio, 2) : "—"],
      ["Profit Factor", sm.profit_factor != null ? num(sm.profit_factor, 2) : "—"],
      ["Drawdown max", sm.max_drawdown_pct != null ? `${num(sm.max_drawdown_pct, 2)} %` : (sm.max_drawdown_abs != null ? num(sm.max_drawdown_abs, 2) : "—")],
      ["Trades", sm.total_trades != null ? int(sm.total_trades) : "—"],
      ["Win rate", sm.win_rate_pct != null ? `${num(sm.win_rate_pct, 1)} %` : "—"],
    ];
    const dlLinks = (detail.artifacts || []).map((a) =>
      `<a class="btn btn-ghost btn-sm" href="/api/vps/jobs/${encodeURIComponent(detail.job_uid)}/download/${encodeURIComponent(a.name)}" download>${esc(a.name)} (${bytes(a.size)})</a>`).join("");
    const actionBtns = [
      (detail.status === "prepared" || detail.status === "failed") ? btn("Lancer sur le VPS", { act: "vps-run-job", id: detail.job_uid }, "btn btn-sm") : "",
      (detail.status === "running" || detail.status === "queued") ? btn("Annuler", { act: "vps-cancel-job", id: detail.job_uid }, "btn-ghost btn-sm") : "",
    ].filter(Boolean).join(" ");
    const tradesTbl = tp.headers.length
      ? table(tp.headers, tp.rows.map((r) => `<tr>${r.map((c) => `<td class="mono">${esc(c)}</td>`).join("")}</tr>`))
      : `<div class="empty">Aucun trade CSV associé à ce job.</div>`;
    const errNote = detail.error ? `<div class="note note-bad" style="margin-bottom:10px">${esc(detail.error)}</div>` : "";
    detailHtml = `
      ${errNote}
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
        <div><b style="font-size:15px">${esc(detail.title)}</b> <span class="mono muted">${esc(detail.job_uid)}</span></div>
        <div><span class="badge ${VPS_JOB_CLS[detail.status] || ""}">${esc(VPS_JOB_LABEL[detail.status] || detail.status)}</span> ${actionBtns}</div>
      </div>
      ${kpis(metricItems)}
      <div class="vps-dl">${dlLinks || '<span class="muted">Aucun artefact</span>'}</div>
      <div class="section-label">Aperçu trades.csv (${int(tp.rows.length)} / ${int(tp.total_rows)} lignes)</div>
      ${tradesTbl}
      ${detail.ini_content ? `<details class="dm-sources" style="margin-top:12px"><summary>tester.ini</summary><pre class="vps-pre">${esc(detail.ini_content)}</pre></details>` : ""}
      ${detail.command_preview ? `<details class="dm-sources" style="margin-top:8px"><summary>Plan SSH / SCP</summary><pre class="vps-pre">${esc(detail.command_preview)}</pre></details>` : ""}
      <details class="dm-sources" style="margin-top:8px" open><summary>runner.log</summary><pre class="vps-pre">${esc(detail.log_tail || "(vide)")}</pre></details>
    `;
  }

  const importHtml = `<form id="vps-import-form">
    <div class="vps-form-grid">
      <label class="vps-field"><span>Fichier résultat (.json, .csv, .xml, .html)</span>
        <input class="input" type="file" id="vps-imp-file" accept=".json,.csv,.xml,.html,.htm"></label>
      <label class="vps-field"><span>Format</span>
        <select class="input" name="fmt">
          <option value="auto" selected>Détection automatique</option>
          <option value="json">JSON</option>
          <option value="csv">CSV (liste de trades)</option>
          <option value="mt5">Rapport MT5 (XML / HTML)</option>
        </select>
      </label>
      <label class="vps-field"><span>Titre</span><input class="input" name="title" placeholder="ex: Import EURUSD H1 MT5"></label>
      <label class="vps-field"><span>Stratégie / Symbole / TF</span>
        <div style="display:flex;gap:6px">
          <input class="input mono" name="strategy_id" placeholder="STRAT_ID">
          <input class="input mono" name="symbol" placeholder="EURUSD">
          <input class="input mono" name="timeframe" placeholder="H1">
        </div>
      </label>
      <label class="vps-field full"><span>Ou coller le contenu brut (JSON / CSV / XML)</span>
        <textarea name="content" id="vps-imp-content" rows="4" placeholder='{"metrics":{"net_profit":12450,"sharpe_ratio":1.82,"total_trades":145}}'></textarea>
      </label>
    </div>
    <button class="btn" type="submit">Importer et normaliser (JSON + CSV)</button>
  </form>`;

  $("#v-body", el).outerHTML = `
    ${vpsHeaderKpis(d)}
    ${card("Historique des jobs VPS", filtersHtml + table(["Quand", "Type", "Titre", "Actif", "Statut", ">Profit", ">Sharpe", ">Trades"], jobRows, "Aucun job enregistré."), { tag: `${int(filtered.length)} job(s)` })}
    ${card("Inspecteur du job", detailHtml, { tag: detail ? detail.kind : "aucune sélection" })}
    ${card("Importer un résultat local (test pipeline JSON / CSV / XML MT5)", importHtml, { tag: "sans SSH" })}`;

  $("#vps-f-kind").onchange = (e) => { S.vpsFilterKind = e.target.value; render(); };
  $("#vps-f-status").onchange = (e) => { S.vpsFilterStatus = e.target.value; render(); };
  $("#vps-imp-file").onchange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => { $("#vps-imp-content").value = String(reader.result || ""); };
    reader.readAsText(file);
  };
  $("#vps-import-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const file = $("#vps-imp-file").files?.[0];
    const content = String(fd.get("content") || "");
    if (!content.trim()) { toast("Sélectionnez un fichier ou collez un contenu", true); return; }
    try {
      const res = await post("/api/vps/jobs/import", {
        filename: file ? file.name : (fd.get("fmt") === "csv" ? "trades.csv" : fd.get("fmt") === "mt5" ? "report.xml" : "result.json"),
        fmt: fd.get("fmt"),
        title: fd.get("title"),
        strategy_id: fd.get("strategy_id"),
        symbol: fd.get("symbol"),
        timeframe: fd.get("timeframe"),
        content,
      });
      S.vpsJob = res.job.job_uid;
      toast(`Résultat importé (${res.job.job_uid})`);
      render({ refresh: true });
    } catch (err) { toast(err.message, true); }
  };
};

function backupsCard(b) {
  if (!b) return "";
  const rows = b.databases.map((d) => {
    const l = d.last;
    const state = !d.exists ? `<span class="badge">base absente</span>` : !l ? `<span class="badge neg">jamais</span>`
      : l.stale ? `<span class="badge warn">${esc(ago(l.at))}</span>` : `<span class="badge ink">${esc(ago(l.at))}</span>`;
    return `<tr><td class="nowrap">${esc(d.name)}</td><td class="mono muted cut" title="${esc(d.path)}">${esc(d.path.replace(/^\/Users\/[^/]+/, "~"))}</td>
      <td class="nowrap">${state}</td><td class="r">${l ? bytes(l.size_gz) : "—"}</td></tr>`;
  });
  const last = b.days[0];
  const fails = last ? last.results.filter((r) => !r.ok) : [];
  const lv = b.last_verify;
  const lvOk = lv && lv.ok;
  const lvRows = lv ? (lv.results || []).reduce((s, r) => s + (r.rows || 0), 0) : 0;
  const lvTbls = lv ? (lv.results || []).reduce((s, r) => s + (r.tables || 0), 0) : 0;
  const lvHtml = lv
    ? `<div style="margin-top:6px"><span class="badge ${lvOk ? "pos" : "neg"}">${lvOk ? "intégrité vérifiée" : "échec vérification"}</span>
        <span class="muted">archive ${esc(lv.day)} (${esc(ago(lv.at))}) · ${int((lv.results || []).filter((r) => r.ok).length)}/${int((lv.results || []).length)} bases · ${int(lvTbls)} tables · ${int(lvRows)} lignes · SHA-256 &amp; integrity_check</span></div>`
    : `<div class="muted" style="margin-top:6px">Aucune vérification complète encore effectuée (planifiée tous les 7 jours).</div>`;
  return card("Sauvegardes des bases",
    `${fails.length ? `<div class="note note-bad">Dernière sauvegarde : ${fails.map((r) => `${esc(r.name)} · ${esc(r.error || "échec")}`).join(" ; ")}</div>` : ""}
    ${table(["Base", "Source", "Dernière copie", ">Taille .gz"], rows)}
    <div class="muted" style="margin-top:10px">Chaque jour à partir de ${b.hour} h (ou au réveil du Mac), lecture seule, vérifiée par <span class="mono">quick_check</span>, gardée ${b.keep_days} jours ·
      ${b.days.length} jour${b.days.length > 1 ? "s" : ""} · ${bytes(b.total_bytes)} · <span class="mono">${esc(b.dir.replace(/^\/Users\/[^/]+/, "~"))}</span>.
      Restauration à la main, application arrêtée : voir le README.</div>
    ${lvHtml}`,
    { actions: `<div style="display:flex;gap:6px">${btn("Vérifier les archives", { act: "backup-verify" }, "btn-ghost btn-sm")}${btn("Sauvegarder maintenant", { act: "backup" }, "btn btn-sm")}</div>`, tag: b.ok ? "à jour" : "à vérifier" });
}

VIEWS.journal = async (el) => {
  const svcs = S.eco ? S.eco.projects.flatMap((p) => p.services.filter((s) => s.control !== "app").map((s) => [s.id, `${p.name} · ${s.name}`])) : [];
  el.innerHTML = `<div id="j-backups"></div><div class="grid-2">
    ${card("Actions", '<div id="j-events" class="skeleton">…</div>', { tag: "data/orchestrator.db" })}
    ${card("Logs", `<pre class="log" id="j-log">Choisir un service.</pre>`, { actions: `<select class="input" id="j-svc"><option value="">Service…</option>${svcs.map(([id, n]) => `<option value="${esc(id)}" ${id === S.logSvc ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>` })}
  </div>`;
  api("/api/backups").then((b) => { const x = $("#j-backups"); if (x) x.innerHTML = backupsCard(b); }).catch(() => {});
  $("#j-events").outerHTML = eventsTable(await api("/api/events?limit=200"));
  const loadLog = async () => {
    if (!S.logSvc || S.tab !== "reglages" || S.secTab.reglages !== "surveillance") return;
    const r = await api(`/api/services/${encodeURIComponent(S.logSvc)}/log?lines=300`);
    const pre = $("#j-log");
    if (!pre) return;
    const stick = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 8;
    pre.textContent = r.log || "(journal vide)";
    if (stick) pre.scrollTop = pre.scrollHeight;
  };
  $("#j-svc").onchange = (e) => { S.logSvc = e.target.value; loadLog(); };
  loadLog();
  S.timers.push(setInterval(loadLog, 3000));
};

// ── Code : branches, écarts, journal des modifications (ECOSYSTEM.md) ─────────
const LV_CLS = { bad: "neg", warn: "warn", info: "", ok: "" };
const LV_TXT = { bad: "bloquant", warn: "à faire", info: "info", ok: "ok" };
const AGENT_CLS = { claude: "ink", gemini: "pos", codex: "warn", humain: "" };

function driftBadge(p) {
  const d = p.drift;
  if (!d || !d.branch) return "";
  const svcLv = p.services.map((s) => s.drift && s.drift.level).filter((x) => x === "bad" || x === "warn");
  const lv = d.level === "bad" || svcLv.includes("bad") ? "bad" : d.level === "warn" || svcLv.length ? "warn" : "ok";
  const msgs = [...(d.issues || []), ...p.services.flatMap((s) => (s.drift ? s.drift.issues : []).map((i) => ({ ...i, msg: `${s.name} : ${i.msg}` })))]
    .filter((i) => i.level !== "info").map((i) => i.msg);
  return `<span class="badge mono ${LV_CLS[lv]}" data-act="goto" data-tab="code" style="cursor:pointer" title="${esc(msgs.join("\n") || "branche servie, rien à signaler")}">${esc(d.branch)}${lv !== "ok" ? " · " + esc(LV_TXT[lv]) : ""}</span>`;
}

VIEWS.code = async (el) => {
  el.innerHTML = `<div id="v-body" class="skeleton">Lecture des dépôts…</div>`;
  const [d, c] = await Promise.all([api("/api/drift"), api("/api/changes")]);
  const names = Object.fromEntries((S.eco ? S.eco.projects : []).map((p) => [p.id, p.name]));
  names.orchestrator = "Orchestrator";
  const P = Object.values(d.projects), SV = Object.values(d.services);
  const issues = [...P.flatMap((p) => p.issues.map((i) => ({ ...i, who: p.name }))),
    ...SV.flatMap((s) => s.issues.map((i) => ({ ...i, who: `${names[s.project] || s.project} · ${s.name}` })))]
    .sort((a, b) => ["bad", "warn", "info"].indexOf(a.level) - ["bad", "warn", "info"].indexOf(b.level));
  const agents = Object.entries(c.by_agent).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${esc(k)} ${v}`).join(" · ");
  const branchRow = (p) => `<tr><td>${esc(p.name)}</td><td class="mono">${esc(p.expected || "—")}</td>
    <td class="mono ${p.branch && p.expected && p.branch !== p.expected ? "neg" : ""}">${esc(p.branch || "—")}</td>
    <td class="r">${p.dirty != null ? int(p.dirty) : "—"}</td>
    <td>${(p.unmerged || []).map((u) => `<span class="mono">${esc(u.branch)}</span> <span class="faint">+${u.commits}</span>`).join("<br>") || '<span class="faint">—</span>'}</td>
    <td>${(p.worktrees || []).length > 1 ? int(p.worktrees.length - 1) : '<span class="faint">—</span>'}</td>
    <td><span class="badge ${LV_CLS[p.level || "ok"]}">${esc(LV_TXT[p.level || "ok"])}</span></td></tr>`;
  const ev = [...c.changes.map((x) => ({ ...x, kind: "commit" })), ...c.notes.map((x) => ({ ...x, kind: "note" }))].sort((a, b) => b.at - a.at);
  const evRow = (x) => x.kind === "note"
    ? `<tr><td class="nowrap">${ago(x.at)}</td><td>${esc(names[x.project] || x.project)}</td><td class="mono">${esc(x.branch || "")}</td>
        <td><span class="badge ${AGENT_CLS[x.agent] ?? ""}">${esc(x.agent || "—")}</span></td><td><b>note</b> · ${esc(x.text)}</td><td></td></tr>`
    : `<tr><td class="nowrap">${ago(x.at)}</td><td>${esc(names[x.project] || x.project)}</td><td class="mono cut">${esc(x.branch)}</td>
        <td><span class="badge ${AGENT_CLS[x.agent] ?? ""}">${esc(x.agent)}</span></td>
        <td><span class="mono faint">${esc(x.hash.slice(0, 7))}</span> ${x.merge ? '<span class="faint">fusion</span> ' : ""}${esc(x.subject)}</td>
        <td class="r faint" title="${esc(x.areas || "")}">${int(x.files)}</td></tr>`;
  const projOpts = Object.entries(names).map(([id, n]) => `<option value="${esc(id)}">${esc(n)}</option>`).join("");
  $("#v-body", el).outerHTML = `
    ${kpis([["Bloquants", int(d.counts.bad), "mauvaise branche, base suivie par git…", d.counts.bad ? "neg" : ""],
      ["À faire", int(d.counts.warn), "serveur à relancer, retard sur l'amont", d.counts.warn ? "warn" : ""],
      [`Commits ${c.days} j`, int(c.n), agents], ["Notes des agents", int(c.notes.length), `${c.days} derniers jours`]])}
    <div class="note note-info">Mode d'emploi des agents : <a href="/api/handbook" target="_blank" rel="noopener" class="mono">ECOSYSTEM.md</a>
      (régénéré toutes les 5 min et à chaque note ; ${c.handbook_mtime ? "dernière écriture " + ago(c.handbook_mtime) : "pas encore écrit"}).
      Chaque dépôt porte un bloc <span class="mono">HORACLE-ECOSYSTEM</span> dans son CLAUDE.md / GEMINI.md qui y renvoie
      (<span class="mono">scripts/agent_rules.py push</span>).</div>
    ${card("Branches", table(["Projet", "Branche servie", "Actuelle", ">Non committés", "Travail hors branche servie", "Worktrees", "État"], P.map(branchRow)),
      { tag: "services.toml · branch", actions: btn("Relire les dépôts", { act: "changes-refresh" }) })}
    ${card("Écarts", issues.length ? `<ul class="list">${issues.map((i) => `<li><span class="badge ${LV_CLS[i.level]}">${esc(LV_TXT[i.level])}</span> <b>${esc(i.who)}</b> · ${esc(i.msg)}${i.fix ? `<div class="meta">→ ${esc(i.fix)}</div>` : ""}</li>`).join("")}</ul>` : '<div class="empty">Aucun écart.</div>',
      { tag: "à corriger dans la session du projet" })}
    ${card("Noter une modification", `<form id="note-form" class="note-form">
      <select class="input" name="project">${projOpts}</select>
      <input class="input" name="branch" placeholder="branche (facultatif)">
      <input class="input grow" name="text" placeholder="Ce qui a changé et ce que les autres agents doivent savoir" required maxlength="2000">
      <button class="btn" type="submit">Noter</button></form>`, { tag: "POST /api/changes/note · MCP log_change" })}
    ${card("Journal", `<div class="j-filter"><select class="input" id="j-proj"><option value="">Tous les projets</option>${projOpts}</select>
      <select class="input" id="j-agent"><option value="">Tous les agents</option>${Object.keys(c.by_agent).map((a) => `<option>${esc(a)}</option>`).join("")}<option value="note">notes</option></select></div>
      <div id="j-rows">${table(["Quand", "Projet", "Branche", "Agent", "Modification", ">Fichiers"], ev.slice(0, 120).map(evRow), "Rien sur la période.")}</div>`,
      { tag: "git log --branches de chaque dépôt · agent = trailer Co-Authored-By" })}`;
  const filt = () => {
    const pj = $("#j-proj").value, ag = $("#j-agent").value;
    const rows = ev.filter((x) => (!pj || x.project === pj) && (!ag || (ag === "note" ? x.kind === "note" : x.agent === ag)));
    $("#j-rows").innerHTML = table(["Quand", "Projet", "Branche", "Agent", "Modification", ">Fichiers"], rows.slice(0, 200).map(evRow), "Rien pour ce filtre.");
  };
  $("#j-proj").onchange = filt;
  $("#j-agent").onchange = filt;
  $("#note-form").onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      await post("/api/changes/note", { project: f.get("project"), branch: f.get("branch"), text: f.get("text"), agent: "utilisateur" });
      toast("Note ajoutée à ECOSYSTEM.md");
      render();
    } catch (err) { toast(err.message, true); }
  };
};

// ── Réglages (roue crantée de la barre) : apparence, variables, surveillance ─────────────────────────────────
const THEMES = [["auto", "Auto (8h–19h)", "blanc de 8h à 19h, sombre de 19h à 8h"],
  ["blanc", "Blanc", "noir sur blanc, forcé jour et nuit"],
  ["gris", "Gris", "gris anthracite, contraste doux"],
  ["noir", "Noir", "fond noir, forcé jour et nuit"]];
const START_PAGES = [["overview", "Dashboard"], ["perso/agenda", "Perso › Agenda"], ["macro/analyses", "Macro Research › Ce matin"], ["macro/theses", "Macro Research › Thèses"], ["trading/desk", "Trading › Desk"], ["trading/track", "Trading › Comptes live"],
  ["investissement/capitalis", "Investissement › Capitalis"], ["perso/activity", "Perso › Productivité"]];
const lsGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch { return d; } };
const lsSet = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* navigation privée */ } };

VIEWS.general = async (el) => {
  const theme = (window.HoracleTheme && window.HoracleTheme.get()) || "auto";
  const start = lsGet("horacle.start", "overview");
  const ttl = +lsGet("horacle.cacheTtl", "30");
  el.innerHTML = `<div class="grid-2">
    ${card("Thème", `<div class="theme-pick">${THEMES.map(([k, n, sub]) => `
      <button class="theme-opt ${k === theme ? "on" : ""}" data-theme="${k}" type="button">
        <span class="theme-sw theme-sw-${k}"><i></i><i></i><i></i></span><b>${esc(n)}</b><span class="muted">${esc(sub)}</span></button>`).join("")}</div>
      <div class="muted" style="margin-top:12px">Gardé dans ce navigateur. Les couleurs de signal (bleu positif, rouge négatif, ambre à surveiller) ne changent pas de sens.</div>`, { tag: "apparence" })}
    ${card("Navigation", `<form id="gen-form" class="set-form">
      <label class="set-row"><span><b>Page d'accueil</b><span class="muted">ouverte quand l'adresse n'a pas d'ancre</span></span>
        <select class="input" name="start">${START_PAGES.map(([k, n]) => `<option value="${k}" ${k === start ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
      <label class="set-row"><span><b>Cache des lectures</b><span class="muted">une vue relue dans ce délai ne refait pas l'appel ; 0 = toujours relire</span></span>
        <span class="set-val"><input class="input mono" type="number" name="ttl" min="0" max="300" value="${ttl}"> s</span></label>
      <div class="set-foot"><button class="btn btn-sm" type="submit">Enregistrer</button></div>
    </form>
    <div class="muted" style="margin-top:12px">Raccourcis : chiffres 1 à 7 pour les sections, <span class="mono">,</span> pour les réglages, <span class="mono">r</span> pour relire la vue.</div>`, { tag: "ce navigateur" })}
  </div>`;
  el.querySelectorAll(".theme-opt").forEach((b) => b.addEventListener("click", () => {
    window.HoracleTheme && window.HoracleTheme.set(b.dataset.theme);
    el.querySelectorAll(".theme-opt").forEach((x) => x.classList.toggle("on", x === b));
  }));
  $("#gen-form", el).onsubmit = (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    lsSet("horacle.start", f.get("start") === "overview" ? null : f.get("start"));
    const t = Math.max(0, Math.min(300, +f.get("ttl") || 0));
    lsSet("horacle.cacheTtl", t === 30 ? null : String(t));
    API.ttl = t * 1000;
    toast("Réglages du navigateur enregistrés");
  };
};

VIEWS.variables = async (el) => {
  el.innerHTML = `<div class="skeleton">Lecture des variables…</div>`;
  const d = await api("/api/settings?refresh=1");
  const groups = [...new Set(d.items.map((x) => x.group))];
  const fmt = (x, v) => (x.kind === "hours" ? (v || []).join(", ") : v);
  const row = (x) => `<label class="set-row ${x.overridden ? "set-mod" : ""}"><span><b>${esc(x.label)}</b>${x.help ? `<span class="muted">${esc(x.help)}</span>` : ""}
      <span class="faint">défaut ${esc(fmt(x, x.default))}${x.unit ? " " + esc(x.unit) : ""}${x.kind !== "hours" ? ` · ${x.min} à ${x.max}` : ""}</span></span>
    <span class="set-val">${x.kind === "hours"
      ? `<input class="input mono" name="${esc(x.key)}" value="${esc(fmt(x, x.value))}" pattern="[0-9 ,;]+" title="heures séparées par des virgules">`
      : `<input class="input mono" type="number" name="${esc(x.key)}" min="${x.min}" max="${x.max}" value="${esc(x.value)}">`}
      ${x.unit ? `<span class="muted">${esc(x.unit)}</span>` : ""}
      ${x.overridden ? `<button type="button" class="btn btn-ghost btn-sm" data-reset="${esc(x.key)}" title="revenir au défaut">défaut</button>` : ""}</span></label>`;
  el.innerHTML = `${(d.errors || []).length ? `<div class="note note-bad">Valeurs enregistrées ignorées : ${d.errors.map(esc).join(" ; ")}</div>` : ""}
    <form id="var-form">${groups.map((g) => card(g, `<div class="set-form">${d.items.filter((x) => x.group === g).map(row).join("")}</div>`)).join("")}
    <div class="set-foot"><span class="muted">Appliqué tout de suite, sans redémarrage ; écrit dans <span class="mono">${esc(d.path.replace(/^\/Users\/[^/]+/, "~"))}</span>. Les commandes, chemins et seuils de doctrine ne se règlent pas ici.</span>
      <button class="btn btn-sm" type="submit">Enregistrer</button></div></form>`;
  const send = async (changes) => {
    try { await post("/api/settings", changes); toast("Variables enregistrées"); render({ refresh: true }); }
    catch (err) { toast(err.message, true); }
  };
  el.querySelectorAll("[data-reset]").forEach((b) => b.addEventListener("click", () => send({ [b.dataset.reset]: null })));
  $("#var-form", el).onsubmit = (e) => {
    e.preventDefault();
    const f = new FormData(e.target), changes = {};
    for (const x of d.items) {
      const raw = String(f.get(x.key) ?? "").trim();
      if (raw === String(fmt(x, x.value))) continue;
      changes[x.key] = x.kind === "hours" ? raw : Number(raw);
    }
    if (!Object.keys(changes).length) { toast("Rien à enregistrer"); return; }
    send(changes);
  };
};

VIEWS.surveillance = async (el, opts = {}) => {
  el.innerHTML = `<div id="sv-kpis" class="skeleton">Lecture de l'état…</div><div id="sv-journal"></div>`;
  const [fr, bk, rf, dr] = await Promise.all([api("/api/freshness").catch(() => null), api("/api/backups").catch(() => null),
    api("/api/refresh").catch(() => null), api("/api/drift").catch(() => null)]);
  const c = (S.eco && S.eco.counts) || {};
  const total = Object.values(c).reduce((a, b) => a + b, 0);
  const up = (c.up || 0) + (c.idle || 0);
  const bkLate = bk ? bk.databases.filter((x) => x.exists && (!x.last || x.last.stale)).length : null;
  const lastRun = rf && rf.runs && rf.runs[0];
  const cnt = (x) => (Array.isArray(x) ? x.length : +x || 0);
  const nCrit = fr ? cnt(fr.critical) : 0, nWarn = fr ? cnt(fr.warnings) : 0;
  const k = [
    ["Services", `${up}/${total}`, c.down ? `${c.down} arrêté${c.down > 1 ? "s" : ""}${c.degraded ? ` · ${c.degraded} dégradé` : ""}` : c.degraded ? `${c.degraded} dégradé` : "tous en ligne", c.down ? "neg" : c.degraded ? "warn" : ""],
    ["Fraîcheur des données", fr ? (nCrit ? `${nCrit} critique${nCrit > 1 ? "s" : ""}` : nWarn ? `${nWarn} à surveiller` : "à jour") : "—",
      fr ? `${fr.n_sources} sources · contrôle toutes les ${Math.round(fr.every_s / 60)} min` : "garde indisponible", nCrit ? "neg" : nWarn ? "warn" : ""],
    ["Sauvegardes", bk ? (bkLate ? `${bkLate} en retard` : "à jour") : "—", bk ? `${bk.databases.length} bases · ${bytes(bk.total_bytes)}` : "", bkLate ? "warn" : ""],
    ["Prochaine actualisation", rf ? esc((rf.next || "").slice(11) || "—") : "—", rf ? `créneaux ${rf.hours.map((h) => `${h} h`).join(", ")}${lastRun ? ` · dernier : ${esc(lastRun.detail)}` : ""}` : "", rf && rf.launchd && !rf.launchd.loaded ? "neg" : ""],
    ["Écarts de code", dr ? (dr.counts.bad ? `${dr.counts.bad} bloquant` : dr.counts.warn ? `${dr.counts.warn} à faire` : "aucun") : "—", "branche servie, serveur à relancer", dr && dr.counts.bad ? "neg" : dr && dr.counts.warn ? "warn" : ""],
  ];
  const box = $("#sv-kpis", el);
  if (!box) return;
  box.className = "";
  box.innerHTML = `${kpis(k)}<div class="muted" style="margin:8px 0 18px">Seuils et intervalles dans <a href="#reglages/variables">Variables</a>, branches et écarts dans <a href="#reglages/code">Code</a>.</div>`;
  await VIEWS.journal($("#sv-journal", el), opts);
};

// VPS : un seul onglet de Trading, ses cinq vues en sous-navigation (#trading/vps/<vue>)
VIEWS.vps = async (el, opts = {}) => {
  const want = location.hash.slice(1).split("/")[2];
  const sub = VPS_TABS.includes(want) ? want : (VPS_TABS.includes(S.vpsTab) ? S.vpsTab : VPS_TABS[0]);
  S.vpsTab = sub;
  let box = $("#vps-sub", el);
  if (!box || $(".seg-nav", el)?.dataset.on !== sub) {
    el.innerHTML = `<nav class="seg-nav" data-on="${sub}">${VPS_TABS.map((x) => `<a href="#trading/vps/${x}" class="${x === sub ? "on" : ""}">${esc(PART_TITLE[x])}</a>`).join("")}</nav>
      <div id="vps-sub"></div>`;
    box = $("#vps-sub", el);
  }
  await VIEWS[sub](box, opts);
};

// ── ligne d'état : une seule ligne de pastilles par page ───────────────────────────────────────────────────
// État global (données périmées, positions VPS, alertes nouvelles) et état de la page (posé par la vue avec
// setPageStatus). Une pastille qui a un détail l'ouvre sous la ligne ; une pastille qui a une adresse y mène.
// Rien d'affiché quand tout va bien : la ligne disparaît.
S.stGlobal = {};
S.stPage = [];
S.stOpen = null;
function stPill(p) {
  const on = S.stOpen === p.key;
  const inner = `<span class="st-dot"></span><span class="st-lab">${esc(p.label)}</span>${p.value != null && p.value !== "" ? `<b>${p.value}</b>` : ""}`;
  const cls = `st-pill ${p.tone || ""}${on ? " on" : ""}`;
  const title = p.title ? ` title="${esc(p.title)}"` : "";
  if (p.detail) return `<button class="${cls}" data-act="st-open" data-key="${esc(p.key)}"${title}>${inner}<i>${on ? "fermer" : "détail"}</i></button>`;
  if (p.href) return `<a class="${cls}" href="${esc(p.href)}"${title}>${inner}</a>`;
  return `<span class="${cls}"${title}>${inner}</span>`;
}
function paintStatus() {
  const host = $("#st-line");
  if (!host) return;
  const pills = [...S.stPage, ...Object.values(S.stGlobal).filter(Boolean)];
  if (S.stOpen && !pills.some((p) => p.key === S.stOpen && p.detail)) S.stOpen = null;
  const open = pills.find((p) => p.key === S.stOpen);
  host.hidden = !pills.length;
  setHtml(host, `<div class="st-pills">${pills.map(stPill).join("")}</div>${open ? `<div class="st-detail">${open.detail}</div>` : ""}`);
}
function setPageStatus(pills) { S.stPage = (pills || []).filter(Boolean); paintStatus(); }
const stSlot = () => `<div class="st-line" id="st-line" hidden></div>`;

// Alertes nouvelles : pastille globale, relue toutes les 30 s
async function pollAlertCount() {
  clearTimeout(S.alertCountTimer);
  try {
    const d = await apiFetch("/api/alerts?status=new&limit=1&days=2");
    const n = (d.counts || {}).new || 0;
    S.stGlobal.alerts = n ? { key: "alerts", label: "Alertes nouvelles", value: int(n), tone: "warn", href: "#macro/news" } : null;
    paintStatus();
  } catch { /* orchestrateur en redémarrage */ }
  S.alertCountTimer = setTimeout(pollAlertCount, 30000);
}

// ── Aujourd'hui : 4 blocs en 2 colonnes (Productivité, VPS, Trading, To-do) ─────────────────────────────
function todayHtml(d) {
  if (!d || d.ok === false) return `<div class="note note-bad">Aujourd'hui indisponible : ${esc((d && d.error) || "—")}</div>`;
  const db = d.dashboard || {};
  const prod = db.productivity || {};
  const vpsB = db.vps || {};
  const tr = db.trading || {};
  const todo = db.todo || {};

  // 1. Bloc Productivité Daily & Weekly
  const dy = prod.daily || {};
  const wk = prod.weekly || {};
  const wDays = wk.days || [];
  const maxD = Math.max(1800, ...wDays.map((x) => (x.value_s || 0) + (x.waste_s || 0)));
  const miniBars = wDays.length ? `<div class="td-mini-bars">${wDays.map((x) => {
    const hv = Math.round(((x.value_s || 0) / maxD) * 100);
    const hw = Math.round(((x.waste_s || 0) / maxD) * 100);
    return `<div class="td-mini-bar" title="${esc(`${x.day} · Value ${actDur(x.value_s)} · Waste ${actDur(x.waste_s)} · ${x.commits} commit(s)`)}">
      ${hw ? `<i style="height:${hw}%;background:var(--neg)"></i>` : ""}
      ${hv ? `<i style="height:${hv}%;background:var(--ink)"></i>` : ""}
    </div>`;
  }).join("")}</div>` : "";
  const topProjs = (dy.top_projects || []).map((p) => `${p.name} ${actDur(p.total_s)}`).join(" · ");
  const prodBody = prod.ok === false
    ? `<div class="note note-warn">${esc(prod.error || "Indisponible")}</div>`
    : `<div class="td-prod-split">
        <div class="td-prod-col">
          <div class="td-prod-lbl"><span>Daily · aujourd'hui</span><span>Ratio <b>${dy.value_ratio != null ? pct(dy.value_ratio, 0) : "—"}</b></span></div>
          <div class="td-prod-big">${esc(actDur(dy.value_s))} <span class="muted" style="font-size:12px;font-weight:400">value</span></div>
          <div class="td-prod-kv">Deep Work <b>${esc(actDur(dy.deep_work_s))}</b> · Waste <b>${esc(actDur(dy.waste_s))}</b></div>
          <div class="td-prod-kv">Commits <b>${int(dy.commits)}</b> · Livrables <b>${int(dy.deliverables_count)}</b></div>
        </div>
        <div class="td-prod-col">
          <div class="td-prod-lbl"><span>Weekly · 7 jours</span><span>Ratio <b>${wk.value_ratio != null ? pct(wk.value_ratio, 0) : "—"}</b></span></div>
          <div class="td-prod-big">${esc(actDur(wk.value_s))} <span class="muted" style="font-size:12px;font-weight:400">value</span></div>
          <div class="td-prod-kv">Deep Work <b>${esc(actDur(wk.deep_work_s))}</b> · Commits <b>${int(wk.commits)}</b> · Streak <b>${int(wk.streak_days)}j</b></div>
          ${miniBars}
        </div>
      </div>
      <div class="td-foot"><span>${topProjs ? `Actif aujourd'hui : ${esc(topProjs)}` : "En attente d'activité mesurée"}</span><a href="#perso/productivite">Détails →</a></div>`;

  // 2. Bloc Statut des VPS
  const vpsNodes = vpsB.nodes || [];
  const vpsRows = vpsNodes.map((n) => {
    const stCls = n.ok === true ? "pos" : (n.ok === false ? "neg" : "warn");
    const stTxt = n.ok === true ? "En ligne" : (n.ok === false ? "Hors ligne" : "En attente");
    const temps = [n.cpu_temp_c != null ? `CPU ${num(n.cpu_temp_c, 0)}°C` : "", n.ssd_temp_c != null ? `SSD ${num(n.ssd_temp_c, 0)}°C` : ""].filter(Boolean).join(" · ");
    return `<div class="td-vps-row">
      <div>
        <div><b>${esc(n.label)}</b> <span class="muted mono" style="font-size:11px">${esc(n.host || "")}</span></div>
        <div class="td-vps-meta">${n.ok === false ? esc(n.error || "injoignable") : `MT5 ${int(n.online_accounts)}/${int(n.accounts_count)} · ${int(n.positions_count)} pos.${temps ? ` · ${temps}` : ""}`}</div>
      </div>
      <div style="text-align:right">
        <span class="badge ${stCls}">${stTxt}</span>
        <div class="td-vps-meta">${n.checked_at ? esc(ago(n.checked_at)) : "—"}</div>
      </div>
    </div>`;
  }).join("");
  const vpsBody = vpsB.ok === false
    ? `<div class="note note-warn">${esc(vpsB.error || "Indisponible")}</div>`
    : `${vpsNodes.length ? `<div class="td-vps-list">${vpsRows}</div>` : '<div class="empty">Aucun nœud VPS configuré.</div>'}
       <div class="td-foot"><span>${vpsB.jobs_active ? `${int(vpsB.jobs_active)} job(s) backtest en cours` : "Aucun backtest en file"}</span><a href="#account/vps">Console VPS →</a></div>`;

  // 3. Bloc Comptes de trading & positions en cours
  const accs = tr.accounts || [];
  const pos = tr.open_positions || [];
  const accTbl = accs.length
    ? `<table class="td-tbl"><thead><tr><th>Compte</th><th>État</th><th class="r">Équité</th><th class="r">P&amp;L</th><th class="r">Pos.</th></tr></thead>
      <tbody>${accs.map((a) => {
        const ret = a.return_pct != null ? ` (${a.return_pct >= 0 ? "+" : ""}${num(a.return_pct, 1)}%)` : "";
        const ftBadge = a.ftmo_status && a.ftmo_status !== "ok" ? ` <span class="badge ${a.ftmo_status === "warn" ? "warn" : "neg"}">FTMO</span>` : "";
        return `<tr>
          <td><b>${esc(a.label)}</b>${ftBadge}</td>
          <td><span class="badge ${a.online ? "pos" : "warn"}">${a.online ? "En ligne" : "Fermé"}</span></td>
          <td class="r">${num(a.equity, 0)} <span class="muted">${esc(a.currency)}</span></td>
          <td class="r ${sign(a.net_profit)}">${a.net_profit >= 0 ? "+" : ""}${num(a.net_profit, 0)}${esc(ret)}</td>
          <td class="r">${int(a.positions_count)}</td>
        </tr>`;
      }).join("")}</tbody></table>`
    : '<div class="empty">Aucun compte configuré.</div>';
  const posHtml = pos.length
    ? `<div class="td-subsec">Positions en cours (${int(pos.length)})</div>
       <table class="td-tbl"><thead><tr><th>Symbole</th><th>Sens</th><th class="r">Lots</th><th>Compte · EA</th><th class="r">P&amp;L</th></tr></thead>
       <tbody>${pos.slice(0, 5).map((p) => `<tr>
         <td><b>${esc(p.symbol)}</b></td>
         <td><span class="badge ${/buy/i.test(p.type) ? "pos" : "neg"}">${esc(p.type)}</span></td>
         <td class="r">${num(p.volume, 2)}</td>
         <td class="muted">${esc(p.account_label)} · ${esc(p.strategy_name || "—")}</td>
         <td class="r ${sign(p.profit)}">${p.profit >= 0 ? "+" : ""}${num(p.profit, 2)}</td>
       </tr>`).join("")}</tbody></table>`
    : `<div class="td-foot"><span>Aucune position ouverte sur les comptes</span><span></span></div>`;
  const trBody = tr.ok === false
    ? `<div class="note note-warn">${esc(tr.error || "Indisponible")}</div>`
    : `${accTbl}${posHtml}`;

  // 4. Bloc To-do liste
  const tItems = todo.items || [];
  const tCounts = todo.counts || {};
  const todoList = tItems.length
    ? `<ul class="td-list">${tItems.map((x) => {
        const cls = x.overdue ? "neg" : (x.due_today || x.quadrant === "Q1" ? "warn" : "");
        const when = x.overdue ? `retard ${x.due_date}` : (x.due_today ? "aujourd'hui" : (x.due_date || ""));
        const meta = [x.quadrant, x.context, when].filter(Boolean).join(" · ");
        return `<li class="td-it ${cls}">
          <div style="min-width:0"><a class="td-title" href="#perso/taches">${esc(x.title)}</a><div class="td-detail">${esc(meta)}</div></div>
          <span class="td-acts">${btn("Faite", { act: "td-task-done", id: x.id }, "btn-ghost btn-xs")}</span>
        </li>`;
      }).join("")}</ul>`
    : '<div class="empty" style="padding:10px 0">Aucune tâche prioritaire en attente.</div>';
  const todoBody = todo.ok === false
    ? `<div class="note note-warn">${esc(todo.error || "Indisponible")}</div>`
    : `${todoList}
       <form class="td-todo-add" id="td-todo-form">
         <input class="input" name="title" placeholder="Ajouter une tâche…" autocomplete="off" style="flex:1">
         <select class="input" name="quadrant" style="width:auto"><option value="Q1">Q1</option><option value="Q2" selected>Q2</option></select>
         <button class="btn btn-sm" type="submit">+</button>
       </form>
       <div class="td-foot">
         <span>${int(tCounts.open)} ouverte(s) · ${int(tCounts.overdue)} en retard · ${int(tCounts.inbox)} inbox${todo.learn_due ? ` · <a href="#learning/apprendre">${int(todo.learn_due)} carte(s)</a>` : ""}</span>
         <a href="#perso/taches">Toutes les tâches →</a>
       </div>`;

  const sumLine = [
    prod.ok ? `Value ${dy.value_ratio != null ? pct(dy.value_ratio, 0) : "—"} (${actDur(dy.value_s)})` : "",
    vpsB.ok ? `VPS ${int(vpsB.online_nodes)}/${int(vpsB.total_nodes)}` : "",
    tr.ok ? `${int(tr.open_positions_count)} position(s)` : "",
    todo.ok ? `${int(tCounts.open)} tâche(s)` : "",
  ].filter(Boolean).join(" · ");

  return `<div class="block-head"><h3>Aujourd'hui</h3><span class="muted">${esc(sumLine || d.today || "")}</span>
      <span class="refresh-state">${btn("Relire", { act: "td-reload" }, "btn-ghost btn-sm")}</span></div>
    <div class="td-2x2">
      <section class="td-card"><div class="td-card-head"><h4>Productivité · Daily &amp; Weekly</h4><a href="#perso/productivite">Productivité</a></div>${prodBody}</section>
      <section class="td-card"><div class="td-card-head"><h4>Statut des VPS</h4><a href="#account/vps">${int(vpsB.online_nodes)}/${int(vpsB.total_nodes)} en ligne</a></div>${vpsBody}</section>
      <section class="td-card"><div class="td-card-head"><h4>Comptes de trading &amp; positions</h4><a href="#account/track">${int(tr.online_count)}/${int(tr.accounts_count)} en ligne</a></div>${trBody}</section>
      <section class="td-card"><div class="td-card-head"><h4>To-do liste</h4><a href="#perso/taches">${int(tCounts.open)} ouverte(s)</a></div>${todoBody}</section>
    </div>`;
}
async function loadToday(el) {
  const host = $("#ov-today", el || document);
  if (!host) return;
  const d = await apiFetch("/api/today").catch((e) => ({ ok: false, error: e.message }));
  setHtml(host, todayHtml(d));
  const form = $("#td-todo-form", host);
  if (form) {
    form.onsubmit = async (e) => {
      e.preventDefault();
      const title = (form.title.value || "").trim();
      if (!title) return;
      try {
        await post("/api/perso/tasks", { title, quadrant: form.quadrant.value || "Q2", due_date: d.today || null });
        form.title.value = "";
        toast("Tâche ajoutée");
        loadToday(el);
      } catch (err) { toast(err.message, true); }
    };
  }
}

// ── Recherche › Alertes : boîte d'alertes (nouvelle, lue, traitée) ────────────────────────────────────────
const AL = { status: "open" };
const AL_FILTERS = [["open", "À traiter"], ["new", "Nouvelles"], ["read", "Lues"], ["done", "Traitées"], ["all", "Toutes"]];
const AL_BADGE = { new: ["nouvelle", "warn"], read: ["lue", ""], done: ["traitée", "ink"] };
function alItem(x) {
  const [lab, cls] = AL_BADGE[x.status] || [x.status, ""];
  const dt = x.data;
  const data = dt && dt.actual != null ? `<span class="lv-data">publié <b>${lvVal(dt.actual, dt.unit)}</b>${dt.forecast != null ? ` · consensus ${lvVal(dt.forecast, dt.unit)}` : ""} ${lvSurp(dt.surprise, dt.unit)}</span>` : "";
  return `<li class="lv-it al-it ${esc(x.status)}">
    <span class="lv-t" title="${esc(x.ts ? new Date(x.ts * 1000).toLocaleString("fr-FR") : "")}">${lvTime(x.ts)}<div class="faint">${esc(x.ts ? new Date(x.ts * 1000).toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" }) : "")}</div></span>
    <div class="lv-main"><div class="lv-title">${link(x.url, esc(x.title))}</div>
      <div class="lv-meta"><span class="badge ${cls}">${esc(lab)}</span><span class="lv-src ${x.kind === "squawk" ? "sq" : ""}">${esc(x.source || "")}</span>${(x.tags || []).map((t) => `<span class="lv-tag">${esc(t)}</span>`).join("")}${data}</div></div>
    <span class="al-acts">${x.status === "new" ? btn("Lue", { act: "al-mark", ids: x.id, status: "read" }, "btn-ghost btn-xs") : ""}
      ${x.status !== "done" ? btn("Traitée", { act: "al-mark", ids: x.id, status: "done" }, "btn-ghost btn-xs") : btn("Rouvrir", { act: "al-mark", ids: x.id, status: "read" }, "btn-ghost btn-xs")}</span></li>`;
}
VIEWS.alertes = async (el) => {
  if (!$("#al-body", el)) el.innerHTML = `<div id="al-body" class="skeleton">Lecture de la boîte d'alertes…</div>`;
  const d = await apiFetch(`/api/alerts?status=${AL.status}&limit=300&days=14`).catch((e) => ({ ok: false, error: e.message }));
  const body = $("#al-body", el);
  if (!body) return;
  body.className = "";
  if (d.ok === false) { body.innerHTML = failed(d, "Boîte d'alertes"); return; }
  const c = d.counts || {};
  setPageStatus([{ key: "al-rules", label: "Règles", value: "Réglages › Alertes", href: "#reglages/alert_rules" },
    { key: "al-every", label: "Relevé", value: `toutes les ${int(d.every_s)} s` }]);
  setHtml(body, `${kpis([["Nouvelles", int(c.new), "14 derniers jours", c.new ? "warn" : ""], ["Lues", int(c.read), "à traiter ou à classer"],
      ["Traitées", int(c.done), "classées"]], "kpi-grid-3")}
    <div class="seg-row"><div class="seg">${AL_FILTERS.map(([k, l]) => `<button data-act="al-filter" data-status="${k}" class="${AL.status === k ? "on" : ""}">${esc(l)}</button>`).join("")}</div>
      <span>${c.new ? btn("Tout marquer lu", { act: "al-mark-all", status: "read", where: "new" }, "btn-ghost btn-sm") : ""}
        ${btn("Classer les lues", { act: "al-mark-all", status: "done", where: "read" }, "btn-ghost btn-sm")}
        ${btn("Relever maintenant", { act: "al-collect" }, "btn btn-sm")}</span></div>
    ${card(`${AL_FILTERS.find(([k]) => k === AL.status)[1]} · ${int(d.items.length)}`, d.items.length ? `<ul class="lv-list al-list">${d.items.map(alItem).join("")}</ul>` : `<div class="empty">Rien dans ce filtre.</div>`,
      { tag: "squawk, presse du Hub, données à fort impact · règles réglables" })}`);
};

// ── Réglages › Alertes : règles de mots-clés et sources ───────────────────────────────────────────────────
VIEWS.alert_rules = async (el) => {
  const d = await apiFetch("/api/alerts/rules").catch((e) => ({ ok: false, error: e.message }));
  if (d.ok === false) { el.innerHTML = failed(d, "Règles d'alerte"); return; }
  S.alRules = d.rules.map((r) => ({ ...r }));
  const paint = () => {
    el.innerHTML = `<div class="note note-info">Une annonce du squawk ou de la presse devient une alerte quand son titre répond à une règle active (expression régulière, sans tenir compte de la casse). Les modifications valent tout de suite, sans redémarrage. ${d.custom ? "Règles personnalisées en vigueur." : "Règles par défaut en vigueur."}</div>
      ${card("Sources", `<div class="ar-src">${Object.entries(d.source_labels).map(([k, l]) => `<label><input type="checkbox" data-src="${esc(k)}" ${d.sources[k] ? "checked" : ""}> ${esc(l)}</label>`).join("")}</div>`, { tag: "ce qui peut créer une alerte" })}
      ${card("Règles", `<div class="tbl-wrap"><table class="tbl ar-tbl"><thead><tr><th>Active</th><th>Étiquette</th><th>Motif</th><th></th></tr></thead><tbody>
        ${S.alRules.map((r, i) => `<tr data-i="${i}"><td><input type="checkbox" data-f="on" ${r.on ? "checked" : ""}></td>
          <td><input class="input" data-f="label" value="${esc(r.label)}" maxlength="40"></td>
          <td><input class="input mono" data-f="pattern" value="${esc(r.pattern)}" maxlength="300"></td>
          <td>${btn("Retirer", { act: "ar-del", i }, "btn-ghost btn-xs")}</td></tr>`).join("")}</tbody></table></div>
        <div class="ar-bar">${btn("Ajouter une règle", { act: "ar-add" }, "btn-ghost btn-sm")}<span style="flex:1"></span>
          ${d.custom ? btn("Rétablir le défaut", { act: "ar-reset" }, "btn-ghost btn-sm") : ""}${btn("Enregistrer", { act: "ar-save" }, "btn btn-sm")}</div>`, { tag: `${int(S.alRules.length)} règles · ${int(S.alRules.filter((r) => r.on).length)} actives` })}
      ${card("Essai", `<div class="ar-try"><input class="input" id="ar-try" placeholder="Coller un titre, par exemple : FED HOLDS RATES STEADY, POWELL SAYS…"><div id="ar-try-out" class="muted">Les règles ci-dessus, appliquées par le navigateur (même motif, moteur JavaScript).</div></div>`)}`;
    const sync = () => el.querySelectorAll(".ar-tbl tr[data-i]").forEach((tr) => {
      const r = S.alRules[+tr.dataset.i];
      tr.querySelectorAll("[data-f]").forEach((inp) => { r[inp.dataset.f] = inp.type === "checkbox" ? inp.checked : inp.value; });
    });
    el.oninput = (e) => {
      if (e.target.closest(".ar-tbl")) sync();
      const q = $("#ar-try", el)?.value || "";
      const out = $("#ar-try-out", el);
      if (!q || !out) return;
      const hits = S.alRules.filter((r) => r.on).filter((r) => { try { return new RegExp(r.pattern, "i").test(q); } catch { return false; } });
      out.innerHTML = hits.length ? `Alerte : ${hits.map((r) => `<span class="lv-tag">${esc(r.label)}</span>`).join(" ")}` : "Aucune règle ne répond : pas d'alerte.";
    };
    el.onchange = (e) => { if (e.target.closest(".ar-tbl")) sync(); };
  };
  S.alRulesPaint = paint;
  S.alRulesEl = el;
  S.alSources = () => Object.fromEntries([...el.querySelectorAll("[data-src]")].map((x) => [x.dataset.src, x.checked]));
  paint();
};

// ── Macro › Bilan : chaque thèse face au cours à son terme ────────────────────────────────────────────────
const SC_OUT = { juste: "pos", faux: "neg", neutre: "", "en cours": "warn", "sans cours au terme": "" };
function scTally(rows, label) {
  return table([label, ">Jugées", ">Justes", ">Fausses", ">Neutres", ">En cours", ">Taux de réussite"], rows.map((t) => `<tr>
    <td><b>${esc(String(t.key).replace(/_/g, " "))}</b></td><td class="r">${int(t.judged)}</td><td class="r pos">${int(t.juste)}</td>
    <td class="r neg">${int(t.faux)}</td><td class="r">${int(t.neutre)}</td><td class="r">${int(t.en_cours)}</td>
    <td class="r"><b>${t.hit_rate == null ? "—" : pct(t.hit_rate, 0)}</b></td></tr>`), "Aucune analyse jugeable.");
}
async function scorecardView(el, nav) {
  el.innerHTML = `${nav("")}<div id="sc-body" class="skeleton">Lecture des analyses et des cours…</div>`;
  const d = await apiFetch("/api/scorecard").catch((e) => ({ ok: false, error: e.message }));
  const body = $("#sc-body", el);
  if (!body) return;
  body.className = "";
  if (d.ok === false) { body.innerHTML = failed(d, "Bilan des analyses"); return; }
  const open = d.rows.filter((r) => r.outcome === "en cours").length;
  const W = d.watch || {};
  const wst = ["confirmed", "invalidated", "expired", "dropped", "open", "pending"];
  const WL = { confirmed: "confirmés", invalidated: "infirmés", expired: "caducs", dropped: "abandonnés", open: "ouverts", pending: "en attente" };
  const mo = d.macro_outcomes || {};
  body.innerHTML = `${kpis([["Taux de réussite", d.hit_rate == null ? "—" : pct(d.hit_rate, 0), `${int(d.n_judged)} analyse${d.n_judged > 1 ? "s" : ""} jugée${d.n_judged > 1 ? "s" : ""} à terme`, d.hit_rate == null ? "" : d.hit_rate >= 0.5 ? "pos" : "neg"],
      ["Analyses suivies", int(d.n), `${int(open)} en cours · thèses et revues avec un sens`],
      ["Terme par défaut", `${int(d.horizon_days)} j`, `sans date d'horizon · <a href="#reglages/variables">réglable</a>`],
      ["Cours relevés", int(d.n_marks), "barre 1d du Hub, une fois par heure"]], "kpi-grid-4")}
    <div class="sc-grid">
      ${card("Par instrument", scTally(d.by_instrument, "Instrument"))}
      ${card("Par horizon", scTally(d.by_horizon, "Horizon"))}
      ${card("Par décision", scTally(d.by_decision, "Décision"), { tag: "NE PAS PRENDRE : juste si le marché est allé contre le sens écarté" })}
      ${card("Par conviction", scTally(d.by_conviction, "Conviction"))}
    </div>
    ${card("Analyses", table(["Jour", "Instrument", "Décision", "Sens", ">Cours", "Terme", ">Mouvement", "Verdict", "Lecture"], d.rows.map((r) => `<tr>
      <td class="nowrap">${esc(r.day)}</td><td><b class="mono">${esc(r.instrument)}</b></td><td>${esc(String(r.decision).replace(/_/g, " ").toLowerCase())}${r.conviction ? `<div class="meta">${esc(r.conviction)}</div>` : ""}</td>
      <td class="${r.direction === "long" ? "pos" : "neg"}">${esc(r.direction)}</td><td class="r nowrap">${num(r.price, 5)}</td>
      <td class="nowrap">${esc(r.horizon)}<div class="meta">${int(r.horizon_days)} j</div></td>
      <td class="r nowrap ${r.move_pct > 0 ? "pos" : r.move_pct < 0 ? "neg" : ""}">${r.move_pct == null ? "—" : `${r.move_pct > 0 ? "+" : ""}${num(r.move_pct, 2)} %`}<div class="meta">${r.mark_day ? `au ${esc(r.mark_day)}` : ""} · neutre ±${num(r.band_pct, 2)} %</div></td>
      <td><span class="badge ${SC_OUT[r.outcome] || ""}">${esc(r.outcome)}</span></td><td class="muted">${esc(r.reading || (r.outcome === "en cours" ? "terme non atteint : mouvement à ce jour" : ""))}</td></tr>`), "Aucune thèse avec un sens et un cours enregistré."), { tag: "mouvement signé par le sens étudié" })}
    <div class="sc-grid">
      ${card("Points de suivi", Object.keys(W).length ? table(["Type", ...wst.map((s) => `>${WL[s]}`)], Object.entries(W).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td>${wst.map((s) => `<td class="r">${int(v[s] || 0)}</td>`).join("")}</tr>`)) : `<div class="empty">Aucun point de suivi.</div>`, { tag: "statuts posés par les analyses suivantes" })}
      ${card("Thèses macro closes", Object.keys(mo).length ? kpis(Object.entries(mo).map(([k, v]) => [k, int(v)])) : `<div class="empty">Aucune thèse macro close pour l'instant.</div>`, { tag: "issue déclarée à la clôture" })}
    </div>
    <details class="sc-rule"><summary>Règle de jugement</summary><ul>
      <li>Seules les thèses et revues qui ont un sens (long ou short) et un cours d'enregistrement sont jugées ; PAS DE THÈSE ne l'est pas.</li>
      <li>Terme : la date d'horizon de l'analyse, à défaut ${int(d.horizon_days)} jours après son enregistrement.</li>
      <li>Cours au terme : le premier cours connu à cette date ou après (relevé quotidien du Hub, cours d'une analyse suivante, cours du jour).</li>
      <li>Zone neutre : la moitié de l'ATR journalier en % (Hub), à défaut ${num(d.neutral_floor, 1)} %.</li>
      <li>PRENDRE et ATTENDRE : justes au-delà de la zone neutre dans le sens annoncé ; avec des niveaux, le premier franchi sur les cours relevés (objectif 1 ou stop) l'emporte.</li>
      <li>NE PAS PRENDRE : refus juste si le marché est allé contre le sens écarté, coûteux s'il est allé dans ce sens.</li>
      <li>Taux de réussite = justes / (justes + fausses). Un comptage, pas une note.</li></ul></details>`;
}

// ── Veille Telegram sur les VPS : le bot répond quand le Mac est fermé ────────────────────────────────────
async function sentinelPaint() {
  const host = $("#vps-sentinel");
  if (!host) return;
  const d = await apiFetch("/api/vps/sentinel").catch((e) => ({ ok: false, error: e.message }));
  if (d.ok === false) { host.innerHTML = card("Veille Telegram sur les VPS", failed(d, "Veille")); return; }
  const age = (s) => (s == null ? "jamais" : s < 90 ? `il y a ${int(s)} s` : `il y a ${int(s / 60)} min`);
  const rows = d.nodes.map((n) => `<tr>
    <td><b>${esc(n.label || n.id)}</b><div class="meta mono">${esc(n.host)}:${int(d.port)} · priorité ${int(n.priority)}</div></td>
    <td>${n.reachable ? `<span class="badge ${n.leader ? "warn" : "ink"}">${n.leader ? "répond au bot" : "en attente"}</span>` : `<span class="badge neg">non installée</span><div class="meta">${esc(n.error || "")}</div>`}</td>
    <td class="muted">${n.reachable ? `Mac ${esc(age((n.beats_age_s || {}).mac))}${Object.entries(n.beats_age_s || {}).filter(([k]) => k !== "mac").map(([k, v]) => ` · ${esc(k)} ${esc(age(v))}`).join("")}` : "—"}</td>
    <td class="muted">${n.reachable ? `${int(n.handled || 0)} réponse(s)${n.last_error ? ` · ${esc(n.last_error)}` : ""}` : ""}</td>
    <td>${n.reachable ? `<a href="${esc(n.mobile_url)}" target="_blank" rel="noopener">page mobile</a>` : ""}</td>
    <td class="nowrap r">${btn(n.reachable ? "Redéployer" : "Installer", { act: "sentinel-deploy", node: n.id }, "btn-ghost btn-xs")}${n.reachable ? btn("Retirer", { act: "sentinel-remove", node: n.id }, "btn-ghost btn-xs") : ""}</td></tr>`);
  host.innerHTML = card("Veille Telegram sur les VPS", `
    <div class="muted" style="font-size:12px;margin-bottom:8px">Le Mac répond au bot tant qu'il est allumé et bat toutes les ${int(d.every_s)} s vers chaque veille (dernier battement ${d.last_beat_at ? esc(ago(d.last_beat_at)) : "jamais"}). Sans battement depuis ${int(d.stale_s)} s, la veille la plus prioritaire prend le bot : /positions, /status, /vps, /help, ouvertures et clôtures. Elle le rend dès que le Mac revient. Liaison Tailscale, jeton partagé, lecture seule.</div>
    ${table(["Nœud", "Veille", "Battements reçus", "Activité", "Téléphone", ">"], rows, "Aucun VPS Windows actif dans le registre.")}
    <div class="muted" style="font-size:12px;margin-top:8px">Page mobile en lecture seule (positions, soldes, infos importantes), servie par chaque veille sur Tailscale : le téléphone doit être dans le même réseau Tailscale. Elle marche Mac fermé. ${btn("Envoyer les liens sur Telegram", { act: "sentinel-links" }, "btn-ghost btn-xs")}</div>`, { tag: "Mac › Honor › OVH" });
}

// ── routage, actions ──────────────────────────────────────────────────────────
// La barre est celle de l'écosystème (design/horacle-ui/horacle.js), identique dans toutes les applications.
// L'orchestrateur n'y ajoute que l'état global, dans son emplacement de droite.
function renderNav() {
  const slot = $(".ho-eco [data-ho-slot]");
  if (slot && !slot.id) { slot.id = "summary"; slot.classList.add("ho-status"); paintServices(); }
}

// Repeint une zone sans la vider à l'écran : une copie inerte de l'ancien contenu reste affichée pendant que la
// vue se recalcule dessous, puis on échange d'un coup. Pas de squelette, pas de saut de défilement, les blocs
// <details> ouverts le restent.
async function softPaint(body, run) {
  if (!body || !body.isConnected || !body.firstElementChild) return run();
  const y = window.scrollY;
  const openDetails = new Set([...body.querySelectorAll("details[open] > summary")].map((x) => x.textContent.trim()));
  const ghost = body.cloneNode(true);
  ghost.removeAttribute("id");
  ghost.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
  ghost.classList.add("soft-ghost");
  ghost.setAttribute("aria-hidden", "true");
  ghost.inert = true;
  body.before(ghost);
  body.classList.add("soft-hidden");
  body.style.top = `${ghost.offsetTop}px`;
  try {
    await run();
  } finally {
    body.querySelectorAll("details > summary").forEach((sm) => { if (openDetails.has(sm.textContent.trim())) sm.parentElement.open = true; });
    body.classList.remove("soft-hidden");
    body.style.top = "";
    ghost.remove();
    window.scrollTo(0, y);
  }
}

// `render()` reconstruit la section seulement quand on en change. Rappelé sur la même section (après une action,
// un formulaire, la touche r), il ne repeint que la vue concernée, en place : la page ne « recharge » plus.
// Changer d'onglet dans une section garde la bannière et l'en-tête et ne peint que le nouvel onglet.
async function render(opts = {}) {
  const gen = S.renderGen = (S.renderGen || 0) + 1;  // une vue quittée ne peint plus son erreur sur la suivante
  const fail = (box, e) => { if (gen === S.renderGen && box) box.innerHTML = `<div class="note note-bad">${esc(e.message)}</div>`; };
  S.timers.forEach((t) => { clearTimeout(t); clearInterval(t); });
  S.timers = [];
  let [id, part, sub] = (location.hash.slice(1) || "overview").split("/");
  if (id === "vps" && !part) part = "vps";
  if (SEC_LEGACY[id]) { if (!part) part = { live: "track", strategies: "edge" }[id]; id = SEC_LEGACY[id]; }
  if (PART_LEGACY[part]) { if (part.startsWith("vps_")) S.vpsTab = part; part = PART_LEGACY[part]; }
  if (PART_LEGACY[id]) { if (id.startsWith("vps_")) S.vpsTab = id; part = PART_LEGACY[id]; id = ALIAS[part]; }
  else if (ALIAS[id]) { part = id; id = ALIAS[id]; }
  if (part && ALIAS[part] && ALIAS[part] !== id) id = ALIAS[part];  // #perso/os → Réglages › Horacle OS
  if (part === "vps" && sub && VPS_TABS.includes(sub)) S.vpsTab = sub;
  const sec = SECTIONS.find((x) => x.id === id) || SECTIONS[0];
  const sameSec = S.tab === sec.id && S.painted === sec.id && !opts.hard;
  if (!sameSec) { S.stPage = []; S.stOpen = null; }
  S.tab = sec.id;
  document.documentElement.dataset.sec = sec.id;  // le Dashboard a ses propres compteurs : la barre ne les répète pas
  renderNav();
  const el = $("#view");
  const actEl = S.actEl && S.actEl.isConnected ? S.actEl : null;
  S.actEl = null;
  if (!sec.parts && !sec.tabs) {
    if (sameSec) { await softPaint(el, async () => { try { await VIEWS.overview(el, opts); } catch (e) { fail(el, e); } }); return; }
    S.painted = sec.id;
    el.className = "";
    void el.offsetWidth; // relance l'animation de fondu
    el.className = "view";
    try { await VIEWS.overview(el, opts); } catch (e) { fail(el, e); }
    return;
  }
  if (sec.tabs) {
    const active = sec.tabs.includes(part) ? part : (S.secTab[sec.id] && sec.tabs.includes(S.secTab[sec.id]) ? S.secTab[sec.id] : sec.tabs[0]);
    const sameTab = sameSec && S.paintedTab === active;
    if (!sameTab) { S.stPage = []; S.stOpen = null; paintStatus(); }
    S.secTab[sec.id] = active;
    S.paintedTab = active;
    let body = $("#sec-tab-body", el);
    if (sameSec && body) {
      el.querySelectorAll(".subtabs a").forEach((a) => a.classList.toggle("on", a.getAttribute("href") === `#${sec.id}/${active}`));
      if (sameTab) { await softPaint(body, async () => { try { await VIEWS[active](body, opts); } catch (e) { fail(body, e); } }); return; }
      body.innerHTML = "";
      try { await VIEWS[active](body, opts); } catch (e) { fail(body, e); }
      return;
    }
    S.painted = sec.id;
    el.className = "";
    void el.offsetWidth;
    el.className = "view";
    el.innerHTML = `<div class="page-head"><h2>${esc(sec.label)}</h2><p>${esc(sec.sub)}</p></div>
      <div class="subtabs"><nav>${sec.tabs.map((x) => `<a href="#${sec.id}/${x}" class="${x === active ? "on" : ""}">${esc(PART_TITLE[x] || x)}</a>`).join("")}</nav></div>
      ${stSlot()}<div class="subtab-body" id="sec-tab-body"></div>`;
    paintStatus();
    window.scrollTo(0, 0);
    body = $("#sec-tab-body", el);
    try { await VIEWS[active](body, opts); } catch (e) { fail(body, e); }
    return;
  }
  const many = sec.parts.length > 1;
  if (sameSec && sec.parts.every((x) => $(`#part-${x} .part-body`, el))) {
    // Une action dans une partie ne repeint que cette partie ; sinon toutes, chacune en place.
    const hit = actEl && actEl.closest(".part-body");
    const targets = hit && el.contains(hit) ? [hit.closest(".part").id.replace(/^part-/, "")] : sec.parts;
    if (!opts.soft && part && sec.parts.includes(part) && many && !actEl) {
      $(`#part-${part}`)?.scrollIntoView({ block: "start" });
      return;  // simple saut d'ancre entre parties : rien à recalculer
    }
    await Promise.all(targets.map((x) => {
      const body = $(`#part-${x} .part-body`, el);
      return softPaint(body, async () => { try { await VIEWS[x](body, opts); } catch (e) { fail(body, e); } });
    }));
    return;
  }
  S.painted = sec.id;
  el.className = "";
  void el.offsetWidth;
  el.className = "view";
  el.innerHTML = `<div class="page-head"><h2>${esc(sec.label)}</h2><p>${esc(sec.sub)}</p>
      ${many ? `<span class="page-jump">${sec.parts.map((x) => `<a href="#${sec.id}/${x}">${esc(PART_TITLE[x])}</a>`).join("")}</span>` : ""}</div>
    ${stSlot()}${sec.parts.map((x) => `<section class="part" id="part-${x}">${many ? `<h3 class="part-title">${esc(PART_TITLE[x])}</h3>` : ""}<div class="part-body"></div></section>`).join("")}`;
  paintStatus();
  if (part && sec.parts.includes(part)) $(`#part-${part}`)?.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
  await Promise.all(sec.parts.map(async (x) => {
    const body = $(`#part-${x} .part-body`, el);
    try { await VIEWS[x](body, opts); } catch (e) { fail(body, e); }
  }));
  if (part && sec.parts.includes(part) && many) $(`#part-${part}`)?.scrollIntoView({ block: "start" });
}

async function onAction(t) {
  const a = t.dataset.act;
  S.actEl = t;
  if (a === "goto") { location.hash = t.dataset.tab; return; }
  if (a === "st-open") { S.stOpen = S.stOpen === t.dataset.key ? null : t.dataset.key; paintStatus(); return; }
  if (a === "al-filter") { AL.status = t.dataset.status; render(); return; }
  if (a === "td-reload") { loadToday(); return; }
  if (a === "td-task-done") {
    try { await post(`/api/perso/tasks/${t.dataset.id}/status`, { status: "DONE" }); toast("Tâche faite"); } catch (e) { toast(e.message, true); }
    loadToday();
    if ($("#ov-agenda")) loadAgendaDash();
    return;
  }
  if (a === "td-more") {
    const g = t.closest(".td-group");
    (S.tdOpen ||= {})[g.dataset.td] = true;
    g.querySelectorAll(".td-it[hidden]").forEach((x) => { x.hidden = false; });
    t.closest(".td-more").remove();
    return;
  }
  if (a === "ar-add") { S.alRules.push({ label: "", pattern: "", on: true }); S.alRulesPaint(); return; }
  if (a === "ar-del") { S.alRules.splice(+t.dataset.i, 1); S.alRulesPaint(); return; }
  if (a === "nav") { location.href = t.dataset.url; return; }
  if (a === "open") { window.open(t.dataset.url, "_blank", "noopener"); return; }
  if (a === "log") { S.logSvc = t.dataset.id; location.hash = "reglages/surveillance"; return; }
  if (a === "track-acc") { trackDetail(t.dataset.login).catch((e) => toast(e.message, true)); return; }
  if (a === "cap-acc") { S.capAccount = t.dataset.name; render(); return; }
  if (a === "fp-select") { S.fpSelected = t.dataset.id; const b = $("#fp-body"); if (b) { fpPaint(b); window.scrollTo({ top: 280, behavior: "smooth" }); } return; }
  if (t.classList.contains("busy")) return;
  t.classList.add("busy");
  try {
    if (a === "svc") {
      const svc = S.eco.projects.flatMap((p) => p.services).find((s) => s.id === t.dataset.id);
      if (t.dataset.action === "stop" && svc?.control === "launchd" &&
        !confirm(`Arrêter « ${svc.name} » ?\n\nC'est un service launchd : il reste arrêté jusqu'à ce que tu le redémarres ici (ou à la prochaine session macOS).`)) return;
      const r = await post(`/api/services/${encodeURIComponent(t.dataset.id)}/${t.dataset.action}`);
      toast(`${svc?.name || t.dataset.id} : ${r.detail}`);
      pollEco();
    } else if (a === "project") {
      const p = project(t.dataset.id);
      const scope = t.dataset.scope || "all";
      const what = scope === "core" ? `${p?.name} (interface et API)` : `tous les services de ${p?.name}`;
      if (t.dataset.action === "stop" && !confirm(`Arrêter ${what} ?`)) return;
      const r = await post(`/api/projects/${encodeURIComponent(t.dataset.id)}/${t.dataset.action}?scope=${scope}`);
      const errs = Object.entries(r.results).filter(([, v]) => /Error|introuvable|occupé|absent/.test(v));
      toast(errs.length ? errs.map(([k, v]) => `${k} : ${v}`).join(" · ") : `${p?.name} : ${t.dataset.action === "stop" ? "arrêt" : "démarrage"} demandé`, errs.length > 0);
      pollEco();
    } else if (a === "backup") {
      const r = await post("/api/backups/run");
      const res = r.manifest.results;
      const bad = res.filter((x) => !x.ok);
      toast(bad.length ? `Échec : ${bad.map((x) => x.name).join(", ")}` : `${res.length} bases sauvegardées`, bad.length > 0);
      render();
    } else if (a === "backup-verify") {
      const r = await post("/api/backups/verify");
      const v = r.verify || {};
      const res = v.results || [];
      const bad = res.filter((x) => !x.ok);
      toast(!r.ok ? `Vérification échouée : ${v.error || bad.map((x) => x.name).join(", ")}` : `${res.length} archive(s) vérifiée(s) (SHA-256 + integrity_check OK)`, !r.ok);
      render();
    } else if (a === "desk-open") {
      openTradeForm(t);
    } else if (a === "desk-close") {
      closeTradeForm(t);
    } else if (a === "desk-be") {
      if (!confirm(`Passer le stop au prix d'entrée (${t.dataset.entry}) ?`)) return;
      await post(`/api/desk/trades/${encodeURIComponent(t.dataset.id)}`, { stop: +t.dataset.entry });
      toast("Stop au prix d'entrée");
      render();
    } else if (a === "an-instr") {
      S.anInstr = t.dataset.instr || "";
      location.hash = "#macro/analyses";
      render();
    } else if (a === "an-watch") {
      const note = prompt(`Point de suivi ${t.dataset.status} : le fait daté qui le dit (facultatif)`);
      if (note === null) return;
      await post(`/api/analyses/watch/${encodeURIComponent(t.dataset.id)}`, { status: t.dataset.status, resolution: note });
      toast(`Point de suivi : ${t.dataset.status}`);
      render();
    } else if (a === "pf-acc") {
      PF.acc = t.dataset.acc;
      render();
    } else if (a === "sentinel-links") {
      const r = await post("/api/vps/sentinel/send_links");
      toast(r.ok ? "Liens envoyés sur Telegram" : `Envoi impossible : ${r.error || "—"}`, !r.ok);
    } else if (a === "sentinel-deploy" || a === "sentinel-remove") {
      const rm = a === "sentinel-remove";
      if (!confirm(rm ? `Retirer la veille de ${t.dataset.node} (tâche planifiée, pare-feu, configuration) ?`
        : `Installer la veille sur ${t.dataset.node} ? La configuration copiée contient le jeton du bot Telegram ; une tâche planifiée HoracleSentinel démarre avec le serveur.`)) return;
      toast(rm ? "Retrait en cours…" : "Déploiement en cours (jusqu'à une minute)…");
      const r = await post(`/api/vps/sentinel/${rm ? "uninstall" : "deploy"}/${encodeURIComponent(t.dataset.node)}`);
      toast(r.ok ? `${t.dataset.node} : ${rm ? "veille retirée" : "veille en place"}` : `${t.dataset.node} : ${r.error || (r.steps || []).filter((x) => !x[1]).map((x) => `${x[0]} ${x[2]}`).join(" · ") || "échec"}`, !r.ok);
      sentinelPaint();
    } else if (a === "al-mark" || a === "al-mark-all") {
      const r = await post("/api/alerts/mark", a === "al-mark" ? { ids: [t.dataset.ids], status: t.dataset.status }
        : { status: t.dataset.status, where_status: t.dataset.where });
      if (a === "al-mark-all") toast(`${int(r.updated)} alerte(s) ${t.dataset.status === "done" ? "classées" : "marquées lues"}`);
      pollAlertCount();
      if ($("#ov-today")) loadToday(); else render();
    } else if (a === "al-collect") {
      const r = await post("/api/alerts/collect");
      toast(r.ok === false ? r.error : `${int(r.new)} nouvelle(s) alerte(s) sur ${int(r.seen)} signalées`, r.ok === false);
      pollAlertCount();
      render();
    } else if (a === "ar-save" || a === "ar-reset") {
      if (a === "ar-reset" && !confirm("Rétablir les règles d'alerte par défaut ?")) return;
      await post("/api/alerts/rules", a === "ar-reset" ? { reset: true } : { rules: S.alRules, sources: S.alSources() });
      toast(a === "ar-reset" ? "Règles par défaut rétablies" : "Règles d'alerte enregistrées");
      render();
    } else if (a === "pf-pocket" || a === "pf-line") {
      const pf = S.pf && S.pf.a;
      if (!pf || PF.acc === "tous") return;
      let positions;
      if (a === "pf-pocket") {
        const ls = pf.lines.filter((l) => l.pocket === t.dataset.pocket && l.gap_eur > 1);
        const tot = ls.reduce((x, l) => x + l.target_eur, 0);
        if (!confirm(`Déclarer achetées les ${ls.length} lignes de cette poche sur ${PF.acc}, au montant cible (${num(tot, 0)} €) ? À remplacer par le relevé IBKR dès qu'il est disponible.`)) return;
        positions = ls.map((l) => ({ symbol: l.symbol, invested_eur: l.target_eur }));
      } else {
        const v = prompt(`Montant investi dans ${t.dataset.symbol} sur ${PF.acc} (€) ; cible ${num(+t.dataset.target, 0)} €`, t.dataset.target);
        if (v == null) return;
        const x = +String(v).replace(",", ".").replace(/\s/g, "");
        if (!(x >= 0)) { toast("Montant invalide", true); return; }
        positions = [{ symbol: t.dataset.symbol, invested_eur: x }];
      }
      await post("/api/portfolio/holdings", { account: PF.acc, positions, source: "déclaré" });
      toast(`${PF.acc} : ${positions.length} ligne(s) déclarée(s)`);
      render();
    } else if (a === "desk-reload") {
      if (S.deskReload) await S.deskReload();
    } else if (a === "hub-refresh") {
      const r = await post(`/api/hub/refresh/${encodeURIComponent(t.dataset.model)}`);
      toast(r.ok ? `${t.dataset.model} : ${r.status}` : r.error, !r.ok);
      render();
    } else if (a === "cb-scan") {
      const r = await post("/api/cb/scan");
      toast(r.started ? "Lecture des banques centrales lancée (une à deux minutes par document)" : "Lecture déjà en cours");
    } else if (a === "hub-refresh-all") {
      if (!confirm("Recalculer tous les modèles du Hub ? Le calcul tourne en tâche de fond côté Hub.")) return;
      const r = await post("/api/hub/refresh-all");
      toast(`${Object.keys(r.results).length} modèles relancés`);
      render();
    } else if (a === "ingest") {
      const r = await post("/api/research/ingest");
      toast(r.ok ? `Ingestion : ${JSON.stringify(r.result).slice(0, 120)}` : r.error, !r.ok);
    } else if (a === "changes-refresh") {
      const r = await post("/api/changes/refresh");
      toast(`${r.new_commits} nouveau(x) commit(s) · ECOSYSTEM.md ${r.handbook_rewritten ? "réécrit" : "inchangé"}`);
      pollEco();
      render();
    } else if (a === "refresh-all") {
      const r = await post("/api/refresh/run");
      toast(r.busy ? "Actualisation déjà en cours" : "Actualisation de tous les projets lancée");
    } else if (a === "digest-refresh") {
      S.digestDay = null;
      location.hash === "" || location.hash === "#overview" ? await render({ refresh: true }) : (location.hash = "overview");
      toast("Digest régénéré");
    } else if (a === "pick-status") {
      await post(`/api/capitalis/picks/${encodeURIComponent(t.dataset.id)}/status`, { status: t.dataset.status });
      toast("Statut mis à jour");
      render();
    } else if (a === "vps-pick-alias") {
      const inp = $("#vps-in-alias");
      if (inp) inp.value = t.dataset.val || "";
    } else if (a === "vps-pick-key") {
      const inp = $("#vps-in-key");
      if (inp) inp.value = t.dataset.val || "";
    } else if (a === "vps-test") {
      const r = await post("/api/vps/test");
      toast(r.ok ? `SSH OK (${r.latency_ms} ms)` : `Échec SSH : ${r.detail}`, !r.ok);
    } else if (a === "vps-health") {
      S.vpsHealth = await post("/api/vps/health");
      toast(S.vpsHealth.ok ? "Sonde VPS reçue" : `Sonde échouée : ${S.vpsHealth.error}`, !S.vpsHealth.ok);
      render();
    } else if (a === "vps-bootstrap") {
      const r = await post("/api/vps/bootstrap");
      toast(`Workspace VPS initialisé (${(r.updated_fields || []).length} chemin(s) détecté(s))`);
      render({ refresh: true });
    } else if (a === "vps-processes") {
      S.vpsProcs = await api("/api/vps/processes");
      toast(`${(S.vpsProcs.processes || []).length} processus détecté(s)`);
      render();
    } else if (a === "vps-fs-go") {
      S.vpsFsPath = t.dataset.path || "";
      S.vpsFsPreview = null;
      render();
    } else if (a === "vps-fs-mkdir") {
      const name = prompt("Nom du nouveau dossier (ou chemin complet) :");
      if (!name || !name.trim()) return;
      const base = S.vpsFsPath || "";
      const sep = base.includes("\\") ? "\\" : "/";
      const target = /^[A-Za-z]:|^[/~]/.test(name.trim()) ? name.trim() : `${base.replace(/[\\/]+$/, "")}${sep}${name.trim()}`;
      await post("/api/vps/fs/mkdir", { path: target });
      toast(`Dossier créé : ${target}`);
      render();
    } else if (a === "vps-fs-preview") {
      S.vpsFsPreview = await api(`/api/vps/fs/preview?path=${encodeURIComponent(t.dataset.path)}`);
      render();
    } else if (a === "vps-fs-import") {
      const r = await post("/api/vps/fs/import", { remote_path: t.dataset.path });
      S.vpsJob = r.job.job_uid;
      toast(`Résultat VPS importé (${r.job.job_uid})`);
      location.hash = "trading/vps/vps_results";
    } else if (a === "vps-fs-backtest") {
      const p = String(t.dataset.path || "");
      const idx = p.toLowerCase().indexOf("mql5\\experts\\");
      S.vpsBtExpert = idx >= 0 ? p.slice(idx + "mql5\\experts\\".length) : (t.dataset.name || p);
      location.hash = "trading/vps/vps_backtest";
    } else if (a === "vps-fs-del") {
      if (!confirm(`Supprimer le fichier « ${t.dataset.name || t.dataset.path} » sur le VPS ?`)) return;
      await api(`/api/vps/fs?path=${encodeURIComponent(t.dataset.path)}`, { method: "DELETE" });
      if (S.vpsFsPreview?.path === t.dataset.path) S.vpsFsPreview = null;
      toast("Fichier supprimé sur le VPS");
      render();
    } else if (a === "vps-tunnel-start") {
      await post(`/api/vps/tunnels/${encodeURIComponent(t.dataset.id)}/start`);
      toast("Tunnel SSH démarré");
      render({ refresh: true });
    } else if (a === "vps-tunnel-stop") {
      await post(`/api/vps/tunnels/${encodeURIComponent(t.dataset.id)}/stop`);
      toast("Tunnel SSH arrêté");
      render({ refresh: true });
    } else if (a === "vps-tunnel-del") {
      await api(`/api/vps/tunnels/${encodeURIComponent(t.dataset.id)}`, { method: "DELETE" });
      toast("Tunnel supprimé");
      render({ refresh: true });
    } else if (a === "vps-select-profile") {
      S.vpsProfile = t.dataset.id;
      render();
    } else if (a === "vps-select-job") {
      S.vpsJob = t.dataset.id;
      if (location.hash !== "#trading/vps/vps_results") location.hash = "trading/vps/vps_results";
      else render();
    } else if (a === "vps-run-job") {
      await post(`/api/vps/jobs/${encodeURIComponent(t.dataset.id)}/run`);
      toast("Job mis en file sur le VPS");
      render({ refresh: true });
    } else if (a === "vps-cancel-job") {
      await post(`/api/vps/jobs/${encodeURIComponent(t.dataset.id)}/cancel`);
      toast("Job annulé");
      render({ refresh: true });
    } else if (a === "act-period") {
      S.actPeriod = t.dataset.period || "today";
      render();
    } else if (a === "act-sync") {
      const r = await post("/api/activity/sync");
      const st = r.screentime || {};
      toast(st.ok ? `Sync OK · ${(st.devices || []).join(", ") || "Mac"}` : `GitHub ${r.github_ok ? "OK" : "local"} · Temps d'écran : accès disque requis`, !st.ok);
      render({ refresh: true });
    } else if (a === "act-open-settings") {
      await post("/api/activity/open-settings", { pane: t.dataset.pane || "full_disk" });
      toast("Réglages Système ouverts");
    } else if (a === "act-gap") {
      await post(`/api/activity/gaps/${encodeURIComponent(t.dataset.id)}/resolve`, {
        project: t.dataset.project || "perso",
        kind: t.dataset.kind || "VALUE",
        note: t.dataset.note || "",
        status: t.dataset.status || "resolved",
      });
      toast(t.dataset.status === "ignored" ? "Absence ignorée" : "Absence qualifiée");
      render();
    } else if (a === "act-rule-del") {
      await api(`/api/activity/rules/${encodeURIComponent(t.dataset.id)}`, { method: "DELETE" });
      toast("Règle supprimée");
      render();
    }
  } catch (e) {
    toast(e.message, true);
  } finally {
    t.classList.remove("busy");
  }
}

// ── Perso › Tâches : matrice d'Eisenhower et boîte de capture (orchestrator/perso.py) ──────────────────────
const PT_Q = { Q1: ["Urgent et important", "faire maintenant"], Q2: ["Important, pas urgent", "planifier"],
  Q3: ["Urgent, pas important", "expédier ou déléguer"], Q4: ["Ni urgent ni important", "abandonner"] };
const PT = { edit: null, data: null };
const ptDay = (d) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : "");
const ptQOpts = (sel) => Object.entries(PT_Q).map(([q, [l]]) => `<option value="${q}" ${q === sel ? "selected" : ""}>${q} · ${esc(l)}</option>`).join("");

function ptTask(t, d) {
  if (PT.edit === t.id) {
    return `<li class="pt-task pt-editing" data-id="${t.id}"><form class="pt-edit" data-id="${t.id}">
      <input class="input" name="title" value="${esc(t.title)}" required>
      <textarea class="input" name="notes" rows="2" placeholder="notes">${esc(t.notes || "")}</textarea>
      <div class="pt-row"><select class="input" name="quadrant">${ptQOpts(t.quadrant)}</select>
        <input class="input" type="date" name="due_date" value="${esc(t.due_date || "")}">
        <input class="input" name="context" list="pt-ctx" value="${esc(t.context || "")}" placeholder="contexte">
        <select class="input" name="goal_id"><option value="">sans objectif</option>${d.goals.map((g) => `<option value="${g.id}" ${g.id === t.goal_id ? "selected" : ""}>${esc(g.title)}</option>`).join("")}</select>
        <select class="input" name="status"><option value="TODO">à faire</option><option value="IN_PROGRESS" ${t.status === "IN_PROGRESS" ? "selected" : ""}>en cours</option></select></div>
      <div class="pt-row"><button class="btn btn-sm" type="submit">Enregistrer</button><button class="btn btn-ghost btn-sm" type="button" data-pt="cancel">Annuler</button></div>
    </form></li>`;
  }
  const meta = [t.context && t.context !== "GENERAL" ? esc(t.context.toLowerCase()) : "",
    t.due_date ? `<span class="${t.overdue ? "neg" : t.due_today ? "warn" : ""}">${t.overdue ? "en retard · " : t.due_today ? "aujourd'hui · " : ""}${esc(ptDay(t.due_date))}</span>` : "",
    t.goal_title ? `objectif : ${esc(t.goal_title)}` : "", t.status === "IN_PROGRESS" ? "<b>en cours</b>" : "", t.notes ? "notes" : ""].filter(Boolean).join(" · ");
  return `<li class="pt-task${t.overdue ? " late" : ""}" draggable="true" data-id="${t.id}">
    <button class="pt-check" data-pt="done" title="Marquer faite" aria-label="Marquer faite"></button>
    <div class="pt-body"><div class="pt-title" data-pt="edit" title="Modifier">${esc(t.title)}</div>${meta ? `<div class="pt-meta">${meta}</div>` : ""}</div>
    <button class="pt-x" data-pt="archive" title="Archiver" aria-label="Archiver">×</button></li>`;
}

function ptHtml(d) {
  const c = d.counts;
  const inbox = d.inbox.length ? card("Boîte de capture", `<ul class="pt-inbox">${d.inbox.map((x) => `<li data-id="${x.id}">
      <div class="pt-body"><div class="pt-cap">${esc(x.body.length > 280 ? `${x.body.slice(0, 280)}…` : x.body)}</div>
        <div class="pt-meta">${esc(ago(x.created_at))}${x.context && x.context !== "GENERAL" ? ` · ${esc(x.context.toLowerCase())}` : ""}</div></div>
      <div class="pt-cap-acts"><button class="btn btn-ghost btn-xs" data-pt="cap-task" data-q="Q1">Tâche Q1</button><button class="btn btn-ghost btn-xs" data-pt="cap-task" data-q="Q2">Tâche Q2</button>
        <button class="btn btn-ghost btn-xs" data-pt="cap-done">Réglée</button><button class="btn btn-ghost btn-xs" data-pt="cap-archive">Écarter</button></div></li>`).join("")}</ul>`,
  { tag: `${int(d.inbox.length)} à trier` }) : "";
  const quad = (q) => {
    const items = d.quadrants[q] || [];
    return `<section class="pt-q ${q.toLowerCase()}" data-q="${q}"><h4><b>${q}</b>${esc(PT_Q[q][0])}<span>${int(items.length)}</span><em>${esc(PT_Q[q][1])}</em></h4>
      <ul class="pt-list">${items.map((t) => ptTask(t, d)).join("") || `<li class="pt-empty">Rien ici.</li>`}</ul></section>`;
  };
  const done = card("Faites · 7 jours", d.done.length ? `<ul class="pt-done">${d.done.map((t) => `<li data-id="${t.id}"><span>${esc(t.title)}</span>
      <span class="pt-meta">${esc(t.quadrant)} · ${esc(ago(t.completed_at))}</span><button class="btn btn-ghost btn-xs" data-pt="reopen">Rouvrir</button></li>`).join("")}</ul>` : `<div class="empty">Aucune tâche finie sur 7 jours.</div>`,
  { tag: `${int(c.done_7d)} faites` });
  return `<datalist id="pt-ctx">${d.contexts.map((x) => `<option value="${esc(x)}">`).join("")}</datalist>
    <form class="pt-add" id="pt-add">
      <input class="input pt-add-title" name="title" placeholder="Nouvelle tâche, ou une idée à capturer…" autocomplete="off">
      <select class="input" name="quadrant">${ptQOpts("Q2")}</select>
      <input class="input" type="date" name="due_date" title="échéance">
      <input class="input" name="context" list="pt-ctx" placeholder="contexte">
      <button class="btn btn-sm" type="submit">Ajouter</button>
      <button class="btn btn-ghost btn-sm" type="button" data-pt="capture" title="Dépose le texte dans la boîte de capture, à trier plus tard">Capturer</button>
    </form>
    ${inbox}
    <div class="pt-matrix">${["Q1", "Q2", "Q3", "Q4"].map(quad).join("")}</div>
    <p class="pt-hint muted">Glisser une tâche d'un quadrant à l'autre pour la reclasser ; cliquer son titre pour la modifier.</p>
    ${done}
    <div class="pt-foot muted">Horacle OS reste lisible en lecture seule : ${btn("Importer depuis Horacle OS", { pt: "import" }, "btn-ghost btn-sm")}
      <span>une ligne importée suit l'app tant qu'elle n'est pas modifiée ici.</span></div>`;
}

async function ptLoad(root) {
  const d = PT.data = await api("/api/perso/tasks");
  const c = d.counts;
  setPageStatus([
    { key: "pt-open", label: "Ouvertes", value: int(c.open) },
    c.overdue ? { key: "pt-late", label: "En retard", value: int(c.overdue), tone: "neg" } : null,
    c.due_today ? { key: "pt-today", label: "Aujourd'hui", value: int(c.due_today), tone: "warn" } : null,
    c.inbox ? { key: "pt-inbox", label: "À trier", value: int(c.inbox), tone: "warn" } : null,
  ]);
  const keep = root.querySelector(".pt-add-title");
  const draft = keep ? keep.value : "";
  root.innerHTML = ptHtml(d);
  if (draft) root.querySelector(".pt-add-title").value = draft;
}

const ptForm = (f) => Object.fromEntries([...new FormData(f).entries()].map(([k, v]) => [k, typeof v === "string" ? v.trim() : v]));

VIEWS.taches = async (el) => {
  el.innerHTML = `<div class="pt" id="pt-root"><div class="skeleton">Lecture des tâches…</div></div>`;
  const root = $("#pt-root", el);
  const run = async (fn, msg) => {
    try { await fn(); if (msg) toast(msg); } catch (e) { toast(e.message, true); }
    await ptLoad(root).catch((e) => toast(e.message, true));
  };
  root.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = e.target;
    if (f.id === "pt-add") {
      const b = ptForm(f);
      if (!b.title) return;
      run(() => post("/api/perso/tasks", b).then(() => { f.reset(); }), "Tâche ajoutée");
    } else if (f.classList.contains("pt-edit")) {
      const b = ptForm(f);
      PT.edit = null;
      run(() => post("/api/perso/tasks", { ...b, id: +f.dataset.id, goal_id: b.goal_id || null, due_date: b.due_date || null }), "Tâche modifiée");
    }
  });
  root.addEventListener("click", (e) => {
    const t = e.target.closest("[data-pt]");
    if (!t) return;
    const li = t.closest("[data-id]");
    const id = li ? +li.dataset.id : null;
    const a = t.dataset.pt;
    if (a === "done") run(() => post(`/api/perso/tasks/${id}/status`, { status: "DONE" }), "Faite");
    else if (a === "archive") run(() => post(`/api/perso/tasks/${id}/status`, { status: "ARCHIVED" }), "Archivée");
    else if (a === "reopen") run(() => post(`/api/perso/tasks/${id}/status`, { status: "TODO" }));
    else if (a === "edit") { PT.edit = id; root.innerHTML = ptHtml(PT.data); root.querySelector(".pt-edit input")?.focus(); }
    else if (a === "cancel") { PT.edit = null; root.innerHTML = ptHtml(PT.data); }
    else if (a === "capture") {
      const f = $("#pt-add", root), body = f.title.value.trim();
      if (!body) { f.title.focus(); return; }
      run(() => post("/api/perso/captures", { body, context: f.context.value.trim() || "GENERAL" }).then(() => { f.reset(); }), "Capturée");
    } else if (a.startsWith("cap-")) {
      const action = { "cap-task": "task", "cap-done": "done", "cap-archive": "archive" }[a];
      run(() => post(`/api/perso/captures/${id}/process`, { action, quadrant: t.dataset.q }), action === "task" ? "Devenue une tâche" : "");
    } else if (a === "import") {
      run(async () => {
        const r = await post("/api/perso/import_hos");
        if (!r.ok) throw new Error(r.error);
        const tb = r.tables;
        toast(`Horacle OS : ${tb.tasks.inserted} tâches, ${tb.captures.inserted} captures, ${tb.goals.inserted} objectifs, ${tb.habits.inserted} habitudes nouvelles`);
      });
    }
  });
  // Glisser-déposer entre quadrants
  root.addEventListener("dragstart", (e) => {
    const li = e.target.closest?.(".pt-task[draggable]");
    if (li) { e.dataTransfer.setData("text/plain", li.dataset.id); e.dataTransfer.effectAllowed = "move"; li.classList.add("dragging"); }
  });
  root.addEventListener("dragend", (e) => { e.target.classList?.remove("dragging"); root.querySelectorAll(".pt-q.over").forEach((x) => x.classList.remove("over")); });
  root.addEventListener("dragover", (e) => {
    const q = e.target.closest(".pt-q");
    if (!q) return;
    e.preventDefault();
    root.querySelectorAll(".pt-q.over").forEach((x) => x !== q && x.classList.remove("over"));
    q.classList.add("over");
  });
  root.addEventListener("drop", (e) => {
    const q = e.target.closest(".pt-q");
    const id = +e.dataTransfer.getData("text/plain");
    if (!q || !id) return;
    e.preventDefault();
    const cur = Object.values(PT.data.quadrants).flat().find((t) => t.id === id);
    if (cur && cur.quadrant === q.dataset.q) { q.classList.remove("over"); return; }
    run(() => post("/api/perso/tasks", { id, quadrant: q.dataset.q }));
  });
  await ptLoad(root);
};

// ── Agenda & calendrier (orchestrator/agenda.py : Dashboard 2e section + Page dédiée #perso/agenda) ─────────
const AG_CAT = { REVISION: "Révision", EDHEC: "EDHEC", QUANT: "Quant", TRADING: "Trading", PERSO: "Perso" };
const AG_PRIO = { HIGH: "Haute", NORMAL: "Normale", LOW: "Basse" };
const AG_STAT = { PLANNED: "Planifié", IN_PROGRESS: "En cours", DONE: "Fait", CANCELLED: "Annulé" };
const AG_REC = {
  NONE: "Aucune (ponctuel)",
  DAILY: "Tous les jours",
  WEEKDAYS: "Jours ouvrés (Lun–Ven)",
  WEEKLY: "Toutes les semaines",
  BIWEEKLY: "Toutes les 2 semaines",
  MONTHLY: "Tous les mois",
  SPACED: "Révision espacée (J+1/3/7/14/30)",
  CUSTOM_DAYS: "Tous les N jours",
};
const AG_WD = ["L", "M", "M", "J", "V", "S", "D"];
const AG_STATE = {
  dash: { view: lsGet("horacle.agDashView", "week"), anchor: null, cat: "", hideDone: false, q: "", editing: null, data: null, showDoneCl: false },
  page: { view: lsGet("horacle.agPageView", "week"), anchor: null, cat: "", hideDone: false, q: "", editing: null, data: null, showDoneCl: false },
};
let AG_TIMER = (() => {
  try { return JSON.parse(lsGet("horacle.agTimer", "null")); } catch { return null; }
})();
const agTimerSave = () => { try { lsSet("horacle.agTimer", AG_TIMER ? JSON.stringify(AG_TIMER) : null); } catch {} };
const agTimerElapsedMs = (t = AG_TIMER) => (!t ? 0 : (t.pausedMs || 0) + (t.running && t.startedAt ? (Date.now() - t.startedAt) : 0));
const agFmtClock = (sec) => {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h > 0 ? `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}` : `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
};

const agParse = (iso) => new Date(`${String(iso).slice(0, 10)}T12:00:00`);
const agIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const agAddDays = (iso, n) => { const d = agParse(iso); d.setDate(d.getDate() + n); return agIso(d); };
const agMonday = (iso) => { const d = agParse(iso); const w = (d.getDay() + 6) % 7; d.setDate(d.getDate() - w); return agIso(d); };
const agAddMonths = (iso, n) => { const d = agParse(iso); const day0 = d.getDate(); d.setDate(1); d.setMonth(d.getMonth() + n); const last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate(); d.setDate(Math.min(day0, last)); return agIso(d); };
const agMin = (hhmm) => { const [h, m] = String(hhmm || "09:00").split(":").map(Number); return (h || 0) * 60 + (m || 0); };
const agMinStr = (tot) => { const c = Math.max(0, Math.min(23 * 60 + 59, tot)); return `${String(Math.floor(c / 60)).padStart(2, "0")}:${String(c % 60).padStart(2, "0")}`; };

function agWindowFor(view, anchor) {
  if (view === "day") return [anchor, anchor];
  if (view === "week") { const m = agMonday(anchor); return [m, agAddDays(m, 6)]; }
  if (view === "month") {
    const d0 = agParse(anchor);
    const first = `${d0.getFullYear()}-${String(d0.getMonth() + 1).padStart(2, "0")}-01`;
    const lastD = new Date(d0.getFullYear(), d0.getMonth() + 1, 0);
    const last = agIso(lastD);
    const start = agMonday(first);
    const endW = (lastD.getDay() + 6) % 7;
    return [start, agAddDays(last, 6 - endW)];
  }
  return [agAddDays(anchor, -1), agAddDays(anchor, 21)];
}

function agShiftAnchor(view, anchor, dir) {
  if (view === "day") return agAddDays(anchor, dir);
  if (view === "week") return agAddDays(anchor, dir * 7);
  if (view === "month") return agAddMonths(anchor, dir);
  return agAddDays(anchor, dir * 14);
}

function agRangeTitle(view, anchor) {
  const d = agParse(anchor);
  if (view === "day") return d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  if (view === "month") return d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
  if (view === "week") {
    const m = agMonday(anchor), s = agAddDays(m, 6);
    return `${agParse(m).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })} – ${agParse(s).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" })}`;
  }
  return `À partir du ${d.toLocaleDateString("fr-FR", { day: "numeric", month: "long" })}`;
}

function agFiltered(st) {
  const q = (st.q || "").trim().toLowerCase();
  return ((st.data && st.data.occurrences) || []).filter((o) => {
    if (st.cat && o.category !== st.cat) return false;
    if (st.hideDone && (o.status === "DONE" || o.status === "CANCELLED")) return false;
    if (q) {
      const hay = `${o.title} ${o.subject} ${o.location} ${o.notes}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function agSelectedKey(st) {
  const e = st.editing;
  if (!e || !e.id) return null;
  return e.occurrence_date ? `${e.id}:${e.occurrence_date}` : String(e.id);
}

function agBlankDraft(dateIso, startTime = "09:00", endTime = "10:00") {
  return {
    id: null, title: "", category: "REVISION", subject: "", location: "", notes: "",
    start_date: dateIso, end_date: dateIso, start_time: startTime, end_time: endTime,
    all_day: false, priority: "NORMAL", status: "PLANNED", checklist: [], actual_min: null,
    recurrence_type: "NONE", recurrence_interval: 1, recurrence_days: [],
    recurrence_end: "", recurrence_count: "", is_recurring: false, scope: "series",
  };
}

function agSubjectMeta(o) {
  const title = String(o.title || "").toUpperCase();
  const subj = String(o.subject || "").toUpperCase();
  if (/^\[EXAM|^\s*EXAMEN\b/.test(title) || subj.startsWith("EXAMEN")) return { badge: "EXM", tone: "exam" };
  if (o.category === "TRADING") return { badge: "TRD", tone: "red" };
  if (o.category === "REVISION" && !/FAV\s*A4/.test(title)) return { badge: "ANK", tone: "anki" };
  if (/\[CLIM/.test(title) || subj.startsWith("CLIMATE")) return { badge: "CLM", tone: "clim" };
  if (/\[ECO/.test(title) || subj.startsWith("ECONOMETRICS")) return { badge: "ECO", tone: "eco" };
  if (/\[FAV/.test(title) || subj.startsWith("FAV")) return { badge: "FAV", tone: "fav" };
  if (/ANKI/.test(title)) return { badge: "ANK", tone: "anki" };
  if (o.category === "QUANT") return { badge: "QNT", tone: "fav" };
  if (o.category === "EDHEC") return { badge: "ECO", tone: "eco" };
  return { badge: "PRS", tone: "perso" };
}

function agOccCard(o, selKey) {
  const key = o.occurrence_id || `${o.id}:${o.occurrence_date}`;
  const isDone = o.status === "DONE";
  const timeTxt = o.all_day ? "journée" : `${o.start_time}–${o.end_time}`;
  const meta = agSubjectMeta(o);
  const cl = o.checklist || [];
  const clDone = cl.filter((x) => x.done).length;
  const clPct = cl.length ? Math.round((clDone / cl.length) * 100) : 0;
  const isRun = AG_TIMER && AG_TIMER.eventId === o.id && AG_TIMER.occDate === o.occurrence_date && AG_TIMER.running;
  const durMin = o.duration_min || (o.all_day ? 60 : Math.max(15, agMin(o.end_time) - agMin(o.start_time)));
  return `<div class="ag-ev tone-${meta.tone}${isRun ? " running" : ""}${isDone ? " done" : ""}${selKey === key ? " sel" : ""}"
      draggable="true" data-ag-ev="${o.id}" data-occ="${esc(o.occurrence_date)}">
    <div class="ag-ev-top">
      <span><span class="ag-time-pill">${esc(timeTxt)}</span><span class="ag-subj-badge">${esc(meta.badge)}</span></span>
      <span style="display:inline-flex;gap:3px;align-items:center">
        ${!isDone ? `<button type="button" class="ag-play-mini${isRun ? " on" : ""}" data-ag="timer-start" data-id="${o.id}" data-occ="${esc(o.occurrence_date)}" data-min="${durMin}" title="Lancer chrono ${durMin} min">▶</button>` : ""}
        <button type="button" class="ag-ev-chk${isDone ? " on" : ""}" data-ag="toggle" data-id="${o.id}" data-occ="${esc(o.occurrence_date)}" title="Marquer fait / à faire">${isDone ? "✓" : ""}</button>
      </span>
    </div>
    <div class="ag-ev-t" title="${esc(o.title)}">${esc(o.title)}</div>
    <div class="ag-ev-sub"><span>${esc(o.subject || o.location || "")}</span>${cl.length ? `<span class="ag-cl-cnt mono ${clDone === cl.length ? "pos" : ""}">${clDone}/${cl.length}✓</span>` : ""}</div>
    ${cl.length ? `<div class="ag-ev-prog${clDone === cl.length ? " full" : ""}"><i style="width:${clPct}%"></i></div>` : ""}
  </div>`;
}

function agWeekStrip(occurrences, anchor, today, selKey) {
  const m = agMonday(anchor);
  const cols = [];
  for (let i = 0; i < 7; i++) {
    const dIso = agAddDays(m, i);
    const dObj = agParse(dIso);
    const dayItems = occurrences.filter((o) => o.start_date <= dIso && o.end_date >= dIso);
    const wd = dObj.toLocaleDateString("fr-FR", { weekday: "short" });
    const numTxt = dObj.toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
    cols.push(`<div class="ag-day-col${dIso === today ? " today" : dIso < today ? " past" : ""}" data-ag-drop="${dIso}">
      <div class="ag-day-hd">
        <span>${esc(wd)} <span class="ag-dnum">${esc(numTxt)}</span></span>
        <button type="button" class="ag-day-add" data-ag="new-on" data-date="${dIso}" title="Ajouter le ${dIso}">+</button>
      </div>
      <div class="ag-day-items">${dayItems.length ? dayItems.map((o) => agOccCard(o, selKey)).join("") : `<span class="faint" style="font-size:11px;padding:4px 2px">—</span>`}</div>
    </div>`);
  }
  return `<div class="ag-wk-strip">${cols.join("")}</div>`;
}

function agPackTimed(items) {
  const evs = items.map((o) => {
    const s = Math.max(7 * 60, agMin(o.start_time));
    const e = Math.max(s + 25, Math.min(23 * 60, agMin(o.end_time)));
    return { ...o, _s: s, _e: e };
  }).sort((a, b) => a._s - b._s || (b._e - b._s) - (a._e - a._s));
  const groups = [];
  let cur = [], maxEnd = -1;
  for (const x of evs) {
    if (cur.length && x._s >= maxEnd) { groups.push(cur); cur = []; maxEnd = -1; }
    cur.push(x);
    maxEnd = Math.max(maxEnd, x._e);
  }
  if (cur.length) groups.push(cur);
  const out = [];
  for (const g of groups) {
    const colEnds = [];
    for (const x of g) {
      let col = colEnds.findIndex((end) => end <= x._s);
      if (col < 0) { col = colEnds.length; colEnds.push(x._e); } else colEnds[col] = x._e;
      x._col = col;
    }
    const nCols = Math.max(1, colEnds.length);
    for (const x of g) { x._nCols = nCols; out.push(x); }
  }
  return out;
}

function agTimeGrid(occurrences, days, today, selKey) {
  const rowPx = 48;
  const colsTemplate = `52px repeat(${days.length}, minmax(0, 1fr))`;
  const hours = Array.from({ length: 16 }, (_, i) => i + 7);
  const allDayRow = `<div class="ag-tg-allday" style="grid-template-columns:${colsTemplate}">
    <div class="ag-tg-allday-gutter">Journée</div>
    ${days.map((dIso) => {
      const ad = occurrences.filter((o) => o.start_date <= dIso && o.end_date >= dIso && (o.all_day || o.start_date !== o.end_date));
      return `<div class="ag-tg-allday-cell">${ad.map((o) => agOccCard(o, selKey)).join("")}</div>`;
    }).join("")}
  </div>`;

  const hd = `<div class="ag-tg-hd" style="grid-template-columns:${colsTemplate}">
    <div class="ag-tg-hd-gutter">Heure</div>
    ${days.map((dIso) => {
      const dObj = agParse(dIso);
      const lbl = days.length === 1
        ? dObj.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })
        : dObj.toLocaleDateString("fr-FR", { weekday: "short", day: "2-digit" });
      return `<div class="ag-tg-hd-col${dIso === today ? " today" : ""}">
        <span>${esc(lbl)}</span>
        <button type="button" class="ag-day-add" data-ag="new-on" data-date="${dIso}" title="Ajouter le ${dIso}">+</button>
      </div>`;
    }).join("")}
  </div>`;

  const now = new Date();
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const nowTop = nowMin >= 7 * 60 && nowMin <= 23 * 60 ? ((nowMin - 7 * 60) / 60) * rowPx : null;

  const hourCol = `<div class="ag-tg-hours">${hours.map((h) => `<div class="ag-tg-hr">${String(h).padStart(2, "0")}:00</div>`).join("")}</div>`;
  const dayCols = days.map((dIso) => {
    const timed = agPackTimed(occurrences.filter((o) => o.start_date === dIso && !o.all_day && o.start_date === o.end_date));
    const slots = hours.map((h) => `<div class="ag-tg-slot" data-ag-slot="${dIso}" data-hour="${String(h).padStart(2, "0")}:00" title="Cliquer pour créer à ${String(h).padStart(2, "0")}:00"></div>`).join("");
    const blocks = timed.map((o) => {
      const top = ((o._s - 7 * 60) / 60) * rowPx;
      const height = Math.max(25, ((o._e - o._s) / 60) * rowPx - 2);
      const isShort = height < 40;
      const wPct = 100 / o._nCols;
      const lPct = o._col * wPct;
      const key = o.occurrence_id || `${o.id}:${o.occurrence_date}`;
      const isDone = o.status === "DONE";
      const meta = agSubjectMeta(o);
      const cl = o.checklist || [];
      const clDone = cl.filter((x) => x.done).length;
      const isRun = AG_TIMER && AG_TIMER.eventId === o.id && AG_TIMER.occDate === o.occurrence_date && AG_TIMER.running;
      const chkBtn = `<button type="button" class="ag-ev-chk${isDone ? " on" : ""}" data-ag="toggle" data-id="${o.id}" data-occ="${esc(o.occurrence_date)}">${isDone ? "✓" : ""}</button>`;
      const timeHead = days.length === 1 ? `${o.start_time}–${o.end_time}` : o.start_time;
      const inner = isShort
        ? `<span class="ag-time-pill">${esc(o.start_time)}</span><span class="ag-ev-t">${esc(o.title)}</span>${chkBtn}`
        : `<div class="ag-ev-top"><span><span class="ag-time-pill">${esc(timeHead)}</span><span class="ag-subj-badge">${esc(meta.badge)}</span></span>${chkBtn}</div>
           <div class="ag-ev-t${height < 58 ? " line1" : ""}">${esc(o.title)}</div>
           ${height >= 64 ? `<div class="ag-ev-sub"><span>${esc(o.subject || "")}</span>${cl.length ? `<span class="ag-cl-cnt mono">${clDone}/${cl.length}✓</span>` : ""}</div>` : ""}`;
      return `<div class="ag-tg-block tone-${meta.tone}${isRun ? " running" : ""}${isShort ? " short" : ""}${isDone ? " done" : ""}${selKey === key ? " sel" : ""}"
          draggable="true" data-ag-ev="${o.id}" data-occ="${esc(o.occurrence_date)}"
          style="top:${top}px;height:${height}px;left:calc(${lPct}% + 2px);width:calc(${wPct}% - 4px)"
          title="${esc(`${o.start_time}–${o.end_time} · ${o.title}`)}">${inner}</div>`;
    }).join("");
    const nowLine = dIso === today && nowTop != null ? `<div class="ag-tg-now" style="top:${nowTop}px"></div>` : "";
    return `<div class="ag-tg-col${dIso === today ? " today" : ""}" data-ag-drop="${dIso}">${slots}${nowLine}${blocks}</div>`;
  }).join("");

  return `<div class="ag-tg-wrap">${hd}${allDayRow}<div class="ag-tg-body" style="grid-template-columns:${colsTemplate}">${hourCol}${dayCols}</div></div>`;
}

function agMonthView(occurrences, anchor, today, selKey) {
  const [r0, r1] = agWindowFor("month", anchor);
  const curMonth = anchor.slice(0, 7);
  const cells = [];
  for (let d = r0; d <= r1; d = agAddDays(d, 1)) {
    const items = occurrences.filter((o) => o.start_date <= d && o.end_date >= d);
    const visible = items.slice(0, 4);
    const extra = items.length - visible.length;
    const dNum = +d.slice(8, 10);
    cells.push(`<div class="ag-mo-cell${d.slice(0, 7) !== curMonth ? " out" : ""}${d === today ? " today" : ""}" data-ag-drop="${d}">
      <div class="ag-mo-cell-hd">
        <b>${dNum === 1 ? esc(agParse(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })) : dNum}</b>
        <button type="button" class="ag-day-add" data-ag="new-on" data-date="${d}" title="Ajouter le ${d}">+</button>
      </div>
      ${visible.map((o) => agOccCard(o, selKey)).join("")}
      ${extra > 0 ? `<div class="ag-mo-more">+${int(extra)} autre(s)</div>` : ""}
    </div>`);
  }
  return `<div class="ag-mo-head">${["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"].map((x) => `<div>${x}</div>`).join("")}</div>
    <div class="ag-mo-grid">${cells.join("")}</div>`;
}

function agListView(occurrences, today, selKey) {
  if (!occurrences.length) return `<div class="empty">Aucun événement sur la fenêtre sélectionnée.</div>`;
  const byDay = new Map();
  for (const o of occurrences) {
    const k = o.start_date;
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(o);
  }
  return `<div class="ag-list">${[...byDay.entries()].map(([dIso, list]) => {
    const lbl = dIso === today ? `Aujourd'hui · ${agParse(dIso).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}`
      : agParse(dIso).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    return `<div class="ag-list-day${dIso === today ? " today" : ""}">
      <div class="ag-list-day-hd"><span>${esc(lbl)}</span><span>${int(list.length)} séance(s)</span></div>
      ${list.map((o) => {
        const key = o.occurrence_id || `${o.id}:${o.occurrence_date}`;
        const isDone = o.status === "DONE";
        const meta = agSubjectMeta(o);
        const timeTxt = o.all_day ? "Toute la journée" : `${o.start_time} – ${o.end_time}`;
        return `<div class="ag-list-row${isDone ? " done" : ""}${selKey === key ? " sel" : ""}" data-ag-ev="${o.id}" data-occ="${esc(o.occurrence_date)}">
          <button type="button" class="ag-ev-chk${isDone ? " on" : ""}" data-ag="toggle" data-id="${o.id}" data-occ="${esc(o.occurrence_date)}">${isDone ? "✓" : ""}</button>
          <span class="ag-time-pill">${esc(timeTxt)}</span>
          <span class="ag-subj-badge">${esc(meta.badge)}</span>
          <div style="min-width:0">
            <div><b>${esc(o.title)}</b> ${o.is_recurring ? `<span class="badge">rép. · ${esc(AG_REC[o.recurrence_type] || o.recurrence_type)}</span>` : ""} ${o.priority === "HIGH" ? `<span class="badge neg">prioritaire</span>` : ""}</div>
            ${o.subject || o.location || o.notes ? `<div class="muted" style="font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc([o.subject, o.location, o.notes].filter(Boolean).join(" · "))}</div>` : ""}
          </div>
          <div class="ag-list-acts">
            ${btn("+1 j", { ag: "shift1", id: o.id, occ: o.occurrence_date }, "btn-ghost btn-xs")}
            ${btn("Modifier", { ag: "edit-btn", id: o.id, occ: o.occurrence_date }, "btn-ghost btn-xs")}
          </div>
        </div>`;
      }).join("")}
    </div>`;
  }).join("")}</div>`;
}

function agTimerHtml(ev) {
  if (!ev || !ev.id) return "";
  const occ = ev.occurrence_date || ev.start_date;
  const isThis = AG_TIMER && AG_TIMER.eventId === ev.id && AG_TIMER.occDate === occ;
  const durMin = ev.duration_min || Math.max(15, agMin(ev.end_time) - agMin(ev.start_time));
  const elapsedMin = Math.floor(agTimerElapsedMs() / 60000);
  const loggedTxt = ev.actual_min != null ? `${int(ev.actual_min)} min logguées / ${int(durMin)} min prévues` : `${int(durMin)} min prévues`;
  return `<div class="ag-timer${isThis && AG_TIMER.running ? " running" : ""}">
    <div class="ag-timer-top">
      <div>
        <div class="ag-ev-top" style="margin-bottom:2px"><span>CHRONO FOCUS</span></div>
        <div class="ag-timer-meta">${esc(loggedTxt)}</div>
      </div>
      ${isThis
        ? `<div style="display:flex;align-items:center;gap:6px">
            <span class="ag-timer-clock" id="ag-timer-clock">${agFmtClock(agTimerElapsedMs() / 1000)}</span>
            ${btn(AG_TIMER.running ? "Pause" : "Reprendre", { ag: "timer-pause" }, AG_TIMER.running ? "btn-ghost btn-xs" : "btn ag-btn-amber btn-xs")}
            ${btn("Terminer", { ag: "timer-stop", id: ev.id, occ }, "btn ag-btn-emerald btn-xs")}
          </div>`
        : `<div style="display:flex;align-items:center;gap:6px">
            ${btn(`▶ Lancer ${int(durMin)}m`, { ag: "timer-start", id: ev.id, occ, min: durMin }, "btn ag-btn-primary btn-xs")}
          </div>`}
    </div>
    <div class="ag-timer-manual">
      <span>Ajout rapide durée réelle :</span>
      <input class="input mono" type="number" min="1" max="720" placeholder="${int(Math.max(15, elapsedMin || durMin))}" data-ag-manual-min>
      <span>min</span>
      ${btn("Logguer", { ag: "timer-log", id: ev.id, occ }, "btn-ghost btn-xs")}
      ${btn("+ Fait", { ag: "timer-log", id: ev.id, occ, done: "1" }, "btn ag-btn-emerald btn-xs")}
    </div>
  </div>`;
}

function agChecklistHtml(ev, st) {
  const cl = ev.checklist || [];
  const open = cl.filter((x) => !x.done);
  const done = cl.filter((x) => x.done);
  const pctDone = cl.length ? Math.round((done.length / cl.length) * 100) : 0;

  if (!ev.id) {
    return `<div class="ag-cl">
      <div class="ag-cl-hd"><span>Todo list / Objectifs de séance</span><span>1 ligne = 1 case</span></div>
      <textarea class="input" name="checklist_text" rows="4" placeholder="- Revoir le cours&#10;- Résoudre Exo 1 & 2&#10;- Page blanche 10 min">${esc(ev.checklist_text || "")}</textarea>
    </div>`;
  }

  const row = (x) => `<li class="ag-cl-it${x.done ? " done" : ""}" data-cl-id="${esc(x.id)}">
    <button type="button" class="ag-ev-chk${x.done ? " on" : ""}" data-ag="cl-toggle" data-id="${ev.id}" data-cid="${esc(x.id)}">${x.done ? "✓" : ""}</button>
    <span>${esc(x.text)}</span>
    <button type="button" class="pt-x" style="opacity:0.6" data-ag="cl-del" data-id="${ev.id}" data-cid="${esc(x.id)}" title="Retirer">×</button>
  </li>`;

  return `<div class="ag-cl">
    <div class="ag-cl-hd"><span>Objectifs de la séance</span><span>${int(done.length)}/${int(cl.length)} faits${cl.length ? ` (${pctDone}%)` : ""}</span></div>
    ${cl.length ? `<div class="ag-cl-prog${pctDone === 100 ? " full" : ""}"><i style="width:${pctDone}%"></i></div>` : ""}
    ${open.length ? `<ul class="ag-cl-list">${open.map(row).join("")}</ul>` : (cl.length ? `<div class="pos" style="font-size:11.5px;font-weight:600">Toutes les étapes de la séance sont cochées.</div>` : `<div class="muted" style="font-size:11.5px">Aucune case à cocher encore.</div>`)}
    ${done.length ? `<button type="button" class="ag-cl-done-btn" data-ag="cl-toggle-done">${st.showDoneCl ? `▾ Masquer ${done.length} action(s) terminée(s)` : `▸ Afficher ${done.length} action(s) terminée(s)`}</button>
      ${st.showDoneCl ? `<ul class="ag-cl-list">${done.map(row).join("")}</ul>` : ""}` : ""}
    <div class="ag-cl-add">
      <input class="input" data-ag-cl-input placeholder="Ajouter une action à cocher (Entrée)…" autocomplete="off">
      ${btn("+", { ag: "cl-add", id: ev.id }, "btn-ghost btn-xs")}
    </div>
  </div>`;
}

function agProgressHtml(progress, { compact = false, activeQ = "" } = {}) {
  const list = progress || [];
  if (!list.length) return "";
  return `<div class="ag-prog-strip${compact ? " compact" : ""}">${list.map((p) => {
    const qKey = p.key === "ANKI" ? "Anki" : p.key;
    const isOn = (activeQ || "").toLowerCase() === qKey.toLowerCase();
    const dLeft = int(p.days_left);
    const jBadge = dLeft > 0 ? `J-${dLeft}` : (dLeft === 0 ? "Aujourd'hui" : "Passé");
    const extra = p.key === "ANKI" && p.cards_total
      ? ` · ${int(p.cards_due)}/${int(p.cards_total)} cartes dues`
      : ` · ${int(p.sessions_done)}/${int(p.sessions_total)} blocs`;
    return `<button type="button" class="ag-prog-card tone-${esc(p.tone || "eco")}${isOn ? " on" : ""}" data-ag="subj-filter" data-q="${esc(qKey)}" title="Filtrer ${esc(p.label)} · Partiel ${esc(p.exam_date)}">
      <div class="ag-prog-top">
        <span class="ag-prog-name">${esc(compact ? p.short : p.label)}</span>
        <span class="ag-prog-j">${esc(jBadge)}</span>
      </div>
      <div class="ag-prog-mid">
        <span class="ag-prog-bar"><i style="width:${int(p.pct)}%"></i></span>
        <span class="ag-prog-pct">${int(p.pct)} %</span>
      </div>
      <div class="ag-prog-sub">${int(p.done_items)}/${int(p.total_items)} étapes${esc(extra)}</div>
    </button>`;
  }).join("")}</div>`;
}

function agEfficiencyHtml(eff, occs) {
  if (!eff) return "";
  const plannedWeekMin = (occs || []).reduce((s, o) => s + (o.duration_min || 0), 0);
  const ratio = eff.pace_ratio;
  const paceTxt = ratio == null ? "—" : `${num(ratio, 2)}× (${ratio <= 1 ? `${Math.round((1 - ratio) * 100)} % plus rapide` : `+${Math.round((ratio - 1) * 100)} %`})`;
  const paceCls = ratio == null ? "" : ratio <= 1 ? "pos" : "warn";
  return `<div class="ag-eff">
    <div class="ag-eff-cell"><span>Temps moyen / séance</span><b>${eff.avg_session_min != null ? `${num(eff.avg_session_min, 0)} min` : "—"}</b><small>${eff.avg_estimated_min != null ? `vs ${num(eff.avg_estimated_min, 0)} min prévues` : `${int(Math.round(plannedWeekMin / 60))} h planifiées sur fenêtre`}</small></div>
    <div class="ag-eff-cell"><span>Allure réel / prévu</span><b class="${paceCls}">${esc(paceTxt)}</b><small>${eff.sessions_logged ? `sur ${int(eff.sessions_logged)} séance(s) mesurée(s)` : "lancer le chrono pour calibrer"}</small></div>
    <div class="ag-eff-cell"><span>Temps / objectif coché</span><b>${eff.avg_per_subtask_min != null ? `${num(eff.avg_per_subtask_min, 1)} min` : "—"}</b><small>par case validée</small></div>
    <div class="ag-eff-cell"><span>Cumul focus mesuré</span><b>${eff.total_actual_min ? `${int(eff.total_actual_min)} min` : "0 min"}</b><small>${Object.keys(eff.by_category || {}).map((k) => `${k}: ${int(eff.by_category[k].avg_min)}m`).join(" · ") || "aucun log encore"}</small></div>
  </div>`;
}

function agEditorHtml(ev, subjects, { inline = false, today = "", st = null } = {}) {
  if (!ev) {
    return inline ? "" : `<aside class="ag-editor">
      <div class="ag-ed-head"><h4>Session &amp; Éditeur</h4>${btn("+ Nouveau", { ag: "new" }, "btn ag-btn-primary btn-xs")}</div>
      <p class="muted" style="font-size:12.5px;margin:0">Cliquer sur une séance pour lancer le chrono Focus, cocher la todo list ou modifier date, horaire et récurrence.</p>
      <div style="margin-top:12px;display:flex;flex-direction:column;gap:6px">
        ${btn("Nouvelle révision EDHEC (1h30)", { ag: "preset-edhec" }, "btn-ghost btn-sm")}
        ${btn("Nouvelle session Anki quotidienne", { ag: "preset-anki" }, "btn-ghost btn-sm")}
        ${btn("Nouveau bloc Quant hebdo", { ag: "preset-quant" }, "btn-ghost btn-sm")}
      </div>
    </aside>`;
  }
  const sel = (name, map, val) => `<select class="input" name="${name}">${Object.entries(map).map(([k, l]) => `<option value="${k}" ${k === val ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  const rtype = ev.recurrence_type || "NONE";
  const rdays = new Set((ev.recurrence_days || []).map(Number));
  const showWeekdays = rtype === "WEEKLY" || rtype === "BIWEEKLY";
  const showInterval = rtype === "DAILY" || rtype === "WEEKLY" || rtype === "MONTHLY" || rtype === "CUSTOM_DAYS";
  const isRecExisting = Boolean(ev.id && ev.is_recurring && ev.occurrence_date);
  const scopeVal = ev.scope || "series";

  const scopeBlock = isRecExisting ? `<div class="ag-scope-box">
    <div style="font-weight:600">Événement récurrent (${esc(AG_REC[rtype] || rtype)})</div>
    <label style="display:flex;gap:6px;align-items:center;cursor:pointer"><input type="radio" name="scope" value="series" ${scopeVal === "series" ? "checked" : ""}> Modifier toute la série</label>
    <label style="display:flex;gap:6px;align-items:center;cursor:pointer"><input type="radio" name="scope" value="occurrence" ${scopeVal === "occurrence" ? "checked" : ""}> Détacher uniquement la séance du <b>${esc(ev.occurrence_date)}</b></label>
  </div>` : `<input type="hidden" name="scope" value="series">`;

  return `<aside class="${inline ? "ag-editor-inline" : "ag-editor"}">
    <div class="ag-ed-head">
      <h4>${ev.id ? esc(ev.title || "Séance") : "Nouvel événement"}</h4>
      <div style="display:flex;gap:4px">
        ${ev.id ? btn("Dupliquer", { ag: "dup" }, "btn-ghost btn-xs") : ""}
        ${btn(inline ? "Fermer" : "Réinitialiser", { ag: "close-ed" }, "btn-ghost btn-xs")}
      </div>
    </div>
    ${agTimerHtml(ev)}
    ${agChecklistHtml(ev, st || { showDoneCl: false })}
    <datalist id="ag-subjects">${(subjects || []).map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
    <form class="ag-ed-form" id="ag-form">
      ${ev.id ? `<input type="hidden" name="id" value="${ev.id}">` : ""}
      ${ev.occurrence_date ? `<input type="hidden" name="occurrence_date" value="${esc(ev.occurrence_date)}">` : ""}
      ${scopeBlock}
      <details ${ev.id ? "" : "open"}>
        <summary style="cursor:pointer;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);padding:4px 0">Paramètres, Horaire &amp; Récurrence</summary>
        <div class="${inline ? "ag-ed-inline-cols" : ""}" style="${inline ? "margin-top:8px" : "display:flex;flex-direction:column;gap:9px;margin-top:8px"}">
          <div style="display:flex;flex-direction:column;gap:8px">
            <label class="ag-f"><span>Titre</span><input class="input" name="title" value="${esc(ev.title || "")}" placeholder="ex. Révision EDHEC · Portfolio Ch3" required></label>
            <div class="ag-ed-grid">
              <label class="ag-f"><span>Catégorie</span>${sel("category", AG_CAT, ev.category || "REVISION")}</label>
              <label class="ag-f"><span>Priorité</span>${sel("priority", AG_PRIO, ev.priority || "NORMAL")}</label>
            </div>
            <label class="ag-f"><span>Matière / Thème</span><input class="input" name="subject" list="ag-subjects" value="${esc(ev.subject || "")}" placeholder="ex. Econometrics · E1"></label>
            <div class="ag-ed-grid">
              <label class="ag-f"><span>Statut</span>${sel("status", AG_STAT, ev.status || "PLANNED")}</label>
              <label class="ag-f"><span>Lieu / Lien</span><input class="input" name="location" value="${esc(ev.location || "")}" placeholder="Bureau, #learning…"></label>
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px">
            <div class="ag-ed-grid">
              <label class="ag-f"><span>Date début</span><input class="input" type="date" name="start_date" value="${esc(ev.start_date || today)}" required></label>
              <label class="ag-f"><span>Date fin</span><input class="input" type="date" name="end_date" value="${esc(ev.end_date || ev.start_date || today)}"></label>
            </div>
            <label class="ag-chk-lbl"><input type="checkbox" name="all_day" ${ev.all_day ? "checked" : ""}> Toute la journée</label>
            <div class="ag-ed-grid">
              <label class="ag-f"><span>Heure début</span><input class="input mono" type="time" name="start_time" value="${esc(ev.start_time || "09:00")}" ${ev.all_day ? "disabled" : ""}></label>
              <label class="ag-f"><span>Heure fin</span><input class="input mono" type="time" name="end_time" value="${esc(ev.end_time || "10:00")}" ${ev.all_day ? "disabled" : ""}></label>
            </div>
            <div class="ag-dur-pills">
              <span class="muted" style="font-size:11px;align-self:center">Durée :</span>
              ${[["30m", 30], ["1h", 60], ["1h30", 90], ["2h", 120], ["2h20", 140], ["3h", 180]].map(([l, m]) => `<button type="button" class="btn btn-ghost btn-xs" data-ag="dur" data-min="${m}">${l}</button>`).join("")}
            </div>
            <label class="ag-f"><span>Notes complémentaires</span><textarea class="input" name="notes" placeholder="Sources, remarques…">${esc(ev.notes || "")}</textarea></label>
          </div>
          <div class="ag-rec-box">
            <label class="ag-f"><span>Récurrence</span>${sel("recurrence_type", AG_REC, rtype)}</label>
            <input type="hidden" name="recurrence_days" value="${[...rdays].sort((a, b) => a - b).join(",")}">
            ${showInterval ? `<label class="ag-f"><span>Intervalle (tous les N)</span><input class="input mono" type="number" name="recurrence_interval" min="1" max="365" value="${int(ev.recurrence_interval || 1)}"></label>` : `<input type="hidden" name="recurrence_interval" value="${int(ev.recurrence_interval || 1)}">`}
            ${showWeekdays ? `<div class="ag-f"><span>Jours actifs</span><div class="ag-wd-row">${AG_WD.map((l, idx) => `<button type="button" class="ag-wd-btn${rdays.has(idx) ? " on" : ""}" data-ag="wd" data-wd="${idx}">${l}</button>`).join("")}</div></div>` : ""}
            ${rtype !== "NONE" ? `<div class="ag-ed-grid">
              <label class="ag-f"><span>Fin (date)</span><input class="input" type="date" name="recurrence_end" value="${esc(ev.recurrence_end || "")}"></label>
              <label class="ag-f"><span>Ou max séances</span><input class="input mono" type="number" name="recurrence_count" min="1" max="500" placeholder="illimité" value="${ev.recurrence_count || ""}"></label>
            </div>` : ""}
          </div>
        </div>
      </details>
      <div class="ag-ed-foot">
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button class="btn btn-sm" type="submit">${ev.id ? "Enregistrer" : "Créer"}</button>
          ${ev.id ? btn(ev.status === "DONE" ? "Rouvrir" : "Marquer fait", { ag: "toggle", id: ev.id, occ: ev.occurrence_date || ev.start_date }, "btn-ghost btn-sm") : ""}
        </div>
        ${ev.id ? `<div style="display:flex;gap:4px;flex-wrap:wrap">
          ${isRecExisting ? btn("Suppr. séance", { ag: "del-occ", id: ev.id, occ: ev.occurrence_date }, "btn-ghost btn-xs") : ""}
          ${btn(isRecExisting ? "Suppr. série" : "Supprimer", { ag: "del-series", id: ev.id }, "btn-ghost btn-xs")}
        </div>` : ""}
      </div>
    </form>
  </aside>`;
}

function agHtml(mode, st) {
  const d = st.data || { today: agIso(new Date()), occurrences: [], counts: {}, subjects: [], efficiency: null };
  const today = d.today || agIso(new Date());
  const anchor = st.anchor || today;
  const items = agFiltered(st);
  const selKey = agSelectedKey(st);
  const viewModes = mode === "dash"
    ? [["week", "Semaine"], ["month", "Mois"], ["list", "Liste"]]
    : [["day", "Jour"], ["week", "Semaine"], ["month", "Mois"], ["list", "Liste"]];

  let bodyView = "";
  if (st.view === "day") bodyView = agTimeGrid(items, [anchor], today, selKey);
  else if (st.view === "week") {
    if (mode === "dash") bodyView = agWeekStrip(items, anchor, today, selKey);
    else {
      const m = agMonday(anchor);
      bodyView = agTimeGrid(items, Array.from({ length: 7 }, (_, i) => agAddDays(m, i)), today, selKey);
    }
  } else if (st.view === "month") bodyView = agMonthView(items, anchor, today, selKey);
  else bodyView = agListView(items, today, selKey);

  const bar = `<div class="ag-bar">
    <div class="ag-bar-grp">
      ${btn("‹", { ag: "prev" }, "btn-ghost btn-xs")}
      ${btn("Aujourd'hui", { ag: "today" }, "btn-ghost btn-xs")}
      ${btn("›", { ag: "next" }, "btn-ghost btn-xs")}
      <span class="ag-title-range">${esc(agRangeTitle(st.view, anchor))}</span>
    </div>
    <div class="ag-bar-grp">
      <div class="seg">${viewModes.map(([k, l]) => `<button type="button" data-ag="view" data-view="${k}" class="${st.view === k ? "on" : ""}">${esc(l)}</button>`).join("")}</div>
      ${btn("+ Événement", { ag: "new" }, "btn ag-btn-primary btn-xs")}
      ${mode === "page" ? `${btn("Importer Horacle OS / Learning", { ag: "import" }, "btn-ghost btn-xs")}
        <a class="btn btn-ghost btn-xs" href="/api/agenda/ics?start=${esc(d.start || "")}&amp;end=${esc(d.end || "")}">.ics</a>` : ""}
    </div>
  </div>`;

  const catDots = { REVISION: "anki", EDHEC: "eco", QUANT: "fav", TRADING: "exam", PERSO: "" };
  const filters = `<div class="ag-filters">
    <div class="ag-cats">
      <button type="button" class="ag-cat-btn${!st.cat ? " on" : ""}" data-ag="cat" data-cat="">Tous</button>
      ${Object.entries(AG_CAT).map(([k, l]) => `<button type="button" class="ag-cat-btn${st.cat === k ? " on" : ""}" data-ag="cat" data-cat="${k}">${catDots[k] ? `<i class="ag-dot ${catDots[k]}"></i>` : ""}${esc(l)}</button>`).join("")}
    </div>
    <div class="ag-bar-grp">
      <input class="input ag-search" data-ag-search placeholder="Filtrer titre, matière…" value="${esc(st.q || "")}">
      <label class="ag-chk-lbl"><input type="checkbox" data-ag-hidedone ${st.hideDone ? "checked" : ""}> Masquer faits</label>
    </div>
  </div>
  <div class="ag-legend">
    <span><i class="ag-dot eco"></i>Econometrics</span>
    <span><i class="ag-dot fav"></i>FAV / Quant</span>
    <span><i class="ag-dot clim"></i>Climate Finance</span>
    <span><i class="ag-dot anki"></i>Anki / Révision</span>
    <span><i class="ag-dot exam"></i>Jour J / Trading</span>
  </div>`;

  if (mode === "dash") {
    const c = d.counts || {};
    const sum = `${int(c.today_open)} à faire aujourd'hui · ${int(c.week)} cette semaine · ${int(c.revisions_upcoming)} révision(s) à venir`;
    return `<div class="block-head"><h3>Agenda</h3><span class="muted">${esc(sum)}</span>
        <span class="refresh-state"><a href="#perso/agenda" style="font-size:12px;margin-right:8px">Agenda complet →</a>${btn("Relire", { ag: "reload" }, "btn-ghost btn-sm")}</span></div>
      ${agProgressHtml(d.subject_progress, { compact: true, activeQ: st.q || "" })}
      <div class="ag-main">${bar}${filters}${bodyView}</div>
      ${agEditorHtml(st.editing, d.subjects, { inline: true, today, st })}`;
  }
  return `<div class="ag-layout">
    <div class="ag-main">${agProgressHtml(d.subject_progress, { compact: false, activeQ: st.q || "" })}${agEfficiencyHtml(d.efficiency, items)}${bar}${filters}${bodyView}</div>
    ${agEditorHtml(st.editing, d.subjects, { inline: false, today, st })}
  </div>`;
}

async function agLoad(host, mode) {
  const st = AG_STATE[mode];
  const anchor = st.anchor || agIso(new Date());
  const [r0, r1] = agWindowFor(st.view, anchor);
  const d = await apiFetch(`/api/agenda?start=${r0}&end=${r1}`).catch((e) => ({ ok: false, error: e.message }));
  if (!host.isConnected) return;
  if (d.ok === false) { setHtml(host, failed(d, "Agenda")); return; }
  st.data = d;
  if (!st.anchor) st.anchor = d.today;
  if (st.editing && st.editing.id) {
    const fresh = (d.occurrences || []).find((x) => x.id === st.editing.id && (!st.editing.occurrence_date || x.occurrence_date === st.editing.occurrence_date))
      || (d.events || []).find((x) => x.id === st.editing.id);
    if (fresh) {
      st.editing = {
        ...fresh,
        occurrence_date: st.editing.occurrence_date || fresh.occurrence_date || fresh.start_date,
        is_recurring: Boolean(fresh.is_recurring ?? (fresh.recurrence_type !== "NONE")),
        scope: st.editing.scope || "series",
      };
    }
  }
  if (mode === "page") {
    const c = d.counts || {};
    setPageStatus([
      { key: "ag-td", label: "Aujourd'hui", value: `${int(c.today_open)}/${int(c.today)}` },
      { key: "ag-wk", label: "Cette semaine", value: int(c.week) },
      { key: "ag-rev", label: "Révisions à venir", value: int(c.revisions_upcoming), tone: c.revisions_upcoming ? "pos" : "" },
      c.overdue ? { key: "ag-late", label: "En retard", value: int(c.overdue), tone: "warn" } : null,
    ]);
  }
  setHtml(host, agHtml(mode, st));
}

function agSyncFormDraft(form, st) {
  if (!form || !st.editing) return;
  const f = new FormData(form);
  const daysStr = String(f.get("recurrence_days") || "");
  st.editing = {
    ...st.editing,
    title: String(f.get("title") || ""),
    category: String(f.get("category") || "REVISION"),
    priority: String(f.get("priority") || "NORMAL"),
    status: String(f.get("status") || "PLANNED"),
    subject: String(f.get("subject") || ""),
    location: String(f.get("location") || ""),
    start_date: String(f.get("start_date") || ""),
    end_date: String(f.get("end_date") || ""),
    all_day: form.all_day ? form.all_day.checked : false,
    start_time: String(f.get("start_time") || st.editing.start_time || "09:00"),
    end_time: String(f.get("end_time") || st.editing.end_time || "10:00"),
    notes: String(f.get("notes") || ""),
    checklist_text: f.get("checklist_text") != null ? String(f.get("checklist_text")) : st.editing.checklist_text,
    recurrence_type: String(f.get("recurrence_type") || "NONE"),
    recurrence_interval: +(f.get("recurrence_interval") || 1),
    recurrence_days: daysStr ? daysStr.split(",").map(Number) : [],
    recurrence_end: String(f.get("recurrence_end") || ""),
    recurrence_count: f.get("recurrence_count") ? +f.get("recurrence_count") : "",
    scope: String(f.get("scope") || "series"),
  };
}

function agBind(host, mode) {
  if (host.dataset.agBound) return;
  host.dataset.agBound = "1";
  const st = AG_STATE[mode];
  const paint = () => setHtml(host, agHtml(mode, st));
  const reloadBoth = async () => {
    await agLoad(host, mode);
    const otherHost = mode === "page" ? $("#ov-agenda") : $("#ag-page-root");
    if (otherHost && otherHost.isConnected) await agLoad(otherHost, mode === "page" ? "dash" : "page");
    if ($("#ov-today")) loadToday();
  };

  host.addEventListener("change", (e) => {
    if (e.target.matches("[data-ag-hidedone]")) { st.hideDone = e.target.checked; paint(); return; }
    const form = e.target.closest("#ag-form");
    if (!form) return;
    if (e.target.name === "all_day" || e.target.name === "recurrence_type") {
      agSyncFormDraft(form, st);
      paint();
    }
  });

  host.addEventListener("input", (e) => {
    if (e.target.matches("[data-ag-search]")) {
      st.q = e.target.value;
      const pos = e.target.selectionStart;
      paint();
      const inp = host.querySelector("[data-ag-search]");
      if (inp) { inp.focus(); inp.setSelectionRange(pos, pos); }
    }
  });

  host.addEventListener("keydown", async (e) => {
    if (e.key === "Enter" && e.target.matches("[data-ag-cl-input]")) {
      e.preventDefault();
      const text = e.target.value.trim();
      const eid = st.editing && st.editing.id;
      if (!text || !eid) return;
      try {
        await post(`/api/agenda/events/${eid}/checklist`, { action: "add", text });
        await reloadBoth();
        host.querySelector("[data-ag-cl-input]")?.focus();
      } catch (err) { toast(err.message, true); }
    }
  });

  host.addEventListener("submit", async (e) => {
    const form = e.target.closest("#ag-form");
    if (!form) return;
    e.preventDefault();
    agSyncFormDraft(form, st);
    const ed = st.editing;
    const clLines = !ed.id && ed.checklist_text
      ? ed.checklist_text.split("\n").map((s) => s.replace(/^[-*•\[\]x ]+/i, "").trim()).filter(Boolean).map((text) => ({ text, done: false }))
      : undefined;
    const payload = {
      ...(ed.id ? { id: ed.id } : {}),
      ...(ed.occurrence_date ? { occurrence_date: ed.occurrence_date } : {}),
      scope: ed.scope || "series",
      title: ed.title.trim(),
      category: ed.category,
      priority: ed.priority,
      status: ed.status,
      subject: ed.subject.trim(),
      location: ed.location.trim(),
      notes: ed.notes.trim(),
      ...(clLines ? { checklist: clLines } : {}),
      start_date: ed.start_date,
      end_date: ed.end_date || ed.start_date,
      all_day: Boolean(ed.all_day),
      start_time: ed.start_time,
      end_time: ed.end_time,
      recurrence_type: ed.recurrence_type,
      recurrence_interval: ed.recurrence_interval || 1,
      recurrence_days: ed.recurrence_days || [],
      recurrence_end: ed.recurrence_end || null,
      recurrence_count: ed.recurrence_count ? +ed.recurrence_count : null,
    };
    try {
      const r = await post("/api/agenda/events", payload);
      if (r && r.event) {
        st.editing = {
          ...r.event,
          occurrence_date: r.event.recurrence_type === "NONE" ? r.event.start_date : (ed.occurrence_date || r.event.start_date),
          is_recurring: r.event.recurrence_type !== "NONE",
          scope: "series",
        };
      }
      toast(ed.id ? "Événement enregistré" : "Événement créé");
      await reloadBoth();
    } catch (err) { toast(err.message, true); }
  });

  host.addEventListener("click", async (e) => {
    const actBtn = e.target.closest("[data-ag]");
    const evEl = e.target.closest("[data-ag-ev]");
    const slotEl = !actBtn && !evEl ? e.target.closest("[data-ag-slot]") : null;
    const today = (st.data && st.data.today) || agIso(new Date());

    if (actBtn) {
      e.stopPropagation();
      const a = actBtn.dataset.ag;
      if (a === "prev") { st.anchor = agShiftAnchor(st.view, st.anchor || today, -1); await agLoad(host, mode); return; }
      if (a === "next") { st.anchor = agShiftAnchor(st.view, st.anchor || today, 1); await agLoad(host, mode); return; }
      if (a === "today") { st.anchor = today; await agLoad(host, mode); return; }
      if (a === "reload") { await agLoad(host, mode); return; }
      if (a === "view") {
        st.view = actBtn.dataset.view;
        lsSet(mode === "dash" ? "horacle.agDashView" : "horacle.agPageView", st.view);
        await agLoad(host, mode);
        return;
      }
      if (a === "cat") { st.cat = actBtn.dataset.cat; paint(); return; }
      if (a === "subj-filter") {
        const q = actBtn.dataset.q || "";
        st.q = (st.q || "").toLowerCase() === q.toLowerCase() ? "" : q;
        paint();
        return;
      }
      if (a === "new") { st.editing = agBlankDraft(st.anchor || today); paint(); host.querySelector("#ag-form input[name='title']")?.focus(); return; }
      if (a === "new-on") { st.editing = agBlankDraft(actBtn.dataset.date || today); paint(); host.querySelector("#ag-form input[name='title']")?.focus(); return; }
      if (a === "preset-edhec") {
        st.editing = { ...agBlankDraft(st.anchor || today, "14:00", "15:30"), category: "EDHEC", priority: "HIGH", title: "Révision EDHEC · ", location: "Bureau · Page blanche", recurrence_type: "SPACED" };
        paint(); host.querySelector("#ag-form input[name='title']")?.focus(); return;
      }
      if (a === "preset-anki") {
        st.editing = { ...agBlankDraft(today, "08:30", "09:00"), category: "REVISION", title: "Cartes Anki & PolyGlot", location: "#learning/apprendre", recurrence_type: "WEEKDAYS" };
        paint(); return;
      }
      if (a === "preset-quant") {
        st.editing = { ...agBlankDraft(st.anchor || today, "17:30", "19:00"), category: "QUANT", title: "Curriculum Quant · ", location: "Bureau · Python", recurrence_type: "WEEKLY", recurrence_days: [((agParse(st.anchor || today).getDay() + 6) % 7)] };
        paint(); host.querySelector("#ag-form input[name='title']")?.focus(); return;
      }
      if (a === "close-ed") { st.editing = null; paint(); return; }
      if (a === "dup" && st.editing) {
        st.editing = { ...st.editing, id: null, source_ref: null, occurrence_date: null, status: "PLANNED", scope: "series" };
        paint(); toast("Copie prête à être enregistrée"); return;
      }
      if (a === "dur") {
        const form = host.querySelector("#ag-form");
        if (form) {
          agSyncFormDraft(form, st);
          const s = agMin(st.editing.start_time || "09:00");
          st.editing.all_day = false;
          st.editing.end_time = agMinStr(s + (+actBtn.dataset.min || 60));
          paint();
        }
        return;
      }
      if (a === "wd") {
        const form = host.querySelector("#ag-form");
        if (form) agSyncFormDraft(form, st);
        const w = +actBtn.dataset.wd;
        const set = new Set((st.editing.recurrence_days || []).map(Number));
        set.has(w) ? set.delete(w) : set.add(w);
        st.editing.recurrence_days = [...set].sort((x, y) => x - y);
        paint();
        return;
      }
      if (a === "toggle") {
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/toggle`, { occurrence_date: actBtn.dataset.occ || null });
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "shift1") {
        const occ = actBtn.dataset.occ || today;
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/move`, { start_date: agAddDays(occ, 1), scope: "occurrence", occurrence_date: occ });
          toast("Reporté au lendemain");
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "del-occ") {
        try {
          await api(`/api/agenda/events/${+actBtn.dataset.id}?scope=occurrence&occurrence_date=${encodeURIComponent(actBtn.dataset.occ)}`, { method: "DELETE" });
          st.editing = null;
          toast("Séance retirée de la série");
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "del-series") {
        try {
          await api(`/api/agenda/events/${+actBtn.dataset.id}?scope=series`, { method: "DELETE" });
          st.editing = null;
          toast("Événement supprimé");
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "import") {
        try {
          const r = await post("/api/agenda/import_revisions");
          toast(`Révisions importées : +${int(r.inserted)} nouvelle(s) sur ${int(r.candidates)} analysée(s)`);
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "cl-toggle") {
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/checklist`, { action: "toggle", item_id: actBtn.dataset.cid });
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "cl-del") {
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/checklist`, { action: "delete", item_id: actBtn.dataset.cid });
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "cl-add") {
        const inp = host.querySelector("[data-ag-cl-input]");
        const text = inp ? inp.value.trim() : "";
        if (!text) { inp?.focus(); return; }
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/checklist`, { action: "add", text });
          await reloadBoth();
          host.querySelector("[data-ag-cl-input]")?.focus();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "cl-toggle-done") {
        st.showDoneCl = !st.showDoneCl;
        paint();
        return;
      }
      if (a === "timer-start") {
        AG_TIMER = {
          eventId: +actBtn.dataset.id, occDate: actBtn.dataset.occ || today,
          plannedMin: +(actBtn.dataset.min || 60), pausedMs: 0, startedAt: Date.now(), running: true,
        };
        agTimerSave();
        paint();
        toast(`Chrono lancé (${AG_TIMER.plannedMin} min)`);
        return;
      }
      if (a === "timer-pause" && AG_TIMER) {
        if (AG_TIMER.running) {
          AG_TIMER.pausedMs = agTimerElapsedMs();
          AG_TIMER.startedAt = null;
          AG_TIMER.running = false;
        } else {
          AG_TIMER.startedAt = Date.now();
          AG_TIMER.running = true;
        }
        agTimerSave();
        paint();
        return;
      }
      if (a === "timer-stop") {
        const mins = Math.max(1, Math.round(agTimerElapsedMs() / 60000));
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/timer`, {
            actual_min: mins, occurrence_date: actBtn.dataset.occ || today,
          });
          AG_TIMER = null;
          agTimerSave();
          toast(`Séance enregistrée : +${mins} min`);
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "timer-log") {
        const inp = host.querySelector("[data-ag-manual-min]");
        const raw = inp && inp.value ? +inp.value : Math.max(1, Math.round(agTimerElapsedMs() / 60000) || +(inp?.placeholder || 30));
        try {
          await post(`/api/agenda/events/${+actBtn.dataset.id}/timer`, {
            actual_min: raw, occurrence_date: actBtn.dataset.occ || today, mark_done: actBtn.dataset.done === "1",
          });
          toast(`Durée logguée : +${raw} min`);
          await reloadBoth();
        } catch (err) { toast(err.message, true); }
        return;
      }
      if (a === "edit-btn" && evEl) {
        const occ = (st.data?.occurrences || []).find((x) => x.id === +actBtn.dataset.id && x.occurrence_date === actBtn.dataset.occ);
        if (occ) { st.editing = { ...occ, scope: "series" }; paint(); }
        return;
      }
    }

    if (evEl) {
      const id = +evEl.dataset.agEv, occDate = evEl.dataset.occ;
      const occ = (st.data?.occurrences || []).find((x) => x.id === id && x.occurrence_date === occDate)
        || (st.data?.events || []).find((x) => x.id === id);
      if (occ) {
        st.editing = { ...occ, occurrence_date: occDate || occ.start_date, is_recurring: Boolean(occ.is_recurring ?? (occ.recurrence_type !== "NONE")), scope: "series" };
        paint();
        if (mode === "dash") host.querySelector(".ag-editor-inline")?.scrollIntoView({ block: "nearest" });
      }
      return;
    }

    if (slotEl) {
      const dt = slotEl.dataset.agSlot, hr = slotEl.dataset.hour;
      st.editing = agBlankDraft(dt, hr, agMinStr(agMin(hr) + 60));
      paint();
      host.querySelector("#ag-form input[name='title']")?.focus();
    }
  });

  // Glisser-déposer pour déplacer date et/ou heure
  host.addEventListener("dragstart", (e) => {
    const cardEl = e.target.closest?.("[data-ag-ev][draggable]");
    if (!cardEl) return;
    e.dataTransfer.setData("application/json", JSON.stringify({ id: +cardEl.dataset.agEv, occ: cardEl.dataset.occ }));
    e.dataTransfer.effectAllowed = "move";
  });
  host.addEventListener("dragover", (e) => {
    const zone = e.target.closest("[data-ag-drop]");
    if (!zone) return;
    e.preventDefault();
    host.querySelectorAll("[data-ag-drop].over").forEach((x) => x !== zone && x.classList.remove("over"));
    zone.classList.add("over");
  });
  host.addEventListener("dragleave", (e) => {
    const zone = e.target.closest("[data-ag-drop]");
    if (zone && !zone.contains(e.relatedTarget)) zone.classList.remove("over");
  });
  host.addEventListener("drop", async (e) => {
    const zone = e.target.closest("[data-ag-drop]");
    if (!zone) return;
    e.preventDefault();
    zone.classList.remove("over");
    let info = null;
    try { info = JSON.parse(e.dataTransfer.getData("application/json") || "null"); } catch { info = null; }
    if (!info || !info.id) return;
    const targetDate = zone.dataset.agDrop;
    const slot = e.target.closest("[data-ag-slot]");
    const startTime = slot ? slot.dataset.hour : undefined;
    if (targetDate === info.occ && !startTime) return;
    try {
      await post(`/api/agenda/events/${info.id}/move`, {
        start_date: targetDate,
        ...(startTime ? { start_time: startTime } : {}),
        scope: "occurrence",
        occurrence_date: info.occ,
      });
      toast(`Déplacé au ${targetDate}${startTime ? ` à ${startTime}` : ""}`);
      await reloadBoth();
    } catch (err) { toast(err.message, true); }
  });
}

async function loadAgendaDash(el) {
  const host = $("#ov-agenda", el || document);
  if (!host) return;
  agBind(host, "dash");
  await agLoad(host, "dash");
}

VIEWS.agenda = async (el) => {
  el.innerHTML = `<div id="ag-page-root"><div class="skeleton">Lecture de l'agenda…</div></div>`;
  const root = $("#ag-page-root", el);
  agBind(root, "page");
  await agLoad(root, "page");
  S.timers.push(setInterval(() => {
    if (!AG_TIMER || !AG_TIMER.running) return;
    const ck = $("#ag-timer-clock", root);
    if (ck) ck.textContent = agFmtClock(agTimerElapsedMs() / 1000);
  }, 1000));
};

// ── Perso › Objectifs : objectifs mesurés et habitudes (orchestrator/perso.py) ──────────────────────────────
const OG_H = { "1W": "1 semaine", "1M": "1 mois", "3M": "3 mois", "1Y": "1 an", "3Y": "3 ans" };
const OG_M = { NUMERIC: "chiffre", LEVEL: "niveau", MILESTONE: "jalon" };
const OG = { data: null };

function ogPace(g) {
  if (g.status !== "ACTIVE") return g.status === "DONE" ? `<span class="pos">atteint</span>` : "";
  if (g.pace == null) return "";
  const pts = Math.round(Math.abs(g.pace) * 100);
  if (g.pace >= -0.05) return g.pace > 0.05 ? `<span class="pos">en avance de ${pts} pts</span>` : "dans les temps";
  return `<span class="${g.pace > -0.2 ? "warn" : "neg"}">en retard de ${pts} pts</span>`;
}

function ogGoal(g) {
  const val = g.metric === "MILESTONE" ? (g.progress >= 1 ? "franchi" : "à franchir")
    : `${num(g.current_value, g.current_value % 1 ? 1 : 0)} / ${num(g.target_value, g.target_value % 1 ? 1 : 0)}${g.unit ? ` ${esc(g.unit)}` : ""}`;
  const left = g.days_left == null ? "" : g.days_left < 0 ? `<span class="neg">échu depuis ${int(-g.days_left)} j</span>` : `${int(g.days_left)} j restants`;
  const check = g.status !== "ACTIVE" ? ""
    : g.metric === "MILESTONE" ? `<button class="btn btn-ghost btn-sm" data-og="milestone">${g.progress >= 1 ? "Rouvrir le jalon" : "Jalon franchi"}</button>`
      : `<form class="og-check" data-id="${g.id}"><input class="input" name="value" inputmode="decimal" placeholder="${esc(num(g.current_value, 1))}" aria-label="nouvelle valeur"><button class="btn btn-sm" type="submit">Relever</button></form>`;
  return `<div class="og-goal ${g.status.toLowerCase()}" data-id="${g.id}">
    <div class="og-main"><b>${esc(g.title)}</b>
      <div class="meta">${esc(g.domain.toLowerCase())} · ${esc(OG_H[g.horizon] || g.horizon)} · ${esc(OG_M[g.metric] || g.metric)} · échéance ${esc(ptDay(g.due_day))}${left ? ` · ${left}` : ""}${g.tasks.n ? ` · tâches ${int(g.tasks.done)}/${int(g.tasks.n)}` : ""}</div></div>
    <div class="og-prog"><div class="og-bar"><i style="width:${(g.progress || 0) * 100}%"></i>${g.elapsed != null && g.status === "ACTIVE" ? `<u style="left:${g.elapsed * 100}%" title="part du délai écoulée : ${pct(g.elapsed, 0)}"></u>` : ""}</div>
      <div class="meta"><b>${val}</b> · ${pct(g.progress, 0)} ${ogPace(g) ? `· ${ogPace(g)}` : ""}</div></div>
    <div class="og-acts">${check}
      <span class="og-more">${g.status === "ACTIVE" ? `<button class="btn btn-ghost btn-xs" data-og="edit">Modifier</button><button class="btn btn-ghost btn-xs" data-og="DONE">Atteint</button>` : `<button class="btn btn-ghost btn-xs" data-og="ACTIVE">Rouvrir</button>`}
        <button class="btn btn-ghost btn-xs" data-og="ARCHIVED">Archiver</button></span></div>
  </div>`;
}

function ogForm(g = {}) {
  const sel = (name, opts, v) => `<select class="input" name="${name}">${Object.entries(opts).map(([k, l]) => `<option value="${k}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  return `<form class="og-form" id="og-form">${g.id ? `<input type="hidden" name="id" value="${g.id}">` : ""}
    <label class="og-f og-wide"><span>Objectif</span><input class="input" name="title" value="${esc(g.title || "")}" placeholder="ex. 10 k€ avant juin 2027 via les propfirms" required></label>
    <label class="og-f"><span>Domaine</span><input class="input" name="domain" list="og-dom" value="${esc(g.domain || "PERSO")}"></label>
    <label class="og-f"><span>Horizon</span>${sel("horizon", OG_H, g.horizon || "3M")}</label>
    <label class="og-f"><span>Mesure</span>${sel("metric", OG_M, g.metric || "NUMERIC")}</label>
    <label class="og-f"><span>Départ</span><input class="input" name="start_value" inputmode="decimal" value="${g.start_value ?? 0}"></label>
    <label class="og-f"><span>Cible</span><input class="input" name="target_value" inputmode="decimal" value="${g.target_value ?? 1}"></label>
    <label class="og-f"><span>Unité</span><input class="input" name="unit" value="${esc(g.unit || "")}" placeholder="€, h, niveau…"></label>
    <label class="og-f"><span>Échéance</span><input class="input" type="date" name="due_day" value="${esc(g.due_day || "")}" title="vide : selon l'horizon"></label>
    <div class="og-f og-btns"><button class="btn btn-sm" type="submit">${g.id ? "Enregistrer" : "Créer l'objectif"}</button>${g.id ? `<button class="btn btn-ghost btn-sm" type="button" data-og="form-cancel">Annuler</button>` : ""}</div>
  </form>`;
}

function ogHtml(d, editing) {
  const active = d.goals.filter((g) => g.status === "ACTIVE"), done = d.goals.filter((g) => g.status === "DONE");
  const doms = [...new Set(d.goals.map((g) => g.domain))];
  const dayL = (k) => new Date(`${k}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "narrow", day: "numeric" });
  const habits = card("Habitudes", `${d.habits.length ? `<div class="og-habits">${d.habits.map((h) => `<div class="og-h" data-id="${h.id}">
        <div class="og-h-name">${esc(h.name)}<div class="meta">${esc(h.pillar.toLowerCase())} · ${int(h.target_per_week)} / semaine</div></div>
        <div class="og-h-days">${h.days.map((v, i) => `<button class="og-d${v ? " on" : ""}${i === h.days.length - 1 ? " today" : ""}" data-og="hday" data-day="${d.days[i]}" title="${esc(dayL(d.days[i]))}${v ? " · fait" : ""}" aria-label="${esc(d.days[i])}"></button>`).join("")}</div>
        <div class="og-h-week ${h.week >= h.target_per_week ? "pos" : ""}"><b>${int(h.week)}</b>/${int(h.target_per_week)}<span>semaine</span></div></div>`).join("")}</div>` : `<div class="empty">Aucune habitude. En créer une ci-dessous, ou importer celles de Horacle OS.</div>`}
    <form class="og-hadd" id="og-hadd"><input class="input" name="name" placeholder="Nouvelle habitude" required><input class="input" name="pillar" placeholder="pilier" list="og-dom">
      <select class="input" name="target_per_week">${[7, 6, 5, 4, 3, 2, 1].map((n) => `<option value="${n}">${n} / semaine</option>`).join("")}</select><button class="btn btn-sm" type="submit">Ajouter</button></form>`,
  { tag: "28 jours · cliquer une case pour cocher ce jour" });
  return `<datalist id="og-dom">${doms.map((x) => `<option value="${esc(x)}">`).join("")}</datalist>
    ${card(`Objectifs en cours`, active.length ? `<div class="og-list">${active.map(ogGoal).join("")}</div>` : `<div class="empty">Aucun objectif en cours.</div>`,
      { tag: "barre : avancement · trait : délai écoulé" })}
    <section class="card" id="og-new"><div class="card-head"><div class="card-title">${editing ? "Modifier l'objectif" : "Nouvel objectif"}</div></div>${ogForm(editing || {})}</section>
    ${habits}
    ${done.length ? card("Objectifs atteints", `<div class="og-list">${done.map(ogGoal).join("")}</div>`, { tag: `${int(done.length)}` }) : ""}
    <div class="pt-foot muted">${int(d.n_archived)} objectif${d.n_archived > 1 ? "s" : ""} archivé${d.n_archived > 1 ? "s" : ""} · ${btn("Importer depuis Horacle OS", { og: "import" }, "btn-ghost btn-sm")}</div>`;
}

async function ogLoad(root, editing = null) {
  const d = OG.data = await api("/api/perso/goals");
  const active = d.goals.filter((g) => g.status === "ACTIVE");
  const late = active.filter((g) => g.pace != null && g.pace < -0.05).length;
  const hToday = d.habits.filter((h) => h.today).length;
  setPageStatus([
    { key: "og-active", label: "Objectifs en cours", value: int(active.length) },
    late ? { key: "og-late", label: "En retard sur le délai", value: int(late), tone: "warn" } : null,
    d.habits.length ? { key: "og-h", label: "Habitudes du jour", value: `${int(hToday)}/${int(d.habits.length)}`, tone: hToday === d.habits.length ? "" : "warn" } : null,
  ]);
  root.innerHTML = ogHtml(d, editing);
}

VIEWS.objectifs = async (el) => {
  el.innerHTML = `<div class="og" id="og-root"><div class="skeleton">Lecture des objectifs…</div></div>`;
  const root = $("#og-root", el);
  const run = async (fn, msg, editing = null) => {
    try { await fn(); if (msg) toast(msg); } catch (e) { toast(e.message, true); }
    await ogLoad(root, editing).catch((e) => toast(e.message, true));
  };
  root.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = e.target, b = ptForm(f);
    if (f.id === "og-form") run(() => post("/api/perso/goals", { ...b, id: b.id ? +b.id : undefined, due_day: b.due_day || (b.id ? undefined : null) }), b.id ? "Objectif modifié" : "Objectif créé");
    else if (f.id === "og-hadd") run(() => post("/api/perso/habits", b), "Habitude ajoutée");
    else if (f.classList.contains("og-check")) {
      if (b.value === "") return;
      run(() => post(`/api/perso/goals/${f.dataset.id}/checkin`, { value: b.value.replace(",", ".") }), "Relevé enregistré");
    }
  });
  root.addEventListener("click", (e) => {
    const t = e.target.closest("[data-og]");
    if (!t) return;
    const a = t.dataset.og, host = t.closest("[data-id]"), id = host ? +host.dataset.id : null;
    const g = OG.data?.goals.find((x) => x.id === id);
    if (a === "hday") run(() => post(`/api/perso/habits/${id}/toggle`, { day: t.dataset.day }));
    else if (["DONE", "ACTIVE", "ARCHIVED"].includes(a)) run(() => post(`/api/perso/goals/${id}/status`, { status: a }), { DONE: "Objectif atteint", ARCHIVED: "Archivé", ACTIVE: "Rouvert" }[a]);
    else if (a === "milestone" && g) run(() => post(`/api/perso/goals/${id}/checkin`, { value: g.progress >= 1 ? g.start_value : g.target_value }));
    else if (a === "edit" && g) { root.innerHTML = ogHtml(OG.data, g); $("#og-new", root).scrollIntoView({ block: "center" }); }
    else if (a === "form-cancel") root.innerHTML = ogHtml(OG.data, null);
    else if (a === "import") {
      run(async () => {
        const r = await post("/api/perso/import_hos");
        if (!r.ok) throw new Error(r.error);
        const tb = r.tables;
        toast(`Horacle OS : ${tb.goals.inserted} objectifs, ${tb.habits.inserted} habitudes, ${tb.habit_logs.inserted} coches, ${tb.tasks.inserted} tâches nouvelles`);
      });
    }
  });
  await ogLoad(root);
};

// ── Learning › Apprendre : moteur Anki FSRS-6 + KaTeX + hub d'apprentissage (orchestrator/learn_hub.py) ──
const LH_ST = { EN_COURS: "En cours", IDEE: "Idées", PAUSE: "En pause", ACQUIS: "Acquis" };
const LH_ST1 = { EN_COURS: "en cours", IDEE: "idée", PAUSE: "en pause", ACQUIS: "acquis" };
const LH = {
  sel: +lsGet("horacle.learnTopic", "0") || null, ov: null, t: null, rv: null,
  mode: "anki", deck: "ALL", dueOnly: true, errorsOnly: false, search: "",
  engine: lsGet("horacle.ankiEngine", "fsrs"),
  showAddCard: false, showImport: false,
  cardStartMs: 0, sessDone: 0, sessPass: 0, sessMs: 0,
};

const _LH_SAFE_TAGS = new Set(["B", "STRONG", "I", "EM", "CODE", "BR", "P", "UL", "OL", "LI", "SUB", "SUP", "DIV", "SPAN"]);
function lhSafeHtml(raw) {
  const s = String(raw ?? "");
  if (!/<[a-z][\s\S]*>/i.test(s)) return esc(s).replace(/\n/g, "<br>");
  const doc = new DOMParser().parseFromString(s, "text/html");
  const walk = (node) => {
    if (node.nodeType === 3) return esc(node.nodeValue || "");
    if (node.nodeType !== 1) return "";
    const tag = node.tagName.toUpperCase();
    if (tag === "SCRIPT" || tag === "STYLE" || tag === "IFRAME" || tag === "OBJECT") return "";
    const inner = [...node.childNodes].map(walk).join("");
    if (!_LH_SAFE_TAGS.has(tag)) return inner;
    const tLow = tag.toLowerCase();
    if (tLow === "br") return "<br>";
    let cls = "";
    if (tag === "DIV" || tag === "SPAN") {
      const c = node.getAttribute("class") || "";
      if (c === "box-formula" || c === "box-proof") cls = ` class="${c}"`;
    }
    return `<${tLow}${cls}>${inner}</${tLow}>`;
  };
  return walk(doc.body);
}

function lhMath(el) {
  if (el && typeof window.renderMathInElement === "function") {
    try {
      window.renderMathInElement(el, {
        delimiters: [
          { left: "\\[", right: "\\]", display: true },
          { left: "$$", right: "$$", display: true },
          { left: "\\(", right: "\\)", display: false },
          { left: "$", right: "$", display: false },
        ],
        throwOnError: false,
      });
    } catch { /* fallback texte */ }
  }
}

function lhList(ov) {
  const row = (t) => `<li class="lh-it${t.id === LH.sel ? " on" : ""}" data-lh="open" data-id="${t.id}">
      <b>${esc(t.title)}</b>
      <div class="meta">${[t.domain ? esc(t.domain) : "", t.n_steps ? `plan ${int(t.n_steps_done)}/${int(t.n_steps)}` : "",
        t.n_cards ? `${int(t.n_cards)} cartes` : "", t.n_due ? `<span class="warn">${int(t.n_due)} dues</span>` : "",
        t.avg_sec ? `${num(t.avg_sec, 1)} s/c` : "",
        t.n_open_q ? `${int(t.n_open_q)} q.` : ""].filter(Boolean).join(" · ")}</div></li>`;
  const groups = Object.keys(LH_ST).map((s) => {
    const ts = ov.topics.filter((t) => t.status === s);
    return ts.length ? `<div class="lh-grp"><h5>${esc(LH_ST[s])}<span>${int(ts.length)}</span></h5><ul>${ts.map(row).join("")}</ul></div>` : "";
  }).join("");
  return `<form class="lh-new" id="lh-new"><input class="input" name="title" placeholder="Une idée ou deck à créer…" autocomplete="off" required>
      <button class="btn btn-sm" type="submit">Créer</button></form>
    ${ov.due ? `<button class="lh-due" data-lh="review"><b>${int(ov.due)}</b> carte${ov.due > 1 ? "s" : ""} dues au total<span>Réviser</span></button>` : ""}
    ${groups || `<div class="empty">Aucun sujet.</div>`}
    <div class="pt-foot muted">${btn("Importer depuis Horacle OS", { lh: "import" }, "btn-ghost btn-sm")}</div>`;
}

function lhStatsBar(stats, nDue) {
  const s = stats || {};
  const sessAvg = LH.sessDone ? (LH.sessMs / LH.sessDone) / 1000 : null;
  const avgSec = sessAvg ?? s.avg_sec;
  const cpm = avgSec ? (60 / avgSec) : s.cards_per_min;
  const acc = LH.sessDone ? (100 * LH.sessPass / LH.sessDone) : s.accuracy_pct;
  const eta = avgSec && nDue ? Math.max(1, Math.round((nDue * avgSec) / 60)) : s.eta_due_min;
  return `<div class="lh-anki-stats">
    <div class="lh-anki-stat"><span>Chrono carte</span><b id="lh-card-sec" class="mono">0 s</b></div>
    <div class="lh-anki-stat"><span>Temps moyen / carte</span><b>${avgSec != null ? `${num(avgSec, 1)} s` : "—"}</b></div>
    <div class="lh-anki-stat"><span>Vitesse · Précision</span><b>${cpm != null ? `${num(cpm, 1)} c/min` : "—"} · ${acc != null ? `${num(acc, 0)} %` : "—"}</b></div>
    <div class="lh-anki-stat"><span>Fait séance · ETA dues</span><b>${int(LH.sessDone)} c. · ${eta ? `~${int(eta)} min` : "0 min"}</b></div>
  </div>`;
}

function lhAnkiStage(t) {
  const r = LH.rv || { cards: [], i: 0, shown: false, done: 0, decks: t.decks || [], n_due: t.n_due, n_total: t.cards.length, stats: t.stats };
  const decks = r.decks || t.decks || [];
  const toolbar = `<div class="lh-anki-bar">
    <select class="input" data-lh-filter="deck">
      <option value="ALL">Tous les chapitres (${int(t.cards.length)})</option>
      ${decks.map((d) => `<option value="${esc(d.deck)}" ${LH.deck === d.deck ? "selected" : ""}>${esc(d.deck)} (${int(d.due)}/${int(d.total)})</option>`).join("")}
    </select>
    <label class="ag-chk-lbl"><input type="checkbox" data-lh-filter="dueOnly" ${LH.dueOnly ? "checked" : ""}> À réviser seulement (${int(t.n_due)})</label>
    <label class="ag-chk-lbl"><input type="checkbox" data-lh-filter="errorsOnly" ${LH.errorsOnly ? "checked" : ""}> Erreurs / Difficiles</label>
    <input class="input" data-lh-search placeholder="Filtrer mots-clés…" value="${esc(LH.search || "")}">
    <select class="input" data-lh-filter="engine" title="Moteur de planification">
      <option value="fsrs" ${LH.engine === "fsrs" ? "selected" : ""}>FSRS-6 (Horacle OS)</option>
      <option value="sm2" ${LH.engine === "sm2" ? "selected" : ""}>SM-2</option>
    </select>
    ${btn("+ Carte", { lh: "toggle-add" }, "btn-ghost btn-xs")}
    ${btn("Importer CSV / MD", { lh: "toggle-imp" }, "btn-ghost btn-xs")}
  </div>`;

  const addBox = LH.showAddCard ? `<form class="lh-imp-box" data-add="card">
    <div style="display:grid;grid-template-columns:180px 120px 1fr;gap:6px">
      <input class="input" name="deck" placeholder="Chapitre / Tag" value="${esc(LH.deck !== "ALL" ? LH.deck : "")}">
      <input class="input" name="level" placeholder="Niveau (Concept…)">
      <input class="input" name="note" placeholder="Note / piège examen (facultatif)">
    </div>
    <input class="input" name="front" placeholder="Recto : question (supporte \\(...\\) LaTeX)" required>
    <textarea class="input" name="back" rows="3" placeholder="Verso : réponse / formule \\[...\\]" required></textarea>
    <div style="display:flex;gap:6px"><button class="btn btn-sm" type="submit">Ajouter la carte</button>${btn("Fermer", { lh: "toggle-add" }, "btn-ghost btn-sm")}</div>
  </form>` : "";

  const impBox = LH.showImport ? `<form class="lh-imp-box" id="lh-imp-form">
    <div style="display:flex;justify-content:space-between;align-items:center">
      <b>Importer un deck CSV (ChapterTag;Level;Question;Answer;Note) ou Markdown (Q :: R)</b>
      <input type="file" accept=".csv,.md,.txt" data-lh-file>
    </div>
    <input class="input" name="filename" placeholder="Nom du fichier (ex. ECO_Ch5.csv ou fiche.md)" value="import.csv">
    <textarea class="input" name="content" rows="4" placeholder="Coller le contenu CSV ou Markdown ici…"></textarea>
    <div style="display:flex;gap:6px"><button class="btn btn-sm" type="submit">Importer dans ce sujet</button>${btn("Fermer", { lh: "toggle-imp" }, "btn-ghost btn-sm")}</div>
  </form>` : "";

  const statsBar = lhStatsBar(r.stats || t.stats, t.n_due);
  const c = r.cards && r.cards[r.i];
  let canvas = "";
  if (!t.cards.length) {
    canvas = `<div class="lh-rv"><div class="empty">Aucune carte encore. Clique sur <b>+ Carte</b> ou <b>Importer CSV / MD</b> ci-dessus.</div></div>`;
  } else if (!c) {
    const doneBanner = r.done ? `<div class="pos" style="font-weight:600;margin-bottom:8px">Séance terminée · ${int(r.done)} carte(s) révisée(s) !</div>` : "";
    canvas = `<div class="lh-rv">
      <div class="lh-rv-top"><span>File terminée</span>${r.done ? btn("Recommencer", { lh: "restart-queue" }, "btn-ghost btn-xs") : ""}</div>
      <div style="padding:28px 10px;text-align:center">
        ${doneBanner}
        <p class="muted" style="margin:0 0 14px">${LH.dueOnly ? `Aucune carte échue aujourd'hui pour ce filtre (${int(t.cards.length)} cartes au total dans ce sujet).` : "Aucune carte ne correspond aux filtres actifs."}</p>
        ${LH.dueOnly && t.cards.length ? btn(`Étudier toutes les ${int(t.cards.length)} cartes quand même (hors échéance)`, { lh: "cram-all" }, "btn btn-sm") : btn("Réinitialiser les filtres", { lh: "reset-filters" }, "btn-ghost btn-sm")}
      </div>
    </div>`;
  } else {
    const prev = c.previews || {};
    const gMeta = [
      ["again", "1 · À revoir", "1", "g-again"],
      ["hard", "2 · Difficile", "2", "g-hard"],
      ["good", "3 · Bien", "3", "g-good"],
      ["easy", "4 · Facile", "4", "g-easy"],
    ];
    canvas = `<div class="lh-rv" id="lh-rv-stage">
      <div class="lh-rv-top">
        <span><b>${int(r.i + 1)} / ${int(r.cards.length)}</b> · ${esc(c.deck || c.topic || "Général")}${c.level ? ` · <span class="badge">${esc(c.level)}</span>` : ""}${!LH.dueOnly ? ` · <span class="badge">révision libre</span>` : ""}</span>
        <span style="display:flex;gap:8px;align-items:center">
          <span class="badge ${c.card_state === "NEW" ? "pos" : c.card_state === "RELEARNING" ? "neg" : ""}">${esc(c.card_state || "NEW")}</span>
          <span>Stabilité ${num(Math.max(0, c.stability || c.interval_days || 0), 1)} j · Diff. ${num(c.difficulty || 5, 1)}</span>
        </span>
      </div>
      <div class="lh-rv-box">
        <div class="lh-rv-lbl"><span>Question (Recto)</span><span>${c.last_duration_ms ? `précédent : ${num(c.last_duration_ms / 1000, 1)} s` : ""}</span></div>
        <div class="lh-rv-front">${lhSafeHtml(c.front)}</div>
      </div>
      ${r.shown ? `<div class="lh-rv-box answer">
          <div class="lh-rv-lbl"><span class="pos">Réponse (Verso)</span><span>${esc((LH.engine || "fsrs").toUpperCase())}</span></div>
          <div class="lh-rv-back">${lhSafeHtml(c.back)}</div>
          ${c.note ? `<div class="lh-rv-note"><b>Note :</b> ${lhSafeHtml(c.note)}</div>` : ""}
        </div>
        <div class="lh-rv-grades">${gMeta.map(([g, label, kbdKey, cls]) => {
          const ivlTxt = (prev[g] && prev[g].label) || (g === "again" ? "< 1 j" : "");
          return `<button type="button" class="lh-rv-gbtn ${cls}" data-lh="grade" data-g="${g}">
            <b>${esc(label)}<kbd>${kbdKey}</kbd></b><span>${esc(ivlTxt)}</span></button>`;
        }).join("")}</div>`
        : `<div style="margin-top:14px"><button type="button" class="btn lh-rv-show" style="width:100%" data-lh="show">Afficher la réponse <kbd>Espace</kbd></button></div>`}
    </div>`;
  }

  return `${toolbar}${addBox}${impBox}${statsBar}${canvas}`;
}

function lhTopic(t) {
  const steps = t.steps.map((s) => `<li class="lh-step${s.done ? " done" : ""}" data-id="${s.id}">
      <button class="pt-check${s.done ? " on" : ""}" data-lh="step" aria-label="Étape faite"></button>
      <div><span>${esc(s.title)}</span>${s.detail ? `<div class="meta">${esc(s.detail)}</div>` : ""}</div>
      <button class="pt-x" data-lh="del" data-kind="step" aria-label="Retirer">×</button></li>`).join("");
  const res = t.resources.map((r) => `<li class="lh-res${r.done ? " done" : ""}" data-id="${r.id}">
      <button class="pt-check${r.done ? " on" : ""}" data-lh="res-done" title="lue" aria-label="Marquer lue"></button>
      <div>${r.url ? link(r.url, esc(r.title)) : esc(r.title)}${r.body ? `<div class="meta">${esc(r.body)}</div>` : ""}</div>
      <button class="pt-x" data-lh="del" data-kind="item" aria-label="Retirer">×</button></li>`).join("");
  const qs = t.questions.map((q) => `<li class="lh-q${q.done ? " done" : ""}" data-id="${q.id}">
      <div class="lh-q-head"><b>${esc(q.title)}</b><button class="pt-x" data-lh="del" data-kind="item" aria-label="Retirer">×</button></div>
      <textarea class="input lh-save" data-save="answer" rows="${q.body ? 3 : 1}" placeholder="Réponse, quand elle est trouvée">${esc(q.body || "")}</textarea></li>`).join("");
  const pctPlan = t.steps.length ? t.steps.filter((s) => s.done).length / t.steps.length : null;

  const head = `<div class="lh-head">
      <h3>${esc(t.title)}</h3>
      <div class="lh-head-meta">
        <select class="input" data-lh-field="status">${Object.keys(LH_ST1).map((s) => `<option value="${s}" ${s === t.status ? "selected" : ""}>${esc(LH_ST1[s])}</option>`).join("")}</select>
        <input class="input" data-lh-field="domain" value="${esc(t.domain || "")}" placeholder="domaine">
        ${pctPlan != null ? `<span class="muted">plan ${pct(pctPlan, 0)}</span>` : ""}
      </div></div>
    <div class="lh-mode-bar">
      <div class="seg">
        <button type="button" data-lh="mode" data-m="anki" class="${LH.mode === "anki" ? "on" : ""}">Lecteur Anki (${int(t.cards.length)})</button>
        <button type="button" data-lh="mode" data-m="plan" class="${LH.mode === "plan" ? "on" : ""}">Plan, Notes &amp; Liste</button>
      </div>
      <span class="muted" style="font-size:12px">${int(t.n_due)} due(s) aujourd'hui · ${int(t.cards.length)} carte(s)</span>
    </div>`;

  if (LH.mode === "anki") {
    return head + lhAnkiStage(t);
  }

  return `${head}
    <label class="lh-lab">Pourquoi l'apprendre</label>
    <textarea class="input lh-save" data-save="why" rows="2" placeholder="Ce que ça change pour toi, ce que tu veux savoir faire au bout">${esc(t.why || "")}</textarea>
    <div class="lh-cols">
      <section><h4>Plan<span>${int(t.steps.filter((s) => s.done).length)}/${int(t.steps.length)}</span></h4>
        <ul class="lh-ul">${steps || `<li class="pt-empty">Aucune étape. Découper l'idée en 3 à 7 étapes.</li>`}</ul>
        <form class="lh-add" data-add="step"><input class="input" name="title" placeholder="Nouvelle étape" required><button class="btn btn-ghost btn-sm" type="submit">Ajouter</button></form></section>
      <section><h4>Ressources<span>${int(t.resources.length)}</span></h4>
        <ul class="lh-ul">${res || `<li class="pt-empty">Aucune ressource.</li>`}</ul>
        <form class="lh-add" data-add="resource"><input class="input" name="title" placeholder="Titre" required><input class="input" name="url" placeholder="https://…" inputmode="url"><button class="btn btn-ghost btn-sm" type="submit">Ajouter</button></form></section>
    </div>
    <section class="lh-sec"><h4>Questions<span>${int(t.questions.filter((q) => !q.done).length)} ouvertes</span></h4>
      <ul class="lh-ul">${qs || `<li class="pt-empty">Aucune question. Noter ce qu'on ne comprend pas encore.</li>`}</ul>
      <form class="lh-add" data-add="question"><input class="input" name="title" placeholder="Une question" required><button class="btn btn-ghost btn-sm" type="submit">Ajouter</button></form></section>
    <section class="lh-sec"><h4>Notes</h4>
      <textarea class="input lh-save lh-notes" data-save="notes" rows="8" placeholder="Ce que tu as compris, avec tes mots">${esc(t.notes || "")}</textarea></section>
    <section class="lh-sec"><h4>Toutes les cartes<span>${int(t.cards.length)} · ${int(t.n_due)} dues</span></h4>
      ${t.cards.length ? `<details class="lh-cards" open><summary>Liste des ${int(t.cards.length)} cartes</summary>${table(["Chapitre", "Recto", "Échéance / État"], t.cards.map((c) => `<tr data-id="${c.id}">
        <td class="muted">${esc(c.deck || "—")}</td><td>${esc(c.front.slice(0, 120))}</td><td class="nowrap">${esc(ptDay(c.due))} · ${esc(c.card_state || "NEW")} <button class="pt-x" data-lh="del" data-kind="card" aria-label="Retirer">×</button></td></tr>`))}</details>` : ""}</section>`;
}

async function lhFetchQueue(topicId) {
  const qs = new URLSearchParams();
  if (topicId) qs.set("topic_id", String(topicId));
  if (LH.deck && LH.deck !== "ALL") qs.set("deck", LH.deck);
  qs.set("due_only", LH.dueOnly ? "true" : "false");
  if (LH.errorsOnly) qs.set("errors_only", "true");
  if (LH.search) qs.set("search", LH.search);
  qs.set("engine", LH.engine || "fsrs");
  qs.set("limit", "200");
  const d = await apiFetch(`/api/learn/review?${qs.toString()}`);
  LH.rv = { cards: d.cards || [], i: 0, shown: false, done: 0, topic: topicId || 0, decks: d.decks, n_due: d.n_due, n_total: d.n_total, stats: d.stats };
  LH.cardStartMs = Date.now();
  return LH.rv;
}

async function lhLoad(root, { list = true, topic = true, resetQueue = false } = {}) {
  if (list) {
    LH.ov = await api("/api/learn");
    if (LH.sel && !LH.ov.topics.some((t) => t.id === LH.sel)) LH.sel = null;
    if (!LH.sel && LH.ov.topics.length) LH.sel = LH.ov.topics[0].id;
    const st = LH.ov.stats || {};
    setPageStatus([
      { key: "lh-en", label: "En cours", value: int(LH.ov.counts.EN_COURS) },
      LH.ov.due ? { key: "lh-due", label: "Cartes à réviser", value: int(LH.ov.due), tone: "warn" } : null,
      LH.ov.reviewed_today ? { key: "lh-rev", label: "Révisées aujourd'hui", value: int(LH.ov.reviewed_today) } : null,
      st.avg_sec ? { key: "lh-spd", label: "Vitesse Anki", value: `${num(st.avg_sec, 1)} s/carte`, tone: "pos" } : null,
    ]);
    $("#lh-list", root).innerHTML = lhList(LH.ov);
  }
  const main = $("#lh-main", root);
  if (topic) {
    if (!LH.sel) { main.innerHTML = `<div class="empty">Choisir ou créer un sujet.</div>`; return; }
    LH.t = (await api(`/api/learn/topics/${LH.sel}`)).topic;
    if (resetQueue) {
      LH.deck = "ALL";
      LH.mode = LH.t.cards.length > 0 ? "anki" : "plan";
      // Si 0 due aujourd'hui mais des cartes existent, ouvre directement la file proactive sans bloquer l'utilisateur
      LH.dueOnly = LH.t.n_due > 0;
    }
    if (LH.mode === "anki") {
      await lhFetchQueue(LH.sel);
    }
    main.innerHTML = lhTopic(LH.t);
    lhMath(main);
  }
}

VIEWS.apprendre = async (el) => {
  el.innerHTML = `<div class="lh" id="lh-root"><aside class="lh-side" id="lh-list"><div class="skeleton">Lecture…</div></aside><div class="lh-main" id="lh-main"></div></div>`;
  const root = $("#lh-root", el);
  const paintMain = () => {
    const main = $("#lh-main", root);
    if (!main || !LH.t) return;
    main.innerHTML = lhTopic(LH.t);
    lhMath(main);
  };
  const run = async (fn, msg, opts) => {
    try { await fn(); if (msg) toast(msg); } catch (e) { toast(e.message, true); }
    await lhLoad(root, opts).catch((e) => toast(e.message, true));
  };
  const grade = async (g) => {
    const r = LH.rv;
    if (!r || !r.cards[r.i]) return;
    const c = r.cards[r.i];
    const durMs = Math.max(300, Date.now() - (LH.cardStartMs || Date.now()));
    try {
      await post(`/api/learn/cards/${c.id}/review`, { grade: g, duration_ms: durMs, engine: LH.engine });
    } catch (e) { toast(e.message, true); return; }
    LH.sessDone += 1;
    LH.sessMs += durMs;
    if (g === "good" || g === "easy") LH.sessPass += 1;
    if (g === "again") r.cards.push(c);
    r.i += 1; r.done += 1; r.shown = false;
    LH.cardStartMs = Date.now();
    paintMain();
  };

  root.addEventListener("change", async (e) => {
    const f = e.target;
    if (f.matches("[data-lh-file]") && f.files && f.files[0]) {
      const file = f.files[0];
      const txt = await file.text();
      const form = f.closest("form");
      if (form) {
        form.filename.value = file.name;
        form.content.value = txt;
      }
      return;
    }
    if (f.dataset.lhFilter) {
      const k = f.dataset.lhFilter;
      if (k === "deck") LH.deck = f.value;
      else if (k === "dueOnly") LH.dueOnly = f.checked;
      else if (k === "errorsOnly") LH.errorsOnly = f.checked;
      else if (k === "engine") { LH.engine = f.value; lsSet("horacle.ankiEngine", LH.engine); }
      await lhFetchQueue(LH.sel);
      paintMain();
      return;
    }
    try {
      if (f.dataset.lhField) { await post("/api/learn/topics", { id: LH.sel, [f.dataset.lhField]: f.value }); await lhLoad(root, { topic: false }); }
      else if (f.dataset.save === "answer") await post(`/api/learn/items/${f.closest("[data-id]").dataset.id}`, { body: f.value });
      else if (f.dataset.save) await post("/api/learn/topics", { id: LH.sel, [f.dataset.save]: f.value });
      else return;
      toast("Enregistré");
    } catch (err) { toast(err.message, true); }
  });

  root.addEventListener("input", (e) => {
    if (e.target.matches("[data-lh-search]")) {
      LH.search = e.target.value;
      clearTimeout(LH._searchTimer);
      LH._searchTimer = setTimeout(async () => {
        await lhFetchQueue(LH.sel);
        paintMain();
        const inp = root.querySelector("[data-lh-search]");
        if (inp) { inp.focus(); inp.setSelectionRange(LH.search.length, LH.search.length); }
      }, 180);
    }
  });

  root.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = e.target, b = ptForm(f);
    if (f.id === "lh-new") {
      run(async () => { const r = await post("/api/learn/topics", { title: b.title, status: "IDEE" }); LH.sel = r.topic.id; lsSet("horacle.learnTopic", String(LH.sel)); }, "Sujet créé", { list: true, topic: true, resetQueue: true });
      return;
    }
    if (f.id === "lh-imp-form") {
      run(async () => {
        const r = await post(`/api/learn/topics/${LH.sel}/import`, b);
        LH.showImport = false;
        toast(`${r.added} carte(s) importée(s)`);
      }, null, { list: true, topic: true });
      return;
    }
    const kind = f.dataset.add, id = LH.sel;
    if (kind === "step") run(() => post(`/api/learn/topics/${id}/steps`, b));
    else if (kind === "resource" || kind === "question") run(() => post(`/api/learn/topics/${id}/items`, { ...b, kind }));
    else if (kind === "card") run(() => post(`/api/learn/topics/${id}/cards`, b).then(() => { LH.showAddCard = false; }), "Carte ajoutée");
  });

  root.addEventListener("click", async (e) => {
    const t = e.target.closest("[data-lh]");
    if (!t) return;
    const a = t.dataset.lh, host = t.closest("[data-id]"), id = host ? +host.dataset.id : null;
    if (a === "open") {
      LH.sel = id; lsSet("horacle.learnTopic", String(id));
      root.querySelectorAll(".lh-it").forEach((x) => x.classList.toggle("on", +x.dataset.id === id));
      await lhLoad(root, { list: false, topic: true, resetQueue: true });
    }
    else if (a === "mode") {
      LH.mode = t.dataset.m;
      if (LH.mode === "anki") await lhFetchQueue(LH.sel);
      paintMain();
    }
    else if (a === "toggle-add") { LH.showAddCard = !LH.showAddCard; LH.showImport = false; paintMain(); }
    else if (a === "toggle-imp") { LH.showImport = !LH.showImport; LH.showAddCard = false; paintMain(); }
    else if (a === "cram-all") { LH.dueOnly = false; await lhFetchQueue(LH.sel); paintMain(); }
    else if (a === "reset-filters") { LH.deck = "ALL"; LH.dueOnly = false; LH.errorsOnly = false; LH.search = ""; await lhFetchQueue(LH.sel); paintMain(); }
    else if (a === "restart-queue") { await lhFetchQueue(LH.sel); paintMain(); }
    else if (a === "review") {
      LH.mode = "anki"; LH.dueOnly = true; LH.deck = "ALL";
      await lhFetchQueue(0);
      paintMain();
    }
    else if (a === "show") { if (LH.rv) { LH.rv.shown = true; paintMain(); } }
    else if (a === "grade") grade(t.dataset.g);
    else if (a === "step") run(() => post(`/api/learn/steps/${id}/toggle`));
    else if (a === "res-done") run(() => post(`/api/learn/items/${id}`, { done: !host.classList.contains("done") }));
    else if (a === "del") run(() => api(`/api/learn/${t.dataset.kind}/${id}`, { method: "DELETE" }));
    else if (a === "import") {
      run(async () => {
        const r = await post("/api/learn/import_hos");
        if (!r.ok) throw new Error(r.error);
        toast(`Horacle OS : ${r.topics} sujets, ${r.cards} cartes, ${r.steps} étapes nouvelles`);
      });
    }
  });

  LH.root = root;
  LH.grade = grade;
  LH.paintMain = paintMain;
  S.timers.push(setInterval(() => {
    const elSec = $("#lh-card-sec", root);
    if (elSec && LH.cardStartMs && LH.rv && LH.rv.cards[LH.rv.i]) {
      elSec.textContent = `${Math.max(0, Math.floor((Date.now() - LH.cardStartMs) / 1000))} s`;
    }
  }, 1000));
  await lhLoad(root, { list: true, topic: true, resetQueue: true });
};

// Révision au clavier : espace révèle, 1 à 4 notent (FSRS-6)
document.addEventListener("keydown", (e) => {
  const root = LH.root;
  if (!LH.rv || LH.mode !== "anki" || !root || !root.isConnected || e.target.matches?.("input, textarea, select")) return;
  const keys = { 1: "again", 2: "hard", 3: "good", 4: "easy" };
  if (e.key === " " && !LH.rv.shown && LH.rv.cards[LH.rv.i]) { LH.rv.shown = true; LH.paintMain && LH.paintMain(); }
  else if (LH.rv.shown && keys[e.key]) LH.grade(keys[e.key]);
  else return;
  e.preventDefault();
  e.stopPropagation();
}, true);

// ── Replis : une carte (.card > .card-head) ou un bloc [data-fold] se replie d'un clic sur son en-tête ─────────
// État retenu par page (localStorage horacle.fold). Repliées d'office : les cartes d'outillage de FOLD_CLOSED et
// les blocs data-fold-default="closed", tant qu'on ne les a pas ouverts. data-fold-force="open" l'emporte (panne).
const FOLD = (() => { try { return JSON.parse(lsGet("horacle.fold", "{}")) || {}; } catch { return {}; } })();
const FOLD_CLOSED = new Set(["Tâches de fond", "Importer un résultat local (test pipeline JSON / CSV / XML MT5)",
  "Importer un relevé MT5 pour un compte hors ligne (ex. Fond propre Blueberry)", "Tunnels Port-Forwarding (ssh -N -L)",
  "Paramètres Strategy Tester MetaTrader 5", "Processus distants (MT5 / Python / Syncthing)", "Explorateur de fichiers du VPS",
  "Historique des jobs VPS", "Noter une modification", "Sauvegardes des bases", "Veille Telegram sur les VPS",
  "Dernière sonde VPS", "Historique des séances PolyGlot", "Nouvel objectif", "Faites · 7 jours"]);
const foldHead = (n) => n.querySelector(n.classList.contains("card") ? ":scope > .card-head" : ":scope > .block-head");
const foldTitle = (n) => (foldHead(n)?.querySelector(".card-title, h3")?.textContent || "").trim();
function foldKey(n) {
  const page = `${S.tab || "overview"}/${(S.secTab || {})[S.tab] || n.closest(".part")?.id || ""}`;
  return `${page}|${n.dataset.fold || foldTitle(n).replace(/[\d\s]+/g, " ").trim()}`;
}
function applyFolds(root = document) {
  root.querySelectorAll(".card, [data-fold]").forEach((n) => {
    if (n.tagName === "DETAILS" || !foldHead(n) || (n.classList.contains("card") && !foldTitle(n))) return;
    n.classList.add("foldable");
    const k = foldKey(n), force = n.dataset.foldForce;
    n.classList.toggle("folded", force ? force === "closed"
      : k in FOLD ? FOLD[k] === 1 : n.dataset.foldDefault === "closed" || FOLD_CLOSED.has(foldTitle(n)));
  });
}
function toggleFold(n) {
  const folded = n.classList.toggle("folded");
  FOLD[foldKey(n)] = folded ? 1 : 0;
  lsSet("horacle.fold", JSON.stringify(FOLD));
  if (!folded) window.dispatchEvent(new Event("resize"));  // graphiques tracés à largeur nulle pendant le repli
}
{
  let queued = false;
  new MutationObserver(() => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; applyFolds($("#view")); });
  }).observe($("#view"), { childList: true, subtree: true });
}

document.addEventListener("click", (e) => {
  const head = e.target.closest(".foldable > .card-head, .foldable > .block-head");
  if (head && !e.target.closest("a, button, select, input, label, textarea, .card-actions, .refresh-state")) {
    toggleFold(head.parentElement);
    return;
  }
  const t = e.target.closest("[data-act]");
  if (t && !t.disabled) onAction(t);
});
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, select, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
  const n = parseInt(e.key, 10);
  const vis = SECTIONS.filter((x) => !x.hidden);
  if (n >= 1 && n <= vis.length) location.hash = vis[n - 1].id;
  if (e.key === ",") location.hash = "reglages";
  if (e.key === "r") render({ refresh: true });
});
window.addEventListener("hashchange", () => render());
if (!location.hash) { const st = lsGet("horacle.start", ""); if (st) history.replaceState(null, "", `#${st}`); }

// ── garde de fraîcheur : bannière rouge sur toutes les pages dès qu'une source est périmée ──────────────────
async function pollStale() {
  clearTimeout(S.staleTimer);
  try {
    const f = await api("/api/freshness");
    const bad = f.stale || [], warn = f.warnings || [];
    const age = (i) => (i.age_h != null ? ` · ${num(i.age_h, 0)} h${i.threshold_h ? ` / seuil ${num(i.threshold_h, 0)} h` : ""}` : "");
    S.stGlobal.stale = !bad.length ? null : {
      key: "stale", label: "Données périmées", tone: "neg",
      value: `${int(bad.length)} source${bad.length > 1 ? "s" : ""}${(f.critical || []).length ? " · bloque le desk" : ""}`,
      title: bad.map((i) => i.label).join(" · "),
      detail: `<ul class="st-ul">${bad.map((i) => `<li><b>${esc(i.project)} · ${esc(i.label)}</b> <span class="mono">${esc(i.id)}</span> : ${esc(i.status || "")}${age(i)}${i.detail ? ` · ${esc(i.detail)}` : ""}
          <div>Où corriger : ${esc(i.fix || "—")}</div></li>`).join("")}</ul>
        ${warn.length ? `<div class="muted">Dégradées (ne bloquent pas) : ${warn.map((i) => `${esc(i.label)}${i.detail ? ` (${esc(String(i.detail).slice(0, 80))})` : ""}`).join(" · ")}</div>` : ""}
        <div class="muted">vérifié ${esc(ago(f.checked_at))}</div>`,
    };
    paintStatus();
  } catch { /* orchestrateur en redémarrage : on réessaie */ }
  S.staleTimer = setTimeout(pollStale, 60000);
}

// ── positions MT5 VPS : notification sur toutes les pages si au moins une position est ouverte ─────────────
async function pollVpsPositions() {
  clearTimeout(S.vpsPosTimer);
  try {
    const d = await api("/api/vps/positions");
    const pos = d.positions || [];
    const uid = (p) => `${p.node_id || "honor"}:${p.account_login || ""}:${p.ticket}`;
    const tickets = new Set(pos.map(uid));
    if (S.vpsPosTickets) {
      const opened = pos.filter((p) => !S.vpsPosTickets.has(uid(p)));
      const closed = [...S.vpsPosTickets].filter((k) => !tickets.has(k));
      if (opened.length) {
        toast(`VPS MT5 : ${opened.length} nouvelle(s) position(s) (${opened.map((p) => `[${p.account_label || p.node_id}] ${p.symbol} ${p.type}`).join(", ")})`);
      }
      if (closed.length || (d.last_closed_at && d.last_closed_at !== S.vpsLastClosedAt)) {
        apiClear();
        if (closed.length) toast(`Position MT5 clôturée (${closed.length}) — Trade Record actualisé`);
        if (S.tab === "trading" && ["trade_record", "track"].includes(S.secTab.trading)) {
          render();
          setTimeout(() => { apiClear(); if (S.tab === "trading" && ["trade_record", "track"].includes(S.secTab.trading)) render(); }, 4000);
        } else if (S.tab === "overview") {
          loadToday();
        }
      }
    }
    S.vpsPosTickets = tickets;
    S.vpsLastClosedAt = d.last_closed_at || S.vpsLastClosedAt || null;
    if (!pos.length) S.stGlobal.vps = null;
    else {
      const totalPnl = pos.reduce((s, p) => s + (Number(p.profit) || 0), 0);
      const totEq = d.totals?.equity ?? d.account?.equity;
      S.stGlobal.vps = {
        key: "vps", label: "VPS MT5", tone: totalPnl >= 0 ? "pos" : "neg",
        value: `${int(pos.length)} position${pos.length > 1 ? "s" : ""} · ${totalPnl >= 0 ? "+" : ""}${num(totalPnl, 2)} $`,
        detail: `<ul class="st-ul">${pos.map((p) => `<li><b>[${esc(p.account_label || p.node_id || "VPS")} #${esc(p.account_login || "—")}] ${esc(p.symbol)}</b> · ${esc(p.type)} ${num(p.volume, 2)} · entrée ${esc(p.price_open)} → ${esc(p.price_current)} · SL ${esc(p.sl || "—")} / TP ${esc(p.tp || "—")} · <b>${p.profit >= 0 ? "+" : ""}${num(p.profit, 2)} $</b> <span class="mono">#${esc(p.ticket)}</span>${p.comment ? ` · ${esc(p.comment)}` : ""}</li>`).join("")}</ul>
          <div class="muted">${totEq != null ? `équité ${num(totEq, 2)} $ · ` : ""}vérifié ${esc(ago(d.checked_at))} · <a href="#trading/track">comptes live</a></div>`,
      };
    }
    paintStatus();
  } catch { /* orchestrateur en redémarrage : on réessaie */ }
  S.vpsPosTimer = setTimeout(pollVpsPositions, 60000);
}

(async () => {
  document.addEventListener("visibilitychange", () => {
    document.documentElement.classList.toggle("is-hidden", document.hidden);
    if (!document.hidden) syncAppBanner();
  });
  syncAppBanner(true);
  setInterval(() => syncAppBanner(), 60000);
  // horacle.js construit la barre au DOMContentLoaded (son écouteur passe avant celui-ci)
  if (document.readyState === "loading") await new Promise((r) => document.addEventListener("DOMContentLoaded", r));
  await pollEco();
  pollStale();
  pollVpsPositions();
  pollAlertCount();
  render();
})();
