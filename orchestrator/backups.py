"""Sauvegarde quotidienne des bases SQLite de l'écosystème (déclarées en `[[database]]` dans services.toml).

Lecture seule : la source est ouverte en `mode=ro` et copiée par l'API de sauvegarde de SQLite, cohérente même
pendant une écriture (WAL compris). La copie est vérifiée (`PRAGMA quick_check`) puis compressée :
`data/backups/AAAA-MM-JJ/<id>.db.gz` + `manifest.json`. On garde `backup_days` jours.

L'orchestrateur ne restaure jamais une base : la restauration se fait à la main, application arrêtée (README).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from .registry import DATA_DIR, Database, Registry

BACKUPS = DATA_DIR / "backups"
STALE_HOURS = 36  # au-delà, la dernière sauvegarde réussie d'une base est jugée trop vieille


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True, timeout=10)


def _copy(src: Path, dst: Path) -> str:
    """Copie cohérente de `src` vers `dst` ; renvoie la méthode employée."""
    try:
        with closing(_ro(src)) as s, closing(sqlite3.connect(dst)) as d:
            s.backup(d)
        return "backup"
    except sqlite3.OperationalError:
        # Base WAL sans processus ouvert ni droit de créer le -shm : on copie les fichiers à froid puis on sauvegarde
        # depuis la copie (la source n'est toujours pas ouverte en écriture).
        tmp = Path(tempfile.mkdtemp(prefix="ho-bk-"))
        try:
            for suffix in ("", "-wal", "-shm"):
                f = src.with_name(src.name + suffix)
                if f.exists():
                    shutil.copy2(f, tmp / (src.name + suffix))
            with closing(sqlite3.connect(tmp / src.name)) as s, closing(sqlite3.connect(dst)) as d:
                s.backup(d)
            return "copie à froid"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def backup_one(db: Database, day_dir: Path) -> dict:
    t0 = time.monotonic()
    src = db.file
    out = {"id": db.id, "project": db.project, "name": db.name, "src": str(src), "ok": False}
    if not src.exists():
        return {**out, "error": "base introuvable"}
    tmp_dir = Path(tempfile.mkdtemp(prefix="ho-bk-"))
    try:
        raw = tmp_dir / f"{db.id}.db"
        out["method"] = _copy(src, raw)
        with closing(sqlite3.connect(raw)) as c:
            check = c.execute("PRAGMA quick_check").fetchone()[0]
            tables = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        out.update(check=check, tables=tables, size_db=raw.stat().st_size, src_mtime=src.stat().st_mtime)
        gz = day_dir / f"{db.id}.db.gz"
        h = hashlib.sha256()
        with open(raw, "rb") as fi, gzip.open(gz, "wb", compresslevel=6) as fo:
            for chunk in iter(lambda: fi.read(1 << 20), b""):
                h.update(chunk)
                fo.write(chunk)
        out.update(file=gz.name, size_gz=gz.stat().st_size, sha256=h.hexdigest(), ok=check == "ok")
        if check != "ok":
            out["error"] = f"quick_check : {check}"
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    out["seconds"] = round(time.monotonic() - t0, 2)
    return out


def run(reg: Registry, day: str | None = None) -> dict:
    day = day or date.today().isoformat()
    day_dir = BACKUPS / day
    day_dir.mkdir(parents=True, exist_ok=True)
    results = [backup_one(db, day_dir) for db in reg.databases.values()]
    manifest = {"day": day, "at": datetime.now().astimezone().isoformat(timespec="seconds"), "results": results}
    (day_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    prune(reg.backup_days)
    return manifest


def prune(keep_days: int) -> list[str]:
    """Supprime les dossiers de sauvegarde au-delà des `keep_days` plus récents (seulement des dossiers AAAA-MM-JJ)."""
    if not BACKUPS.exists():
        return []
    days = sorted(p for p in BACKUPS.iterdir() if p.is_dir() and _is_day(p.name))
    gone = []
    for p in days[:-keep_days] if keep_days > 0 else []:
        shutil.rmtree(p, ignore_errors=True)
        gone.append(p.name)
    return gone


def _is_day(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return len(s) == 10
    except ValueError:
        return False


def has_today() -> bool:
    return (BACKUPS / date.today().isoformat() / "manifest.json").exists()


def status(reg: Registry) -> dict:
    """Jours conservés, et pour chaque base sa dernière sauvegarde réussie."""
    days = []
    if BACKUPS.exists():
        for p in sorted((p for p in BACKUPS.iterdir() if p.is_dir() and _is_day(p.name)), reverse=True):
            try:
                m = json.loads((p / "manifest.json").read_text())
            except (OSError, ValueError):
                m = {"day": p.name, "results": []}
            m["bytes"] = sum(f.stat().st_size for f in p.iterdir() if f.is_file())
            days.append(m)
    now = time.time()
    last: dict[str, dict] = {}
    for m in days:  # du plus récent au plus ancien
        for r in m.get("results", []):
            if r.get("ok") and r["id"] not in last:
                at = datetime.fromisoformat(m["at"]).timestamp() if m.get("at") else None
                last[r["id"]] = {"day": m["day"], "at": m.get("at"), "size_gz": r.get("size_gz"),
                                 "stale": at is None or now - at > STALE_HOURS * 3600,
                                 "path": str(BACKUPS / m["day"] / r.get("file", ""))}
    dbs = [{"id": d.id, "project": d.project, "name": d.name, "path": str(d.file), "exists": d.file.exists(),
            "last": last.get(d.id)} for d in reg.databases.values()]
    return {"dir": str(BACKUPS), "hour": reg.backup_hour, "keep_days": reg.backup_days, "databases": dbs, "days": days,
            "total_bytes": sum(d["bytes"] for d in days),
            "ok": all(x["last"] and not x["last"]["stale"] for x in dbs if x["exists"])}
