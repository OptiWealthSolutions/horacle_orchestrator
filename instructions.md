# Horacle Orchestrator — instructions communes

Noyau partagé, importé par `CLAUDE.md`. Éditer ici.

## 1. Ce dépôt

Cockpit local de l'écosystème Horacle, nom d'interface **UMAMI** (noms techniques inchangés : `io.horacle.*`, chemins).
Il **orchestre**, ne possède rien. http://127.0.0.1:8700, launchd `io.horacle.orchestrator` (RunAtLoad, KeepAlive,
AbandonProcessGroup : redémarrer ne tue pas les serveurs lancés). Code modifié → `./start.sh`.

| Projet | Dossier | Services | Pont |
|---|---|---|---|
| Thanos | `~/Projets/Thanos` | Dash :8050 | fichiers `strategies/`, `knowledge/hypotheses/`, `runs/ledger.jsonl` |
| PropFirm Lab | `~/Projets/propfirm research hub` | banc :8830 (`tools/banc.py`) ; Prop Hub :8815 abandonné | `/api/catalogue`, `/api/paniers` (cache `data/cache/proplab_banc.json`), `research/banc/*.json` |
| Hub | `~/Projets/Horacle Hub` | :8000 (launchd `io.horacle.hub`), jobs TradingView / M3v4 | `/api/models`, `/api/status`, `/api/refresh`, `/api/daily_digest` |
| Research | `~/Projets/Research Platform` | API+MCP :8001, web :3001, ingestion (`io.optiwealth.research.*`) | `/mcp/*` (son `MCP_DOCUMENTATION.md`) |
| Apply | `~/Documents/apply_tracker_H` | :8002, Vite :5173 | `/api/analytics`, `/api/digest`, `/api/applications` |
| Track Record | `~/Projets/Horacle Track Record` | :8840 (`htr serve`) | `/api/status`, `/api/accounts/{login}`, `/api/strategies` ; relevés VPS par Syncthing |
| Horacle OS | `~/Projets/horacle_ecosystem` | app macOS | SQLite `~/Library/Application Support/Horacle OS/horacle.db`, **lecture seule** |

## 2. Règles non négociables

1. **Le code de l'orchestrateur ne modifie pas les autres dépôts.** Il lit (fichiers, HTTP, SQLite `mode=ro`) et ne
   déclenche que les actions de leurs API. Un agent peut modifier un autre dépôt si le travail l'exige : session dédiée,
   git et branche de ce dépôt, ses règles (`CLAUDE.md`). Décision de Léo (2026-12-05).
2. **`services.toml` = seule source des commandes.** Aucune commande shell bâtie d'une requête. Nouveau service = bloc
   `[[service]]` (skill `orchestrator-service`).
3. **launchd d'abord** : service KeepAlive → `launchctl`, jamais `kill`.
4. **Tuer seulement son process** : PID sur le port déclaré **et** ligne de commande contenant `match`. Jamais `kill -9`
   à l'aveugle sur un port.
5. **Boucle locale** (127.0.0.1). Seule exception : la veille VPS (`scripts/vps_sentinel.py`), adresse Tailscale, jeton,
   page `/m` en lecture seule (lien distinct du jeton entre nœuds). POST d'une autre origine navigateur refusés (CSRF).
   Pas d'authentification tant qu'on reste en local.
6. **Bases des autres projets : jamais d'écriture ni de restauration auto.** Sauvegardes en `mode=ro`, restauration à la
   main, app arrêtée. Base Horacle OS : l'app Swift possède le schéma ; alimenter via l'app ou son API.
7. **Aucun chiffre inventé** : l'UI affiche les chiffres des projets, sans recalcul ni requalification.
8. **Un pont ne lève jamais** : `{"ok": false, "error": ...}`, l'UI dit ce qui manque.

## 2 bis. Doctrine

Trois documents, aucun autre. Doctrine muette → demander à Léo.

- **Analyse macro et thèses : lire `docs/macroanalysis.md` en entier avant de commencer** (en vigueur, Léo, 2026-12-12).
  Déclencheur de la liste fermée, taux de base, fiche complète ; ni veto, ni note sur 100.
- `docs/DOCTRINE_GENERALE.md` : périmètre, gouvernance, limites de risque (§5), seules à bloquer.
- `docs/DOCTRINE_INVESTISSEMENT.md` : IBKR, Socle, notes actions.

Edge Finder supprimé : référence = Tendance du Hub (`/api/intel/trend`).

## 3. Architecture

`docs/ARCHITECTURE.md` (modules, ponts, routes), à lire au besoin. Santé échantillonnée toutes les 60 s.

## 4. Design

Source : `design/horacle-ui/` (voir `DESIGN.md`). Copies exactes dans les projets, diffusées par
`scripts/design_sync.sh push` à la demande de Léo : ne jamais modifier une copie.
Noir sur blanc, police système Apple (SF Mono pour le code), **angles droits**, filets `#e5e5e5`, titres 11 px en
capitales. Couleur = signal : bleu positif, rouge négatif / panne, ambre dégradé. Ni ombre, ni dégradé, ni emoji.

## 5. Commandes

```bash
uv sync --all-extras          # Python 3.12
./start.sh                    # tâche de fond ; --fg premier plan ; ./kill.sh arrêt
scripts/orchestrator_service.sh install|restart|status|uninstall
scripts/refresh_job.sh install|status|uninstall      # 07:00, 12:00, 20:00
uv run pytest -q && uv run ruff check .
```

## 6. Branches, ports, journal

- Branche servie = `branch` du `[[project]]` dans `services.toml` ; règle = `flow`.
- `uv run python scripts/agent_rules.py check|push` : bloc `HORACLE-ECOSYSTEM` dans le `CLAUDE.md` de chaque dépôt
  (seule écriture de l'orchestrateur chez les autres, à la demande). Relancer après changement de branche, port, service.
- `ECOSYSTEM.md` : généré, jamais édité, ne pas charger en entier. Préférer `GET /api/drift` ou MCP `code_status`.
- Note inter-projets : MCP `log_change` ou `POST /api/changes/note {project, text, agent, branch}`.
- Fin de chantier : `git status` (ni base, log, secret), tests, commit (`Co-Authored-By:`), push (accord de Léo si doute).

## 7. Façon de travailler

- Avant évolution : `docs/PLAN.md`, `docs/TODO_CODE.md` (y ajouter l'ouvert, retirer le fait) ; si plusieurs projets,
  `docs/FEUILLE_DE_ROUTE.md`.
- Changement notable → `docs/MISES_A_JOUR.md` (date, axe, quoi, dépôt · branche, agent), même commit.
- Une branche par famille (`feature/<axe>-…`, `fix/…`, `docs/…`), en worktree, fusion dans `main` si tests et lint verts.
- Nouvelle vue : pont `bridges/`, route `main.py`, `VIEWS.x` dans `web/app.js`, rangée dans une section de `SECTIONS`
  (pas de nouvelle entrée de barre ; menu = onglets de la page, même ordre).
- Chaîne externe → `esc()` ; URL → `safeUrl()`.
- Start/stop : tester sur un service arrêté, le remettre dans son état.
- Dire le non-vérifié. Pas « en ligne » sans sonde.
