"""Pont lecture seule pour la vue VPS : état de configuration SSH, profils, tunnels et jobs locaux.

Ne déclenche jamais de connexion SSH réseau en lecture.
"""

from __future__ import annotations

from .. import store, vps
from . import _CACHE, cached, safe


def invalidate() -> None:
    """Invalide le cache du pont VPS après une modification locale (config, job, tunnel)."""
    prefix = f"{__name__}."
    for k in [key for key in _CACHE if key.startswith(prefix)]:
        _CACHE.pop(k, None)


@safe
@cached(15)
def overview() -> dict:
    cfg = vps.load_config()
    st = vps.config_status(cfg)
    ssh_env = vps.discover_ssh_environment()
    tunnels = vps.list_tunnels()
    jobs = store.vps_jobs(limit=60)
    counts = {
        "total": len(jobs),
        "prepared": sum(1 for j in jobs if j["status"] == "prepared"),
        "running": sum(1 for j in jobs if j["status"] in {"queued", "running"}),
        "completed": sum(1 for j in jobs if j["status"] == "completed"),
        "failed": sum(1 for j in jobs if j["status"] == "failed"),
        "tunnels_running": sum(1 for t in tunnels if t["status"] == "running"),
    }
    return {
        "ok": True,
        "config": cfg,
        "status": st,
        "ssh_env": ssh_env,
        "profiles": vps.list_profiles(),
        "tunnels": tunnels,
        "jobs": jobs,
        "stats": counts,
    }
