# Moteur Edge : usure de l'alpha et fenêtre OOS vierge

Page : **Trading › Alpha & OOS** (`#strategies/edge`). Code : `orchestrator/edge.py`. Routes : `GET /api/edge`,
`GET /api/edge/oos`, `POST /api/edge/oos/run`, `POST /api/edge/oos/targets/{jambe}`. Outil MCP : `edge_status`.
Tests : `tests/test_edge.py`.

Deux questions, deux moteurs :

1. **L'avantage de chaque stratégie s'use-t-il ?** (alpha decay, sur tout l'historique disponible)
2. **Tient-il sur des données que personne n'a jamais vues ?** (OOS vierge, alimentée chaque semaine)

## 1. Alpha decay

### Univers et données (lecture seule)

| Objet | Source | Unité |
|---|---|---|
| Jambes des paniers actifs du PropFirm Lab | `pfhub.banc.donnees.trades()` appelé dans l'environnement du laboratoire, export gardé dans `data/edge/lab_trades.parquet` (repli : `research/programme/kpi/trades.parquet`) | R par trade, daté à la sortie |
| Paniers actifs (non archivés de `research/banc/paniers.json`) | somme pondérée (`poids`) des R quotidiens des jambes, jours ouvrés sans sortie à zéro | R par jour |
| Stratégies Thanos | dernier run de chaque `stratégie@version` dans `runs/ledger.jsonl` ayant un `timeseries.parquet` | rendement quotidien |

Les fenêtres de référence sont celles des projets : IS du laboratoire 2022-01-03 → 2025-12-31, OOS du laboratoire
2026-01-01 → dernier trade ; Thanos : `oos_start` du run s'il existe, sinon tout l'historique fait office d'IS.

### Mesures

- **IS, OOS, 12 mois** : espérance en R (jambes) ou Sharpe annualisé (paniers, Thanos) sur chaque fenêtre.
- **Rapport OOS / IS** et **écart significatif** : z de la moyenne OOS (ou des 12 derniers mois) contre l'espérance
  IS, avec l'écart-type observé. Seul un z < −1,65 compte : un OOS court et bruité sous l'IS n'est pas une usure.
- **Pente** : régression des R sur le rang du trade (jambes) ou des rendements quotidiens sur le temps en années
  (paniers, Thanos). t < −1,65 = l'espérance baisse avec le temps. Pour une jambe, si la pente est significative,
  la droite donne une **fin d'espérance projetée** (date où l'espérance ajustée passe sous zéro, au rythme de trades
  observé).
- **Rupture CUSUM en cours** : cumul des écarts à la référence sur le segment surveillé (après l'IS, ou les 30 %
  les plus récents s'il n'y a pas de séparation), chute depuis son plus haut jusqu'à aujourd'hui rapportée à
  σ·√k. Seuil z ≥ 2,5 (le sommet est choisi après coup). Une baisse ancienne et rattrapée ne compte pas.
- **Série glissante** : espérance sur une fenêtre de trades (jambes) ou Sharpe sur un an (paniers, Thanos).

### Statut

| Statut | Règle |
|---|---|
| Trop peu de données | moins de 30 trades ou 120 jours |
| Sans avantage IS | espérance ou Sharpe IS ≤ 0 : il n'y a rien à user |
| Intact | aucun des signes ci-dessous |
| Érosion | au moins un signe : OOS < ½ IS significatif, 12 mois < ½ IS significatif, pente négative significative, rupture en cours, OOS négatif (même non significatif, signalé comme tel) |
| Épuisé | 12 derniers mois nuls ou négatifs **et** au moins un signe significatif |

Calibration (tirages simulés, 600 trades dont 200 OOS, `tests/test_edge.py`) : une stratégie restée stable reste
« intact » environ 9 fois sur 10 ; une stratégie dont l'espérance tombe à zéro hors échantillon est signalée dans
100 % des cas, et dans environ 70 % des cas quand elle tombe de moitié.

Ces statuts sont ceux du moteur Edge. Ils ne remplacent pas le statut que le laboratoire attribue à une ligne
(colonne « labo »), qui reste la décision du laboratoire.

## 2. Fenêtre OOS vierge

### Principe

- **Ouverture** : lundi **2026-12-07**, la même date pour toutes les stratégies (décision du 2026-12-04). Aucune donnée
  antérieure n'y entre jamais.
- **Cadence** : chaque samedi à 06:00 (marchés fermés), la semaine close (lundi → vendredi) est rejouée dans le
  Strategy Tester MT5 du VPS Honor, en ticks réels (`Model=4`), **une jambe à la fois** (un seul terminal).
- **Réglages gelés** : expert, symbole, unité de temps et entrées (`réglages` du catalogue) sont figés dans
  `data/edge/oos_config.json` et hachés à chaque passe. Si le hachage d'une jambe change après sa première semaine,
  les semaines suivantes sont marquées `contaminated` (astérisque dans la page) et sortent du cumul vierge.
- **Conversion en R** : le testeur impose un risque fixe (`InpRisqueAuto=false`, `InpRisquePct=1.0`, dépôt
  100 000 $), donc 1 R = 1 000 $ ; R d'un trade = profit net (profit + commission + swap) ÷ 1 000.
- **Registre** : `data/edge/oos_ledger.jsonl`, en ajout seul. Chaque ligne = un état d'une (semaine, jambe) :
  `queued` → `done` (trades, P&L, liste des R) ou `failed` (erreur du job) ; `skipped` pour une jambe sans EA MT5.
- **Verdict** (à partir de 5 trades) : z de l'espérance OOS vierge contre l'espérance IS du catalogue
  (`E[R] IS`, chiffre du laboratoire tel quel). z > −1,65 : « conforme à l'IS » ; sinon « sous la promesse de l'IS ».

### Couverture

- Jambes avec EA MT5 (`HoraclePF\<EA>.ex5`) : couvertes.
- Jambes futures NQ sans EA MT5 (`fut_onb`, `fut_vwa`, `lit_nza_nq`, `orbs_n2_nq`) et stratégies Thanos (Python) :
  hors moteur MT5, consignées `skipped`. Elles restent suivies par l'alpha decay.

### À vérifier avant la première passe (samedi 2026-12-12)

1. Chaque expert existe compilé sur le VPS sous `MQL5\Experts\HoraclePF\` (seul `Horacle_PF_ses.ex5` a déjà tourné).
2. Les symboles du courtier du VPS (`US100.cash`, `GER40.cash`, `XAUUSD` par défaut) : à corriger dans
   `data/edge/oos_config.json` ou par `POST /api/edge/oos/targets/{jambe}` **avant** l'ouverture, sinon la
   correction marquera la jambe comme modifiée.
3. Les EA sans `HoraclePropfirm.mqh` (v4, onb, orb, bougie ATR) ignorent `InpRisquePct` : leur conversion en R
   suppose leur propre réglage de risque ; à aligner sur 1 % ou à renseigner par jambe.

### Relancer une semaine

`POST /api/edge/oos/run {"week": "2026-12-07"}` (un lundi, semaine close) met en file la prochaine jambe manquante ;
`"dry_run": true` prépare le `tester.ini` sans rien lancer. La boucle de l'orchestrateur (toutes les 5 min) rapatrie
les jobs terminés et enchaîne les jambes suivantes.
