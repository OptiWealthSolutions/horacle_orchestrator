# Mises à jour — écosystème Horacle

Une entrée par changement notable, la plus récente en haut : date, axe de la [feuille de route](FEUILLE_DE_ROUTE.md),
quoi, où (dépôt · branche), agent. Chaque agent l'ajoute en fin de chantier, dans le même commit que le changement
quand il touche l'orchestrateur ; pour un autre dépôt, aussi par une note (`POST /api/changes/note`).

## 2026-12-12

- **B** : **seuil du mouvement inhabituel porté de 2,5 à 3 σ** (orchestrateur · `refactor/doctrine-entonnoir`), décision de
  Léo. Agent : Claude Code.
  - Entre 2,5 et 3 σ : alerte, pas de thèse. Mesure et tableau dans `docs/macroanalysis.md` §5.2.
  - `docs/prototypes/base_rate_scan.py` : scan des déclencheurs de prix et de COT (historique public de la CFTC), une seule
    grille de niveaux pour tous.

- **B** : **monnaie, réserves et matières premières** (Hub · `new_window`, orchestrateur · `refactor/doctrine-entonnoir`).
  Agent : Claude Code.
  - Hub, FX : section Liquidité. Masse monétaire et réserves de neuf zones, rang dans l'histoire, écarts entre zones, liens
    avec la devise, monnaies des réserves mondiales.
  - Hub, onglet Commodities après FX : 20 matières premières, ruptures de corrélation, moteurs macro, ratios, courbes à
    terme, stocks américains et européens, réserves par pays. Outils MCP `liquidity` et `commodities`.
  - World Monitor : couche Réserves (touche 5), douze mesures au choix, et deux rubriques dans le volet du pays.
  - Sources gratuites : FMI, banques centrales, FRED, EIA, JODI, Eurostat, LBMA, USGS, TradingView.
  - Corrigé : courbes à terme, stocks de Cushing, réserve stratégique et détenteurs d'or étaient codés en dur dans
    l'ancienne page matières premières du Hub.

- **B** : **méthode macro en vigueur, anciennes règles retirées** (orchestrateur · `refactor/doctrine-entonnoir`, Hub ·
  `new_window`). Agent : Claude Code.
  - `docs/macroanalysis.md` adopté par Léo : seule méthode d'analyse macro et de thèse. Doctrine générale 0.4, instructions,
    agents, MCP (`analysis_doctrine` la sert par défaut), page Guide et `GET /api/desk/method` y renvoient.
  - La fiche porte déclencheur, pricé, taux de base et niveaux (entrée, cible, invalidation). Un champ manquant donne un
    avertissement, jamais un blocage. L'avertissement « sans contradicteur » disparaît.
  - Hub : plus d'exclusion des indices, de R:R minimum, de seuil Edge Finder, de veto catalyseur, de texte réécrit, de note
    sur 100 ni de thèse créée automatiquement. L'audit juge l'invalidation sur la clôture de séance.

- **Ménage des agents** (tous les dépôts). Agent : Claude Code.
  - `CLAUDE.md` court = source unique ; `GEMINI.md` l'importe. Orchestrateur : `instructions.md` court, architecture dans
    `docs/ARCHITECTURE.md`. Plus de passages délégation ni relecture.
  - `scripts/agent_rules.py` écrit un bloc court, une seule fois par dépôt.
  - Branches `prompt-hygiene` closes ; Thanos : panier NQ et onglets plus rapides fusionnés ; Hub : relais TradingView
    de l'agenda (ForexFactory répond 403) ; Capitalis : socle 5 à 7 fois plus rapide, sorties identiques.
  - Skills globaux, `aidesigner`, `splicekit`, `claude-mem`, MCP morts et hooks graphify retirés ; dépôt Capitalis privé.

- **Correctif** : **OOS vierge, plus de relance en boucle** (orchestrateur · `refactor/doctrine-entonnoir`). Agent : Claude Code.
  - Un backtest échoué était remis en file toutes les 5 min, avec une alerte Telegram à chaque fois. Deux essais au plus
    désormais, puis la semaine attend (`edge.MAX_ATTEMPTS`).
  - Le moteur attendait le statut `done` alors que le VPS écrit `completed` : un backtest réussi aurait été noté en échec.
  - Reste ouvert : le testeur MT5 isolé du VPS n'a que la base `MetaQuotes-Demo`, pas `FTMO-Demo` (`US100.cash not exist`).

## 2026-12-11

- **B** : **preuves des thèses, mémoire des briefs, lecture des banques centrales, confiance et risque**
  (orchestrateur · `refactor/doctrine-entonnoir`). Agent : Claude Code.
  - **Preuves** (`orchestrator/evidence.py`). Le registre POUR / CONTRE reprend le modèle public de Hawkline : chaque pièce est
    un fait daté et sourcé (news, banque centrale, brief), suivi de son interprétation pour la thèse.
    - La recherche lit les dépêches de Research Platform en texte intégral, la mémoire et un LLM local (CLI `claude -p`) range
      chaque pièce.
    - Une pièce n'entre dans la thèse qu'une fois retenue.
    - Exposé par `/api/maps/{id}/evidence` et l'outil MCP `analysis_evidence`.
  - **Mémoire** (`orchestrator/memory.py`). Les briefs du Hub sont découpés en passages, avec les lignes qu'ils citent, puis
    vectorisés en local (Ollama, `qwen3-embedding:0.6b`).
    - Une analyse ne relit que les passages proches de sa question (similarité ≥ 0,5).
    - L'appel toutes les 30 min fait aussi rédiger le brief du jour, week-end compris.
    - Exposé par `/api/memory/search|briefs|week` et les outils MCP `memory_search`, `briefs_week`.
  - **Banques centrales** (`orchestrator/cb_watch.py`). Toutes les 10 min, les communiqués, évaluations, déclarations de
    conférence et minutes ingérés par Research sont lus en texte intégral (PDF compris).
    - Le LLM en tire la décision, le taux, le ton et son inflexion, les points clés chiffrés, la suite et la lecture de marché.
    - Une décision publiée au calendrier dans les 3 dernières heures déclenche une ingestion de Research.
    - Chaque lecture produit une alerte et entre en mémoire.
    - Exposé par `/api/cb/reads|scan` et l'outil MCP `cb_reads`.
  - **Confiance et risque** (`analysis_engine.assess`, `docs/CONFIANCE_RISQUE.md`). Ce sont des mesures, pas des règles.
    - Confiance : taux de base rétréci, déplacé en log-cote par les maillons et les preuves retenues, plafonné quand
      l'invalidation est rompue.
    - Risque : volatilité, événements avant l'échéance, encombrement COT, fragilité.
    - Repris dans la fiche de la thèse (`risk_basis`, `would_change`).
    - Exposé par `/api/maps/{id}/score` et l'outil MCP `analysis_score`.
  - **Interface.**
    - Macro › Analyse : sections Confiance et risque, puis Preuves (Chercher, Retenir, Écarter).
    - Nouvel onglet Macro › Briefs et BC : historique des briefs, lectures des banques centrales, recherche dans la mémoire.
  - **Routine hebdomadaire** (`docs/ROUTINE_HEBDO.md`, tâche planifiée `weekly-theses`, le samedi à 9 h). Elle reprend les briefs
    de la semaine, puis ouvre analyses, preuves, contradicteur et thèses.

- **B** — **Moteur d'analyse et onglet Analyse ; World Monitor en direct** (orchestrateur · `refactor/doctrine-entonnoir` ;
  Hub · `new_window`). Agent : Claude Code.
  - `orchestrator/analysis_engine.py` : une carte causale devient une analyse vivante. Fiche (clé `analysis` :
    question, expressions sans prix, échéance, invalidation et maillons qui la portent, taux de base) ; maillons
    vivants (`horacle.bind`) liés à un fait du Hub (cours, Tendance, COT, surprise, sentiment des news par zone,
    dernière publication), confrontés à l'état affirmé ou à un seuil : tenu, rompu, inconnu. Veille toutes les
    15 min : un maillon qui casse (ou se rétablit) dépose une alerte. Routes `/api/maps/{id}/live|context|thesis`,
    `/api/analysis/facts|board|cites|watch` ; MCP `analysis_context`, `analysis_board`, `analysis_facts`,
    `analysis_to_thesis` ; opérations `bind`, `expect`, `set_analysis` dans `causal_map_edit`.
  - Macro Research › Analyse (ex-Recherche macro) : badge vivant sur chaque nœud lié, panneau Analyse (fiche,
    maillons, verdict), « Créer la thèse » : thèse macro sans niveaux, registre POUR (maillons tenus) / CONTRE
    (rompus), sources et renvois au Hub. Lecture LLM = contexte complet de l'analyse.
  - Hub : volet de droite (Tendance, COT, Marchés, FX, Infos) « Analyses UMAMI qui lisent ce fait » (`/api/intel/cites`).
  - World Monitor : chaleur en bleu (médias) et rouge (publications fortes), teinte selon l'intensité ; couche Direct
    (`/api/world/pulse`, 20 s) : point par pays qui clignote à chaque nouvelle dépêche, squawk ou publication,
    fil en direct filtrable par pays, notifications (coupables).

