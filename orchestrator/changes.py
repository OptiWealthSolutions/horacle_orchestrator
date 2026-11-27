"""Journal des modifications de code de l'écosystème, et `ECOSYSTEM.md`, le mode d'emploi des agents.

- `collect` lit `git log --branches` de chaque dépôt (14 jours, lecture seule) et range les commits dans SQLite
  (`changes`) : projet, branche, auteur, **agent** (déduit du trailer Co-Authored-By : Claude, Gemini, Codex), zones
  touchées. Les agents ajoutent des notes (`POST /api/changes/note`, outil MCP `log_change`).
- `write_handbook` régénère `ECOSYSTEM.md` à la racine de l'orchestrateur : règles communes, branche servie et ports
  de chaque projet, écarts relevés par `drift.py`, puis le journal. Les blocs agents de chaque dépôt
  (`scripts/agent_rules.py`) y renvoient.
"""

from __future__ import annotations

import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import store
from .registry import ROOT, Registry

HANDBOOK = ROOT / "ECOSYSTEM.md"
DAYS = 14
API = "http://127.0.0.1:8700"


def agent_of(author: str, trailers: str, subject: str) -> str:
    s = f"{trailers} {author}".lower()
    if "claude" in s or "anthropic" in s:
        return "claude"
    if "gemini" in s or "antigravity" in s:
        return "gemini"
    if "codex" in s or "openai" in s or "gpt" in s:
        return "codex"
    return "humain"


