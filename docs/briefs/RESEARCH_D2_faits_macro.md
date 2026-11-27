# Brief — Research Platform · D2 : faits macro extraits des articles

> À coller tel quel dans une session ouverte dans `~/Projets/Research Platform`.
> Axe D2 de la feuille de route (`~/Projets/Horacle Orchestrator/docs/FEUILLE_DE_ROUTE.md`).

## Contexte

L'orchestrateur Horacle devient un desk de trading. Pour chaque zone monétaire, il veut lire **côte à côte** ce que
disent nos modèles (Hub, axe D1) et ce que disent les articles reçus chaque jour : chiffres publiés, prévisions des
banques, consensus, décisions de taux.

`backend/fxcalls.py` (servi par `GET /api/transactions`) fait déjà la moitié directionnelle du travail : institution
· date · paire · biais · thèse, **sans inventer de niveau de prix**. Il manque la moitié **chiffrée**.

## À faire

### 1. Extraction — `backend/macrofacts.py`

Pour chaque article analysé (`papers`, en priorité `content_depth = full_text`), extraire zéro ou plusieurs
**faits** :

| Champ | Exemple | Règle |
|---|---|---|
| `paper_id`, `source`, `institution`, `published_date` | | depuis l'article |
| `zone` | `USD`, `EUR`, `GBP`, `JPY`… | mêmes codes que `area` / `_COUNTRY` de `fxcalls.py` |
| `indicator` | `cpi_yoy`, `core_cpi_yoy`, `gdp_qoq`, `unemployment`, `nfp`, `pmi_manufacturing`, `policy_rate`, `retail_sales_mom` | **liste fermée** (`INDICATORS`), extensible à la main |
| `kind` | `actual` · `forecast` · `consensus` · `previous` · `decision` | ce que le texte dit qu'est ce chiffre |
| `value`, `unit` | `3.2`, `%` · `25`, `bp` · `180`, `k` | **chiffre présent dans le texte**, jamais déduit |
| `period` | `2026-10`, `2026-Q3`, `2026` | période de référence du chiffre |
| `horizon` | `2026-12-31` | pour une prévision : à quelle date |
| `quote` | « inflation rose to 3.2% in October » | **extrait exact** (≤ 200 caractères) qui contient le chiffre |
| `method`, `confidence` | `regex` / `llm`, 0–1 | comment on l'a trouvé |

Deux passes :

1. **Règles** (regex + dictionnaire d'indicateurs et de zones), rapides, sur tout le corpus.
2. **LLM local** (le même LFM-3 que l'analyse, plafonné comme `EP_MAX_LLM_PER_RUN`) pour les articles à fort
   `impact_score` où les règles n'ont rien trouvé. Sortie JSON stricte, validée par schéma.

**Règle d'or : un fait sans `quote` qui contient littéralement `value` est rejeté.** Pas de chiffre inventé.

### 2. Stockage

Table `macro_facts` (migration douce, comme les colonnes existantes), clé unique
`(paper_id, zone, indicator, kind, period)`. Recalculée à l'ingestion pour les nouveaux articles ; commande de
rattrapage pour l'historique.

### 3. API (lecture seule)

- `GET /api/macro/facts?zone=USD&indicator=cpi_yoy&days=30&kind=forecast`
- `GET /api/macro/board?days=14` : par zone et par indicateur, le dernier `actual`, la médiane et la dispersion des
  `forecast` (avec leur nombre et leurs institutions), le `consensus` s'il est cité, et l'écart actual − consensus.
  La médiane et la dispersion sont les **seuls** calculs, et ils sont documentés dans la réponse.
- Les deux routes ajoutées au serveur MCP (`MCP_DOCUMENTATION.md`).

### 4. Relier à l'existant

- `/api/transactions` (fxcalls) et `/api/macro/board` partagent les mêmes codes de zone : le desk les affiche ensemble.
- `GET /api/events` : quand un fait `actual` correspond à un événement du calendrier (même zone, même indicateur,
  même jour), le relier (`event_id`).

## Hors périmètre

- Aucun niveau de prix d'entrée / sortie (déjà exclu par `fxcalls.py`, on garde la règle).
- Pas de scraping de nouvelles sources dans ce chantier.

## Fini quand

- Sur les 14 derniers jours, `GET /api/macro/board` renvoie au moins les indicateurs d'inflation, de taux directeur
  et d'emploi pour USD, EUR, GBP et JPY, chaque valeur avec sa citation.
- Tests : règle d'or (citation qui contient la valeur), dictionnaire de zones, déduplication, validation JSON du LLM.
- Échantillon de contrôle : 30 faits tirés au hasard et relus à la main, taux d'erreur noté dans la PR.
- Branche : `feature/macro-facts`, dans un **git worktree** partant de `main` (branche servie), fusionnée dans `main`
  une fois les tests verts. **Ne jamais faire de `git checkout` dans le dossier principal** (incident `research.db` du
  2026-11-25). Relance par l'orchestrateur (`research-api`, service launchd).
- Note pour l'orchestrateur :
  `POST http://127.0.0.1:8700/api/changes/note {"project":"research","agent":"…","branch":"main","text":"D2 : /api/macro/facts et /api/macro/board livrés"}`.
  L'orchestrateur branchera ensuite sa vue **Macro** dessus.
