---
name: ecosystem-digest
description: Produire, lire ou résumer le digest quotidien de l'écosystème Horacle (3 zones et 3 paires au plus fort biais du Hub, 10 dernières news Research Platform, derniers backtests Thanos, paniers et stratégies du PropFirm Lab). À utiliser quand l'utilisateur demande « quoi de neuf », un point du matin, un résumé de la journée ou de la semaine.
---

# Digest de l'écosystème

1. Récupérer : outil MCP `daily_digest` (serveur `horacle-orchestrator`) ou `GET http://127.0.0.1:8700/api/digest`.
   `refresh=true` reconstruit ; `day=AAAA-MM-JJ` relit une archive. Archives Markdown : `data/digests/`.
2. Le digest (version 2) a quatre blocs, à résumer dans cet ordre : (a) `bias` : 3 zones monétaires et 3 paires au
   plus fort biais attendu à 21 j (Hub, `monetary_zones`), (b) `news` : 10 dernières news Research Platform avec leur
   `ref` RP-xxxx, (c) `thanos` : derniers backtests du ledger, (d) `proplab` : paniers et stratégies recommandables du
   banc. L'analyse macro complète (daily macro, graphiques) est dans la vue Macro, pas dans le digest.
3. Règles : citer les `ref` Research Platform, ne jamais présenter un sentiment FinBERT comme un signal de trading,
   ne jamais requalifier une stratégie du Prop Lab (« candidat » reste « candidat »), donner les chiffres tels que
   la source les fournit.
4. Si une source est `ok: false`, le dire en une ligne (service arrêté ? voir `ecosystem_status`).