- **B** — **News à trois sources et sentiment par zone, COT par paires, Brief en lecture rapide, World Monitor
  repensé, UMAMI** (orchestrateur · `refactor/doctrine-entonnoir` ; Hub · `new_window`, `feature/news-zones-cot-paires` ;
  Research Platform · `main`). Agent : Claude Code.
  - Hub › Infos : TradingView (news-mediator, économie + forex) en troisième fournisseur ; chaque dépêche porte le score
    et le sentiment de Research Platform (embeddings), sinon le lexique du Hub ; bandeau « sentiment par zone »
    (`/api/intel/news/zones`) qui croise le fil pondéré (récence, score, reprises) et l'indicateur calibré de RP
    (percentile, σ), attention 2 j / 7 j, thèmes émergents, lecture convergente / divergente ; clic = filtre du fil.
    RP : `/mcp/articles_catalog` expose le sentiment par article.
  - Hub › COT : onglet Paires (28 paires : écart des deux jambes, poussée de chaque jambe sur 4 semaines, jambe
    motrice). Bandeaux de chiffres d'une seule ligne dans toutes les vues (requêtes de conteneur). FX : palette lisible
    dans les deux thèmes. Drapeaux devant zones, contrats de devises et paires.
  - Hub › Brief : chaque axe = titre, accroche, surprises et mouvements en graphique ; texte complet replié.
  - Fraîcheur : fournisseurs du fil (Hub, RP, TradingView) dans `/api/status` (6 h de marché ouvert) ; mémos COT liés
    au fichier, le rapport du vendredi paraît dès sa publication. Le Hub revalide ses JS / CSS (`no-cache`).
  - World Monitor : d3, topojson et l'atlas servis en local (plus de CDN) ; thème sombre ; direct Bloomberg relu sur
    la chaîne YouTube toutes les 10 min (`/api/world/live`, repli bloomberg.com/live) ; fenêtre redimensionnable
    (coins, tailles S / M / L, position gardée) ; flèches fines orientées, survol = détail du flux, clic = partenaire ;
    légende par couche ; recherche de pays, zoom, raccourcis (1, 2, 3, B, Échap).
  - L'orchestrateur s'appelle UMAMI dans l'interface (barre commune, titres) ; dépôt et services inchangés.

- **B** — **Macro Research réduit à Thèses et Recherche macro ; World Monitor ; brief du matin par LLM**
  (orchestrateur · `refactor/doctrine-entonnoir` ; Hub · `new_window`, `feature/brief-llm`).
  - Vues Analyses, Daily, Weekly, Bilan et News & Calendrier retirées (anciennes adresses → Thèses). Thèses : cartes en
    un coup d'œil (à venir, ouvertes, closes), lues dans le Hub ; « Ouvrir » mène au dossier du Hub. Thèse d'essai
    BRENT short (analyse 28, ATTENDRE).
  - World Monitor (`/monitor`, nouvel onglet ; `orchestrator/bridges/world.py`, `/api/world/*`) : carte d3-geo et
    world-atlas, chaleur par pays (news et publications du Hub), zones monétaires, liens commerciaux (UN Comtrade,
    aperçu public, cache `data/world/`), volet du pays (macro, publications, trois articles), Bloomberg en direct dans
    une fenêtre mobile. Le dépôt koala73/worldmonitor (AGPL, TypeScript avec build) a servi de modèle, pas de code.
  - Hub : brief du matin rédigé par Claude (Gemini en relais) selon un mode d'emploi fixe, lignes numérotées citées ;
    l'actualisation de 07:00 le déclenche. Ancienne partie « Rapport du jour » retirée du Brief. Calendriers du plus
    récent au plus ancien.
  - Tâches planifiées `horacle-daily-macro` et `horacle-weekly-macro` supprimées.

- **B** — **Doctrine de trading et thèses supprimées, Tendance remplace Edge Finder** (orchestrateur ·
  `refactor/doctrine-entonnoir` ; Hub · `new_window`). Demande de Léo : repartir de zéro sur les règles de trading la
  semaine prochaine, construire d'abord les outils d'analyse.
  - `docs/DOCTRINE_TRADING.md`, `docs/RUNBOOK_MACRO.md` et `docs/briefs/` supprimés ; doctrine générale v0.3, dont le
    §5.5 porte les paramètres du desk. 12 thèses et 28 points de suivi supprimés de la base (sauvegarde
    `data/backups/orchestrator_avant-suppression-theses_2026-12-11.db`).
  - Desk, analyses, faits, fraîcheur et UI lisent la Tendance du Hub (`/api/intel/trend`) ; plus d'appel à Edge Finder
    ni à ELSM.
  - Hub : `read_me_before_thesis.md`, `chat.md`, le prompt macro et les gabarits de rapport supprimés ; `CLAUDE.md`
    devient l'unique fichier de consignes d'agent.
- **B** — **Alerte COT : bascule net vendeur ↔ net acheteur au-delà d'un seuil** (`orchestrator/alerts.py`, réglage
  `cot_flip_pct`, 5 % par défaut). Relevé chaque heure sur le tableau COT du Hub.
- **B** — **Pont analyses ↔ Hub** (`orchestrator/bridges/hub.py`, `/api/hub/context`, `/api/analyses/{id}/hub`, MCP
  `analysis_hub_context`) : une analyse affiche Tendance, cours, COT, agenda, articles et idées du Hub, et garde ses
  références (colonne `hub`).
- **B** — **Hub : Brief en journal, comparaison Tendance, graphiques en courbes** (Hub · `new_window`,
  `feature/brief-journal`). `/api/intel/brief` écrit une entrée (graphique, sources, idée de thèse) quand une
  information ressort ; Tendance compare 2 à 4 actifs ; moteur SVG maison, Lightweight Charts et son logo retirés.

## 2026-12-10

- **B** — **Doctrine de trading v0.6 : l'analyse macro en entonnoir, sans veto ni timing** (`docs/DOCTRINE_TRADING.md`,
  `docs/DOCTRINE_GENERALE.md`, `docs/RUNBOOK_MACRO.md`, `agents/`, `instructions.md`, `CLAUDE.md`, `GEMINI.md`,
  `orchestrator/bridges/desk.py`, `orchestrator/analyses.py`, `orchestrator/store.py`, tests). Demande de Léo : une
  analyse qualitative qui relie idées, concepts et données clés, puis les interprète, comme les rapports de l'été.
  - Doctrine de trading réécrite (7 775 → 2 926 mots) : lire, relier, interpréter, approfondir. Léo décide ; le
    contradicteur dit quel maillon est faux, sans note ni blocage.
  - Agents : 10 → 6 ; `central-banks-specialist`, `fx-rates-specialist`, `commodities-specialist` et
    `technical-execution-strategist` supprimés. Le runbook macro est réécrit (828 mots).
  - Desk : seule la limite de risque bloque. Publications rouges proches, écart à l'entrée et Edge Finder deviennent
    des lignes d'information ; COT, foule et saisonnalité quittent la checklist ; l'agenda n'est plus une fraîcheur
    bloquante. La case « analyse » exige la seule décision PRENDRE, sans note du contradicteur.
  - Analyses : plus d'avertissement sur le solde POUR / CONTRE, le veto ou la note. Un seul daily par jour et un seul
    weekly par semaine (T-22) : la nouvelle version remplace l'ancienne et reprend ses points de suivi.
  - Orchestrateur · `refactor/doctrine-entonnoir` · Claude Code.

