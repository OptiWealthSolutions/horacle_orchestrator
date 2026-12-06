"""Notes de recherche actions d'Horacle Capital : PDF publiés, données structurées et séries des graphiques.

- `data/investment/notes/notes.json` : manifeste des notes, chiffres transcrits des sources LaTeX telles que
  publiées (en-tête, scénarios, DCF inversé, fourchettes, suivi). Rien n'y est recalculé.
- `data/investment/notes/<id>.pdf` : la note publiée (aperçu dans l'UI). Une note déposée sans entrée dans le
  manifeste apparaît avec son seul PDF.
- `data/investment/notes_data/` : extraits Capitalis ayant servi aux graphiques des notes (historiques de cours,
  états financiers, Monte-Carlo, simulations). Seule dérivation : les régimes de taux, refaits comme dans
  `charts.py` des notes (rendement mensuel moyen selon la variation du 10 ans sur les trois mois précédents).

Doctrine : `docs/DOCTRINE_INVESTISSEMENT.md` (§9, la note de recherche). Un pont ne lève jamais.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..registry import ROOT
from . import cached, safe

NOTES_DIR = ROOT / "data" / "investment" / "notes"
DATA_DIR = ROOT / "data" / "investment" / "notes_data"
DOCTRINE = ROOT / "docs" / "DOCTRINE_INVESTISSEMENT.md"
MAX_PDF = 30 * 1024 * 1024
SIM_MODELS = [("gbm", "Mouvement brownien"), ("jump", "Sauts de Merton"), ("heston", "Volatilité stochastique de Heston"),
              ("fhs", "Historique filtré (FHS)"), ("regime_switching", "Changement de régime"), ("ou", "Retour à la moyenne (O-U)")]
SIM_TYPE = {"gbm": "gbm", "jump": "merton_jump", "heston": "heston", "fhs": "fhs", "regime_switching": "regime_switching", "ou": "ou"}
_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,60}$")


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _fin(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _manifest() -> list[dict]:
    m = _load(NOTES_DIR / "notes.json") or {}
    return [n for n in m.get("notes", []) if isinstance(n, dict) and _ID.match(str(n.get("id", "")))]


def _pdf_for(n: dict) -> Path | None:
    name = n.get("pdf") or f"{n['id']}.pdf"
    p = NOTES_DIR / Path(name).name
    return p if p.is_file() else None


def _summary(n: dict) -> dict:
    pdf = _pdf_for(n)
    return {k: n.get(k) for k in ("id", "ticker", "name", "exchange", "sector", "country", "published", "prices_asof",
                                   "stance", "price_ref", "central_value", "entry_capitalis", "buy_below", "risk_max_pct")} | {
        "has_pdf": pdf is not None, "pdf_size": pdf.stat().st_size if pdf else None, "structured": True}


@safe
def notes() -> dict:
    items = [_summary(n) for n in _manifest()]
    known = {(n.get("pdf") or f"{n['id']}.pdf") for n in _manifest()}
    if NOTES_DIR.is_dir():
        for p in sorted(NOTES_DIR.glob("*.pdf")):
            if p.name not in known and _ID.match(p.stem):
                items.append({"id": p.stem, "name": p.stem.replace("_", " ").replace("-", " "), "has_pdf": True,
                              "pdf_size": p.stat().st_size, "structured": False})
    return {"ok": True, "notes": items, "doctrine": DOCTRINE.is_file(), "dir": str(NOTES_DIR)}


def pdf_path(nid: str) -> Path | None:
    if not _ID.match(nid or ""):
        return None
    for n in _manifest():
        if n["id"] == nid:
            return _pdf_for(n)
    p = NOTES_DIR / f"{nid}.pdf"
    return p if p.is_file() else None


# ── séries des graphiques ────────────────────────────────────────────────────────────────────────────────
def _hist(ticker: str, asof: str | None):
    import pandas as pd

    d = _load(DATA_DIR / "hist" / f"{ticker}.json")
    if not d or not d.get("dates"):
        return None
    s = pd.Series(d["close"], index=pd.to_datetime(d["dates"]), dtype=float).dropna()
    s = s[~s.index.duplicated()].sort_index()
    return s[s.index <= asof] if asof else s


def _price(n: dict) -> dict | None:
    s = _hist(n["ticker"], n.get("prices_asof"))
    if s is None or s.empty:
        return None
    sma = s.rolling(200).mean()
    return {"dates": [x.strftime("%Y-%m-%d") for x in s.index], "close": [round(float(v), 4) for v in s],
            "sma200": [None if math.isnan(v) else round(float(v), 4) for v in sma]}


def regimes(tickers: list[str], asof: str | None) -> dict | None:
    """Rendement mensuel moyen annualisé (%) selon la variation du 10 ans US sur les trois mois précédents.

    Même règle que `charts.py` des notes : variation en points de base connue au début du mois (décalée d'un
    mois), seuils ±25 pb, à partir du deuxième mois d'historique du premier titre.
    """
    import pandas as pd

    tnx = _hist("^TNX", asof)
    if tnx is None or tnx.empty:
        return None
    tnx = tnx.resample("ME").last()
    d10 = (tnx - tnx.shift(3)) * 100
    cats = ["Baisse > 25 pb", "Stable", "Hausse > 25 pb"]
    reg = pd.cut(d10.shift(1), [-1e9, -25, 25, 1e9], labels=cats)
    first = _hist(tickers[0], asof)
    if first is None or first.empty:
        return None
    start = first.index[0] + pd.DateOffset(months=1)
    out = {"cats": cats, "series": [], "start": None, "end": None}
    for t in tickers:
        h = _hist(t, asof)
        if h is None or h.empty:
            continue
        r = h.resample("ME").last().pct_change()
        df = pd.DataFrame({"r": r, "reg": reg}).dropna()
        df = df[df.index >= start]
        g = df.groupby("reg", observed=False)["r"].agg(["mean", "count"])
        out["series"].append({"ticker": t, "mean": [_fin(round(g.loc[c, "mean"] * 1200, 1)) for c in cats],
                              "count": [int(g.loc[c, "count"]) for c in cats]})
        if out["start"] is None and len(df):
            out["start"], out["end"] = df.index[0].strftime("%Y-%m"), df.index[-1].strftime("%Y-%m")
    t10 = tnx[tnx.index >= "2019-01-01"].dropna()
    out["tnx"] = {"dates": [x.strftime("%Y-%m") for x in t10.index], "values": [round(float(v), 3) for v in t10]}
    return out


def _sims(ticker: str) -> list[dict]:
    keep = ("expected_return_pct", "median_return_pct", "var_95_pct", "cvar_95_pct", "prob_profit_pct",
            "median_sim_dd_pct", "worst_sim_dd_pct", "worst_case_p05", "conservative_p25", "optimistic_p75",
            "best_case_p95", "initial_capital")
    out = []
    for key, label in SIM_MODELS:
        d = _load(DATA_DIR / f"{ticker}_sim_{key}.json")
        if not d:
            continue
        k = d.get("kpis") or {}
        out.append({"key": key, "type": SIM_TYPE[key], "label": label, "model": d.get("model"),
                    "n": d.get("n_simulations"), "params": d.get("ou_params") or {},
                    "kpis": {x: _fin(k.get(x)) for x in keep},
                    "distribution": [{"c": _fin(b.get("bin_center")), "lo": _fin(b.get("bin_start")),
                                      "hi": _fin(b.get("bin_end")), "pct": _fin(b.get("pct"))} for b in d.get("distribution") or []]})
    return out


@cached(600, swr=1800)
@safe
def note(nid: str, refresh: bool = False) -> dict:
    n = next((x for x in _manifest() if x["id"] == nid), None)
    if n is None:
        p = pdf_path(nid)
        if p is None:
            return {"ok": False, "error": f"note {nid} introuvable"}
        return {"ok": True, "note": {"id": nid, "name": nid, "has_pdf": True, "structured": False}}
    t = n["ticker"]
    asof = n.get("prices_asof")
    mc = _load(DATA_DIR / f"{t}_mc.json") or {}
    charts = {
        "price": _price(n),
        "financials": _load(DATA_DIR / f"{t}_financials.json"),
        "regimes": regimes((n.get("regimes") or {}).get("tickers") or [t, "^NDX"], asof),
        "mc": {"days": mc.get("days"), "percentiles": mc.get("percentiles"), "n": mc.get("n_simulations"),
               "capital": mc.get("initial_capital"), "risk": mc.get("risk_metrics")} if mc else None,
        "sims": _sims(t),
        "returns": _load(DATA_DIR / f"{t}_returns-stats.json"),
    }
    pdf = _pdf_for(n)
    return {"ok": True, "note": n | {"has_pdf": pdf is not None, "structured": True}, "charts": charts}


# ── dépôt d'une note ─────────────────────────────────────────────────────────────────────────────────────
def slug(name: str) -> str:
    stem = Path(name or "").stem
    s = re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9_\-]+", "-", stem)).strip("-")
    return s[:60]


def save_pdf(name: str, data: bytes, overwrite: bool = False) -> dict:
    """Dépose une note PDF dans `data/investment/notes/`. Refuse ce qui n'est pas un PDF ou dépasse 30 Mo."""
    nid = slug(name)
    if not nid or not _ID.match(nid):
        return {"ok": False, "error": "nom de fichier invalide"}
    if not data.startswith(b"%PDF-"):
        return {"ok": False, "error": "le fichier n'est pas un PDF"}
    if len(data) > MAX_PDF:
        return {"ok": False, "error": "PDF de plus de 30 Mo"}
    if any(x["id"] == nid for x in _manifest()) and not overwrite:
        return {"ok": False, "error": f"{nid} est une note structurée : la remplacer explicitement"}
    dest = NOTES_DIR / f"{nid}.pdf"
    if dest.exists() and not overwrite:
        return {"ok": False, "error": f"{dest.name} existe déjà"}
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".pdf.part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return {"ok": True, "id": nid, "size": len(data)}
