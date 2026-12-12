"""Serveur MCP stdio de l'orchestrateur : un client mince de l'API locale (http://127.0.0.1:8700).

Déclaré dans `.mcp.json` (serveur `horacle-orchestrator`). L'orchestrateur doit tourner (`./start.sh`).
Les actions (start/stop/restart, refresh, ingestion) sont les mêmes que les boutons de l'UI et sont journalisées.
"""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from . import httpclient as httpx

BASE = os.environ.get("HO_URL", "http://127.0.0.1:8700")
mcp = FastMCP("horacle-orchestrator", instructions=(
    "UMAMI, cockpit de l'écosystème Horacle. Avant toute analyse macro ou thèse de trading : lire analysis_doctrine() en "
    "entier (docs/macroanalysis.md, méthode en vigueur), puis analysis_memory. Une thèse a un déclencheur de la liste "
    "fermée, un taux de base, un écart avec le prix, une entrée, une cible, une invalidation et un horizon ; sans taux "
    "de base, c'est une analyse. Ni veto, ni note sur 100. Seules bloquent les limites de risque "
    "(analysis_doctrine(part=\"generale\"), §5). Aucun chiffre sans source et date. Léo décide."))


def _get(path: str, **params):
    r = httpx.get(f"{BASE}{path}", params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def _post(path: str):
    r = httpx.post(f"{BASE}{path}", timeout=60)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def ecosystem_status() -> dict:
    """État de chaque service de l'écosystème Horacle (Thanos, PropFirm Research Lab, Hub, Research Platform, Horacle OS, Apply Tracker):
    up / idle / degraded / down, port, PID, latence, disponibilité 24 h."""
    d = _get("/api/ecosystem")
    out = {"counts": d["counts"], "services": []}
    for p in d["projects"]:
        for s in p["services"]:
            st = s.get("status") or {}
            h = s.get("history") or {}
            out["services"].append({"project": p["name"], "id": s["id"], "name": s["name"], "port": s["port"],
                                    "state": st.get("state"), "detail": st.get("detail"), "pid": st.get("pid"),
                                    "uptime_24h": h.get("uptime"), "open": s["open"]})
    return out


@mcp.tool()
def service_action(service_id: str, action: str) -> dict:
    """Démarre, arrête ou redémarre un service déclaré dans services.toml.
    action ∈ {start, stop, restart}. service_id : voir ecosystem_status (ex. thanos-ui, hub-api, proplab-banc)."""
    return _post(f"/api/services/{service_id}/{action}")


@mcp.tool()
def hub_refresh_model(model_id: str) -> dict:
    """Relance le calcul d'un modèle du Horacle Hub (tâche de fond côté Hub). model_id : voir hub_models."""
    return _post(f"/api/hub/refresh/{model_id}")


@mcp.tool()
def hub_models() -> dict:
    """Modèles du Horacle Hub (les 31) avec statut de cache (ready / computing / idle / error) et âge."""
    return _get("/api/hub/models")


@mcp.tool()
def hub_desk() -> dict:
    """Les blocs du Hub lus par le desk : Tendance (régime de risque, actifs au plus fort |score| −100..+100 et leurs
    quatre piliers), Zones monétaires (rang, biais, rendement attendu), Daily Macro. Chiffres du Hub tels quels."""
    return _get("/api/hub")


@mcp.tool()
def research_ingest() -> dict:
    """Déclenche une passe d'ingestion de la Research Platform (sans effet si une passe tourne déjà)."""
    return _post("/api/research/ingest")


@mcp.tool()
def daily_digest(day: str | None = None, refresh: bool = False) -> dict:
    """Macro Digest quotidien : 3 zones et 3 paires au plus fort biais (Hub), daily & thèses macro,
    publications clés Research Platform, agenda économique à fort impact. day = AAAA-MM-JJ (défaut : aujourd'hui) ;
    refresh = reconstruire."""
    params = {"refresh": "1"} if refresh else {}
    if day:
        params["day"] = day
    return _get("/api/digest", **params)


@mcp.tool()
def project_snapshot(project: str) -> dict:
    """Vue détaillée d'un projet. project ∈ {thanos, proplab, hub, research, os, apply, track, capitalis}.

    track = Track Record : comptes live (solde, équité, P&L du jour, TWR, creux, distance aux règles prop firm),
    agrégat par stratégie. Chiffres lus tels quels depuis le Track Record (:8840).
    capitalis = Capitalis : portefeuilles, mandats, plans d'exécution, recherche qualitative et entreprises scorées."""
    if project not in {"thanos", "proplab", "hub", "research", "os", "apply", "track", "capitalis"}:
        return {"ok": False, "error": "projet inconnu"}
    return _get(f"/api/{project}")


@mcp.tool()
def capitalis_overview(refresh: bool = False) -> dict:
    """Vue investissement Capitalis : portefeuilles (tracker et optimisés), mandats, plans d'exécution,
    rapports qualitatifs, top entreprises scorées et rapports PDF récents."""
    return _get("/api/capitalis", **({"refresh": "1"} if refresh else {}))


@mcp.tool()
def portfolio_status() -> dict:
    """Portefeuille d'investissement : dernier plan mensuel du socle Capitalis (quadrant, rôles, cibles en euros par
    compte et par ligne) face au détenu enregistré ; écart et avancement par poche ; dernière veille hebdomadaire."""
    return _get("/api/portfolio")


@mcp.tool()
def portfolio_holdings_save(account: str, positions: list[dict], source: str = "relevé IBKR", replace: bool = True,
                            asof: str = "") -> dict:
    """Enregistre le détenu d'un compte (IBKR_20k, IBKR_10k, IBKR_risk…). À appeler après lecture du connecteur
    IBKR (get_account_positions) : positions = [{symbol, market_value_eur, qty, avg_price, currency}] ; ou saisie
    déclarée : [{symbol, invested_eur}] avec source="déclaré". replace=True efface d'abord les lignes du compte."""
    r = httpx.post(f"{BASE}/api/portfolio/holdings", timeout=30, json={"account": account, "positions": positions,
                   "source": source, "replace": replace, **({"asof": asof} if asof else {})})
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def live_feed(limit: int = 60, alerts_only: bool = False) -> dict:
    """Fil d'annonces temps réel : squawk FinancialJuice et Walter Bloomberg (relu toutes les 20 s) et flux RSS du
    Hub, du plus récent au plus ancien ; `alert` et `tags` selon la règle de mots-clés, `data` pour un chiffre publié."""
    d = _get("/api/live/feed", limit=400 if alerts_only else limit)
    if alerts_only and isinstance(d.get("items"), list):
        d["items"] = [x for x in d["items"] if x.get("alert")][:limit]
    return d


@mcp.tool()
def economic_calendar(days_back: int = 1, days_ahead: int = 7, min_importance: int = 0) -> dict:
    """Calendrier économique temps réel (TradingView) : publié, consensus, précédent, écart ; importance -1 à 1."""
    d = _get("/api/live/calendar", days_back=days_back, days_ahead=days_ahead)
    if isinstance(d.get("events"), list):
        d["events"] = [e for e in d["events"] if (e.get("importance") if e.get("importance") is not None else -1) >= min_importance]
    return d


@mcp.tool()
def investment_picks(week: str = "", domain: str = "", status: str = "") -> dict:
    """Liste les propositions hebdomadaires d'entreprises (Photonique, Quantique, IA, Serveurs, Énergie...)
    et la liste officielle des domaines suivis."""
    params = {k: v for k, v in (("week", week), ("domain", domain), ("status", status)) if v}
    return _get("/api/capitalis/picks", **params)


@mcp.tool()
def investment_pick_save(pick: dict) -> dict:
    """Enregistre 1 ou plusieurs propositions hebdomadaires d'entreprises (onglet Investissement).
    Champs par proposition : ticker, company, domain, thesis (requis), country, conviction, horizon,
    macro_context, financials ({price, market_cap, revenue_growth, gross_margin, fcf, pe, ev_ebitda, net_debt, as_of}),
    catalysts, risks, sources ([{title, url, date}]), week (AAAA-Www), agent. Accepte aussi {"picks": [...]}."""
    r = httpx.post(f"{BASE}/api/capitalis/picks", json=pick, timeout=30)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def backups_status(run_now: bool = False) -> dict:
    """Sauvegardes quotidiennes des bases de l'écosystème : dernière copie réussie par base, jours gardés.
    run_now=True lance une sauvegarde immédiate (lecture seule des sources)."""
    if run_now:
        _post("/api/backups/run")
    b = _get("/api/backups")
    return {"ok": b["ok"], "dir": b["dir"], "keep_days": b["keep_days"], "total_bytes": b["total_bytes"],
            "databases": b["databases"]}


@mcp.tool()
def code_status(project: str = "") -> dict:
    """Où travailler : pour chaque projet (ou un seul), branche servie attendue, branche actuelle, fichiers non
    committés, écarts (mauvaise branche, base suivie par git, serveur à relancer) et services avec leurs ports.
    À lire avant de modifier le code d'un projet de l'écosystème."""
    d = _get("/api/drift")
    eco = {p["id"]: p for p in _get("/api/ecosystem")["projects"]}
    out = {}
    for pid, p in d["projects"].items():
        if project and pid != project:
            continue
        out[pid] = {"path": p["path"], "expected_branch": p["expected"], "branch": p.get("branch"), "flow": p["flow"],
                    "dirty": p.get("dirty"), "issues": p["issues"], "unmerged": p.get("unmerged", []),
                    "services": [{"id": s["id"], "port": s["port"], "control": s["control"],
                                  "issues": (d["services"].get(s["id"]) or {}).get("issues", [])}
                                 for s in eco.get(pid, {}).get("services", [])]}
    return {"projects": out, "handbook": f"{BASE}/api/handbook"}


@mcp.tool()
def log_change(project: str, text: str, agent: str = "claude", branch: str = "") -> dict:
    """Note une modification dans le journal de l'écosystème (ECOSYSTEM.md, vue Code de l'orchestrateur).
    project ∈ {thanos, proplab, hub, research, os, apply, track, capitalis, orchestrator}. À appeler après chaque modification qui
    compte pour les autres agents : nouvelle route, port, migration, changement de branche, décision."""
    r = httpx.post(f"{BASE}/api/changes/note", json={"project": project, "text": text, "agent": agent,
                                                     "branch": branch}, timeout=30)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def freshness_status(refresh: bool = False) -> dict:
    """Garde de fraîcheur de l'écosystème (Hub /api/status + Research) : sources périmées ou en échec (`stale`),
    dégradées (`warnings`), celles qui bloquent le desk (`critical`), avec pour chacune âge, seuil, détail et `fix`
    (où corriger). À lire avant toute analyse : une analyse sur donnée périmée le dit, un trade est bloqué."""
    return _get("/api/freshness", refresh=refresh)


@mcp.tool()
def analysis_doctrine(part: str = "methode") -> str:
    """À LIRE EN ENTIER AVANT TOUTE ANALYSE MACRO OU THÈSE. part = methode (défaut) : docs/macroanalysis.md, en vigueur
    (déclencheurs, taux de base, fiche, niveaux, suivi, clôture, cadence). part = generale : docs/DOCTRINE_GENERALE.md,
    dont les limites de risque (§5), les seules qui bloquent."""
    if part not in ("methode", "generale"):
        return "part : methode ou generale"
    r = httpx.get(f"{BASE}/api/desk/{'doctrine' if part == 'generale' else 'method'}", timeout=30)
    r.raise_for_status()
    return r.text


@mcp.tool()
def analysis_hub_context(symbol: str = "", query: str = "") -> dict:
    """Composants du Hub à joindre à une analyse : Tendance de l'actif (score −100..+100, piliers, séries du cours et
    du score), COT lié (position nette en % du brut, percentile, série), publications de ses devises, articles proches
    (embeddings Research Platform) et idées tirées de ces chiffres. Pour qu'une analyse les affiche, ajouter au JSON
    d'analysis_save : hub: [{type: chart | trend | cot | calendar | news, symbol, q, note}]."""
    return _get("/api/hub/context", **{k: v for k, v in (("symbol", symbol), ("q", query)) if v})


@mcp.tool()
def analysis_memory(instrument: str = "", days: int = 30, subject: str = "") -> dict:
    """Mémoire des analyses, à lire AVANT d'analyser un instrument : dernières analyses (décision,
    tableau POUR / CONTRE, phrase falsifiable, mouvement du cours depuis), dernière analyse complète, voisins de devise
    sur 7 jours, dernier daily, points de suivi ouverts et arrivés à échéance (à revoir en section 0, puis fermer
    par `resolve` dans analysis_save). Sans instrument : dernier daily et tous les points ouverts. Toujours : les
    thèses macro ouvertes. Avec subject (ex. BCE-HAUSSE-MARS-2027) : la fiche, le journal et les points « ce qui
    changerait l'avis » de cette thèse macro, à lire avant de la revoir."""
    params = {k: v for k, v in (("instrument", instrument), ("subject", subject)) if v}
    return _get("/api/analyses/memory", **params, days=days)


@mcp.tool()
def macro_theses(subject: str = "", status: str = "ouverte") -> dict:
    """Thèses macro sans ticker : sans subject, le registre (status ouverte | close | écartée | all) ;
    avec subject, la thèse entière (fiche, registre des preuves, journal, points de suivi, analyses par ticker
    qui l'expriment)."""
    if subject:
        return _get(f"/api/theses_macro/{subject}")
    return _get("/api/theses_macro", status=status)


@mcp.tool()
def theses_board(days: int = 30) -> dict:
    """Vue unique des thèses : une ligne par ticker, classée. Étape (prendre, attendre, à analyser,
    à revoir, écartée), trois lectures (thèse macro, Tendance du Hub, foule retail), accords, analyse et thèse du
    Hub liées. Les lignes « à analyser » les mieux classées sont les prochaines thèses par ticker à écrire."""
    return _get("/api/theses/board", days=days)


@mcp.tool()
def analysis_list(instrument: str = "", kind: str = "", days: int = 60) -> dict:
    """Analyses enregistrées (plus récentes d'abord), avec le mouvement signé du cours depuis chacune."""
    params = {k: v for k, v in (("instrument", instrument), ("kind", kind)) if v}
    return _get("/api/analyses", **params, days=days)


@mcp.tool()
def analysis_save(analysis: dict) -> dict:
    """Enregistre une analyse (méthode : analysis_doctrine, à lire avant), y compris « pas de thèse ». Champs :
    kind (daily | weekly | these | revue | these_macro), instrument (USDCAD, XAUUSD, NAS100 ; facultatif pour un
    daily ou un weekly ; interdit pour une thèse macro),
    subject (thèse macro, ex. BCE-HAUSSE-MARS-2027 : obligatoire pour these_macro ; sur une these ou revue, relie
    l'analyse par ticker à la thèse macro qu'elle exprime),
    direction (long | short), decision (PRENDRE | ATTENDRE | NE_PAS_PRENDRE | PAS_DE_THESE),
    verdict (phrase falsifiable), summary (3 phrases), regime,
    body_md (analyse complète en markdown), pros_cons ([{reason, side: POUR|CONTRE, weight: 1|2|3,
    priced: non|partiel|oui, category, horizon, ref}]), sources ([{n, title, url, date, origin}]),
    watch ([{text, due: AAAA-MM-JJ, kind: falsification|catalyseur|confirmation|autre}]),
    resolve ([{id, status: confirmé|infirmé|en attente|caduc, resolution}]) pour les points revus en section 0,
    model, agent, thesis_id,
    horizon_date (AAAA-MM-JJ), levels ({entry, entry_low, entry_high, stop, tp1, tp2, basis} pour PRENDRE ou
    ATTENDRE : le desk en fait une thèse).
    Thèse macro (kind these_macro) : decision OUVERTE | CLOSE | PAS_DE_THESE, summary (entrée du
    journal), verdict (mémo en une phrase), horizon_date, pros_cons (preuves ajoutées, avec date du fait ; le
    registre s'accumule), watch (ce qui changerait l'avis), macro ({question, domain, form: résolution |
    convergence | maintien, expected, zones, trigger (déclencheur de la liste fermée, mesure et date), priced (ce que
    le prix suppose, chiffré, puis en quoi nous différons), base_rate: {p, n, p0, lo, hi, method} (parts de 0 à 1),
    measure: {name, source, unit, entry = prix de publication, target, stop = invalidation en clôture, now, asof},
    invalidation,
    risk: faible | moyen | élevé, confidence + confidence_basis, expressions: [{instrument, direction, note}],
    outcome: gagnée | perdue | non concluante, closure}). Une revue n'envoie que ce qui change (summary, measure.now,
    preuves nouvelles, resolve). L'orchestrateur ajoute le cours du Hub, le score de Tendance, le lien avec
    l'analyse précédente, et renvoie des avertissements si la fiche est incomplète : les corriger ou dire pourquoi."""
    r = httpx.post(f"{BASE}/api/analyses", json=analysis, timeout=60)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def macro_note(kind: str = "daily", id: int = 0) -> dict:
    """Daily ou weekly macro (kind = daily | weekly) : la note (par défaut la plus récente), retard en
    jours, historique, et la position du jour (dernière analyse de chaque instrument sur 14 jours, points de suivi
    ouverts et échus) que la note doit faire résonner."""
    return _get(f"/api/macro/{kind}", **({"id": id} if id else {}))


@mcp.tool()
def edge_status(part: str = "decay") -> dict:
    """Moteur Edge (docs/MOTEUR_EDGE.md). part = decay : usure de l'alpha de chaque jambe et panier du PropFirm Lab
    et de chaque stratégie Thanos (statut intact / érosion / épuisé / sans avantage, IS contre OOS, 12 mois, pente,
    rupture CUSUM) ; part = oos : fenêtre OOS vierge ouverte le 2026-12-07, résultats hebdomadaires MT5 en R par
    jambe et par panier, prochaine passe."""
    return _get("/api/edge/oos" if part == "oos" else "/api/edge")


@mcp.tool()
def equity_notes(note_id: str = "") -> dict:
    """Notes de recherche actions d'Horacle Capital (docs/DOCTRINE_INVESTISSEMENT.md). Sans argument : liste des notes
    publiées (ticker, avis, cours de référence, valeur centrale, zone d'entrée, risque conseillé). Avec note_id
    (ex. NVDA, BE) : la note structurée (encadré, panel de pairs, grille BPA × P/E, DCF inversé, fourchettes,
    taille, tableau de suivi) et ses séries (cours, états financiers, régimes de taux, Monte-Carlo par modèle).
    Le PDF est servi par GET /api/equity/{note_id}/pdf. La doctrine elle-même : GET /api/equity/doctrine."""
    return _get(f"/api/equity/{note_id}" if note_id else "/api/equity")


@mcp.tool()
def articles_catalog(hours: int = 24, min_score: float = 0, types: str = "", zone: str = "",
                     collapse: bool = False, csv: bool = False) -> dict:
    """Catalogue des articles de Research Platform sur `hours` heures (24 pour un daily, 168 pour un weekly) :
    rang, ref, score Qwen (0-100, aide au tri, pas un jugement), type (data, cb, policy, flows, supply, geo,
    opinion, market, research, company, other), thèmes, zones, actifs, accès au texte (full, abstract, gated,
    unread), doublons (grp, dup_n), titre, url. Lire ensuite le texte intégral : Research `/mcp/paper_fulltext`.
    csv=True renvoie le CSV brut (champ csv)."""
    params = {"hours": hours, "collapse": str(collapse).lower(), "format": "csv" if csv else "json"}
    params.update({k: v for k, v in (("min_score", min_score), ("types", types), ("zone", zone)) if v})
    if csv:
        r = httpx.get(f"{BASE}/api/research/articles", params=params, timeout=90)
        return {"ok": r.status_code < 400, "csv": r.text} if r.status_code < 400 else {"ok": False, "error": r.text[:300]}
    return _get("/api/research/articles", **params)


@mcp.tool()
def vps_status() -> dict:
    """État du pont SSH VPS Nord, profils de tâches déléguées, tunnels et derniers jobs MT5."""
    return _get("/api/vps")


@mcp.tool()
def vps_prepare_backtest(
    expert: str,
    symbol: str,
    timeframe: str = "H1",
    from_date: str = "2024-01-01",
    to_date: str = "2025-12-31",
    model: int = 4,
    deposit: float = 100000.0,
    currency: str = "USD",
    optimization: int = 0,
    strategy_id: str = "",
    inputs: dict | None = None,
    dry_run: bool = True,
) -> dict:
    """Prépare (dry_run=True par défaut) ou lance un backtest MetaTrader 5 sur le VPS Nord via le pont SSH."""
    payload = {
        "kind": "mt5_optimization" if optimization > 0 else "mt5_backtest",
        "dry_run": dry_run,
        "strategy_id": strategy_id,
        "params": {
            "expert": expert,
            "symbol": symbol,
            "timeframe": timeframe,
            "from_date": from_date,
            "to_date": to_date,
            "model": model,
            "deposit": deposit,
            "currency": currency,
            "optimization": optimization,
            "strategy_id": strategy_id,
            "inputs": inputs or {},
        },
    }
    r = httpx.post(f"{BASE}/api/vps/jobs", json=payload, timeout=30)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def vps_jobs(kind: str = "", status: str = "", limit: int = 20) -> dict:
    """Liste les jobs VPS (backtests MT5, optimisations, compilations, batches Python, imports locaux)."""
    params = {k: v for k, v in (("kind", kind), ("status", status), ("limit", limit)) if v}
    return _get("/api/vps/jobs", **params)


@mcp.tool()
def vps_job_detail(job_uid: str) -> dict:
    """Détail d'un job VPS : résumé normalisé JSON, aperçu trades.csv, artefacts et logs."""
    return _get(f"/api/vps/jobs/{job_uid}")


@mcp.tool()
def vps_import_result(
    filename: str,
    content: str,
    fmt: str = "auto",
    title: str = "",
    strategy_id: str = "",
    symbol: str = "",
    timeframe: str = "",
) -> dict:
    """Importe un résultat local (JSON, CSV ou rapport XML/HTML MT5) dans l'Orchestrator pour inspection."""
    payload = {
        "filename": filename,
        "content": content,
        "fmt": fmt,
        "title": title,
        "strategy_id": strategy_id,
        "symbol": symbol,
        "timeframe": timeframe,
    }
    r = httpx.post(f"{BASE}/api/vps/jobs/import", json=payload, timeout=60)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def vps_browse(path: str = "") -> dict:
    """Explore un dossier du VPS via SSH (défaut : remote_work_dir)."""
    return _get("/api/vps/fs", **({"path": path} if path else {}))


@mcp.tool()
def vps_upload_file(local_path: str, remote_dir: str = "") -> dict:
    """Envoie un fichier local du Mac vers un dossier du VPS via SCP/SSH."""
    r = httpx.post(f"{BASE}/api/vps/fs/upload", json={"local_path": local_path, "remote_dir": remote_dir}, timeout=120)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def vps_bootstrap() -> dict:
    """Initialise l'arborescence Horacle sur le VPS (jobs, staging, scripts) et détecte les chemins MT5."""
    return _post("/api/vps/bootstrap")


@mcp.tool()
def activity_summary(period: str = "today", day: str = "", refresh: bool = False) -> dict:
    """Temps alloué par projet (Mac, Temps d'écran iPhone/Mac, hors-Mac) croisé avec GitHub et livrables.
    period ∈ {today, 7d, 30d}. day optionnel (AAAA-MM-JJ)."""
    params = {"period": period}
    if day:
        params["day"] = day
    if refresh:
        params["refresh"] = "1"
    return _get("/api/activity", **params)


@mcp.tool()
def activity_github(days: int = 30, refresh: bool = False) -> dict:
    """Avancement Git & GitHub (commits, lignes, PRs, streak) sur les dépôts OptiWealthSolutions."""
    params = {"days": days}
    if refresh:
        params["refresh"] = "1"
    return _get("/api/activity/github", **params)


@mcp.tool()
def activity_resolve_gap(gap_id: int, project: str, kind: str = "VALUE", note: str = "") -> dict:
    """Qualifie une absence détectée (retour d'inactivité Mac) vers un projet (edhec, trading, perso, waste, neutral)."""
    r = httpx.post(
        f"{BASE}/api/activity/gaps/{int(gap_id)}/resolve",
        json={"project": project, "kind": kind, "note": note, "status": "resolved"},
        timeout=30,
    )
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def activity_add_rule(
    match_type: str,
    pattern: str,
    project: str,
    bundle_id: str = "",
    kind: str = "VALUE",
) -> dict:
    """Ajoute une règle de classement d'app/fenêtre vers un projet (match_type ∈ {title_contains, bundle_id, bundle_title, app_name})."""
    r = httpx.post(
        f"{BASE}/api/activity/rules",
        json={
            "match_type": match_type,
            "bundle_id": bundle_id,
            "pattern": pattern,
            "project": project,
            "kind": kind,
            "reclassify": True,
        },
        timeout=30,
    )
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()




@mcp.tool()
def today_actions() -> dict:
    """Aujourd'hui : publications du calendrier qui touchent une devise exposée (VPS, desk, thèses actives), plan
    Capitalis (tranche, reste à placer, plan périmé), points de suivi échus, tâches Perso en retard ou du jour,
    cartes à réviser,
    données périmées, alertes non traitées."""
    return _get("/api/today")


def _send(path: str, body: dict) -> dict:
    r = httpx.post(f"{BASE}{path}", json=body, timeout=30)
    if r.status_code >= 400:
        return {"ok": False, "status": r.status_code, "detail": r.json().get("detail") if r.content else ""}
    return r.json()


@mcp.tool()
def perso_tasks() -> dict:
    """Tâches Perso (matrice d'Eisenhower) : ouvertes par quadrant Q1 urgent et important, Q2 important, Q3 urgent,
    Q4 ni l'un ni l'autre ; boîte de capture à trier ; tâches finies sur 7 jours ; compteurs (retard, du jour)."""
    return _get("/api/perso/tasks")


@mcp.tool()
def perso_task_save(task: dict) -> dict:
    """Crée une tâche Perso, ou la modifie si task.id est donné. Champs : title (requis), notes, quadrant (Q1..Q4) ou
    important / urgent (booléens), context (GENERAL, TRADING, EDHEC, HORACLE…), due_date (AAAA-MM-JJ),
    estimated_min, goal_id (objectif lié, voir perso_goals)."""
    return _send("/api/perso/tasks", task)


@mcp.tool()
def perso_task_status(task_id: int, status: str) -> dict:
    """Change l'état d'une tâche Perso : status ∈ {TODO, IN_PROGRESS, DONE, ARCHIVED}."""
    return _send(f"/api/perso/tasks/{task_id}/status", {"status": status})


@mcp.tool()
def perso_capture(body: str, context: str = "GENERAL") -> dict:
    """Dépose une idée brute dans la boîte de capture Perso ; elle sera triée (tâche, réglée, écartée) depuis l'UI."""
    return _send("/api/perso/captures", {"body": body, "context": context})


@mcp.tool()
def perso_goals() -> dict:
    """Objectifs Perso (horizon 1W..3Y, mesure NUMERIC / LEVEL / MILESTONE) avec avancement, retard sur le délai
    (pace < 0 = en retard), relevés, tâches liées ; habitudes avec coches des 28 derniers jours et score de la semaine."""
    return _get("/api/perso/goals")


@mcp.tool()
def perso_goal_checkin(goal_id: int, value: float, day: str = "", note: str = "") -> dict:
    """Relève la valeur d'un objectif Perso (day AAAA-MM-JJ, aujourd'hui par défaut) ; met à jour sa valeur courante."""
    return _send(f"/api/perso/goals/{goal_id}/checkin", {"value": value, "day": day or None, "note": note})


@mcp.tool()
def learn_topics() -> dict:
    """Hub d'apprentissage (Learning › Apprendre) : sujets avec statut (IDEE, EN_COURS, ACQUIS, PAUSE), avancement du
    plan, cartes et cartes dues, questions ouvertes ; nombre de cartes à réviser aujourd'hui."""
    return _get("/api/learn")


@mcp.tool()
def learn_topic(topic_id: int) -> dict:
    """Un sujet d'apprentissage en entier : pourquoi, plan (étapes), ressources, questions, notes, cartes."""
    return _get(f"/api/learn/topics/{topic_id}")


@mcp.tool()
def learn_topic_save(topic: dict) -> dict:
    """Crée un sujet à partir d'une idée, ou modifie les champs fournis si topic.id est donné. Champs : title (requis à
    la création), domain, why (pourquoi l'apprendre), status (IDEE | EN_COURS | ACQUIS | PAUSE), notes (markdown),
    steps (liste de titres ou de {title, detail}) : étapes ajoutées au plan, dans l'ordre. Pour bâtir un parcours :
    créer le sujet avec why et steps, puis learn_add pour les ressources et questions, learn_cards_add pour les cartes."""
    return _send("/api/learn/topics", topic)


@mcp.tool()
def learn_add(topic_id: int, kind: str, title: str, url: str = "", body: str = "") -> dict:
    """Ajoute à un sujet une ressource (kind=resource : title, url http(s) facultative, body = pourquoi la lire) ou une
    question ouverte (kind=question : title = la question, body = la réponse si elle est connue)."""
    return _send(f"/api/learn/topics/{topic_id}/items", {"kind": kind, "title": title, "url": url, "body": body})


@mcp.tool()
def learn_cards_add(topic_id: int, cards: list[dict]) -> dict:
    """Ajoute des cartes de révision espacée à un sujet : [{front, back}]. Une idée par carte, question précise au recto,
    réponse courte au verso. Elles sont dues dès aujourd'hui."""
    return _send(f"/api/learn/topics/{topic_id}/cards", {"cards": cards})


@mcp.tool()
def learn_review_due(topic_id: int = 0, limit: int = 20) -> dict:
    """Cartes dues aujourd'hui (toutes, ou d'un sujet) avec recto et verso, pour faire réviser en conversation."""
    return _get("/api/learn/review", topic_id=topic_id, limit=limit)


@mcp.tool()
def alerts_inbox(status: str = "open", limit: int = 50) -> dict:
    """Boîte d'alertes (squawk, presse, données à fort impact) : status ∈ {open, new, read, done, all}."""
    return _get("/api/alerts", status=status, limit=limit)


@mcp.tool()
def agenda_view(start: str = "", end: str = "", category: str = "") -> dict:
    """Agenda & révisions : occurrences sur la fenêtre [start..end] (AAAA-MM-JJ), séries récurrentes et compteurs."""
    return _get("/api/agenda", start=start, end=end, category=category)


@mcp.tool()
def agenda_event_save(event: dict) -> dict:
    """Crée ou modifie un événement Agenda (infos, heure, date, récurrence). Champs : title (requis à la création),
    start_date (AAAA-MM-JJ), end_date, start_time (HH:MM), end_time, all_day (bool), category (REVISION|EDHEC|QUANT|
    TRADING|PERSO), subject, location, notes, priority (HIGH|NORMAL|LOW), status (PLANNED|IN_PROGRESS|DONE|CANCELLED),
    recurrence_type (NONE|DAILY|WEEKDAYS|WEEKLY|BIWEEKLY|MONTHLY|SPACED|CUSTOM_DAYS), recurrence_interval,
    recurrence_days ("0,2,4"), recurrence_end, recurrence_count ; scope ("series"|"occurrence") + occurrence_date."""
    return _send("/api/agenda/events", event)


@mcp.tool()
def analysis_scorecard(days: int = 365) -> dict:
    """Bilan des analyses : chaque thèse face au cours à son terme (juste, faux, neutre, en cours), taux de réussite
    par instrument, horizon, décision et conviction ; points de suivi par statut ; issues des thèses macro."""
    return _get("/api/scorecard", days=days)


@mcp.tool()
def vps_sentinel() -> dict:
    """Veille Telegram sur les VPS (Honor, OVH) : qui répond au bot quand le Mac est fermé, battements reçus."""
    return _get("/api/vps/sentinel")

# ---------------------------------------------------------------- Macro Research : cartes causales, routine matinale

_OPS_DOC = """
    Opérations (aucune coordonnée à fournir, la carte se place seule) :
    {"op": "add_node", "label": "Taux 2 ans US", "kind": "variable"|"instrument"|"note", "state": "up"|"down"|"flat",
     "near": "<nœud voisin>", "id": "<optionnel>"} ; une source : {"op": "add_node", "url": "RP-xxxxxxxx" | "https://…" |
     "#macro/theses/EURUSD", "title": "…"} ;
    {"op": "add_edge", "from": "<id ou libellé exact>", "to": "…", "sign": "+"|"-", "mechanism": "le canal en mots",
     "proof": "valide"|"documente"|"hypothese", "refs": ["RP-…", "model:EF", "model:M3v4"], "horizon": "1-3 mois"}
     (sans "sign" : simple renvoi, par ex. d'une source vers la variable qu'elle documente) ;
    {"op": "update_node", "id": "…", "label"|"state"|"kind"|"text"|"title": …} ;
    {"op": "update_edge", "id": "…" ou "from"+"to", "sign"|"mechanism"|"proof"|"refs"|"horizon": …} ;
    {"op": "remove", "id": "<nœud ou flèche>"}.
    Maillon vivant (add_node ou update_node d'une variable / d'un instrument) : "bind" = fait du Hub lu en continu,
     {"type": "price", "symbol": "EURUSD", "h": "d1"|"w1"|"m1"|"m3"} | {"type": "trend", "symbol": "BRENT"} |
     {"type": "cot", "code": "CL", "field": "chg4"|"pct"} | {"type": "surprise", "ccy": "USD"} |
     {"type": "news", "zone": "EUR", "field": "rel"|"rpz"} | {"type": "release", "ccy": "USD", "q": "CPI"} ;
     confronté à "state" (up / down / flat) ou à "expect" {"op": ">"|"<"|">="|"<=", "value": 10}. "bind": null retire.
    {"op": "set_analysis", "question": "…", "expressions": [{"instrument": "WTIUSD", "direction": "short"}],
     "horizon_date": "AAAA-MM-JJ", "invalidation": "…", "invalidation_nodes": ["<id>"], "status": "brouillon"|"suivie",
     "base_rate": {"p": 0.63, "n": 81, "p0": 0.45, "lo": 0.52, "hi": 0.73, "method": "…"},
     "trigger": "déclencheur, mesure et date", "priced": "ce que le prix suppose, puis nous",
     "measure": {"name": "WTIUSD", "source": "Hub", "entry": 77.38, "target": 71.86, "stop": 84.74, "asof": "AAAA-MM-JJ"}}
     : la fiche (docs/macroanalysis.md §4 ; les niveaux jugent la thèse, ils ne passent pas d'ordre).
    Preuve : "valide" seulement pour EF v2.1/DV3 (biais FX 21 j) et M3 v4 (repricing des 2 ans) ; "documente" = un
    mécanisme écrit par une source T1 ou une recherche signée lue en texte intégral ; sinon "hypothese"."""


@mcp.tool()
def causal_map_list(q: str = "", thesis: str = "") -> dict:
    """Cartes causales de Macro Research › Recherche macro (les schémas « si X monte, alors… » de Léo) : titre,
    thèse liée, nombre de nœuds et de flèches causales. `q` filtre le texte, `thesis` l'instrument ou le sujet."""
    return _get("/api/maps", q=q, thesis=thesis)


@mcp.tool()
def causal_map_get(map_id: str) -> dict:
    """Une carte causale : `text` est sa lecture pour un LLM (variables et leur état, liens signés avec mécanisme,
    preuve et références, sources, notes, boucles de rétroaction) ; `map.doc` est le JSON Canvas complet (ids des
    nœuds et flèches, à réutiliser dans causal_map_edit). À lire avant de rédiger une thèse ou un daily."""
    return _get(f"/api/maps/{map_id}")


@mcp.tool(description=(
    "Crée une carte causale puis lui applique `ops`. `thesis` : instrument (EURUSD) ou sujet de thèse macro auquel "
    "la carte se rattache." + _OPS_DOC))
def causal_map_create(title: str, summary: str = "", thesis: str = "", ops: list[dict] | None = None,
                      author: str = "agent") -> dict:
    r = _send("/api/maps", {"title": title, "summary": summary, "thesis": thesis, "author": author,
                            "doc": {"nodes": [], "edges": []}})
    if not r.get("ok") or not ops:
        return r
    return _send(f"/api/maps/{r['map']['id']}/edit", {"ops": ops, "author": author, "note": "création"})


@mcp.tool(description=(
    "Modifie une carte causale par opérations, en une nouvelle version (Léo voit l'historique et peut revenir en "
    "arrière)." + _OPS_DOC))
def causal_map_edit(map_id: str, ops: list[dict], note: str = "", author: str = "agent") -> dict:
    return _send(f"/api/maps/{map_id}/edit", {"ops": ops, "note": note, "author": author})


@mcp.tool()
def causal_map_propagate(map_id: str, shocks: dict[str, str]) -> dict:
    """Scénario « si… alors… » : `shocks` = {nœud (id ou libellé): "up"|"down"}. Renvoie pour chaque nœud atteint sa
    direction (up, down, ou ambigu si des chemins de signes opposés s'affrontent), le nombre de chemins de chaque
    côté, la preuve la plus forte de chaque camp et les chemins eux-mêmes (maillon le plus faible = force du chemin).
    `instruments` isole les nœuds instruments. Un « ambigu » se lit et s'explique, il ne se tranche pas par un veto."""
    return _send(f"/api/maps/{map_id}/propagate", {"shocks": shocks})


@mcp.tool()
def analysis_context(map_id: str) -> str:
    """Une analyse (Macro Research › Analyse) rendue pour un LLM : fiche (question, expressions, échéance,
    invalidation, taux de base), maillons vivants L1… avec la valeur du Hub du moment et leur état (TENU, ROMPU,
    INCONNU), puis la carte causale et ses sources. Ne citer que ces lignes : aucun autre chiffre."""
    r = httpx.get(f"{BASE}/api/maps/{map_id}/context", timeout=90)
    return r.text if r.status_code < 400 else f"erreur {r.status_code} : {r.text[:300]}"


@mcp.tool()
def analysis_board() -> dict:
    """Toutes les analyses et leur verdict (tenue, à revoir, invalidée, en attente des faits), avec le compte des
    maillons tenus, rompus et inconnus. Point d'entrée avant de reprendre ou d'ouvrir une thèse."""
    return _get("/api/analysis/board")


@mcp.tool()
def analysis_facts() -> dict:
    """Faits du Hub qu'un maillon peut lire (types, sens de « up », symboles, contrats COT, zones) : à lire avant
    d'ajouter un `bind` dans causal_map_edit."""
    return _get("/api/analysis/facts")


@mcp.tool()
def analysis_to_thesis(map_id: str, domain: str, form: str = "maintien", expected: str = "", subject: str = "",
                       agent: str = "agent") -> dict:
    """Ouvre la thèse macro née d'une analyse : question, invalidation, expressions, échéance et registre POUR / CONTRE
    tirés de la fiche et des maillons vivants, avec déclencheur, pricé, taux de base et niveaux. `domain` parmi banques centrales, inflation, croissance, emploi, taux,
    change, matières premières, … ; `form` résolution (avec `expected`), convergence ou maintien. Lire les
    avertissements renvoyés (fiche incomplète)."""
    r = httpx.post(f"{BASE}/api/maps/{map_id}/thesis", json={"domain": domain, "form": form, "expected": expected or None,
                                                          "subject": subject or None, "agent": agent}, timeout=90)
    return r.json() if r.status_code < 400 else {"ok": False, "status": r.status_code, "detail": r.json().get("detail")}


def _post_json(path: str, body: dict, timeout: float = 60) -> dict:
    r = httpx.post(f"{BASE}{path}", json=body, timeout=timeout)
    return r.json() if r.status_code < 400 else {"ok": False, "status": r.status_code, "detail": r.json().get("detail")}


@mcp.tool()
def analysis_score(map_id: str) -> dict:
    """Indice de confiance (taux de base rétréci, déplacé par les maillons et les preuves retenues, plafonné si
    l'invalidation est rompue) et risque (volatilité, événements avant l'échéance, positionnement, fragilité), avec
    leur décomposition. Une mesure, pas une règle (docs/CONFIANCE_RISQUE.md)."""
    return _get(f"/api/maps/{map_id}/score")


@mcp.tool()
def analysis_evidence(map_id: str, search: bool = False, items: list[dict] | None = None, evidence_id: int = 0,
                      status: str = "", side: str = "", weight: int = 0, agent: str = "agent") -> dict:
    """Preuves d'une analyse, façon registre public de Hawkline : fait daté et sourcé, puis interprétation.
    Sans argument : la liste. `search` : lance la recherche (dépêches Research, briefs, banques centrales, lues par un
    LLM ; 1 à 3 min, relire ensuite). `items` : pièces déjà lues par l'agent, retenues d'emblée, chacune
    {side POUR|CONTRE, weight 1-3, kind news|publication|banque_centrale|brief|…, fact (avec date et chiffres de la
    source), interpretation, source_title, source_url, source_origin, ts}. `evidence_id` + status
    (proposée|retenue|écartée), side ou weight : modifie une pièce. Seules les pièces retenues entrent dans la thèse."""
    if search:
        return _post_json(f"/api/maps/{map_id}/evidence", {"search": True})
    if items:
        return _post_json(f"/api/maps/{map_id}/evidence", {"items": items, "agent": agent})
    if evidence_id:
        return _post_json(f"/api/maps/{map_id}/evidence", {"id": evidence_id, "status": status or None, "side": side or None,
                                                       "weight": weight or None})
    return _get(f"/api/maps/{map_id}/evidence")


@mcp.tool()
def memory_search(query: str, k: int = 6, kinds: str = "brief,cb,evidence", days: int = 0) -> dict:
    """Mémoire de l'analyse : passages des briefs du matin passés et des lectures de banques centrales les plus proches
    de la question (similarité ≥ 0,5). Ne relire que ce qui sort : une analyse ne relit pas tous les briefs."""
    return _get("/api/memory/search", q=query, k=k, kinds=kinds, days=days)


@mcp.tool()
def briefs_week(end: str = "") -> dict:
    """Les briefs des 7 jours finissant à `end` (AAAA-MM-JJ, défaut aujourd'hui), en texte avec leurs lignes sources :
    matière de la routine hebdomadaire (docs/ROUTINE_HEBDO.md), qui en tire analyses et thèses."""
    return _get("/api/memory/week", end=end)


@mcp.tool()
def cb_reads(zone: str = "", limit: int = 20) -> dict:
    """Lectures des banques centrales faites dès parution (communiqués, évaluations, déclarations de conférence,
    minutes) : décision, taux, ton et inflexion, points clés chiffrés, indications, risques, lecture de marché."""
    return _get("/api/cb/reads", zone=zone, limit=limit)


@mcp.tool()
def morning_brief(day: str = "") -> dict:
    """Routine matinale de Léo (Macro Research › Analyses) : ING Think FX Daily et trois meilleurs articles du jour,
    avec son avis (accord / nuance / désaccord + pourquoi), et les idées clés qu'il a tranchées. À lire AVANT tout
    daily ou weekly : l'analyse part de ses avis et dit explicitement où elle s'en écarte. `complete` faux = Léo n'a
    pas fini : le dire, ne pas écrire le daily à sa place."""
    return _get("/api/morning", day=day)


@mcp.tool()
def morning_idea_add(text: str, refs: list[str] | None = None, source: str = "agent") -> dict:
    """Propose à Léo une idée clé du jour à trancher (une phrase affirmative et falsifiable, références RP-… à
    l'appui). Il y répond accord / nuance / désaccord dans Macro Research › Analyses."""
    return _send("/api/morning/ideas", {"text": text, "refs": refs or [], "source": source})


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
