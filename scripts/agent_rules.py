"""Bloc « Écosystème Horacle » dans les instructions agents de chaque dépôt (CLAUDE.md, GEMINI.md, AGENTS.md).

    uv run python scripts/agent_rules.py check   # dit quels fichiers sont à jour (code de sortie 1 sinon)
    uv run python scripts/agent_rules.py push    # écrit ou remplace le bloc (à la demande de l'utilisateur)

Un GEMINI.md / AGENTS.md qui importe `@./CLAUDE.md` ne reçoit pas le bloc (source unique : CLAUDE.md).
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
IMPORT_RE = re.compile(r"^@(\./)?CLAUDE\.md\s*$", re.MULTILINE)


def _design_targets() -> dict[str, str]:
    txt = (ROOT / "scripts/design_sync.sh").read_text(encoding="utf-8")
    return {m.group(1): m.group(2).replace("$HOME", str(Path.home()))
            for m in re.finditer(r'"([a-z]+)\|([^"]+)"', txt)}


def block(reg: Registry, p: Project) -> str:
    svcs = reg.by_project(p.id)
    design = _design_targets().get(p.id)
    lines = [START, "## Écosystème Horacle", "",
             f"Projet **{p.name}** (`{p.id}`), orchestrateur {API}. Ce bloc prime (branches, ports).", "",
             (f"- **Branche servie `{p.branch}`** : `{p.path}` n'en change jamais (ni `git checkout` ni `switch`). "
              f"{p.flow}"),
             (f"- Chantier : `git worktree add \"../{p.root.name}-<sujet>\" -b feature/<sujet> {p.branch}`, puis "
              f"fusion dans `{p.branch}`.")]
    how = {"launchd": "launchd `{}`", "app": "app macOS", "process": "process orchestrateur"}
    ports = [f"`{s.id}`" + (f" :{s.port}" if s.port else "") + f" ({how.get(s.control, s.control).format(s.label)})"
             for s in svcs]
    if ports:
        lines.append(f"- Ports réservés, pas de doublon : {' ; '.join(ports)}.")
    restart = next((s for s in svcs if s.kind == "server"), None)
    if restart:
        lines.append(f"- Redémarrer : `POST {API}/api/services/{restart.id}/restart` (MCP `service_action`), jamais "
                     "`kill`.")
    lines += [
        "- Inter-projets au besoin : MCP `code_status` ou `GET /api/drift` (pas `ECOSYSTEM.md` en entier).",
        ("- Commits `Co-Authored-By:`, tests verts, aucune base SQLite suivie ou écrite hors de son projet. Changement "
         f"inter-projets : MCP `log_change` (`project=\"{p.id}\", branch=\"{p.branch}\"`)."),
    ]
    if design:
        rel = Path(design).relative_to(p.root) if Path(design).is_relative_to(p.root) else design
        lines.append(f"- Horacle UI : `{rel}/horacle.{{css,js}}` = copies, source "
                     "`Horacle Orchestrator/design/horacle-ui/`.")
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
            if f.name != "CLAUDE.md" and IMPORT_RE.search(cur):
                # fichier qui importe CLAUDE.md : le bloc y est déjà, on ne le répète pas
                out.append((f, cur, BLOCK_RE.sub("", cur).rstrip("\n") + "\n"))
                continue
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
