---
name: orchestrator-service
description: Ajouter, modifier ou retirer un projet ou un service de l'écosystème Horacle dans services.toml (sonde de santé, démarrage/arrêt launchd, process ou app, logs). À utiliser dès qu'un nouveau serveur, une tâche launchd ou une app doit apparaître dans l'orchestrateur, ou qu'un port / une commande change.
---

# Ajouter un service à l'orchestrateur

1. **Repérer comment le service tourne déjà** (ne rien deviner) :
   - `lsof -iTCP -sTCP:LISTEN -nP | grep <port>` puis `ps -o command= -p <pid>` et `lsof -p <pid> -a -d cwd`.
   - `launchctl list | grep -i <nom>` et `ls ~/Library/LaunchAgents` : s'il y a un agent, c'est `control = "launchd"`.
   - Lire le `start.sh` / `README` du projet pour la commande officielle.
2. **Choisir le contrôle** :
   - `launchd` : `label` obligatoire. Ne jamais déclarer un `cmd` pour un service launchd.
   - `process` : `cwd`, `cmd` (chemin relatif à `cwd`, venv du projet), `port`, `match` (sous-chaîne **spécifique**
     de la ligne de commande — c'est elle qui protège contre l'arrêt d'un autre programme).
   - `app` : `app` (chemin du `.app`), `process` (nom exact pour `pgrep -x`), `app_name` (pour `quit app`).
3. **Choisir la sonde** : `health` = une route GET légère qui répond < 1 s (`/healthz`, `/api/meta`, `/`).
   Jamais une route qui calcule.
4. **Logs** : `log = "<chemin>"` pour un service launchd (lire `StandardOutPath` du plist) ; un `process` écrit
   dans `data/logs/<id>.log`.
5. **Valider** : `uv run pytest -q tests/test_core.py` puis `./start.sh` et vérifier l'état dans l'UI.
6. **Tester le contrôle** sur un service arrêté au départ : Démarrer → en ligne → Arrêter → arrêté. Remettre l'état
   initial. Jamais de test d'arrêt sur un service launchd en production sans accord explicite.

Exemple `process` :

```toml
[[service]]
id = "mon-app"
project = "thanos"
name = "Mon app"
kind = "server"
role = "ui"            # ui | api | app | tool | dev | job (cœur = ui + api + app)
port = 8060
health = "/healthz"
open = "http://127.0.0.1:8060"
control = "process"
cwd = "/Users/leolombardini/Projets/MonProjet"
cmd = [".venv/bin/python", "-m", "mon_app.server", "--port", "8060"]
match = "mon_app.server"
```

Rôles : le **cœur** (ui + api + app) est ce que l'interrupteur de la tuile du projet allume et éteint. `tool` = serveur
annexe optionnel (tuile compacte). `dev` = serveur de développement : jamais piloté en groupe, visible sur le dashboard
seulement s'il tourne. `job` ⇔ `kind = "job"`. Le service `ui` est photographié pour la tuile (`shot = "<url>"` pour une
autre URL que `open`, par ex. `?notour`). `static = true` pour un serveur de fichiers statiques (`http.server`) :
le contrôle d'écart ne lui demande jamais de relance.

Nouveau projet : bloc `[[project]]` (id, name, tagline, path, repo, **`branch`** = branche que le checkout
principal sert, **`flow`** = règle de branches en une ligne ; tous deux lus par `orchestrator/drift.py` et recopiés
dans `ECOSYSTEM.md` et le bloc agents de chaque dépôt : `uv run python scripts/agent_rules.py push`) + un pont `orchestrator/bridges/<id>.py` + une
route `/api/<id>` + une vue `VIEWS.<id>` et un onglet dans `web/app.js`.