- **B** — **Macro Research : une seule section, quatre onglets, et des cartes causales lisibles par les agents**
  (`orchestrator/causal_maps.py`, `morning.py`, `store.py`, `bridges/research.py`, `main.py`, `mcp_server.py`,
  `web/canvas.js`, `web/app.js`, `web/style.css`, `web/index.html`, `design/horacle-ui/horacle.js`,
  `tests/test_causal_maps.py`). Macro et Recherche fusionnent en **Macro Research** :
  - Les quatre onglets : Thèses, Analyses, Recherche macro, News & Calendrier.
  - Le Desk passe dans **Trading › Desk**.
  - Les anciennes adresses `#recherche/*` et `#macro/desk` redirigent vers les nouvelles.

  **Recherche macro** est un éditeur de cartes causales au format JSON Canvas (variables, instruments, notes,
  sources Research Platform, images, cadres) :
  - Chaque flèche porte un signe (+ ou −), un mécanisme, un niveau de preuve (validé, documenté ou hypothèse), des
    références et un horizon.
  - Un mode scénario propage un choc le long des chaînes : signes multipliés ; si deux chemins se contredisent,
    l'instrument est marqué « ambigu » au lieu d'être bloqué par un veto.
  - API `/api/maps*`, et outils MCP `causal_map_list`, `causal_map_get`, `causal_map_create`, `causal_map_edit` et
    `causal_map_propagate` : les agents ajoutent des nœuds et des flèches par opérations, sans coordonnées.
  - Une source `RP-xxxxxxxx` devient un lien d'origine cliquable.

  **Analyses › Ce matin** est la routine du matin :
  - Lectures obligatoires : l'ING Think FX Daily, puis les 3 meilleurs articles des dernières 24 h.
  - Mon avis (accord, nuance ou désaccord) sur chaque lecture et sur les idées clés.
  - Publications fortes, alertes nouvelles, dernier daily, bilan.
  - API `/api/morning*`, MCP `morning_brief` et `morning_idea_add`.

  **Thèses** :
  - Les points échus à trancher apparaissent en tête.
  - Chaque thèse macro montre l'aperçu de sa carte causale, ou un lien pour la tracer.
  - L'Edge Finder n'apparaît plus qu'en valeur testée, sans veto ni seuil.
  - Les KPI et les panneaux « Points de suivi ouverts » sont retirés.

  Orchestrator · `feature/macro-research` · Claude.

- **A** — **Doctrine de trading v0.5 : hiérarchie de preuve et thèses en chaînes causales**
  (`docs/DOCTRINE_TRADING.md`, `docs/RUNBOOK_MACRO.md`, `agents/*.md`, `instructions.md` §2 ter,
  `orchestrator/bridges/desk.py`, `tests/test_desk.py`) : trois niveaux de preuve, seul le niveau 1 pèse (Edge Finder
  v2.1 / DV3, M3 v4, entrée au marché) ; l'Edge Finder n'indique que des valeurs testées, sans veto, seuil ni sens
  exigé (correction de Léo) ; COT, foule, saisonnalité, carry et momentum deviennent du contexte sans poids ni veto ;
  la thèse est une chaîne tracée dans une carte causale, jugée sur son maillon le plus faible (fin du solde POUR /
  CONTRE et de `score_min`) ; routine matinale (pas de daily sans l'avis de Léo) ; relecture en six points ; annexe de
  correspondance des règles. Desk : plus de case Edge Finder (ligne d'information), contexte jamais bloquant, case
  « analyse validée » sans solde ni veto, seuls cours et agenda bloquent quand ils sont périmés. Orchestrator · `claude/doctrine-hierarchie-preuve-553f56` · Claude.

- **G** — **Serveurs MCP `horacle-hub`, `research-platform` et `capitalis` de nouveau connectés sous Claude Code**
  (`.mcp.json`) : le champ `cwd` n'y est pas appliqué, les modules étaient introuvables ; `PYTHONPATH` ajouté
  au bloc `env` de chacun. Orchestrator · `fix/mcp-pythonpath` · Claude.

## 2026-12-07

- **A4 · E1** — **Nouvel onglet Trading › Trade Record (FTMO réels uniquement)** (`scripts/mt5_positions.py`,
  `orchestrator/track_live.py`, `vps_positions.py`, `main.py`, `web/app.js`, `web/style.css`,
  `tests/test_track_live.py`) : journal complet exclusif aux comptes FTMO réels (`#510350436`, `#540346868`)
  avec prix d'entrée/sortie, points, durée, frais (commission/swap), rendement %, solde après trade, courbe
  d'équité, synthèse par EA/symbole, filtres et mise à jour automatique dès qu'une position se ferme sur MT5.
  Orchestrator · `main` · Gemini.

- **G** — **Refonte de la section Aujourd'hui du Dashboard (2 colonnes, 4 blocs)** (`orchestrator/today.py`,
  `main.py`, `web/app.js`, `web/style.css`, `tests/test_portfolio_live.py`) : remplacement de l'ancien panneau
  surchargé (« 284 points à traiter ») par une grille compacte 2×2 : **Productivité Daily & Weekly**, **Statut des
  VPS**, **Comptes de trading & positions en cours**, et **To-do liste** interactive (case `Faite` + ajout rapide).
  Orchestrator · `main` · Gemini.

- **A4 · A5 · D4 · G3 · Hygiène** — **Lot de 6 améliorations transverses de l'Orchestrator** :
  - **Trading › Comptes live** (`orchestrator/track_live.py`, `web/app.js`, `web/style.css`, `tests/test_track_live.py`) : résolution lecture seule `magic → nom EA` (`.mq5`, `REGLAGES/LISEZMOI.md`, `strategies.yaml`), jauges FTMO (perte jour 5 %, perte totale 10 %, objectif 10 %) avec alertes, courbe d'équité SVG dans chaque volet, et carte d'exposition nette consolidée multi-comptes avec détection des cumuls.
  - **Perso › Productivité** (`orchestrator/store.py`, `orchestrator/activity.py`, `orchestrator/main.py`, `web/app.js`, `tests/test_activity.py`) : livrables natifs EDHEC/Apprendre (`learn_cards`, `polyglot_evaluations`, `perso_tasks`, Anki Desktop RO), reclassification directe par bloc dans la Timeline (`POST /api/activity/block-reclassify` + `activity_overrides`), et synchronisation Screen Time incrémentale (2 j au démarrage + rattrapage 30 j asynchrone).
  - **Macro › Modèles × Faits (D4)** (`orchestrator/bridges/research.py`, `desk.py`, `main.py`, `web/app.js`, `tests/test_bridges.py`) : nouvelle route `/api/macro/unified` et tableau par zone juxtaposant consensus Hub (`ELSM` + `monetary_zones`) et faits datés Research (`/api/macro/board`).
  - **Garde de fraîcheur étendue (G3)** (`orchestrator/freshness.py`, `tests/test_freshness.py`) : surveillance de l'âge du relevé MT5 live (`track:live`, jours ouvrés > 2 h) et de la passe hebdomadaire OOS vierge (`edge:oos`).
  - **Sauvegardes & hygiène** (`orchestrator/backups.py`, `main.py`, `web/app.js`, `services.toml`, `tests/test_core.py`) : vérification complète des archives `.db.gz` (SHA-256, `PRAGMA integrity_check`, comptage de lignes, passe hebdo auto + `POST /api/backups/verify`) et alignement `capitalis.branch = "main"` dans `services.toml`.
  Orchestrator · `main` · Gemini.

- **G** — **Moteur d'attribution contextuelle & Deep Work v2 (Perso › Productivité)** : suppression du biais
  `orchestrator` par défaut sur `Claude`/`Antigravity`/`Terminal` (`screentime.py`) ; lecture par salves des tours
  Antigravity (`conversation_summaries.db` + `transcript.jsonl`) et Claude Code (`claude-code-sessions` + JSONL) ;
  lecture des documents PDF/Office Spotlight (`mdfind`), analyse des titres/fichiers locaux dans Brave/Zen sans fuite
  et maintien de lecture 25 min (`context_engine.py`) ; lissage temporel par noyau exponentiel ±20 min et calcul
  Deep Work tolérant les micro-coups d'œil ≤ 120s (`activity.py`, `tests/test_activity.py`). Orchestrator · `main`
  · Gemini.
- **G** — **Désactivation de Horacle OS.app** : application quittée via `/api/services/os-app/stop`, LaunchAgent
  hérité `io.horacle.productivity` déchargé/désactivé (`.plist.disabled`), champ `enabled = false` ajouté sur
  `Service` (`services.toml`, `registry.py`, `health.py`, `control.py`, `refresh.py`, `main.py`, `tests/test_core.py`)
  et tuile masquée dans `web/app.js` sans alerte d'arrêt (base `horacle.db` conservée en lecture seule/sauvegarde).
  Orchestrator · `main` · Gemini.
- **G** — **Volets dépliables multi-comptes dans Trading › Comptes live** : `liveAccountVoletHtml` et
  `renderLiveAccountVolets` (`web/app.js`, styles `.tr-volet*` dans `web/style.css`) affichent désormais le détail de
  tous les comptes FTMO (`FTMO 100k #1`, `FTMO 100k #2` en réel, `FTMO Free Trial (200k)` en démo, plus
  `Fond propre (Blueberry)` si actif/sélectionné) sous forme de volets `<details>` repliés par défaut pour gagner de
  la place, avec nom du compte en titre, résumé chiffré dans l'en-tête, persistance `localStorage` et ouverture au
  clic depuis le tableau récapitulatif. Orchestrator · `main` · Gemini.
- **G** — **Support de Brave Browser dans le suivi d'activité & productivité** : ajout de `com.brave.Browser` dans
  `IOS_AND_MAC_BUNDLE_LABELS` (`orchestrator/screentime.py`) et `BROWSER_BUNDLES` (`orchestrator/context_engine.py`),
  lecture lecture seule des historiques Chromium `History` de Brave (`brave_context`, fusion avec Zen, filtrage des
  schémas internes), consommation dans `orchestrator/activity.py`, placeholder UI (`web/app.js`) et test
  (`tests/test_activity.py`). Orchestrator · `main` · Gemini.

## 2026-12-06

- **G** — **Pannes passagères** : une erreur d'un pont ne reste en cache que 10 s (au lieu du TTL, jusqu'à 30 min) et
  un recalcul de fond raté ne remplace plus la dernière valeur bonne ; le digest retente une fois (20 s) les blocs en
  erreur avant de se figer (le digest de 20 h affichait « Research : ConnectError » et « zones monétaires : error »,
  pris pendant un redémarrage) ; l'erreur des zones monétaires nomme sa cause. Orchestrator · `fix/erreurs-passageres`
  · Claude.
