# Horacle Orchestrator — instructions communes aux agents

Ce fichier est le **noyau partagé** : `CLAUDE.md` et `GEMINI.md` l'importent. Tout agent (Claude Code, Gemini,
Antigravity, Codex) le lit en début de session. Éditer ici, pas dans les copies.

## 1. Ce qu'est ce dépôt

Le cockpit local de l'écosystème Horacle. Il **orchestre** sans rien posséder :

| Projet | Dossier | Services | Pont |
|---|---|---|---|
| Thanos | `~/Projets/Thanos` | UI Dash :8050 (process) | fichiers : `strategies/`, `knowledge/hypotheses/`, `runs/ledger.jsonl` |
| PropFirm Research Lab | `~/Projets/propfirm research hub` | banc :8830 (process, `tools/banc.py`) ; le Prop Hub :8815 est abandonné | HTTP banc `/api/catalogue`, `/api/paniers` (cache `data/cache/proplab_banc.json`), `research/banc/*.json` |
| Horacle Hub | `~/Projets/Horacle Hub` | API+UI :8000 (launchd `io.horacle.hub`), jobs TradingView / M3v4 | HTTP `/api/models`, `/api/status`, `/api/refresh`, `/api/daily_digest` |
| Research Platform | `~/Projets/Research Platform` | API+MCP :8001, web :3001, ingestion (launchd `io.optiwealth.research.*`) | HTTP `/mcp/*` (voir son `MCP_DOCUMENTATION.md`) |
| Apply Tracker | `~/Documents/apply_tracker_H` | API+UI :8002, front Vite :5173 (process) | HTTP `/api/analytics`, `/api/digest`, `/api/applications` |
| Track Record | `~/Projets/Horacle Track Record` | API :8840 (process, `htr serve`) | HTTP `/api/status`, `/api/accounts/{login}`, `/api/strategies` ; relevés MT5 du VPS par Syncthing |
| Horacle OS | `~/Projets/horacle_ecosystem` | app macOS `Horacle OS.app` | SQLite `~/Library/Application Support/Horacle OS/horacle.db` en **lecture seule** |

L'orchestrateur tourne sur **http://127.0.0.1:8700**, en service launchd `io.horacle.orchestrator` (RunAtLoad,
KeepAlive, AbandonProcessGroup : le redémarrer ne tue pas les serveurs qu'il a lancés). Après une modification du
code : `./start.sh` (redémarre le service) ou `scripts/orchestrator_service.sh restart`.

## 2. Règles non négociables

1. **Le code de l'orchestrateur ne modifie pas les autres dépôts ; un agent le peut, dans le bon cadre.** À
   l'exécution, l'orchestrateur lit (fichiers, HTTP, SQLite `mode=ro`) et déclenche uniquement les actions que leurs
   API exposent (refresh d'un modèle du Hub, ingestion Research). Un agent a le droit de modifier un autre dépôt
   (code ou documents) quand le travail l'exige, à trois conditions : une session (discussion) dédiée à ce dépôt,
   dans **son** git et sur une branche selon **sa** règle de branches, en suivant **ses** règles (son `CLAUDE.md`).
   Décision de l'utilisateur du 2026-12-05.
2. **`services.toml` est la seule source des commandes.** Aucune commande shell construite à partir d'une requête.
   Ajouter un service = ajouter un bloc `[[service]]` (voir le skill `orchestrator-service`).
3. **launchd d'abord.** Un service sous launchd (`KeepAlive`) se pilote par `launchctl` (bootout / bootstrap /
   kickstart), jamais par `kill` : launchd le relancerait aussitôt.
4. **Arrêter un process = seulement le sien.** On ne tue qu'un PID qui écoute sur le port déclaré **et** dont la
   ligne de commande contient `match`. Jamais `kill -9` sur un port à l'aveugle.
5. **Boucle locale uniquement sur le Mac.** Tout écoute sur 127.0.0.1. Seule exception, hors du Mac : la veille des VPS
   (`scripts/vps_sentinel.py`) écoute sur l'adresse Tailscale du VPS, derrière un jeton, et sert la page mobile en
   lecture seule (`/m`, lien de lecture distinct du jeton entre nœuds). Les écritures (POST) venant d'une autre origine
   navigateur sont refusées (CSRF). Pas d'authentification à ajouter tant que l'on reste en local.
