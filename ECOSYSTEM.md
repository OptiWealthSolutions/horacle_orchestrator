# Écosystème Horacle — mode d'emploi des agents

> Généré par Horacle Orchestrator (http://127.0.0.1:8700) le 2026-11-27 17:41. Ne pas éditer à la main.

## Règles communes (tous les agents : Claude, Gemini, Antigravity, Codex)

1. **Avant de coder** : lire la section du projet ci-dessous, puis `git branch --show-current`. Le dossier principal
   doit rester sur la **branche servie** : c'est le code que tournent les serveurs de l'orchestrateur.
2. **Petite modification** : sur la branche servie, puis commit. **Chantier** (plusieurs commits, essai, refonte) :
   `git worktree add ../<dépôt>-<sujet> -b feature/<sujet> <branche servie>`, travailler là, puis fusionner dans la
   branche servie. **Jamais `git checkout` / `git switch` vers une autre branche dans le dossier principal** : le
   2026-11-25, un `checkout main` a écrasé `research.db` (base suivie par git sur une branche, ignorée sur l'autre).
3. **Ports** : les ports listés ici appartiennent aux services de l'orchestrateur. Ne pas y lancer un second serveur ;
   pour tester une copie (worktree), prendre un port hors liste et l'arrêter ensuite.
4. **Après une modification du code serveur** (Python, Swift…) : relancer par l'orchestrateur, jamais par `kill` :
   `curl -s -X POST http://127.0.0.1:8700/api/services/<service>/restart` (ou outil MCP `service_action`). Le front statique
   n'a pas besoin de relance ; un front compilé (Vite) demande `npm run build`.
5. **Committer** avec le trailer `Co-Authored-By:` de l'agent (Claude, Gemini) : le journal ci-dessous attribue
   chaque commit à son agent. **Fin de journée / fin de chantier (conseillé)** : vérifier `git status`, lancer les
   tests, committer puis `git push` vers GitHub (avec accord utilisateur si besoin).
6. **Noter** chaque modification qui compte pour les autres (nouvelle route, port, migration, décision) :
   `curl -s -X POST http://127.0.0.1:8700/api/changes/note -H 'content-type: application/json' -d '{"project":"<id>","agent":"claude","branch":"<branche>","text":"…"}'`
   (ou outil MCP `log_change`).
7. **Bases SQLite** : jamais suivies par git ; jamais écrites depuis un autre projet. Sauvegarde quotidienne par
   l'orchestrateur (`data/backups/`).
8. **Charte Horacle UI** : `horacle.css` / `horacle.js` des projets sont des copies ; la source est
   `Horacle Orchestrator/design/horacle-ui/`.
9. Ce fichier est **généré** (toutes les 5 min et à chaque note) : ne pas l'éditer. Branche servie et règle de branches
   se changent dans `services.toml` (`[[project]] branch / flow`) de l'orchestrateur.

## Projets

| Projet | Dossier | Branche servie | Branche actuelle | État | Services (id · port) |
|---|---|---|---|---|---|
| Thanos (`thanos`) | `/Users/leolombardini/Projets/Thanos` | `develop` | `develop` | info | `thanos-ui` :8050 |
| PropFirm Research Lab (`proplab`) | `/Users/leolombardini/Projets/propfirm research hub` | `live-ftmo-horaclepf` | `live-ftmo-horaclepf` | info | `proplab-banc` :8830 |
| Horacle Hub (`hub`) | `/Users/leolombardini/Projets/Horacle Hub` | `new_window` | `new_window` | ok | `hub-api` :8000, `hub-tradingview`, `hub-m3v4` |
| Research Platform (`research`) | `/Users/leolombardini/Projets/Research Platform` | `main` | `main` | ok | `research-api` :8001, `research-web` :3001, `research-ingest` |
| Horacle OS (`os`) | `/Users/leolombardini/Projets/horacle_ecosystem` | `main` | `main` | à faire | `os-app` |
| Apply Tracker (`apply`) | `/Users/leolombardini/Documents/apply_tracker_H` | `main` | `main` | ok | `apply-api` :8002, `apply-web` :5173 |
| Track Record (`track`) | `/Users/leolombardini/Projets/Horacle Track Record` | `main` | `main` | ok | `track-api` :8840 |

### Thanos

- Dossier : `/Users/leolombardini/Projets/Thanos`
- Branche servie : **`develop`** · actuelle : `develop` · 44 fichier(s) non committé(s)
- Règle : feature/*, strategy/*, hypothesis/*, fix/*, engine/* partent de develop et y reviennent ; develop → main quand stable (CLAUDE.md §12)
- Service `thanos-ui` — Thanos UI · ui · :8050 · process (orchestrateur) · **code modifié après le lancement : à relancer pour servir la version actuelle**
- **info** : 34 fichier(s) de code non committé(s) sur « develop »

### PropFirm Research Lab

- Dossier : `/Users/leolombardini/Projets/propfirm research hub`
- Branche servie : **`live-ftmo-horaclepf`** · actuelle : `live-ftmo-horaclepf` · 30 fichier(s) non committé(s)
- Règle : branche unique servie par le banc ; tout autre chantier dans un git worktree, fusionné ensuite dans live-ftmo-horaclepf
- Worktrees : `/Users/leolombardini/Projets/propfirm research hub/.claude/worktrees/vigorous-chatelet-c684c9` (claude/vigorous-chatelet-c684c9)
- Service `proplab-banc` — PropFirm Research Lab · ui · :8830 · process (orchestrateur) · **code modifié après le lancement : à relancer pour servir la version actuelle**
- **info** : 15 fichier(s) de code non committé(s) sur « live-ftmo-horaclepf »
- **info** : travail hors de « live-ftmo-horaclepf » : feature/horacle-ui (+1)

### Horacle Hub

- Dossier : `/Users/leolombardini/Projets/Horacle Hub`
- Branche servie : **`new_window`** · actuelle : `new_window` · 52 fichier(s) non committé(s)
- Règle : branche servie par io.horacle.hub ; chantier à part = git worktree, fusion dans new_window
- Service `hub-api` — Hub (API + UI) · ui · :8000 · launchd `io.horacle.hub`
- Service `hub-tradingview` — Sync TradingView · job · launchd `io.horacle.tradingview-sync`
- Service `hub-m3v4` — M3 v4 live · job · launchd `io.horacle.m3v4-live`

### Research Platform

- Dossier : `/Users/leolombardini/Projets/Research Platform`
- Branche servie : **`main`** · actuelle : `main`
- Règle : main servie par l'API et le web ; chantier = feature/* dans un git worktree, fusion dans main
- Service `research-api` — API + MCP · api · :8001 · launchd `io.optiwealth.research.api`
- Service `research-web` — Terminal web · ui · :3001 · launchd `io.optiwealth.research.web`
- Service `research-ingest` — Ingestion (30 min) · job · launchd `io.optiwealth.research.ingest`

### Horacle OS

- Dossier : `/Users/leolombardini/Projets/horacle_ecosystem`
- Branche servie : **`main`** · actuelle : `main` · 42 fichier(s) non committé(s)
- Règle : main ; feature/* dans un git worktree, fusion dans main
- Service `os-app` — Horacle OS.app · app · app `Horacle OS.app`
- **à faire** : « main » a 1 commit(s) de retard sur son amont → git pull
- **info** : 34 fichier(s) de code non committé(s) sur « main »

### Apply Tracker

- Dossier : `/Users/leolombardini/Documents/apply_tracker_H`
- Branche servie : **`main`** · actuelle : `main`
- Règle : main servie par :8002 (dist) ; feature/* dans un git worktree, fusion dans main
- Service `apply-api` — API + UI · ui · :8002 · process (orchestrateur)
- Service `apply-web` — Front Vite (dev) · dev · :5173 · process (orchestrateur)

### Track Record

- Dossier : `/Users/leolombardini/Projets/Horacle Track Record`
- Branche servie : **`main`** · actuelle : `main`
- Règle : main servie par :8840 ; feature/* et fix/* fusionnés dans main une fois les tests verts
- Service `track-api` — API Track Record · api · :8840 · process (orchestrateur)

## Journal (14 jours, plus récent d'abord)


#### 2026-11-27

- 17:39 `a9b210e` Track Record · `main` · claude · fusion — Merge fix/inbox-versions
- 17:39 `7523dd0` Track Record · `fix/inbox-versions` · claude — fix(ingest): ignorer la corbeille Syncthing, la recommander côté Mac
- 17:38 `d1a357a` Track Record · `fix/inbox-versions` · claude · fusion — Merge feature/pont-vps : reporter MT5, ingestion, API
- 17:38 `29e3f24` Track Record · `feature/pont-vps` · claude — feat(reporter): EA et service MQL5 de relevé en lecture seule
- 17:38 `07debc1` Track Record · `feature/pont-vps` · claude — feat(ingest): inbox → base dérivée, métriques, règles prop firm, API :8840
- 17:38 `a23f323` Track Record · `feature/pont-vps` · claude — docs: installation du pont VPS, contrat des fichiers, journal des mises à jour
- 17:29 `6cdcb33` Track Record · `fix/inbox-versions` · claude — chore: squelette du dépôt Horacle Track Record
- 16:20 `1bf63ab` Horacle OS · `main` · gemini — Sync Horacle ecosystem agent rules
- 16:18 `064cf8f` PropFirm Research Lab · `live-ftmo-horaclepf` · gemini — Sync Horacle UI (sticky/responsive navbar + Dashboard link)
- 16:18 `8496b70` Thanos · `develop` · gemini — Sync Horacle UI (sticky/responsive navbar + Dashboard link) & agent rules
- 16:17 `56b06c5` Horacle Hub · `new_window` · gemini — Sync Horacle ecosystem agent rules
- 16:17 `ebec8db` Apply Tracker · `main` · gemini — Sync Horacle UI (sticky/responsive navbar + Dashboard link) & agent rules
- 16:17 `7fcdf0e` Research Platform · `main` · gemini — Sync Horacle UI (sticky/responsive navbar + Dashboard link) & agent rules
- 10:09 `ac3e36a` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : retour aux fenêtres 2022-2025 / 2026, DSR affiché sans bloquer
- 10:07 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Découpage 10 ans annulé (décision utilisateur 2026-11-27) : banc revenu à IS 2022-01-03 → 2025-12-31 / OOS 2026. DSR affiché mais non bloquant dans mesures.trier. Recherche de paniers non rejouée (parquet restauré).
- 09:58 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc proplab : découpage 10 ans 70/30 appliqué (IS 2016-11-28 → 2023-11-26, OOS 2023-11-27 → 2026-11-25). Trades = backtest local 10 ans (tools/backtest_local_10ans.py, ticks Admirals, coûts calibrés MT5) ; passes MT5 10 ans seulement pour les lignes viables (research/audits/mt5_propfirm/dix_ans/). Barres 5 min prolongées au 2026-11-25 (barres_fin_2026.parquet). Service proplab-banc redémarré.
- 09:35 **note** Thanos · — — Moteur multi-actif 1/N & fixe/trade, onglet Multi-Asset Test, 3 primitives long-terme (Donchian_Cassure, Turtle_Donchian, TSMOM_LongTerm), archivage des strategies negative-Sharpe.
- 09:35 `83c2af0` Thanos · `develop` · gemini — Add multi-asset 1/N engine, Multi-Asset Test tab, primitive trend strategies, and strategy archiving
- 09:35 `d13f47e` Thanos · `develop` · humain · fusion — Merge branch 'feature/multi-asset-engine-and-primitives' into develop
- 09:04 **note** Thanos · — — Strategie Breakout_1@1.0 (BOS/CHoCH + pullback 50% + sweep/engulfing/pin bar + SL 3-bar/0.5ATR + TP1 1R 50%->BE + TP2 2R), overlays TV & 4 backtests IS 2018-2023 enregistres.
- 09:04 `f18dd20` Thanos · `develop` · gemini — Add Breakout_1@1.0 strategy, TP1->BE partial engine support, and BOS/CHoCH TV overlays
- 09:04 `7688993` Thanos · `develop` · humain · fusion — Merge branch 'strategy/Breakout_1-v1.0' into develop
- 08:54 **note** Thanos · — — Cours quantitatif (artifact), ticks PropFirm 34 Go zero-copy (34 actifs), Alpha/Beta SP500 sur cartes & Equity Curve, visualisateur TradingView bougies OHLC + zones SL/TP.
- 08:54 `1272b8f` Thanos · `develop` · gemini — Add PropFirm 34GB ticks zero-copy, SP500 Alpha/Beta, and TradingView candlestick SL/TP visualizer
- 08:54 `24d86c6` Thanos · `develop` · humain · fusion — Merge branch 'feature/alpha-tv-viz-propfirm-ticks' into develop

#### 2026-11-26

- 20:58 **note** Thanos · — — Nouvelle vue All Strategy (cartes style Banc PropFirm, KPIs complets, sparklines SVG, classement par pertinence/famille), ajout v3.0/v3.1/v3.2 et enregistrement de 25 essais IS 2018-2023
- 20:58 `f297d87` Thanos · `develop` · gemini — Add All Strategy PropFirm-style view, v3.0-v3.2 breakout variants & recorded IS trials
- 20:58 `c532687` Thanos · `develop` · gemini · fusion — Merge All Strategy view, Cassure v3.0-v3.2 & IS trials into develop
- 19:51 **note** Thanos · — — Moteur unique Numba unified@1.0.0, loader IS 2018-2024 / OOS 2024+ (raccord M1+Ticks), sidebar Stratégie épurée avec RR & max_bars temps réel
- 19:51 `39d5c3e` Thanos · `develop` · gemini — Add unified@1.0.0 Numba engine, IS/OOS strategy loader & clean Strategy sidebar
- 19:51 `fee8402` Thanos · `develop` · gemini · fusion — Merge unified@1.0.0 engine, IS/OOS loader & clean sidebar into develop
- 19:38 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Audit 2026-11-26 commité (4e76794 sur live-ftmo-horaclepf, 50b707b sur origin/main). research/banc/paniers_mesures.json (cache ~5 Mo) n est plus suivi par git.
- 19:37 `4e76794` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : audit des moteurs, creux simultanés, plancher glissant après retrait, pondération censurée à l'OOS
- 19:36 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Audit 2026-11-26 : noyau banc.compte.jouer corrigé (creux simultanés par case, plancher glissant baissé du retrait, rang intrajournalier, mensualités) ; VERSION_MOTEUR dans la clé des caches ; pondération censurée à OOS0 → poids Perf C (HRP) et Futures vidéo (bayés.) réécrits dans research/banc/paniers.json ; sorties du banc régénérées, service redémarré. Non commité.
- 19:22 **note** Thanos · — — Fix dcc.Loading voile blanc au scroll, z-index sidebar/main et payload Equity Curve réduit de 1703 KB à 538.5 KB
- 19:21 `d6de8f3` Thanos · `develop` · gemini — Fix Dash Loading white overlay, z-index layering & shrink Equity Curve payload
- 19:21 `206744b` Thanos · `develop` · gemini · fusion — Merge UI loading overlay & payload size fix into develop
- 19:05 **note** Thanos · — — Onglet Equity Curve, paramètres temps réel ($100k et 1% risque par défaut), onglets filtrés par mode, correction bundle 2018-2021, caches mémoire et refonte bandeau latéral
- 18:59 `041394a` Thanos · `develop` · gemini — Add real-time Equity Curve controls, mode-filtered tabs, memory caches & UX overhaul
- 18:59 `fb65d6e` Thanos · `develop` · gemini · fusion — Merge UI real-time Equity Curve, caches & sidebar overhaul into develop
- 18:28 **note** Thanos · — — Hub UI : liste déroulante Backtests enregistrés (rechargement local complet), mode Stratégie restreint aux Ticks MT5 (Hypothèses inchangées), correction du moteur de visualisation (sous-échantillonnage ≤2500 pts et 0 forme SVG dans regime_timeline).
- 18:26 `b8968cf` Thanos · `develop` · gemini — Add saved backtests dropdown, MT5 ticks Strategy filter & fix Plotly visualization engine
- 18:26 `d92c9ab` Thanos · `develop` · gemini · fusion — Merge UI saved backtests, MT5 ticks filter & viz fixes into develop
- 18:24 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : route GET /api/paniers/generes (paniers 1-4 de tools/paniers_generes.py), paniers enregistrés à 4 jambes au plus, index.html servi en no-cache avec fichiers statiques versionnés (?v=). Registre d essais : famille panier_exhaustif (197 867 889 essais). Poussé sur origin/main (12d343b).
- 18:23 `558a94f` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : tous les paniers de 1 à 4 stratégies, filtre de taille, indice de puissance
- 18:16 `5bb33d0` Thanos · `develop` · gemini — Backfill symbol/source on V2 saved backtest records
- 18:16 `3c50d0f` Thanos · `develop` · gemini — Preserve source/symbol/timeframe attrs when resampling cached MT5 bars
- 18:16 `044f90b` Thanos · `develop` · gemini · fusion — Merge fix/mt5-resample-attrs into develop
- 18:15 **note** Thanos · — — V2 Cassure_PW_PL_pivots@2.0 (clôture simultanée stricte sans MM, US100 30m/15m), bracket@2.3.0 & units@2.1.0 (levier 1:50 + calcul lots/marge), analyse distribution rendements, archivage local structuré runs/backtests/ + Hub mis à jour (HTTP:200).
- 18:13 `fd7bea2` Thanos · `develop` · gemini — Record Cassure_PW_PL_pivots v2.0 1:50 local backtests in ledger
- 18:13 `b6e87d0` Thanos · `develop` · gemini — Add Cassure_PW_PL_pivots v2.0 (strict simultaneous, 1:50 lots, distribution & Hub backtests viewer)
- 18:13 `6fdc068` Thanos · `develop` · gemini · fusion — Merge Cassure_PW_PL_pivots v2.0 into develop
- 18:11 `c4dd674` Thanos · `develop` · gemini — Add bracket@2.3.0 & units@2.1.0 (1:50 leverage, lots/margin), distribution_summary & local backtest archive
- 18:11 `e97b1f2` Thanos · `develop` · gemini · fusion — Merge bracket@2.3.0, 1:50 leverage/lots & local backtests into develop
- 18:07 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : nouvelle route GET /api/noms (identifiant → nom explicite ACTIF_PRINCIPE_UT, configs/noms_courts.yaml engendré par tools/noms_courts.py) ; l interface n affiche plus les identifiants. Poussé sur origin/main (d3f03f6).
- 18:07 `0604ac5` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : noms explicites ACTIF_PRINCIPE_UT pour les 282 stratégies
- 17:45 **note** Thanos · — — Ajout du moteur bracket@2.2.0 (stop_price dynamique) et de Cassure_PW_PL_pivots@1.1 pour Indices M15 (US100, [SP500], GERMANY40) : comparaison SL au point pivot inverse S1/R1 (US100 Sharpe +0.83, SP500 +0.63) vs SL en ATR(14), correctif import .venv/bin/thanos + leçon, hub HTTP:200.
- 17:43 `6a1c430` Thanos · `develop` · gemini — Fix v1.1 strategies import for .venv/bin/thanos entrypoint + add lesson & regression test
- 17:43 `96b7b0b` Thanos · `develop` · gemini · fusion — Merge fix/cassure-v11-imports into develop
- 17:39 `8a7cc6a` Thanos · `develop` · gemini — Record Cassure_PW_PL_pivots v1.1 US100 M15 inverse-pivot run in ledger
- 17:39 `5d5581a` Thanos · `develop` · gemini — Add Cassure_PW_PL_pivots v1.1 for indices with inverse pivot and ATR SL modes
- 17:39 `8e94d9c` Thanos · `develop` · gemini · fusion — Merge Cassure_PW_PL_pivots v1.1 into develop
- 17:36 `4f3f9ac` Thanos · `develop` · gemini — Add bracket@2.2.0 engine with per-signal stop_price support
- 17:36 `18cec8f` Thanos · `develop` · gemini · fusion — Merge bracket@2.2.0 engine into develop
- 17:23 **note** Thanos · — — Ajout de la stratégie Cassure_PW_PL_pivots@1.0 (MM50/200 + cassure PW_H/PW_L & Pivots S1/R1, moteur bracket@2.1.0 stop 50 pips RR 2, mesure MFE/MAE & force en σ, fiche Hub mise à jour).
- 17:23 `391fb05` Thanos · `develop` · gemini — Record Cassure_PW_PL_pivots v1.0 EURUSD M15 IS run in ledger
- 17:21 `d27f664` Thanos · `develop` · gemini — Add Cassure_PW_PL_pivots v1.0 strategy, bracket@2.1.0 fixed-pip engine & Hub integration
- 17:21 `a241da2` Thanos · `develop` · gemini · fusion — Merge Cassure_PW_PL_pivots v1.0 strategy into develop
- 17:08 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Remote origin = github.com/OptiWealthSolutions/propfirm_research_lab ; origin/main = historique épuré (sans fichiers > 2 Mo, livrables dépliés exclus), distinct de live-ftmo-horaclepf ; synchronisation par worktree temporaire sur origin/main. Paquet FTMO compte C (v4+mtf_05+onbCfd) publié.
- 17:07 `3467d4d` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — docs: checkpoint commit + push en fin de chantier dans le bloc écosystème
- 11:27 **note** Thanos · — — Ajout du graphique interactif Prix + Pivots (P, S1/R1, S2/R2) + [PW_Low, PW_High] + comportement étudié dans l onglet Hypothesis pour toutes les hypothèses H024-H035 (et nouveaux brouillons), tests verts + ruff ok + UI redémarrée.
- 11:25 `1ae72ba` Thanos · `develop` · gemini — Add interactive price, pivots, PW_High/PW_Low & behavior chart to all hypotheses
- 11:25 `fa2f21d` Thanos · `develop` · gemini · fusion — Merge interactive hypothesis price & pivot visualization into develop
- 10:46 **note** Thanos · — — H033, H034 et H035 développées, vérifiées (178 tests verts + ruff ok) et fusionnées sur develop : H033 (Points Pivots Daily & Weekly M15 : confinement Daily [S1,R1] 78.64% vs 77.52% nul, p_holm=0.0299, rebonds P/S1/R1 ~50%), H034 (OOS Indices US 2024-2026 PW_High : rejetée, 51.06% vs 49.94%, net -0.87 bps après spread réel MT5), H035 (FX G10 fausses cassures >2σ + réintégration M15 : rejetée, puissance 88.5%, 49.23% vs 49.96%, net -2.56 bps).
- 10:43 `1074e4f` Thanos · `develop` · gemini — Record H035 FX false-breakout rejection, conclusion and concept
- 10:43 `151864e` Thanos · `develop` · gemini · fusion — Merge H035 FX G10 false-breakout reversion study into develop
- 10:42 `4013db5` Thanos · `develop` · gemini — Add FX false breakout engine, tests, UI and H035 pre-registration
- 10:39 `01c4d0a` Thanos · `develop` · gemini — Record H034 OOS rejection, conclusion and concept update
- 10:39 `975f8a9` Thanos · `develop` · gemini · fusion — Merge H034 OOS US indices breakout study into develop
- 10:38 `1c9a693` Thanos · `develop` · gemini — Add US high-break OOS engine, tests, UI and H034 pre-registration
- 10:36 `0724e0b` Thanos · `develop` · gemini — Record H033 pivot points results, conclusion and concept
- 10:36 `5418ce5` Thanos · `develop` · gemini · fusion — Merge H033 Daily and Weekly pivot points study into develop
- 10:34 `0bf539d` Thanos · `develop` · gemini — Add pivot points engine, tests, UI and H033 pre-registration
- 10:16 **note** Thanos · `develop` · gemini — Rewrote H024-H031 conclusions in plain pedagogical language and merged H032 (reaction & breakout strength on prior-week bounds M15, 2018-2023) into develop; restarted thanos-ui.
- 10:16 `b12ccf4` Thanos · `develop` · gemini — Record H032 weekly breakout dynamics results, conclusion and concept
- 10:16 `178e531` Thanos · `develop` · humain · fusion — Merge H032 weekly breakout dynamics study into develop
- 10:12 `de8ccdf` Thanos · `develop` · gemini — Reserve H032: add calibrated weekly_breakout engine and pre-registration
- 10:08 `004b023` Thanos · `develop` · gemini — Rewrite H024-H031 conclusions in plain pedagogical language
- 10:08 `4935195` Thanos · `develop` · humain · fusion — Merge plain pedagogical conclusions (H024-H031) into develop
- 10:00 `172b0c2` PropFirm Research Lab · `live-ftmo-horaclepf` · gemini — docs: règle de commit et push GitHub en fin de journée
- 09:56 `93c7070` PropFirm Research Lab · `github-sync-main` · humain — data(screens): synthèses de criblage (lot 1/2 : A-M) et catalogue
- 09:56 `ef0b50c` PropFirm Research Lab · `github-sync-main` · humain — data(audits): référentiel R1/R2 et audits MT5 en ticks réels
- 09:56 `eab47ef` PropFirm Research Lab · `github-sync-main` · humain — data(programme): sorties du programme, banc Horacle et portefeuilles
- 09:56 `e406545` PropFirm Research Lab · `github-sync-main` · humain — docs(papers): articles LaTeX, figures et notes de littérature
- 09:56 `ca318ee` PropFirm Research Lab · `github-sync-main` · humain — build(ea): binaires .ex5 comptes déployés et compte propre
- 09:56 `c3568ba` PropFirm Research Lab · `github-sync-main` · humain — build(ea): binaires .ex5 propfirm
- 09:55 `509c82f` PropFirm Research Lab · `github-sync-main` · humain — feat(ea): sources MQL5, cTrader et préréglages
- 09:55 `c104b9e` PropFirm Research Lab · `github-sync-main` · humain — docs(notebooks): notebooks d'études et audits
- 09:55 `8303480` PropFirm Research Lab · `github-sync-main` · humain — feat(tools): scripts d'analyse, simulation et génération
- 09:55 `f84faf7` PropFirm Research Lab · `github-sync-main` · humain — feat(bot): bot Tradovate Futures NQ (nq_conti)
- 09:55 `31bbbba` PropFirm Research Lab · `github-sync-main` · humain — feat(core): moteur Python pfhub et suite de tests
- 09:55 `a09910d` PropFirm Research Lab · `github-sync-main` · humain — chore: configuration, .gitignore, documentation et README
- 09:52 **note** Thanos · `develop` · gemini — Merged H031 weekly range containment study (13 assets M15, 2018-07-01..2023-12-31, rejected on global panel 64.69% vs 64.61% null, p=0.9352) into develop and restarted thanos-ui.
- 09:52 `dd484ea` Thanos · `develop` · gemini — Record H031 weekly range containment M15 results, conclusion and concept
- 09:52 `a26b5ec` Thanos · `develop` · humain · fusion — Merge H031 weekly range containment study into develop
- 09:48 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Paquet FTMO Standard compte C (v4 + mtf_05 + onbCfd) : EA Horacle_C_* magics 95231-95233, garde inter-comptes groupes NASDAQ/GOLD, ZIP research/livrables/Horacle_FTMO_Standard_CompteC.zip.
- 09:48 `82a2a34` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Paquet FTMO 2-Step Standard compte C : v4 + mtf_05 + onbCfd
- 09:48 `413793c` PropFirm Research Lab · `github-sync-main` · humain — Initial commit
- 09:47 `6920ad1` Thanos · `hypothesis/H031-confinement_range_semaine_precedente` · gemini — Reserve H031: add calibrated weekly_range engine and pre-registration
- 09:42 **note** Thanos · `develop` · gemini — Merged Hypothesis UI/UX redesign (hyp_view, bold verdicts/KPIs, flexible data summary, views for H028-H030+) into develop and restarted thanos-ui.
- 09:42 `a56b381` Thanos · `develop` · gemini — Redesign Hypothesis UI/UX with bold verdicts, flexible data summary and dense study views
- 09:42 `7db28bc` Thanos · `develop` · humain · fusion — Merge Hypothesis UI/UX redesign into develop
- 09:40 `0defcce` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Panier v4 + mtf_05 + onbCfd, analyse de régimes HMM et de saisonnalité
- 09:36 **note** Thanos · `develop` · gemini — Merged H028-H030, feature/horacle-ui and engine/universal-v2 into develop; archived H022-C and cleaned merged branches; main checkout back on develop.
- 09:35 `86b13a4` Thanos · `develop` · humain · fusion — Merge H028, H029 and H030 hypotheses into develop
- 09:35 `61a9ea3` Thanos · `develop` · humain · fusion — Merge feature/horacle-ui into develop
- 09:35 `c9a94e5` Thanos · `develop` · humain · fusion — Merge engine/universal-v2 into develop
- 09:35 `25920c3` Thanos · `develop` · gemini — Sync horacle.js proplab port to 8830
- 09:26 `554c4a4` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : sélection Claude, top 3 Sharpe, ORB en situation, London Breakout, ONB en MQL5 sur CFD
- 09:21 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Nouvel EA Horacle_PF_onb_US100_M5 (magic 93301, registre research/ea/propfirm/ea_onb.json) ; ligne banc onbCfd ajoutée à configs/programme.yaml (statut suivi) ; famille onb (10 essais) dans mesures.essais_familles.
- 09:01 `98993b8` Thanos · `hypothesis/H030-tsmom_futures_panel` · humain — Record H030 multi-class panel TSMOM results and concept updates
- 08:43 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : nouvelle source futures research/programme/orb_situation/banc (famille orbs : orbs_n0_nq, orbs_n2_nq, orbs_n7_nq) ; plan ftmo:100K_2step_standard ajouté ; paniers.json accepte un réglage écrit par plan. Doc docs/ORB_SITUATION_2026-11-26.md.
- 08:43 `38f451f` Thanos · `hypothesis/H030-tsmom_futures_panel` · humain — Preregister H030 multi-class panel TSMOM and calm HMM regime study
- 08:10 `576a8ca` Thanos · `hypothesis/H029-letf_confirmation_2024_2026` · humain — Record H029 OOS confirmation results (rejected, net <= 0 on 2024-2026)
- 08:08 `7f3a0a7` Thanos · `hypothesis/H029-letf_confirmation_2024_2026` · humain — Reserve H029 confirmation study on US100 and NASDAQ100 (2024-2026)
- 08:04 **note** PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc : plan ftmo:100K_2step_standard ajouté (configs/firms/ftmo.yaml) ; paniers.json accepte un champ réglage par plan (paniers.mesurer le respecte) ; paniers Claude A et Claude B inscrits (tools/selection_claude.py).
- 08:01 `b716b9d` Thanos · `hypothesis/H028-letf_rebalancing_flow` · humain — Record H028 LETF rebalancing study results and concepts
- 07:58 `e3cd20b` Thanos · `hypothesis/H028-letf_rebalancing_flow` · humain — Reserve H028 and add calibrated letf_flow study engine
- 07:26 `062c79c` Thanos · `engine/universal-v2` · humain — Add bracket@2.0.0, units@2.0.0, portfolio@1.0.0 and causal sizing fixes
- 07:15 `01cc954` Horacle OS · `main` · claude — Add Horacle ecosystem block to agent instructions
- 07:15 `3b080d5` Apply Tracker · `main` · claude — Add Horacle ecosystem block to agent instructions
- 07:15 `ae3ee8e` Research Platform · `main` · claude — Add Horacle ecosystem block to agent instructions
- 07:15 `f4b0646` Horacle Hub · `new_window` · claude — Add Horacle ecosystem block to agent instructions
- 07:15 `1705785` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Add Horacle ecosystem block to agent instructions
- 07:15 `7c224e5` Thanos · `develop` · claude — Add Horacle ecosystem block to agent instructions
- 07:06 **note** Apply Tracker · `main` · claude — feature/horacle-ui (charte Horacle UI) fusionnée en avance rapide dans main ; le checkout principal est revenu sur main.
- 07:06 **note** Research Platform · `main` · claude — feature/horacle-ui (charte Horacle UI) fusionnée en avance rapide dans main ; le checkout principal est revenu sur main.
- 06:54 **note** orchestrator · `—` · claude — PropFirm : le Prop Hub :8815 est retiré du registre ; seul le banc :8830 (renommé PropFirm Research Lab) est piloté et lu.

#### 2026-11-25

- 22:33 `b48bbd8` Thanos · `strategy/remove-ewmac-trend` · claude — Remove ewmac_trend from the registry
- 22:33 `6218d8b` Thanos · `develop` · humain · fusion — Merge branch 'strategy/remove-ewmac-trend' into develop
- 22:17 `c535962` PropFirm Research Lab · `feature/horacle-ui` · claude — Adopt Horacle UI shared design charter
- 22:17 `8e68c63` Thanos · `feature/horacle-ui` · claude — Adopt Horacle UI shared design charter
- 22:17 `0a93c7f` Apply Tracker · `feature/horacle-ui` · claude — Adopt Horacle UI shared design charter
- 22:17 `d620875` Research Platform · `feature/horacle-ui` · claude — Adopt Horacle UI shared design charter
- 22:12 `c268c77` Thanos · `develop` · humain · fusion — Merge branch 'strategy/cleanup-non-viable' into develop
- 22:12 `cf0b6b2` Thanos · `strategy/cleanup-non-viable` · claude — Remove strategies with net Sharpe below 0.10
- 22:07 `94c3899` Thanos · `strategy/cleanup-non-viable` · humain · fusion — Merge branch 'strategy/strategies-db-batch-v1.0' into develop
- 22:07 `c8f9a14` Thanos · `strategy/strategies-db-batch-v1.0` · claude — Add 22 strategies coded from the strategy database
- 21:09 `238957f` Research Platform · `main` · humain — feat: EmbeddingProp V3 dual-engine integration replacing FinBERT
- 21:08 `c1284e6` Apply Tracker · `main` · humain — feat: direct ATS polling, boutique contact scraper, qwen3 semantic matching, and streamlined UI
- 21:06 `0e1b7e7` Horacle Hub · `new_window` · humain — chore(docs): organize stray docs, research notes, courses, and index LLM guides
- 20:57 `33d4d93` Thanos · `strategy/cleanup-non-viable` · humain · fusion — Merge branch 'feature/workflow-v2' into develop
- 20:57 `f643c97` Thanos · `main` · humain · fusion — Merge branch 'develop' into main
- 20:57 `4a7c5d1` Thanos · `feature/workflow-v2` · humain — Add causal HMM regime filter, regime KPIs, UI views and dynamic strategy list
- 20:57 `092afed` Thanos · `feature/workflow-v2` · humain — Add 8 versioned quant-book and regime-filtered puzzle strategies
- 20:57 `f469d24` Thanos · `feature/workflow-v2` · humain — Add structured quantitative strategy database (56 cards across 9 families)
- 20:52 `3a59aec` Horacle Hub · `new_window` · humain — model outputs, results, and refreshed market data caches
- 20:51 `ca1f2a3` Horacle Hub · `new_window` · humain — docs, infra, scripts, and platform screenshots for Horacle Hub
- 20:51 `b1bc527` Horacle Hub · `new_window` · humain — research papers, html course, and daily/weekly/macro reports
- 08:19 `4e6a8f9` PropFirm Research Lab · `live-ftmo-horaclepf` · claude — Banc Horacle : fenêtres IS/OOS, verrou numba, Normal_Test, étude du profil propfirm

#### 2026-11-24

- 19:09 `1939e4e` Thanos · `feature/workflow-v2` · claude — Harden the hub: holdout registry, gap form, literature search, data checks
- 14:57 `887fbfc` Thanos · `feature/workflow-v2` · claude — Add power, matched control and cost hurdle to hypothesis tests
- 14:20 `0ccc35d` Thanos · `feature/workflow-v2` · claude — Add workflow v2 and run gap-fill hypotheses H024-H027
- 11:35 `7082adc` Thanos · `strategy/cleanup-non-viable` · claude · fusion — Merge branch 'feature/clean-slate' into develop
- 11:31 `d29a6b0` Thanos · `feature/clean-slate` · claude — Record lesson: ignore runs/archive before moving artifacts
- 11:30 `917a57d` Thanos · `feature/clean-slate` · claude — Clean slate: remove the 20 rejected hypotheses and their study code
- 11:21 `42967b0` Thanos · `hypothesis/H023-tsmom_major28` · claude — Run H023: no FX momentum on 28 major pairs (t 0.09, simulated p 0.46)
- 11:16 `def46eb` Thanos · `hypothesis/H023-tsmom_major28` · claude — Pre-register H023 FX momentum on 28 major pairs (Yahoo source, simulated null)
- 10:06 `cc55502` Thanos · `feature/fx-swing-research` · claude — Add FX swing feature catalogue and parked Gold Cross-Asset README

#### 2026-11-17

- 12:57 `2d69a1c` Thanos · `hypothesis/H022-C-full-sample` · claude — Record H022-C full-sample screen: 68/378 raw p<0.05, led by EUR vs GBP, none stable
- 12:51 `e8e057c` Thanos · `hypothesis/H022-C-full-sample` · claude — Vectorise Engle-Granger ADF lag search with one QR (x45, equal to statsmodels)
- 12:31 `b420c94` Thanos · `hypothesis/H022-C-full-sample` · claude — Pre-register H022-C: 378 combinations on the whole 2016-2026 sample
- 12:26 `7a1f33d` Thanos · `strategy/cleanup-non-viable` · humain · fusion — Merge branch 'feature/coint-hub-view' into develop
- 12:26 `529a69a` Thanos · `feature/coint-hub-view` · claude — Add hub views for the cointegration studies (H021, H022)
- 12:15 `e8a3a23` Thanos · `feature/coint-hub-view` · humain · fusion — Merge branch 'fix/sync-gemini-delegation-rule' into develop
- 12:15 `92ad62c` Thanos · `fix/sync-gemini-delegation-rule` · claude — Sync GEMINI.md with the CLAUDE.md delegation rule
- 12:12 `2d297fa` Thanos · `feature/coint-hub-view` · humain · fusion — Merge branch 'hypothesis/H021-fx_cointegration' into develop
- 12:12 `7711cb6` Thanos · `feature/coint-hub-view` · humain · fusion — Merge branch 'hypothesis/H022-fx_pairs_h1' into develop
- 12:11 `f282501` Thanos · `hypothesis/H022-fx_pairs_h1` · claude — Run H022-B follow-up: 0 of 21 raw-p combinations survive OOS
- 12:08 `146cdd4` Thanos · `hypothesis/H022-fx_pairs_h1` · claude — Pre-register H022 raw-p follow-up (21 combinations, one OOS check each)
- 11:53 `89468c1` Thanos · `hypothesis/H022-fx_pairs_h1` · claude — Run H022: 378 H1 FX pair combinations, none cointegrated after Holm
- 11:35 `c9694d8` Thanos · `hypothesis/H022-fx_pairs_h1` · claude — Add H022 H1 cointegration screen runner and calibrate it before data
- 11:12 `bf5391b` Thanos · `hypothesis/H022-fx_pairs_h1` · claude — Reserve H022: pre-register H1 cointegration screen of the 378 FX pair combinations
- 11:05 `14fc9b5` Thanos · `hypothesis/H021-fx_cointegration` · claude — Run H021 V1: 55 cointegration trials, none passes the gate
- 10:54 `8e744b1` Thanos · `hypothesis/H021-fx_cointegration` · claude — Switch H021 data to MT5 Admirals H1 and report T1 data quality

#### 2026-11-16

- 21:53 `01cce0b` Thanos · `hypothesis/H021-fx_cointegration` · claude — Retry H021 download on network errors
- 21:53 `e59de81` Thanos · `feature/coint-hub-view` · claude — Add delegation rule to CLAUDE.md
- 21:48 `ba60512` Thanos · `hypothesis/H021-fx_cointegration` · claude — Record H021 calibration and amend F3 bootstrap to 9999 draws before data
- 21:44 `70ed9f6` Thanos · `hypothesis/H021-fx_cointegration` · claude — Add H021 cointegration engine, calibration tests and scripts
- 21:33 `e5340ea` Thanos · `feature/coint-hub-view` · claude — Reserve H021: pre-register FX G8 cointegration study (pairs V1)
- 21:16 `bcafa8f` Thanos · `main` · humain · fusion — Merge branch 'feature/presets-and-kalman-v11' into develop
- 21:09 `3b0b5de` Thanos · `feature/presets-and-kalman-v11` · humain — Record kalman_pairs@1.1 swing and day-trading preset trials in ledger
- 21:09 `750c0ab` Thanos · `feature/presets-and-kalman-v11` · humain — Add UI test presets and kalman_pairs@1.1 swing/day-trading prop-firm modes
- 20:51 `51be8c6` Thanos · `main` · humain · fusion — Merge branch 'feature/integrate-gemini-pairs' into develop
- 20:51 `62cb871` Thanos · `feature/integrate-gemini-pairs` · claude — Ignore .DS_Store
- 20:51 `5df7d5f` Thanos · `feature/integrate-gemini-pairs` · claude — Integrate Gemini's work: pairs trading (H020, kalman_pairs@1.0), seasonality study (renumbered H016), run ledger
- 15:24 `7e213c8` Horacle OS · `main` · claude — feat(os): quick capture, inbox, goals & simplified 6-tab navigation
- 15:20 `928a71d` Thanos · `feature/all-hypotheses` · claude — Lexicon for the session-bounds and adaptive-channel views; test that no view is unexplained
- 15:18 `228f3dd` Thanos · `feature/all-hypotheses` · claude — Overview: capitalised verdict, plain instrument names
- 15:18 `77dcffb` Thanos · `feature/all-hypotheses` · claude — Hub: every hypothesis listed with a clear name, a plain-language question and an overview table
- 15:12 `50ed691` Thanos · `feature/all-hypotheses` · claude · fusion — Merge the renumbered session-bounds / adaptive-channel work (H014, H015) with the ORB, option and clock studies
- 15:06 `deaf80d` Thanos · `feature/hypothesis-methodology-renumbered` · claude — Renumber session bounds H008 -> H014 and adaptive channel H009 -> H015 (H008-H010 are the ORB / Asian / London studies in develop)
- 14:57 `e73ef32` Thanos · `main` · humain · fusion — Merge branch 'feature/clock-returns' into develop
- 14:57 `40d7457` Thanos · `feature/clock-returns` · claude — Fix hub data card for per-instrument QC and option studies (H007-H013 pages crashed); regression test
- 14:54 `f8c2a2b` Thanos · `main` · humain · fusion — Merge branch 'feature/clock-returns' into develop
- 14:54 `a88c01c` Thanos · `feature/clock-returns` · claude — H011-H013 conclusions: no last-half-hour momentum, no night-vs-session edge, no general FX hours drift
- 14:50 `dabea62` Thanos · `feature/clock-returns` · claude — Run H011-H013 on real data: 7 trials recorded
- 14:50 `72e9df7` Thanos · `feature/clock-returns` · claude — Lesson: never assume ns resolution; concepts for H011-H013; lint
- 14:50 `4456f7d` Thanos · `feature/clock-returns` · claude — Pre-register H011-H013: intraday momentum, night vs session, FX business-hours drift, before any window return
- 14:47 `77f1371` Horacle OS · `main` · humain — chore: support ~/Projets/horacle_ecosystem path & add CLAUDE.md
- 14:45 `5bb0893` Thanos · `feature/clock-returns` · claude — Add clock-returns engine (intraday momentum, night vs session, FX hours) with null and planted-effect tests
- 12:17 `0df702d` Horacle OS · `main` · humain — feat(quant-pipeline): replace 4 placeholders with 8-chapter EDHEC-M1 to Quant curriculum + MD reader
- 11:57 `6913010` Horacle OS · `main` · humain — feat(learning): add Spanish & AI prompts to Polyglot, and add Quant Side Learning pipeline
- 11:37 `6c5c55c` Horacle OS · `main` · humain — feat(os): pivot to algorithmic quant performance & subject-grouped continuous learning
- 11:19 `c1df2af` Horacle OS · `main` · humain — feat(health): Apple Watch biometrics auto-sync via iCloud Drive, daily checkin migration & background HealthSyncService
- 11:09 `650a358` Horacle OS · `main` · humain — refactor(ui): prune redundant features, merge retroactivity into performance, eliminate triple agenda redundancy, and streamline to 6 core tabs
- 11:03 `f2a4503` Horacle OS · `main` · humain — fix(widget,icon): exact Horacle Productivity widget interface, palette and app icon
- 10:56 `872044d` Horacle OS · `main` · humain — fix(macos): add applicationShouldHandleReopen and orderFrontRegardless to guarantee window display on launch
- 10:40 `a6b5c26` Horacle OS · `main` · humain — fix(macos): exact Polyglot preview port, MathFormatter for Anki LaTeX, generalist subject To-Dos, Crons-only default Agenda & breathable UI/UX
- 10:19 `44a10af` Horacle OS · `main` · humain — feat(macos): Anki clone with C1-C4 error loop & 28 decks (1077 cards), Agenda (.ics + crons + tasks), collapsible sidebar, Polyglot covers, and Hub/Research terminal
- 09:46 `bff1cd2` Horacle OS · `main` · humain — feat(anki): bundle local decks & fix CRLF CSV import (535 cards) + clean personalized habits
- 09:42 `d3f93ab` Horacle OS · `main` · humain — feat(macos): Horacle Performance blue sidebar, Anki auto-import, Polyglot preview & personalized habits
- 09:34 `8c7e42c` Horacle OS · `main` · humain — feat(macos): Horacle Performance UI/UX, draggable Eisenhower tasks, Horacle Productivity widget & Research MCP fix
- 09:25 `c26a797` Horacle OS · `main` · humain — feat(macos): sidebar UI, Apple SF Pro font, Day/Week/Month analysis, cron routines & auto-sync
- 09:13 `36bb2aa` Horacle OS · `main` · humain — feat(macos): add native SwiftUI Horacle OS app, WidgetKit extension, and selftests
- 09:05 `12c88be` Horacle OS · `main` · humain — feat: initialize Horacle Ecosystem OS MVP and import legacy modules
- 09:04 `d39c31d` Horacle Hub · `new_window` · claude — feat(theses,risk_reward,tv): GBP/JPY double order, breakout entry, thesis archive, TradingView sync fixes
- 08:52 `54cafe7` Horacle OS · `main` · humain — Initial commit

#### 2026-11-14

- 21:55 `e908158` Thanos · `main` · humain · fusion — Merge branch 'hypothesis/H008-H010-session_breakouts' into develop
- 21:55 `bb19b5c` Thanos · `hypothesis/H008-H010-session_breakouts` · claude — Docs: session_breakout kind
- 21:54 `b36619e` Thanos · `main` · humain · fusion — Merge branch 'hypothesis/H008-H010-session_breakouts' into develop
- 21:54 `c481713` Thanos · `hypothesis/H008-H010-session_breakouts` · claude — H008-H010 conclusions: no continuation or fade after session-range breaks (indices and FX, 2016-2026)
- 21:52 `cc3b958` Thanos · `hypothesis/H008-H010-session_breakouts` · claude — Run H008-H010 on real data: 6 trials recorded
- 21:51 `7a356a3` Thanos · `hypothesis/H008-H010-session_breakouts` · claude — Pre-register H008-H010: ORB indices, Asian and London breakouts (race after the break), before any breakout statistic
- 21:50 `ce3da00` Thanos · `feature/orb-race` · claude — Add session-breakout engine (ORB / Asian / London): race from the next open after the break, pooled trials
- 21:39 `e7c4d9b` Thanos · `feature/hypothesis-methodology` · humain — Implement and test H008 session bounds and H009 adaptive channel
- 21:14 `3a2447a` Thanos · `main` · humain · fusion — Merge branch 'hypothesis/H007-odte_implied_range' into develop
- 21:14 `798ac36` Thanos · `hypothesis/H007-odte_implied_range` · claude — H007 conclusion: 13:30 0DTE straddle and midday strangle overpriced before costs; 09:45 inconclusive
- 21:12 `3de6a62` Thanos · `hypothesis/H007-odte_implied_range` · claude — Run H007 on real data: 3 trials recorded
- 21:10 `49cd8a4` Thanos · `feature/hypothesis-methodology` · humain — Add period rangeslider and M1, M5, M15 timeframe resolution to H006
- 21:02 `c77714b` Thanos · `hypothesis/H007-odte_implied_range` · claude — Retry LSE requests on dropped connections (bounded, then raise)
- 20:56 `39dcacf` Thanos · `feature/hypothesis-methodology` · humain — Add 89% daily bounds touch and reversal analysis across M5, M15, H1
- 20:23 `b217532` Thanos · `main` · humain · fusion — Merge branch 'hypothesis/H007-odte_implied_range' into develop
- 20:23 `38a03b9` Thanos · `hypothesis/H007-odte_implied_range` · claude — Pre-register H007: 0DTE QQQ straddles/strangle, buyer P&L vs zero, before any option data
- 20:22 `594b6e9` Thanos · `feature/odte-options` · claude — Add pre-registered clock check for option bars vs underlying; stop the run if misaligned
- 20:20 `08476b7` Thanos · `feature/odte-options` · claude — Exclude NYSE early-close days explicitly (stock bars include extended hours)
- 08:00 `6b18c87` Thanos · `feature/odte-options` · claude — Lesson: option underlying must be unadjusted
- 08:00 `822d74e` Thanos · `feature/odte-options` · claude — Load option underlyings unadjusted; refuse an adjusted one; add H007 null calibration script
- 07:59 `171365f` Thanos · `feature/odte-options` · claude — Add 0DTE option-range engine (H007): LSE us_options fetcher, buyer P&L per day, hub view
- 07:57 `99021a9` Horacle Hub · `new_window` · claude — feat(research): Research Platform MCP, [RP-] citations in theses and reports
- 07:57 `13143fc` Research Platform · `main` · claude — feat: Models-Macro integration, security fixes, UTC point-in-time dates
- 07:45 `e6ba67a` Thanos · `fix/example-chart-direction` · claude — Example charts: two-line titles so they fit a narrow pane
- 07:43 `b1d4ded` Thanos · `feature/plain-language` · claude — Ideas 7-8: 0DTE implied range (LSE us_options) and the simplest midday-range breakout logic, submitted
- 07:43 `f282e51` Thanos · `feature/plain-language` · claude — Plain-language pass: « Comment lire cette page » lexicon in every study view, conclusion first; short conclusions for H001-H006
- 07:41 `0cca713` Thanos · `feature/plain-language` · claude — Archived band studies: example chart shows the signal candle colour and the side taken, no TP/SL; count the rule inversion
- 07:20 `ff16c14` Thanos · `feature/plain-language` · humain · fusion — Merge branch 'feature/statistical-hypotheses' into develop
- 07:20 `1585c3d` Thanos · `feature/statistical-hypotheses` · claude — Band views: keep all-descriptive methods in heatmaps; threshold axis as categories
- 07:20 `5d69632` Thanos · `fix/qc-note-outliers` · claude — H001-H003: QC correction appended to conclusions (pre-registration left as dated record)
- 07:20 `715b239` Thanos · `fix/qc-note-outliers` · claude — Correct the QC note on return outliers (counted by hour) in H001-H006; QC note for H004-H006
- 07:18 `7698ad7` Thanos · `fix/qc-note-outliers` · humain · fusion — Merge branch 'hypothesis/H004-band_reversal_stats' into develop
- 07:18 `7338c50` Thanos · `fix/qc-note-outliers` · humain · fusion — Merge branch 'hypothesis/H005-band_exit_methods' into develop
- 07:18 `1ad3592` Thanos · `fix/qc-note-outliers` · humain · fusion — Merge branch 'hypothesis/H006-day_bounds' into develop
- 07:18 `929fbb1` Thanos · `hypothesis/H006-day_bounds` · claude — H006: research notebook (reads the saved result, no trial added)
- 07:18 `338a4b1` Thanos · `hypothesis/H005-band_exit_methods` · claude — H005: research notebook (reads the saved result, no trial added)
- 07:18 `048c35c` Thanos · `hypothesis/H004-band_reversal_stats` · claude — H004: research notebook (reads the saved result, no trial added)
- 07:18 `daee8d4` Thanos · `fix/qc-note-outliers` · claude — Ledger: drop blank lines left by earlier union merges (156 rows, none removed)
- 07:18 `9ae32d0` Thanos · `fix/qc-note-outliers` · humain · fusion — Merge branch 'hypothesis/H005-band_exit_methods' into develop
- 07:18 `2c42471` Thanos · `fix/qc-note-outliers` · humain · fusion — Merge branch 'hypothesis/H006-day_bounds' into develop
- 07:17 `467b655` Thanos · `fix/qc-note-outliers` · humain · fusion — Merge branch 'hypothesis/H004-band_reversal_stats' into develop
- 07:17 `03867ee` Thanos · `feature/statistical-hypotheses` · claude — Docs: band_stat / day_bounds kinds, real_click rule, lessons and concepts of H004-H006
- 07:16 `52354eb` Thanos · `hypothesis/H006-day_bounds` · claude — H006: conclusion and status from the recorded run
- 07:16 `5600f07` Thanos · `hypothesis/H005-band_exit_methods` · claude — H005: conclusion and status from the recorded run
- 07:16 `83d28f6` Thanos · `hypothesis/H004-band_reversal_stats` · claude — H004: conclusion and status from the recorded run
- 07:15 `dd61784` Thanos · `feature/statistical-hypotheses` · claude — Notebooks for band_stat and day_bounds hypotheses (read the saved result, add no trial)
- 07:15 `4cde8a5` Thanos · `feature/statistical-hypotheses` · claude — Hub views for band_stat and day_bounds: race outcomes, method comparison, coverage, no TP/SL
- 07:09 `0897ec7` Thanos · `hypothesis/H004-band_reversal_stats` · claude — H004: 12 pre-registered cells run on US100 MT5 ticks and recorded
- 07:09 `5f65f03` Thanos · `hypothesis/H005-band_exit_methods` · claude — H005: 60 pre-registered cells run on US100 MT5 ticks and recorded
- 07:09 `c4a6c6d` Thanos · `hypothesis/H006-day_bounds` · claude — H006: 12 pre-registered comparisons run on US100 MT5 ticks and recorded
- 07:08 `9d10079` Thanos · `hypothesis/H006-day_bounds` · humain · fusion — Merge branch 'feature/statistical-hypotheses' into hypothesis/H006-day_bounds
- 07:08 `2a09d80` Thanos · `hypothesis/H005-band_exit_methods` · humain · fusion — Merge branch 'feature/statistical-hypotheses' into hypothesis/H005-band_exit_methods
- 07:08 `e30240d` Thanos · `hypothesis/H004-band_reversal_stats` · humain · fusion — Merge branch 'feature/statistical-hypotheses' into hypothesis/H004-band_reversal_stats
- 07:08 `1ba066c` Thanos · `feature/statistical-hypotheses` · claude — Runners pass the hypothesis id and title to the engine specs
- 07:08 `8926e82` Thanos · `hypothesis/H006-day_bounds` · claude — H006: pre-registration (revises H003, which is archived)
- 07:08 `77a8dfa` Thanos · `hypothesis/H005-band_exit_methods` · claude — H005: pre-registration (revises H002, which is archived)
- 07:08 `f47da77` Thanos · `hypothesis/H004-band_reversal_stats` · claude — H004: pre-registration (revises H001, which is archived)
- 07:07 `c99322f` Thanos · `feature/statistical-hypotheses` · claude — Runners for band_stat and day_bounds kinds; one dispatch table
- 07:06 `bce6b98` Thanos · `feature/statistical-hypotheses` · claude — Add daily-bounds engine: causal coverage-calibrated bounds, anchor and scale comparisons, one-sided vs a martingale
- 07:04 `78a64d4` Thanos · `feature/statistical-hypotheses` · claude — Add band-exit statistics engine (symmetric race, five band methods at equal event rate), calibrated null, archive fields, status badges, fresh-click guard for ledger writes
- 06:58 `76eb604` Thanos · `feature/statistical-hypotheses` · humain · fusion — Merge branch 'hypothesis/H002-yz_band_reversion' into develop
- 06:58 `f0d15bb` Thanos · `feature/statistical-hypotheses` · humain · fusion — Merge branch 'hypothesis/H003-midday_range' into develop

#### 2026-11-13

- 22:51 `064831d` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:51 `6a2543b` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:51 `7d00258` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:51 `49c53c0` Thanos · `feature/hypothesis-study-engine` · claude — Document MT5 tick pipeline, broker clock, spread costs and per-hypothesis views
- 22:50 `00e8244` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:50 `a51c455` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:50 `17b0f03` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:49 `d38ed47` Thanos · `feature/hypothesis-study-engine` · claude — Example chart draws the cell's own stop; regression tests; lesson
- 22:48 `d2ddcfa` Thanos · `feature/hypothesis-study-engine` · claude — Event example chart cuts market closures out of the time axis
- 22:48 `9e4709a` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:47 `a5905c3` Thanos · `feature/hypothesis-study-engine` · claude — QC note also accepts an explanation in the conclusion
- 22:47 `528b6db` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:47 `57fca96` Thanos · `hypothesis/H001-NAS_vol_level` · claude — H001: explain the two QC warnings of the LSE sample (after the fact, no figure changes)
- 22:47 `649572a` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:47 `63dd1c9` Thanos · `feature/hypothesis-study-engine` · claude — Add save_study_bars for results saved before bars were; grid counts as integers; QC note only claims what the spec explains
- 22:45 `7aee3cd` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:45 `0deaacb` Thanos · `hypothesis/H003-midday_range` · claude — H003: |t| bound in conclusion matches T1
- 22:45 `851b0df` Thanos · `hypothesis/H002-yz_band_reversion` · claude — H002: correct two figures in conclusion (Pine count, in-session spread cost); lesson
- 22:44 `6e0d725` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:44 `4a43d8c` Thanos · `feature/hypothesis-study-engine` · claude — Study views open the cell picker on the best cell; hour chart labels every hour on short sessions
- 22:43 `22ba7ae` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:43 `13a7d77` Thanos · `feature/hypothesis-study-engine` · claude — YZ view: spread cost note computed from the grid, not hardcoded
- 22:42 `1ccc29e` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:41 `9fdc7bb` Thanos · `feature/hypothesis-study-engine` · claude — Midday-range density: short legend at the top edge
- 22:41 `e9030b9` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:40 `d0c1161` Thanos · `feature/hypothesis-study-engine` · claude — Midday-range density: legend and level labels no longer overlap
- 22:40 `2ef0165` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:39 `f6809cb` Thanos · `hypothesis/H003-midday_range` · claude — H003: correct extension threshold in conclusion; lesson
- 22:39 `552cddf` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:39 `5b6f07e` Thanos · `feature/hypothesis-study-engine` · claude — Study data card says whether roll jumps were adjusted, and points to QC warning explanations
- 22:38 `e30a2e1` Thanos · `hypothesis/H003-midday_range` · claude — H003: executed research notebook
- 22:38 `1dbd06f` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:38 `b73b968` Thanos · `hypothesis/H002-yz_band_reversion` · claude — H002: executed research notebook
- 22:37 `0a3a2fe` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:37 `17a979b` Thanos · `hypothesis/H001-NAS_vol_level` · claude — H001: executed research notebook
- 22:37 `7e7293a` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
- 22:37 `3350982` Thanos · `feature/hypothesis-study-engine` · claude — Notebook subperiods follow each hypothesis's split instead of a fixed 2021 cut
- 22:37 `fb8854b` Thanos · `hypothesis/H003-midday_range` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H003-midday_range
- 22:36 `907a68e` Thanos · `hypothesis/H001-NAS_vol_level` · claude — H001: executed research notebook with holdout confirmation
- 22:36 `cc06b42` Thanos · `hypothesis/H002-yz_band_reversion` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H002-yz_band_reversion
- 22:36 `3d35857` Thanos · `hypothesis/H001-NAS_vol_level` · humain · fusion — Merge branch 'feature/hypothesis-study-engine' into hypothesis/H001-NAS_vol_level