- **G** — **Vitesse de l'orchestrateur** : client HTTP partagé (`orchestrator/httpclient.py`, à la place de
  `httpx.get` qui recréait un client TLS à chaque appel : 31 statuts du Hub en parallèle 1,4 s → 45 ms) ; réponses
  sérialisées par orjson (`orchestrator/fastjson.py`, repli FastAPI pour les types qu'orjson ne connaît pas) ; caches
  « périmé pendant recalcul » sur les ponts lents à bouger (Hub, Research, Lab, Apply, Capitalis, Thanos, desk) ;
  `/api/hub/models` et les listes Apply (`/api/offers`, `/api/suggestions`) mis en cache ; Sharpe glissant du moteur
  Edge vectorisé (sortie identique) ; préchauffage des vues lentes au démarrage puis toutes les 3 min. Correctif :
  le moteur Edge plantait sur Thanos (date OOS avec fuseau comparée à un index sans fuseau). Banc de vitesse
  `scripts/bench.py` (mesures dans `data/bench/`). Orchestrator · `perf/orchestrateur` · Claude.

## 2026-12-05

- **D** — **Doctrine de trading v0.2, testée sur le daily du 4 décembre et le weekly S49** : relecture éditoriale
  (T-31 bis, dix points, une reprise puis publication) distinguée du seuil 70 des thèses (T-28) ; date d'une note =
  date d'enregistrement, séance couverte en première ligne ; section 0 comptée dans les mots, annexes non ; taux de
  base absent = conviction faible (T-34) ; mesure disparue remplacée ou thèse close non concluante (T-35) ; changement
  de règle ≠ revirement (T-39) ; weekly unique du lundi au vendredi ; « deux prochaines séances » ; au plus deux thèses
  macro par jour (§12.1). `RUNBOOK_MACRO.md` aligné. Tableau des thèses : la foule au-delà du seuil pèse 2 CONTRE dans
  le classement au lieu d'un critère à part (T-21). Orchestrator · `claude/project-thread-dp9pry` · Claude.
- **D** — **Doctrine d'Horacle Capital en trois documents, seuls à porter des règles** : `docs/DOCTRINE_GENERALE.md`
  (périmètre, objectifs, risque, gouvernance ; elle prime), `docs/DOCTRINE_TRADING.md` (fusion de
  `DOCTRINE_ANALYSE.md` v0.8, `PLAN_TRADING.md` v0.3 et `GUIDE_LECTURE_MACRO.md` ; porte le bloc toml du Desk ;
  contradicteur à 70, filtres COT, retail et saisonnalité en preuves CONTRE sans veto, section « Idées clés et thèses
  émergentes » obligatoire dans le daily et le weekly, systématique et prop firm), `docs/DOCTRINE_INVESTISSEMENT.md`
  (fusion de `DOCTRINE_INVEST.md` et des règles du Socle R1 à R24). Anciens documents supprimés ; `RUNBOOK_MACRO.md`
  et `VEILLE_ENTREPRISES.md` réduits à des procédures. Desk : filtres non bloquants, seuil 70 ; pages Doctrine et
  guide repointées. Décisions de Léo (questionnaire des doctrines, deux tours). Orchestrator ·
  `claude/project-thread-dp9pry` · Claude.
- **G** — **Règle 1 d'`instructions.md` assouplie** : le code de l'orchestrateur reste en lecture seule sur les autres
  dépôts, mais un agent peut désormais modifier un autre dépôt (code ou documents), dans une session dédiée à ce
  dépôt, sur sa branche et selon son `CLAUDE.md`. Décision de Léo, préalable à la refonte des doctrines (trois
  documents, suppression des fichiers concurrents dans les autres dépôts). Orchestrator ·
  `claude/project-thread-dp9pry` · Claude.

## 2026-12-04

- **G** — **Learning › Apprendre : hub d'apprentissage** (`orchestrator/learn_hub.py`, tables `learn_*`, routes
  `/api/learn*`, outils MCP `learn_topics`, `learn_topic`, `learn_topic_save`, `learn_add`, `learn_cards_add`,
  `learn_review_due`). N'importe quelle idée devient un sujet (idée, en cours, en pause, acquis) : pourquoi, plan par
  étapes, ressources, questions ouvertes avec leur réponse, notes, cartes de révision espacée (SM-2 simplifié,
  révision au clavier : espace, 1 à 4). Un agent peut bâtir le parcours entier par MCP. Import en lecture seule depuis
  Horacle OS : paquets Anki (un sujet par paquet) et curriculum quant (un sujet, son plan). Les cartes dues remontent
  dans Dashboard › Aujourd'hui. Orchestrator · `feature/learning-hub` · Claude.
- **G** — **Perso › Tâches et Objectifs** (`orchestrator/perso.py`, tables `perso_*` de `data/orchestrator.db`, routes
  `/api/perso/*`, outils MCP `perso_tasks`, `perso_task_save`, `perso_task_status`, `perso_capture`, `perso_goals`,
  `perso_goal_checkin`, barre 1.7). Réplique propre de Horacle OS pour tout avoir sur une plate-forme : matrice
  d'Eisenhower (ajout en une ligne, glisser d'un quadrant à l'autre, cocher, modifier sur place), boîte de capture à
  trier (tâche Q1 / Q2, réglée, écartée), objectifs mesurés (chiffre, niveau, jalon) avec avancement face au délai
  écoulé et relevés, habitudes cochées sur 28 jours. Import depuis la base Horacle OS en lecture seule, relançable :
  une ligne importée suit l'app tant qu'on ne la modifie pas ici. Les tâches du jour et en retard remontent dans
  Dashboard › Aujourd'hui. Orchestrator · `feature/perso-objectifs-taches` · Claude.
- **G** — **UI allégée** : toute carte se replie d'un clic sur son en-tête, état retenu par page ; cartes d'outillage
  repliées d'office. Dashboard : Aujourd'hui d'abord (trois lignes par groupe), digest et serveurs repliés avec une
  ligne de synthèse, serveurs rouverts d'office si un projet tombe, journal retiré (Réglages › Surveillance).
  Orchestrator · `feature/ui-allegement` · Claude.
- **C · G** — **Page mobile en lecture seule** (`scripts/vps_mobile.html`, routes `/m` et `/m/data` de la veille,
  `sentinel.brief()`, bouton « Envoyer les liens sur Telegram »). Servie par la veille de Honor et d'OVH sur Tailscale,
  elle marche Mac fermé : équité, flottant, solde, positions de tous les comptes MT5, état broker et AutoTrading,
  et les infos importantes que le Mac joint à son battement toutes les 2 min (Aujourd'hui, publications fortes des
  24 h, alertes nouvelles). Lien de lecture à jeton propre, posé en cookie à la première ouverture. Le Mac reste en
  boucle locale (règle 5 précisée). Orchestrator · `feature/mobile-veille` · Claude.
- **C · G** — **Veille Telegram sur les VPS** (`scripts/vps_sentinel.py`, `orchestrator/sentinel.py`, routes
  `/api/vps/sentinel*`, outil MCP `vps_sentinel`, carte dans Trading › VPS › Connexion). Le bot répond même Mac fermé :
  chaque VPS Windows (Honor, OVH) fait tourner une veille (tâche planifiée `HoracleSentinel`, bibliothèque standard,
  écoute sur son adresse Tailscale, port 8790, jeton partagé, pare-feu limité à 100.64.0.0/10). Le Mac bat vers elles
  toutes les 30 s ; sans battement depuis 90 s, Honor prend le bot (puis OVH si Honor se tait), répond à /positions,
  /status, /vps, /help avec les positions de tous les nœuds, notifie ouvertures et clôtures, et rend la main au retour
  du Mac. Lecture seule. Orchestrator · `feature/veille-vps` · Claude.
