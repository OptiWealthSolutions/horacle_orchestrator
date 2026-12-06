"""PropFirm Research Lab : le banc de test (`tools/banc.py`, :8830) du dépôt `propfirm research hub`.

Le Prop Hub (:8815) est abandonné : tout vient du banc. Lecture seule.
- Banc allumé : `/api/version`, `/api/catalogue`, `/api/paniers?plan=…` ; la réponse est gardée dans
  `data/cache/proplab_banc.json` pour le jour où le banc est éteint (l'UI affiche alors l'âge du cache).
- Toujours : les fichiers produits par le banc dans `research/banc/` (recommandation, plan d'achat 1 500 €).
Les chiffres sont ceux du banc, tels quels : l'orchestrateur ne requalifie jamais une stratégie.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from .. import httpclient as httpx
from ..registry import DATA_DIR
from . import cached, git_dirty, git_log, recent_files, safe

ROOT = Path("/Users/leolombardini/Projets/propfirm research hub")
BANC = "http://127.0.0.1:8830"
FILES = ROOT / "research/banc"
FONDS_PROPRES_FILE = ROOT / "research/programme/fonds_propres/orchestrator_export.json"
CACHE = DATA_DIR / "cache" / "proplab_banc.json"
PLAN = "ftmo:100K_2step"


def _get(path: str, timeout: float = 6.0):
    r = httpx.get(f"{BANC}{path}", timeout=timeout)
    r.raise_for_status()
    return r.json()


def _json(name: str):
    try:
        return json.loads((FILES / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _live() -> dict | None:
    """Interroge le banc ; None s'il est éteint (connexion refusée : immédiat)."""
    try:
        version = _get("/api/version", 2.5)
    except httpx.HTTPError:
        return None
    out = {"version": version, "at": time.time()}
    for key, path in (("catalogue", "/api/catalogue"), ("paniers", f"/api/paniers?plan={PLAN}")):
        try:
            out[key] = _get(path, 20)
        except (httpx.HTTPError, ValueError) as e:
            out[key] = {"error": f"{type(e).__name__}: {e}"}
    return out


def _banc() -> tuple[dict | None, str]:
    """(données, source) ; source ∈ live | cache | none."""
    live = _live()
    if live:
        try:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(live, ensure_ascii=False))
        except OSError:
            pass
        return live, "live"
    try:
        return json.loads(CACHE.read_text()), "cache"
    except (OSError, ValueError):
        return None, "none"


def _baskets(paniers: dict | None) -> list[dict]:
    out = []
    for p in (paniers or {}).get("paniers") or []:
        m = p.get("mesure") or {}
        is_, oos = m.get("IS") or {}, m.get("OOS") or {}
        out.append({
            "name": p.get("nom"), "legs": p.get("jambes"), "weights": p.get("poids"), "origin": p.get("origine"),
            "note": p.get("note"), "created": p.get("créé"), "plan": m.get("plan"), "fees": m.get("frais"),
            "setting": m.get("réglage IS"), "sharpe_is": m.get("Sharpe IS"), "sharpe_oos": m.get("Sharpe OOS"),
            "r_is": m.get("R/an IS"), "r_oos": m.get("R/an OOS"), "dd_r": m.get("creux max R"),
            "trades_month": m.get("trades/mois"), "corr_is": m.get("corrélation moyenne IS"),
            "is": {"net": is_.get("net 1 an"), "net_med": is_.get("net médian 1 an"),
                   "p_pos": is_.get("P(net>0) 1 an"), "p_funded": is_.get("P(financé)"),
                   "broken": is_.get("cassé 1 an"), "days_funded": is_.get("jours financé")},
            "oos": {"starts": oos.get("départs"), "p_funded_first": oos.get("P(financé) 1er compte"),
                    **{h: {"net": (oos.get(h) or {}).get("argent net moyen"),
                           "net_med": (oos.get(h) or {}).get("argent net médian"),
                           "p_pos": (oos.get(h) or {}).get("P(net > 0)"),
                           "p_funded": (oos.get(h) or {}).get("P(financé)"),
                           "n": (oos.get(h) or {}).get("trajectoires")} for h in ("3 mois", "6 mois")}},
            "sharpe_years": m.get("Sharpe par année"), "spark": m.get("spark"),
        })
    return out


def _purchase() -> dict | None:
    """Plan d'achat 1 500 € (`research/banc/achat_1500.json`) : les deux solutions, candidats retenus seulement."""
    a = _json("achat_1500.json")
    if not a:
        return None
    cands = a.get("candidats") or []
    f = FILES / "achat_1500.json"

    def sol(key):
        s = a.get(key) or {}
        return {"cost": s.get("coût €"), "ev": s.get("EV €"),
                "picks": [cands[i] for i in s.get("indices", []) if 0 <= i < len(cands)]}

    return {"rules": a.get("règles"), "mtime": f.stat().st_mtime, "n_candidates": len(cands),
            "is_1y": sol("solution · EV 1 an IS €"), "oos_6m": sol("solution · EV 6 mois OOS €")}


def _recommendation() -> dict | None:
    r = _json("recommandation.json")
    if not r:
        return None
    return {"verdict": r.get("verdict"), "cfd": r.get("panier CFD"), "futures": r.get("panier futures"),
            "sharpe_cfd": r.get("Sharpe CFD"), "sharpe_futures": r.get("Sharpe futures"),
            "mtime": (FILES / "recommandation.json").stat().st_mtime}


@safe
@cached(120, swr=1800)
def baskets() -> dict:
    """Paniers mesurés par le banc (plan FTMO 100K 2 étapes), plan d'achat, recommandation."""
    b, source = _banc()
    p = (b or {}).get("paniers") or {}
    return {"ok": True, "source": source, "at": (b or {}).get("at"), "plan": PLAN,
            "baskets": _baskets(p), "error": p.get("error") if isinstance(p, dict) else None,
            "purchase": _purchase(), "recommendation": _recommendation()}


@safe
@cached(120, swr=1800)
def fonds_propres() -> dict:
    """Paniers compte propre exportés depuis propfirm research hub (lecture seule)."""
    try:
        raw = json.loads(FONDS_PROPRES_FILE.read_text(encoding="utf-8"))
    except OSError as e:
        return {"ok": False, "error": f"Export fonds propres introuvable ({e})"}
    except ValueError as e:
        return {"ok": False, "error": f"JSON fonds propres invalide ({e})"}
    return {"ok": True, "mtime": FONDS_PROPRES_FILE.stat().st_mtime, **raw}


@safe
@cached(60, swr=1800)
def overview() -> dict:
    b, source = _banc()
    cat = (b or {}).get("catalogue") or {}
    rows = cat.get("lignes") or []
    return {
        "ok": True,
        "source": source,
        "at": (b or {}).get("at"),
        "version": (b or {}).get("version"),
        "n_strategies": cat.get("n_total"),
        "n_visible": cat.get("n_visibles"),
        "n_passing": cat.get("n_recommandables"),
        "catalogue": rows[:40],
        "catalogue_error": cat.get("error"),
        "docs": recent_files(ROOT / "docs", "*.md", 10),
        "git": git_log(ROOT, 8),
        "dirty": git_dirty(ROOT),
    }
