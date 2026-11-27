---
name: horacle-design
description: Règles visuelles de l'écosystème Horacle (Orchestrator, Thanos) — noir sur blanc, police système Apple, angles droits, couleur réservée au signal. À charger avant de créer ou modifier une vue, un composant ou une feuille de style dans web/.
---

# Design Horacle (lightweight)

Référence : `DESIGN.md` et `Thanos/src/thanos/ui/assets/style.css`. Les tokens vivent dans `web/style.css` (`:root`).

## Composants disponibles (web/app.js)

- `card(title, body, {tag, actions})` : carte à filet, titre capitales 11 px.
- `kpis([[nom, valeur, sous-texte, classe]], "kpi-grid-5")` : grille de KPI à filets partagés.
- `table(entêtes, lignes, vide)` : entête préfixée `>` = colonne alignée à droite (chiffres).
- `bar(fraction)` : barre de progression 6 px.
- `btn(label, {act, ...data}, classes)` : action déléguée via `data-act` dans `onAction`.
- `svcRow(service)` / `servicesCard(projectId)` : ligne de service avec état, bande 24 h, actions.
- `paperList`, `arxivList`, `macroCard`, `eventsTable`.

## Règles

1. `border-radius: 0` partout. Pas d'ombre, pas de dégradé, pas d'emoji, pas d'icône décorative.
2. Couleur = signal : `.pos` bleu, `.neg` rouge, `.warn` ambre. `sign(v)` choisit la classe d'un nombre signé.
3. Chiffres : `num`, `pct`, `int` (format fr-FR), colonnes numériques alignées à droite.
4. Toute chaîne externe → `esc()`. Toute URL externe → `safeUrl()` / `link()`. Jamais d'`innerHTML` brut.
5. Densité : une carte = une question. Pas de sous-onglets dans une vue (exception : Macro, `#macro/daily|theses|scoreboard`).
8. Une seule police, la police système Apple, chiffres compris (`--mono` = `--font`, chiffres tabulaires).
9. Rien en dur : fenêtres, adresses et libellés chiffrés viennent du registre ou des API (`windows`, `refresh_hours`, services).
6. Mouvement : 0,15 s ease-out (survol), 0,18 s (fondu de vue). Rien d'autre.
7. Vérifier dans le navigateur (`.claude/launch.json`, port 8700) à 800 px et à 1440 px.
