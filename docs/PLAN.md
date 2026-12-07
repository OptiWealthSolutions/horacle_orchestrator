# Plan — Horacle Orchestrator

## Vision

Un seul endroit pour voir si l'écosystème tourne, l'allumer ou l'éteindre, et lire chaque matin ce qui a bougé :
recherche publiée, stratégies testées, avancement des projets, journée d'apprentissage.

## v0.1 — livré (2026-11-25)

- Registre `services.toml` : 5 projets, 10 services (process, launchd, app).
- Santé : port TCP, HTTP, état launchd, process d'app ; échantillon toutes les 60 s, historique 7 j, bande 24 h.
- Contrôle : démarrer / arrêter / redémarrer par service et par projet ; transitions visibles ; journal SQLite.
- Vues : Écosystème, Digest, Thanos, PropFirm Lab, Horacle Hub, Research Platform, Horacle OS, Journal (+ logs).
- Hub : liste des modèles, statut de cache, « Rafraîchir » par modèle et global, daily macro.
- Research : stats, santé des sources, sentiment par bloc, impact 24 h, publications institutionnelles, arXiv q-fin
  (PDF), agenda, bouton d'ingestion.
- Digest quotidien : auto à 07:00, archivé en SQLite et en Markdown (`data/digests/`).
- Serveur MCP `horacle-orchestrator` + câblage des MCP Hub / Research.

## v0.2 — livré (2026-11-25)

- Apply Tracker intégré (registre, pont, vue, digest).
- Vue Dashboard : grille de tuiles façon OS, interrupteur on/off par serveur, faits clés par projet (`/api/facts`).
- Service launchd `io.horacle.orchestrator` (`scripts/orchestrator_service.sh`) : démarre au login, relancé s'il tombe, n'emporte pas les serveurs enfants.

## v0.3 — livré (2026-11-25)

- Rôles de service (`role` : ui, api, app, tool, dev, job). Une tuile par projet ; son interrupteur pilote le cœur
  (ui + api + app) via `POST /api/projects/{id}/{action}?scope=core`. Les serveurs de dev ne sont jamais pilotés en groupe.
- Tuiles illustrées par des paysages en couleur générés en SVG (`landscape()` dans `web/app.js`), photo facultative dans `web/landscapes/` ; les captures Chrome headless (`shots.py`) sont retirées (v0.7, coût CPU)
  si le service tourne, bouton « Capture » par tuile ; icône de l'app pour Horacle OS.
- Thanos : les 3 meilleurs Sharpe du ledger (meilleur run par stratégie × actif) et du dernier lot, en cartes.
- PropFirm : plan d'achat le plus récent, paniers live A/B, attentes Monte-Carlo, portefeuilles enregistrés
  (`/api/proplab/baskets`, lus dans `docs/` et `research/portefeuilles/`, tels quels).

## v0.4 — charte Horacle UI (2026-11-25)

- Source unique `design/horacle-ui/` : `horacle.css` (jetons `--ho-*`, composants `ho-`), `horacle.js` (barre
  d'écosystème commune), `README.md` (charte), `demo.html` (servie à `/ui/demo.html`).
- Appliquée, à la demande de l'utilisateur, à Research Platform, Apply Tracker, Thanos et PropFirm Hub (passé du thème
  sombre au noir sur blanc). Horacle Hub volontairement non touché pour l'instant.
- Chaque projet garde une copie exacte ; `scripts/design_sync.sh check|push`. Commits sur une branche `feature/horacle-ui`
  dans chaque dépôt (non poussée) : Research Platform et Apply Tracker y sont basculés ; Thanos (base `develop`) et PropFirm
  (base `live-ftmo-horaclepf`) restent sur leur branche, la modification y est encore non committée.

## v0.5 — sauvegardes quotidiennes (2026-11-25)

- `orchestrator/backups.py` : 7 bases (`[[database]]` dans `services.toml`) copiées en lecture seule par l'API de
  sauvegarde SQLite, vérifiées (`quick_check`), compressées, 7 jours gardés (≈ 5 Mo/jour). Auto à partir de 03:00,
  `POST /api/backups/run`, carte dans Journal, statistique sur le Dashboard, outil MCP `backups_status`.
- Restauration testée (nombre de lignes identique table par table) ; restauration réelle manuelle (README).