- **G · B · D** — **Aujourd'hui, boîte d'alertes, bilan des analyses, ligne d'état** (`orchestrator/today.py`,
  `orchestrator/alerts.py`, `orchestrator/scorecard.py`, règles réglables dans `bridges/live.py`, tables `alerts` et
  `price_marks`, routes `/api/today`, `/api/alerts*`, `/api/scorecard`, outils MCP `today_actions`, `alerts_inbox`,
  `analysis_scorecard`, barre 1.6). **Dashboard › Aujourd'hui** : publications des 36 h qui touchent une devise exposée
  (positions MT5 du VPS, trades du desk, thèses actives), plan Capitalis (tranche, reste à placer, plan périmé),
  points de suivi échus, données périmées, alertes non traitées. **Recherche › Alertes** : chaque alerte du squawk, de
  la presse et des données à fort impact est gardée (nouvelle, lue, traitée), relevée toutes les 30 s ; règles et
  sources dans **Réglages › Alertes** (motifs validés, défaut rétablissable). **Macro › Bilan** : chaque thèse avec un
  sens face au cours à son terme (horizon, à défaut 10 j réglables), zone neutre d'une demi-ATR, niveaux franchis,
  taux de réussite par instrument, horizon, décision et conviction ; cours du Hub relevés chaque heure. **Ligne
  d'état** : une seule ligne de pastilles par page (données périmées, positions VPS, alertes nouvelles, état de la
  page) remplace les bannières et encadrés empilés ; bandeau paysage ramené à 40 px. Le relevé IBKR par TWS / IB
  Gateway est retiré (le connecteur IBKR de Claude reste la seule voie). Orchestrator · `feature/aujourdhui-alertes-bilan` · Claude.
- **D · B · G** — **Portefeuille, veille temps réel, Desk recomposé** (`orchestrator/bridges/portfolio.py`,
  `orchestrator/bridges/live.py`, routes `/api/portfolio*` et `/api/live/*`, outils MCP `portfolio_status`,
  `portfolio_holdings_save`, `live_feed`, `economic_calendar`, `web/app.js`, `web/style.css`, barre 1.5).
  **Investissement › Portefeuille** : le dernier plan mensuel du socle Capitalis (quadrant, rôles, cibles par compte
  et par ligne, tranches) face au détenu enregistré (`data/portfolio/holdings.json`, source « relevé IBKR » ou
  « déclaré ») ; avancement par poche, écart, « ce qu'il reste à faire » et veille hebdomadaire. **Capitalis** : la
  proposition de la semaine devient des fiches visuelles (couverture des domaines, conviction en jauge, chiffres en
  tuiles, macro, thèse, catalyseurs en bleu, risques en rouge). **Recherche › Temps réel** : squawk FinancialJuice et
  Walter Bloomberg relu toutes les 20 s (aperçu Telegram public, la voie du Hub, sans son cache de 10 min) fusionné à
  la presse du Hub ; alertes par règle de mots-clés fermée, chiffres publiés lus dans le squawk ; calendrier
  économique TradingView (publié, consensus, précédent, écart) relu toutes les 60 s ; option « alertes partout »
  (toast et notification macOS). **Macro › Desk** : colonne d'action (thèses, positions, candidats) et rail
  (publications des devises du desk, zones monétaires, alertes squawk) ; le Scoreboard quitte la barre (son détail reste
  sous `#macro/modeles`) ; fraîcheur, fil Research, journal repliés. **Grands écrans** : Daily à 124 caractères par
  ligne et colonne latérale fixe ; Analyses en deux colonnes de cartes au-delà de 1 500 px.
  Orchestrator · `feature/portefeuille-veille` · Claude.
- **G** — **Clarté de la plateforme : barre, Réglages, thèmes, vue Thèses** (`design/horacle-ui/horacle.js` 1.4,
  `horacle.css`, `web/app.js`, `web/style.css`, `orchestrator/settings.py`, routes `/api/settings`). La barre passe à
  sept entrées (Dashboard, Macro, Recherche, Trading, Investissement, Perso, Learning) et chaque menu reprend
  exactement les onglets de sa page, applications externes en pied de menu (↗). Trading regroupe Comptes live, Fonds
  propres, Alpha & OOS, Thanos, PropFirm Lab et VPS (ses cinq vues en sous-navigation) ; Perso garde Productivité et
  Apply Tracker. Système devient **Réglages**, derrière une roue crantée à droite : Général (thème blanc, gris, noir ou
  auto ; page d'accueil ; cache des lectures), Variables (quatorze variables de l'orchestrateur réglables à chaud,
  écrites dans `data/settings.json`, retour au défaut), Surveillance (services, fraîcheur, sauvegardes, prochaine
  actualisation, écarts, puis actions et logs), Code et branches, Horacle OS. Couleurs de `style.css` passées en
  variables pour les thèmes. **Macro › Thèses** ne montre plus que l'essentiel : chaque thèse macro ouverte avec sa
  mesure, sa lecture et son invalidation, à côté de « comment en tirer profit » (tickers rattachés, étape, niveaux ou
  phrase d'action) ; classement complet, thèses du Hub, points échus, thèses closes et mode d'emploi sont repliés.
  Anciennes adresses (`#live`, `#strategies`, `#systeme`, `#vps/…`, `#journal`, `#perso/os`) redirigées. Correctif :
  le journal des logs ne se rafraîchissait jamais (test sur le mauvais identifiant d'onglet).
  Orchestrator · `feature/ui-clarity` · Claude.
- **D** — **Doctrine d'investissement et page Analyses** (`docs/DOCTRINE_INVEST.md`, `orchestrator/bridges/equity.py`,
  routes `/api/equity*`, outil MCP `equity_notes`). La méthode des notes NVIDIA et Bloom Energy devient une
  doctrine : deux avis séparés (entreprise, prix), plan imposé en six sections, trois valorisations (grille BPA × P/E,
  DCF inversé paramétré, fourchettes), règle d'asymétrie, test des régimes de taux, taille par la règle des 2 % de
  perte de queue sur la CVaR, tranches et invalidations mesurables, tableau de suivi, contrôle avant publication.
  L'onglet Investissement devient trois onglets (Capitalis, Analyses, Doctrine) comme la barre commune. Analyses :
  aperçu PDF (lecture interactive, PDF, côte à côte), dépôt de PDF contrôlé, et graphiques interactifs tirés des
  chiffres publiés (cours et zones, pairs, financiers, grille et curseurs, DCF inversé recalculé à l'identique,
  fourchettes, régimes de taux refaits sur les historiques Capitalis, Monte-Carlo par modèle, calcul de taille).
  Orchestrator · `feature/invest-doctrine` · Claude.
- **D** — **Doctrine 0.8 : le daily et le weekly deviennent des papiers de recherche** (`docs/DOCTRINE_ANALYSE.md`
  §3 et §14, `docs/RUNBOOK_MACRO.md` §3). La rédaction devient une méthode : chaque chiffre suivi de ce qu'il
  signifie (attendu, mécanisme, pricing et asymétrie), un pricing lu comme un chemin de taux et un sens du risque, un
  discours lu comme un changement de fonction de réaction ; titres affirmatifs, prose sans puces, réserves sur les
  données en annexe, ton du weekly publié d'Horacle Capital, exemple avant / après tiré du daily du 03/12. Gabarits
  réécrits (daily 1 à 7 + annexes, 900 à 1 500 mots ; weekly 1 à 8 + annexes, 1 800 à 3 000 mots), relecture
  éditoriale du contradicteur en neuf points, sources listées à la fin sans renvoi `[Sn]` dans le texte. Prompts des
  tâches planifiées `horacle-daily-macro` et `horacle-weekly-macro` alignés. Typographie des notes : titres en
  phrase, colonne de lecture de 80 caractères. Orchestrator · `feature/macro-doctrine` · Claude.
- **B** — **Moteur Edge : alpha decay + fenêtre OOS vierge** (`orchestrator/edge.py`, `docs/MOTEUR_EDGE.md`, page
  **Trading › Alpha & OOS**, routes `/api/edge*`, outil MCP `edge_status`). Usure mesurée pour les 15 jambes des
  paniers actifs du PropFirm Lab (trades en R via le chargeur du laboratoire, lecture seule), les 9 paniers actifs
  (R quotidien pondéré) et les stratégies Thanos (dernier run par version) : IS / OOS / 12 mois, z de l'écart,
  pente, rupture CUSUM en cours, statut intact / érosion / épuisé / sans avantage, calibré sur tirages simulés.
  Fenêtre OOS vierge ouverte le 2026-12-07 pour tous : chaque samedi 06:00, la semaine close est rejouée dans le
  Strategy Tester MT5 du VPS, une jambe à la fois, réglages gelés et hachés, 1 R = 1 % du dépôt, registre en ajout
  seul `data/edge/oos_ledger.jsonl`. Dépendances ajoutées : pandas, pyarrow, numpy.
  Orchestrator · `feature/strategy-edge` · Claude.
- **F** — **Pages sans rechargement & temps de calcul** : une action, un formulaire ou un filtre ne reconstruit plus la
  section. `render()` repeint en place la seule vue concernée (copie inerte de l'ancien contenu pendant le calcul, pas
  de squelette, défilement et `<details>` ouverts conservés) ; changer d'onglet garde bannière et en-tête. Cache des
  GET côté navigateur (30 s, vidé à chaque écriture, sondes exclues). Côté serveur : cache des ponts en
  stale-while-revalidate + calcul unique par clé (`bridges/__init__.py`), `git log` mis en cache par empreinte des
  refs et lancé en parallèle (`github_tracker.py`), sessions Claude lues tête + queue et mises en cache par fichier
  (`context_engine.py`), relevé SSH du Track Record hors du chemin de la requête (`track_live.py`). Mesures :
  `/api/activity` 13 s → 0,1 s (1,3 s à froid), `/api/learning/polyglot` 13 s → 0,35 s, `/api/track/live` 4 s → < 0,1 s.
- **F** — **Barre d'écosystème 1.3 identique partout** : les copies de `horacle.js` (Thanos, PropFirm, Research,
  Apply) chargent d'abord la version vivante de l'orchestrateur (`:8700/ui/horacle.js` + `.css`) et ne se dessinent
  elles-mêmes que s'il ne répond pas : plus de liens qui disparaissent d'une application à l'autre. Menus
  Investissement (Capitalis, Analyses, Doctrine) et Trading (+ Alpha & OOS).
  Orchestrator · `feature/ui-perf-nav` · Claude.

