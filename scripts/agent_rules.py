"""Bloc « Écosystème Horacle » dans les instructions agents de chaque dépôt (CLAUDE.md, GEMINI.md, AGENTS.md).

    uv run python scripts/agent_rules.py check   # dit quels fichiers sont à jour (code de sortie 1 sinon)
    uv run python scripts/agent_rules.py push    # écrit ou remplace le bloc (à la demande de l'utilisateur)

Le bloc est délimité par des marqueurs HTML ; seul ce qui est entre eux est réécrit, le reste du fichier n'est pas
touché. Un dépôt sans CLAUDE.md ni GEMINI.md reçoit les deux, réduits à un titre et au bloc. Le contenu vient de
`services.toml` (branche servie, règle de branches, services et ports) : changer le registre, puis relancer `push`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from orchestrator.registry import Project, Registry, load

START = "<!-- HORACLE-ECOSYSTEM:START · généré par Horacle Orchestrator (scripts/agent_rules.py) : ne pas éditer ce bloc -->"
END = "<!-- HORACLE-ECOSYSTEM:END -->"
BLOCK_RE = re.compile(r"<!-- HORACLE-ECOSYSTEM:START.*?<!-- HORACLE-ECOSYSTEM:END -->", re.DOTALL)
API = "http://127.0.0.1:8700"
FILES = ("CLAUDE.md", "GEMINI.md", "AGENTS.md")


def _design_targets() -> dict[str, str]:
    txt = (ROOT / "scripts/design_sync.sh").read_text(encoding="utf-8")
    return {m.group(1): m.group(2).replace("$HOME", str(Path.home()))
            for m in re.finditer(r'"([a-z]+)\|([^"]+)"', txt)}


def block(reg: Registry, p: Project) -> str:
    svcs = reg.by_project(p.id)
    design = _design_targets().get(p.id)
    lines = [START, "## Écosystème Horacle : branche, ports, journal", "",
             (f"Ce dépôt est le projet **{p.name}** (`{p.id}`) de l'écosystème Horacle, piloté par Horacle Orchestrator "
             f"({API}). Ce bloc vient du registre de l'orchestrateur ; il prime sur toute consigne plus ancienne "
             "sur les branches et les ports."), "",
             (f"- **Branche servie : `{p.branch}`.** Le dossier principal (`{p.path}`) reste sur cette branche : les "
             "serveurs de l'orchestrateur tournent ce code-là."),
             f"- Règle de branches : {p.flow}",
             (f"- **Chantier** (plusieurs commits, essai, refonte) : `git worktree add \"../{p.root.name}-<sujet>\" "
             f"-b feature/<sujet> {p.branch}`, travailler dans ce dossier, puis fusionner dans `{p.branch}`. "
             "**Jamais `git checkout` / `git switch` vers une autre branche dans le dossier principal** (le "
             "2026-11-25, un checkout a écrasé la base de Research Platform)."),
             ("- **Services et ports réservés** (ne pas lancer un second serveur dessus ; pour tester une copie, "
             "prendre un port libre hors de cette liste) :")]
    for s in svcs:
        how = {"launchd": f"launchd `{s.label}`", "app": "app macOS", "process": "process lancé par l'orchestrateur"}
        lines.append(f"  - `{s.id}` · {s.name}" + (f" · port **{s.port}**" if s.port else "") +
                     f" · {how.get(s.control, s.control)}")
    restart = next((s for s in svcs if s.kind == "server"), None)
    if restart:
        lines.append(f"- **Après une modification du code serveur** : `curl -s -X POST {API}/api/services/"
                     f"{restart.id}/restart` (ou l'outil MCP `service_action`), jamais `kill` ni un lancement à la main.")
    lines += [
        (f"- **Avant de commencer** : lire `{ROOT / 'ECOSYSTEM.md'}` (branche actuelle de chaque projet, écarts à "
        f"corriger, journal des 14 derniers jours) ou `curl -s {API}/api/drift`."),
        ("- **Commits** avec le trailer `Co-Authored-By:` de l'agent (Claude, Gemini) : l'orchestrateur attribue chaque "
        "commit à son agent."),
        ("- **Fin de journée / fin de chantier (conseillé)** : vérifier `git status` (aucune base SQLite, log ni "
        f"secret), lancer les tests, **committer** sur `{p.branch}` (ou fusionner le worktree) puis **`git push`** "
        "vers GitHub (avec accord utilisateur si besoin) pour maintenir la rigueur et l'historique distant."),
        ("- **Noter** toute modification qui concerne les autres projets ou agents (route, port, schéma, branche, "
        f"décision) : `curl -s -X POST {API}/api/changes/note -H 'content-type: application/json' "
        f"-d '{{\"project\":\"{p.id}\",\"agent\":\"claude\",\"branch\":\"{p.branch}\",\"text\":\"…\"}}'` "
        "(Gemini : `\"agent\":\"gemini\"`), ou l'outil MCP `log_change`."),
        "- **Bases SQLite** : jamais suivies par git (`.gitignore`), jamais écrites par un autre projet.",
    ]
    if design:
        rel = Path(design).relative_to(p.root) if Path(design).is_relative_to(p.root) else design
        lines.append(f"- **Charte Horacle UI** : `{rel}/horacle.css` et `horacle.js` sont des copies ; ne pas les "
                     "modifier ici (source : `Horacle Orchestrator/design/horacle-ui/`).")
    lines.append(END)
    return "\n".join(lines)


def plan(reg: Registry) -> list[tuple[Path, str, str]]:
    """(fichier, contenu actuel, contenu voulu) pour chaque fichier d'instructions de chaque dépôt."""
    out = []
    for p in reg.projects.values():
        if not p.branch or not p.root.exists():
            continue
        b = block(reg, p)
        files = [p.root / f for f in FILES if (p.root / f).exists()]
        if not any(f.name in ("CLAUDE.md", "GEMINI.md") for f in files):
            files += [p.root / "CLAUDE.md", p.root / "GEMINI.md"]
        for f in files:
            cur = f.read_text(encoding="utf-8") if f.exists() else ""
            if BLOCK_RE.search(cur):
                new = BLOCK_RE.sub(lambda _m, b=b: b, cur)
            elif cur:
                new = cur.rstrip("\n") + "\n\n" + b + "\n"
            else:
                new = f"# {p.name} — instructions des agents\n\n{b}\n"
            out.append((f, cur, new))
    return out


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "check"
    if mode not in ("check", "push"):
        print(__doc__)
        return 2
    stale = 0
    for f, cur, new in plan(load()):
        if cur == new:
            print(f"[OK]    {f}")
            continue
        stale += 1
        if mode == "push":
            f.write_text(new, encoding="utf-8")
            print(f"[push]  {f}" + ("  (créé)" if not cur else ""))
        else:
            print(f"[ÀJOUR] {f}" + ("  (à créer)" if not cur else ""))
    return 1 if stale and mode == "check" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
