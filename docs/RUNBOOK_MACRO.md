# Runbook — rédiger le daily et le weekly macro

Procédure suivie par un agent (tâche planifiée de Claude ou session à la main) pour produire le daily ou le weekly
de la doctrine de trading (`docs/DOCTRINE_TRADING.md` v0.5, §7 et §12 : T-70, T-29 à T-31 bis, §12.1). Ce runbook est
une procédure : il ne contient aucune règle de décision ; en cas d'écart, la doctrine fait foi. Tout est local :
orchestrateur `http://127.0.0.1:8700`, Hub `http://127.0.0.1:8000`, Research Platform `http://127.0.0.1:8001`. Outils
MCP équivalents : `horacle-orchestrator` (`morning_brief`, `freshness_status`, `macro_note`, `analysis_memory`,
`macro_theses`, `theses_board`, `articles_catalog`, `analysis_save`, `causal_map_list`, `causal_map_get`,
`causal_map_edit`, `causal_map_propagate`), `research-platform` (`rp_fulltext`, `rp_cite`). Aucune écriture hors de
`POST /api/analyses`, des cartes causales et des fichiers de travail du scratchpad.

## 0. Avis de Léo *(avant tout le reste)*

1. Outil MCP `morning_brief` : l'ING Think *FX Daily* du jour, les trois meilleurs articles Research Platform du jour
   et l'avis écrit de Léo sur chaque idée clé.
2. **Daily : si les avis de Léo manquent, ne rien rédiger** (doctrine T-70). Faire la collecte du §2 si elle est
   demandée, puis s'arrêter et rendre compte : « daily en attente de l'avis de Léo ». Rien n'est enregistré.
