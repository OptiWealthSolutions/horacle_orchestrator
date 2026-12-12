# Doctrine générale d'Horacle Capital

Version 0.4 du 12 décembre 2026 (projet initial du 5 décembre, à valider). Rédigée à partir des deux tours du questionnaire des doctrines
(5 décembre 2026) et des documents existants. Les passages marqués **(à fixer)** attendent une décision ; ceux
marqués **(proposition)** sont une recommandation à confirmer.

## 1. Objet, autorité et périmètre

### 1.1 Trois documents, et aucun autre

La doctrine d'Horacle Capital tient en trois documents. La méthode macro, adoptée le 12 décembre 2026 (décision de
Léo), remplace l'ancienne doctrine de trading supprimée la veille.

| Document | Objet |
|---|---|
| Doctrine générale (ce document) | Périmètre, objectifs, règles de risque, gouvernance et discipline communes à tous les comptes |
| Méthode macro (`docs/macroanalysis.md`) | L'analyse macro et les thèses de trading : déclencheurs, taux de base, fiche, suivi, clôture, cadence |
| Doctrine d'investissement | Les comptes IBKR : construction du portefeuille, sélection et valorisation des entreprises, taille, entrée, sortie, suivi |

Règles d'autorité :

- **G-1.** La doctrine générale prime. Une doctrine spécialisée peut durcir une règle générale, jamais l'assouplir.
- **G-2.** Quand deux règles s'appliquent à la même décision, la plus stricte l'emporte, toujours.
- **G-3.** Aucun autre document ne contient de règle de décision. Les autres fichiers (runbooks, documentation
  d'API, fiches techniques) disent comment exécuter une procédure, jamais quoi décider. Un document qui contredit
  la doctrine est obsolète, quel que soit son dépôt.
- **G-4.** Un agent (Claude, Gemini, Codex ou autre) lit ces trois documents et ne cherche pas de règle ailleurs. Si
  la doctrine ne tranche pas une question, il la pose à Léo et ne comble pas le vide par un autre fichier.

### 1.2 Comptes couverts

| Compte | Nature | Capital | Doctrine spécialisée |
|---|---|---|---|
| IBKR M | Capital propre, long terme | environ 30 000 € sur deux comptes **(à confirmer)** | Investissement |
| IBKR C | Capital propre, long terme, mêmes positions que M | environ 7 500 € **(à confirmer)** | Investissement |
| Compte FX | Capital propre, macro discrétionnaire et stratégies systématiques | 8 200 € au 30 novembre 2026 | Méthode macro pour les thèses ; limites du §5 |
| Comptes prop firm | Capital de la firme ; frais de challenge et capital propre engagés | comptes de 100 000 et 200 000 $ | Méthode macro pour les thèses ; limites du §5 |

Les comptes IBKR M et C portent les mêmes positions : ils sont gérés comme un seul portefeuille, en proportion de
leur capital.

## 2. Principes communs

Ces principes valent pour tout compte et toute décision. Ils sont numérotés pour être cités.

- **P1. Aucun chiffre sans source et date.** Une donnée sans source datée est « indisponible » ; elle ne sert pas de
  preuve.
- **P2. Une idée nomme un écart avec le prix.** Elle dit ce que le prix suppose, ce que nous attendons, et pourquoi
  l'écart se refermera. Sans écart nommé, il n'y a pas d'idée : « pas de thèse » est une conclusion valable.
- **P3. La falsification est écrite avant d'entrer.** Chaque position porte, dès l'entrée, les faits ou niveaux qui
  la rendraient fausse, distincts du bruit toléré.
- **P4. La taille découle du risque, jamais de la conviction.** La conviction décide si l'on entre ; le risque
  décide combien.
- **P5. On ne renforce pas une position dont la thèse est invalidée.** Une thèse invalidée se clôt ; la reprendre,
  c'est ouvrir une nouvelle idée, analysée comme telle.
- **P6. Pas de décision à chaud.** Aucune décision prise sous le coup d'une publication majeure ou d'un mouvement
  brutal ; chaque doctrine spécialisée fixe son délai (aujourd'hui : aucun pour le trading, qui n'a pas de règle de
  timing depuis la version 0.6 ; 48 heures après une information et pas le jour d'une baisse de l'indice de plus de
  3 % pour IBKR).
- **P7. Aucun ordre automatique, sauf une stratégie systématique validée.** Pour tout le reste, l'outil propose et
  Léo valide.
- **P8. Chaque décision est écrite.** Le journal donne la date, le compte, l'instrument, la décision, les règles
  appliquées (par leur numéro), la thèse en une phrase et ce qui l'invaliderait.

**(à confirmer)** Au second tour, la ligne R4 (principes non cochés au premier tour) n'a pas été modifiée. P2, P4,
P6, P7 et P8 sont donc retenus comme communs par défaut.

## 3. Objectifs

Un objectif se distingue d'une ambition : l'objectif est ce que la méthode doit tenir pour rester en place,
l'ambition ce qu'elle vise si tout fonctionne.

| Compte | Objectif | Ambition | Jugé sur | Source de la mesure |
|---|---|---|---|---|
| IBKR | 9 à 10 % par an, plancher de 4,5 % par an sur dix ans (bootstrap du Socle) | 15 % par an avec 10 % de volatilité | 5 ans glissants | Relevés IBKR |
| Compte FX | Espérance positive mesurée sur 30 trades journalisés | 50 % par an, après montée du risque par paliers | Par tranche de 30 trades | Journal du desk, puis Track Record |
| Prop firm | Revenu mensuel régulier, sans violation de règle de la firme | Quelques milliers d'euros par mois sur des comptes de 100 000 et 200 000 $ | Mois par mois | Relevés MT5 (Track Record) |

## 4. Flux entre comptes

- **G-5.** Les gains retirés des comptes prop firm se répartissent ainsi : 50 % au compte FX, 30 % aux comptes IBKR,
  20 % retirés pour vivre.
- **G-6. (proposition)** La répartition se fait à chaque retrait, au plus une fois par mois, et elle est écrite au
  journal.

## 5. Risque

### 5.1 Limites par compte

| Compte | Limites | Source détaillée |
|---|---|---|
| Compte FX | 1 % du capital au stop par trade ; 3 % de risque ouvert au plus ; 3 positions au plus ; à −10 % du capital de départ du plan, taille divisée par deux ; arrêt complet à −20 % **(proposition)** | §5.5 |
| IBKR | Ligne plafonnée au plus petit de 5 % du portefeuille et de 2 % ÷ CVaR 95 % à un an ; secteur plafonné à 10 % des satellites ; pire chute tolérée −25 % dans le mauvais cas sur dix | Doctrine d'investissement |
| Prop firm | Les règles de la firme, avec une marge interne plus stricte **(à fixer par compte)** ; après l'échec d'un challenge, pas de nouveau challenge avant 90 jours | §5.1 |

### 5.2 Seuil global

- **G-7.** Une perte mensuelle cumulée, en euros, sur l'ensemble des comptes (capital propre et frais de challenge)
  suspend toute nouvelle position jusqu'à une revue écrite. Montant : **(à fixer)**. Proposition : 5 % du capital
  propre (comptes IBKR et FX, soit environ 2 300 € au capital actuel), frais de challenge compris.
- **G-8.** Pas de plafond d'exposition par devise (décision du 5 décembre 2026). La couverture de change des comptes
  IBKR relève de la doctrine d'investissement.

### 5.3 Montée du risque sur le compte FX

- **G-9.** Le risque par trade ne monte que par paliers écrits. **(proposition)** Un palier exige 30 nouveaux trades
  journalisés avec une espérance positive, le plan respecté sur au moins 90 % d'entre eux, et aucun seuil de perte
  du §5.1 touché sur la période. Chaque palier relève le risque par trade d'un quart de point au plus (1 % puis
  1,25 %, puis 1,5 %).

