"""Ponts vers chaque projet. Lecture seule, sauf les actions explicites (refresh modèle, ingestion).

Règle : un pont ne lève jamais. Il renvoie `{"ok": False, "error": ...}` pour que l'UI dise ce qui manque.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from functools import wraps
from pathlib import Path

_CACHE: dict[str, tuple[float, object]] = {}
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
_REVALIDATING: set[str] = set()
ERROR_TTL = 10.0


def _lock_for(key: str) -> threading.Lock:
    with _LOCKS_GUARD:
        lk = _LOCKS.get(key)
        if lk is None:
            lk = _LOCKS[key] = threading.Lock()
        return lk


def _ok(val: object) -> bool:
    return not (isinstance(val, dict) and val.get("ok") is False)


def cached(ttl: float, swr: float = 0.0):
    """Cache mémoire par clé (nom + args). `refresh=True` le contourne.

    - Un seul calcul à la fois par clé (single-flight) : deux vues qui demandent la même donnée froide
      attendent le même calcul au lieu de le lancer deux fois.
    - `swr` (stale-while-revalidate, secondes) : passé `ttl` mais avant `ttl + swr`, la valeur périmée est
      rendue tout de suite et recalculée en tâche de fond. Une erreur n'est jamais servie périmée.
    - Une erreur (`{"ok": False}`) ne reste en cache que `ERROR_TTL` secondes : un projet qui redémarre ne laisse
      pas sa panne affichée pendant tout le TTL. Un recalcul de fond raté ne remplace pas la dernière valeur bonne.
    """

    def deco(fn):
        def compute(key, args, kw, keep_good: bool = False):
            val = fn(*args, **kw)
            if _ok(val):
                _CACHE[key] = (time.monotonic(), val)
                return val
            prev = _CACHE.get(key)
            if keep_good and prev and _ok(prev[1]):
                return prev[1]
            _CACHE[key] = (time.monotonic() - max(0.0, ttl - ERROR_TTL), val)  # expire dans ERROR_TTL s
            return val

        def revalidate(key, args, kw):
            try:
                with _lock_for(key):
                    compute(key, args, kw, keep_good=True)
            except Exception:  # noqa: S110 - la valeur périmée reste servie, la prochaine demande retentera
                pass
            finally:
                _REVALIDATING.discard(key)

        @wraps(fn)
        def wrapper(*args, refresh: bool = False, **kw):
            key = f"{fn.__module__}.{fn.__name__}:{args}:{sorted(kw.items())}"
            hit = _CACHE.get(key)
            if hit and not refresh:
                age = time.monotonic() - hit[0]
                if age < ttl:
                    return hit[1]
                if swr and age < ttl + swr and _ok(hit[1]):
                    if key not in _REVALIDATING:
                        _REVALIDATING.add(key)
                        threading.Thread(target=revalidate, args=(key, args, kw), daemon=True).start()
                    return hit[1]
            with _lock_for(key):
                hit = _CACHE.get(key)  # calculé pendant l'attente du verrou
                if hit and not refresh and time.monotonic() - hit[0] < ttl:
                    return hit[1]
                return compute(key, args, kw)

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
