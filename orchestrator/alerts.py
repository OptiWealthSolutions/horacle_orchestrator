"""Boîte d'alertes : ce que la veille temps réel a signalé, gardé avec un statut (nouvelle, lue, traitée).

Les alertes ne naissent pas ici : ce sont les annonces du fil (squawk, presse du Hub) qui répondent à une règle de
mots-clés (`bridges/live.py`, réglable dans Réglages › Alertes) et les données à fort impact publiées dans le
calendrier économique. La boucle de l'orchestrateur relève le fil toutes les 30 s et range les nouvelles ; rien n'est
noté ni recalculé, l'écart au consensus d'une donnée est une soustraction faite par le pont.
"""

from __future__ import annotations

import time

from . import store
from .bridges import live

EVERY_S = 30
DATA_WINDOW_H = 3  # une donnée publiée depuis moins de 3 h devient une alerte
KEEP_DAYS = 60


def from_feed(items: list[dict], sources: dict) -> list[dict]:
    """Annonces du fil → alertes, selon les sources activées. Pur : testable sans réseau."""
    out = []
    for x in items:
        if not x.get("alert"):
            continue
        src = "squawk" if x.get("kind") == "squawk" else "presse"
        if not sources.get(src, True):
            continue
        out.append({"id": x["id"], "ts": x.get("ts"), "source": x.get("source"), "kind": src, "title": x.get("title") or "",
                    "tags": x.get("tags") or [], "url": x.get("url"), "data": x.get("data")})
    return out


def from_calendar(events: list[dict], now: float, sources: dict) -> list[dict]:
    """Données à fort impact publiées depuis moins de DATA_WINDOW_H heures → alertes. Pur."""
    if not sources.get("donnees", True):
        return []
    out = []
    for e in events:
        if e.get("importance") != 1 or not e.get("released") or e.get("ts") is None:
            continue
        if not 0 <= now - e["ts"] <= DATA_WINDOW_H * 3600:
            continue
        unit = f"{e.get('scale') or ''}{e.get('unit') or ''}"
        fc = f", consensus {e['forecast']:g}{unit}" if e.get("forecast") is not None else ""
        pv = f", précédent {e['previous']:g}{unit}" if e.get("previous") is not None else ""
        period = f" ({e['period']})" if e.get("period") else ""
        who = e.get("ccy") or e.get("country") or ""
        out.append({"id": f"cal:{e.get('id')}", "ts": e["ts"], "source": "Calendrier", "kind": "donnees",
                    "title": f"{who} · {e.get('title')}{period} : {e['actual']:g}{unit}{fc}{pv}",
                    "tags": ["donnée publiée"],
                    "data": {"actual": e.get("actual"), "forecast": e.get("forecast"), "previous": e.get("previous"),
                             "surprise": e.get("surprise"), "unit": unit, "ccy": e.get("ccy")}})
    return out


def collect() -> dict:
    """Relève le fil et le calendrier, range les nouvelles alertes. Ne lève jamais."""
    try:
        src = live.load_rules()["sources"]
        f = live.feed(limit=300)
        rows = from_feed(f.get("items") or [], src)
        cal = live.calendar(1, 1)
        if cal.get("ok"):
            rows += from_calendar(cal.get("events") or [], time.time(), src)
        n = store.add_alerts(rows)
        return {"ok": True, "seen": len(rows), "new": n}
    except Exception as e:  # un pont ne lève jamais
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def inbox(status: str | None = "open", limit: int = 200, days: int = 14) -> dict:
    status = status if status in (None, "open", *store.ALERT_STATUS) else "open"
    return {"ok": True, "status": status, "items": store.alerts(status, max(1, min(limit, 500)), max(1, min(days, 60))),
            "counts": store.alert_counts(max(1, min(days, 60))), "every_s": EVERY_S, "read_at": time.time()}


def mark(ids: list[str] | None, status: str, where_status: str | None = None) -> dict:
    if status not in store.ALERT_STATUS:
        return {"ok": False, "error": f"statut : {', '.join(store.ALERT_STATUS)}"}
    if ids is not None and (not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or len(ids) > 500):
        return {"ok": False, "error": "ids : liste de 500 identifiants au plus"}
    n = store.set_alert_status(ids, status, where_status)
    return {"ok": True, "updated": n, "counts": store.alert_counts()}
