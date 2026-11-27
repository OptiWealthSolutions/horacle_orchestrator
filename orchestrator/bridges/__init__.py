"""Ponts vers chaque projet. Lecture seule, sauf les actions explicites (refresh modèle, ingestion).

Règle : un pont ne lève jamais. Il renvoie `{"ok": False, "error": ...}` pour que l'UI dise ce qui manque.
"""

from __future__ import annotations

import re
import subprocess
import time
from functools import wraps
from pathlib import Path

_CACHE: dict[str, tuple[float, object]] = {}


def cached(ttl: float):
    """Cache mémoire par clé (nom + args). `refresh=True` le contourne."""

    def deco(fn):
        @wraps(fn)
        def wrapper(*args, refresh: bool = False, **kw):
            key = f"{fn.__module__}.{fn.__name__}:{args}:{sorted(kw.items())}"
            hit = _CACHE.get(key)
            if hit and not refresh and time.monotonic() - hit[0] < ttl:
                return hit[1]
            val = fn(*args, **kw)
            _CACHE[key] = (time.monotonic(), val)
            return val

        return wrapper

    return deco


def safe(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except Exception as e:  # un pont muet vaut mieux qu'une page blanche
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    return wrapper


def git_log(path: Path, n: int = 6) -> list[dict]:
    if not (path / ".git").exists():
        return []
    try:
        out = subprocess.run(["git", "-C", str(path), "log", f"-{n}", "--pretty=format:%h\x1f%cI\x1f%s"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 3:
            rows.append({"hash": parts[0], "at": parts[1], "subject": parts[2]})
    return rows


def git_dirty(path: Path) -> int | None:
    if not (path / ".git").exists():
        return None
    try:
        out = subprocess.run(["git", "-C", str(path), "status", "--porcelain"], capture_output=True, text=True,
                             timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return len([x for x in out.splitlines() if x.strip()])


def recent_files(root: Path, pattern: str, n: int = 8) -> list[dict]:
    files = [p for p in root.glob(pattern) if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "path": str(p), "mtime": p.stat().st_mtime, "size": p.stat().st_size}
            for p in files[:n]]


def _md_clean(s: str) -> str:
    return re.sub(r"\*\*|__|`", "", s).strip()


def md_sections(text: str) -> list[dict]:
    """Découpe un Markdown en sections `## …` : paragraphes, puces et tableaux, texte tel quel (sans gras ni code).

    Sert à afficher un document de décision d'un autre dépôt sans en recopier ni recalculer les chiffres.
    """
    out: list[dict] = []
    cur: dict = {"title": "", "level": 1, "paras": [], "bullets": [], "tables": []}
    table: list[list[str]] | None = None

    def close_table():
        nonlocal table
        if table and len(table) >= 2:
            cur["tables"].append({"head": table[0], "rows": table[1:]})
        table = None

    last = ""  # "para" | "bullet" | "" : ce que la ligne précédente a ouvert (une ligne vide ferme tout)
    for raw in text.splitlines():
        line = raw.rstrip()
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            close_table()
            out.append(cur)
            cur = {"title": _md_clean(m.group(2)), "level": len(m.group(1)), "paras": [], "bullets": [], "tables": []}
            last = ""
            continue
        if line.startswith("|"):
            cells = [_md_clean(c) for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                continue
            table = (table or []) + [cells]
            last = ""
            continue
        close_table()
        if not line.strip():
            last = ""
            continue
        b = re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)$", line)
        if b:
            cur["bullets"].append(_md_clean(b.group(1)))
            last = "bullet"
        elif last == "bullet":
            cur["bullets"][-1] += " " + _md_clean(line)
        elif last == "para":
            cur["paras"][-1] += " " + _md_clean(line)
        else:
            cur["paras"].append(_md_clean(line))
            last = "para"
    close_table()
    out.append(cur)
    return [s for s in out if s["title"] or s["paras"] or s["tables"] or s["bullets"]]
