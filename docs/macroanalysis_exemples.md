# Trois thèses d'exemple, 11 décembre 2026

Ces trois fiches appliquent `macroanalysis.md`, au stade du premier jet. Elles servent d'exemple de méthode : aucune
n'est ouverte, aucune position n'est prise.

Toutes les données sont réelles, relevées le 11 décembre 2026 vers 18 h (heure de Paris) :

- prix TradingView du Hub, la séance du jour étant encore en cours ;
- COT, Tendance, agenda et articles du Hub ;
- cotes Polymarket lues par le moteur du Hub.

Les taux de base viennent des scripts de `docs/prototypes/`.

## Comment elles ont été trouvées

1. **Scan.** On a passé en revue 27 actifs sur deux déclencheurs de prix de la liste fermée : une séance à plus de
   2 σ (le jour même ou la veille), et un premier jour d'extension à 3 ATR de la moyenne 50 jours (dans les cinq
   derniers jours). Vingt déclenchements sont actifs, surtout baissiers : actions, métaux, pétrole, AUD et NZD.
2. **Une seule grille pour tous.** Cible 0,75 W, invalidation 1 W, horizon 15 séances, où W est l'ATR 20 jours
   × √5 (une semaine ordinaire de l'actif). On n'a pas pris pour chaque actif la grille qui sortait le mieux.
3. **Le filtre.** On ne garde que les cas où trois conditions sont réunies :
   - le taux de base dépasse nettement le taux brut ;
   - l'écart tient avant et après 2021 ;
   - un moteur macro distinct explique le mouvement (un seul par moteur).
4. **Le COT seul est inutilisable.** L'exemple fictif sur l'USD/CHF de `macroanalysis.md` supposait 41 cas. Sur
   les trois ans de COT du Hub, la même règle (franc au-delà du 90e centile, spéculateurs qui coupent) n'en donne
   que **2**. Il faut d'abord reprendre l'historique de la CFTC.

| Retenue | Déclencheur | Taux de base | Taux brut | Moteur |
|---|---|---|---|---|
| Or, vendeur | séance à −2,5 σ le 10 déc. | 54 % (78 cas) | 42 % | Fed qui monte |
| AUD/JPY, vendeur | extension −3 ATR le 10 déc. | 60 % (40 cas) | 46 % | BoJ et faiblesse de l'AUD |
| WTI, vendeur | séance à −2,1 σ le 11 déc. (séance en cours) | 63 % (81 cas) | 45 % | désescalade avec l'Iran |

| Écartée | Pourquoi |
|---|---|
| S&P 500, Dow Jones, Russell 2000, vendeurs | Écart réel (S&P 55 % contre 45 %), mais même moteur de risque que l'AUD/JPY. |
| Argent, NZD/USD, EUR/JPY, GBP/JPY | Écart de moins de 5 points avec le taux brut. |
| Gaz naturel, contrer l'extension | 59 % contre 42 %, mais le moteur est la météo, hors de nos piliers. |
| Brent | Son signal d'extension dit l'inverse du WTI (contrer : 63 %). Voir la fiche 3. |

## Fiche 1 : or, vendeur

```
QUESTION      L'or (XAU/USD) va-t-il perdre environ 5,1 % d'ici le 31 décembre, parce que la Fed
              monte (9 décembre) et que les spéculateurs restent très longs ?
DÉCLENCHEUR   Séance du 10 décembre à −2,49 σ (seuil 2 σ). L'or est à −1,7 ATR de sa moyenne 50 j.
PRICÉ / NOUS  Pricé : hausse de 25 pb en janvier à 69,5 %, en mars à 61,5 % (Polymarket). COT or au
              20e centile sur 3 ans, en baisse depuis 3 semaines.
              Nous : le centile trompe. 79 % des positions spéculatives sont encore longues
              (rapport du 1er décembre). Le débouclage n'est pas fini tant que la Fed reste
              pricée en hausse.
TAUX DE BASE  Séance ≤ −2 σ, suivre, cible 0,75 W, invalidation 1 W, 15 séances : 54 % sur 78 cas
              indépendants (IC 43 à 64 %) ; taux brut 42 % ; 52 % avant 2021, 57 % après ;
              espérance +0,13 R (brut −0,09 R) ; tenue médiane 4 jours.
              Sur les 5 derniers cas, 2 gagnés et 3 perdus.
NIVEAUX       Entrée 3 720,7 · cible 3 529,2 (−5,1 %) · invalidation 3 976,1 en clôture (+6,9 %),
              au-dessus de la moyenne 50 j (3 916) et du plus haut de 20 jours (3 901) ·
              horizon 31 décembre.
CATALYSEURS   COT du 11 décembre au soir ; prix à la production américains le 15 (consensus −0,1 %) ;
              ventes au détail américaines le 16.
À SURVEILLER  La hausse de janvier qui passe sous 50 % sur Polymarket ; un COT qui montre les longs
              déjà soldés (moins de 70 %).
PREUVES       Pour : « Gold prices extend losses as sticky U.S. inflation strengthens Fed hike bets »
              (Investing.com, 11 déc.) ; Tendance −59,5, « S'aggrave ».
              Contre : « Gold: Fed hike supports long-term thesis » (TD Securities, 10 déc.) ;
              « Cross-Asset Outlook 2027: Fed Cut, Dollar Down, Gold Up » (Seeking Alpha, 11 déc.).
```

## Fiche 2 : AUD/JPY, vendeur

```
QUESTION      L'AUD/JPY va-t-il perdre environ 1,7 % d'ici le 31 décembre, si la BoJ du 18 décembre
              ouvre la porte à mars alors que l'AUD reste vendu ?
DÉCLENCHEUR   Premier jour à −3 ATR de la moyenne 50 j, le 10 décembre (−3,26).
PRICÉ / NOUS  Pricé : hausse BoJ le 18 décembre à 99,7 %, donc acquise. Pause en janvier à 91,5 %,
              hausse en mars à 40,5 % (Polymarket).
              Nous : le marché voit une BoJ qui monte puis attend. Un discours qui rend mars
              probable relancerait le yen. Côté AUD, Tendance AUD/USD −69,7 (« fort baissier ») et
              COT AUD au 15e centile, en baisse depuis 5 semaines.
TAUX DE BASE  Extension −3 ATR, suivre, cible 0,75 W, invalidation 1 W, 15 séances : 60 % sur 40 cas
              (IC 45 à 74 %) ; taux brut 46 % ; espérance +0,11 R (brut −0,03 R) ; tenue médiane
              3 jours. Stabilité douteuse : 65 % avant 2021 (26 cas), 50 % après (14 cas).
NIVEAUX       Entrée 105,317 · cible 103,578 (−1,7 %) · invalidation 107,636 en clôture (+2,2 %),
              au-dessus du plus haut de 10 jours (107,167) · horizon 31 décembre.
              Obstacle : le plus bas de 60 jours, 104,383, se trouve entre l'entrée et la cible.
CATALYSEURS   Tankan le 14 décembre (00 h 50 à Paris ; consensus 26, précédent 24) ; inflation
              japonaise le 17 ; BoJ le 18.
À SURVEILLER  Une BoJ qui monte en annonçant une longue pause (mars sous 30 % sur Polymarket) ; un
              rebond net des actions (le S&P 500 vient aussi de déclencher, à −2,3 σ).
PREUVES       Pour : « Australian Dollar softens against Japanese Yen after Mid-Year Budget Update »
              (FXStreet, 11 déc.) ; « Australian Dollar: Downside risk persists against US Dollar »
              (UOB, 9 déc.).
              Contre : Tendance AUD/JPY « Se redresse » (5 jours : +1,6) ; COT yen au 71e centile,
              déjà long yen.
```

Cette fiche a un taux de base qui s'affaiblit depuis 2021 : à marquer comme fragile.

## Fiche 3 : WTI, vendeur

```
QUESTION      Le WTI va-t-il perdre environ 7,1 % d'ici le 31 décembre, parce que le vote de la
              Chambre et la chute de Netanyahou rendent la levée du blocus iranien plus probable
              que le marché ne le dit ?
DÉCLENCHEUR   Séance du 11 décembre à −2,13 σ (−5 % en séance). Le WTI est à −3,9 ATR de sa moyenne
              50 j. À confirmer à la clôture : la séance est en cours.
PRICÉ / NOUS  Pricé (Polymarket) :
              · cessez-le-feu effectif avec les États-Unis d'ici le 31 décembre : 93,75 %
              · cessez-le-feu encore en place le 15 décembre : 82 %
              · levée du blocus iranien d'ici le 31 décembre : 4,85 % (31 janvier : 15,5 %)
              · trafic d'Ormuz normal d'ici le 31 décembre : 0,35 %
              Nous : le cessez-le-feu est acquis, mais la levée du blocus ne l'est pas. Le
              changement politique à Washington et en Israël la rend plus probable que 5 %.
TAUX DE BASE  Séance ≤ −2 σ, suivre, cible 0,75 W, invalidation 1 W, 15 séances : 63 % sur 81 cas
              (IC 52 à 73 %) ; taux brut 45 % ; 65 % avant 2021, 59 % après ; espérance +0,17 R
              (brut −0,06 R) ; tenue médiane 5 jours ; les 3 derniers cas sont gagnés.
NIVEAUX       Entrée 77,38 · cible 71,86 (−7,1 %) · invalidation 84,74 en clôture (+9,5 %),
              sous le plus haut de 10 jours (88,09) · horizon 31 décembre.
CATALYSEURS   COT du 11 décembre au soir ; échéance « cessez-le-feu au 15 décembre » ; marchés
              Polymarket sur le blocus.
À SURVEILLER  Une rupture du cessez-le-feu (le contrat du 15 décembre sous 70 %) ; un COT qui
              confirme des spéculateurs déjà au plus court.
PREUVES       Pour : « Oil falls after US House vote to curb Iran war, Netanyahu ouster »
              (Investing.com, 11 déc.) ; « Oil falls more than 5% as political shifts in the U.S.
              and Israel raise hopes of Iran war de-escalation » (CNBC, 11 déc.) ; Tendance −43,5,
              « S'aggrave ».
              Contre : COT WTI au 0,6e centile, déjà au plus court depuis 3 ans (rapport du
              1er décembre). Le Brent, déclenché en extension le 7 décembre, donne le pari
              inverse : contrer 63 % sur 41 cas, contre 45 % brut.
```

C'est la fiche au meilleur taux de base, et aussi la plus contestée. Ses deux défauts : un positionnement déjà
extrême, et un signal Brent qui dit l'inverse. Selon la méthode, elle passe à Léo avec ces deux preuves contre en
évidence. Elles informent la décision sans voter.

## Ce que l'exercice apprend sur le premier jet

- **Le « nous » est le champ le plus dur.** Les déclencheurs de prix suivent le mouvement : il faut une vue
  chiffrée pour montrer en quoi on diffère du prix (positionnement non purgé, BoJ en mars, blocus). Sans
  Polymarket, deux fiches sur trois n'auraient pas de « pricé » chiffré.
- **Le seuil est tranché : 3 σ** (Léo, 12 décembre 2026, `macroanalysis.md` §5.2). Le scan avait utilisé 2 σ : l'or
  (−2,49 σ) et le WTI (−2,21 σ à la clôture) ne passeraient plus. Leurs fiches restent des exemples de forme.
- **Les trois fiches parient sur la baisse.** Leurs moteurs diffèrent (Fed, BoJ et AUD, Iran), mais un retour
  général du goût du risque les toucherait toutes en même temps. La règle « un par moteur » ne suffit pas : il
  faut aussi regarder la corrélation des pertes.
- **Le COT du Hub date du 1er décembre.** Le rapport du 11 sort ce soir. Une fiche qui s'appuie sur le COT doit
  dater son rapport.
