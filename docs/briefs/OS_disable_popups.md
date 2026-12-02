# Brief Horacle OS — Désactivation persistante des popups 30 min

**Dépôt cible** : `~/Projets/horacle_ecosystem` (`os`, à exécuter dans sa propre session — règle n° 1 de `instructions.md` : l'orchestrateur ne modifie jamais les autres dépôts).

## Contexte

Le suivi automatique du temps (Mac en continu, Temps d'écran Mac + iPhone, retours d'absence et livrables GitHub) est désormais géré dans Horacle Orchestrator (`Perso › Productivité & Rendement`).
La popup automatique toutes les 30 min (`CheckInPresenter.scheduledCheckIn()`) devient donc facultative et gêne lorsque l'utilisateur travaille loin du Mac.

## Modification minimale côté Swift (`macos/Sources/HoracleOS/`)

1. **Préférence persistante (`UserDefaults`)** :
   - Ajouter une clé `horacle.checkInPopupsDisabled` (défaut `false`, ou exposée via `SQLiteStore` / `@AppStorage("horacle.checkInPopupsDisabled")`).
2. **`App/CheckInPresenter.swift` (ligne 63)** :
   - Dans `scheduledCheckIn()`, ajouter :
     ```swift
     guard !UserDefaults.standard.bool(forKey: "horacle.checkInPopupsDisabled") else { return }
     ```
   - Laisser `manualCheckIn()` actif pour permettre un log manuel à la demande depuis la barre des menus.
3. **`UI/SettingsView.swift`** :
   - Ajouter un `Toggle("Désactiver les popups automatiques 30 min (suivi géré par Horacle Orchestrator)", isOn: ...)` dans la section productivité/alertes.
4. **Menu barre (`App/AppDelegate.swift`)** :
   - Garder le sous-menu *Pause alertes* existant (`pause1h`, `pause3h`, `pauseDay`), et indiquer l'état si les popups automatiques sont désactivées dans les réglages.

## Vérification

- `cd ~/Projets/horacle_ecosystem/macos && swiftc ... Tools/selftest/main.swift && /tmp/horacle-os-selftest`
- `./build.sh` et relance de `Horacle OS.app`.
- Vérifier que `:00` / `:30` ne déclenche plus de popup quand le toggle est actif, tout en conservant `ActivityTracker` / Anki / Tâches / Agenda opérationnels.
