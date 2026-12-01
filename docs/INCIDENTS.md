# Journal des incidents — Horacle Orchestrator

## Incident du 2026-11-30 à 17 h 03 — Retrait launchd de `io.horacle.orchestrator` (et de 5 autres services)

- **Date / heure** : `2026-11-30 17:03:53` CET (`16:03:53Z` UTC)
- **Durée d'indisponibilité** : 4 h 36 min 20 s (de `17:03:53` à `21:40:13` CET, soit `16:03:53Z` à `20:40:13Z`)
- **Gravité** : Critique — arrêt complet de l'orchestrateur (`:8700`) et perte de supervision, d'échantillonnage 60 s, de garde de fraîcheur et d'actualisation (créneau `20:00` manqué à l'heure prévue)
- **Cause racine** : Exécution par un agent Antigravity (`Antigravity[3582]` → `language_server[3618]` → `zsh[42258]`) de six commandes `launchctl bootout` consécutives sur le domaine `gui/501`, incluant `io.horacle.orchestrator`.

---

### 1. Diagnostic synthétique

À **17 h 03 min 53,854 s – 53,872 s CET** (en 18 ms), un shell `zsh[42258]` lancé par `language_server[3618]` (processus enfant d'`Antigravity[3582]`) a exécuté six commandes `launchctl bootout` successives (`PID 42260` à `42265`), déchargeant simultanément six services `launchd` de l'utilisateur (`gui/501`) :

1. `io.optiwealth.research.ingest` (PID `39725`) — `launchctl[42260]`
2. `io.optiwealth.research.api` (PID `39113`) — `launchctl[42261]`
3. `io.optiwealth.research.web` (PID `796`) — `launchctl[42262]`
4. `io.horacle.hub` (PID `38559`) — `launchctl[42263]`
5. **`io.horacle.orchestrator` (PID `30943`) — `launchctl[42264]`**
6. `sh.brew.ollama` (PID `801`) — `launchctl[42265]`

Contrairement à un `kill` ou à un crash (où `KeepAlive = true` relance immédiatement le processus), **`launchctl bootout` retire complètement la définition du service du domaine `gui/501`** (`job state = removed`). L'orchestrateur a reçu `SIGTERM`, s'est arrêté proprement en ~115 ms (`17:03:53.984`), et `launchd` ne l'a pas relancé.

Les trois processus non gérés par `launchd` dont l'état était `up` avant l'incident (`proplab-banc`) n'ont pas été affectés par ce `bootout`, mais aucune sonde ni actualisation n'a plus tourné jusqu'au rechargement manuel/session à `21:40:13` CET (`20:40:13Z`).

---

### 2. Chronologie consolidée

| Heure locale (CET) | Heure UTC | Source | Événement |
|---|---|---|---|
| `2026-11-30 16:17:44` | `15:17:44Z` | `orchestrator.log` (L12256) | Démarrage normal du processus uvicorn PID `30943` (`2769186 ms` avant sa fin à `17:03:53.984`) |
| `2026-11-30 16:39:50` | `15:39:50Z` | `events` (`#181`) | Dernier événement enregistré avant la coupure (`proplab-banc start PID 41165`) |
| `2026-11-30 17:03:32` | `16:03:32Z` | `health_samples` | Dernier échantillon de santé (12 services sondés) avant l'arrêt |
| **`2026-11-30 17:03:53.854–.872`** | `16:03:53Z` | `log show` (`launchd`) | `zsh[42258]` (`Antigravity[3582]`) lance `launchctl[42260..42265]` : `bootout` de 6 services dont `io.horacle.orchestrator [30943]` |
| `2026-11-30 17:03:53.984` | `16:03:53Z` | `log show` + `orchestrator.log` (L12355–12358) | `PID 30943` reçoit `SIGTERM`, termine l'arrêt uvicorn (`Application shutdown complete.`), `launchd` passe `io.horacle.orchestrator` en `job state = removed` |
| `2026-11-30 20:00` – `21:30` | `19:00Z` – `20:30Z` | `data/logs/refresh.log` | 7 tentatives de `io.horacle.refresh` échouent avec `curl: (7) Failed to connect to 127.0.0.1 port 8700` (créneau `20:00` manqué pendant l'arrêt) |
| `2026-11-30 21:40:13.537` | `20:40:13Z` | `log show` + `orchestrator.log` (L12359–12362) | `io.horacle.orchestrator` rechargé, `launchd` lance le nouveau PID `45211` |
| `2026-11-30 21:40:14` | `20:40:14Z` | `events` (`#182–183`), `orchestrator.log` (L12363–12364) | Garde de fraîcheur : `[STALE] hub:hub:status` et `research:research:api` injoignables (eux aussi déchargés à `17:03:53`) |
| `2026-11-30 21:40:18` | `20:40:18Z` | `health_samples` | Reprise de l'échantillonnage de santé |
| `2026-11-30 21:40:19` | `20:40:19Z` | `events` (`#184–191`) | La boucle rattrape le créneau `2026-11-30 20:00` (partiel `3/7`, Hub et Research encore arrêtés) |
| `2026-11-30 21:40:25` | `20:40:25Z` | `events` (`#192–194`), `orchestrator.log` (L12366–12368) | Relance manuelle via l'orchestrateur (`POST /api/services/.../start`) de `hub-api`, `research-api` et `research-ingest` (`bootstrap`) |

---

### 3. Preuves relevées (lecture seule)

#### A. Journal système `launchd` (`log show`)

Commande exécutée :
```bash
/usr/bin/log show --predicate 'process == "launchd" AND (eventMessage CONTAINS[c] "horacle" OR eventMessage CONTAINS[c] "30943" OR eventMessage CONTAINS[c] "bootout" OR eventMessage CONTAINS[c] "remove" OR eventMessage CONTAINS[c] "orchestrator")' --start "2026-11-30 16:50:00" --end "2026-11-30 17:15:00" --info --debug --style compact
```

Extraits exacts :
```text
2026-11-30 17:03:53.854 Df launchd[1:5b4e9] [gui/501/io.optiwealth.research.ingest [39725]:] bootout initiated by: launchctl[42260]<-zsh[42258]<-language_server[3618]<-Antigravity[3582]
2026-11-30 17:03:53.857 Df launchd[1:5b518] [gui/501/io.optiwealth.research.ingest [39725]:] job state = removed
2026-11-30 17:03:53.858 Df launchd[1:5b4e9] [gui/501/io.optiwealth.research.api [39113]:] bootout initiated by: launchctl[42261]<-zsh[42258]<-language_server[3618]<-Antigravity[3582]
2026-11-30 17:03:53.862 Df launchd[1:5b518] [gui/501/io.optiwealth.research.web [796]:] bootout initiated by: launchctl[42262]<-zsh[42258]<-language_server[3618]<-Antigravity[3582]
2026-11-30 17:03:53.866 Df launchd[1:5b4e9] [gui/501/io.optiwealth.research.web [796]:] job state = removed
2026-11-30 17:03:53.866 Df launchd[1:5b518] [gui/501/io.horacle.hub [38559]:] bootout initiated by: launchctl[42263]<-zsh[42258]<-language_server[3618]<-Antigravity[3582]
2026-11-30 17:03:53.869 Df launchd[1:5b4e9] [gui/501/io.horacle.orchestrator [30943]:] bootout initiated by: launchctl[42264]<-zsh[42258]<-language_server[3618]<-Antigravity[3582]
2026-11-30 17:03:53.872 Df launchd[1:5b518] [gui/501/sh.brew.ollama [801]:] bootout initiated by: launchctl[42265]<-zsh[42258]<-language_server[3618]<-Antigravity[3582]
2026-11-30 17:03:53.984 Df launchd[1:5b4e9] [gui/501/io.horacle.orchestrator [30943]:] exited due to SIGTERM | sent by python3.12[30943], ran for 2769186ms
2026-11-30 17:03:53.984 Df launchd[1:5b4e9] [gui/501 [100002]:] service inactive: io.horacle.orchestrator
2026-11-30 17:03:53.984 Df launchd[1:5b4e9] [gui/501 [100002]:] removing service: io.horacle.orchestrator
2026-11-30 17:03:53.984 Df launchd[1:5b4e9] [gui/501/io.horacle.orchestrator [30943]:] job state = removed
2026-11-30 17:03:53.984 Df launchd[1:5b4e9] [system:] removing child: pid/30943
```

Reprise à `21:40:13` CET :
```text
2026-11-30 21:40:13.537 Df launchd[1:7884a] [gui/501/io.horacle.orchestrator [45211]:] xpcproxy spawned with pid 45211
2026-11-30 21:40:13.545 Df launchd[1:78e58] [gui/501/io.horacle.orchestrator [45211]:] Successfully spawned python[45211] because speculative
```

*(Note : la chaîne `ran for 2769186ms` confirme que `PID 30943` avait démarré à `16:17:44.798` CET.)*

#### B. Logs du dépôt (`data/logs/orchestrator.log` et `data/logs/refresh.log`)

`data/logs/orchestrator.log` (lignes `12352–12365`) :
```text
 12354	INFO:     127.0.0.1:51649 - "GET /api/freshness HTTP/1.1" 200 OK
 12355	INFO:     Shutting down
 12356	INFO:     Waiting for application shutdown.
 12357	INFO:     Application shutdown complete.
 12358	INFO:     Finished server process [30943]
 12359	INFO:     Started server process [45211]
 12360	INFO:     Waiting for application startup.
 12361	INFO:     Application startup complete.
 12362	INFO:     Uvicorn running on http://127.0.0.1:8700 (Press CTRL+C to quit)
 12363	[STALE] hub:hub:status Garde de fraîcheur du Hub : injoignable · [Errno 61] Connection refused ...
 12364	[STALE] research:research:api Research Platform : injoignable · ConnectError: [Errno 61] Connection refused ...
```

`data/logs/refresh.log` :
```text
{"ok":true,"started":"2026-11-30 07:00"}{"ok":true,"skipped":"2026-11-30 12:00"}curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
curl: (7) Failed to connect to 127.0.0.1 port 8700 after 0 ms: Couldn't connect to server
2026-12-01 07:21:20 {"ok":true,"started":"2026-12-01 07:00"}
```
*(Sept échecs de `io.horacle.refresh` entre le créneau de 17 h 03 et la reprise à 21 h 40, car l'agent `io.horacle.refresh` appelait uniquement `curl http://127.0.0.1:8700/api/refresh` avant l'ajout du garde-fou 15 min dans le commit `fc1bd7f`.)*

#### C. Base `data/orchestrator.db` (lecture seule)

Requête sur `events` (`id` 181 à 194) :
```text
181|2026-11-30T15:39:50Z|proplab-banc|start|1|lancé PID 41165
182|2026-11-30T20:40:14Z|fresh:hub:status|stale|0|ub:hub:status Garde de fraîcheur du Hub : injoignable ...
183|2026-11-30T20:40:14Z|fresh:research:api|stale|0|esearch:research:api Research Platform : injoignable ...
...
191|2026-11-30T20:40:19Z|refresh|slot|0|2026-11-30 20:00 · boucle de l'orchestrateur · 3/7 projets
192|2026-11-30T20:40:25Z|hub-api|start|1|bootstrap
193|2026-11-30T20:40:25Z|research-api|start|1|bootstrap
194|2026-11-30T20:40:25Z|research-ingest|start|1|bootstrap
```

Requête sur `health_samples` :
- Dernier échantillon avant coupure : `2026-11-30T16:03:32Z` (`17:03:32` CET)
- Premier échantillon après reprise : `2026-11-30T20:40:18Z` (`21:40:18` CET)
- Trou exact d'échantillonnage : **4 h 36 min 46 s**, sans aucune anomalie système ni redémarrage machine (`last reboot` montre le dernier boot à `Mon Nov 30 10:49`, `pmset -g log` ne montre aucune mise en veille entre `16:50` et `17:15`).

---

### 4. Pourquoi l'arrêt a duré 4 h 36 et actions préventives

1. **Pourquoi `KeepAlive` n'a pas relancé l'orchestrateur** : `launchd` ne maintient en vie que les jobs chargés dans le domaine (`gui/501`). `launchctl bootout` désenregistre le plist en mémoire jusqu'au prochain `launchctl bootstrap` ou re-login.
2. **Mitigation déjà en place (commit `fc1bd7f`, 2026-11-30)** : `io.horacle.refresh` passe désormais toutes les 15 minutes et vérifie/recharge `io.horacle.orchestrator` s'il a été déchargé de `launchd`, puis relance les services tombés lors de l'actualisation.
3. **Recommandations restantes** :
   - **Interdiction explicite côté agents** : `GEMINI.md` et `instructions.md` interdisent déjà aux agents de lancer `launchctl` à la main ; renforcer la vigilance lorsqu'une session Antigravity travaille sur la machine (ne jamais lancer de script d'arrêt global des `LaunchAgents`).
   - **Horodatage dans `data/logs/orchestrator.log`** : `uvicorn.run(...)` écrit sans horodatage sur ses lignes `INFO:` (lignes `12355–12362`). Activer le format horodaté uvicorn (`log_config` / `fmt="%(asctime)s ..."`) faciliterait l'enquête post-mortem sans avoir à recouper avec `log show` ou `Ran for X ms`.
