# Brief — Horacle Hub · D1 : route « desk » (consensus des modèles)

> À coller tel quel dans une session ouverte dans `~/Projets/Horacle Hub`.
> Axe D1 de la feuille de route (`~/Projets/Horacle Orchestrator/docs/FEUILLE_DE_ROUTE.md`).

## Contexte

L'orchestrateur Horacle devient un desk de trading. Côté Hub, le desk ne lit que **quatre** blocs :
**Edge Finder** (scoreboard + dashboard), **ELSM**, **Zones monétaires** (ranking) et **Daily Macro Digest**.
Les 27 autres modèles restent dans le Hub, mais le desk ne les consomme pas directement : ils nourrissent
Edge Finder, qui reste leur porte d'entrée.

Aujourd'hui, ces quatre blocs ont chacun leur format (`/api/data/edge_finder`, `/api/data/elsm`,
`/api/data/monetary_zones`, `/api/daily_digest`). Il manque **une vue unifiée par zone, devise et actif** qui
dise ce que chaque modèle pense, et s'ils sont d'accord.

## À faire

Une route en lecture seule, **`GET /api/desk/consensus`**, qui assemble les sorties **déjà calculées et en cache**
de ces modèles, sans rien recalculer (si un modèle n'est pas prêt, il est marqué absent).

```json
{
  "asof": "2026-11-27T14:55:41Z",
  "regime": {"label": "RISK-ON FAVORABLE", "source": "edge_finder.global_meta", "prob_crise": 0.0},
  "zones": [
    {"zone": "AUD",
     "signals": [
       {"model": "elsm",           "direction": 1, "strength": 0.62, "rank": 2, "asof": "2026-11-27"},
       {"model": "monetary_zones", "direction": 1, "strength": 0.71, "rank": 1, "asof": "2026-11-27"}
     ],
     "agreement": 1.0, "n_models": 2, "missing": []}
  ],
  "assets": [
    {"symbol": "AUDCAD", "kind": "fx",
     "signals": [
       {"model": "edge_finder", "direction": 1, "strength": 0.8, "bias": "BUY", "score": 4.1, "asof": "..."},
       {"model": "elsm_pair",   "direction": 1, "strength": 0.5, "edge_validated": true, "asof": "..."}
     ],
     "agreement": 1.0, "n_models": 2, "missing": []}
  ],
  "models": [{"id": "edge_finder", "status": "ready", "computed_at": "...", "cache_age_hours": 1.97}],
  "digest": {"date": "2026-11-27", "title": "...", "executive_summary": "..."}
}
```

Règles de construction :

1. **Sources** : `edge_finder` (scoreboard, `edge_finder_indices`, `_commodities`, `_crypto`, `global_meta`),
   `elsm` (`zones`, `pairs`, `rank_table`), `monetary_zones` (`zones` : `rang`, `bias`, `expected_return_21j`),
   `daily_digest` (date, titre, résumé exécutif seulement).
2. **`direction`** ∈ {−1, 0, +1} : le signe que le modèle publie déjà (bias HAUSSIER/BAISSIER, BUY/SELL, signe du
   score). Aucune nouvelle règle de décision.
3. **`strength`** ∈ [0, 1] : une normalisation **documentée** de la grandeur que le modèle publie (rang en
   percentile, |score| / borne du modèle). Le libellé de la formule va dans `strength_note` de chaque modèle.
4. **`agreement`** = |Σ direction| / nombre de modèles non neutres (1 = unanimes, 0 = partagés) ; `null` s'il
   n'y a qu'un seul modèle.
5. **Absent ≠ neutre** : un modèle non prêt va dans `missing`, jamais en `direction: 0`.
6. Pas de nouvelle dépendance, pas de nouveau calcul lourd : la route doit répondre en moins de 300 ms à partir du
   cache des modèles. Cache mémoire de 60 s.
7. **Lecture seule** et sans authentification depuis 127.0.0.1 (même politique que `/api/models`).

Optionnel, si simple : `GET /api/desk/consensus?zone=AUD` et `?symbol=AUDCAD` pour filtrer.

## Hors périmètre

- Ne pas toucher aux modèles eux-mêmes, ni à leurs poids.
- Ne pas supprimer de modèle (la simplification du Hub se décide à part).
- Le module `news/` (GDELT) et le ton des banques centrales passeront plus tard par Research Platform (axe D3).

## Fini quand

- `curl -s http://127.0.0.1:8000/api/desk/consensus | python3 -m json.tool` renvoie les 8 zones ELSM,
  les actifs du scoreboard Edge Finder, et le résumé du digest du jour.
- Tests : un test par règle 2 à 5 (données de modèle factices en entrée).
- Branche : `feature/desk-consensus`, dans un **git worktree** partant de `new_window` (branche servie), fusionnée
  dans `new_window` une fois les tests verts ; relance par l'orchestrateur
  (`curl -s -X POST http://127.0.0.1:8700/api/services/hub-api/restart`, service launchd).
- Note pour l'orchestrateur :
  `POST http://127.0.0.1:8700/api/changes/note {"project":"hub","agent":"…","branch":"new_window","text":"D1 : GET /api/desk/consensus livré (format : …)"}`.
  L'orchestrateur branchera ensuite sa vue **Macro** dessus.
