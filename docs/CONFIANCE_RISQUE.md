# Confiance et risque d'une thèse

Ce sont des mesures, pas des règles. Elles ne valident ni ne bloquent rien, la doctrine de trading étant en réécriture. Le code
est dans `orchestrator/analysis_engine.py` (`assess`). La route `GET /api/maps/{id}/score` et l'outil MCP
`analysis_score` les exposent. Elles s'affichent dans Macro › Analyse, panneau Analyse, et sont reprises dans la fiche de la thèse
(`macro.confidence`, `confidence_basis`, `risk`, `risk_basis`, `would_change`).

## Indice de confiance

Il estime la probabilité que la thèse soit gagnée à l'échéance. Le calcul suit trois temps.

1. **A priori.**
   - Point de départ : le taux de base conditionnel de la fiche (`base_rate` : p, sur n cas). Il est rétréci vers le taux
     sans condition p0, comme s'il valait K = 20 cas de plus : `(p·n + p0·K) / (n + K)`.
   - Un taux mesuré sur peu de cas compte donc peu.
   - Sans taux de base, l'a priori vaut 50 %.
2. **Mise à jour, en log-cote.** Chaque élément ajoute ou retire un pas.
   - Maillon vivant tenu (+) ou rompu (−) : 0,12 × force de la preuve du lien causal (validé 1, documenté 0,7, hypothèse 0,4).
   - Maillon « cours de l'instrument » : 0,06, car le prix est déjà en partie dans le taux de base.
   - Preuve retenue (news, banque centrale, brief) : 0,05 × son poids (1 à 3), POUR (+) ou CONTRE (−).
   - Maillon inconnu ou preuve seulement proposée : rien.
   - Le déplacement total est borné à ±0,75 en log-cote, soit environ ±18 points autour de 50 %. Les preuves corrigent le taux de
     base, elles ne le remplacent pas.
3. **Plafond.** Un maillon qui porte l'invalidation et qui est rompu plafonne la confiance à 25 %.

Le panneau affiche la décomposition terme à terme.

**Calibration.** Les poids sont un point de départ. Une fois une trentaine de thèses closes, on compare la confiance affichée à
l'ouverture au taux de réussite réel, par tranche de 10 points (score de Brier, Macro › Bilan), puis on ajuste K, les pas et la
borne. Le changement est consigné dans `docs/MISES_A_JOUR.md`.

## Risque

Le risque est un score de 0 à 100, moyenne des composantes disponibles. Une composante sans donnée est absente, pas comptée à 0.

| Composante | Mesure | Source |
|---|---|---|
| Volatilité | centile de la volatilité 21 j de la première expression sur un an | Hub `markets` (`vol21_p`) |
| Événements | publications à fort impact des devises de la thèse avant l'échéance (21 j au plus) : 7,5 points chacune, 15 pour une décision de banque centrale | calendrier économique |
| Positionnement | encombrement dans le sens de la thèse : centile COT ramené de 0 (personne) à 100 (tout le monde y est déjà) ; pour une paire, moyenne des deux jambes | Hub `cot` |
| Fragilité | 50 % × part des liens causaux en hypothèse, 25 % × part des maillons inconnus, 25 % × petit échantillon du taux de base (moins de 30 cas : 1 ; moins de 60 : 0,5) | carte, taux de base |

Niveaux : **faible** sous 35, **moyen** de 35 à 60, **élevé** au-dessus.

## Ce qui changerait cette vue

Rubrique de la fiche (`would_change`), sur le modèle du registre de Hawkline :

- chaque maillon qui porte l'invalidation (« si ce maillon se retourne… », avec sa valeur du moment) ;
- puis l'invalidation écrite.

## Preuves

Le registre POUR / CONTRE d'une thèse ne se limite pas aux prix. Chaque pièce donne :

- un **fait** daté et sourcé, avec les chiffres de la source ;
- son **interprétation**, c'est-à-dire ce qu'elle implique pour la thèse et par quel mécanisme.

Voir `orchestrator/evidence.py`. Les pièces sont proposées par la recherche (dépêches de Research Platform en texte intégral,
briefs, lectures des banques centrales, rangées par un LLM local). Elles n'entrent dans la thèse et dans la confiance qu'une fois
**retenues** par Léo ou par un agent. Une pièce qu'un agent a lue lui-même entre retenue (`analysis_evidence` avec `items`).
