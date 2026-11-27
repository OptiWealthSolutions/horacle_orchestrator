# Horacle UI — charte commune de l'écosystème

Une seule identité pour l'Orchestrator, Thanos, le PropFirm Research Lab, Research Platform et l'Apply Tracker
(le Hub suivra plus tard). Démo vivante : http://127.0.0.1:8700/ui/demo.html

## Principe

- **Noir sur blanc, police système Apple, angles droits, rien de décoratif.** Lightweight : aller droit à l'information.
- **Couleur = signal.** Bleu `--ho-pos` positif / haussier, rouge `--ho-neg` négatif / baissier / panne, ambre
  `--ho-warn` dégradé / à surveiller. Tout le reste en niveaux de gris.
- **Bannis** : ombres, dégradés, arrondis, emojis, glassmorphism, icônes décoratives, thème sombre imposé.
- **Mouvement** : 0,15 s ease-out au survol. Rien d'autre.

## Les deux fichiers

| Fichier | Rôle |
|---|---|
| `horacle.css` | jetons (`--ho-*`) et composants préfixés `ho-` (aucune collision avec Tailwind ou les classes d'un projet) |
| `horacle.js` | injecte la **même barre** en haut de chaque page de chaque application : marque HORACLE → Dashboard, puis les sections du desk (Dashboard · Macro · Recherche → Research Platform · Live · Stratégies → Thanos · PropFirm · Perso · Système ; le Digest est sur le Dashboard). La section active est reconnue par le port (ou l'ancre dans l'orchestrateur). Pas d'horloge : l'heure n'est affichée qu'une fois, sur le Dashboard. Aucune requête réseau. |

Chaque projet en garde une **copie exacte** (jamais éditée sur place). Source unique ici ; diffusion et contrôle :

```bash
scripts/design_sync.sh check   # quels projets ont une copie différente de la source
scripts/design_sync.sh push    # recopie la source dans chaque projet (puis rebuild de l'Apply Tracker)
```

## Structure de page commune

```
┌ barre d'écosystème (56 px, 15,5 px, injectée)  HORACLE | Dashboard  Macro  Recherche  Live  Stratégies  PropFirm  Perso  Système
├ en-tête  .ho-header   h1 nom de l'app + p sous-titre             à droite : état, actions (.ho-header-right)
├ onglets  .ho-tabs     Onglet actif souligné 2 px noir, les autres gris
└ contenu  cartes .ho-card à filet 1 px, titres de section en capitales 11 px
```

Variante dense (outil de travail plein écran) : `.ho-header.compact` + `.ho-tabs.compact`.

## Composants

| Classe | Usage |
|---|---|
| `.ho-btn` | action principale (plein noir) · `.ghost` secondaire · `.sm` petit · `.danger` destructif |
| `.ho-input`, `.ho-select`, `.ho-label` | champs 30 px, filet gris, noir au focus |
| `.ho-card`, `.ho-card-head`, `.ho-card-title`, `.ho-card-tag` | carte à filet, titre en capitales 11 px, tag gris à droite |
| `.ho-section` | titre de section (capitales 11 px, gris) |
| `.ho-kpis` > `.ho-kpi` > `.ho-kpi-name` / `.ho-kpi-value` / `.ho-kpi-sub` | grille de chiffres clés à filets partagés |
| `.ho-table` (`.r` aligné à droite) | tableau dense, en-têtes en capitales, chiffres tabulaires |
| `.ho-badge` (`.ink` `.pos` `.neg` `.warn`) | étiquette carrée à filet |
| `.ho-dot` (`.idle` `.down` `.warn`) | état d'un service : plein noir = en ligne |
| `.ho-note` (`.info` `.warn` `.bad`) | encadré à filet gauche |
| `.ho-pos` `.ho-neg` `.ho-warn` `.ho-muted` `.ho-mono` | utilitaires de texte |

## Intégration par projet

| Projet | Copie | Chargement |
|---|---|---|
| Orchestrator | servi depuis `design/horacle-ui/` à `/ui/` | `<link>` + `<script>` dans `web/index.html` |
| Thanos (Dash) | `src/thanos/ui/assets/horacle.{css,js}` | chargés seuls par Dash (dossier `assets/`) |
| PropFirm Research Lab (banc :8830) | `src/pfhub/banc/static/horacle.{css,js}` | `<link>` + `<script>` dans `index.html` |
| Research Platform | `frontend/horacle.{css,js}` | `<link>` + `<script>` dans `index.html` |
| Apply Tracker (React) | `frontend/public/horacle/horacle.{css,js}` | `<link>` + `<script>` dans `frontend/index.html` ; `npm run build` pour :8002 |

Chaque projet garde son propre `style.css` pour ce qui lui est propre ; il ne redéfinit pas les jetons ni la barre.