## 2026-12-02

- **F / G** — **URL Swagger `capitalis-api`** : `open` dans `services.toml` corrigé vers `http://127.0.0.1:8003/api/docs`
  (au lieu de `/docs` qui renvoyait 404). Orchestrator · `fix/capitalis-docs-url` · Gemini.
- **F / G** — **Correctif lancement & arrêt de Capitalis (`capitalis-web`)** : `_spawn` (`orchestrator/control.py`)
  résout désormais `cmd[0]` sans `/` via `shutil.which` comme `drift.py` ; `_owned_pids` vérifie les parents (`ppid`)
  d'un PID en écoute quand le serveur réécrit `process.title` (cas de Next.js 14 `next-server`) ; `capitalis-web`
  dans `services.toml` lance directement `node_modules/.bin/next dev --port 3002`. Orchestrator ·
  `fix/capitalis-web-launch` · Gemini.
- **D** — **Vue unique des thèses** (doctrine 0.7, §16) : les onglets Analyses et Thèses macro fusionnent en
  **Macro › Thèses**. Une ligne par ticker, classée : étape (prendre, attendre, à analyser, à revoir, écartée), puis
  accords moins désaccords entre trois lectures prises telles quelles (thèse macro, score Edge Finder, foule retail
  du Hub), puis note du contradicteur ; thèses macro avec les tickers qu'elles désignent ; expressions par classe
  (`EUR/XXX`, `XXX/JPY`) dépliées sur l'univers du Hub ; thèses par ticker ; thèses du Hub ; points échus. Route
  `/api/theses/board`, outil MCP `theses_board`. Plus de contraste sur les tables et les fiches de thèse macro.
  Guide de lecture `docs/GUIDE_LECTURE_MACRO.md` (Macro › Thèses › comment lire). Daily et weekly écrivent les thèses
  par ticker « à analyser » les mieux classées. Orchestrator · `feature/theses-unifiees` · Claude.
- **G** — **Suivi automatique d'activité, Temps d'écran Mac/iPhone (Biome), attribution contextuelle & Rendement** :
  capteur continu Mac (`lsappinfo` + `ioreg` + retour d'absence avec suggestion agenda `horacle.db` RO), lecteur
  lecture seule Temps d'écran Mac (`knowledgeC.db`) et iPhone/Watch (Biome `App.InFocus/remote` SEGB v2,
  `orchestrator/screentime.py`), suivi Git + GitHub (`orchestrator/github_tracker.py`), moteur d'attribution
  contextuelle Git + Claude JSONL + domaines sûrs Zen Browser (`orchestrator/context_engine.py`), corrélateur
  Temps × Sujets × Livrables (`orchestrator/activity.py`, `bridges/activity.py`), routes `/api/activity*`,
  outils MCP `activity_*`, onglet **Perso › Productivité & Rendement** (`web/app.js`, `web/style.css`),
  brief `docs/briefs/OS_disable_popups.md` et `tests/test_activity.py`. Orchestrator · `feature/vps-bridge` · Gemini.
- **A / B / G** — **Explorateur de fichiers VPS & transfert Mac ↔ VPS via SSH/SCP** : navigation distante (`GET /api/vps/fs`),
  aperçu et téléchargement, upload direct Mac → VPS par SCP (drag-and-drop navigateur ou chemin local, `POST /api/vps/fs/upload`),
  import direct de rapports distants (`POST /api/vps/fs/import`), initialisation workspace & MT5 (`POST /api/vps/bootstrap`),
  processus distants (`GET /api/vps/processes`), outils MCP `vps_browse`/`vps_upload_file`/`vps_bootstrap` et sous-onglet
  **VPS › Explorateur & Transfert SSH**. Orchestrator · `feature/vps-bridge` · Antigravity.
- **D** — **Thèses macro sans ticker** (doctrine 0.6, §15) : la macro avant le ticker. Kind `these_macro` dans la
  mémoire des analyses : un sujet stable, une question fermée et datée, trois formes (résolution, convergence,
  maintien), une mesure relevée (entrée, dernier relevé, cible, chemin parcouru), une invalidation, un registre des
  preuves POUR / CONTRE cumulatif (jamais réécrit), « ce qui changerait l'avis », un journal, une clôture motivée,
  des expressions par ticker (une thèse par ticker peut s'y rattacher par `subject`). Routes `/api/theses_macro`,
  `/api/theses_macro/{subject}`, mémoire `?subject=` ; outil MCP `macro_theses`. Onglet **Thèses macro** : registre
  des thèses de la doctrine puis thèses du Hub ; carte « Thèses macro » sous le daily. Daily et weekly les revoient
  et en ouvrent (runbook §3 bis). Structure inspirée de registres de thèses publics (question, mémo, preuves des
  deux côtés, journal, note de clôture). Correctif : une vue quittée ne peint plus son erreur sur la suivante.
  Orchestrator · `feature/theses-macro` · Claude.

## 2026-12-01

- **A / B / G** — **Pont SSH VPS Nord ↔ Mac & onglet VPS** : backend `orchestrator/vps.py` (mode hors ligne par défaut,
  durcissement OpenSSH `BatchMode=yes` / `PasswordAuthentication=no`, générateur `.ini` MetaTrader 5, 8 profils de
  tâches déléguées dont backtests/optimisations/compilation MT5, export ticks, staging EA, batch Python et sonde
  santé, tunnels `ssh -N -L`, parseurs XML/HTML MT5, JSON et CSV), tables `vps_jobs` / `vps_tunnels`, pont
  `bridges/vps.py`, routes `/api/vps*`, outils MCP `vps_*`, nouvel onglet UI **VPS** (`#vps`) et tests `tests/test_vps.py`
  (`docs/VPS_BRIDGE.md`). Orchestrator · `feature/vps-bridge` · Antigravity.
- **F / G** — **Fonds propres & onglet Investissement (Capitalis)** : vue `Live › Fonds propres` (pont `proplab.py`,
  Monte Carlo et pondérations) ; intégration de `capitalis_terminal` dans `services.toml` (`:8003` / `:3002`), `.mcp.json`
  et le pont lecture seule `orchestrator/bridges/capitalis.py` (`/api/capitalis`, `/api/capitalis/picks`, table
  `investment_picks`). Onglet `#investissement` avec sélecteur de compte (`IBKR_30k` / `IBKR_risk`), diagrammes en rond
  (secteurs, pays, devises), cône Monte Carlo GBM 20 000 trajectoires, positions actuelles et veille hebdomadaire
  (`docs/VEILLE_ENTREPRISES.md`). Orchestrator · `main` · Antigravity.
- **G** — **`drift.scan` allégé** : un seul `git status` par dépôt, amont lu par `for-each-ref`, partie lente gardée en
  mémoire tant que le dépôt ne change pas, heure de lancement des serveurs gardée par PID. ~780 → ~165 ms de CPU
  par passage (−79 %), résultat identique ; tests `tests/test_drift.py`. Orchestrator · `perf/drift-scan` · Claude.
- **D** — **Research Platform** : sources réparées ou retirées, 33 flux primaires ajoutés (Norges Bank, SNB, Fed,
  instituts de statistique, ministères des Finances), LLM local lfm3 coupé par défaut (`LOCAL_LLM_ENABLE=1` pour le
  rallumer). Restent hors corpus : IMF et OECD (anti-bot), ABS, Stats NZ, OFS/SECO, US Treasury, e-Stat (pas de
  flux). Research Platform · `main` `43bd8f3`, poussé · Claude.
- **D** — **Horacle Hub** : JP225 retiré (instrument non tradé) des modèles, du desk, du sizing, des thèses, du
  digest et de l'UI ; historique conservé ; agenda jusqu'au 08/12. Horacle Hub · `new_window` `fbc32e7`, poussé · Claude.
- **G** — **Incident du 30/11 à 17:03 expliqué** (`docs/INCIDENTS.md`) : six `launchctl bootout` lancés par un agent
  Antigravity (orchestrateur, Hub, Research ×3, Ollama), d'où 4 h 36 d'arrêt ; `KeepAlive` ne relance pas un service
  retiré, l'agent `io.horacle.refresh` le recharge désormais en 15 min. **Profil CPU** (`docs/PROFIL_CPU.md`) :
  l'orchestrateur coûte ~19 s de CPU par heure (moins de 1 % d'un cœur), dont 60 % dans `drift.scan` ; six pistes
  chiffrées. **Calendrier 2027** des réunions des banques centrales G10 (`docs/CALENDRIER_BC_2027.md`, RBNZ à
  vérifier à la main, Riksbank S2 non publié). **Tests des ponts** Hub et Research (`tests/test_bridges.py`).
  Feuille de route mise à jour (D1 et D2 faits). Orchestrator · `main` · Gemini, relu et fusionné par Claude.

