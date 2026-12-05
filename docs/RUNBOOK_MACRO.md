# Runbook — rédiger le daily et le weekly macro

Procédure suivie par un agent (tâche planifiée de Claude ou session à la main) pour produire le daily ou le weekly
de la doctrine de trading (`docs/DOCTRINE_TRADING.md`, §12 : T-29 à T-31 bis et §12.1). Ce runbook est
une procédure : il ne contient aucune règle de décision ; en cas d'écart, la doctrine fait foi. Tout est local : orchestrateur `http://127.0.0.1:8700`, Hub
`http://127.0.0.1:8000`, Research Platform `http://127.0.0.1:8001`. Outils MCP équivalents : `horacle-orchestrator`
(`freshness_status`, `macro_note`, `analysis_memory`, `macro_theses`, `theses_board`, `articles_catalog`, `analysis_save`), `research-platform`
(`paper_fulltext`). Aucune écriture hors de `POST /api/analyses` et des fichiers de travail du scratchpad.

## 1. État avant d'écrire

1. `GET :8700/api/ecosystem` : Hub et Research en ligne. Si l'un est arrêté :
   `POST :8700/api/services/{hub-api|research-api}/start`, attendre 30 s, revérifier. Sinon s'arrêter et le dire.
2. `GET :8700/api/freshness?refresh=1` : une source périmée ne prouve rien (doctrine de trading T-14, doctrine générale G-10). Si une source utilisée est
   périmée et rafraîchissable, `POST :8000/api/admin/data/refresh/{famille}` (famille lue dans `fix`) ou
   `POST :8000/api/refresh/{modèle}`, attendre, revérifier ; sinon la note le dit.
3. `GET :8700/api/macro/daily` (ou `weekly`) : dernière note, `late_days`, position du jour (thèses et analyses en
   cours), points de suivi ouverts et échus, thèses macro (`position.macro_theses`). `GET :8700/api/analyses/memory` :
   rappel du dernier daily et du weekly. Pour chaque thèse macro ouverte : `GET :8700/api/theses_macro/{subject}`
   (fiche, registre des preuves, journal, « ce qui changerait l'avis »).
4. Si la note existe déjà, ne rien refaire, sauf demande explicite. `note.day` est la date d'enregistrement (UTC) ;
   la séance couverte se lit dans la première ligne du corps. Weekly : un seul par semaine (lundi à vendredi, T-30) ;
   si une nouvelle version est demandée, elle remplace l'ancienne, dont l'id est signalé dans le compte rendu pour
   suppression (l'API n'a pas de route de suppression).

## 2. Collecte

- **Articles** : `GET :8700/api/research/articles?hours=24` (weekly : `hours=168`, `min_score=40`). Retenir les
  articles de type `cb`, `data`, `policy`, `flows`, `supply`, `geo`, `market` et les `opinion` de desks, par score
  puis importance. Lire chaque article retenu en texte intégral : `GET :8001/mcp/paper_fulltext?paper_id=<ref>`.
  Un article `gated` ou non lu n'est pas cité comme preuve. La lecture se délègue à des sous-agents légers (une
  fiche de l'étape A (doctrine de trading, §6) par article, faits chiffrés et datés seulement) ; la synthèse reste au modèle principal.
- **Hub** : Edge Finder (`/api/data/edge_finder`), régime et conditions financières, banques centrales
  (`/api/central_banks/detail`), Polymarket, rendements (`/api/yields`), zones monétaires, matières premières,
  positionnement (COT, retail), saisonnalité, agenda (`/api/events?hours=48`, weekly : `hours=192` ; le vendredi,
  l'agenda couvre les deux prochaines séances, donc jusqu'au mardi). Les heures servies à l'heure de Paris sont
  converties en UTC dans la note. Un chiffre du Hub servi sans date est daté du jour du relevé (T-20).
- Aucun chiffre de mémoire. Une source absente est dite « indisponible ».

## 3. Rédaction

Doctrine de trading §8 (rédaction, T-15 à T-20), puis les gabarits T-29 (daily, sections 1 à 7) et T-30 (weekly,
sections 1 à 9), annexes T-31. La première ligne dit la séance (ou la semaine) couverte ; le corps commence par la
section 0 (T-38). La dernière section du corps est toujours « Idées clés et thèses émergentes » (§12.1) : section 7
du daily, section 9 du weekly. Les limites de mots comptent la section 0 et le corps, pas les annexes ni les tableaux.

1. **Trouver la thèse du jour avant d'écrire** : en une phrase, ce que le marché se demande aujourd'hui et ce qui a
   changé dans sa réponse. Elle ouvre « L'essentiel » et commande l'ordre des sections.
2. **Pour chaque fait retenu**, appliquer T-15 (attendu, mécanisme, pricing et asymétrie). Un fait qui ne passe
   pas ce filtre va en tableau ou en annexe, ou n'est pas repris.
3. **Écrire en prose**, titres affirmatifs, sans puces dans l'analyse, sans renvoi `[Sn]` (T-17, T-20). Les sources
   vont dans le champ `sources` (titre, origine, date, url) et dans l'annexe C.
4. **Réserves sur les données** (divergences, dates à vérifier, marchés trop minces, sources périmées) : annexe B,
   une ligne chacune ; le corps ne garde que leur conséquence.
5. **Annexe A** : chaque point de suivi ouvert revu avec une valeur datée ; chaque point échu tranché et fermé dans
   l'envoi (`resolve`) ; nouveaux points (`watch`).
6. La section « Nos positions » reprend chaque ligne de la position du jour renvoyée par `/api/macro/*`. Une idée
   qui émerge est nommée comme candidate dans « Idées clés et thèses émergentes » ; elle n'est pas un trade tant qu'elle n'a pas sa thèse (gabarit §10.1,
   tableau §10.2, contradicteur §11).
