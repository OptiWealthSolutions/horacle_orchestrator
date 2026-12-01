# Veille hebdomadaire d'entreprises — Capitalis / Horacle Orchestrator

Ce runbook encadre la recherche hebdomadaire d'entreprises à fort potentiel (2 à 3 propositions par semaine), publiées dans l'onglet **Investissement** de l'orchestrateur (`POST http://127.0.0.1:8700/api/capitalis/picks`).

## 1. Liste officielle des domaines suivis

1. **Photonique** — interconnexions optiques CPO/Silicon Photonics, lasers, transceivers 800G/1.6T, métrologie optique, fibre spécialisée.
2. **Quantique** — matériel quantique, cryogénie, contrôle RF/photonique, sécurité post-quantique (PQC), capteurs quantiques.
3. **IA & Semiconducteurs** — accélérateurs, lithographie, packaging avancé (CoWoS/HBM), EDA, équipements de test/gravure, silicium spécialisé.
4. **Serveurs & Datacenters** — refroidissement liquide (DLC/immersion), alimentation haute densité, racks, switchs réseau, infrastructure IA.
5. **Énergie & Nucléaire** — nucléaire/SMR, uranium/combustible, réseaux haute tension (transformateurs, câbles), stockage, turbines/gaz de pointe pour datacenters.
6. **Matières premières critiques** — cuivre, uranium, terres rares, gallium/germanium, métaux de transition énergétique et réseau.
7. **Défense & Spatial** — capteurs, drones, propulsion, satellites LEO, communications sécurisées, électronique durcie.
8. **Robotique & Industrie** — robotique industrielle/humanoïde, actionneurs, vision industrielle, automatisation logistique.

## 2. Cadence et sélection

- **Fréquence** : chaque **dimanche à 10h00** (cron `0 10 * * 0`).
- **Volume** : **2 à 3 entreprises** maximum par semaine (privilégier la qualité et la sélectivité plutôt que le volume).
- **Déduplication** : lire d'abord `GET http://127.0.0.1:8700/api/capitalis/picks` et `GET http://127.0.0.1:8700/api/capitalis` pour éviter de reproposer un ticker déjà détenu ou déjà proposé récemment.
- **Rotation** : couvrir des domaines variés d'une semaine sur l'autre (au moins 2 domaines différents parmi les 5 prioritaires : Photonique, Quantique, IA, Serveurs, Énergie).

## 3. Protocole d'analyse (données vérifiées uniquement)

1. **Contexte macroéconomique** :
   - Lire le régime et les taux depuis le Hub (`GET http://127.0.0.1:8700/api/hub` ou `GET http://127.0.0.1:8700/api/macro/weekly`) et les articles récents (`GET http://127.0.0.1:8700/api/research/articles?hours=168&min_score=40`).
   - Expliquer pourquoi le contexte macro actuel (taux, capex hyperscalers, réindustrialisation, goulots d'étranglement réseau/énergie, cycles géopolitiques) soutient précisément la demande de l'entreprise.
2. **Données financières vérifiées** (jamais de chiffre inventé) :
   - Relever via recherche web / rapports annuels / communiqués T3/T4 datés : cours actuel (`price`), capitalisation (`market_cap`), croissance du CA (`revenue_growth`), marge brute/opérationnelle (`gross_margin` / `operating_margin`), Free Cash Flow (`fcf`), valorisation (`pe`, `ev_ebitda`, `ev_sales`), bilan (`net_debt`), date des données (`as_of`).
   - Vérifier la solidité bilancielle (trésorerie vs dette, dilution, visibilité du carnet de commandes).
3. **Justification & thèse structurée** :
   - `thesis` : pourquoi cette entreprise maintenant (avantage compétitif / moat, positionnement dans la chaîne de valeur, asymétrie risque/rendement).
   - `catalysts` : catalyseurs datés sur 3–18 mois (contrats, montée en capacité, résultats, réglementation).
   - `risks` : risques d'exécution, valorisation, concentration client, dilution ou cycle capex.
   - `sources` : minimum 2 URLs datées (rapports financiers, communiqués officiels, articles vérifiés).

## 4. Format de publication (`POST /api/capitalis/picks` et fiche `.md`)

En complément de l'enregistrement JSON via `POST /api/capitalis/picks`, chaque fiche peut être écrite en Markdown dans `data/investment_picks/AAAA-Www_<TICKER>_<Domaine>.md` (affichée directement avec ses liens cliquables dans l'onglet **Investissement**).

```json
{
  "picks": [
    {
      "week": "2026-W49",
      "ticker": "EXEMPLE",
      "company": "Nom de l'entreprise",
      "domain": "Photonique",
      "country": "United States",
      "conviction": "forte",
      "horizon": "12-24 mois",
      "macro_context": "Lien précis avec les taux, les capex datacenter et le régime macro.",
      "financials": {
        "price": "...",
        "market_cap": "...",
        "revenue_growth": "...",
        "gross_margin": "...",
        "fcf": "...",
        "pe": "...",
        "ev_ebitda": "...",
        "net_debt": "...",
        "as_of": "AAAA-MM-JJ"
      },
      "thesis": "Justification détaillée avec moat, chiffres vérifiés et asymétrie.",
      "catalysts": "Catalyseurs attendus.",
      "risks": "Risques principaux et conditions d'invalidation.",
      "sources": [
        {"title": "Source 1", "url": "https://...", "date": "AAAA-MM-JJ"}
      ],
      "agent": "horacle-equity-picks"
    }
  ]
}
```
