"""Pont lecture seule pour Productivité & Rendement (temps Mac/iPhone/hors-Mac, GitHub, livrables)."""

from __future__ import annotations

from .. import activity, github_tracker
from ..registry import Registry
from . import _CACHE, cached, safe


def invalidate() -> None:
    """Invalide le cache après une synchronisation, résolution d'absence ou ajout de règle."""
    prefix = f"{__name__}."
    for k in [key for key in _CACHE if key.startswith(prefix)]:
        _CACHE.pop(k, None)


@safe
@cached(60, swr=1800)
def overview(reg: Registry, period: str = "today", day: str = "") -> dict:
    return activity.dashboard(reg, period=period, day=day, refresh=False)


@safe
@cached(120, swr=1800)
def github(reg: Registry, days: int = 30) -> dict:
    return github_tracker.summary(reg, days=days, refresh=False)
