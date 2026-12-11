# Routine hebdomadaire : des briefs de la semaine aux analyses et thèses

La routine tourne chaque samedi matin (tâche planifiée `weekly-theses`) ou à la demande. Son but est d'accumuler de la donnée : des
analyses et des thèses datées, que le bilan jugera ensuite.

## Matière

- **Briefs de la semaine.** `briefs_week` (MCP) ou `GET /api/memory/week` renvoie les 7 jours finissant aujourd'hui : 5 jours
  ouvrés, plus le samedi et le dimanche s'ils ont un brief. Chaque passage garde le texte des lignes qu'il cite. Les jours ouvrés
  manquants sont listés : le dire, ne pas les inventer.
- **Banques centrales lues dans la semaine.** `cb_reads` (MCP) donne décision, ton, inflexion et lecture de marché.
- **Mémoire plus ancienne, seulement si elle sert.** `memory_search` avec la question de l'analyse. Seuls les passages proches
  (similarité ≥ 0,5) remontent. On ne relit pas tous les briefs.

## Étapes

1. **Lire la semaine.** Relever les 2 à 4 fils qui reviennent d'un jour à l'autre : même axe, même devise, même mécanisme. Un fil
   vu un seul jour n'est pas un fil.
2. **Pour chaque fil, une analyse.** Il s'agit d'une carte causale avec fiche (`causal_map_save` puis `causal_map_edit` avec
   `set_analysis`) :
   - une question fermée à échéance ;
   - les expressions ;
   - l'invalidation ;
   - des maillons vivants liés aux faits du Hub (`bind`).

   Si une analyse existe déjà sur le fil (`analysis_board`), la compléter au lieu d'en créer une.
3. **Preuves.** Lancer `analysis_evidence(search=true)`, relire les pièces proposées, retenir ou écarter. Ajouter les pièces lues
   dans les briefs ou les banques centrales avec `items` : fait daté et chiffré, puis interprétation.
4. **Contradicteur.** L'agent `contradicteur` relit chaque analyse et dit quel maillon est faux.
5. **Thèse.** `analysis_to_thesis` crée la thèse, ou la complète si elle est déjà ouverte. La confiance, le risque et « ce qui
   changerait cette vue » sont calculés (`docs/CONFIANCE_RISQUE.md`). Pas de prix, de stop ni d'objectif.
6. **Compte rendu.** Note `log_change` : analyses créées ou complétées, thèses ouvertes, jours manquants.

## Garde-fous

- Aucun chiffre absent des briefs, des lectures ou des données du Hub.
- Une thèse sans contradicteur le dit dans son résumé.
- Si moins de 3 briefs de jours ouvrés sont disponibles, la routine produit des analyses en brouillon, sans thèse.
