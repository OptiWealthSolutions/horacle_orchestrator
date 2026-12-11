"""Boîte d'alertes : ce que la veille temps réel a signalé, gardé avec un statut (nouvelle, lue, traitée).

Les alertes ne naissent pas ici : ce sont les annonces du fil (squawk, presse du Hub) qui répondent à une règle de
mots-clés (`bridges/live.py`, réglable dans Réglages › Alertes), les données à fort impact publiées dans le
calendrier économique et les bascules COT (net vendeur ↔ net acheteur au-delà d'un seuil, `cot_flips`). La boucle de l'orchestrateur relève le fil toutes les 30 s et range les nouvelles ; rien n'est
noté ni recalculé, l'écart au consensus d'une donnée est une soustraction faite par le pont.
"""

from __future__ import annotations

import time

from datetime import UTC, datetime

from . import store
from .bridges import hub, live

EVERY_S = 30
DATA_WINDOW_H = 3  # une donnée publiée depuis moins de 3 h devient une alerte
KEEP_DAYS = 60
COT_FLIP_PCT = 5  # bascule COT : |long − short| en % des positions non commerciales, réglable (Réglages › Variables)
COT_EVERY_S = 3600  # le rapport COT est hebdomadaire : une lecture par heure suffit
_cot_read = {"at": 0.0}


def _side(v: float, seuil: float) -> int:
    return 1 if v >= seuil else -1 if v <= -seuil else 0


def _net(share: float) -> float:
    """Part longue du Hub (`net_pct` = 100 × long / (long + short), 50 = à plat) → position nette en % du brut."""
    return 2.0 * share - 100.0


def cot_flips(rows: list[dict], seuil: float, published: str | None = None) -> list[dict]:
    """Bascules COT → alertes. Une bascule : la position nette des non-commerciaux, (long − short) / (long + short)
    tirée de la part longue publiée par le Hub, passe au-delà de +seuil alors que sa dernière position hors de la bande
    ±seuil était sous −seuil (net vendeur → net acheteur), ou l'inverse. Une seule alerte par contrat et par rapport.
    Pur : testable sans réseau."""
    out = []
    try:
        ts = datetime.fromisoformat(published).replace(tzinfo=UTC).timestamp() if published else time.time()
    except ValueError:
        ts = time.time()
    for r in rows:
        share = r.get("net_pct")
        hist = [_net(x) for x in (r.get("band") or [])[:-1] if isinstance(x, (int, float))]  # band[-1] = cette semaine
        if not isinstance(share, (int, float)) or not hist or r.get("stale"):
            continue
        cur = _net(share)
        now_side = _side(cur, seuil)
        if now_side == 0 or _side(hist[-1], seuil) == now_side:
            continue  # dans la bande, ou déjà de ce côté la semaine passée
        before = next((s for s in (_side(x, seuil) for x in reversed(hist)) if s), 0)
        if before != -now_side:
            continue
        way = "net vendeur → net acheteur" if now_side > 0 else "net acheteur → net vendeur"
        asset = (r.get("asset") or {}).get("label") or r.get("name") or r.get("code")
        out.append({"id": f"cot:{r.get('code')}:{r.get('date')}:{now_side}", "ts": ts, "source": "COT CFTC (Hub)",
                    "kind": "cot", "title": f"COT {r.get('name') or r.get('code')} ({asset}) : {way}, "
                                            f"net {cur:+.1f} % des positions spéculatives, {hist[-1]:+.1f} % la semaine "
                                            f"précédente (seuil ±{seuil:g} %, rapport du {r.get('date')})",
                    "tags": ["COT", "bascule"], "url": "http://127.0.0.1:8000/#cot",
                    "data": {"net": round(cur, 2), "prev_net": round(hist[-1], 2), "long_share": share, "seuil": seuil, "chg1": r.get("chg1"),
                             "chg4": r.get("chg4"), "code": r.get("code"), "asset": asset, "report": r.get("date")}})
    return out


def _cot(sources: dict) -> list[dict]:
    if not sources.get("cot", True) or time.time() - _cot_read["at"] < COT_EVERY_S:
        return []
    d = hub.intel("cot")
    if not d.get("ok"):
        return []
    _cot_read["at"] = time.time()
    return cot_flips(d.get("rows") or [], float(COT_FLIP_PCT), d.get("published"))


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
        rows += _cot(src)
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
