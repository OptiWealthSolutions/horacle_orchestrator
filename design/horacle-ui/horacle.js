/* Horacle UI 1.3.0 — barre d'écosystème commune. Source : Horacle Orchestrator/design/horacle-ui/ (copie exacte
   dans chaque projet). Injecte en haut de <body> la MÊME barre partout : marque et sections du desk.
   Une section mène soit à une vue de l'orchestrateur (:8700/#…), soit directement à une application.
   La section active est reconnue par le port (ou <script data-app="…">) et, dans l'orchestrateur, par l'ancre.
   1.3 : une copie locale charge d'abord la version vivante servie par l'orchestrateur (:8700/ui/horacle.js et
   horacle.css) ; elle ne se dessine elle-même que si l'orchestrateur ne répond pas. La barre est donc identique
   dans toutes les applications, même quand une copie n'a pas été resynchronisée. Investissement et Trading
   deviennent des menus (Capitalis / Analyses / Doctrine ; PropFirm / Stratégies / Alpha & OOS). */
(function () {
  var ORCH = "http://127.0.0.1:8700/";
  var cs = document.currentScript;
  var dataApp = cs && cs.dataset ? cs.dataset.app : "";
  var isLive = !!(cs && cs.src && cs.src.indexOf(ORCH + "ui/horacle.js") === 0);
  if (!isLive && location.port !== "8700" && dataApp !== "orchestrator" && !window.__horacleEcoTried) {
    window.__horacleEcoTried = true;
    var settled = false;
    var local = function () { if (settled) return; settled = true; boot(dataApp); };
    var live = document.createElement("script");
    live.src = ORCH + "ui/horacle.js";
    if (dataApp) live.setAttribute("data-app", dataApp);
    live.onload = function () { settled = true; if (!window.__horacleEco) boot(dataApp); };
    live.onerror = local;
    setTimeout(local, 1500);
    var css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = ORCH + "ui/horacle.css";
    (document.head || document.documentElement).appendChild(css);
    (document.head || document.documentElement).appendChild(live);
    return;
  }
  boot(dataApp);

  function boot(me) {
  if (window.__horacleEco) return;
  window.__horacleEco = true;
  var ITEMS = [
    { id: "overview", label: "Dashboard", hash: "" },
    { id: "investissement", label: "Investissement", ports: ["3002", "8003"], children: [
      { id: "capitalis", label: "Capitalis", sub: "portefeuilles", hash: "investissement/capitalis" },
      { id: "analyses_eq", label: "Analyses", sub: "notes société", hash: "investissement/equity" },
      { id: "doctrine_inv", label: "Doctrine", sub: "méthode", hash: "investissement/doctrine_invest" },
    ]},
    { id: "macro", label: "Macro", hash: "macro", ports: ["8000"] },
    { id: "recherche", label: "Recherche", url: "http://127.0.0.1:3001/", ports: ["3001", "8001"] },
    { id: "trading", label: "Trading", children: [
      { id: "propfirm", label: "PropFirm", sub: ":8830 ↗", url: "http://127.0.0.1:8830/", ports: ["8830"] },
      { id: "strategies", label: "Stratégies", sub: ":8050 ↗", url: "http://127.0.0.1:8050/", ports: ["8050"] },
      { id: "edge", label: "Alpha & OOS", sub: "decay · OOS vierge", hash: "strategies/edge" },
    ]},
    { id: "account", label: "Account", children: [
      { id: "vps", label: "VPS", sub: "Honor & OVH", hash: "vps" },
      { id: "live", label: "Live", sub: "Track Record", hash: "live" },
    ]},
    { id: "perso", label: "Perso", hash: "perso", ports: ["8002", "5173"] },
    { id: "learning", label: "Learning", hash: "learning" },
    { id: "systeme", label: "Système", hash: "systeme" },
  ];
  // Ancres de l'orchestrateur (anciennes comprises) → id de l'item ou sous-item
  var ALIAS = { "": "overview", overview: "overview", investissement: "investissement", capitalis: "capitalis",
    equity: "analyses_eq", doctrine_invest: "doctrine_inv", edge: "edge",
    macro: "macro", hub: "macro", live: "live", track: "live", fonds_propres: "live",
    strategies: "strategies", thanos: "strategies", proplab: "propfirm", propfirm: "propfirm", recherche: "recherche", research: "recherche",
    vps: "vps", vps_bridge: "vps", vps_files: "vps", vps_backtest: "vps", vps_offload: "vps", vps_results: "vps",
    digest: "overview", perso: "perso", os: "perso", apply: "perso", learning: "learning", polyglot: "learning", systeme: "systeme", code: "systeme", journal: "systeme" };
  var APP_PORT = { orchestrator: "8700", thanos: "8050", proplab: "8830", research: "3001", apply: "8002", hub: "8000", capitalis: "3002" };
  var port = me && APP_PORT[me] ? APP_PORT[me] : location.port;
  // Sans data-app (Dash charge assets/ tout seul, sans attribut) : l'application se déduit du port, pour que
  // les règles html[data-ho-app="…"] de horacle.css (mise en page, responsive) s'appliquent quand même.
  if (!me) Object.keys(APP_PORT).forEach(function (k) { if (APP_PORT[k] === port) me = k; });
  var inOrch = port === "8700" || me === "orchestrator";
  function current() {
    if (inOrch) {
      var seg = location.hash.slice(1).split("/");
      return (seg[1] && ALIAS[seg[1]]) || ALIAS[seg[0]] || "overview";
    }
    var hit = null;
    ITEMS.forEach(function (i) {
      if ((i.ports || []).indexOf(port) >= 0) hit = i.id;
      (i.children || []).forEach(function (c) { if ((c.ports || []).indexOf(port) >= 0) hit = c.id; });
    });
    return hit || "";
  }
  function href(i) {
    if (i.url) return i.url;
    return inOrch ? "#" + (i.hash || "overview") : ORCH + (i.hash ? "#" + i.hash : "");
  }
  function build() {
    if (!document.body || document.querySelector(".ho-eco")) return;
    var bar = document.createElement("div");
    bar.className = "ho-eco";
    bar.setAttribute("role", "navigation");
    bar.setAttribute("aria-label", "Écosystème Horacle");
    var html = '<a class="ho-mark" href="' + (inOrch ? "#overview" : ORCH) + '" title="Horacle Orchestrator"><i></i>HORACLE</a><span class="ho-eco-sep"></span><nav class="ho-eco-nav">';
    ITEMS.forEach(function (i) {
      if (i.children && i.children.length) {
        html += '<div class="ho-dd" data-ho-group="' + i.id + '">' +
          '<button type="button" class="ho-dd-btn" data-ho-item="' + i.id + '" aria-expanded="false">' +
          '<span>' + i.label + '</span><span class="ho-dd-chev">▾</span></button></div>';
      } else {
        html += '<a href="' + href(i) + '" data-ho-item="' + i.id + '">' + i.label + "</a>";
      }
    });
    html += '</nav><span class="ho-eco-right" data-ho-slot></span>';
    bar.innerHTML = html;
    document.body.insertBefore(bar, document.body.firstChild);

    // Menus déroulants flottants (évite tout rognage par overflow-x: auto de .ho-eco)
    var menus = {};
    var closeAll = function () {
      bar.querySelectorAll(".ho-dd.open").forEach(function (d) {
        d.classList.remove("open");
        var b = d.querySelector(".ho-dd-btn");
        if (b) b.setAttribute("aria-expanded", "false");
      });
      Object.keys(menus).forEach(function (k) { menus[k].classList.remove("open"); });
    };
    var openGroup = function (id) {
      var wrap = bar.querySelector('.ho-dd[data-ho-group="' + id + '"]');
      var m = menus[id];
      if (!wrap || !m) return;
      var wasOpen = m.classList.contains("open");
      closeAll();
      if (wasOpen) return;
      var rect = wrap.getBoundingClientRect();
      m.style.top = Math.round(rect.bottom) + "px";
      m.style.left = Math.round(Math.min(rect.left, window.innerWidth - 200)) + "px";
      m.classList.add("open");
      wrap.classList.add("open");
      var b = wrap.querySelector(".ho-dd-btn");
      if (b) b.setAttribute("aria-expanded", "true");
    };
    ITEMS.forEach(function (i) {
      if (!i.children || !i.children.length) return;
      var menu = document.createElement("div");
      menu.className = "ho-dd-menu";
      menu.setAttribute("data-ho-menu", i.id);
      menu.innerHTML = i.children.map(function (c) {
        return '<a href="' + href(c) + '" data-ho-sub="' + c.id + '"><span>' + c.label + '</span>' +
          (c.sub ? '<span class="ho-dd-sub">' + c.sub + "</span>" : "") + "</a>";
      }).join("");
      document.body.appendChild(menu);
      menus[i.id] = menu;
      var wrap = bar.querySelector('.ho-dd[data-ho-group="' + i.id + '"]');
      var timer = null;
      var enter = function () {
        if (timer) { clearTimeout(timer); timer = null; }
        if (!menu.classList.contains("open")) openGroup(i.id);
      };
      var leave = function () {
        timer = setTimeout(function () {
          if (!menu.matches(":hover") && !wrap.matches(":hover")) closeAll();
        }, 120);
      };
      wrap.addEventListener("mouseenter", enter);
      wrap.addEventListener("mouseleave", leave);
      menu.addEventListener("mouseenter", enter);
      menu.addEventListener("mouseleave", leave);
      wrap.querySelector(".ho-dd-btn").addEventListener("click", function (ev) {
        ev.stopPropagation();
        openGroup(i.id);
      });
      menu.addEventListener("click", function () { closeAll(); });
    });
    document.addEventListener("click", function (ev) {
      if (!bar.contains(ev.target) && !ev.target.closest(".ho-dd-menu")) closeAll();
    });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") closeAll(); });
    window.addEventListener("scroll", closeAll, { passive: true });

    var mark = function () {
      var cur = current();
      var groupMap = {};
      ITEMS.forEach(function (i) {
        (i.children || []).forEach(function (c) { groupMap[c.id] = i.id; });
      });
      var activeGroup = groupMap[cur] || cur;
      bar.querySelectorAll("[data-ho-item]").forEach(function (a) {
        var id = a.getAttribute("data-ho-item");
        var on = id === cur || id === activeGroup;
        a.classList.toggle("on", on);
        if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
      });
      Object.keys(menus).forEach(function (k) {
        menus[k].querySelectorAll("[data-ho-sub]").forEach(function (a) {
          a.classList.toggle("on", a.getAttribute("data-ho-sub") === cur);
        });
      });
    };
    mark();
    window.addEventListener("hashchange", mark);
    document.documentElement.classList.add("ho-has-eco");
    if (me) document.documentElement.dataset.hoApp = me;
    function syncHeaderHeight() {
      var hdr = document.querySelector("body > .ho-header, .page > .ho-header, .page > .header");
      if (!hdr) return false;
      var update = function () {
        var h = hdr.getBoundingClientRect().height;
        document.documentElement.style.setProperty("--ho-header-h", h.toFixed(2) + "px");
      };
      update();
      if (window.ResizeObserver && !hdr.__hoObserved) {
        hdr.__hoObserved = true;
        new ResizeObserver(update).observe(hdr);
      }
      return true;
    }
    if (!syncHeaderHeight() && !document.querySelector(".site-header, header.sticky") && window.MutationObserver) {
      var mo = new MutationObserver(function () {
        if (syncHeaderHeight()) mo.disconnect();
      });
      mo.observe(document.body, { childList: true, subtree: true });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", build);
  else build();
  }
})();