def _log(root: Path, days: int) -> list[dict]:
    fmt = "%x1e%H%x1f%ct%x1f%an%x1f%S%x1f%P%x1f%s%x1f%(trailers:key=Co-Authored-By,valueonly,separator=%x2C)"
    try:
        r = subprocess.run(["git", "-C", str(root), "log", "--branches", f"--since={days}.days", "--source",
                            f"--format={fmt}", "--name-only"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if r.returncode:
        return []
    out = []
    for rec in r.stdout.split("\x1e")[1:]:
        head, _, rest = rec.partition("\n")
        f = head.split("\x1f")
        if len(f) < 7:
            continue
        files = [x for x in rest.splitlines() if x.strip()]
        areas = Counter(x.split("/")[0] if "/" in x else "." for x in files)
        out.append({
            "hash": f[0][:10], "at": float(f[1]), "author": f[2],
            "branch": f[3].removeprefix("refs/heads/"), "merge": int(len(f[4].split()) > 1), "subject": f[5][:300],
            "agent": agent_of(f[2], f[6], f[5]), "files": len(files),
            "areas": ", ".join(a for a, _ in areas.most_common(4)),
        })
    return out


def collect(reg: Registry, days: int = DAYS) -> int:
    n = 0
    for p in reg.projects.values():
        if (p.root / ".git").exists():
            rows = [{**c, "project": p.id} for c in _log(p.root, days)]
            n += store.add_changes(rows)
    return n


# ── ECOSYSTEM.md ────────────────────────────────────────────────────────────────────────────

RULES = f"""## Règles communes (tous les agents : Claude, Gemini, Antigravity, Codex)

1. **Avant de coder** : lire la section du projet ci-dessous, puis `git branch --show-current`. Le dossier principal
   doit rester sur la **branche servie** : c'est le code que tournent les serveurs de l'orchestrateur.
2. **Petite modification** : sur la branche servie, puis commit. **Chantier** (plusieurs commits, essai, refonte) :
   `git worktree add ../<dépôt>-<sujet> -b feature/<sujet> <branche servie>`, travailler là, puis fusionner dans la
   branche servie. **Jamais `git checkout` / `git switch` vers une autre branche dans le dossier principal** : le
   2026-11-25, un `checkout main` a écrasé `research.db` (base suivie par git sur une branche, ignorée sur l'autre).
3. **Ports** : les ports listés ici appartiennent aux services de l'orchestrateur. Ne pas y lancer un second serveur ;
   pour tester une copie (worktree), prendre un port hors liste et l'arrêter ensuite.
4. **Après une modification du code serveur** (Python, Swift…) : relancer par l'orchestrateur, jamais par `kill` :
   `curl -s -X POST {API}/api/services/<service>/restart` (ou outil MCP `service_action`). Le front statique
   n'a pas besoin de relance ; un front compilé (Vite) demande `npm run build`.
5. **Committer** avec le trailer `Co-Authored-By:` de l'agent (Claude, Gemini) : le journal ci-dessous attribue
   chaque commit à son agent. **Fin de journée / fin de chantier (conseillé)** : vérifier `git status`, lancer les
   tests, committer puis `git push` vers GitHub (avec accord utilisateur si besoin).
6. **Noter** chaque modification qui compte pour les autres (nouvelle route, port, migration, décision) :
   `curl -s -X POST {API}/api/changes/note -H 'content-type: application/json' -d '{{"project":"<id>","agent":"claude","branch":"<branche>","text":"…"}}'`
   (ou outil MCP `log_change`).
7. **Bases SQLite** : jamais suivies par git ; jamais écrites depuis un autre projet. Sauvegarde quotidienne par
   l'orchestrateur (`data/backups/`).
8. **Charte Horacle UI** : `horacle.css` / `horacle.js` des projets sont des copies ; la source est
   `Horacle Orchestrator/design/horacle-ui/`.
9. Ce fichier est **généré** (toutes les 5 min et à chaque note) : ne pas l'éditer. Branche servie et règle de branches
   se changent dans `services.toml` (`[[project]] branch / flow`) de l'orchestrateur.
"""

LV = {"bad": "BLOQUANT", "warn": "à faire", "info": "info", "ok": "ok"}


def _hm(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def render(reg: Registry, drift: dict | None) -> str:
    dp = (drift or {}).get("projects", {})
    ds = (drift or {}).get("services", {})
    L = ["# Écosystème Horacle — mode d'emploi des agents", "",
         (f"> Généré par Horacle Orchestrator ({API}) le {datetime.now().strftime('%Y-%m-%d %H:%M')}. "
         "Ne pas éditer à la main."), "", RULES,
         "## Projets", "",
         "| Projet | Dossier | Branche servie | Branche actuelle | État | Services (id · port) |",
         "|---|---|---|---|---|---|"]
    for p in reg.projects.values():
        d = dp.get(p.id, {})
        svcs = ", ".join(f"`{s.id}`" + (f" :{s.port}" if s.port else "") for s in reg.by_project(p.id))
        cur = d.get("branch", "—")
        L.append(f"| {p.name} (`{p.id}`) | `{p.path}` | `{p.branch or '—'}` | `{cur}` | "
                 f"{LV.get(d.get('level', 'ok'), '—')} | {svcs} |")
    L.append("")
    for p in reg.projects.values():
        d = dp.get(p.id, {})
        L += [f"### {p.name}", "",
              f"- Dossier : `{p.path}`",
              f"- Branche servie : **`{p.branch or 'non déclarée'}`** · actuelle : `{d.get('branch', '—')}`"
              + (f" · {d['dirty']} fichier(s) non committé(s)" if d.get("dirty") else ""),
              f"- Règle : {p.flow or '—'}"]
        wts = [w for w in d.get("worktrees", []) if w.get("path") != str(p.root)]
        if wts:
            L.append("- Worktrees : " + ", ".join(f"`{w['path']}` ({w.get('branch')})" for w in wts))
        for s in reg.by_project(p.id):
            how = (f"launchd `{s.label}`" if s.control == "launchd" else f"app `{Path(s.app).name}`" if s.control == "app"
                   else "process (orchestrateur)")
            iss = "; ".join(i["msg"] for i in ds.get(s.id, {}).get("issues", []))
            L.append(f"- Service `{s.id}` — {s.name} · {s.role}" + (f" · :{s.port}" if s.port else "") + f" · {how}"
                     + (f" · **{iss}**" if iss else ""))
        for i in d.get("issues", []):
            L.append(f"- **{LV[i['level']]}** : {i['msg']}" + (f" → {i['fix']}" if i.get("fix") else ""))
        L.append("")
    ch = store.changes(DAYS, limit=300)
    nt = store.notes(DAYS)
    names = {p.id: p.name for p in reg.projects.values()}
    ev = [(c["at"], (f"`{c['hash'][:7]}` {names.get(c['project'], c['project'])} · `{c['branch']}` · {c['agent']}"
                    f"{' · fusion' if c['merge'] else ''} — {c['subject']}")) for c in ch]
    ev += [(n["at"], (f"**note** {names.get(n['project'], n['project'])}"
                     f"{' · `' + n['branch'] + '`' if n['branch'] else ''} · {n['agent'] or '—'} — {n['text']}")) for n in nt]
    ev.sort(key=lambda x: -x[0])
    L += [f"## Journal ({DAYS} jours, plus récent d'abord)", ""]
    if not ev:
        L.append("Rien.")
    day = None
    for at, txt in ev:
        if _day(at) != day:
            day = _day(at)
            L += ["", f"#### {day}", ""]
        L.append(f"- {_hm(at)} {txt}")
    L.append("")
    return "\n".join(L)


def write_handbook(reg: Registry, drift: dict | None) -> bool:
    """Écrit ECOSYSTEM.md si son contenu (hors ligne d'horodatage) a changé ; renvoie True s'il a été réécrit."""
    text = render(reg, drift)
    strip = lambda s: "\n".join(ln for ln in s.splitlines() if not ln.startswith("> Généré par"))
    try:
        if HANDBOOK.exists() and strip(HANDBOOK.read_text(encoding="utf-8")) == strip(text):
            return False
    except OSError:
        pass
    tmp = HANDBOOK.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(HANDBOOK)
    return True


def summary(reg: Registry) -> dict:
    ch = store.changes(DAYS, limit=400)
    by_agent = Counter(c["agent"] for c in ch)
    by_project = Counter(c["project"] for c in ch)
    return {"days": DAYS, "n": len(ch), "by_agent": dict(by_agent), "by_project": dict(by_project),
            "changes": ch[:150], "notes": store.notes(DAYS), "handbook": str(HANDBOOK),
            "handbook_mtime": HANDBOOK.stat().st_mtime if HANDBOOK.exists() else None, "at": time.time()}
