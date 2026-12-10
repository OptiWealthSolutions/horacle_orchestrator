# Runbook : le daily, le weekly et les thèses

Procédure suivie par un agent (tâche planifiée de Claude ou session à la main) pour l'entonnoir de la doctrine de
trading (`docs/DOCTRINE_TRADING.md` v0.6, §2 et §5 à §8). Ce runbook ne contient aucune règle de décision : en cas
d'écart, la doctrine fait foi. Tout est local : orchestrateur `http://127.0.0.1:8700`, Hub `http://127.0.0.1:8000`,
Research Platform `http://127.0.0.1:8001`.

Outils MCP : `horacle-orchestrator` (`morning_brief`, `freshness_status`, `macro_note`, `analysis_memory`,
`macro_theses`, `articles_catalog`, `analysis_save`, `causal_map_list`, `causal_map_get`, `causal_map_create`,
`causal_map_edit`, `causal_map_propagate`), `research-platform` (`rp_fulltext`, `rp_cite`). Aucune écriture hors de
`POST /api/analyses`, des cartes causales et du scratchpad.

## 1. Lire *(`researcher`)*

1. `morning_brief` : les lectures du matin (ING *FX Daily* et trois articles) et l'avis de Léo sur chacune.
   **Daily : sans les avis, ne rien rédiger.** Faire la collecte, puis rendre compte « daily en attente de l'avis de
   Léo » ; rien n'est enregistré.
2. `GET :8700/api/ecosystem` : Hub et Research en ligne, sinon `POST :8700/api/services/{hub-api|research-api}/start`,
   attendre 30 s et revérifier. `GET :8700/api/freshness?refresh=1` : une source périmée est nommée dans la note.
3. `GET :8700/api/macro/daily` (ou `weekly`) : la dernière note. Si celle du jour existe, ne rien refaire sauf demande
   explicite ; une nouvelle version remplace l'ancienne.
4. Articles : `GET :8700/api/research/articles?hours=24` (weekly : `hours=168`). Lire en texte intégral
   (`rp_fulltext`) ceux qui touchent une banque centrale, une donnée, la politique, l'énergie ou un desk de recherche ;
   une fiche par article (fait chiffré et daté, mécanisme décrit, source). Un article non lu n'est pas cité. La
   lecture se délègue à des sous-agents légers ; la synthèse reste au modèle principal.
5. Données clés par zone : pricing des banques centrales (`/api/central_banks/detail`), taux 2 ans
   (`/api/yields`), surprises du calendrier (`/api/live/calendar`), énergie. Valeurs testées, pour information :
   Edge Finder (`/api/data/edge_finder`, devises G8) et M3 v4, avec leur `asof`.

## 2. Relier *(`macro-researcher`)*

1. Pour chaque zone où quelque chose a changé : les faits clés, ce qu'ils révèlent, ce que le marché price, notre
   lecture.
2. Les liens entre zones vont dans une carte (`causal_map_list` pour retrouver la carte du thème, sinon
   `causal_map_create`, puis `causal_map_edit`) : signe, mécanisme en une phrase, nature (`valide`, `documente`,
   `hypothese`) et source sur chaque flèche. `causal_map_propagate` aide à écrire le « si… alors… ».

## 3. Interpréter *(`macro-researcher`, puis `contradicteur`)*

Gabarits T-20 (daily, 1 200 mots au plus) et T-21 (weekly, 2 500 mots au plus).

- **Exemple d'une zone bien écrite** (rapport de la semaine du 10 au 16 août 2026, résumé) : les créations d'emplois négatives et la
  révision de 100 000 postes montrent un marché du travail qui se retourne ; le CPI confirme la désinflation ; le
  marché price pourtant encore une hausse d'ici décembre ; nous jugeons ce pricing trop restrictif, donc l'asymétrie
  est baissière pour le dollar, et un discours moins ferme à Jackson Hole la déclencherait.
- **À éviter** : `Les commandes all. (-3,1 %, cons. +1,0 %, sept. +4,9 %), le Sentix (0,7 %) et le PIB (+0,4 %) freinent l'EUR/USD (EF -1, retail 66,9 %).`
- **Attendu** : `Le recul inattendu de 3,1 % des commandes allemandes pèse davantage sur une hausse de la BCE en mars que sur l'EUR/USD, qui reste piloté par les rendements américains.`

Le `contradicteur` (modèle distinct) relit en quatre points ; un manquement fait réécrire le passage, une seule fois.

## 4. Approfondir *(quand Léo retient une idée)*

1. `macro-researcher` écrit la thèse (gabarit T-26) et complète sa carte, chaîne adverse comprise.
2. `contradicteur` répond : quel maillon est faux, et pourquoi.
3. La thèse et la réponse du contradicteur vont à Léo, qui décide (T-28). Si c'est PRENDRE,
   `risk-portfolio-analyst` calcule la taille (T-36).
4. Une idée macro sans instrument se suit comme thèse macro (`kind: these_macro` : question, mesure, invalidation,
   échéance, et la carte en source `carte:<id>`).

## 5. Enregistrer

`POST :8700/api/analyses` (ou `analysis_save`) :

```json
{"kind": "daily", "decision": "PAS_DE_THESE", "verdict": "…l'idée du jour en une phrase…", "summary": "…",
 "body_md": "…", "sources": [{"n": "S1", "title": "…", "url": "…", "date": "…"}, {"n": "C1", "title": "carte causale", "url": "carte:<id>"}],
 "model": "claude-…", "agent": "tâche planifiée"}
```

Une thèse : `"kind": "these"`, `instrument`, `direction`, `decision` (celle de Léo), `conviction`, `levels` si
PRENDRE, et la réponse du contradicteur en fin de `body_md`, sous un titre « Contradicteur ». Vérifier la réponse (`ok`, `id`).

## 6. Rendre compte

Trois lignes : note enregistrée (id, date) ou « en attente de l'avis de Léo » ; les idées du jour ; les sources
périmées ou manquantes. En cas d'échec, le dire et ne rien enregistrer de partiel.

## Planification

| Tâche planifiée de Claude | Quand | Ce qu'elle fait |
|---|---|---|
| `horacle-daily-macro` | lun-ven vers 07:50 | daily du jour, si les avis de Léo sont écrits ; sinon collecte et « en attente » |
| `horacle-weekly-macro` | samedi vers 09:40 | weekly de la semaine écoulée |

Elles tournent quand l'app Claude est ouverte et le Mac éveillé. L'actualisation des données (agent launchd
`io.horacle.refresh`, 07:00, 12:00, 20:00) précède le daily.