3. Weekly : relever les avis de la semaine (un appel par jour ouvré si l'outil le demande) ; ils nourrissent la
   section « avis confirmés ou contredits » (T-30).
4. Chaque avis devient un point de départ : l'agent cherche le fait daté qui le soutient ou le contredit, et la
   chaîne qu'il suppose. Un avis sans source est un maillon `hypothese`.

## 1. État avant d'écrire *(piloté par `researcher`)*

1. `GET :8700/api/ecosystem` : Hub et Research en ligne. Si l'un est arrêté :
   `POST :8700/api/services/{hub-api|research-api}/start`, attendre 30 s, revérifier. Sinon s'arrêter et le dire.
2. `GET :8700/api/freshness?refresh=1` : une source périmée ne prouve rien (T-14, G-10). Si une source utilisée est
   périmée et rafraîchissable, `POST :8000/api/admin/data/refresh/{famille}` (famille lue dans `fix`) ou
   `POST :8000/api/refresh/{modèle}`, attendre, revérifier ; sinon la note le dit.
3. `GET :8700/api/macro/daily` (ou `weekly`) : dernière note, `late_days`, position du jour, points de suivi ouverts
   et échus, thèses macro (`position.macro_theses`). `GET :8700/api/analyses/memory` : rappel du dernier daily et du
   weekly. Pour chaque thèse macro ouverte : `GET :8700/api/theses_macro/{subject}` et sa carte (`causal_map_get`).
4. Si la note existe déjà, ne rien refaire, sauf demande explicite. `note.day` est la date d'enregistrement (UTC) ;
   la séance couverte se lit dans la première ligne du corps. Weekly : un seul par semaine (lundi à vendredi, T-30) ;
   une nouvelle version remplace l'ancienne, dont l'id est signalé dans le compte rendu pour suppression (l'API n'a
   pas de route de suppression).

## 2. Collecte *(déléguée à `researcher`, puis fiches des spécialistes)*

- **Articles** : `GET :8700/api/research/articles?hours=24` (weekly : `hours=168`, `min_score=40`). Retenir les
  articles de type `cb`, `data`, `policy`, `flows`, `supply`, `geo`, `market` et les `opinion` de desks, par score
  puis importance, plus les trois articles du `morning_brief`. Lire chaque article retenu en texte intégral
  (`rp_fulltext`, ou `GET :8001/mcp/paper_fulltext?paper_id=<ref>`). Un article `gated` ou non lu n'est pas cité. La
  lecture se délègue à des sous-agents légers (une fiche de l'étape A par article : fait chiffré et daté, mécanisme
  décrit s'il y en a un, source) ; la synthèse reste au modèle principal.
- **Valeurs testées** (doctrine T-65, T-24) : Edge Finder (`/api/data/edge_finder` : biais et rang des devises G8) et
  M3 v4 (repricing attendu des 2 ans, via le Hub). Les citer avec leur `asof` ; elles ne filtrent ni ne décident rien.
  Le Hub est en pause : ne citer que ce qu'il sert déjà.
- **Pricing et agenda** : banques centrales (`/api/central_banks/detail`), rendements (`/api/yields`), Polymarket,
  agenda (`/api/events?hours=48`, weekly : `hours=192` ; le vendredi, l'agenda couvre les deux prochaines séances,
  donc jusqu'au mardi). Les heures servies à l'heure de Paris sont converties en UTC.
- **Contexte** (doctrine T-21, sans poids) : positionnement (COT, retail), saisonnalité, carry, conditions
  financières. Chaque lecture avec sa valeur et sa date ; elle sert à nommer un risque, pas à trancher.
- Aucun chiffre de mémoire. Une source absente est dite « indisponible ». Un chiffre du Hub servi sans date est daté
  du jour du relevé (T-20).

## 3. Rédaction *(portée par `macro-researcher`, avec les spécialistes)*

Gabarits T-29 (daily, sections 0 à 6) et T-30 (weekly) ; rédaction T-15 à T-20 ; annexes T-31. La première ligne
dit la séance (ou la semaine) couverte ; la section 0 reprend les points de suivi (T-38) et les avis de Léo (T-70).

1. **Les chaînes d'abord** : pour chaque thème retenu, tracer ou mettre à jour la chaîne dans une carte
   (`causal_map_edit`) : moteur, canaux, instrument ; chaque flèche avec signe, mécanisme, horizon, niveau
   (`valide`, `documente`, `hypothese`) et référence (`model:EF`, `model:M3v4`, `[RP-xxxxxxxx]`). Ajouter la chaîne
   adverse. `causal_map_propagate` aide à écrire le scénario alternatif (« si X monte, alors… ») ; il donne des sens,
   pas des amplitudes.
2. **Écrire chaque thème comme sa chaîne** : moteur, lecture au-delà du titre, ce qui est pricé, scénario alternatif
   et véhicule. Dire le niveau des maillons qui portent la conclusion (« documenté par la BoE », « hypothèse à
   trancher jeudi »).
3. **Prose** : un ou deux chiffres par phrase ; les séries secondaires dans les tableaux ou en annexe.
   - *À éviter* : `Les commandes all. (-3,1 %, cons. +1,0 %, sept. +4,9 %), le Sentix (0,7 %, cons. 1,9 %) et le PIB (+0,4 %) freinent l'EUR/USD (EF -1, retail 66,9 %).`
   - *Attendu* : `Le recul inattendu de 3,1 % des commandes industrielles allemandes pèse davantage sur la probabilité d'une hausse de la BCE en mars que sur l'EUR/USD, qui reste piloté par les rendements américains : le maillon « activité allemande → BCE » est documenté par les minutes de la BCE, celui « BCE → euro » reste une hypothèse tant que l'Edge Finder ne place pas l'euro en queue de classement.`
4. **Réserves sur les données** : annexe B, une ligne chacune ; le corps ne garde que leur conséquence.
5. **Annexe A** : chaque point de suivi ouvert revu avec une valeur datée ; chaque point échu tranché (`resolve`) ;
   nouveaux points (`watch`), dont le maillon le plus faible de chaque thèse.
6. **Nos thèses** : reprendre chaque ligne de la position du jour renvoyée par `/api/macro/*`, avec l'état de son
   maillon le plus faible.
7. **Idées clés et thèses émergentes** (§12.1), dernière section du corps : idées clés avec l'avis de Léo, signaux
   faibles, évolution des thèses (quel maillon a bougé), thèses candidates en questions fermées et datées. Relire
   toutes les fiches de l'étape A, y compris les moins importantes : c'est là que se trouvent les signaux faibles.
8. **Relecture** par le contradicteur (T-31 bis, six points) ; une seule reprise, puis publication avec les
   manquements restants listés en annexe.

## 3 bis. Thèses macro (doctrine §12.2) *(`macro-researcher`, puis spécialistes d'actifs)*

1. **Revoir** chaque thèse macro ouverte : relever sa mesure (valeur, source, date), mettre à jour les maillons de sa
   carte (confirmé, infirmé), trancher ses points échus. Si le jour lui a fait quelque chose, une entrée de journal :

   ```json
   {"kind": "these_macro", "subject": "BCE-HAUSSE-MARS-2027", "summary": "…quel maillon a bougé, et pourquoi…",
    "macro": {"measure": {"now": 49.5, "asof": "AAAA-MM-JJ"}},
    "pros_cons": [{"reason": "Minutes BCE → seuil d'inflation relevé [RP-xxxxxxxx]", "side": "CONTRE", "weight": 1,
                   "category": "documente", "date": "AAAA-MM-JJ"}],
    "resolve": [{"id": 31, "status": "confirmé", "resolution": "…"}], "agent": "tâche planifiée"}
   ```

   Clore (`"decision": "CLOSE"`, `macro.outcome`, `macro.closure`) si la cible est atteinte, l'invalidation touchée,
   le maillon principal infirmé, ou l'échéance passée (T-36).
2. **Ouvrir** les thèses candidates qui remplissent T-32 (question fermée et datée, chaîne et chaîne adverse dans une
   carte, mesure, invalidation, échéance), au plus deux par jour. Sans taux de base trouvable, conviction « faible »
   (T-34). Chacune passe par le contradicteur (§4) avant l'envoi :

   ```json
   {"kind": "these_macro", "subject": "BCE-HAUSSE-MARS-2027", "decision": "OUVERTE", "horizon_date": "AAAA-MM-JJ",
    "conviction": "faible", "verdict": "…mémo en une phrase…", "summary": "Ouverture : …", "body_md": "…mémo…",
    "macro": {"question": "La BCE relèvera-t-elle … alors que … ?", "domain": "banques centrales",
              "form": "convergence", "zones": ["EUR"], "risk": "moyen", "invalidation": "…",
              "measure": {"name": "…", "source": "…", "unit": "%", "entry": 54.7, "target": 45, "asof": "AAAA-MM-JJ"},
              "expressions": [{"instrument": "EURGBP", "direction": "short", "note": "…"}]},
    "pros_cons": [ … ], "watch": [ … ], "sources": [{"n": "C1", "title": "carte causale", "url": "carte:<id>"}, … ],
    "grade": 78, "review": "acceptee", "agent": "tâche planifiée"}
   ```

   Si la mesure d'une thèse n'est plus servie, appliquer T-35. Une expression peut être une classe :
   `{"class": "EUR/XXX", "direction": "short"}`.
3. **Des thèses macro aux tickers** (T-37) : lire `GET :8700/api/theses/board` (`theses_board`). Prendre au plus la
   ligne « à analyser » la mieux classée pour le daily, au plus les deux premières pour le weekly, et en écrire la
   thèse par instrument complète (kind `these`, `subject` de la thèse macro, gabarit §10.1, résultat T-22, niveaux si
   PRENDRE ou ATTENDRE, contradicteur). La conviction de la chaîne décide (T-23) ; la valeur de l'Edge Finder se cite,
   et un écart avec notre sens s'explique ; la foule, le COT et la saisonnalité vont dans le contexte, jamais dans le
   tableau.
4. **Weekly : rotation de la liste de suivi** : sortir du suivi actif les tickers sans thèse macro ni catalyseur, et
   désigner trois à cinq expressions à instruire dans la semaine, en partant des thèses macro ouvertes (le classement
   Edge Finder s'affiche pour information).
5. Les valeurs des exemples sont des gabarits : chaque chiffre enregistré vient d'une source datée.

**Tableau `pros_cons` en v0.5.** L'API attend encore des lignes pondérées. Une ligne par maillon de la chaîne
(`side` POUR) ou de la chaîne adverse (`side` CONTRE), `weight` 1 pour toutes, `category` = niveau de preuve
(`valide`, `documente`, `hypothese`). Le contexte n'y figure pas. Le solde que l'API calcule n'a plus de valeur de
décision (T-22) : son avertissement « solde sous 3 » est à ignorer jusqu'à l'alignement du code.

## 4. Contradicteur *(`contradicteur`, modèle distinct)*

Un second passage relit la version finale et la carte : relecture en six points (T-31 bis) pour le daily et le
weekly ; grille T-27 et seuil T-28 (70) pour les thèses. Il vérifie le niveau et la référence de chaque maillon, le
double comptage (T-67), les chiffres contre leurs sources, la reprise des avis de Léo. Une seule reprise (T-26). La
note va dans `grade`, le verdict dans `review` : `acceptee`, `a_reprendre` ou `rejetee`.

## 5. Enregistrement

`POST :8700/api/analyses` (ou `analysis_save`) :

```json
{"kind": "daily", "decision": "PAS_DE_THESE", "verdict": "…", "summary": "…", "regime": "…",
 "body_md": "## 0. Depuis le dernier daily et avis de Léo …", "sources": [{"n": "S1", "title": "…", "url": "…", "date": "…"}],
 "watch": [{"text": "…", "due": "AAAA-MM-JJ", "kind": "catalyseur"}], "resolve": [{"id": 12, "status": "confirmé",
 "resolution": "…"}], "grade": 80, "review": "acceptee", "model": "claude-…", "agent": "tâche planifiée"}
```

Vérifier la réponse (`ok`, `id`), puis `GET :8700/api/macro/daily` : la note apparaît dans l'onglet Daily macro.

## 6. Rendre compte

Quatre lignes : note enregistrée (id, date) ou « en attente de l'avis de Léo » ; thèses macro revues, ouvertes ou
closes (sujets) et maillons qui ont bougé ; sources périmées ou manquantes ; idées candidates à analyser. En cas
d'échec (service arrêté, source muette), le dire et ne rien enregistrer de partiel.

## Planification

| Tâche planifiée de Claude | Quand | Ce qu'elle fait |
|---|---|---|
| `horacle-daily-macro` | lun-ven vers 07:50 (07:40 plus le décalage de répartition de l'app) | daily du jour, si les avis de Léo sont écrits ; sinon collecte et compte rendu « en attente » |
| `horacle-weekly-macro` | samedi vers 09:40 | weekly de la semaine écoulée |

Elles tournent quand l'app Claude est ouverte et le Mac éveillé ; une exécution manquée part à la réouverture. Si le
daily attend l'avis de Léo, il se relance à la main une fois l'avis écrit. L'actualisation des données (agent launchd
`io.horacle.refresh`, 07:00, 12:00, 20:00, plus un passage toutes les 15 min) précède le daily.