## 2026-11-30

- **D0** — **Daily et weekly macro de la doctrine** (v0.5, §14) : notes générales sans instrument (kind `daily`,
  nouveau kind `weekly`), gabarits, **position du jour** recalculée à chaque nouvelle analyse (dernière analyse de
  chaque instrument sur 14 jours, points de suivi ouverts et échus). Onglets **Macro › Daily macro** (la note de la
  doctrine, retard signalé ; le rapport du Hub reste sous `#macro/hubdaily`) et **Macro › Weekly macro** ; route
  `/api/macro/{daily|weekly}`, outil MCP `macro_note`. **Articles de Research** : `/api/research/articles`
  (`format=csv` en téléchargement), outil MCP `articles_catalog`, lien CSV dans les deux onglets. Runbook
  `docs/RUNBOOK_MACRO.md` et tâches planifiées de Claude (daily lun-ven vers 07:50, weekly samedi vers 09:40).
  **Actualisation** : chaque créneau relance d'abord les services tombés (launchd déchargé, serveur arrêté ; jamais
  l'app Horacle OS), puis, pour le Hub, les familles de données périmées ou de plus de 4 h (attente de leur nouvelle
  exécution) et tous les modèles de plus de 4 h ou en erreur (3 à la fois, attente de la fin du calcul) ; détail et
  échecs au journal `refresh:hub`. Agent `io.horacle.refresh` : passage toutes les 15 min qui recharge
  l'orchestrateur s'il a été déchargé de launchd (cas du 30/11 à 17:03) et rattrape le créneau échu.
  *(Horacle Orchestrator · feature/daily-weekly-macro · Claude Code)*
- **D0** — **Garde de fraîcheur** (`orchestrator/freshness.py`) : toutes les 5 minutes, lecture de la garde du Hub
  (`/api/status`, 48 sources) et de la santé de Research. Chaque source qui passe périmée ou en échec produit une
  ligne ERROR `[STALE]` (âge, seuil, détail, **où corriger**), un événement `fresh:<source>` au journal et une
  notification macOS ; le retour à la normale est journalisé. Bannière rouge sur toutes les pages, route
  `/api/freshness`, outil MCP `freshness_status`. Le desk bloque un trade si une source critique est périmée (case
  « données fraîches »). **Thèses nées des analyses** : champ `levels` dans la mémoire (contrôle du sens du stop et
  des objectifs), le desk lit ses thèses dans les analyses (case « analyse validée » : PRENDRE, note ≥ 75, solde ≥ 3,
  sans veto). Plan v0.3, doctrine v0.4 (fraîcheur lue en premier, analyse ex ante, niveaux).
  *(Horacle Orchestrator · feature/fraicheur-theses · Claude Code)*
- **D0** — **Mémoire des analyses** (doctrine v0.3, §11) et vue **Macro › Analyses** (`#macro/analyses`). Chaque
  analyse d'un LLM (daily, thèse, revue, y compris « pas de thèse ») s'enregistre dans `data/orchestrator.db`
  (tables `analyses`, `analysis_watch`) par `POST /api/analyses` ou l'outil MCP `analysis_save` ; avant d'analyser,
  le LLM lit `analysis_memory` (dernières analyses de l'instrument, voisins de devise, dernier daily, points de suivi
  ouverts et échus, mouvement du cours depuis). L'orchestrateur date le cours et le score Edge Finder du Hub, relie
  l'analyse à la précédente, recalcule le solde du tableau POUR / CONTRE (§8) et avertit si la décision le contredit.
  Doctrine : section 0 « Depuis la dernière analyse », règle de cohérence (pas de revirement sans fait nouveau),
  points de suivi, critère « Continuité » dans la grille. La vue montre le fil par instrument, les points échus à
  trancher (confirmé, infirmé, caduc), le tableau final, le texte complet et le mouvement signé depuis chaque analyse ;
  le desk affiche la dernière analyse de chaque thèse. Outil MCP `analysis_doctrine`.
  *(Horacle Orchestrator · docs/doctrine-analyse · Claude Code)*
- **D0** — **Doctrine d'analyse macro** `docs/DOCTRINE_ANALYSE.md` (v0.2) : méthode de raisonnement imposée aux LLM
  (et à nous) pour les analyses et les thèses sur paires FX, matières premières et indices. Question centrale (écart
  entre pricing et réalité à venir, ou « pas de thèse ») ; circuit en huit étapes : ingestion des articles Research en
  texte intégral (fiche par article, tri par zone et importance), régime risk-on / risk-off, cinq circuits
  d'interconnexion avec les variations des actifs corrélés, rapport par zone (données publiées et à venir, consensus,
  réaction mesurée), rapport par actif (moteurs mesurés, carry qualifié comme facteur principal conditionné, pricing,
  chaîne causale, saisonnalité), alignement avec l'Edge Finder 3.0, filtres négatifs, tableau POUR / CONTRE final
  (poids, déjà pricé, horizon) et résultat. Argumentation rédigée en rapport, chaque affirmation reliée à une source
  datée. Deux rôles (analyste, contradicteur), grille sur 100 (seuil 75). Plan v0.2 : l'étape 2 suit la doctrine ;
  filtres négatifs COT (composante de l'Edge Finder), retail (`/api/retail_sentiment`, ignoré s'il est périmé) et
  saisonnalité du mois (`/api/seasonality/scanner`) ajoutés à la checklist du desk ; le suivi live de l'Edge Finder,
  qui mêle les versions, retiré du plan et de la carte « Mesure live ». Lien dans le desk, route
  `/api/desk/doctrine`. *(Horacle Orchestrator · docs/doctrine-analyse · Claude Code)*
