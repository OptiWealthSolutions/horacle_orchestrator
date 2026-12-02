# Pont SSH VPS Nord ↔ Mac — Horacle Orchestrator

Documentation technique du pont SSH entre le Mac (Horacle Orchestrator) et le VPS Nord (MetaTrader 5 / calculs déportés).

## 1. Architecture et principe de sécurité

- **Zéro connexion automatique** : le pont reste désactivé (`enabled: false`) tant que l'utilisateur n'a pas configuré la cible et activé explicitement les appels SSH.
- **Zéro commande shell libre** : aucune route HTTP ni outil MCP n'accepte de commande shell arbitraire. Toutes les exécutions passent par des profils typés (`TASK_PROFILES` dans `orchestrator/vps.py`) et `subprocess.Popen(..., shell=False)` vers `/usr/bin/ssh` et `/usr/bin/scp`.
- **Options OpenSSH durcies** :
  - `BatchMode=yes` et `PasswordAuthentication=no` (clé SSH obligatoire, jamais de prompt mot de passe)
  - `StrictHostKeyChecking=yes` (ou `accept-new` uniquement pour le premier branchement)
  - `IdentitiesOnly=yes` quand une clé privée est fournie
  - `ServerAliveInterval=30` / `ServerAliveCountMax=3`
- **Isolation locale** :
  - `data/vps/config.json` est écrit de manière atomique en permissions `0o600`.
  - `data/vps/` est ignoré par `.gitignore` (aucune config, log ou artefact MT5 dans Git).
  - Les tunnels port-forwarding (`ssh -N -L`) écoutent uniquement sur `127.0.0.1` et sont arrêtés proprement à la fermeture de l'orchestrateur.

## 2. Préparation côté VPS Nord (lors du branchement futur)

Sur un VPS Windows Server exécutant MetaTrader 5 :

1. Installer et démarrer le service **OpenSSH Server** Windows (`sshd`, démarrage automatique, port 22 ou port dédié).
2. Générer sur le Mac une clé dédiée Ed25519 :
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_vps_nord -C "horacle-orchestrator"
   ```
3. Déposer la clé publique (`.pub`) sur le VPS dans `C:\ProgramData\ssh\administrators_authorized_keys` (avec ACL restreintes à `SYSTEM` et `Administrators`) ou `~/.ssh/authorized_keys` selon le compte.
4. Vérifier l'empreinte du serveur et l'enregistrer dans `~/.ssh/known_hosts` du Mac.
5. Optionnel : déclarer un alias dans `~/.ssh/config` (ex. `Host vps-nord`) — il sera détecté automatiquement dans l'onglet **VPS › Connexion & Tunnels SSH**.

## 3. Catalogue des tâches déléguables (`TASK_PROFILES`)

| Profil | Rôle | Sorties rapatriées sur Mac |
|---|---|---|
| `mt5_backtest` | Strategy Tester MT5 (`terminal64.exe /config:tester.ini`) en ticks réels (`Model=4`) | `summary.json`, `trades.csv`, `tester.ini`, `runner.log` |
| `mt5_optimization` | Optimisation génétique (`Optimization=2`) ou Walk-Forward multi-cœurs | `summary.json`, `passes.csv`, `tester.ini`, `runner.log` |
| `mt5_compile` | Compilation MQL5 sans interface (`metaeditor64.exe /compile:... /log:...`) | `compile.log`, `summary.json` |
| `mt5_tick_export` | Rapatriement de ticks réels / historique broker depuis `Common\Files` | `export.csv`, `summary.json`, `runner.log` |
| `mt5_live_pull` | Pull à la demande des relevés live MT5 (fallback SSH chiffré de Syncthing / Track Record) | `summary.json`, `runner.log` |
| `mt5_ea_sync` | Staging d'un bundle EA (`.mq5`/`.ex5` + `.set`) dans `C:\HoracleVPS\staging\...` | `summary.json`, `runner.log` |
| `python_offload` | Exécution de calculs Python lourds (Monte Carlo 100k, grille Thanos) sur le VPS | `summary.json`, `trades.csv`, `runner.log` |
| `vps_health` | Sonde système distante (CPU, RAM libre, disque C:, nombre de `terminal64.exe`) | `summary.json`, `runner.log` |

## 4. Formats d'échange et analyse dans l'Orchestrator

Chaque job terminé ou importé localement produit dans `data/vps/results/<job_uid>/` :

- **`summary.json`** : métriques normalisées (`net_profit`, `gross_profit`, `gross_loss`, `profit_factor`, `expected_payoff`, `sharpe_ratio`, `recovery_factor`, `max_drawdown_pct`, `max_drawdown_abs`, `total_trades`, `win_rate_pct`, `long_trades`, `short_trades`). Aucun chiffre n'est inventé.
- **`trades.csv`** : table des deals/trades extraite du rapport MT5 XML/HTML, du JSON ou d'un CSV source.
- **`tester.ini`**, **`plan.txt`**, **`runner.log`** : traçabilité complète et reproductible.

Sans même brancher le VPS, vous pouvez tester toute la chaîne dans **VPS › Résultats & Logs** :
- Préparer un backtest en mode **dry-run** pour inspecter le `tester.ini` et les commandes `ssh`/`scp`.
- Importer un fichier `.json`, `.csv` ou `.xml`/`.html` MT5 via le formulaire d'import local (ou l'outil MCP `vps_import_result`).

## 5. Explorateur de fichiers & transfert Mac ↔ VPS

L'onglet **VPS › Explorateur & Transfert SSH** permet de :
- Parcourir les dossiers du VPS (`Workspace`, `Common\Files`, `HoracleTR`, `staging`, `jobs`), créer un sous-dossier et prévisualiser les fichiers texte/MQL5/CSV/JSON.
- **Envoyer un fichier depuis le Mac vers le VPS via SCP/SSH** (glisser-déposer navigateur jusqu'à 50 Mo, ou chemin direct sur le disque Mac).
- Rapatrier n'importe quel fichier du VPS sur le Mac, lancer un backtest depuis un `.ex5` distant, ou importer un rapport `.xml`/`.json`/`.csv` distant directement dans **Résultats & Logs**.
- Initialiser l'arborescence distante et auto-détecter les chemins MT5 via **Initialiser workspace & MT5** (`POST /api/vps/bootstrap`), et lister les processus `terminal64`, `metaeditor64`, `python`, `syncthing` (`GET /api/vps/processes`).
