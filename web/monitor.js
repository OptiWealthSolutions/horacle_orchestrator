/* World Monitor : carte du monde (d3-geo + world-atlas, servis en local), chaleur par pays, zones monétaires, flux
   commerciaux du pays choisi (flèches fines, survol = détail, clic = partenaire), volet du pays (macro, publications,
   articles, échanges) et fenêtre Bloomberg mobile et redimensionnable.
   Couche Réserves : réserves de change, or officiel, masse monétaire, pétrole et gaz par pays, mesure au choix.
   Données : /api/world/reserves, /api/world/heat, /api/world/country/{iso}, /api/world/live (orchestrateur : Hub, UN Comtrade, YouTube). */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return s == null ? "" : String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var safeUrl = function (u) { return /^https?:\/\//i.test(String(u || "")) ? String(u) : ""; };
  var nf = function (v, d) { return v == null || !isFinite(v) ? "—" : Number(v).toLocaleString("fr-FR", { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); };
  var sgn = function (v, d) { return v == null || !isFinite(v) ? "—" : (v > 0 ? "+" : v < 0 ? "−" : "") + nf(Math.abs(v), d); };
  var cls = function (v) { return v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : ""; };
  var bn = function (v) { return v == null ? "—" : v >= 1e12 ? nf(v / 1e12, 2) + " T$" : nf(v / 1e9, 1) + " Md$"; };
  var flag = function (iso2) {
    if (!/^[A-Z]{2}$/.test(iso2 || "")) return "";
    return String.fromCodePoint(0x1F1E6 + iso2.charCodeAt(0) - 65, 0x1F1E6 + iso2.charCodeAt(1) - 65);
  };
  var dt = function (t) {
    if (!t) return "";
    var d = new Date(t);
    return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short", timeZone: "UTC" }) + " " + d.toISOString().slice(11, 16);
  };
  var api = function (p) { return fetch(p).then(function (r) { if (!r.ok) throw new Error(r.status + " " + p); return r.json(); }); };
  var css = function (k, d) { return getComputedStyle(document.body).getPropertyValue(k).trim() || d; };
  var ZONE_COL = { EUR: "#2f6fb0", USD: "#5a6472", GBP: "#7a4fb0", JPY: "#c0392b", CHF: "#b0703a", CAD: "#3a8f5c", AUD: "#d18b1f", NZD: "#14a0a0", CNY: "#a0336b" };
  var ZONE_FLAG = { EUR: "EU", USD: "US", GBP: "GB", JPY: "JP", CHF: "CH", CAD: "CA", AUD: "AU", NZD: "NZ", CNY: "CN" };

  // chargements lancés tout de suite, en parallèle (la carte n'attend pas le DOM)
  var P = {
    atlas: fetch("/static/vendor/countries-110m.json").then(function (r) { if (!r.ok) throw new Error("atlas " + r.status); return r.json(); }),
    heat: api("/api/world/heat").catch(function (e) { return { ok: false, error: e.message }; }),
  };

  // mesures de la couche Réserves : g = lecture {v, m (mois ou année)}, div = échelle autour de zéro, cap = borne de couleur
  var R = function (f) { return function (r) { return r.reserves ? { v: r.reserves[f], m: r.reserves.month, old: r.reserves.stale } : null; }; };
  var O = function (k, f) { return function (r) { var x = r.oil && r.oil[k]; return x ? { v: x[f], m: x.month } : null; }; };
  var METRICS = {
    res: { label: "Réserves de change", unit: "Md$", d: 0, g: R("ex_gold"), n: "hors or, FMI" },
    res12: { label: "Réserves de change, 12 mois", unit: "%", d: 1, div: true, cap: 30, g: R("yoy"), n: "hors or, en dollars, FMI ; Bulgarie : entrée dans l'euro en janvier 2026" },
    gold: { label: "Or officiel", unit: "t", d: 0, g: function (r) { return r.reserves ? { v: r.reserves.gold_t, m: r.reserves.gold_month } : null; }, n: "déclarations au FMI" },
    gold12: { label: "Or officiel, 12 mois", unit: "t", d: 0, div: true, cap: 80, g: function (r) { return r.reserves ? { v: r.reserves.gold_chg12_t, m: r.reserves.gold_month } : null; }, n: "achats et ventes nets déclarés au FMI" },
    money: { label: "Masse monétaire, 12 mois", unit: "%", d: 1, cap: 30, g: function (r) { return r.money ? { v: r.money.yoy, m: r.money.month, old: r.money.stale } : null; }, n: "monnaie locale ; rouge : baisse" },
    oilp: { label: "Production de pétrole", unit: "kb/j", d: 0, g: O("prod", "v"), n: "brut, déclarations JODI" },
    oils: { label: "Stocks de pétrole", unit: "Mb", d: 0, g: O("stock", "v"), n: "brut, déclarations JODI" },
    oilr: { label: "Pétrole dans le sous-sol", unit: "Gb", d: 1, g: function (r) { return r.oil_proved ? { v: r.oil_proved.gbbl, m: String(r.oil_proved.year) } : null; }, n: "réserves prouvées, EIA 2021" },
    goldr: { label: "Or dans le sous-sol", unit: "t", d: 0, g: function (r) { return r.mines && r.mines.gold_res ? { v: r.mines.gold_res, m: "2025" } : null; }, n: "réserves minières, USGS 2026" },
    silverr: { label: "Argent dans le sous-sol", unit: "t", d: 0, g: function (r) { return r.mines && r.mines.silver_res ? { v: r.mines.silver_res, m: "2025" } : null; }, n: "réserves minières, USGS 2026" },
    copperr: { label: "Cuivre dans le sous-sol", unit: "Mt", d: 0, g: function (r) { return r.mines && r.mines.copper_res ? { v: r.mines.copper_res / 1e6, m: "2025" } : null; }, n: "réserves minières, USGS 2026" },
    gas: { label: "Gaz stocké en Europe", unit: "Gm³", d: 1, g: function (r) { return r.gas ? { v: r.gas.bcm, m: r.gas.month } : null; }, n: "fin de mois, Eurostat" },
  };
  var S = { layers: { heat: true, zones: false, trade: true, live: true, stock: false }, res: null, metric: "res", pulse: null, seen: {}, fresh: {}, feedSel: false, heat: null, sel: null, country: null, names: {}, feats: null, k: 1 };
  try { var m0 = localStorage.getItem("wm.metric"); if (METRICS[m0]) S.metric = m0; } catch (e) { /* privé */ }
  var svg, g, path, proj, zoom, cent = {}, tip;

  // ── thème : clair / sombre, partagé avec la clé de l'orchestrateur ──
  function isDark() { return !!document.documentElement.dataset.hoTheme; }
  function themeBtn() { $("#wm-theme").textContent = isDark() ? "Clair" : "Sombre"; }
  $("#wm-theme").addEventListener("click", function () {
    var dark = !isDark();
    if (dark) document.documentElement.dataset.hoTheme = "noir"; else delete document.documentElement.dataset.hoTheme;
    try { localStorage.setItem("wm.theme", dark ? "noir" : "blanc"); } catch (e) { /* privé */ }
    themeBtn(); paint();
  });
  themeBtn();

  // ── horloge ──
  function clock() {
    var d = new Date();
    $("#wm-clock").textContent = d.toLocaleDateString("fr-FR", { weekday: "short", day: "2-digit", month: "short", timeZone: "UTC" }) + " · " + d.toISOString().slice(11, 19) + " UTC";
  }
  setInterval(clock, 1000); clock();

  // ── carte ──
  function draw() {
    var box = $("#wm-map"), W = box.clientWidth, H = box.clientHeight;
    box.innerHTML = "";
    svg = d3.select(box).append("svg").attr("viewBox", "0 0 " + W + " " + H);
    var defs = svg.append("defs");
    ["x", "m"].forEach(function (k) {
      defs.append("marker").attr("id", "wm-ah-" + k).attr("viewBox", "0 0 10 10").attr("refX", 9).attr("refY", 5)
        .attr("markerWidth", 5).attr("markerHeight", 5).attr("orient", "auto-start-reverse")
        .append("path").attr("class", "wm-ah " + k).attr("d", "M0,0 L10,5 L0,10 z");
    });
    proj = d3.geoNaturalEarth1().fitExtent([[10, 10], [W - 10, H - 10]], { type: "Sphere" });
    path = d3.geoPath(proj);
    g = svg.append("g");
    g.append("path").attr("class", "wm-sphere").attr("d", path({ type: "Sphere" })).on("click", clear);
    g.append("path").attr("class", "wm-grat").attr("d", path(d3.geoGraticule10()));
    g.append("g").attr("class", "wm-cs").selectAll("path").data(S.feats).join("path")
      .attr("class", "wm-c").attr("d", path).attr("data-iso", function (f) { return +f.id; })
      .on("click", function (ev, f) { select(+f.id); })
      .on("mousemove", function (ev, f) {
        var h = heatOf(+f.id);
        if (S.layers.stock) { showTip(ev, "<b>" + esc(name(+f.id)) + "</b><span>" + esc(METRICS[S.metric].label) + " : " + metricTxt(+f.id) + "</span>"); return; }
        showTip(ev, "<b>" + esc(name(+f.id)) + "</b>" + (h ? "<span>" + h.news + " reprises · " + h.events + " publications fortes</span>" : ""));
      })
      .on("mouseleave", hideTip);
    g.append("g").attr("class", "wm-arcs");
    g.append("g").attr("class", "wm-blips");
    S.feats.forEach(function (f) { cent[+f.id] = d3.geoCentroid(f); });
    zoom = d3.zoom().scaleExtent([1, 8]).on("zoom", function (ev) {
      S.k = ev.transform.k;
      g.attr("transform", ev.transform);
      g.selectAll("path.wm-c").attr("stroke-width", 0.5 / S.k);
      sizeArcs();
      blips();
    });
    svg.call(zoom).on("dblclick.zoom", null);
    tip = document.createElement("div"); tip.className = "wm-tip"; tip.style.display = "none"; box.appendChild(tip);
    var ctl = document.createElement("div"); ctl.className = "wm-zoom";
    ctl.innerHTML = '<button data-z="in" title="Zoomer">+</button><button data-z="out" title="Dézoomer">−</button><button data-z="0" title="Vue entière">⟲</button>';
    box.appendChild(ctl);
    ctl.addEventListener("click", function (ev) {
      var b = ev.target.closest("button"); if (!b) return;
      if (b.dataset.z === "in") svg.transition().duration(180).call(zoom.scaleBy, 1.6);
      else if (b.dataset.z === "out") svg.transition().duration(180).call(zoom.scaleBy, 1 / 1.6);
      else svg.transition().duration(180).call(zoom.transform, d3.zoomIdentity);
    });
    var lg = document.createElement("div"); lg.className = "wm-legend"; lg.id = "wm-legend"; box.appendChild(lg);
    lg.addEventListener("change", function (ev) {
      if (ev.target.id !== "wm-metric") return;
      S.metric = ev.target.value;
      try { localStorage.setItem("wm.metric", S.metric); } catch (e) { /* privé */ }
      paint();
    });
    lg.addEventListener("click", function (ev) { var v = ev.target.closest(".wm-lg-v"); if (v) select(+v.dataset.iso); });
    paint();
  }
  function showTip(ev, html) {
    var r = $("#wm-map").getBoundingClientRect();
    tip.innerHTML = html; tip.style.display = "grid";
    var x = ev.clientX - r.left + 14, y = ev.clientY - r.top + 14;
    if (x + tip.offsetWidth > r.width - 8) x = ev.clientX - r.left - tip.offsetWidth - 10;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function hideTip() { if (tip) tip.style.display = "none"; }
  function name(iso) {
    var c = S.heat && S.heat.countries && S.heat.countries[String(iso)];
    return (c && c.name) || S.names[iso] || "Pays " + iso;
  }
  function heatOf(iso) { return S.heat && S.heat.rows ? S.heat.rows.filter(function (r) { return r.iso === iso; })[0] : null; }
  // couleur = signal : bleu = concentration des médias, rouge = publications macro fortes ; teinte = intensité
  function heatScale(mac) {
    return mac ? d3.interpolateRgb(css("--wm-mac0", "#f6d5d3"), css("--wm-mac1", "#c8312b"))
      : d3.interpolateRgb(css("--wm-news0", "#dbe7f8"), css("--wm-news1", "#1f5fbf"));
  }
  // ── couche Réserves ──
  function month(m) { return /^\d{4}-\d{2}$/.test(m || "") ? m.slice(5) + "/" + m.slice(0, 4) : m || ""; }
  function metricOf(iso) {
    var r = S.res && S.res.rows && S.res.rows[String(iso)], x = r && METRICS[S.metric].g(r);
    return x && x.v != null && isFinite(x.v) ? x : null;
  }
  function metricTxt(iso) {
    var M = METRICS[S.metric], x = metricOf(iso), chg = M.div || S.metric === "money";
    return x ? (chg ? sgn(x.v, M.d) : nf(x.v, M.d)) + " " + M.unit + " · " + esc(month(x.m)) : S.res ? "n/d" : "lecture…";
  }
  function metricMax() {
    var M = METRICS[S.metric];
    if (M.cap) return M.cap;
    return Math.max.apply(null, Object.keys((S.res && S.res.rows) || {}).map(function (k) { var x = metricOf(k); return x ? Math.abs(x.v) : 0; }).concat([1e-9]));
  }
  // mesure signée : bleu = hausse, rouge = baisse ; niveau : bleu, racine carrée pour que les petits pays restent lisibles
  function metricFill(x, max) {
    var M = METRICS[S.metric], t = Math.min(1, Math.abs(x.v) / max);
    if (!M.div && !M.cap && x.v <= 0) return null;
    return heatScale(x.v < 0)(M.div && Math.abs(x.v) < max / 200 ? 0 : 0.08 + 0.92 * Math.sqrt(t));
  }
  function loadStock() {
    if (S.res && S.res.ok) return;
    api("/api/world/reserves").then(function (d) { S.res = d; paint(); }).catch(function (e) { S.res = { ok: false, error: e.message }; paint(); });
  }
  function isMac(h) { return h && 3 * h.events >= h.news && h.events > 0; }
  function sizeArcs() {
    if (!g) return;
    g.selectAll("path.wm-arc").attr("stroke-width", function (d) { return d.w / S.k; });
    g.selectAll("path.wm-arc-hit").attr("stroke-width", 12 / S.k);
    g.selectAll("circle.wm-dot").attr("r", 3.5 / S.k);
  }
  function paint() {
    if (!g) return;
    var rows = (S.heat && S.heat.rows) || [];
    var max = Math.max.apply(null, rows.map(function (r) { return r.heat; }).concat([1]));
    var ipN = heatScale(false), ipM = heatScale(true);
    var t = S.country && S.country.trade, showTrade = S.layers.trade && t && t.ok && cent[S.sel];
    var part = {};
    if (showTrade) {
      (t.exports || []).forEach(function (p) { part[p.iso] = "x"; });
      (t.imports || []).forEach(function (p) { part[p.iso] = part[p.iso] ? "xm" : "m"; });
    }
    var mmax = S.layers.stock ? metricMax() : 0;
    g.selectAll("path.wm-c").attr("style", function (f) {
      if (S.layers.stock) {
        var x = metricOf(+f.id), col = x && metricFill(x, mmax);
        return col ? "fill:" + col : null;
      }
      var iso = +f.id, c = S.heat && S.heat.countries && S.heat.countries[String(iso)];
      if (S.layers.zones && c && ZONE_COL[c.ccy]) return "fill:" + d3.color(ZONE_COL[c.ccy]).copy({ opacity: isDark() ? 0.7 : 0.55 });
      var h = S.layers.heat && heatOf(iso);
      if (h && h.heat > 0) return "fill:" + (isMac(h) ? ipM : ipN)(0.15 + 0.85 * Math.min(1, Math.sqrt(h.heat / max)));
      return null;
    }).classed("sel", function (f) { return +f.id === S.sel; })
      .classed("px", function (f) { return part[+f.id] === "x"; })
      .classed("pm", function (f) { return part[+f.id] === "m"; })
      .classed("pxm", function (f) { return part[+f.id] === "xm"; });
    var arcs = g.select("g.wm-arcs");
    arcs.selectAll("*").remove();
    arcs.classed("focus", false);
    if (showTrade) {
      var from = cent[S.sel], a0 = proj(from);
      var top = Math.max.apply(null, (t.exports || []).concat(t.imports || []).map(function (p) { return p.share; }).concat([1]));
      [["x", t.exports || []], ["m", t.imports || []]].forEach(function (pair) {
        pair[1].forEach(function (p) {
          if (!cent[p.iso]) return;
          var b = proj(cent[p.iso]);
          if (!a0 || !b) return;
          var a = pair[0] === "x" ? a0 : b, z = pair[0] === "x" ? b : a0;     // la flèche suit le flux de marchandises
          // courbe dans le plan de la carte (une géodésique se couperait à l'antiméridien) ; importations de l'autre côté
          var mx = (a[0] + z[0]) / 2, my = (a[1] + z[1]) / 2, dx = z[0] - a[0], dy = z[1] - a[1], k = 0.2;
          var dd = "M" + a[0] + "," + a[1] + " Q" + (mx - dy * k) + "," + (my + dx * k) + " " + z[0] + "," + z[1];
          var d = { kind: pair[0], p: p, w: 0.6 + 1.8 * Math.sqrt(p.share / top) };
          var grp = arcs.append("g").attr("class", "wm-flow " + pair[0]).datum(d);
          grp.append("path").attr("class", "wm-arc " + pair[0]).attr("d", dd).attr("marker-end", "url(#wm-ah-" + pair[0] + ")").datum(d);
          grp.append("path").attr("class", "wm-arc-hit").attr("d", dd)
            .on("mouseenter", function () { arcs.classed("focus", true); grp.classed("hi", true); })
            .on("mousemove", function (ev) {
              var verb = pair[0] === "x" ? "Exportations" : "Importations", fromN = pair[0] === "x" ? name(S.sel) : (p.name || name(p.iso)),
                toN = pair[0] === "x" ? (p.name || name(p.iso)) : name(S.sel);
              showTip(ev, "<b>" + esc(fromN) + " → " + esc(toN) + "</b><span>" + verb + " de " + esc(name(S.sel)) + " · " + nf(p.share, 1) + " % du total · " +
                esc(bn(p.usd)) + " (" + esc(t.year) + ")</span><span class=\"wm-tip-h\">clic : passer à " + esc(p.name || name(p.iso)) + "</span>");
            })
            .on("mouseleave", function () { arcs.classed("focus", false); grp.classed("hi", false); hideTip(); })
            .on("click", function () { hideTip(); select(p.iso); });
        });
      });
      arcs.append("circle").attr("class", "wm-dot").attr("cx", a0[0]).attr("cy", a0[1]);
      sizeArcs();
    }
    legend(max, showTrade ? t : null);
    blips();
  }
  function legend(max, t) {
    var lg = $("#wm-legend");
    if (!lg) return;
    var h = "";
    if (S.layers.stock) {
      var M = METRICS[S.metric], mm = metricMax(), steps = [0.08, 0.31, 0.54, 0.77, 1];
      var gr = function (neg, rev) { var c = steps.map(function (x) { return heatScale(neg)(x); }); return (rev ? c.reverse() : c).join(","); };
      var all = Object.keys((S.res && S.res.rows) || {}).map(function (k) { return { iso: +k, x: metricOf(k), r: S.res.rows[k] }; }).filter(function (o) { return o.x && (M.div || o.x.v); });
      all.sort(function (a, b) { return b.x.v - a.x.v; });
      if (S.metric === "money") { var eu = false; all = all.filter(function (o) { if (o.r.ccy !== "EUR") return true; if (eu) return false; eu = true; return true; }); }
      var line = function (o) { return '<div class="wm-lg-v" data-iso="' + o.iso + '"><span>' + (S.metric === "money" && o.r.ccy === "EUR" ? flag("EU") + " Zone euro" : flag(o.r.iso2) + " " + esc(o.r.name)) + (o.x.old ? " <small>" + esc(month(o.x.m)) + "</small>" : "") + "</span><b>" + (M.div || M.cap ? sgn(o.x.v, M.d) : nf(o.x.v, M.d)) + "</b></div>"; };
      h += '<div class="wm-lg-s"><select id="wm-metric" aria-label="Mesure affichée">' + Object.keys(METRICS).map(function (k) { return '<option value="' + k + '"' + (k === S.metric ? " selected" : "") + ">" + METRICS[k].label + "</option>"; }).join("") + "</select>" +
        (S.res && S.res.ok === false ? '<div class="wm-err">' + esc(S.res.error || "Hub indisponible") + "</div>" : !S.res ? '<div class="wm-lg-n">Lecture…</div>' :
          '<div class="wm-lg-g" style="background:linear-gradient(90deg,' + (M.div ? gr(true, true) + "," : "") + gr(false) + ')"></div><div class="wm-lg-ax"><span>' + (M.div ? "−" + nf(mm, 0) : "0") + "</span>" + (M.div ? "<span>0</span>" : "") + "<span>" + nf(mm, 0) + (M.cap ? " et plus" : "") + " " + M.unit + "</span></div>" +
          (M.div && all.length > 8 ? all.slice(0, 4).map(line).join("") + '<div class="wm-lg-sep"></div>' + all.slice(-4).map(line).join("") : all.slice(0, 7).map(line).join("")) +
          '<div class="wm-lg-n">' + esc(M.n) + " · " + all.length + " pays · sans couleur : non publié</div>") + "</div>";
    } else if (S.layers.zones) {
      h += '<div class="wm-lg-s"><div class="wm-lg-t">Zones monétaires</div><div class="wm-lg-z">' + Object.keys(ZONE_COL).map(function (k) {
        return '<span><i style="background:' + ZONE_COL[k] + '"></i>' + flag(ZONE_FLAG[k]) + " " + k + "</span>"; }).join("") + "</div></div>";
    } else if (S.layers.heat) {
      var grad = function (ip) { return '<div class="wm-lg-g" style="background:linear-gradient(90deg,' + [0.15, 0.36, 0.58, 0.79, 1].map(function (x) { return ip(x); }).join(",") + ')"></div>'; };
      h += '<div class="wm-lg-s"><div class="wm-lg-t">Chaleur · 24 h</div>' +
        '<div class="wm-lg-r"><span>médias</span>' + grad(heatScale(false)) + "</div>" +
        '<div class="wm-lg-r"><span>macro</span>' + grad(heatScale(true)) + "</div>" +
        '<div class="wm-lg-ax"><span>faible</span><span>fort (' + nf(max, 0) + ")</span></div>" +
        '<div class="wm-lg-n">bleu : reprises par les médias ; rouge : publications fortes (−24 h à +72 h) dominantes</div></div>';
    }
    if (S.layers.live) {
      h += '<div class="wm-lg-s"><div class="wm-lg-t">Direct · ' + DOT_MIN + ' min</div><div class="wm-lg-z">' +
        '<span><i style="background:var(--wm-news1)"></i>presse, squawk</span><span><i style="background:var(--wm-mac1)"></i>publication, alerte</span></div>' +
        '<div class="wm-lg-n">clignote : nouvelle entrée de moins de 3 min · taille = nombre</div></div>';
    }
    if (S.layers.trade) {
      if (t) {
        h += '<div class="wm-lg-s"><div class="wm-lg-t">Commerce · ' + esc(name(S.sel)) + " · " + esc(t.year) + "</div>" +
          '<div class="wm-lg-l"><svg width="34" height="8"><line class="wm-arc x" x1="1" y1="4" x2="27" y2="4" stroke-width="1.6" marker-end="url(#wm-ah-x)"/></svg>exportations</div>' +
          '<div class="wm-lg-l"><svg width="34" height="8"><line class="wm-arc m" x1="1" y1="4" x2="27" y2="4" stroke-width="1.6" marker-end="url(#wm-ah-m)"/></svg>importations</div>' +
          '<div class="wm-lg-n">épaisseur = part du total · survol : détail · clic : partenaire</div></div>';
      } else {
        h += '<div class="wm-lg-s"><div class="wm-lg-n">Commerce : cliquer sur un pays pour voir ses flux</div></div>';
      }
    }
    h += '<div class="wm-lg-k">molette : zoom · glisser : déplacer · Échap : désélectionner</div>';
    lg.innerHTML = h;
  }

  // ── bandeau ──
  function strip() {
    var h = S.heat;
    if (!h || h.ok === false) { $("#wm-sit").innerHTML = '<div class="wm-sit-i"><span class="wm-err">' + esc((h && h.error) || "données indisponibles") + "</span></div>"; return; }
    var max = Math.max.apply(null, h.rows.map(function (r) { return r.heat; }).concat([1]));
    $("#wm-sit").innerHTML = h.rows.slice(0, 4).map(function (r) {
      var c = h.countries && h.countries[String(r.iso)];
      return '<div class="wm-sit-i" data-iso="' + r.iso + '"><b><span>' + flag(c && c.iso2) + " " + esc(r.name || name(r.iso)) + "</span><em>" + r.heat + "</em></b>" +
        '<i class="wm-sit-bar"><s class="' + (isMac(r) ? "mac" : "") + '" style="width:' + (100 * r.heat / max).toFixed(0) + '%"></s></i>' +
        "<span>" + r.news + " reprises · " + r.events + " publications fortes</span>" + (r.labels[0] ? "<span>" + esc(r.labels[0]) + "</span>" : "") + "</div>";
    }).join("") || '<div class="wm-sit-i"><span>Rien de saillant sur 24 h.</span></div>';
    $("#wm-up").innerHTML = (h.upcoming || []).slice(0, 4).map(function (e) {
      return "<div><i>" + esc(dt(e.t)) + "</i><b>" + flag(ZONE_FLAG[e.ccy] || e.country) + " " + esc(e.ccy || e.country) + "</b><span>" + esc(e.title) + "</span></div>";
    }).join("") || '<div><span class="muted">Aucune publication forte annoncée sur 72 h.</span></div>';
    $$(".wm-sit-i[data-iso]").forEach(function (x) { x.addEventListener("click", function () { select(+x.dataset.iso); }); });
  }

  // ── volet du pays ──
  function clear() {
    S.sel = null; S.country = null; S.feedSel = false; paint(); feed();
    $("#wm-panel").innerHTML = '<div class="wm-hint">Cliquer sur un pays (ou le chercher en haut) : données macro, publications à venir, trois articles et ses échanges commerciaux.</div>';
    history.replaceState(null, "", location.pathname);
  }
  function select(iso) {
    S.sel = iso; S.country = null; S.feedSel = true;
    setTimeout(feed, 0);
    paint();
    history.replaceState(null, "", "?pays=" + iso);
    $("#wm-panel").innerHTML = '<div class="wm-h"><div class="wm-h-k">Pays</div><div class="wm-h-t">' + esc(name(iso)) + '</div></div><div class="wm-hint">Lecture…</div>';
    api("/api/world/country/" + iso).then(function (d) {
      if (S.sel !== iso) return;
      S.country = d;
      panel(d, iso);
      paint();
    }).catch(function (e) { $("#wm-panel").innerHTML += '<div class="wm-sec wm-err">' + esc(e.message) + "</div>"; });
  }
  // stocks du pays : une ligne par donnée publiée, avec sa variation sur 12 mois et sa date
  function stocksHtml(s) {
    if (!s) return "";
    function ln(k, v, c, m, d) { return '<div class="wm-st"><span>' + k + "</span><b>" + v + '</b><i class="' + cls(c) + '">' + (c == null ? "" : sgn(c, d)) + "</i><small>" + esc(month(m)) + "</small></div>"; }
    var a = "", b = "", m = s.money, r = s.reserves, o = s.oil || {}, n = s.mines || {};
    if (m) a += ln("Masse monétaire, 12 mois <small>" + esc(m.agg || "") + "</small>", sgn(m.yoy, 1) + " %" + (m.pct != null ? " <small>rang p" + nf(m.pct) + "</small>" : ""), null, m.month);
    if (r) {
      a += ln("Réserves de change, Md$", nf(r.ex_gold, 1), r.chg12, r.month, 1);
      if (r.yoy != null) a += ln("Leur variation, 12 mois", sgn(r.yoy, 1) + " %" + (r.pct != null ? " <small>rang p" + nf(r.pct) + "</small>" : ""), null, r.month);
      if (r.gold_t != null) a += ln("Or officiel, t", nf(r.gold_t), r.gold_chg12_t, r.gold_month, 0);
      if (r.gold_share != null) a += ln("Part de l'or", nf(r.gold_share) + " %", null, r.total_month);
    }
    if (o.prod) b += ln("Production de pétrole, kb/j", nf(o.prod.v), o.prod.chg12, o.prod.month, 0);
    if (o.stock) b += ln("Stocks de pétrole, Mb", nf(o.stock.v, 1), o.stock.chg12, o.stock.month, 1);
    if (o.export && o.export.v) b += ln("Exportations de brut, kb/j", nf(o.export.v), o.export.chg12, o.export.month, 0);
    if (o.import && o.import.v) b += ln("Importations de brut, kb/j", nf(o.import.v), o.import.chg12, o.import.month, 0);
    if (s.oil_proved && s.oil_proved.gbbl) b += ln("Pétrole prouvé, Gb", nf(s.oil_proved.gbbl, 1), null, String(s.oil_proved.year));
    if (s.gas) b += ln("Gaz stocké, Gm³", nf(s.gas.bcm, 1), s.gas.chg12, s.gas.month, 1);
    [["gold", "Or", 1, "t"], ["silver", "Argent", 1, "t"], ["copper", "Cuivre", 1000, "kt"]].forEach(function (x) {
      var p = n[x[0] + "_prod"], q = n[x[0] + "_res"];
      if (p != null || q != null) b += ln(x[1] + " : mines, " + x[3] + "/an" + (q != null ? " <small>sous-sol " + nf(q / x[2]) + "</small>" : ""), p != null ? nf(p / x[2]) : "—", null, "2025");
    });
    return (a ? '<div class="wm-sec"><div class="wm-sec-t">Monnaie et réserves<span>variation sur 12 mois</span></div>' + a + "</div>" : "") +
      (b ? '<div class="wm-sec"><div class="wm-sec-t">Matières premières<span>variation sur 12 mois</span></div>' + b + "</div>" : "");
  }
  function bars(list, kind) {
    var max = Math.max.apply(null, list.map(function (p) { return p.share; }).concat([1]));
    return list.map(function (p) {
      return '<div class="wm-bar ' + kind + '" data-iso="' + p.iso + '" title="' + esc(bn(p.usd)) + '"><span style="--w:' + (100 * p.share / max).toFixed(0) + '%">' +
        esc(p.name || name(p.iso)) + "</span><b>" + nf(p.share, 1) + " %</b></div>";
    }).join("");
  }
  function panel(d, iso) {
    if (!d || d.ok === false) { $("#wm-panel").innerHTML = '<div class="wm-sec wm-err">' + esc((d && d.error) || "pays indisponible") + "</div>"; return; }
    var h = '<div class="wm-h"><div class="wm-h-k">' + esc(d.ccy ? d.iso2 + " · " + d.ccy : "Pays") + '</div><div class="wm-h-t">' + flag(d.iso2) + " " + esc(d.name || name(iso)) +
      '</div><button class="wm-h-x" title="Désélectionner (Échap)">×</button></div>';
    if (d.known) {
      var tr = d.trend, su = d.surprise;
      h += '<div class="wm-cells"><div class="wm-cell"><div class="wm-cell-k">Tendance ' + esc(tr ? tr.symbol : "") + '</div><div class="wm-cell-v ' + cls(tr && tr.global) + '">' +
        (tr ? sgn(tr.global, 0) : "—") + '</div><div class="wm-cell-s">' + esc(tr ? tr.verdict + " · " + sgn(tr.d5, 0) + " pts en 5 j" : "pas de paire suivie") + "</div></div>" +
        '<div class="wm-cell"><div class="wm-cell-k">Surprise économique ' + esc(d.ccy) + '</div><div class="wm-cell-v ' + cls(su && su.level) + '">' + (su ? sgn(su.level, 2) : "—") +
        '</div><div class="wm-cell-s">' + (su ? sgn(su.chg5, 2) + " en 5 jours" : "zone non couverte") + "</div></div></div>" + stocksHtml(d.stocks);
      h += '<div class="wm-sec"><div class="wm-sec-t">À venir<span>' + (d.upcoming || []).length + "</span></div>" + ((d.upcoming || []).map(function (e) {
        return '<div class="wm-ev"><i>' + esc(dt(e.t)) + '</i><span><span class="wm-imp ' + esc(e.impact) + '"></span>' + esc(e.title) + (e.country === "EU" ? " <small>(zone euro)</small>" : "") +
          "</span><b>" + (e.forecast != null ? "<small>attendu</small> " + esc(e.forecast) + esc(e.unit || "") : "") + "</b></div>";
      }).join("") || '<div class="muted small">Aucune publication annoncée.</div>') + "</div>";
      h += '<div class="wm-sec"><div class="wm-sec-t">Données publiées<span>les plus récentes en haut</span></div>' + ((d.macro || []).map(function (e) {
        var s = e.sigma;
        return '<div class="wm-ev"><i>' + esc(dt(e.t)) + '</i><span><span class="wm-imp ' + esc(e.impact) + '"></span>' + esc(e.title) + (e.period ? " <small>" + esc(e.period) + "</small>" : "") +
          '</span><b class="' + cls(s) + '">' + esc(e.actual) + esc(e.unit || "") + (e.forecast != null ? " <small>/ " + esc(e.forecast) + "</small>" : e.previous != null ? " <small>préc. " + esc(e.previous) + "</small>" : "") + "</b></div>";
      }).join("") || '<div class="muted small">Pas de publication récente dans le calendrier.</div>') + "</div>";
      h += '<div class="wm-sec"><div class="wm-sec-t">Trois articles<span>72 h</span></div>' + ((d.news || []).map(function (a) {
        var u = safeUrl(a.url);
        return (u ? '<a class="wm-art" href="' + esc(u) + '" target="_blank" rel="noopener">' : '<div class="wm-art">') + esc(a.title) +
          "<small>" + esc([a.source, (a.published || a.date || "").slice(0, 16).replace("T", " ")].filter(Boolean).join(" · ")) + "</small>" + (u ? "</a>" : "</div>");
      }).join("") || '<div class="muted small">' + esc(d.news_error || "Aucun article proche sur 72 h.") + "</div>") + "</div>";
    } else {
      h += '<div class="wm-hint">' + esc(d.note) + "</div>" + stocksHtml(d.stocks);
    }
    var t = d.trade || {};
    h += '<div class="wm-sec"><div class="wm-sec-t">Échanges commerciaux<span>' + (t.ok ? esc(t.year) + " · biens" : "") + "</span></div>" + (t.ok ?
      '<div class="wm-tr"><div><div class="wm-tr-k">Exporte vers · ' + bn(t.exports_total) + "</div>" + bars(t.exports, "x") + '</div><div><div class="wm-tr-k">Importe de · ' +
      bn(t.imports_total) + "</div>" + bars(t.imports, "m") + "</div></div>" : '<div class="wm-err">' + esc(t.error || "Comtrade indisponible") + "</div>") + "</div>";
    h += '<div class="wm-src">Sources : ' + esc(d.sources || "") + (t.ok ? " · " + esc(t.source) : "") + ".</div>";
    $("#wm-panel").innerHTML = h;
    $(".wm-h-x").addEventListener("click", clear);
    $$(".wm-bar[data-iso]").forEach(function (x) {
      x.addEventListener("click", function () { select(+x.dataset.iso); });
      x.addEventListener("mouseenter", function () { if (g) g.selectAll("g.wm-flow").classed("hi", function (d) { return d.p.iso === +x.dataset.iso; }); g && g.select("g.wm-arcs").classed("focus", true); });
      x.addEventListener("mouseleave", function () { if (g) { g.selectAll("g.wm-flow").classed("hi", false); g.select("g.wm-arcs").classed("focus", false); } });
    });
  }

  // ── couches et clavier ──
  function toggle(k) {
    S.layers[k] = !S.layers[k];
    // une seule couleur de fond à la fois
    if (S.layers[k] && ["heat", "zones", "stock"].indexOf(k) >= 0) ["heat", "zones", "stock"].forEach(function (x) { if (x !== k) S.layers[x] = false; });
    if (S.layers.stock) loadStock();
    $$(".wm-layers button").forEach(function (b) { b.classList.toggle("on", !!S.layers[b.dataset.layer]); });
    paint();
  }
  $$(".wm-layers button").forEach(function (b) { b.addEventListener("click", function () { toggle(b.dataset.layer); }); });
  document.addEventListener("keydown", function (ev) {
    if (ev.target.closest("input, textarea")) return;
    if (ev.key === "Escape") clear();
    else if (ev.key === "1") toggle("heat");
    else if (ev.key === "2") toggle("zones");
    else if (ev.key === "3") toggle("trade");
    else if (ev.key === "4") toggle("live");
    else if (ev.key === "5") toggle("stock");
    else if (ev.key === "b" || ev.key === "B") setLive(pip.hidden);
  });
  function fillNames() {
    var seen = {}, opts = [];
    Object.keys(S.names).forEach(function (iso) {
      var n = name(+iso);
      if (!seen[n]) { seen[n] = +iso; opts.push(n); }
    });
    opts.sort(function (a, b) { return a.localeCompare(b, "fr"); });
    $("#wm-names").innerHTML = opts.map(function (n) { return '<option value="' + esc(n) + '">'; }).join("");
    $("#wm-find").addEventListener("change", function (ev) {
      var v = ev.target.value.trim().toLowerCase(), hit = null;
      Object.keys(seen).forEach(function (n) { if (!hit && n.toLowerCase() === v) hit = seen[n]; });
      if (!hit) Object.keys(seen).forEach(function (n) { if (!hit && n.toLowerCase().indexOf(v) === 0) hit = seen[n]; });
      if (hit) { select(hit); ev.target.value = ""; ev.target.blur(); }
    });
  }

  // ── Bloomberg en direct : identifiant relu par l'orchestrateur, fenêtre mobile et redimensionnable ──
  var pip = $("#wm-pip"), frame = $("#wm-pip-f"), LIVE = null;
  var SIZES = { s: [340, 220], m: [480, 300], l: [720, 440] };
  function geomSave() {
    var r = pip.getBoundingClientRect();
    try { localStorage.setItem("wm.pip", JSON.stringify({ l: r.left, t: r.top, w: r.width, h: r.height })); } catch (e) { /* privé */ }
  }
  function geomPut(l, t, w, h) {
    w = Math.max(260, Math.min(window.innerWidth - 10, w)); h = Math.max(170, Math.min(window.innerHeight - 10, h));
    l = Math.max(0, Math.min(window.innerWidth - 120, l)); t = Math.max(0, Math.min(window.innerHeight - 40, t));
    pip.style.left = l + "px"; pip.style.top = t + "px"; pip.style.width = w + "px"; pip.style.height = h + "px";
    pip.style.right = "auto"; pip.style.bottom = "auto";
  }
  function geomLoad() {
    try { var g0 = JSON.parse(localStorage.getItem("wm.pip") || "null"); if (g0) geomPut(g0.l, g0.t, g0.w, g0.h); } catch (e) { /* rien */ }
  }
  function liveLoad(force) {
    return api("/api/world/live" + (force ? "?refresh=true" : "")).then(function (d) { LIVE = d; return d; })
      .catch(function (e) { LIVE = { ok: false, error: e.message, fallback: "https://www.bloomberg.com/live" }; return LIVE; });
  }
  function livePaint() {
    var d = LIVE || {};
    if (d.ok) {
      $("#wm-pip-t").textContent = (d.channel || "Bloomberg") + " · direct";
      $("#wm-pip-t").title = (d.title || "") + " · relu " + dt(d.checked_at) + " UTC";
      $("#wm-pip-out").href = safeUrl(d.watch) || "#";
      if (!frame.dataset.custom) frame.src = d.embed;
      $("#wm-pip-b").classList.remove("off");
    } else {
      $("#wm-pip-t").textContent = "Bloomberg · pas de direct trouvé";
      $("#wm-pip-out").href = safeUrl(d.fallback) || "https://www.bloomberg.com/live";
      $("#wm-pip-b").classList.add("off");
      $("#wm-pip-b").dataset.msg = "Aucun direct YouTube intégrable pour l'instant. ↗ ouvre bloomberg.com/live.";
    }
  }
  function setLive(on) {
    pip.hidden = !on;
    $("#wm-live-btn").classList.toggle("on", on);
    if (on) { geomLoad(); if (LIVE) livePaint(); liveLoad(!LIVE).then(livePaint); }
    else { frame.src = ""; delete frame.dataset.custom; }
    try { localStorage.setItem("wm.live", on ? "1" : ""); } catch (e) { /* stockage indisponible */ }
  }
  $("#wm-live-btn").addEventListener("click", function () { setLive(pip.hidden); });
  $("#wm-pip-x").addEventListener("click", function () { setLive(false); });
  $$(".wm-pip-h button[data-size]").forEach(function (b) {
    b.addEventListener("click", function () {
      var s = SIZES[b.dataset.size], r = pip.getBoundingClientRect();
      geomPut(r.right - s[0], r.bottom - s[1], s[0], s[1]); geomSave();     // grandit vers le haut et la gauche : reste à l'écran
    });
  });
  $("#wm-pip-src").addEventListener("change", function (ev) {
    var v = ev.target.value.trim(), m = v.match(/(?:v=|youtu\.be\/|embed\/|live\/)([\w-]{11})/) || v.match(/^([\w-]{11})$/);
    if (m) { frame.dataset.custom = "1"; frame.src = "https://www.youtube.com/embed/" + m[1] + "?autoplay=1&mute=1"; }
    else { delete frame.dataset.custom; livePaint(); }
  });
  function pointerDrag(el, onMove) {
    el.addEventListener("pointerdown", function (ev) {
      if (ev.target.closest("input, button, a")) return;
      ev.preventDefault();
      var r = pip.getBoundingClientRect(), sx = ev.clientX, sy = ev.clientY;
      pip.classList.add("drag");
      function mv(e) { onMove(r, e.clientX - sx, e.clientY - sy); }
      function up() { pip.classList.remove("drag"); document.removeEventListener("pointermove", mv); document.removeEventListener("pointerup", up); geomSave(); }
      document.addEventListener("pointermove", mv); document.addEventListener("pointerup", up);
    });
  }
  pointerDrag($("#wm-pip-h"), function (r, dx, dy) { geomPut(r.left + dx, r.top + dy, r.width, r.height); });
  pointerDrag($(".wm-pip-rs.se"), function (r, dx, dy) { geomPut(r.left, r.top, r.width + dx, r.height + dy); });
  pointerDrag($(".wm-pip-rs.nw"), function (r, dx, dy) {
    var w = Math.max(260, r.width - dx), h = Math.max(170, r.height - dy);
    geomPut(r.right - w, r.bottom - h, w, h);
  });
  setInterval(function () { if (!pip.hidden && !frame.dataset.custom) { var old = LIVE && LIVE.video_id; liveLoad(true).then(function (d) { if (d.video_id !== old) livePaint(); }); } }, 600000);
  try { if (localStorage.getItem("wm.live")) setLive(true); } catch (e) { /* stockage indisponible */ }


  // ── en direct : dépêches, squawk et publications (/api/world/pulse, toutes les 20 s) ──
  // Un point par pays touché depuis 90 min (bleu : presse et squawk ; rouge : publication ou alerte), qui clignote
  // tant qu'une nouvelle entrée a moins de 3 min ; fil à droite ; notification pour les entrées importantes.
  var PULSE_MS = 20000, FRESH_MS = 180000, DOT_MIN = 90;
  var notifyOn = true;
  try { notifyOn = localStorage.getItem("wm.notify") !== "0"; } catch (e) { /* privé */ }
  function iso2(iso) { var c = S.heat && S.heat.countries && S.heat.countries[String(iso)]; return c && c.iso2; }
  function hm(ts) { return new Date(ts * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }); }
  function isRed(it) { return it.kind === "macro" || it.alert || it.level >= 3; }
  function fresh(it) { return S.fresh[it.id] && Date.now() - S.fresh[it.id] < FRESH_MS; }
  function blips() {
    if (!g) return;
    var layer = g.select("g.wm-blips");
    if (!S.layers.live || !S.pulse || !S.pulse.items) { layer.selectAll("*").remove(); return; }
    var lim = Date.now() / 1000 - DOT_MIN * 60, by = {};
    S.pulse.items.forEach(function (it) {
      if (it.ts < lim) return;
      (it.isos || []).slice(0, 2).forEach(function (iso) {
        if (!cent[iso]) return;
        var b = by[iso] || (by[iso] = { iso: iso, n: 0, red: false, fresh: false, items: [] });
        b.n += 1; b.red = b.red || isRed(it); b.fresh = b.fresh || fresh(it);
        if (b.items.length < 4) b.items.push(it);
      });
    });
    var data = Object.keys(by).map(function (k) { return by[k]; });
    var k = S.k || 1;
    var sel = layer.selectAll("g.wm-blip").data(data, function (d) { return d.iso; });
    sel.exit().remove();
    var ent = sel.enter().append("g").attr("class", "wm-blip");
    ent.append("circle").attr("class", "ring");
    ent.append("circle").attr("class", "core");
    ent.on("click", function (ev, d) { ev.stopPropagation(); select(d.iso); })
      .on("mousemove", function (ev, d) {
        showTip(ev, "<b>" + flag(iso2(d.iso)) + " " + esc(name(d.iso)) + " · " + d.n + " en " + DOT_MIN + " min</b>" + d.items.map(function (it) {
          return "<span>" + hm(it.ts) + " · " + esc(it.title) + (it.detail ? " · " + esc(it.detail) : "") + "</span>"; }).join(""));
      })
      .on("mouseleave", hideTip);
    ent.merge(sel).each(function (d) {
      var p = proj(cent[d.iso]), r = (2.6 + Math.min(4, Math.sqrt(d.n))) / k;
      var el = d3.select(this).attr("class", "wm-blip " + (d.red ? "m" : "n") + (d.fresh ? " fresh" : ""));
      el.select(".core").attr("cx", p[0]).attr("cy", p[1]).attr("r", r).attr("stroke-width", 0.8 / k);
      el.select(".ring").attr("cx", p[0]).attr("cy", p[1]).attr("r", r).attr("stroke-width", 1.4 / k);
    });
  }
  function feed() {
    var box = $("#wm-feed-l");
    if (!box) return;
    $("#wm-feed-scope").textContent = S.feedSel && S.sel ? name(S.sel) : "Tout";
    $("#wm-notify").classList.toggle("off", !notifyOn);
    var d = S.pulse;
    if (!d) return;
    if (d.ok === false) { box.innerHTML = '<div class="wm-hint wm-err">' + esc(d.error || "fil indisponible") + "</div>"; return; }
    var items = d.items || [];
    if (S.feedSel && S.sel) items = items.filter(function (it) { return (it.isos || []).indexOf(S.sel) >= 0; });
    box.innerHTML = items.slice(0, 60).map(function (it) {
      var u = safeUrl(it.url), tag = u ? "a" : "div";
      var fl = (it.isos || []).map(function (i) { return flag(iso2(i)); }).join(" ");
      var lab = it.kind === "macro" ? "publication" : it.kind === "squawk" ? "squawk" : "presse";
      var sur = it.surprise == null ? "" : ' · surprise <b class="' + cls(it.surprise) + '">' + sgn(it.surprise, 2) + "</b>";
      return "<" + tag + ' class="wm-fi l' + it.level + " " + esc(it.kind) + (fresh(it) ? " fresh" : "") + '"' + (u ? ' href="' + esc(u) + '" target="_blank" rel="noopener"' : "") + ">" +
        '<span class="wm-fi-m"><i>' + hm(it.ts) + "</i><em>" + lab + "</em><span>" + esc(it.source || "") + "</span><span>" + fl + "</span></span>" +
        esc(it.title) + (it.detail ? '<span class="wm-fi-d">' + esc(it.detail) + sur + "</span>" : "") + "</" + tag + ">";
    }).join("") || '<div class="wm-hint">' + (S.feedSel && S.sel ? "Rien sur " + esc(name(S.sel)) + " depuis " + d.hours + " h." : "Rien depuis " + d.hours + " h.") + "</div>";
    $("#wm-feed-f").textContent = "relu " + new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) + " · " + (d.items || []).length + " entrées sur " + d.hours + " h · pays tirés du titre";
  }
  function toast(it) {
    var box = $("#wm-toasts");
    if (!box || !notifyOn) return;
    while (box.children.length >= 4) box.removeChild(box.firstChild);
    var t = document.createElement("div");
    t.className = "wm-toast" + (isRed(it) ? " m" : "");
    var fl = (it.isos || []).map(function (i) { return flag(iso2(i)); }).join(" ");
    t.innerHTML = "<small>" + hm(it.ts) + " · " + (it.kind === "macro" ? "publication" : esc(it.source || it.kind)) + " " + fl + "</small>" + esc(it.title) + (it.detail ? '<span class="wm-fi-d">' + esc(it.detail) + "</span>" : "");
    t.addEventListener("click", function () { if (it.isos && it.isos[0]) select(it.isos[0]); else if (safeUrl(it.url)) window.open(it.url, "_blank", "noopener"); t.remove(); });
    box.appendChild(t);
    setTimeout(function () { t.classList.add("out"); setTimeout(function () { t.remove(); }, 450); }, 9000);
  }
  function pulseLoad() {
    return api("/api/world/pulse").then(function (d) {
      var first = !S.pulse, now = Date.now(), news = [];
      (d.items || []).forEach(function (it) {
        if (S.seen[it.id]) return;
        S.seen[it.id] = 1;
        if (first) { if (now / 1000 - it.ts < FRESH_MS / 1000) S.fresh[it.id] = now - (now / 1000 - it.ts) * 1000; return; }
        S.fresh[it.id] = now;
        news.push(it);
      });
      S.pulse = d;
      news.filter(function (it) { return it.level >= 2 || it.kind === "macro"; }).slice(0, 3).reverse().forEach(toast);
      blips(); feed();
    }).catch(function (e) { if (!S.pulse) { S.pulse = { ok: false, error: e.message }; feed(); } });
  }
  $("#wm-notify").addEventListener("click", function () {
    notifyOn = !notifyOn;
    try { localStorage.setItem("wm.notify", notifyOn ? "1" : "0"); } catch (e) { /* privé */ }
    feed();
  });
  $("#wm-feed-scope").addEventListener("click", function () { S.feedSel = !S.feedSel; feed(); });
  setInterval(function () { blips(); }, 30000);  // les points cessent de clignoter, les vieux s'effacent

  // ── démarrage ──
  function boot() {
    if (!window.d3 || !window.topojson) { $("#wm-map").innerHTML = '<div class="wm-loading">Carte indisponible : d3 n\'a pas pu être chargé.</div>'; return; }
    P.heat.then(function (h) { S.heat = h; strip(); });
    Promise.all([P.atlas, P.heat]).then(function (res) {
      var topo = res[0];
      S.feats = topojson.feature(topo, topo.objects.countries).features.filter(function (f) { return f.id != null && f.id !== "010"; });
      S.feats.forEach(function (f) { S.names[+f.id] = f.properties.name; });
      S.heat = res[1];
      draw();
      fillNames();
      var q = new URLSearchParams(location.search).get("pays");
      if (q && /^\d{1,3}$/.test(q)) select(+q);
      pulseLoad();
    }).catch(function (e) { $("#wm-map").innerHTML = '<div class="wm-loading">' + esc(e.message) + "</div>"; });
    setInterval(function () { if (!document.hidden) pulseLoad(); }, PULSE_MS);
    setInterval(function () { api("/api/world/heat").then(function (h) { S.heat = h; strip(); paint(); }).catch(function () {}); }, 300000);
    var t; window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(function () { if (S.feats) draw(); }, 200); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
