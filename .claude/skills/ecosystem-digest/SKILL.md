---
name: ecosystem-digest
description: Produire, lire ou résumer le digest quotidien de l'écosystème Horacle (daily macro du Hub, papiers Research Platform, PDF arXiv, activité Thanos et PropFirm Lab, journée Horacle OS). À utiliser quand l'utilisateur demande « quoi de neuf », un point du matin, un résumé de la journée ou de la semaine.
---

# Digest de l'écosystème

1. Récupérer : outil MCP `daily_digest` (serveur `horacle-orchestrator`) ou `GET http://127.0.0.1:8700/api/digest`.
   `refresh=true` reconstruit ; `day=AAAA-MM-JJ` relit une archive. Archives Markdown : `data/digests/`.
2. Résumer dans cet ordre : (a) l'essentiel macro du Hub, (b) 3 à 5 papiers à fort impact avec leur `ref` RP-xxxx,
   (c) PDF arXiv pertinents pour les stratégies en cours, (d) ce qui a bougé dans Thanos (runs, hypothèses) et le
   PropFirm Lab (commits), (e) la journée Horacle OS (value ratio, Anki dus, tâches).
3. Règles : citer les `ref` Research Platform, ne jamais présenter un sentiment FinBERT comme un signal de trading,
   ne jamais requalifier une stratégie du Prop Lab (« candidat » reste « candidat »), donner les chiffres tels que
   la source les fournit.
4. Si une source est `ok: false`, le dire en une ligne (service arrêté ? voir `ecosystem_status`).
