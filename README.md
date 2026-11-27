# Horacle Orchestrator

Cockpit local de l'écosystème Horacle : santé de chaque serveur, ports, démarrage / arrêt en un clic, rafraîchissement
des modèles du Hub, ingestion Research, et un **digest quotidien** de tout ce qui a bougé.

```bash
uv sync --all-extras
./start.sh            # → http://127.0.0.1:8700
./kill.sh
```

| Vue | Contenu |
|---|---|
| Dashboard | une tuile illustrée par projet (capture de l'interface), interrupteur du cœur, chiffres clés, disponibilité 24 h ; outils et tâches à part |
| Digest | daily macro, papiers à fort impact, PDF arXiv, activité Thanos / PropFirm Research Lab, journée Horacle OS |
| Thanos | 3 meilleurs Sharpe du ledger, stratégies versionnées, hypothèses, ledger des runs, leçons, commits |
| PropFirm Research Lab | banc :8830 seul (Prop Hub abandonné) : recommandation, 6 paniers mesurés (IS 1 an, OOS 3 et 6 mois, Sharpe, courbe), plan d'achat 1 500 €, catalogue, commits ; banc éteint = dernière lecture en cache |
| Code | branche servie vs actuelle de chaque dépôt, écarts (mauvaise branche, base suivie par git, serveur à relancer), journal des commits par agent et notes, lien vers `ECOSYSTEM.md` |
| Horacle Hub | modèles et cache, rafraîchir, daily macro |
| Research Platform | stats, santé des sources, sentiment par bloc, papiers, arXiv, ingestion |
| Horacle OS | value ratio, focus, objectifs, tâches, Anki, curriculum quant, EDHEC, habitudes |
| Apply Tracker | offres scorées, pépites, candidatures, relances, plateformes |
| Journal | actions passées, logs de chaque service |

Raccourcis : `1`…`9` onglets, `r` recharger.

- Ajouter un service : `services.toml` (voir `.claude/skills/orchestrator-service/SKILL.md`).
- Règles des agents : [instructions.md](instructions.md) (importé par [CLAUDE.md](CLAUDE.md) et [GEMINI.md](GEMINI.md)).
- Design : [DESIGN.md](DESIGN.md). Feuille de route : [docs/PLAN.md](docs/PLAN.md).
- MCP : `.mcp.json` (`horacle-orchestrator`, `horacle-hub`, `research-platform`).

## Sauvegardes des bases

Chaque jour à partir de 03:00 (ou au réveil du Mac), l'orchestrateur copie en **lecture seule** les bases déclarées en
`[[database]]` dans `services.toml` (Research, Horacle OS, Apply Tracker, Hub) vers
`data/backups/AAAA-MM-JJ/<id>.db.gz`, vérifiées par `PRAGMA quick_check`, gardées 7 jours. Bouton « Sauvegarder
maintenant » dans Journal ; outil MCP `backups_status`.

**Restaurer** (à la main, jamais par l'orchestrateur) : arrêter l'application concernée, mettre la base actuelle de côté,
décompresser la copie à sa place, relancer. Exemple pour Research Platform :

```bash
launchctl bootout gui/$(id -u)/io.optiwealth.research.api
cd ~/Projets/"Research Platform" && mv research.db research.db.avant-restauration && rm -f research.db-wal research.db-shm
gunzip -c ~/Projets/"Horacle Orchestrator"/data/backups/AAAA-MM-JJ/research.db.gz > research.db
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.optiwealth.research.api.plist
```