6. **Bases des autres projets : jamais d'écriture, jamais de restauration automatique.** Les sauvegardes les lisent
   en `mode=ro` ; restaurer se fait à la main, application arrêtée (README). **Base Horacle OS : jamais d'écriture.** L'app Swift possède le schéma (migrations versionnées). Pour alimenter
   des données, passer par l'app ou par une API que l'app exposerait.
7. **Aucun chiffre inventé.** L'UI affiche les chiffres tels que les projets les produisent (ledger Thanos, CSV du
   Prop Lab, API Hub/Research). Pas de recalcul, pas de requalification d'une stratégie.
8. **Un pont ne lève jamais.** Il renvoie `{"ok": false, "error": ...}` et l'UI dit ce qui manque.

## 2 bis. Doctrine d'Horacle Capital : trois documents, et aucun autre

Toute règle de décision d'investissement ou de trading vit dans trois documents, et seulement là :
`docs/DOCTRINE_GENERALE.md` (périmètre, objectifs, risque, gouvernance ; elle prime), `docs/DOCTRINE_TRADING.md`
(analyse macro et des marchés, daily et weekly, thèses, desk, stratégies systématiques, prop firms) et
`docs/DOCTRINE_INVESTISSEMENT.md` (comptes IBKR, Socle, notes actions). Un agent ne cherche pas de règle ailleurs
(ni dans un autre dépôt, ni dans un prompt, ni dans un runbook) ; si la doctrine ne tranche pas, il demande à Léo.
Les runbooks (`docs/RUNBOOK_MACRO.md`, `docs/VEILLE_ENTREPRISES.md`) sont des procédures sans règle de décision.

## 2 ter. Équipe d'agents spécialisés du desk (`agents/`)

Les agents spécialisés du Desk Horacle Capital vivent dans `agents/<slug>.md` (index dans `agents/README.md`,
symlinks `.claude/agents/*.md` pour Claude Code). Ils appliquent les trois doctrines et ne créent jamais de règle
de décision (**G-3**, **G-4**).

Ils appliquent la hiérarchie de preuve de la doctrine de trading (v0.5, §3) : seul le niveau 1 apporte des valeurs
testées (Edge Finder v2.1 / DV3 : biais des devises G8 à 21 jours, cité sans veto, seuil ni sens exigé ; M3 v4 :
repricing des 2 ans ; entrée au marché) ; COT, foule,
saisonnalité, carry et momentum sont du contexte, sans poids ni veto ; une thèse est une chaîne causale tracée dans
une carte (`causal_map_*`), jugée sur son maillon le plus faible.

| Pôle | Agent (`slug`) | Mission & outils |
|---|---|---|
| A. Renseignement & Macro | `researcher` | Avis de Léo (`morning_brief`), fraîcheur, Research Platform en texte intégral, Live squawk/agenda (fiches étape A, sans verdict) |
| A. Renseignement & Macro | `macro-researcher` | Chaînes du jour dans les cartes causales, Daily/Weekly (`T-29`/`T-30`), cycle `these_macro`, quadrant Gave |
| A. Renseignement & Macro | `central-banks-specialist` | Fonctions de réaction des 8 BC G10 (`T-16`), pricing 2 ans / Polymarket, M3 v4 ; maillons « banque → taux » |
| B. Classes d'actifs | `fx-rates-specialist` | Chaîne jusqu'au meilleur cross FX G10, valeurs Edge Finder citées (`T-24`), contexte (carry, positionnement) sans poids |
| B. Classes d'actifs | `commodities-specialist` | Physique EIA/Cushing, structure `F1-F12`, logistique Ormuz/Fujairah, or et taux réels ; pas de niveau 1 directionnel |
| B. Classes d'actifs | `equities-indices-specialist` | Indices trading (chaînes, sans niveau 1) et Actions IBKR M/C (`DOCTRINE_INVESTISSEMENT.md` §8–§9) |
| C. Structuration & Quant | `technical-execution-strategist` | Fiche ticker `PRENDRE`/`ATTENDRE`, niveaux (`entry`, `stop`, `tp1`, `tp2`) : entrée au marché, veto catalyseur 2 h, stop 2,5 ATR non prouvé |
| C. Structuration & Quant | `quant-systematic-analyst` | Registre du niveau 1 (`T-65`, `T-66`), Edge Engine (`T-55`), OOS vierge (`T-56`), audit Thanos & Prop Lab (`DSR >= 0,95`, `PBO < 0,2`) |
| D. Contradiction & Risque | `contradicteur` | **Modèle distinct obligatoire (`T-26`)**, lecture seule isolée : six points `T-31 bis`, grille des chaînes `T-27` (seuil 70), double comptage, pré-mortem |
| D. Contradiction & Risque | `risk-portfolio-analyst` | Contrôle FTMO réels (`#510350436`, `#540346868`), Compte FX `8 200 €`, IBKR M/C, exposition nette |

