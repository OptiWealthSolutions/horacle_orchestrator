# Mises à jour — écosystème Horacle

Une entrée par changement notable, la plus récente en haut : date, axe de la [feuille de route](FEUILLE_DE_ROUTE.md),
quoi, où (dépôt · branche), agent. Chaque agent l'ajoute en fin de chantier, dans le même commit que le changement
quand il touche l'orchestrateur ; pour un autre dépôt, aussi par une note (`POST /api/changes/note`).

## 2026-11-27

- **G** — Refonte de la navigation de l'orchestrateur : une seule barre (celle de l'écosystème, qui porte ici les
  sections), plus d'en-tête ni de barre d'onglets. Huit sections par fonction : Dashboard · Digest · Live · Macro ·
  Recherche · Stratégies (Thanos + PropFirm) · Perso (OS + Apply) · Système (Code + Journal). Anciennes adresses
  (`#thanos`, `#journal`…) redirigées. Heure et date une seule fois, sous la barre du Dashboard. Bannière fine en
  paysage sur chaque section. Tâches de fond en table (une ligne par service). Tuile : image et nom mènent à la
  section, un seul « Ouvrir ↗ ». *(Horacle Orchestrator · feature/ux-navigation · Claude Code)*
- **G1** — Dépôt distant : `OptiWealthSolutions/horacle_orchestrator` (ancien contenu remplacé, gardé en local sur
  `archive/ancien-horacle-orchestrator`). *(Horacle Orchestrator · main · Claude Code)*
- **D0** — Vue **Hub** recentrée sur le desk : Edge Finder (régime, crise, allocation HRP, scoreboard), ELSM (classement,
  top 5 walk-forward, paires validées), ranking des zones, daily macro digest. `/api/hub` → `hub.desk()`, la liste
  complète reste sur `/api/hub/models` ; « tout rafraîchir » ne touche que ces trois modèles. Outil MCP `hub_desk`.
  *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **D1 / D2** — Briefs pour les sessions Hub et Research Platform : `docs/briefs/HUB_D1_consensus_desk.md`
  (`GET /api/desk/consensus`), `docs/briefs/RESEARCH_D2_faits_macro.md` (`macro_facts`, `/api/macro/board`).
  *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **G** — Tuiles du dashboard : paysages en couleur générés en SVG (un par projet, photo facultative dans
  `web/landscapes/`). Captures Chrome headless retirées (`shots.py`). *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **G** — Performance : sonde partagée 8 s entre l'UI et l'échantillonneur, un seul `launchctl list` par sonde, PID
  par port en cache (vérifié par signal 0), client HTTP réutilisé, historique 24 h en cache 60 s, écarts git toutes les
  5 min, UI sondée toutes les 10 s et en pause onglet caché, DOM réécrit seulement s'il change.
  *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **G1** — Orchestrateur versionné : premier commit de l'état v0.6, branches `feature/track-record` et
  `docs/feuille-de-route` fusionnées dans `main`. Pas encore de dépôt distant. *(Horacle Orchestrator · main · Claude Code)*
- **A1** — Vue **Live** dans l'orchestrateur : projet `track`, service `track-api` (:8840), pont `bridges/track.py`,
  `/api/track`, faits du dashboard, sauvegarde nocturne de `track_record.db`. *(Horacle Orchestrator · feature/track-record · Claude Code)*
- **A1** — Nouveau dépôt privé **Horacle Track Record** (`OptiWealthSolutions/horacle_track_record`) : reporter MQL5 en
  lecture seule (EA + service, compilés sans avertissement, exécutés une fois dans le testeur), ingestion idempotente,
  TWR hors flux, creux, trades par position, stratégie par magic, rapprochement du solde, règles prop firm, API,
  guide d'installation VPS. *(Horacle Track Record · feature/pont-vps, fix/inbox-versions, fix/equity-key → main · Claude Code)*
- Feuille de route par axe (`docs/FEUILLE_DE_ROUTE.md`) et ce journal. *(Horacle Orchestrator · docs/feuille-de-route · Claude Code)*