6 bis. **Idées clés et thèses émergentes** (doctrine §12.1), dernière section du corps : deux ou trois idées clés et ce
   qu'elles impliquent pour le pricing ; les signaux faibles (fait peu commenté, ce qu'il faudrait observer) ;
   l'évolution des thèses ; les thèses candidates formulées en questions fermées et datées. Elle s'écrit en prose,
   après avoir relu toutes les fiches de l'étape A, y compris celles d'importance 1 : c'est là que se trouvent les
   informations peu commentées.
7. **Relecture éditoriale** par le contradicteur (T-31 bis) ; une seule reprise, puis publication avec les
   manquements restants listés en annexe. La note sur 100 de la grille T-27 est indicative pour le daily et le
   weekly (T-28).

## 3 bis. Thèses macro (doctrine de trading §12.2)

1. **Revoir** chaque thèse macro ouverte : relever sa mesure (valeur, source, date), ajouter les preuves nouvelles
   des deux côtés, trancher ses points échus. Si le jour lui a fait quelque chose, une entrée de journal :

   ```json
   {"kind": "these_macro", "subject": "BCE-HAUSSE-MARS-2027", "summary": "…ce qui a changé, ce que cela fait…",
    "macro": {"measure": {"now": 49.5, "asof": "AAAA-MM-JJ"}},
    "pros_cons": [{"reason": "…", "side": "CONTRE", "weight": 2, "category": "données", "date": "AAAA-MM-JJ"}],
    "resolve": [{"id": 31, "status": "confirmé", "resolution": "…"}], "agent": "tâche planifiée"}
   ```

   Clore (`"decision": "CLOSE"`, `macro.outcome`, `macro.closure`) si la cible est atteinte, l'invalidation touchée,
   les piliers tombés, ou l'échéance passée (T-36).
2. **Ouvrir** les thèses candidates de la section « Idées clés et thèses émergentes » qui remplissent T-32
   (question fermée et datée, mesure, invalidation, preuves des deux côtés, échéance), dans la limite fixée au §12.1
   de la doctrine. Sans taux de base trouvable, conviction « faible » (T-34). Chacune passe par le
   contradicteur (§4) avant l'envoi :

   ```json
   {"kind": "these_macro", "subject": "BCE-HAUSSE-MARS-2027", "decision": "OUVERTE", "horizon_date": "AAAA-MM-JJ",
    "conviction": "faible", "verdict": "…mémo en une phrase…", "summary": "Ouverture : …", "body_md": "…mémo…",
    "macro": {"question": "La BCE relèvera-t-elle … alors que … ?", "domain": "banques centrales",
              "form": "convergence", "zones": ["EUR"], "risk": "moyen", "invalidation": "…",
              "measure": {"name": "…", "source": "…", "unit": "%", "entry": 54.7, "target": 45, "asof": "AAAA-MM-JJ"},
              "expressions": [{"instrument": "EURGBP", "direction": "short", "note": "…"}]},
    "pros_cons": [ … ], "watch": [ … ], "sources": [ … ], "grade": 78, "review": "acceptee", "agent": "tâche planifiée"}
   ```

   Une idée sans ce minimum reste candidate dans « Idées clés et thèses émergentes ». Si la mesure d'une thèse
   n'est plus servie, appliquer T-35 (équivalent daté au registre, sinon clôture « non concluante »). Une expression peut être une classe :
   `{"class": "EUR/XXX", "direction": "short"}` (l'euro contre toutes les devises suivies).
3. **Des thèses macro aux tickers** (doctrine de trading T-37) : lire `GET :8700/api/theses/board` (outil MCP
   `theses_board`). Prendre au plus la ligne « à analyser » la mieux classée pour le daily, au plus les deux premières pour le weekly et en écrire la
   thèse par ticker complète : kind `these`, `subject` de la thèse macro, gabarit §10.1, tableau POUR / CONTRE, niveaux
   si PRENDRE ou ATTENDRE, contradicteur. Une lecture en désaccord (Edge Finder, foule) devient une preuve CONTRE.
4. Les valeurs de l'exemple sont des gabarits : chaque chiffre enregistré vient d'une source datée.

## 4. Contradicteur

Un second passage (sous-agent, modèle distinct si possible) relit la version finale : relecture éditoriale T-31 bis
pour le daily et le weekly, grille T-27 et seuil T-28 pour les thèses. Faits sourcés et datés, rien d'inventé,
pricing cité, position du jour couverte, points de suivi vérifiables. Une seule reprise (T-26). La note va dans
`grade`, le verdict dans `review` : `acceptee`, `a_reprendre` ou `rejetee`.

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

Quatre lignes : note enregistrée (id, date), thèses macro revues, ouvertes ou closes (sujets), sources périmées ou
manquantes, idées candidates à analyser. En cas
d'échec (service arrêté, source muette), le dire et ne rien enregistrer de partiel.

## Planification

| Tâche planifiée de Claude | Quand | Ce qu'elle fait |
|---|---|---|
| `horacle-daily-macro` | lun-ven vers 07:50 (07:40 plus le décalage de répartition de l'app) | daily du jour |
| `horacle-weekly-macro` | samedi vers 09:40 | weekly de la semaine écoulée |

Elles tournent quand l'app Claude est ouverte et le Mac éveillé ; une exécution manquée part à la réouverture.
L'actualisation des données (agent launchd `io.horacle.refresh`, 07:00, 12:00, 20:00, plus un passage toutes les
15 min) précède le daily.
