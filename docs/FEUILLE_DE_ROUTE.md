# Feuille de route — la salle de marché Horacle

But : un desk complet où chaque application apporte une fonction, et une seule. Les idées arrivent, sont
testées une fois, déployées sous contrôle, suivies en live, et chaque chiffre a une source unique.
Ce document dit **qui fait quoi** et **dans quel ordre**. Le détail de chaque chantier vit dans le dépôt concerné ;
ce qui a été fait est noté dans [MISES_A_JOUR.md](MISES_A_JOUR.md).

Mise à jour : 2026-11-27.

## Qui fait quoi

| Application | Rôle unique | Ne fait plus |
|---|---|---|
| **Research Platform** | le texte : ingestion, NLP, sentiment, recherche, calendrier, faits macro extraits des articles | — |
| **Horacle Hub** | les chiffres macro : modèles, régimes, ranking des zones, signaux Edge Finder, consensus des modèles | news GDELT, ton des banques centrales, calendrier (lus chez Research) ; backtest de stratégies tradables |
| **Thanos** | **l'unique moteur** de backtest et de validation, le générateur de stratégies, le ledger de **tous** les essais | — |
| **PropFirm Research Lab** | le déploiement : export MQL5, vérification en ticks réels (testeur MT5), règles prop firm, paniers, plan d'achat | ses moteurs Python de backtest (à terme, axe B) |
| **Track Record** | la vérité du live : relevés MT5 du VPS, transactions, rendement, creux, règles, attribution par stratégie | — |
| **Orchestrator** | la colle et l'écran : santé, pilotage, ponts en lecture, vues par fonction, digest, journal | rien ne s'y calcule, rien ne s'y possède |

Hors desk : Apply Tracker et Horacle OS (espace personnel).

Fil conducteur : **un identifiant de stratégie commun** (celui de Thanos), porté par l'hypothèse, le backtest,
le panier PropLab, le magic number de l'EA et le track record.

---

## A. Live et Track Record — *en cours*

Où : `Horacle Track Record` (+ vue **Live** de l'orchestrateur).

| | Étape | Statut |
|---|---|---|
| A1 | Reporter MQL5 en lecture seule (EA + service), ingestion, métriques, règles prop firm, API :8840, vue Live | **fait** (2026-11-27) |
| A2 | Installation sur le VPS (Antigravity) + Syncthing VPS → Mac (`docs/PONT_VPS.md`) | à faire (utilisateur) |
| A3 | `config/accounts.yaml` (comptes, phases, règles) et `config/strategies.yaml` (magic → stratégie) | à faire |
| A4 | Alertes : compte muet > 3 min, marge journalière < 1 %, règle violée → notification macOS | à faire |
| A5 | Courbe d'équité et rendement mensuel dans la vue Live | à faire |
| A6 | Rapprochement avec les relevés des prop firms (MetriX, etc.) | à faire |
| A7 | Autres comptes : live book Carver du Hub (MT5), IBKR (lecture seule) | plus tard |
| A8 | **Live vs backtest** : distribution des trades live comparée à celle du backtest de la même stratégie (calcul dans le Track Record, à partir du ledger Thanos) | après B2 |

Fini quand : chaque compte réel est visible en moins d'une minute, chaque trade est attribué à une stratégie,
et un écart au backtest déclenche une alerte.

## B. Moteur de backtest unique (Thanos) — *à lancer*

Où : `Thanos` (session Thanos), puis `propfirm research hub` (session PropLab).

**Décision : unifier sur Thanos par la parité, pas par la suppression.** Supprimer d'abord les moteurs PropLab
casserait des comparaisons en cours, alors qu'ils ont une sémantique propre : sortie au pire (stop avant objectif
dans la même barre), une position à la fois, résultats en R. On garde le testeur MT5 en ticks réels comme
**arbitre final** : c'est le seul qui exécute le vrai code de l'EA.

| | Étape | Où |
|---|---|---|
| B1 | Thanos importable comme bibliothèque (`thanos.backtest`, `thanos.validation`, `thanos.data`) + **API de jobs** (`POST /api/backtest` → `run_id`) pour l'orchestrateur | Thanos |
| B2 | **Ledger d'essais commun** : tout essai, quel que soit le demandeur (PropLab, Hub, générateur), est écrit dans le ledger Thanos. Le DSR et le PBO comptent enfin tous les essais | Thanos, puis PropLab |
| B3 | Contrat de stratégie : spécification → table de trades (en R et en devise) identique pour les deux moteurs | Thanos + PropLab |
| B4 | **Parité** : N stratégies du catalogue PropLab rejouées dans Thanos (`unified`, mode « pessimiste ») ; écart toléré défini à l'avance | PropLab |
| B5 | PropLab appelle Thanos ; ses moteurs `pfhub/backtest` et `pfhub/fast` sont gelés | PropLab |
| B6 | Retrait des moteurs gelés après un mois sans écart | PropLab |
| B7 | Hub : `carver/engine` reste tant que le live book tourne dessus ; parité avec `thanos.rules`, puis même chemin | Hub |

