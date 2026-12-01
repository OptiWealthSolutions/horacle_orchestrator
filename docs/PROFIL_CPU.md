# Profil CPU de Horacle Orchestrator

Audit en lecture seule (aucune modification de code appliquée) réalisé le **2026-12-01** sur le service launchd `io.horacle.orchestrator` (**PID `69131`**).

---

## 1. Méthodologie et outils

- **Contrainte `py-spy` sur macOS** : `uvx py-spy` (`0.4.4`) exige les privilèges `root` sur macOS (`This program requires root on OSX. Try running again with elevated permissions by going 'sudo !!'`) et `sudo` non interactif demande un mot de passe. Sans élévation de privilèges, le relevé live a été effectué avec `/usr/bin/sample` et `ps` (outils natifs macOS sans `sudo`), complétés par un benchmark Python en lecture seule (`cProfile` + `resource.getrusage(RUSAGE_SELF / RUSAGE_CHILDREN)`).
- **Commande `py-spy` équivalente (si exécutée manuellement avec `sudo`)** :
  ```bash
  sudo uvx py-spy record --pid 69131 --duration 600 --rate 50 -o profil_orchestrator.svg
  ```
- **Relevé live 10 minutes (`2026-12-01 08:07:57` → `08:17:57` CET, `600 s`)** :
  - `/usr/bin/sample 69131 600 10` (intervalle `10 ms` ; `54 069` échantillons sur le thread principal)
  - `ps -o pid,etime,cputime,%cpu,rss,vsz -p 69131` toutes les `30 s` (`21` relevés)