### 5.4 Données et modèles

- **G-10.** Une décision qui dépend d'une donnée périmée est bloquée tant que la garde de fraîcheur la signale.
- **G-11.** Une stratégie systématique dont le moteur Edge signale l'usure (« érosion » ou « épuisé ») est revue
  avant toute nouvelle allocation.

### 5.5 Paramètres du desk (compte FX)

Le desk de l'orchestrateur lit ce bloc ; il porte les seules limites qui bloquent une position (la taille et le
risque, jamais l'idée).

```toml
version = "general-0.3"
capital_eur = 8200
risque_par_trade_pct = 1.0
risque_ouvert_max_pct = 3.0
positions_max = 3
tp1_part_pct = 50
time_stop_j = 20
disjoncteur_dd_pct = 10
arret_dd_pct = 20
fraicheur_max_h = 26
```

## 6. Gouvernance

### 6.1 Rôles

| Rôle | Tenu par | Ce qu'il fait |
|---|---|---|
| Décideur | Léo | Décide seul de toute position, de tout transfert et de tout changement de règle |
| Analyste | Un agent | Rédige l'analyse ou la note selon la doctrine spécialisée ; peut conclure « pas de thèse » |
| Contradicteur | Un agent distinct de l'analyste | Vérifie chaque chiffre et dit quel maillon il croit faux ; en trading il ne note ni ne bloque, en investissement il suit sa doctrine |
| Contrôles automatiques | Garde de fraîcheur, moteur Edge | Bloquent ou signalent, sans décider |

Le rôle d'Analyste est tenu par les agents de `agents/`, sans jamais déroger aux règles
`G-3` et `G-4`.

### 6.2 Changer une règle

