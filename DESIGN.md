# DESIGN — Horacle Orchestrator

Cockpit d'écosystème. Lecture rapide de l'état, action en un clic, rien d'autre. Même système que **Thanos**
(`Thanos/src/thanos/ui/assets/style.css`) pour que passer d'un outil à l'autre ne coûte rien.

La charte est partagée par tout l'écosystème : **`design/horacle-ui/`** (jetons `--ho-*`, composants `ho-`, barre
d'écosystème). Ce fichier décrit l'usage propre à l'Orchestrator ; la référence commune est `design/horacle-ui/README.md`.

## Tokens

| Token | Valeur | Rôle |
|---|---|---|
| `--ink` | `#111111` | texte, boutons pleins, état « en ligne » |
| `--muted` | `#6e6e73` | texte secondaire, libellés |
| `--faint` | `#a1a1a6` | tags, état « planifié » |
| `--line` | `#e5e5e5` | filets de carte |
| `--line2` | `#f2f2f2` | séparateurs de lignes |
| `--bg` / `--soft` | `#ffffff` / `#fafafa` | fond, survol |
| `--pos` | `#1f5fbf` | valeur positive |
| `--neg` | `#c8312b` | valeur négative, service arrêté |
| `--warn` | `#9a6700` | dégradé, calcul en cours |

Police : `-apple-system, BlinkMacSystemFont, "SF Pro Text"` ; chiffres et chemins en `SF Mono`. Chiffres
tabulaires partout (`font-variant-numeric: tabular-nums`).

## Règles

- **Angles droits.** `border-radius: 0` partout, y compris boutons, champs, badges.
- **Couleur = signal.** Un pixel bleu ou rouge veut dire quelque chose. Le reste est en niveaux de gris.
- **Cartes** : filet 1 px `--line`, padding 20/22, titre en capitales 11 px, tag à droite en `--faint`.
- **KPI** : grille à filets partagés, nom 12 px muted, valeur 20 px medium.
- **États de service** : carré 9 px. Plein noir = en ligne ; gris = planifié ; contour rouge = arrêté ; ambre =
  dégradé ; contour clignotant = transition. Bande de 48 créneaux = 24 h.
- **Boutons** : plein noir pour l'action principale (Démarrer), fantôme pour le reste. `···` pendant l'action.
- **Mouvement** : 0,15 s ease-out au survol, 0,18 s de fondu au changement de vue. Rien d'autre.
- **Bannis** : ombres, dégradés, glassmorphism, emojis, icônes décoratives, modales (sauf `confirm()` natif
  avant un arrêt launchd).

## Dashboard

Tuiles de 270 px minimum, filet 1 px, noir au survol. Interrupteur carré 40×22 : plein noir = allumé, gris = éteint, clignotant = transition. Tuile éteinte sur fond `--soft`. Une tuile par projet : capture de l'interface en tête (niveaux de gris, couleur au survol, estompée si éteinte), 3 chiffres clés ; l'interrupteur pilote le cœur du projet. Outils et tâches en tuiles compactes.

## Navigation

Onglets soulignés (comme Thanos). Raccourcis `1`…`9` pour les onglets, `r` pour recharger la vue.