## v0.6 — PropFirm sur le banc seul, branches et journal des agents (2026-11-26)

- **PropFirm Research Lab = le banc de test (:8830)**. Le Prop Hub (:8815, `proplab-app`) est retiré du registre à la
  demande de l'utilisateur (bogué, non viable). Le banc est le service `ui` du projet ; son interface s'appelle
  « PropFirm Research Lab » et porte la charte. Vue : recommandation, 6 paniers mesurés (IS 1 an, OOS 3 / 6 mois,
  Sharpe par année, courbe), plan d'achat 1 500 €, catalogue. Banc éteint : dernière lecture
  (`data/cache/proplab_banc.json`), avec son âge.
- **Branche servie** par projet (`[[project]] branch / flow`). `orchestrator/drift.py` relève les écarts : mauvaise
  branche dans le checkout principal, base suivie par git, retard sur l'amont, travail hors branche servie, serveur
  lancé avant la dernière modification de son code (relance), chemins et ports. Badge sur chaque tuile.
- **Journal** (`orchestrator/changes.py`) : `git log --branches` de chaque dépôt toutes les 5 min, agent déduit du
  trailer `Co-Authored-By`, notes des agents (`POST /api/changes/note`, MCP `log_change`). **`ECOSYSTEM.md`** (racine)
  régénéré : règles communes, projets, écarts, journal 14 jours. Vue **Code**.
- **Bloc agents** (`scripts/agent_rules.py push`) à la fin de CLAUDE.md / GEMINI.md des 6 dépôts (créés pour
  Research Platform et Apply Tracker) : branche servie, worktree pour les chantiers, ports, relance par l'orchestrateur,
  notes. Non committé dans les dépôts.

## v0.7 — salle de marché : Track Record et feuille de route (2026-11-27)

- Feuille de route de l'écosystème par axe : `docs/FEUILLE_DE_ROUTE.md` ; journal : `docs/MISES_A_JOUR.md`.
- Projet **Track Record** (`~/Projets/Horacle Track Record`, dépôt privé) : reporter MT5 lecture seule sur le VPS,
  Syncthing vers le Mac, API :8840. Vue **Live** (comptes, règles prop firm, stratégies en live, détail).
- Orchestrateur versionné par git (local).

## Prochaines étapes proposées (à valider)

| # | Idée | Pourquoi | Coût |
|---|---|---|---|
| 2 | **Notification macOS** quand un service passe `down` (osascript `display notification`) | savoir qu'une panne arrive sans regarder la page | faible |
| 3 | **Digest par e-mail / Slack** à 07:05 | lire le digest au réveil | moyen (SMTP ou connecteur) |
| 4 | **Écriture vers Horacle OS par une API de l'app** (pas en SQL direct) : créer une tâche depuis un papier, logguer un créneau « Research » | « alimenter la base » sans risquer une migration | moyen, côté Swift |
| 5 | **Lien papier → hypothèse Thanos** : depuis un papier Research, pré-remplir `thanos notebook Hxxx` | boucler recherche → hypothèse | moyen |
| 6 | **Santé des données** : âge du cache yfinance du Hub, dernier export MT5 du Prop Lab, dernier run Thanos | une app « en ligne » peut servir des données mortes | faible |
| 7 | **Thème sombre** suivant `prefers-color-scheme` (mêmes règles, tokens inversés) | travail de nuit | faible |
| 8 | **Ports réservés** : détection de conflit avant démarrage (ex. 8002 pris par apply_tracker) | éviter un démarrage qui échoue en silence | faible |

## Constats faits pendant la construction (2026-11-25)

- **Research Platform : `research.db` perdue le 2026-11-25.** Cause : `research.db` était suivie par git sur `main`
  et ignorée sur `models-macro-integration`. Un `git checkout main` (agent Antigravity, 21:09:34) a écrasé la base vivante
  (≈ 61 Mo) par l'ancien blob suivi, puis le fast-forward l'a supprimée. L'API a servi l'inode supprimé jusqu'à son
  arrêt à 21:27:48 ; l'ingestion a recréé une base vide. Seul reste : le blob git c9f5d9a (23 juin, 855 papiers).
  La base se reconstruit par l'ingestion (1 611 papiers à 21:50). `.gitignore` l'exclut désormais. Restauration
  éventuelle : session Research Platform (règle 1).
