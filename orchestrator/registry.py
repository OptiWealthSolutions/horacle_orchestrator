"""Registre de l'écosystème : lit `services.toml`, seule source des commandes autorisées."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = Path(os.environ.get("HO_REGISTRY", ROOT / "services.toml"))
DATA_DIR = Path(os.environ.get("HO_DATA", ROOT / "data"))

CONTROLS = {"launchd", "process", "app"}
KINDS = {"server", "job", "app"}
ROLES = {"ui", "api", "app", "tool", "dev", "job"}
CORE_ROLES = {"ui", "api", "app"}


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    tagline: str = ""
    path: str = ""
    repo: str = ""
    db: str = ""
    branch: str = ""  # branche que le checkout principal doit servir (celle que tournent les serveurs)
    flow: str = ""  # règle de branches du projet, en une ligne (lue par les agents dans ECOSYSTEM.md)

    @property
    def root(self) -> Path:
        return Path(os.path.expanduser(self.path))


@dataclass(frozen=True)
class Service:
    id: str
    project: str
    name: str
    kind: str
    control: str
    port: int | None = None
    health: str = "/"
    open: str = ""
    label: str = ""
    cwd: str = ""
    cmd: tuple[str, ...] = ()
    match: str = ""
    app: str = ""
    process: str = ""
    app_name: str = ""
    log: str = ""
    role: str = ""
    shot: str = ""  # URL à photographier pour la tuile (défaut : open)
    static: bool = False  # sert des fichiers statiques : une modification du code ne demande pas de relance
    enabled: bool = True  # false : service désactivé (non sondé, non démarrable)

    @property
    def is_core(self) -> bool:
        return self.role in CORE_ROLES

    @property
    def health_url(self) -> str | None:
        if not self.port:
            return None
        return f"http://127.0.0.1:{self.port}{self.health}"


@dataclass(frozen=True)
class Database:
    id: str
    project: str
    name: str
    path: str

    @property
    def file(self) -> Path:
        return Path(os.path.expanduser(self.path))


@dataclass
class Registry:
    host: str = "127.0.0.1"
    port: int = 8700
    sample_seconds: int = 60
    retention_days: int = 7
    backup_hour: int = 3
    backup_days: int = 7
    refresh_hours: tuple[int, ...] = (7, 12, 20)
    projects: dict[str, Project] = field(default_factory=dict)
    databases: dict[str, Database] = field(default_factory=dict)
    services: dict[str, Service] = field(default_factory=dict)

    def by_project(self, project_id: str) -> list[Service]:
        return [s for s in self.services.values() if s.project == project_id]


class RegistryError(ValueError):
    pass


def load(path: Path = REGISTRY_PATH) -> Registry:
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    orch = raw.get("orchestrator", {})
    reg = Registry(
        host=orch.get("host", "127.0.0.1"),
        port=int(orch.get("port", 8700)),
        sample_seconds=int(orch.get("sample_seconds", 60)),
        retention_days=int(orch.get("retention_days", 7)),
        backup_hour=int(orch.get("backup_hour", 3)),
        backup_days=int(orch.get("backup_days", 7)),
        refresh_hours=tuple(sorted({int(h) for h in orch.get("refresh_hours", (7, 12, 20)) if 0 <= int(h) <= 23})),
    )
    for p in raw.get("project", []):
        proj = Project(**p)
        if proj.id in reg.projects:
            raise RegistryError(f"projet en double : {proj.id}")
        reg.projects[proj.id] = proj
    for s in raw.get("service", []):
        s = dict(s)
        s["cmd"] = tuple(s.get("cmd", ()))
        s.setdefault("role", "job" if s.get("kind") == "job" else "app" if s.get("kind") == "app" else "ui")
        svc = Service(**s)
        _validate(svc, reg)
        reg.services[svc.id] = svc
    for d in raw.get("database", []):
        db = Database(**d)
        if db.id in reg.databases:
            raise RegistryError(f"base en double : {db.id}")
        if db.project not in reg.projects:
            raise RegistryError(f"base {db.id} : projet inconnu {db.project!r}")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", db.id):
            raise RegistryError(f"base {db.id} : id en minuscules, chiffres et tirets")
        reg.databases[db.id] = db
    return reg


def _validate(svc: Service, reg: Registry) -> None:
    if svc.id in reg.services:
        raise RegistryError(f"service en double : {svc.id}")
    if svc.project not in reg.projects:
        raise RegistryError(f"{svc.id} : projet inconnu {svc.project!r}")
    if svc.control not in CONTROLS:
        raise RegistryError(f"{svc.id} : control {svc.control!r} hors {sorted(CONTROLS)}")
    if svc.kind not in KINDS:
        raise RegistryError(f"{svc.id} : kind {svc.kind!r} hors {sorted(KINDS)}")
    if svc.role not in ROLES:
        raise RegistryError(f"{svc.id} : role {svc.role!r} hors {sorted(ROLES)}")
    if (svc.kind == "job") != (svc.role == "job"):
        raise RegistryError(f"{svc.id} : role job ⇔ kind job")
    if svc.kind == "server" and not svc.port:
        raise RegistryError(f"{svc.id} : un server doit avoir un port")
    if svc.control == "launchd" and not svc.label:
        raise RegistryError(f"{svc.id} : launchd sans label")
    if svc.control == "process" and not (svc.cmd and svc.cwd and svc.match and svc.port):
        raise RegistryError(f"{svc.id} : process exige cmd, cwd, match et port")
    if svc.control == "app" and not (svc.app and svc.process):
        raise RegistryError(f"{svc.id} : app exige app et process")
