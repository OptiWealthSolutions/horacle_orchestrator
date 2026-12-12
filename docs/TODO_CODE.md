# Todo orchestrateur : code et technique

Ce qui reste à faire dans le code et l'infrastructure de l'orchestrateur. Les décisions et axes de fond restent dans
[PLAN.md](PLAN.md) et [FEUILLE_DE_ROUTE.md](FEUILLE_DE_ROUTE.md), le travail fait dans
[MISES_A_JOUR.md](MISES_A_JOUR.md).

Tenue : chaque entrée porte sa date d'ouverture ; une entrée faite est supprimée d'ici et notée dans MISES_A_JOUR.md.

## Priorité

- [ ] **Réparer le testeur MT5 isolé du VPS** (ouvert le 2026-12-12).
  - **Symptôme** : l'OOS vierge échoue, `symbol US100.cash not exist`.
  - **Cause** : `C:\HoracleVPS\mt5_tester` a été créé le 1er décembre avec la seule base `MetaQuotes-Demo`. `vps.py` ne
    copie `config` et `bases` que s'ils manquent : la base `FTMO-Demo`, apparue ensuite, n'y est jamais arrivée.
  - **À faire** : copier dans le testeur la configuration et la base du terminal qui porte `FTMO-Demo`, identifiants du
    compte démo compris (accord de Léo à obtenir : le testeur se connectera au compte en plus du terminal en service).
    Faire choisir ce terminal d'après le serveur voulu, pas d'après la date de modification du dossier.
  - **Contrôle** : un seul backtest, lancé à la main (`POST /api/edge/oos/run`, `week` 2026-12-07).
- [ ] **Réactiver l'OOS automatique** une fois le testeur réparé (ouvert le 2026-12-12) : `auto` à `true` dans
  `data/edge/oos_config.json`, puis vérifier que la semaine du 7 décembre passe.

- [ ] **Taux de base dans le Hub** (2026-12-12) : module `base_rate` (grille nocturne en cache), scan des déclencheurs chaque
  matin, relevé quotidien de Tendance (divergence), historique CFTC long. Spécification : `docs/macroanalysis.md` §5. D'ici là,
  scripts `docs/prototypes/base_rate_*.py`.
- [ ] **Compléter les trois thèses du 2026-12-11** (2026-12-12) : or, AUD/JPY et WTI sont ouvertes sans déclencheur, pricé ni
  niveaux dans leur fiche.

## À vérifier

- [ ] **Preuves et banques centrales sur la vraie base** (2026-12-11) : testées sur une copie seulement. Lancer
  « Chercher des preuves » sur les cartes Or, AUD/JPY et WTI, et relire les premières lectures de `/api/cb/reads`.
- [ ] **Conférences de presse des banques centrales** (2026-12-11) : seuls les textes publiés sont lus. Vérifier que
  Research Platform ingère les transcriptions (FOMC en particulier).
- [ ] **Routine `weekly-theses`** (2026-12-11) : relire le résultat de son premier passage.
- [ ] **Deux tests intermittents** (2026-12-11) : `test_today_dashboard_four_blocks` et
  `test_vps_positions_telegram_and_watchdog` ont échoué le 11, le second est passé le 12. Probable dépendance à la date
  ou à l'heure.

## Ménage

- [ ] **Plugins claude.ai** (2026-12-12, à faire par Léo) : désactiver lseg, daloopa, bigdata, brightdata, zocks, finance,
  operations, engineering, product-management, enterprise-search, cowork-plugin-management (Customize › Plugins).
- [ ] **Branches gardées, non fusionnées** (2026-12-12) : refontes `redesign/hero-b|c` et config Cloudflare (site), refonte
  UI de mai (Capitalis), sauvegarde WIP (Horacle OS), deux branches distantes du Hub, ancien orchestrateur, `main` GitHub
  de PropFirm. À supprimer quand Léo les juge mortes.
- [ ] **Travail non commité laissé en place** (2026-12-12) : 36 pages modifiées du site (jugées mauvaises par Léo), EA
  `HoraclePropfirm.mqh` modifié dans le worktree `vigorous-chatelet`, refonte de mai dans `naughty-pare`, caches du Hub
  suivis par git (à sortir du suivi), `learning_hub` (dépôt public).
- [ ] **Charte** (2026-12-11) : `scripts/design_sync.sh push` pour recopier Horacle UI dans les autres projets, à la
  demande de Léo.

## Plus tard

- [ ] **Gaz européen quotidien** : la clé AGSI est gratuite, à demander par Léo ; d'ici là, fin de mois Eurostat.
- [ ] **Mines (USGS)** : changer `USGS_ITEM` dans `src/intel/macro_store.py` du Hub à chaque édition (février).
- [ ] **Recalibrer la confiance des thèses** après une trentaine de thèses closes
  ([CONFIANCE_RISQUE.md](CONFIANCE_RISQUE.md)).

## Sécurité (à faire par Léo)

- [ ] **Révoquer la clé d'API Hawkline** collée dans une conversation (2026-12-11).