Données et coûts : un seul magasin (Thanos lit déjà les 34 Go de ticks de PropLab sans copie,
`thanos/data/propfirm_ticks.py`), un seul modèle de coûts, calibré sur MT5 (`calibrer_couts_mt5.py`).

Fini quand : il n'existe qu'un moteur de recherche, un ledger, un modèle de coûts.

## C. Génération automatique de stratégies — *après B2*

Où : `Thanos` (générateur), `propfirm research hub` (export MQL5).

Le générateur existe déjà dans PropLab (`tools/moteur.py`, `pfhub/moteur/`) : briques déclencheur × filtre ×
fenêtre × sortie, jumelles numpy / MQL5, budget d'essais annoncé avant le premier résultat, crible en 7 épreuves.

| | Étape |
|---|---|
| C1 | Définition des briques déplacée dans Thanos ; l'émission MQL5 reste une étape d'export de PropLab, lue depuis cette même définition |
| C2 | Chaque candidat est une hypothèse **pré-enregistrée** ; OOS verrouillé, jugé une seule fois |
| C3 | Lots planifiés par l'orchestrateur (service `role = "job"`), budget d'essais par lot affiché dans la vue Pipeline |
| C4 | Promotion vers le testeur MT5 puis le live : **toujours manuelle** |

Fini quand : un lot nocturne produit une liste courte, avec son seuil de bruit, sans gonfler le DSR.

## D. Recherche et macro — *à lancer*

Où : `Horacle Hub`, `Research Platform` (chacun dans sa session), vue **Macro** de l'orchestrateur.

| | Étape | Où |
|---|---|---|
| D1 | **Consensus des modèles** : une route du Hub qui expose, par zone / devise / actif, le signal de chaque modèle (sens, force, confiance, date) et leur accord. Brief : [`briefs/HUB_D1_consensus_desk.md`](briefs/HUB_D1_consensus_desk.md) | Hub |
| D2 | **Faits macro extraits des articles** : chaque article reçu donne des lignes structurées (indicateur, zone, valeur, période, réel / prévision / consensus, source, date). `fxcalls.py` (appels de change des desks) en est le premier cas. Brief : [`briefs/RESEARCH_D2_faits_macro.md`](briefs/RESEARCH_D2_faits_macro.md) | Research Platform |
| D0 | **Desk recentré sur 4 blocs du Hub** : Edge Finder (scoreboard + dashboard), ELSM, ranking des zones, daily macro digest. Les autres modèles restent dans le Hub et nourrissent Edge Finder | **fait** (2026-11-27) |
| D3 | Le Hub lit les news, le ton des banques centrales et le calendrier chez Research Platform (client `research_mcp` existant) ; retrait de `news/` GDELT + lexique | Hub |
| D4 | Vue **Macro** : par zone, la ligne des modèles (D1) à côté des faits et prévisions relevés dans les articles (D2) | Orchestrator |
| D5 | Briefing desk du matin : régime, agenda du jour, positions ouvertes (A), stratégies dont le régime est défavorable | Orchestrator (digest) |

Fini quand : pour une zone donnée, on lit en un écran ce que disent nos modèles et ce que disent les desks.

## E. Risque et book — *après A2*

Où : `Horacle Track Record` (calcul), vue **Live**.

E1 exposition nette par actif et par devise, tous comptes confondus · E2 corrélation des P&L entre comptes et
stratégies (deux comptes longs US100 = un seul pari) · E3 limites par compte et globales, alertes · E4 scénarios
de choc simples (−3 % indices, +2 % USD).

## F. Desk — *après A3 et B2*

Où : orchestrateur (`data/desk.db`, ses propres objets), vues par fonction.

F1 **Pipeline** : une colonne par étape (idée → hypothèse → significative → backtest IS → OOS → testeur MT5 →
démo → live → surveillée → retirée), une carte par stratégie avec son identifiant commun · F2 **Boîte à idées** :
papier Research, signal Edge Finder ou note → idée datée → hypothèse Thanos en un clic · F3 **Journal des
décisions** : pourquoi on alloue, pourquoi on coupe, règle de retrait.

## G. Infra et hygiène — *continu*

| | Étape | Statut |
|---|---|---|
| G1 | Orchestrateur versionné (git local, branches par famille) | **fait** (2026-11-27) · `OptiWealthSolutions/horacle_orchestrator` |
| G2 | Travail non committé : Thanos (32 fichiers de code), PropLab (15), `feature/horacle-ui` non poussée | à faire, dans chaque session |
| G3 | Santé des données : âge du cache du Hub, dernier export MT5, dernier run Thanos, dernier relevé live | à faire |
| G4 | Notification macOS quand un service tombe | à faire |
| G5 | Ports réservés : conflit détecté avant démarrage | à faire |

---

## Ordre

1. **A2–A4** : le live visible et alerté (sans track record, aucune décision n'est mesurée).
2. **B1–B2** : Thanos en bibliothèque + API, ledger d'essais commun.
3. **D1–D2** en parallèle : consensus des modèles (Hub), faits macro (Research).
4. **B3–B5** puis **C** : parité, puis générateur dans Thanos.
5. **E**, **F**, puis le reste de **D**.