- **G-12.** Seul Léo change une règle. Chaque changement est une nouvelle version du document concerné, avec la
  date, la règle modifiée et la raison, dans l'historique en bas du document.
- **G-13.** Un changement ne s'applique qu'aux décisions prises après sa date ; il ne requalifie pas une décision
  passée.

### 6.3 Revues

- **G-14.** La doctrine se relit chaque trimestre (première revue : mars 2027), et après tout incident grave.
- **G-15. (proposition)** Chaque décision se revoit à un mois et à douze mois : ce qui était attendu, ce qui s'est
  passé, ce qui relève de la méthode et ce qui relève de la chance. Les probabilités écrites dans les analyses sont
  notées par le score de Brier à chaque revue trimestrielle.

### 6.4 Critères d'échec

- **G-16.** Une méthode ne change que si son critère d'échec est atteint, ou par une décision écrite de Léo.
  - IBKR : rendement annualisé sur 5 ans glissants inférieur à 4,5 %.
  - Compte FX : **(à fixer)**.
  - Prop firm : **(à fixer)**.

## 7. Documents remplacés

À l'adoption des trois doctrines, les documents suivants sont supprimés (dans leur dépôt, en session dédiée), sauf
ceux gardés comme procédure technique, sans règle de décision :

| Dépôt | Document | Sort |
|---|---|---|
| Horacle Hub | `read_me_before_thesis.md` | Supprimé le 2026-12-11 |
| Horacle Hub | `prompts/macro_research_agent_system_prompt.md` | Supprimé le 2026-12-11 |
| Horacle Hub | `templates/reporting/` (instructions et gabarits de rapports) | Supprimés le 2026-12-11 |
| Orchestrateur | `docs/DOCTRINE_ANALYSE.md`, `docs/PLAN_TRADING.md`, `docs/GUIDE_LECTURE_MACRO.md` | Fusionnés dans la doctrine de trading, puis supprimés |
| Orchestrateur | `docs/DOCTRINE_TRADING.md`, `docs/RUNBOOK_MACRO.md` | Supprimés le 2026-12-11, remplacés par `docs/macroanalysis.md` |
| Orchestrateur | `docs/VEILLE_ENTREPRISES.md` | Gardé comme procédure, sans règle de décision |
| Orchestrateur | `docs/DOCTRINE_INVEST.md` | Fusionné dans la doctrine d'investissement, puis supprimé |
| Capitalis | `socle_regimes/STRATEGIE_SPEC.md`, `socle_regimes/WORKFLOW_STOCK_PICKING.md` | Règles fusionnées dans la doctrine d'investissement ; à retirer (session dédiée à Capitalis) |
| Capitalis | `docs/GUIDE_ANALYSE_QUALITATIVE.md`, `docs/CONSIGNES_RECHERCHE_QUALI_2026-10-29.md`, `docs/POLITIQUE_CHANGE_2026-10-29.md` | Fusionnés ; à retirer (session dédiée à Capitalis) |
| Capitalis | `docs/SCREENING_CRITERIA_RISK_PROFILES.md` | À retirer (session dédiée à Capitalis) |

Les deux pages de l'orchestrateur qui lisaient des documents de cette liste sont repointées : le Desk lit ses
paramètres dans le bloc toml du §5.5, la page Doctrine lit la doctrine d'investissement. Le code du Socle (Capitalis) lit ses seuils dans `config.yaml`, qui reste la source des
paramètres chiffrés et doit concorder avec la doctrine d'investissement.

## 8. Points ouverts

1. Montant du seuil global mensuel (G-7).
2. Arrêt complet du compte FX (proposition à −20 %) et marges internes des comptes prop firm (§5.1).
3. Critères d'échec du compte FX et des comptes prop firm (G-16).
4. Capital exact des comptes IBKR (§1.2).
5. Confirmation des principes P2, P4, P6, P7 et P8 comme communs (§2).
6. Prise de position à partir d'une thèse (ordre, taille, stop réel) et points ouverts de `docs/macroanalysis.md` §9.
7. Études engagées : moment d'entrée après une baisse du Nasdaq (littérature), règle de couverture de change (étude
   du 29 octobre 2026).

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.4 | 2026-12-12 | Méthode macro (`docs/macroanalysis.md`) adoptée comme troisième document |
| 0.3 | 2026-12-11 | Doctrine de trading supprimée (à réécrire) ; paramètres du desk déplacés au §5.5 |
| 0.2 | 2026-12-07 | Précision en `§6.1` sur la répartition du rôle d'Analyste entre les agents spécialisés de `agents/` (routage `instructions.md`, `DOCTRINE_TRADING.md §21`, `DOCTRINE_INVESTISSEMENT.md §19`) |
| 0.1 | 2026-12-05 | Projet tiré des deux tours du questionnaire et des documents existants |