**Qui appeler selon le besoin :**

- **Daily / Weekly Macro** : avis de Léo (`morning_brief`, sans eux pas de daily, `T-70`) → `researcher` + `central-banks-specialist` + (`commodities-specialist` / `equities-indices-specialist` selon actualité) → `macro-researcher` → `contradicteur` (`T-31 bis`).
- **Nouvelle thèse macro (`these_macro`)** : `central-banks-specialist` ou `commodities-specialist` → `macro-researcher` → `contradicteur` (`>= 70/100`, `T-28`).
- **Thèse macro → Trade exécutable (`A_ANALYSER` → `PRENDRE` / `ATTENDRE`)** : spécialiste classe (`fx-rates-specialist` / `commodities-specialist` / `equities-indices-specialist`) → `technical-execution-strategist` → `risk-portfolio-analyst` → `contradicteur` (`>= 70/100`, `T-28`).
- **Note Action ou arbitrage IBKR M/C (`Capitalis`)** : `researcher` + `equities-indices-specialist` → `macro-researcher` (Gave §4) → `risk-portfolio-analyst` → `contradicteur` (§18).
- **Niveau 1 / Revue PropFirm FTMO / Stratégies MT5 / Alpha Decay** : `quant-systematic-analyst` + `risk-portfolio-analyst`.
- **Audit Risque / Exposition nette / Taille avant ordre** : `risk-portfolio-analyst`.
- **Rédaction (`T-15` à `T-20`)** : chaque thème s'écrit comme sa chaîne (moteur → lecture au-delà du titre → déjà pricé → scénario alternatif et véhicule), un ou deux chiffres par phrase, le niveau de preuve des maillons qui portent la conclusion est dit.