- **`Horacle Hub/.mcp.json` pointe vers `~/Projets/Models-Macro`**, qui n'existe plus. Les serveurs MCP sont dans
  `Horacle Hub/src/{horacle_mcp,research_mcp}` ; le `.mcp.json` de l'orchestrateur utilise ces chemins.

## Journal des modifications

- 2026-11-25 — v0.1 (Claude Code).
- 2026-11-25 — v0.2 : Apply Tracker + Dashboard (Claude Code).
- 2026-11-25 — v0.3 à v0.5 : rôles, captures, charte Horacle UI, sauvegardes (Claude Code).
- 2026-11-26 — v0.6 : PropFirm sur le banc seul, contrôle des branches, journal des agents, ECOSYSTEM.md (Claude Code).
- 2026-11-26 — Charte Horacle UI : barre d'écosystème `.ho-eco` et en-têtes/onglets des interfaces rendus fixes au scroll (`position: sticky` empilé sous `--ho-eco-h` + `--ho-header-h` mesuré par `horacle.js`), diffusé via `design_sync.sh push` (Gemini).
- 2026-11-26 — Règles agents (`instructions.md`, `scripts/agent_rules.py`, `orchestrator/changes.py`) : ajout du rappel conseillé de commit + `git push` GitHub en fin de journée / fin de chantier, diffusé aux `CLAUDE.md`/`GEMINI.md` de l'écosystème via `agent_rules.py push` (Gemini).
- 2026-11-27 — Charte Horacle UI (`horacle.css`, `horacle.js`) : suppression des `max-width` fixes sur Thanos (1600 px) et PropFirm Research Lab (1440 px) via `data-ho-app` pour exploiter toute la largeur sur écrans 2.7K+ et ajout de points de rupture responsive jusqu'à mobile, diffusé via `design_sync.sh push` (Gemini).
- 2026-11-27 — Navbar écosystème épaissie (`--ho-eco-h: 42px`, `14px`), lien `Dashboard` ajouté dans `.ho-eco`, vue Dashboard de l'Orchestrator passée en pleine largeur responsive (`web/style.css`), correction du bug `P.deployed is undefined` dans la vue Digest (`web/app.js`), et diffusion/commit vers les dépôts projets (Gemini).
- 2026-12-01 — Chantier parallèle en lecture seule sur worktrees (`docs/profil-incidents-bc-roadmap` et `test/bridges`) : profil CPU 10 min de `io.horacle.orchestrator` et propositions chiffrées (`docs/PROFIL_CPU.md`), diagnostic du retrait launchd du 30/11 17 h 03 (`docs/INCIDENTS.md`), calendrier officiel 2027 des banques centrales G10 (`docs/CALENDRIER_BC_2027.md`), mise à jour de `docs/FEUILLE_DE_ROUTE.md` (doctrine v0.5, daily/weekly, garde de fraîcheur, actualisation, CSV), et tests sur serveur simulé pour `hub.data_tiers`, `hub.refresh_tier` et `research.articles_csv` (`tests/test_bridges.py`, `test/bridges`) (Gemini).
- 2026-12-01 — Pont SSH VPS Nord ↔ Mac (`feature/vps-bridge`) : ajout du module `orchestrator/vps.py` (config sécurisée `0o600` hors ligne par défaut, générateur `.ini` Strategy Tester MT5, 8 profils de délégation, tunnels SSH `ssh -N -L`, parseurs XML/HTML MT5 / JSON / CSV), tables SQLite `vps_jobs` & `vps_tunnels`, pont `orchestrator/bridges/vps.py`, routes `/api/vps*`, outils MCP `vps_*`, nouvel onglet UI **VPS** (Connexion & Tunnels, Backtest MT5, Tâches déléguées, Résultats & Logs + import local), `docs/VPS_BRIDGE.md` et `tests/test_vps.py` (Antigravity).
- 2026-12-02 — Explorateur de fichiers VPS & transfert Mac ↔ VPS (`feature/vps-bridge`) : ajout dans `orchestrator/vps.py`, `main.py`, `mcp_server.py` et l'onglet **VPS › Explorateur & Transfert SSH** (`web/app.js`, `web/style.css`) de la navigation distante via SSH (PowerShell `-EncodedCommand` / Linux), envoi de fichiers Mac → VPS par SCP (glisser-déposer ou chemin local), téléchargement, aperçu, import direct de rapports distants, suppression unitaire sécurisée, initialisation workspace/MT5 (`/api/vps/bootstrap`) et liste des processus MT5/Python (`/api/vps/processes`) (Antigravity).
- 2026-12-02 — Suivi automatique d'activité, Temps d'écran Mac/iPhone, GitHub & Rendement (`feature/vps-bridge`) : pourquoi : dépasser le check-in manuel toutes les 30 min (souvent manqué hors-Mac) et savoir exactement combien de temps a été alloué à chaque projet et quel résultat concret a été produit. Changé : tables SQLite `activity_samples`, `activity_gaps`, `activity_rules`, `screentime_sync`, `github_cache` (`orchestrator/store.py`) ; lecteur lecture seule `knowledgeC.db` (Mac) + Biome `App.InFocus/remote` SEGB v2 (iPhone/Apple Watch) (`orchestrator/screentime.py`) ; suivi Git local + GitHub `gh` CLI (`orchestrator/github_tracker.py`) ; moteur d'attribution contextuelle Git + sessions Claude JSONL + domaines sûrs Zen Browser sans stockage/exposition d'URL personnelle (`orchestrator/context_engine.py`) ; capteur continu Mac (`lsappinfo` + `osascript` avec repli + `ioreg`), détection de retour d'absence avec suggestion agenda `horacle.db` RO, `work_summary` & `topics` par projet (`orchestrator/activity.py`, `bridges/activity.py`, `_activity_loop`, `/api/activity*`, MCP `activity_*`) ; vue **Perso › Productivité & Rendement** (`web/app.js`, `web/style.css`), brief `docs/briefs/OS_disable_popups.md` et `tests/test_activity.py` (Gemini).
- 2026-12-02 — Correctif lancement & arrêt `capitalis-web` (`fix/capitalis-web-launch`) : pourquoi : `_spawn` joignait aveuglément `cmd[0]` sans `/` à `cwd` (échec `exécutable introuvable : .../frontend/npm`), et Next.js 14 réécrit `process.title` en `next-server (v14.2.35)` sur le process qui écoute `:3002`, empêchant `match = "next dev --port 3002"` de le reconnaître à l'arrêt/redémarrage. Changé : `_resolve_exe` dans `orchestrator/control.py` aligné sur `drift.py` (absolu, relatif à `cwd`, ou `shutil.which` sur `PATH`), `_owned_pids` vérifie la chaîne parente (`ppid`) des PID en écoute si `process.title` a été réécrit, `services.toml` pointe `capitalis-web` directement sur `node_modules/.bin/next dev --port 3002`, tests dans `tests/test_core.py` (Gemini).
- 2026-12-02 — Correctif URL Swagger `capitalis-api` (`fix/capitalis-docs-url`) : pourquoi : `services.toml` ouvrait `http://127.0.0.1:8003/docs` (404) au lieu de `/api/docs` (200) exposé par le backend Capitalis. Changé : `open = "http://127.0.0.1:8003/api/docs"` dans `services.toml` (Gemini).
- 2026-12-02 — Cron Python positions MT5 VPS + notification Orchestrator : pourquoi : surveiller automatiquement toutes les 60 s les positions ouvertes sur le VPS Honor sans polluer MT5 et alerter dans l'interface et par notification macOS à chaque ouverture. Changé : `orchestrator/vps_positions.py` (`check`, `state`, sonde SSH vers `C:\HoracleVPS\scripts\mt5_positions.py` via Python 3.12 + `MetaTrader5` installés sur Honor), boucle `_vps_positions_loop` et route `GET /api/vps/positions` (`orchestrator/main.py`), bannière `#vps-pos-bar` + toast `pollVpsPositions` (`web/index.html`, `web/style.css`, `web/app.js`), tests dans `tests/test_vps_positions.py` (Gemini).
- 2026-12-02 — Alertes Telegram sur le cron positions MT5 VPS : pourquoi : recevoir les notifications d'ouverture/clôture de position MT5 sur mobile/desktop via un bot Telegram. Changé : `data/vps/telegram.json` (`0o600`), `load_telegram_config` / `save_telegram_config` / `detect_telegram_chat_id` / `send_telegram` dans `orchestrator/vps_positions.py`, routes `GET|POST /api/vps/telegram` et `POST /api/vps/telegram/test` dans `orchestrator/main.py`, carte de configuration dans `web/app.js` (VPS › Connexion & Tunnels SSH), test dans `tests/test_vps_positions.py` (Gemini).
- 2026-12-02 — Watchdog MT5/SSH, commandes Telegram, bilan quotidien 22 h 15 et notif fin de backtest : pourquoi : détecter sans spam toute panne (`terminal64`, déconnexion FTMO, AutoTrading coupé, SSH injoignable), interroger MT5/Honor depuis Telegram (`/status`, `/positions`, `/vps`, `/help`), envoyer un bilan journalier à 22 h 15 et notifier la fin des jobs `mt5_backtest`/`mt5_compile`. Changé : `C:\HoracleVPS\scripts\mt5_positions.py` sur Honor (infos `terminal` + `history_deals_get` du jour), `orchestrator/vps_positions.py` (`_evaluate_watchdog`, `_maybe_send_daily_summary`, `poll_telegram_commands`, `notify_job_finished`), `_telegram_cmd_loop` dans `orchestrator/main.py`, hook dans `_run_job_bg` de `orchestrator/vps.py`, options UI dans `web/app.js` et tests dans `tests/test_vps_positions.py` (Gemini).
- 2026-12-02 — Commandes Telegram avancées (`@honorvpsbot`) : pourquoi : consultation rapide des logs MQL5, deals du jour, règles FTMO, derniers backtests, écosystème Horacle, mise en sourdine temporaire et redémarrage sécurisé de MT5 depuis Telegram. Changé : `today.deals` dans `C:\HoracleVPS\scripts\mt5_positions.py` sur Honor ; `/logs`, `/trades`, `/ftmo`, `/backtests`, `/ecosystem`, `/mute` et `/restart_mt5 CONFIRM` dans `orchestrator/vps_positions.py` ; tests dans `tests/test_vps_positions.py` (Gemini).
- 2026-12-02 — Support multi-VPS & multi-comptes MT5 (Honor + OVHCloud `100.115.89.1`, 2 × FTMO Réel 100k) : pourquoi : centraliser le statut de tous les comptes (numéro, type Réel/Démo, solde/équité, positions) dans l'onglet VPS et dans `@honorvpsbot` tout en limitant la sonde OVHCloud à 5-10 min. Changé : `scripts/mt5_positions.py` (découverte auto de toutes les instances `terminal64.exe` et `trade_mode`), `data/vps/nodes.json` + sonde `due_only` + commandes multi-comptes (`position`/`help`/`ftmo`/`trades`/`status`/`vps`) dans `orchestrator/vps_positions.py`, routes `/api/vps/nodes*` dans `orchestrator/main.py`, tableau des comptes et fiche OVHCloud (avec script RDP d'activation OpenSSH) dans `web/app.js`, tests dans `tests/test_vps_positions.py` (Gemini).
- 2026-12-02 — Rappel quotidien ApplyTracker (objectif 2-3 candidatures/jour) : pourquoi : maintenir un rythme régulier de candidatures de stage sans ouvrir ApplyTracker. Changé : `orchestrator/apply_reminder.py` (`data/apply_reminder.json`, sélection de 3 pistes prioritaires sans répétition sur 7 j, rappel matin 09 h 00 + rappel soir 18 h 00 si objectif non atteint, Telegram + macOS), boucle `_apply_reminder_loop` et routes `/api/apply/reminder*` dans `orchestrator/main.py`, commande `/apply` (`stage`) dans `orchestrator/vps_positions.py`, carte dans `VIEWS.apply` (`web/app.js`), tests dans `tests/test_apply_reminder.py` (Gemini).
- 2026-12-02 — Ciblage réaliste Europe sur le rappel ApplyTracker : pourquoi : éviter les offres US hors-zone (`Point72 NY`), le bruit bancaire retail/back-office (`Conseil clientèle`, audit, ESG, compliance), les dates hors-fenêtre (`janvier/février 2027`, `fin d'études`) et les doublons. Changé : lecture directe de `/api/offers?limit=500`, filtres `_is_offer_eligible`, bonus/malus `_adjusted_score`, déduplication et contrainte max 1 offre par entreprise/jour dans `orchestrator/apply_reminder.py` et `tests/test_apply_reminder.py` (Gemini).
- 2026-12-02 — Filtre strict date de début ≥ Mai/Juin 2027 sur ApplyTracker : pourquoi : exclure tout stage débutant en 2026 ou entre janvier et avril 2027 (`start_date`, `title`, `description`) et prioriser explicitement `Mai 2027` / `Juin 2027` (`+5`). Changé : `EARLY_START_KW`, `TARGET_START_KW`, `_is_offer_eligible`, `_adjusted_score` dans `orchestrator/apply_reminder.py`, test dans `tests/test_apply_reminder.py` (Gemini).
- 2026-12-02 — Reciblage métiers Wealth / AM / PM / Trading / Algo / Macro sur ApplyTracker : pourquoi : exclure les faux positifs IT/immobilier/middle-office (`Kering SW & HW`, `Thales radar`, `JLL`, `EUROAPI PMO`, `KLM`, `settlement`, `MOA`, `reconciliation`, `actuariat`) et prioriser Wealth Management, Asset Management, Portfolio Management, Trading, Algorithmic Trading et Macro Research. Changé : `EXCLUDED_COMPANIES`, `EXCLUDED_TITLE_KW`, `CORE_FINANCE_KW`, `TARGET_PILLARS_BOOST` dans `orchestrator/apply_reminder.py` (Gemini).
- 2026-12-02 — Ajout de 2 candidatures spontanées/jour (`/api/suggestions`, type Monterra) dans le rappel ApplyTracker : pourquoi : inclure dans le rappel quotidien et Telegram 2 boutiques Wealth/AM/Macro/Trading sans offre publiée (hors déjà suivies comme Monterra, en priorisant celles avec email direct vérifié et rotation 14 j). Changé : `_fetch_suggestions`, `_pick_spontaneous`, `spontaneous_per_day` dans `orchestrator/apply_reminder.py`, affichage dans `VIEWS.apply` (`web/app.js`) et test dans `tests/test_apply_reminder.py` (Gemini).
- 2026-12-02 — Onglet Live › Comptes live (Track Record) multi-comptes avec métriques quantitatives : pourquoi : consolider les 4 comptes réels/démo (`Fond propre Blueberry #5153484`, `FTMO Free Trial #1515472519`, `FTMO 100k #1 #510350436`, `FTMO 100k #2 #540346868`) et afficher Profit Factor, Win Rate, Sharpe, Sortino, Calmar, Max DD, Recovery Factor, VaR attendue 95%/99% et CVaR par compte et au global. Changé : option `--history` dans `scripts/mt5_positions.py` (déployée sur Honor et OVHCloud), `orchestrator/track_live.py` (`data/vps/track_history.json`, `compute_metrics`, `import_statement`), routes `/api/track/live*` dans `orchestrator/main.py`, refonte `VIEWS.track` dans `web/app.js` et tests dans `tests/test_track_live.py` (Gemini).
- 2026-12-02 — Mode H24 capot fermé sur Honor + sonde thermique `@honorvpsbot` : pourquoi : empêcher Windows 11 Modern Standby S0 de mettre Honor en veille ou couper le Wi-Fi à la fermeture du capot et surveiller la température CPU/SSD capot fermé. Changé sur Honor (`100.72.135.100`) : `powercfg` (`LIDACTION=0`, `STANDBYIDLE=0`, `HIBERNATEIDLE=0`, `UNATTENDSLEEP=0`, `HYBRIDSLEEP=0`, `CONNECTIVITYINSTANDBY=1`, Wi-Fi `PnPCapabilities=24`, écran `5 min`), tâche planifiée `HoracleKeepAwake` (`C:\HoracleVPS\scripts\keep_awake.py` via `pythonw.exe` appelant `SetThreadExecutionState`), installation de `LibreHardwareMonitor` + `PawnIO`. Changé dans le dépôt : `scripts/vps_health.ps1` (déployé sur Honor et OVHCloud), `_health_remote_cmd` & `_auto_deploy_health_script` dans `orchestrator/vps.py`, commande `/temp` (`temperature`), affichage thermique dans `/vps` & `/status`, watchdog thermique (`>= 88 °C` CPU / `>= 75 °C` SSD) dans `orchestrator/vps_positions.py`, tests dans `tests/test_vps_positions.py` (Gemini).
- 2026-12-02 — Onglet **Learning › PolyGlot** (hub évolutif relié à Productivité & Apply Tracker) : pourquoi : offrir de nouveaux sujets (24 sujets macro/quant/géopolitique/sciences + découverte illimitée via API Wikipédia FR/EN/ES + ajout perso) directement dans Horacle Orchestrator sans toucher à `horacle.db`. Changé : tables `polyglot_articles`, `polyglot_evaluations`, `polyglot_vocab` (`orchestrator/store.py`), module `orchestrator/learning.py` (SRS J+7→365, aperçu Wikipédia, prompts IA sparring EN/ES, liens Productivité/Apply Tracker), routes `/api/learning/polyglot*` (`orchestrator/main.py`), section **Learning** (`design/horacle-ui/horacle.js`, `web/app.js`, `web/style.css`) et `tests/test_learning.py` (Gemini).
- 2026-12-02 — Navbar écosystème avec menus déroulants `Trading` & `Account` : pourquoi : regrouper la barre supérieure sans perdre d'accès directs (`Trading` → `PropFirm` + `Stratégies` ; `Account` → `VPS` + `Live`). Changé : `ITEMS`, gestion hover/clic + menus fixes anti-overflow dans `design/horacle-ui/horacle.js` et styles `.ho-dd*` dans `design/horacle-ui/horacle.css` (Gemini).
- 2026-12-02 — Résilience lien OVHCloud & correctifs `track_live` / `vps_positions` : pourquoi : sur OVHCloud (`100.115.89.1`), un timeout SSH transitoire (10 s) pendant un re-handshake WireGuard/DERP bloquait la sonde OVH pendant 300 s, `track_live._sync_from_vps()` écrasait ensuite `online=True` en `False` à cause du cache périmé de `vps_positions`, le bouton « Tester SSH OVHCloud » ne rafraîchissait pas le tableau, et `ovh_setup_command()` n'activait pas Tailscale `--unattended` (déconnexion lors de fermeture de session RDP/Windows App). Changé : `orchestrator/track_live.py`, `orchestrator/vps_positions.py` (retry 60 s si nœud en échec, `connect_timeout=20` sur OVH, `--unattended` + anti-veille/RDP dans `ovh_setup_command()`), `data/vps/nodes.json`, `web/app.js`, tests dans `tests/test_track_live.py` & `tests/test_vps_positions.py` (Gemini).
- 2026-12-07 — Support complet de Brave Browser dans le suivi d'activité & productivité : pourquoi : le passage de Zen Browser (`app.zen-browser.zen`) à Brave (`com.brave.Browser`) laissait toutes les sessions Brave en `unclassified` (notamment quand les titres de fenêtres ne sont pas lus) et affichait `Browser` dans Temps d'écran. Changé : `com.brave.Browser` ajouté dans `IOS_AND_MAC_BUNDLE_LABELS` (`orchestrator/screentime.py`) et `BROWSER_BUNDLES` (`orchestrator/context_engine.py`), lecture lecture seule des historiques Chromium `History` de Brave (`brave_context`, époch WebKit, fusion avec Zen via `browser` + filtrage des schémas internes `brave://`, `about:`, etc.), consommation des sujets navigateurs fusionnés dans `orchestrator/activity.py`, placeholder UI dans `web/app.js`, et test dédié dans `tests/test_activity.py` (Gemini).
- 2026-12-07 — Volets dépliables multi-comptes dans **Trading › Comptes live** (`VIEWS.track`) : pourquoi : le détail n'était affiché que pour un seul compte à la fois (par défaut FTMO Free Trial 200k), masquant les deux comptes FTMO réels (`FTMO 100k #1` et `FTMO 100k #2`). Changé : `liveAccountVoletHtml` et `renderLiveAccountVolets` (`web/app.js`, styles `.tr-volet*` dans `web/style.css`) affichent désormais chacun des comptes FTMO (`FTMO 100k #1`, `FTMO 100k #2`, `FTMO Free Trial (200k)`, plus `Fond propre (Blueberry)` si actif/sélectionné) sous forme de volet `<details class="card tr-volet">` replié par défaut pour économiser la place, avec le nom du compte en titre et les métriques clés en en-tête, mémorisation de l'état ouvert/fermé dans `localStorage` (`horacle.trackVolets`) et ouverture automatique au clic depuis le tableau récapitulatif (Gemini).
