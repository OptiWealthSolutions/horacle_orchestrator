# Architecture de l'orchestrateur

Lire au besoin, avant de toucher un module.

```
services.toml            registre : projets, services, contrôle (launchd | process | app)
orchestrator/
  registry.py            chargement + validation du registre
  health.py              sondes parallèles : TCP, HTTP, launchctl print, pgrep
  control.py             start / stop / restart, transitions, journal des logs
  store.py               SQLite data/orchestrator.db : events, health_samples, digests
  backups.py             sauvegarde quotidienne des bases [[database]] (lecture seule), data/backups/
  digest.py              digest quotidien (SQLite + data/digests/AAAA-MM-JJ.md), affiché sur le Dashboard au-dessus des serveurs
  refresh.py             actualisation commune (refresh_hours : 07:00, 12:00, 20:00) : services tombés relancés, puis chaque
                         projet relance ce que son API expose (Hub : familles de données périmées puis modèles vieillis), puis
                         digest ; agent launchd io.horacle.refresh (créneaux + passage 15 min qui recharge l'orchestrateur)
  drift.py               écarts : branche servie vs actuelle, bases suivies par git, serveur à relancer, chemins
  changes.py             journal git de tous les dépôts (agent déduit du trailer) + notes, génère ECOSYSTEM.md
  bridges/               un module par projet, lecture seule, cache mémoire court
                         desk.py : limites de risque (docs/DOCTRINE_GENERALE.md §5.5, bloc toml) appliquées au Hub et à Research ; sert la
                         méthode macro (docs/macroanalysis.md : /api/desk/method, MCP analysis_doctrine) ; journal manuel
                         equity.py : notes de recherche actions (data/investment/notes : PDF + notes.json), séries des
                         graphiques, dépôt de PDF ; doctrine docs/DOCTRINE_INVESTISSEMENT.md, page Investissement › Analyses, MCP equity_notes
  bridges/portfolio.py   plan mensuel du socle Capitalis (socle_regimes/reports/<mois>/plan.json, ordres_par_compte.csv,
                         veille_*.md) face au détenu (data/portfolio/holdings.json : relevé IBKR ou déclaré) ;
                         /api/portfolio*, MCP portfolio_status / portfolio_holdings_save ; page Investissement › Portefeuille
  bridges/live.py        veille temps réel : squawk FinancialJuice + Walter Bloomberg (t.me/s, 20 s), presse du Hub,
                         calendrier économique TradingView (60 s) ; /api/live/feed, /api/live/calendar, MCP live_feed /
                         economic_calendar ; page Recherche › Temps réel et rail du Desk
  edge.py                moteur Edge (docs/MOTEUR_EDGE.md) : alpha decay des jambes / paniers PropFirm et des stratégies
                         Thanos ; fenêtre OOS vierge (2026-12-07) rejouée chaque samedi dans le Strategy Tester MT5 du
                         VPS ; /api/edge*, MCP edge_status ; page Trading › Alpha & OOS
  today.py               Aujourd'hui (Dashboard) : publications qui touchent une devise exposée, plan Capitalis, points de
                         suivi échus, données périmées, alertes ; /api/today, MCP today_actions
  alerts.py              boîte d'alertes (squawk, presse, données à fort impact) relevée toutes les 30 s, statut nouvelle /
                         lue / traitée ; règles dans data/alert_rules.json (Réglages › Alertes) ; /api/alerts*, MCP alerts_inbox
  scorecard.py           bilan des analyses : thèses jugées au cours de leur terme (table price_marks, relevée chaque heure) ;
                         /api/scorecard, MCP analysis_scorecard ; page Macro › Bilan
  sentinel.py            veille Telegram des VPS : battement du Mac (30 s) vers scripts/vps_sentinel.py déployé sur Honor et
                         OVH (tâche HoracleSentinel, Tailscale :8790) ; sans Mac, la veille répond au bot ; /api/vps/sentinel*
  perso.py               Perso › Tâches (matrice d'Eisenhower, capture) et › Objectifs (objectifs mesurés, habitudes), tables
                         perso_* ; import de la base Horacle OS en lecture seule, relançable (source_ref hos:<table>:<id>,
                         une ligne modifiée ici garde la version locale) ; /api/perso/*, MCP perso_* ; tâches dans Aujourd'hui
  learn_hub.py           Learning › Apprendre : sujets d'apprentissage (pourquoi, plan, ressources, questions, notes, cartes
                         à révision espacée), tables learn_* ; import Anki et curriculum quant de Horacle OS en lecture
                         seule ; /api/learn*, MCP learn_* ; cartes dues dans Aujourd'hui (learning.py reste PolyGlot)
  settings.py            Réglages › Variables : liste fermée de variables (créneaux, intervalles, fenêtres) réglables
                         à chaud depuis l'UI, écrites dans data/settings.json ; /api/settings
  freshness.py           garde de fraîcheur (Hub /api/status + Research) toutes les 5 min : log ERROR [STALE] avec où
                         corriger, journal, notification macOS, pastille de la ligne d'état, blocage du desk ; /api/freshness, MCP freshness_status
  analysis_engine.py     moteur d'analyse : carte causale + fiche (sans prix) ; maillons vivants liés aux faits du Hub,
                         tenu / rompu / inconnu, alerte quand un maillon casse (15 min) ; analyse → thèse macro ;
                         /api/maps/{id}/live|context|thesis, /api/analysis/*, MCP analysis_* ; onglet Macro › Analyse
  evidence.py            preuves d'une analyse (fait daté + interprétation, façon Hawkline) : recherche Research + mémoire,
                         rangement LLM, retenues → registre POUR / CONTRE ; /api/maps/{id}/evidence, MCP analysis_evidence ;
                         confiance et risque : analysis_engine.assess (docs/CONFIANCE_RISQUE.md), MCP analysis_score
  memory.py              mémoire : briefs du Hub et lectures BC en passages vectorisés (Ollama qwen3-embedding), relus par
                         similarité ; semaine de briefs pour la routine du samedi (docs/ROUTINE_HEBDO.md) ; MCP memory_search, briefs_week
  cb_watch.py            banques centrales lues dès parution (texte intégral Research, LLM local via llm.py) : décision, ton,
                         inflexion, points clés ; alerte + mémoire ; /api/cb/*, MCP cb_reads ; onglet Macro › Briefs et BC
  analyses.py            mémoire des analyses macro (méthode : docs/macroanalysis.md) : enregistrement, fil par instrument,
                         points de suivi ; routes /api/analyses*, outils MCP analysis_memory / analysis_save / analysis_list ;
                         daily et weekly macro : /api/macro/{daily|weekly}, MCP macro_note,
                         position du jour recalculée à chaque analyse ; articles Research : /api/research/articles?format=csv
  main.py                FastAPI : /api/* + UI statique
  mcp_server.py          serveur MCP stdio (client mince de l'API)
web/                     index.html, style.css, app.js : sans build, vanilla JS ; paysages des tuiles
                         générés en SVG (photo facultative : web/landscapes/<projet>.jpg)
design/horacle-ui/       charte commune de l'écosystème (horacle.css, horacle.js, README, démo /ui/demo.html)
```

Échantillonnage de santé toutes les 60 s (historique 7 jours, bande 24 h dans l'UI).
