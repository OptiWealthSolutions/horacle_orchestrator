# Mises à jour — écosystème Horacle

Une entrée par changement notable, la plus récente en haut : date, axe de la [feuille de route](FEUILLE_DE_ROUTE.md),
quoi, où (dépôt · branche), agent. Chaque agent l'ajoute en fin de chantier, dans le même commit que le changement
quand il touche l'orchestrateur ; pour un autre dépôt, aussi par une note (`POST /api/changes/note`).

## 2026-11-27

- **G1** — Orchestrateur versionné : premier commit de l'état v0.6, branches `feature/track-record` et
  `docs/feuille-de-route` fusionnées dans `main`. Pas encore de dépôt distant. *(Horacle Orchestrator · main · Claude Code)*
- **A1** — Vue **Live** dans l'orchestrateur : projet `track`, service `track-api` (:8840), pont `bridges/track.py`,
  `/api/track`, faits du dashboard, sauvegarde nocturne de `track_record.db`. *(Horacle Orchestrator · feature/track-record · Claude Code)*
- **A1** — Nouveau dépôt privé **Horacle Track Record** (`OptiWealthSolutions/horacle_track_record`) : reporter MQL5 en
  lecture seule (EA + service, compilés sans avertissement, exécutés une fois dans le testeur), ingestion idempotente,
  TWR hors flux, creux, trades par position, stratégie par magic, rapprochement du solde, règles prop firm, API,
  guide d'installation VPS. *(Horacle Track Record · feature/pont-vps, fix/inbox-versions, fix/equity-key → main · Claude Code)*
- Feuille de route par axe (`docs/FEUILLE_DE_ROUTE.md`) et ce journal. *(Horacle Orchestrator · docs/feuille-de-route · Claude Code)*
