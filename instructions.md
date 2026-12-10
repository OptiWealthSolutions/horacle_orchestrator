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

## 2 ter. Agents (`agents/`)

Six agents, définis dans `agents/<slug>.md` (index et routage : `agents/README.md` ; liens `.claude/agents/*.md` pour
Claude Code). Ils appliquent les doctrines sans y ajouter de règle (**G-3**, **G-4**) et ne les répètent pas.

L'analyse macro suit l'entonnoir de la doctrine de trading (v0.6, §2) : lire (`researcher`), relier, interpréter et
approfondir (`macro-researcher`), relire (`contradicteur`, modèle distinct, qui dit quel maillon est faux sans noter ni
bloquer). Pas de veto, pas de timing, pas de note sur 100 qui décide : Léo décide. Les stratégies systématiques
relèvent de `quant-systematic-analyst`, les limites de risque de `risk-portfolio-analyst`, l'investissement IBKR
d'`equities-indices-specialist`.

## 3. Architecture (carte détaillée : `docs/ARCHITECTURE.md`)

```text
services.toml            registre unique : projets, services, contrôle (launchd | process | app)
orchestrator/            FastAPI (main.py), MCP stdio (mcp_server.py), santé, contrôle, store SQLite,
                         bridges/ (ponts lecture seule par projet), edge, today, alerts, analyses, freshness
web/                     UI vanilla JS sans build (index.html, style.css, app.js)
design/horacle-ui/       charte Horacle UI (source commune diffusée par scripts/design_sync.sh)
scripts/                 services launchd, design_sync.sh, agent_rules.py
```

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

- **Feuille de route & Plan** : pour un chantier multi-projets ou d'architecture, consulter `docs/FEUILLE_DE_ROUTE.md` et `docs/PLAN.md` (à la demande ; ne pas les charger en entier pour une tâche locale).
- **Mises à jour** : noter les livraisons fonctionnelles notables dans `docs/MISES_A_JOUR.md` (date, axe, quoi, dépôt · branche, agent), dans le même commit.
- **Branches** : une branche par famille de changements (`feature/<axe>-…`, `fix/…`, `docs/…`), dans un worktree,
  fusionnée dans `main` une fois `uv run pytest -q` et `uv run ruff check .` verts.
- Toute nouvelle vue : un pont dans `bridges/`, une route dans `main.py`, une fonction `VIEWS.x` dans `web/app.js`,
  rangée dans une section de `SECTIONS` (pas de nouvelle entrée : la barre garde ses sept sections et la roue
  crantée des Réglages ; un menu de la barre = les onglets de sa page, dans le même ordre).
- Toute chaîne venue d'un autre projet passe par `esc()` côté UI ; toute URL par `safeUrl()`.
- Tester une action start/stop sur un service **arrêté au départ** et le remettre dans son état initial.
- Dire ce qui n'est pas vérifié. Ne pas présenter un service comme « en ligne » sans la sonde.