- **Benchmark isolé en lecture seule** (sans écriture SQLite, sans réécriture d'`ECOSYSTEM.md`, sans notification macOS) mesurant séparément le temps mur (`wall`), la CPU Python (`py_cpu`) et la CPU des sous-processus (`child_cpu` : `git`, `lsof`, `launchctl`, `ps`, `pgrep`).

---

## 2. Mesure live sur 10 minutes (`PID 69131`)

| Indicateur (`ps` sur `PID 69131`) | Début (`08:07:57`) | Fin (`08:17:57`) | Delta / Plage sur 10 min |
|---|---|---|---|
| Temps CPU cumulé processus Python (`TIME`) | `1:06.58` (`66,58 s`) | `1:10.92` (`70,92 s`) | **`+4,34 s`** (`0,72 %` d'un cœur, **`26,0 s/h`**) |
| `%CPU` instantané | `0,1 %` | `0,1 %` | `0,0 %` – `0,1 %` |
| Mémoire résidente (`RSS`) | `94 432 Ko` (`92,2 Mo`) | `75 088 Ko` (`73,3 Mo`) | `20,6 Mo` – `92,2 Mo` |

> **Important** : `TIME` de `ps` sur macOS ne comptabilise que la CPU du processus Python `69131`, **pas** celle de ses sous-processus éphémères (`git`, `lsof`, `launchctl`, `ps`, `pgrep`), qui représentent la majorité du coût CPU réel (voir §3). Pendant ces 10 minutes, une UI et des appels MCP (`/api/ecosystem`, `/api/freshness`, `/api/changes/note`, `/api/services/*/restart`) étaient également actifs en plus des boucles de fond.

### Profil temporel observé (`ps` toutes les 30 s)

- **Fenêtres de fond normales (sondes 60 s + polling UI)** : `+0,02 s` à `+0,13 s` de CPU Python par tranche de 30 s.
- **Pics toutes les 5 minutes (`changes` + `drift` + `freshness`)** :
  - `08:07:57 → 08:08:27` : **`+0,66 s`** en 30 s
  - `08:12:57 → 08:13:57` : **`+1,03 s`** sur 60 s (`+0,50 s` puis `+0,53 s`)

### Poids des piles natives (`/usr/bin/sample 69131 600 10`)

- **Attente idle boucle asyncio (`kevent`)** : `53 633` échantillons (`99,2 %` du temps mur du thread principal).
- **Sommets de pile actifs / blocants hors attente idle** (`Sort by top of stack`) :
  - `poll` (`635` échantillons) et `__wait4` (`236` échantillons) : attente sur les pipes et fins de sous-processus (`subprocess.run` / `communicate`).
  - `_PyEval_EvalFrameDefault` (`186` échantillons) : exécution bytecode Python.
  - `read` (`64` échantillons) : lecture stdout sous-processus / SQLite / fichiers.
  - `__fork` (`50` échantillons) : création de sous-processus (`_posixsubprocess.fork_exec`).
  - `take_gil` (`16`) et `PyEval_RestoreThread` (`13`).
  - **`SSL_CTX_load_verify_locations` / `libcrypto.3.dylib`** (`10+` échantillons dans la pile `Total number in stack`) : chargement du bundle CA OpenSSL à chaque appel `httpx.get()` sans `Client` persistant (`freshness.py`, `bridges/research.py`, `bridges/hub.py`).

---

## 3. Classement des familles coûteuses (benchmark isolé)

Mesures sur l'écosystème actuel (`7` projets git, `12` services dans `services.toml`). Les coûts horaires supposent le rythme nominal de fond (sans polling UI supplémentaire).

| Rang | Composant (`fichier`) | Cadence | Wall / appel | CPU Python / appel | CPU enfants / appel | **CPU total / appel** | **Coût horaire** | Part |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| **1** | **`drift.scan`** (`orchestrator/drift.py`) | 5 min (`12×/h`) | `1 057,8 ms` | `115,1 ms` | `828,3 ms` | **`943,4 ms`** | **`11,32 s/h`** | **60,8 %** |
| **2** | **Sondes 60 s** : `health.probe_all` + `store.history` (`health.py`, `store.py`) | 60 s (`60×/h`)* | `40–119 ms` + `48,5 ms` | `13,7–59,6 ms` + `42,7 ms` | `5,9–137,7 ms` + `0 ms` | `62,3 ms` (chaud) / `240,0 ms` (froid) | **`5,87 s/h`** | **31,5 %** |
| **3** | **`changes.collect` + `write_handbook`** (`orchestrator/changes.py`) | 5 min (`12×/h`) | `121,8 ms` | `15,3 ms` | `77,2 ms` | **`92,5 ms`** | **`1,11 s/h`** | **6,0 %** |
| **4** | **`freshness.check`** (`orchestrator/freshness.py`) | 5 min (`12×/h`) | `150,6 ms` | `25,9 ms` | `0,0 ms` | **`25,9 ms`** | **`0,31 s/h`** | **1,7 %** |
| | **Total périodique de fond** | | | **~`5,7 s/h`** | **~`12,9 s/h`** | | **~`18,61 s/h`** | **100 %** |

*\* Détail sondes 60 s (base `48` passages cache PID chaud + `12` passages cache PID froid par heure, `PID_TTL = 300 s`, plus `60 × store.history`) :*
- `store.history(24, 48)` (`60×/h`) : `48,5 ms` wall · `42,7 ms` Python CPU = **`2,56 s/h`**.
- `health.probe_all` cache PID froid (`12×/h`) : `118,5 ms` wall · `59,6 ms` py + `137,7 ms` child (`5 × lsof`) = **`2,37 s/h`**.
- `health.probe_all` cache PID chaud (`48×/h`) : `40,0 ms` wall · `13,7 ms` py + `5,9 ms` child (`launchctl list` + `pgrep`) = **`0,94 s/h`**.
- *(Si un onglet navigateur reste ouvert sur l'orchestrateur avec polling `/api/ecosystem` toutes les `10 s` — cache sonde `8 s` — `health.probe_all` monte jusqu'à ~`360×/h`, ajoutant ~`6–7 s/h` de CPU.)*

### Détail interne par composant (points chauds mesurés)

#### A. `drift.py` (`943 ms` CPU / passage, ~`258` appels `git` + `6` appels `ps`)
- **Par projet (`drift.project` + `drift.code_changed_at`)** :
  - `hub` : `161,1 + 35,6 ms` wall (`127,1 + 22,5 ms` CPU)
  - `research` : `135,0 + 21,7 ms` wall (`122,5 + 19,7 ms` CPU)
  - `proplab` : `126,5 + 46,0 ms` wall (`133,0 + 59,8 ms` CPU)
  - `track` : `129,9 + 21,7 ms` wall (`110,9 + 19,6 ms` CPU)
  - `os` : `98,1 + 24,3 ms` wall (`88,6 + 22,2 ms` CPU)
  - `thanos` : `96,3 + 23,4 ms` wall (`87,5 + 19,4 ms` CPU)
  - `apply` : `95,0 + 22,1 ms` wall (`86,1 + 20,4 ms` CPU)
- **Coût cumulé par commande `git` sur les 7 dépôts** :
  - `git status --porcelain --untracked-files=normal` : `104,9 ms` wall / `111,8 ms` CPU — **exécuté deux fois par dépôt** (`drift.project` L87 puis `drift.code_changed_at` L66) = **`223,6 ms` CPU/scan**.
  - `git ls-files` : `80,9 ms` wall / `61,5 ms` CPU.
  - `git log -1` : `65,4 ms` wall / `58,9 ms` CPU.
  - `git log -1 -- *.py *.swift ...` : `64,7 ms` wall / `58,1 ms` CPU.
  - `git for-each-ref refs/heads` : `64,3 ms` wall / `57,5 ms` CPU.
  - `git worktree list --porcelain` : `62,5 ms` wall / `55,6 ms` CPU.
  - `git rev-parse --verify` : `58,9 ms` wall / `52,0 ms` CPU.
  - `git branch --show-current` : `57,5 ms` wall / `51,2 ms` CPU.
  - `git rev-list --left-right` + `git rev-list --count` (par branche non fusionnée) + `6 × ps -o lstart=` (`~18 ms` CPU).

#### B. Sondes 60 s (`health.py` + `store.py`)
- **`store.history(24, 48)` (`42,7 ms` Python CPU/appel)** : lit `5 508` lignes sur 24 h et appelle `datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%SZ")` `5 508` fois.
  - Mesure comparative sur ces `5 508` lignes : `strptime` = **`15,57 ms`**, `datetime.fromisoformat` = **`0,35 ms`** (`44×` plus rapide), dictionnaire `ts -> bucket` mis en cache par horodatage unique (`~460` timestamps distincts au lieu de `5 508`) = **`0,24 ms`**.
- **`health.listening_pids(port)` (`lsof`)** : `~29,3 ms` CPU par port (`5` ports `process` × `29 ms` = **`~146 ms`** CPU à chaque expiration du `PID_TTL = 300 s`).
- **`health.app_pids("HoracleOS")` (`pgrep -x`)** : `12,6 ms` wall / `4,6 ms` CPU à chaque sonde (`60×/h`).

#### C. `changes.py` (`92,5 ms` CPU / passage)
- `7 × git log --branches --since=14.days --name-only` (`12–22 ms` wall chacun, `90,1 ms` CPU au total pour `184` commits sur 14 jours).
- `changes.render()` + comparaison `ECOSYSTEM.md` : `2,5 ms` au total (négligeable).

#### D. `freshness.py` (`25,9 ms` Python CPU / passage)
- `_hub_items()` (`93,6 ms` wall / `9,3 ms` py CPU) et `_research_items()` (`57,0 ms` wall / `16,6 ms` py CPU).
- `cProfile` montre **`41 ms` sur `6` appels** (`~6,8 ms`/appel) dans `_ssl._SSLContext.load_verify_locations` car `freshness.py` (L58) et `bridges/research.py` (L20) appellent `httpx.get(...)` au lieu d'un `httpx.Client` réutilisé.

---

## 4. Propositions d'optimisation chiffrées

| # | Cible | Constat actuel | Proposition | Gain CPU estimé |
|---|---|---|---|---|
| **1** | `drift.py` (`project` + `code_changed_at`) | `_dirty(root)` (`git status --porcelain`) est exécuté **2 fois** par dépôt à chaque scan (`223,6 ms` CPU/scan). De plus, `branch --show-current` + `status` peuvent être regroupés en un seul `git status --porcelain=v2 --branch` (et `ls-files` est inutile si `.git/index` n'a pas changé de `mtime`). | Factoriser `_dirty(root)` entre `project()` et `code_changed_at()`, remplacer `branch` + `status` par `status --porcelain=v2 --branch`, et cacher `ls-files` / `code_changed_at` par `(HEAD, index mtime, dirty)`. | **−3,5 à −5,5 s/h** (`−30 %` à `−50 %` sur `drift.scan`, soit `−300` à `−460 ms`/appel). |
| **2** | `drift.py` (`scan` + `_proc_started`) | `scan()` enchaîne ~258 `git` en série (`1,06 s` wall) et lance `6 × ps -o lstart=` même quand le PID n'a pas changé depuis le scan précédent. | Cacher `_proc_started(pid)` par `pid` (`dict[int, float]`, un PID ne change pas son heure de départ) et vérifier `drift` uniquement quand `mtime` de `.git/index`, `.git/refs` ou du working tree a bougé. | **−1,5 à −2,5 s/h** supplémentaires (scan quasi nul au repos). |
| **3** | `store.py` (`history`) | `datetime.strptime(..., "%Y-%m-%dT%H:%M:%SZ")` appelé `5 508` fois par lecture (`42,7 ms` CPU/min = `2,56 s/h`). | Remplacer `strptime` par `datetime.fromisoformat(ts)` (ou calcul d'index de bucket mis en cache par `ts` distinct) et/ou `GROUP BY ts` / cache incrémental. | **−1,8 à −2,2 s/h** (`history` passe de `42,7 ms` à `< 15 ms` Python CPU). |
| **4** | `health.py` (`listening_pids_cached`, `app_pids`) | `PID_TTL = 300 s` force `5 × lsof` (`146 ms` CPU) toutes les 5 min **même lorsque les PIDs en cache répondent toujours à `os.kill(pid, 0)`** ; `pgrep -x HoracleOS` tourne toutes les 60 s (`4,6 ms`). | Conserver le PID en cache tant que `_alive(pid)` et le port TCP répondent (ne relancer `lsof` qu'au changement d'état du port ou sur `PID_TTL = 1800 s`), et cacher le PID de `HoracleOS` tant que `_alive(pid)` est vrai. | **−1,5 à −2,0 s/h** (`−80 %` sur `lsof` / `pgrep`). |
| **5** | `freshness.py` et `bridges/research.py` / `hub.py` | `httpx.get(...)` recrée un `SSLContext` + charge les certificats CA (`~6,8 ms` CPU/requête) à chaque appel. | Utiliser un `httpx.Client()` partagé au niveau module (comme `health._client()` le fait déjà pour `AsyncClient`), réutilisé entre appels et avec pool TCP persistant. | **−0,25 s/h** en fond (et ~`−7 ms` CPU par requête HTTP sur les vues UI/MCP). |
| **6** | `changes.py` (`_log`) | Exécute `git log --branches --since=14.days --name-only` toutes les 5 min sur les 7 dépôts même si aucun `refs/` n'a bougé. | Comparer l'état des refs (`for-each-ref` déjà lu par `drift`, ou `mtime` de `.git/refs` / `packed-refs`) et ne relancer `git log --name-only` que si une branche a avancé. | **−0,7 à −0,9 s/h** (coût quasi nul hors commit). |

**Gain cumulé potentiel** : réduction d'environ **`9 à 13 s/h`** sur les **`18,6 s/h`** mesurés en tâche de fond (soit **−50 % à −70 %** de la consommation CPU périodique totale, et baisse nette des pics `5 min` de ~`1,06 s` à `< 0,2 s`).

---

## 5. Appliqué le 2026-12-01 (propositions 1 et 2, `drift.py`)

- Un seul `git status --porcelain=v2 --branch -z` par dépôt (branche, HEAD et fichiers modifiés), réutilisé par
  `code_changed_at` ; suivi de l'amont lu dans `for-each-ref` (`%(upstream:track)`), plus de `rev-parse` ni de
  `rev-list --left-right`.
- Dernier commit, `ls-files`, worktrees, branches non fusionnées et dernier commit de code serveur gardés en mémoire
  tant que l'empreinte du dépôt (HEAD, branches et dates, fichiers modifiés, worktrees) ne change pas.
- Heure de lancement des serveurs (`ps -o lstart=`) gardée par PID tant que le PID vit.
- Mesure (benchmark, même registre, mêmes états) : **~780 ms → ~165 ms de CPU par passage** en régime établi
  (−79 %, soit ~9,4 → ~2 s/h) ; premier passage après démarrage ou après un commit ~550 ms. Résultat de `scan`
  identique à l'ancien, champ par champ.
- Restent à faire : propositions 3 (`store.history`), 4 (`lsof` / `pgrep`), 5 (`httpx.Client` partagé), 6 (`changes.py`).
