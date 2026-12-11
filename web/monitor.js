/* World Monitor : carte du monde (d3-geo + world-atlas), chaleur par pays, zones monétaires, liens commerciaux du
   pays choisi, volet du pays (macro, publications, articles, échanges) et fenêtre Bloomberg mobile.
   Données : /api/world/heat et /api/world/country/{iso} (orchestrateur, qui lit le Hub et UN Comtrade). */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var esc = function (s) { return s == null ? "" : String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var safeUrl = function (u) { return /^https?:\/\//i.test(String(u || "")) ? String(u) : ""; };
  var nf = function (v, d) { return v == null || !isFinite(v) ? "—" : Number(v).toLocaleString("fr-FR", { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); };
  var sgn = function (v, d) { return v == null || !isFinite(v) ? "—" : (v > 0 ? "+" : v < 0 ? "−" : "") + nf(Math.abs(v), d); };
  var cls = function (v) { return v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : ""; };
  var bn = function (v) { return v == null ? "—" : v >= 1e12 ? nf(v / 1e12, 2) + " T$" : nf(v / 1e9, 1) + " Md$"; };
  var dt = function (t) {
    if (!t) return "";
    var d = new Date(t);
    return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short", timeZone: "UTC" }) + " " + d.toISOString().slice(11, 16);
  };
  var api = function (p) { return fetch(p).then(function (r) { if (!r.ok) throw new Error(r.status + " " + p); return r.json(); }); };
  var ZONE_COL = { EUR: "#2f6fb0", USD: "#111111", GBP: "#7a4fb0", JPY: "#c0392b", CHF: "#b0703a", CAD: "#3a8f5c", AUD: "#d18b1f", NZD: "#14a0a0", CNY: "#a0336b" };

  var S = { layers: { heat: true, zones: false, trade: true }, heat: null, sel: null, country: null, names: {}, feats: null };
  var svg, g, path, proj, cent = {}, tip;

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
    proj = d3.geoNaturalEarth1().fitExtent([[10, 10], [W - 10, H - 10]], { type: "Sphere" });
    path = d3.geoPath(proj);
    g = svg.append("g");
    g.append("path").attr("class", "wm-sphere").attr("d", path({ type: "Sphere" }));
    g.append("path").attr("class", "wm-grat").attr("d", path(d3.geoGraticule10()));
    g.append("g").attr("class", "wm-cs").selectAll("path").data(S.feats).join("path")
      .attr("class", "wm-c").attr("d", path).attr("data-iso", function (f) { return +f.id; })
      .on("click", function (ev, f) { select(+f.id); })
      .on("mousemove", function (ev, f) {
        var h = heatOf(+f.id), r = box.getBoundingClientRect();
        tip.style.display = "block";
        tip.style.left = (ev.clientX - r.left + 12) + "px"; tip.style.top = (ev.clientY - r.top + 12) + "px";
        tip.textContent = name(+f.id) + (h ? " · " + h.news + " reprises, " + h.events + " publications fortes" : "");
      })
      .on("mouseleave", function () { tip.style.display = "none"; });
    g.append("g").attr("class", "wm-arcs");
    S.feats.forEach(function (f) { cent[+f.id] = d3.geoCentroid(f); });
    svg.call(d3.zoom().scaleExtent([1, 8]).on("zoom", function (ev) { g.attr("transform", ev.transform); }));
    tip = document.createElement("div"); tip.className = "wm-tip"; tip.style.display = "none"; box.appendChild(tip);
    var lg = document.createElement("div"); lg.className = "wm-legend"; lg.id = "wm-legend"; box.appendChild(lg);
    paint();
  }
  function name(iso) {
    var c = S.heat && S.heat.countries[String(iso)];
    return (c && c.name) || S.names[iso] || "Pays " + iso;
  }
  function heatOf(iso) { return S.heat ? S.heat.rows.filter(function (r) { return r.iso === iso; })[0] : null; }
  function paint() {
    if (!g) return;
    var max = S.heat ? Math.max.apply(null, S.heat.rows.map(function (r) { return r.heat; }).concat([1])) : 1;
    g.selectAll("path.wm-c").attr("style", function (f) {
      var iso = +f.id, c = S.heat && S.heat.countries[String(iso)];
      if (S.layers.zones && c && ZONE_COL[c.ccy]) return "fill:" + d3.color(ZONE_COL[c.ccy]).copy({ opacity: 0.55 });
      var h = S.layers.heat && heatOf(iso);
      if (h && h.heat > 0) return "fill:" + d3.interpolateRgb("#f3d9a8", "#c0392b")(Math.min(1, Math.sqrt(h.heat / max)));
      return null;
    }).classed("sel", function (f) { return +f.id === S.sel; });
    var arcs = g.select("g.wm-arcs");
    arcs.selectAll("*").remove();
    var t = S.country && S.country.trade;
    var lg = $("#wm-legend");
    if (S.layers.trade && t && t.ok && cent[S.sel]) {
      var from = cent[S.sel];
      [["x", t.exports], ["m", t.imports]].forEach(function (pair) {
        pair[1].forEach(function (p) {
          if (!cent[p.iso]) return;
          var a = proj(from), b = proj(cent[p.iso]);
          if (!a || !b) return;
          // courbe dans le plan de la carte (une géodésique se couperait à l'antiméridien) ; importations courbées de l'autre côté
          var mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, dx = b[0] - a[0], dy = b[1] - a[1], k = pair[0] === "x" ? 0.22 : -0.22;
          arcs.append("path").attr("class", "wm-arc " + pair[0]).attr("stroke-width", Math.max(0.8, Math.sqrt(p.share) * 1.1))
            .attr("d", "M" + a[0] + "," + a[1] + " Q" + (mx - dy * k) + "," + (my + dx * k) + " " + b[0] + "," + b[1]);
        });
      });
      arcs.append("circle").attr("class", "wm-dot").attr("r", 3.5).attr("cx", proj(from)[0]).attr("cy", proj(from)[1]);
      lg.innerHTML = '<span><i style="background:var(--pos)"></i>exportations de ' + esc(name(S.sel)) + "</span>" +
        '<span><i style="background:var(--neg)"></i>importations</span><span>épaisseur = part du total, ' + esc(t.year) + "</span>";
    } else if (S.layers.zones) {
      lg.innerHTML = Object.keys(ZONE_COL).map(function (k) { return '<span><i style="background:' + ZONE_COL[k] + ';height:8px"></i>' + k + "</span>"; }).join("");
    } else {
      lg.innerHTML = S.layers.heat ? "<span>Chaleur : médias qui reprennent un sujet du pays (24 h) + publications fortes</span>" : "<span>Cliquer sur un pays</span>";
    }
  }

  // ── bandeau ──
  function strip() {
    var h = S.heat;
    if (!h || h.ok === false) { $("#wm-sit").innerHTML = '<div class="wm-sit-i"><span class="wm-err">' + esc((h && h.error) || "données indisponibles") + "</span></div>"; return; }
    $("#wm-sit").innerHTML = h.rows.slice(0, 4).map(function (r) {
      return '<div class="wm-sit-i" data-iso="' + r.iso + '"><b>' + esc(r.name || name(r.iso)) + "<em>" + r.heat + "</em></b>" +
        "<span>" + r.news + " reprises · " + r.events + " publications fortes</span>" + (r.labels[0] ? "<span>" + esc(r.labels[0]) + "</span>" : "") + "</div>";
    }).join("") || '<div class="wm-sit-i"><span>Rien de saillant sur 24 h.</span></div>';
    $("#wm-up").innerHTML = (h.upcoming || []).slice(0, 4).map(function (e) {
      return "<div><i>" + esc(dt(e.t)) + "</i><b>" + esc(e.ccy || e.country) + "</b><span>" + esc(e.title) + "</span></div>";
    }).join("") || '<div><span class="muted">Aucune publication forte annoncée sur 72 h.</span></div>';
    document.querySelectorAll(".wm-sit-i[data-iso]").forEach(function (x) { x.addEventListener("click", function () { select(+x.dataset.iso); }); });
  }

  // ── volet du pays ──
  function select(iso) {
    S.sel = iso; S.country = null;
    paint();
    $("#wm-panel").innerHTML = '<div class="wm-h"><div class="wm-h-k">Pays</div><div class="wm-h-t">' + esc(name(iso)) + '</div></div><div class="wm-hint">Lecture…</div>';
    api("/api/world/country/" + iso).then(function (d) {
      if (S.sel !== iso) return;
      S.country = d;
      panel(d, iso);
      paint();
    }).catch(function (e) { $("#wm-panel").innerHTML += '<div class="wm-sec wm-err">' + esc(e.message) + "</div>"; });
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
    var h = '<div class="wm-h"><div class="wm-h-k">' + esc(d.ccy ? d.iso2 + " · " + d.ccy : "Pays") + '</div><div class="wm-h-t">' + esc(d.name || name(iso)) + "</div></div>";
    if (d.known) {
      var tr = d.trend, su = d.surprise;
      h += '<div class="wm-cells"><div class="wm-cell"><div class="wm-cell-k">Tendance ' + esc(tr ? tr.symbol : "") + '</div><div class="wm-cell-v ' + cls(tr && tr.global) + '">' +
        (tr ? sgn(tr.global, 0) : "—") + '</div><div class="wm-cell-s">' + esc(tr ? tr.verdict + " · " + sgn(tr.d5, 0) + " pts en 5 j" : "pas de paire suivie") + "</div></div>" +
        '<div class="wm-cell"><div class="wm-cell-k">Surprise économique ' + esc(d.ccy) + '</div><div class="wm-cell-v ' + cls(su && su.level) + '">' + (su ? sgn(su.level, 2) : "—") +
        '</div><div class="wm-cell-s">' + (su ? sgn(su.chg5, 2) + " en 5 jours" : "zone non couverte") + "</div></div></div>";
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
      h += '<div class="wm-hint">' + esc(d.note) + "</div>";
    }
    var t = d.trade || {};
    h += '<div class="wm-sec"><div class="wm-sec-t">Échanges commerciaux<span>' + (t.ok ? esc(t.year) + " · biens" : "") + "</span></div>" + (t.ok ?
      '<div class="wm-tr"><div><div class="wm-tr-k">Exporte vers · ' + bn(t.exports_total) + "</div>" + bars(t.exports, "x") + '</div><div><div class="wm-tr-k">Importe de · ' +
      bn(t.imports_total) + "</div>" + bars(t.imports, "m") + "</div></div>" : '<div class="wm-err">' + esc(t.error || "Comtrade indisponible") + "</div>") + "</div>";
    h += '<div class="wm-src">Sources : ' + esc(d.sources || "") + (t.ok ? " · " + esc(t.source) : "") + ".</div>";
    $("#wm-panel").innerHTML = h;
    document.querySelectorAll(".wm-bar[data-iso]").forEach(function (x) { x.addEventListener("click", function () { select(+x.dataset.iso); }); });
  }

  // ── couches ──
  document.querySelectorAll(".wm-layers button").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.dataset.layer;
      S.layers[k] = !S.layers[k];
      if (k === "zones" && S.layers.zones) { S.layers.heat = false; $('[data-layer="heat"]').classList.remove("on"); }
      if (k === "heat" && S.layers.heat) { S.layers.zones = false; $('[data-layer="zones"]').classList.remove("on"); }
      b.classList.toggle("on", S.layers[k]);
      paint();
    });
  });

  // ── Bloomberg en direct : fenêtre mobile et redimensionnable ──
  var LIVE = "https://www.youtube.com/embed/live_stream?channel=UCIALMKvObZNtJ6AmdCLP7Lg&autoplay=1&mute=1";
  var pip = $("#wm-pip"), frame = $("#wm-pip-f");
  function setLive(on) {
    pip.hidden = !on;
    $("#wm-live-btn").classList.toggle("on", on);
    if (on && !frame.src) frame.src = LIVE;
    if (!on) frame.src = "";
    try { localStorage.setItem("wm.live", on ? "1" : ""); } catch (e) { /* stockage indisponible */ }
  }
  $("#wm-live-btn").addEventListener("click", function () { setLive(pip.hidden); });
  $("#wm-pip-x").addEventListener("click", function () { setLive(false); });
  $("#wm-pip-src").addEventListener("change", function (ev) {
    var v = ev.target.value.trim(), m = v.match(/(?:v=|youtu\.be\/|embed\/|live\/)([\w-]{11})/) || v.match(/^([\w-]{11})$/);
    frame.src = m ? "https://www.youtube.com/embed/" + m[1] + "?autoplay=1&mute=1" : LIVE;
  });
  (function drag() {
    var h = $("#wm-pip-h"), sx, sy, ox, oy;
    h.addEventListener("mousedown", function (ev) {
      if (ev.target.closest("input, button")) return;
      var r = pip.getBoundingClientRect();
      sx = ev.clientX; sy = ev.clientY; ox = r.left; oy = r.top;
      pip.classList.add("drag");
      function mv(e) {
        pip.style.left = Math.max(0, Math.min(window.innerWidth - 120, ox + e.clientX - sx)) + "px";
        pip.style.top = Math.max(0, Math.min(window.innerHeight - 40, oy + e.clientY - sy)) + "px";
        pip.style.right = "auto"; pip.style.bottom = "auto";
      }
      function up() { pip.classList.remove("drag"); document.removeEventListener("mousemove", mv); document.removeEventListener("mouseup", up); }
      document.addEventListener("mousemove", mv); document.addEventListener("mouseup", up);
    });
  })();
  try { if (localStorage.getItem("wm.live")) setLive(true); } catch (e) { /* stockage indisponible */ }

  // ── démarrage ──
  function boot() {
    if (!window.d3 || !window.topojson) { $("#wm-map").innerHTML = '<div class="wm-loading">Carte indisponible : d3 n\'a pas pu être chargé (réseau).</div>'; return; }
    Promise.all([d3.json("https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json"), api("/api/world/heat").catch(function (e) { return { ok: false, error: e.message }; })])
      .then(function (res) {
        var topo = res[0];
        S.feats = topojson.feature(topo, topo.objects.countries).features.filter(function (f) { return f.id != null && f.id !== "010"; });
        S.feats.forEach(function (f) { S.names[+f.id] = f.properties.name; });
        S.heat = res[1];
        strip();
        draw();
        var q = new URLSearchParams(location.search).get("pays");
        if (q && /^\d{1,3}$/.test(q)) select(+q);
      }).catch(function (e) { $("#wm-map").innerHTML = '<div class="wm-loading">' + esc(e.message) + "</div>"; });
    setInterval(function () { api("/api/world/heat").then(function (h) { S.heat = h; strip(); paint(); }).catch(function () {}); }, 300000);
    var t; window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(function () { if (S.feats) draw(); }, 200); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