- **D0** — **Desk macro** (`#macro/desk`, premier sous-onglet de Macro) et **plan de trading** `docs/PLAN_TRADING.md`
  (v0.1, document vivant ; son bloc `toml` fixe les chiffres appliqués : capital, risque par trade et ouvert,
  positions max, score minimal, veto catalyseur, écart d'entrée en ATR, durée max, disjoncteur, fraîcheur). Six étapes :
  analyse (candidats Edge Finder à |score| ≥ seuil, agenda ForexFactory 48 h des devises suivies, consensus des zones,
  banques centrales et desks, fil macro rattaché aux devises), thèses actives du Hub avec niveaux, taille au cours
  (calcul du Hub) et checklist du plan, positions ouvertes (R live sur le stop initial, signal à l'entrée → maintenant,
  alertes : signal inversé, stop ou objectif atteint, durée), journal clos (R, P&L, plan respecté, leçon) et mesure
  live (Edge Finder en live, thèses du Hub closes, ce compte). Journal saisi à la main dans `data/orchestrator.db`
  (table `trades`), routes `/api/desk*`. Fraîcheur affichée par source, source périmée signalée (recalcul du modèle
  en un clic), relecture toutes les 60 s ; appels au Hub limités à 4 simultanés avec une nouvelle tentative.
  *(Horacle Orchestrator · feature/desk-macro · Claude Code)*

## 2026-11-27

- **D0 / G** — **Digest resserré, daily macro mis en analyse.** Digest du Dashboard (version 2) réduit à quatre blocs
  en deux colonnes sans vide : 3 zones et 3 paires au plus fort biais attendu (Hub, `bias_top`), 10 dernières news
  Research Platform (`latest`), derniers backtests Thanos, paniers et stratégies recommandables du banc ; le reste
  (Apply, Horacle OS, papiers à fort impact, PDF arXiv) quitte le digest. **Daily macro** restructuré : synthèse (points
  clés numérotés, régime M2 avec probabilités par actif), tuiles de la séance, bandeau d'indicateurs, Marchés (écarts
  filtrables par classe, z-score ou %), Taux (courbe US, décomposition réel / point mort, percentiles historiques),
  Corrélations et saisonnalité (horizon au choix), mouvements extrêmes, lecture (thème du jour mis en avant), frise de
  l'agenda et cartes de risques. Infobulles au survol ; chaque bloc n'apparaît que si le Hub fournit sa donnée ce
  jour-là (le pont expose `analytics` et tous les écarts). *(Horacle Orchestrator · feature/digest-macro-analyse · Claude Code)*
- **G** — **Thanos responsive** (charte 1.2.1) : `horacle.js` déduit l'application du port quand la page ne
  passe pas `data-app` (cas de Dash), si bien que les règles `html[data-ho-app="thanos"]` s'appliquent enfin ; à moins
  de 1100 px, tableaux qui défilent dans leur carte, textes longs à la ligne, grilles en une colonne. Vérifié à 375, 800
  et 1440 px. *(Horacle Orchestrator · fix/thanos-responsive · Claude Code)*
- **D0 / G** — **Digest dans le Dashboard**, juste au-dessus des serveurs (l'onglet Digest disparaît ; `#digest` mène au
  Dashboard), repeint dès qu'il est régénéré. **Barre 1.2** : Macro et Recherche côte à côte, 56 px, police 15,5 px,
  une seule police (`--ho-mono` = police système). **Rien en dur** : sections du daily macro reconnues par leur titre,
  nombre de zones, fenêtres Research (`windows`), adresses des applications et des API tirées du registre ; la vue
  Recherche se relit toutes les 60 s. **Actualisation commune** à 07:00, 12:00 et 20:00 (`refresh_hours`) : modèles du
  desk du Hub, ingestion Research, relevés Track Record, relève des offres Apply, relecture Thanos / banc / Horacle OS,
  puis digest (second passage 10 min après) ; agent launchd `io.horacle.refresh` (`scripts/refresh_job.sh`), rattrapé
  au réveil, plus rattrapage par la boucle de l'orchestrateur. *(Horacle Orchestrator · feature/dashboard-refresh · Claude Code)*
- **D0** — **Macro en trois sous-onglets** (`#macro/daily|theses|scoreboard`) : Daily macro condensé, cartes de thèses
  agrandies, Scoreboard (zones, Edge Finder, ELSM). ELSM : valeur de chaque pilier par zone et par paire, sans Sharpe,
  DSR ni IR. Edge Finder : Δ 1 j / 1 sem., trois moteurs du score, vol., carry, taille, HRP, prochain événement.
  Police système Apple partout, chiffres compris (`--mono` = `--font`). *(Horacle Orchestrator · feature/macro-onglets · Claude Code)*
- **D0 / G** — **Barre unique dans tout l'écosystème** (`horacle.js` 1.1) : la même barre sur l'orchestrateur, Thanos,
  PropFirm, Research Platform et Apply (fin des deux barres qui alternaient). Stratégies → Thanos, PropFirm → banc,
  Recherche → Research Platform directement ; Macro, Live, Digest, Perso, Système → vues de l'orchestrateur. Plus
  d'horloge dans la barre. Copies diffusées par `scripts/design_sync.sh push`. *(Horacle Orchestrator · feature/macro-desk · Claude Code)*
- **D0** — Vue **Macro** refaite : daily macro complet du Hub en tête (mêmes sections que la page Daily Digest du Hub,
  édition au choix, écarts de la séance en z-score, courbe US, agenda, risques), thèses du Hub en cartes (actives,
  puis closes), scoreboard des 8 zones en cartes (rendement attendu, piliers inflation / croissance / emploi avec
  percentile, santé, séries 3 ans d'inflation et de taux directeur), comparaison inflation / taux / taux réel, puis
  Edge Finder et ELSM. Synchro : la vue relit le Hub toutes les 60 s et se redessine si le digest, un modèle ou une
  thèse change. *(Horacle Orchestrator · feature/macro-desk · Claude Code)*
- **G** — Bannières 120 px, cartes plus contrastées (filet noir en tête, KPI sur fond gris clair, entêtes de table
  soulignées). *(Horacle Orchestrator · feature/macro-desk · Claude Code)*
- **G** — Refonte de la navigation de l'orchestrateur : une seule barre (celle de l'écosystème, qui porte ici les
  sections), plus d'en-tête ni de barre d'onglets. Huit sections par fonction : Dashboard · Digest · Live · Macro ·
  Recherche · Stratégies (Thanos + PropFirm) · Perso (OS + Apply) · Système (Code + Journal). Anciennes adresses
  (`#thanos`, `#journal`…) redirigées. Heure et date une seule fois, sous la barre du Dashboard. Bannière fine en
  paysage sur chaque section. Tâches de fond en table (une ligne par service). Tuile : image et nom mènent à la
  section, un seul « Ouvrir ↗ ». *(Horacle Orchestrator · feature/ux-navigation · Claude Code)*
- **G1** — Dépôt distant : `OptiWealthSolutions/horacle_orchestrator` (ancien contenu remplacé, gardé en local sur
  `archive/ancien-horacle-orchestrator`). *(Horacle Orchestrator · main · Claude Code)*
- **D0** — Vue **Hub** recentrée sur le desk : Edge Finder (régime, crise, allocation HRP, scoreboard), ELSM (classement,
  top 5 walk-forward, paires validées), ranking des zones, daily macro digest. `/api/hub` → `hub.desk()`, la liste
  complète reste sur `/api/hub/models` ; « tout rafraîchir » ne touche que ces trois modèles. Outil MCP `hub_desk`.
  *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **D1 / D2** — Briefs pour les sessions Hub et Research Platform : `docs/briefs/HUB_D1_consensus_desk.md`
  (`GET /api/desk/consensus`), `docs/briefs/RESEARCH_D2_faits_macro.md` (`macro_facts`, `/api/macro/board`).
  *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **G** — Tuiles du dashboard : paysages en couleur générés en SVG (un par projet, photo facultative dans
  `web/landscapes/`). Captures Chrome headless retirées (`shots.py`). *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **G** — Performance : sonde partagée 8 s entre l'UI et l'échantillonneur, un seul `launchctl list` par sonde, PID
  par port en cache (vérifié par signal 0), client HTTP réutilisé, historique 24 h en cache 60 s, écarts git toutes les
  5 min, UI sondée toutes les 10 s et en pause onglet caché, DOM réécrit seulement s'il change.
  *(Horacle Orchestrator · feature/desk-hub-briefs · Claude Code)*
- **G1** — Orchestrateur versionné : premier commit de l'état v0.6, branches `feature/track-record` et
  `docs/feuille-de-route` fusionnées dans `main`. Pas encore de dépôt distant. *(Horacle Orchestrator · main · Claude Code)*
- **A1** — Vue **Live** dans l'orchestrateur : projet `track`, service `track-api` (:8840), pont `bridges/track.py`,
  `/api/track`, faits du dashboard, sauvegarde nocturne de `track_record.db`. *(Horacle Orchestrator · feature/track-record · Claude Code)*
- **A1** — Nouveau dépôt privé **Horacle Track Record** (`OptiWealthSolutions/horacle_track_record`) : reporter MQL5 en
  lecture seule (EA + service, compilés sans avertissement, exécutés une fois dans le testeur), ingestion idempotente,
  TWR hors flux, creux, trades par position, stratégie par magic, rapprochement du solde, règles prop firm, API,
  guide d'installation VPS. *(Horacle Track Record · feature/pont-vps, fix/inbox-versions, fix/equity-key → main · Claude Code)*
- Feuille de route par axe (`docs/FEUILLE_DE_ROUTE.md`) et ce journal. *(Horacle Orchestrator · docs/feuille-de-route · Claude Code)*
