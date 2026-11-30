# Runbook — rédiger le daily et le weekly macro

Procédure suivie par un agent (tâche planifiée de Claude ou session à la main) pour produire le daily ou le weekly
de la doctrine (`docs/DOCTRINE_ANALYSE.md` §14). Tout est local : orchestrateur `http://127.0.0.1:8700`, Hub
`http://127.0.0.1:8000`, Research Platform `http://127.0.0.1:8001`. Outils MCP équivalents : `horacle-orchestrator`
(`freshness_status`, `macro_note`, `analysis_memory`, `articles_catalog`, `analysis_save`), `research-platform`
(`paper_fulltext`). Aucune écriture hors de `POST /api/analyses` et des fichiers de travail du scratchpad.

## 1. État avant d'écrire

1. `GET :8700/api/ecosystem` : Hub et Research en ligne. Si l'un est arrêté :
   `POST :8700/api/services/{hub-api|research-api}/start`, attendre 30 s, revérifier. Sinon s'arrêter et le dire.
2. `GET :8700/api/freshness?refresh=1` : une source périmée ne prouve rien (doctrine §0). Si une source utilisée est
   périmée et rafraîchissable, `POST :8000/api/admin/data/refresh/{famille}` (famille lue dans `fix`) ou
   `POST :8000/api/refresh/{modèle}`, attendre, revérifier ; sinon la note le dit.
3. `GET :8700/api/macro/daily` (ou `weekly`) : dernière note, `late_days`, position du jour (thèses et analyses en
   cours), points de suivi ouverts et échus. `GET :8700/api/analyses/memory` : rappel du dernier daily et du weekly.
4. Si la note du jour existe déjà (`note.day` = date UTC du jour), ne rien refaire, sauf demande explicite.

## 2. Collecte

- **Articles** : `GET :8700/api/research/articles?hours=24` (weekly : `hours=168`, `min_score=40`). Retenir les
  articles de type `cb`, `data`, `policy`, `flows`, `supply`, `geo`, `market` et les `opinion` de desks, par score
  puis importance. Lire chaque article retenu en texte intégral : `GET :8001/mcp/paper_fulltext?paper_id=<ref>`.
  Un article `gated` ou non lu n'est pas cité comme preuve. La lecture se délègue à des sous-agents légers (une
  fiche §2 A par article, faits chiffrés et datés seulement) ; la synthèse reste au modèle principal.
- **Hub** : Edge Finder (`/api/data/edge_finder`), régime et conditions financières, banques centrales
  (`/api/central_banks/detail`), Polymarket, rendements (`/api/yields`), zones monétaires, matières premières,
  positionnement (COT, retail), saisonnalité, agenda (`/api/events?hours=48`, weekly : `hours=192`).
- Aucun chiffre de mémoire. Une source absente est dite « indisponible ».

## 3. Rédaction

Gabarit §14 (daily : sections 0 à 10 ; weekly : 0 à 10). Section 0 : chaque point de suivi échu est tranché et
fermé dans l'envoi (`resolve`). La section « Position du jour » (daily) ou « Thèses et analyses » (weekly) reprend
chaque ligne de la position du jour renvoyée par `/api/macro/*`. Une idée qui émerge est nommée comme candidate ;
elle n'est pas un trade tant qu'elle n'a pas sa thèse (gabarit §6, tableau §8, contradicteur §10).

## 4. Contradicteur

Un second passage (sous-agent, modèle distinct si possible) relit la note avec la grille §10 adaptée : faits
sourcés et datés, rien d'inventé, pricing cité, position du jour couverte, points de suivi vérifiables. Une seule
reprise (§9). La note et le verdict vont dans `grade` et `review`.

## 5. Enregistrement

`POST :8700/api/analyses` (ou `analysis_save`) :

```json
{"kind": "daily", "decision": "PAS_DE_THESE", "verdict": "…", "summary": "…", "regime": "…",
 "body_md": "## 0. Depuis le dernier daily …", "sources": [{"n": "S1", "title": "…", "url": "…", "date": "…"}],
 "watch": [{"text": "…", "due": "AAAA-MM-JJ", "kind": "catalyseur"}], "resolve": [{"id": 12, "status": "confirmé",
 "resolution": "…"}], "grade": 80, "review": "acceptee", "model": "claude-…", "agent": "tâche planifiée"}
```

Vérifier la réponse (`ok`, `id`), puis `GET :8700/api/macro/daily` : la note apparaît dans l'onglet Daily macro.

## 6. Rendre compte

Trois lignes : note enregistrée (id, date), sources périmées ou manquantes, idées candidates à analyser. En cas
d'échec (service arrêté, source muette), le dire et ne rien enregistrer de partiel.

## Planification

| Tâche planifiée de Claude | Quand | Ce qu'elle fait |
|---|---|---|
| `horacle-daily-macro` | lun-ven vers 07:50 (07:40 plus le décalage de répartition de l'app) | daily du jour |
| `horacle-weekly-macro` | samedi vers 09:40 | weekly de la semaine écoulée |

Elles tournent quand l'app Claude est ouverte et le Mac éveillé ; une exécution manquée part à la réouverture.
L'actualisation des données (agent launchd `io.horacle.refresh`, 07:00, 12:00, 20:00, plus un passage toutes les
15 min) précède le daily.