## 3. Architecture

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
                         desk.py : doctrine de trading (docs/DOCTRINE_TRADING.md, partie C et bloc toml) appliquée au Hub et à Research ; journal manuel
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
  analyses.py            mémoire des analyses macro (docs/DOCTRINE_TRADING.md §13) : enregistrement, fil par instrument,
                         points de suivi ; routes /api/analyses*, outils MCP analysis_memory / analysis_save / analysis_list ;
                         daily et weekly macro (doctrine de trading §12, docs/RUNBOOK_MACRO.md) : /api/macro/{daily|weekly}, MCP macro_note,
                         position du jour recalculée à chaque analyse ; articles Research : /api/research/articles?format=csv
  main.py                FastAPI : /api/* + UI statique
  mcp_server.py          serveur MCP stdio (client mince de l'API)
web/                     index.html, style.css, app.js : sans build, vanilla JS ; paysages des tuiles
                         générés en SVG (photo facultative : web/landscapes/<projet>.jpg)
design/horacle-ui/       charte commune de l'écosystème (horacle.css, horacle.js, README, démo /ui/demo.html)
```

Échantillonnage de santé toutes les 60 s (historique 7 jours, bande 24 h dans l'UI).

## 4. Design (voir `DESIGN.md` et `design/horacle-ui/README.md`)

La charte **Horacle UI** est la source commune : chaque projet (Thanos, PropFirm Research Lab, Research Platform, Apply
Tracker) en garde une copie exacte, diffusée par `scripts/design_sync.sh push` à la demande de l'utilisateur. On ne
modifie jamais une copie dans un projet : on modifie la source ici, puis on recopie.


Même langage que Thanos : noir sur blanc, police système Apple (`-apple-system`, SF Mono pour le code), **angles
droits partout**, cartes à filet `#e5e5e5`, titres de section en capitales 11 px. Couleur = signal : bleu positif,
rouge négatif ou panne, ambre dégradé. Pas d'ombre, pas de dégradé, pas d'arrondi, pas d'emoji.

## 5. Commandes

```bash
uv sync --all-extras          # dépendances (Python 3.12)
./start.sh                    # serveur en tâche de fond → http://127.0.0.1:8700
./start.sh --fg               # premier plan (débogage)
./kill.sh                     # arrêt de l'orchestrateur seul
scripts/orchestrator_service.sh install|restart|status|uninstall   # service launchd io.horacle.orchestrator
scripts/refresh_job.sh install|status|uninstall                    # agent launchd io.horacle.refresh (07:00, 12:00, 20:00)
uv run pytest -q              # tests (registre, store, sécurité des actions)
uv run ruff check .
```

## 6. Branches, ports et journal des agents (tous les projets)

- **`ECOSYSTEM.md`** (racine, généré toutes les 5 min et à chaque note, jamais édité à la main) : règles communes,
  branche servie / actuelle et services de chaque projet, écarts, journal des 14 derniers jours. Vue **Code** de l'UI.
- **Branche servie** = `branch` du `[[project]]` dans `services.toml` ; `flow` = règle de branches. Les changer là.
- **Bloc agents** : `uv run python scripts/agent_rules.py check|push` écrit un bloc balisé
  `HORACLE-ECOSYSTEM` à la fin du `CLAUDE.md` / `GEMINI.md` (/ `AGENTS.md`) de chaque dépôt. C'est la seule écriture
  de l'orchestrateur dans les autres dépôts (à la demande de l'utilisateur) ; seul le contenu entre les balises change.
  Relancer `push` après une modification de `branch`, `flow`, d'un port ou d'un service.
- **Notes** : `POST /api/changes/note {project, text, agent, branch}` ou outil MCP `log_change` ; lecture :
  `GET /api/changes`, `GET /api/drift`, outil MCP `code_status`.
- **Hygiène GitHub (conseillé en fin de journée / fin de chantier)** : vérifier `git status` (aucune base SQLite, log
  ou secret suivi), exécuter tests et lints, **committer** avec le trailer `Co-Authored-By:` puis **`git push`**
  vers `origin` (après confirmation utilisateur si la branche ou l'état l'exige) pour garder le dépôt distant à jour.

## 7. Façon de travailler

- **Feuille de route** : `docs/FEUILLE_DE_ROUTE.md` (rôle de chaque application, axes A à G, ordre). La lire
  avant toute évolution qui touche plusieurs projets.
- **Mises à jour** : chaque changement notable est noté dans `docs/MISES_A_JOUR.md` (date, axe, quoi, dépôt · branche,
  agent), dans le même commit.
- **Branches** : une branche par famille de changements (`feature/<axe>-…`, `fix/…`, `docs/…`), dans un worktree,
  fusionnée dans `main` une fois tests et lint verts.
- Lire `docs/PLAN.md` (feuille de route, décisions) avant une évolution.
- Toute nouvelle vue : un pont dans `bridges/`, une route dans `main.py`, une fonction `VIEWS.x` dans `web/app.js`,
  rangée dans une section de `SECTIONS` (pas de nouvelle entrée : la barre garde ses sept sections et la roue
  crantée des Réglages ; un menu de la barre = les onglets de sa page, dans le même ordre).
- Toute chaîne venue d'un autre projet passe par `esc()` côté UI ; toute URL par `safeUrl()`.
- Tester une action start/stop sur un service **arrêté au départ** et le remettre dans son état initial.
- Dire ce qui n'est pas vérifié. Ne pas présenter un service comme « en ligne » sans la sonde.
