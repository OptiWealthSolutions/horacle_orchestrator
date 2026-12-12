"""Moteur Edge : usure de l'alpha (alpha decay) et fenêtre OOS vierge hebdomadaire.

Deux moteurs, une seule page (Trading › Alpha & OOS), méthode décrite dans `docs/MOTEUR_EDGE.md`.

1. **Alpha decay** — pour chaque jambe des paniers actifs du PropFirm Research Lab (trades en R), chaque panier
   (R quotidien pondéré) et chaque stratégie Thanos (rendements du dernier run enregistré), on mesure si l'avantage
   s'use : espérance ou Sharpe IS contre OOS du laboratoire, douze derniers mois contre l'historique, pente de
   l'espérance dans le temps (t de Student), date de rupture (CUSUM sur l'excès de rendement), série glissante.
   Les fichiers des autres projets sont lus en lecture seule ; les mesures sont calculées ici et signées « moteur
   Edge » : elles ne requalifient pas le statut que le laboratoire donne à une ligne.

2. **OOS vierge** — fenêtre ouverte le lundi 2026-12-07 pour toutes les stratégies. Chaque samedi, la semaine
   écoulée (lundi → vendredi) est rejouée dans le Strategy Tester MT5 du VPS, une jambe à la fois, avec des réglages
   gelés ; les trades sont convertis en R (risque fixe par trade imposé au testeur) et ajoutés au registre
   `data/edge/oos_ledger.jsonl`, en ajout seul. Un changement de réglage après l'ouverture est consigné : les semaines
   suivantes sont marquées « réglage modifié » et ne comptent plus dans la fenêtre vierge.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import math
import subprocess
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .registry import ROOT

log = logging.getLogger("orchestrator.edge")

EDGE_DIR = ROOT / "data" / "edge"
OOS_CONFIG = EDGE_DIR / "oos_config.json"
OOS_LEDGER = EDGE_DIR / "oos_ledger.jsonl"

PROPLAB = Path.home() / "Projets" / "propfirm research hub"
THANOS = Path.home() / "Projets" / "Thanos"
LAB_TRADES = PROPLAB / "research" / "programme" / "kpi" / "trades.parquet"
LAB_CATALOGUE = PROPLAB / "research" / "banc" / "catalogue.parquet"
LAB_BASKETS = PROPLAB / "research" / "banc" / "paniers.json"
LAB_PROGRAMME = PROPLAB / "configs" / "programme.yaml"
LAB_EXPORT = EDGE_DIR / "lab_trades.parquet"
THANOS_LEDGER = THANOS / "runs" / "ledger.jsonl"
THANOS_RUNS = THANOS / "runs" / "backtests"

LAB_IS_END = pd.Timestamp("2025-12-31 23:59:59")  # fenêtres du laboratoire : IS 2022 → 2025, OOS 2026 →
OOS_VIERGE_START = date(2026, 12, 7)               # décision utilisateur 2026-12-04 : même départ pour tous
MIN_TRADES = 30
MIN_DAYS = 120
BREAK_Z = 2.5  # CUSUM : le sommet est choisi après coup, le seuil est donc plus haut que 1,65

STATUS_LABEL = {
    "intact": "Intact",
    "erosion": "Érosion",
    "epuise": "Épuisé",
    "sans_avantage": "Sans avantage IS",
    "insuffisant": "Trop peu de données",
}

_lock = threading.Lock()
_cache: dict[str, tuple[tuple, dict]] = {}


# ── outils statistiques ───────────────────────────────────────────────────────

def _f(x, nd: int = 4):
    """Nombre JSON propre (None pour NaN/inf)."""
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return round(v, nd) if math.isfinite(v) else None


def _p_two_sided(t: float) -> float:
    """p bilatéral sous la loi normale (n assez grand pour nos usages)."""
    return math.erfc(abs(t) / math.sqrt(2.0))


def _ols_slope(y: np.ndarray, x: np.ndarray) -> tuple[float, float, float, float]:
    """Pente, ordonnée, t de la pente et p, régression y = a + b·x par moindres carrés."""
    n = len(y)
    if n < 3:
        return float("nan"), float("nan"), float("nan"), float("nan")
    xm, ym = x.mean(), y.mean()
    sxx = float(((x - xm) ** 2).sum())
    if sxx <= 0:
        return float("nan"), float("nan"), float("nan"), float("nan")
    b = float(((x - xm) * (y - ym)).sum() / sxx)
    a = float(ym - b * xm)
    resid = y - (a + b * x)
    s2 = float((resid ** 2).sum() / (n - 2))
    se = math.sqrt(s2 / sxx) if s2 > 0 else float("nan")
    t = b / se if se and se > 0 else float("nan")
    return b, a, t, (_p_two_sided(t) if math.isfinite(t) else float("nan"))


def _cusum_break(x: np.ndarray, ref: float) -> tuple[int | None, float]:
    """Rupture en cours : chute du cumul de (x − ref) depuis son plus haut historique jusqu'à aujourd'hui.

    Renvoie l'indice de ce plus haut et la chute rapportée à son bruit attendu (σ·√k, k = observations depuis le
    plus haut). Au-delà de 2, la sous-performance récente a peu de chances d'être un tirage malheureux d'une
    stratégie restée à son espérance de référence. Une baisse ancienne, déjà rattrapée, ne compte pas.
    """
    if len(x) < 10:
        return None, 0.0
    c = np.cumsum(x - ref)
    peak = int(np.argmax(c))
    k = len(c) - 1 - peak
    if k < 5:
        return peak, 0.0
    drop = float(c[peak] - c[-1])
    sd = float(np.std(x, ddof=1)) or 1e-9
    return peak, drop / (sd * math.sqrt(k))


def _monitor_break(x: np.ndarray, in_sample: np.ndarray) -> tuple[int | None, float]:
    """CUSUM sur le segment surveillé seulement : après l'IS s'il y en a un (≥ 20 observations), sinon les derniers
    30 % de l'historique ; la référence est la moyenne de ce qui précède. Sur l'IS lui-même, le cumul des écarts à sa
    propre moyenne est un pont qui revient à zéro : il fabriquerait des ruptures. Renvoie l'indice global du sommet."""
    n = len(x)
    if in_sample.any() and (~in_sample).sum() >= 20:
        start = int(np.argmax(~in_sample))
    else:
        start = int(n * 0.7)
    if start < 20 or n - start < 20:
        return None, 0.0
    peak, z = _cusum_break(x[start:], float(np.mean(x[:start])))
    return (start + peak if peak is not None else None), z


def _downsample(points: list, n: int = 60) -> list:
    if len(points) <= n:
        return points
    step = len(points) / n
    return [points[int(i * step)] for i in range(n)] + [points[-1]]


def _shortfall_z(x: np.ndarray, ref_mean: float) -> float | None:
    """z de l'écart entre la moyenne d'un sous-échantillon et l'espérance de référence (IS) : < −1,65 = manque
    significatif à 5 % unilatéral, au-delà de ce que le hasard d'un échantillon de cette taille explique."""
    if len(x) < 10 or not math.isfinite(ref_mean):
        return None
    sd = float(np.std(x, ddof=1))
    return (float(np.mean(x)) - ref_mean) / (sd / math.sqrt(len(x))) if sd > 0 else None


def _status(n: int, ratio: float | None, recent: float | None, ref: float | None, slope_t: float | None,
            break_z: float, min_n: int, oos_z: float | None = None, rec_z: float | None = None) -> tuple[str, list[str]]:
    """Diagnostic d'usure, avec les raisons lisibles qui le fondent.

    Un écart ne compte que s'il est significatif (z ou t < −1,65) : un OOS court et bruité sous l'IS n'est pas, à lui
    seul, une usure. Épuisé = douze derniers mois nuls ou négatifs ET un autre signe significatif.
    """
    why: list[str] = []
    if n < min_n:
        return "insuffisant", [f"{n} observations, il en faut {min_n}"]
    if ref is not None and ref <= 0:
        return "sans_avantage", ["espérance de référence (IS) nulle ou négative : rien à user"]
    sig = -1.65
    exhausted = recent is not None and recent <= 0
    if exhausted:
        why.append("douze derniers mois nuls ou négatifs")
    if ratio is not None and ratio < 0.5 and oos_z is not None and oos_z < sig:
        why.append(f"OOS à {ratio:.0%} de l'IS (z = {oos_z:.1f})")
    elif ratio is not None and ratio <= 0:
        why.append(f"OOS négatif, pas encore significatif (z = {oos_z:.1f})" if oos_z is not None else "OOS négatif")
    if slope_t is not None and math.isfinite(slope_t) and slope_t < sig:
        why.append(f"pente négative (t = {slope_t:.1f})")
    if break_z >= BREAK_Z:
        why.append(f"rupture CUSUM en cours (z = {break_z:.1f})")
    if ref is not None and recent is not None and ref > 0 and 0 < recent < 0.5 * ref and rec_z is not None and rec_z < sig:
        why.append(f"12 mois sous la moitié de l'IS (z = {rec_z:.1f})")
    significant = [w for w in why if "pas encore significatif" not in w and not w.startswith("douze")]
    if exhausted and significant:
        return "epuise", why
    if why:
        return "erosion", why
    return "intact", ["pas d'écart significatif à l'IS : ni OOS en retrait, ni pente, ni rupture en cours"]


# ── alpha decay : trades en R (jambes du laboratoire) ─────────────────────────

def decay_trades(r: np.ndarray, ts: pd.DatetimeIndex, is_end: pd.Timestamp = LAB_IS_END) -> dict:
    """Usure d'une stratégie à partir de ses trades (R par trade, horodatés à la sortie)."""
    order = np.argsort(ts.values)
    r = np.asarray(r, dtype=float)[order]
    ts = ts[order]
    n = len(r)
    is_mask = ts <= is_end
    e_all = float(r.mean()) if n else float("nan")
    e_is = float(r[is_mask].mean()) if is_mask.any() else float("nan")
    e_oos = float(r[~is_mask].mean()) if (~is_mask).any() else float("nan")
    ratio = e_oos / e_is if (math.isfinite(e_is) and e_is > 0 and math.isfinite(e_oos)) else None
    last = ts.max() if n else None
    rec_mask = ts > (last - pd.Timedelta(days=365)) if n else np.array([], bool)
    e_rec = float(r[rec_mask].mean()) if n and rec_mask.sum() >= 10 else None
    b, a, t, p = _ols_slope(r, np.arange(n, dtype=float)) if n >= 3 else (float("nan"),) * 4
    peak, z = _monitor_break(r, np.asarray(is_mask))
    # Fin d'espérance projetée : rang où la droite ajustée passe sous zéro, converti en date au rythme observé.
    end_date = None
    if n >= MIN_TRADES and math.isfinite(b) and b < 0 and math.isfinite(t) and t < -1.65 and a > 0:
        k0 = -a / b
        span_days = max((ts.max() - ts.min()).days, 1)
        per_day = n / span_days
        days_left = (k0 - (n - 1)) / per_day
        end_date = (ts.max() + pd.Timedelta(days=days_left)).date().isoformat()
    w = max(20, n // 12)
    roll = pd.Series(r).rolling(w, min_periods=w).mean()
    spark = [[ts[i].date().isoformat(), _f(v, 3)] for i, v in enumerate(roll) if math.isfinite(v)]
    years = (pd.DataFrame({"y": ts.year, "r": r}).groupby("y")["r"].agg(["count", "mean", "sum"]))
    oos_z = _shortfall_z(r[~is_mask], e_is)
    rec_z = _shortfall_z(r[rec_mask], e_is) if n else None
    status, why = _status(n, ratio, e_rec, e_is if math.isfinite(e_is) else None,
                          t if math.isfinite(t) else None, z, MIN_TRADES, oos_z, rec_z)
    return {
        "n": n,
        "first": ts.min().date().isoformat() if n else None,
        "last": last.date().isoformat() if n else None,
        "e_all": _f(e_all), "e_is": _f(e_is), "e_oos": _f(e_oos), "e_12m": _f(e_rec),
        "n_is": int(is_mask.sum()), "n_oos": int((~is_mask).sum()),
        "ratio_oos_is": _f(ratio, 3),
        "slope_per_100": _f(b * 100 if math.isfinite(b) else None, 4), "slope_t": _f(t, 2), "slope_p": _f(p, 4),
        "break_date": ts[peak].date().isoformat() if peak is not None and z >= BREAK_Z else None,
        "break_z": _f(z, 2),
        "end_date": end_date,
        "window": w,
        "spark": _downsample(spark),
        "years": [{"year": int(y), "n": int(row["count"]), "e": _f(row["mean"]), "sum": _f(row["sum"], 2)}
                  for y, row in years.iterrows()],
        "status": status, "why": why,
        "unit": "R",
    }


# ── alpha decay : série quotidienne (paniers, Thanos) ────────────────────────

def _sharpe(x: np.ndarray, ppy: float = 252.0) -> float:
    if len(x) < 5:
        return float("nan")
    sd = float(np.std(x, ddof=1))
    return float(np.mean(x) / sd * math.sqrt(ppy)) if sd > 0 else float("nan")


def _rolling_sharpe(x: np.ndarray, idx: pd.Index, win: int, ppy: float = 252.0) -> pd.Series:
    """Sharpe glissant sur `win` jours, même formule que `_sharpe` appliquée fenêtre par fenêtre, mais en une
    passe numpy (fenêtres en vue, sans copie) au lieu d'un appel Python par jour (~28 000 appels par onglet)."""
    if len(x) < win or win < 5:
        return pd.Series(dtype=float)
    w = np.lib.stride_tricks.sliding_window_view(x, win)
    sd = np.std(w, axis=1, ddof=1)
    mu = np.mean(w, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        sh = np.where(sd > 0, mu / sd * math.sqrt(ppy), np.nan)
    return pd.Series(sh, index=idx[win - 1:]).dropna()


def decay_daily(s: pd.Series, is_end: pd.Timestamp | None, ppy: float = 252.0) -> dict:
    """Usure d'une série de rendements quotidiens (jours sans position inclus à zéro)."""
    s = s.dropna().sort_index()
    n = len(s)
    x = s.to_numpy(dtype=float)
    idx = s.index
    sh_all = _sharpe(x, ppy)
    if is_end is not None:
        m = idx <= is_end
        sh_is, sh_oos = _sharpe(x[m], ppy), _sharpe(x[~m], ppy)
        n_is, n_oos = int(m.sum()), int((~m).sum())
    else:
        sh_is, sh_oos, n_is, n_oos = sh_all, float("nan"), n, 0
    ratio = sh_oos / sh_is if (math.isfinite(sh_is) and sh_is > 0 and math.isfinite(sh_oos)) else None
    last = idx.max() if n else None
    rec = x[idx > (last - pd.Timedelta(days=365))] if n else np.array([])
    sh_rec = _sharpe(rec, ppy) if len(rec) >= 60 else None
    if sh_rec is not None and not math.isfinite(sh_rec):
        sh_rec = None
    # Série glissante (Sharpe 1 an) pour le dessin ; la tendance se teste sur les rendements quotidiens eux-mêmes,
    # quasi indépendants, régressés sur le temps en années (le Sharpe glissant, chevauchant, gonflerait le t).
    win = 252 if n >= 2 * 252 else max(60, n // 3)
    rv = _rolling_sharpe(x, idx, win, ppy)
    yrs_x = ((idx - idx.min()).days / 365.25).to_numpy(dtype=float) if n else np.array([])
    b, _a, t, _p = _ols_slope(x, yrs_x) if n >= 30 else (float("nan"),) * 4
    ref = float(np.mean(x[idx <= is_end])) if (is_end is not None and (idx <= is_end).any()) else float(np.mean(x))
    peak, z = _monitor_break(x, np.asarray(idx <= is_end) if is_end is not None else np.zeros(n, bool))
    spark = [[d.date().isoformat(), _f(v, 2)] for d, v in rv.items()]
    yrs = pd.DataFrame({"y": idx.year, "x": x}).groupby("y")["x"]
    years = [{"year": int(y), "n": len(g), "sharpe": _f(_sharpe(g.to_numpy(), ppy), 2), "sum": _f(g.sum(), 3)}
             for y, g in yrs]
    oos_z = _shortfall_z(x[~(idx <= is_end)], ref) if is_end is not None else None
    rec_z = _shortfall_z(rec, ref) if len(rec) else None
    status, why = _status(n, ratio, sh_rec, sh_is if math.isfinite(sh_is) else None,
                          t if math.isfinite(t) else None, z, MIN_DAYS, oos_z, rec_z)
    return {
        "n": n,
        "first": idx.min().date().isoformat() if n else None,
        "last": last.date().isoformat() if n else None,
        "sharpe_all": _f(sh_all, 2), "sharpe_is": _f(sh_is, 2), "sharpe_oos": _f(sh_oos, 2), "sharpe_12m": _f(sh_rec, 2),
        "n_is": n_is, "n_oos": n_oos,
        "ratio_oos_is": _f(ratio, 3),
        "slope_per_year": _f(b * ppy if math.isfinite(b) else None, 3), "slope_t": _f(t, 2),
        "break_date": idx[peak].date().isoformat() if peak is not None and z >= BREAK_Z else None,
        "break_z": _f(z, 2),
        "window": win,
        "spark": _downsample(spark),
        "years": years,
        "status": status, "why": why,
        "unit": "Sharpe",
    }


# ── lecture des sources (lecture seule) ──────────────────────────────────────

def _sig(*paths: Path) -> tuple:
    out = []
    for p in paths:
        try:
            st = p.stat()
            out.append((str(p), st.st_mtime, st.st_size))
        except OSError:
            out.append((str(p), 0, 0))
    return tuple(out)


def _active_baskets() -> list[dict]:
    raw = json.loads(LAB_BASKETS.read_text(encoding="utf-8"))
    return [b for b in raw if not b.get("archivé")]


_EXPORT_CODE = (
    "import sys\n"
    "from pfhub.banc import donnees as D\n"
    "t = D.trades()[['sortie', 'R', 'ligne']].copy()\n"
    "t['ligne'] = t['ligne'].astype(str)\n"
    "t.to_parquet(sys.argv[1])\n"
)


def lab_trades() -> tuple[pd.DataFrame, str]:
    """Tous les trades du banc (table KPI + passes d'audit du programme + futures), via le chargeur du laboratoire.

    Le laboratoire assemble trois sources (`pfhub.banc.donnees.trades`) ; on l'appelle dans son propre environnement,
    en lecture seule, et on garde l'export ici (`data/edge/lab_trades.parquet`) tant que ses sources ne bougent pas.
    Repli : la seule table KPI si le chargeur est indisponible.
    """
    sig = json.dumps(_sig(LAB_TRADES, LAB_CATALOGUE, LAB_PROGRAMME, LAB_BASKETS))
    stamp = LAB_EXPORT.with_suffix(".sig")
    if not (LAB_EXPORT.exists() and stamp.exists() and stamp.read_text() == sig):
        py = PROPLAB / ".venv" / "bin" / "python"
        try:
            EDGE_DIR.mkdir(parents=True, exist_ok=True)
            tmp = LAB_EXPORT.with_suffix(".tmp.parquet")
            r = subprocess.run([str(py), "-c", _EXPORT_CODE, str(tmp)], cwd=PROPLAB, capture_output=True,
                               text=True, timeout=180)
            if r.returncode == 0 and tmp.exists():
                tmp.replace(LAB_EXPORT)
                stamp.write_text(sig)
            else:
                log.warning("export des trades du banc : %s", (r.stderr or "")[-400:])
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.warning("export des trades du banc : %s", exc)
    if LAB_EXPORT.exists():
        return pd.read_parquet(LAB_EXPORT), "pfhub.banc.donnees.trades()"
    t = pd.read_parquet(LAB_TRADES, columns=["sortie", "R", "ligne"])
    t["ligne"] = t["ligne"].astype(str)
    return t, "research/programme/kpi/trades.parquet (repli)"


def _lab_overview() -> dict:
    trades, source = lab_trades()
    trades = trades[np.isfinite(trades["R"])]
    cat = pd.read_parquet(LAB_CATALOGUE)
    baskets = _active_baskets()
    legs = sorted({leg for b in baskets for leg in b.get("jambes") or []})
    by_leg = {k: g for k, g in trades.groupby("ligne")}
    leg_rows = []
    daily: dict[str, pd.Series] = {}
    for leg in legs:
        g = by_leg.get(leg)
        meta = cat.loc[leg] if leg in cat.index else None
        row = {
            "id": leg,
            "name": str(meta["nom"]) if meta is not None else leg,
            "asset": str(meta["actif"]) if meta is not None else "",
            "tf": str(meta["UT"]) if meta is not None else "",
            "ea": str(meta["EA"]) if meta is not None and isinstance(meta["EA"], str) else "",
            "lab_status": str(meta["statut"]) if meta is not None else "",
            "lab_decay": _f(meta["4 · alpha decay"]) if meta is not None and "4 · alpha decay" in meta else None,
            "lab_decay_p": _f(meta["4 · decay p"]) if meta is not None and "4 · decay p" in meta else None,
            "baskets": [b["code"] for b in baskets if leg in (b.get("jambes") or [])],
        }
        if g is None or g.empty:
            row["decay"] = {"status": "insuffisant", "why": [f"aucun trade dans {source}"], "n": 0}
        else:
            ts = pd.DatetimeIndex(pd.to_datetime(g["sortie"]))
            row["decay"] = decay_trades(g["R"].to_numpy(), ts)
            daily[leg] = g.assign(d=ts.normalize()).groupby("d")["R"].sum()
        leg_rows.append(row)
    basket_rows = []
    for b in baskets:
        w = b.get("poids") or {}
        parts = [daily[leg] * float(w.get(leg, 1.0)) for leg in b.get("jambes") or [] if leg in daily]
        if not parts:
            continue
        df = pd.concat(parts, axis=1).fillna(0.0)
        s = df.sum(axis=1)
        bdays = pd.bdate_range(s.index.min(), s.index.max())
        s = s.reindex(bdays, fill_value=0.0)
        basket_rows.append({
            "id": b.get("code"), "name": b.get("nom"), "legs": b.get("jambes") or [], "weights": w,
            "decay": decay_daily(s, LAB_IS_END),
        })
    return {"legs": leg_rows, "baskets": basket_rows, "source": source,
            "last_trade": str(pd.to_datetime(trades["sortie"]).max().date()) if len(trades) else None}


def _thanos_overview() -> dict:
    runs: dict[str, dict] = {}
    with THANOS_LEDGER.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("kind") not in ("backtest", "preset_backtest"):
                continue
            if not (THANOS_RUNS / str(r.get("run_id")) / "timeseries.parquet").exists():
                continue
            key = f"{r.get('strategy')}@{r.get('strategy_version')}"
            prev = runs.get(key)
            if prev is None or str(r.get("at")) > str(prev.get("at")):
                runs[key] = r
    rows = []
    for key, r in sorted(runs.items()):
        ts = pd.read_parquet(THANOS_RUNS / r["run_id"] / "timeseries.parquet", columns=["returns"])
        idx = pd.to_datetime(ts.index)
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_convert(None)
        s = pd.Series(ts["returns"].to_numpy(dtype=float), index=idx).groupby(idx.normalize()).sum()
        oos = r.get("oos_start")
        is_end = pd.Timestamp(oos) - pd.Timedelta(seconds=1) if oos else None
        if is_end is not None and is_end.tz is not None:
            is_end = is_end.tz_convert(None)  # l'index est ramené en UTC naïf juste au-dessus
        m = r.get("metrics") or {}
        rows.append({
            "id": key, "strategy": r.get("strategy"), "version": r.get("strategy_version"),
            "symbol": r.get("symbol"), "run_id": r.get("run_id"), "run_at": r.get("at"),
            "oos_start": oos, "ledger_sharpe": _f(m.get("Sharpe"), 2), "ledger_dsr": _f(m.get("DSR"), 3),
            "decay": decay_daily(s, is_end),
        })
    return {"strategies": rows}


def overview(refresh: bool = False) -> dict:
    """Tableau d'usure complet (calcul mis en cache tant que les fichiers sources ne bougent pas)."""
    out: dict = {"ok": True, "generated_at": datetime.now().isoformat(timespec="seconds"),
                 "windows": {"lab_is_end": LAB_IS_END.date().isoformat(), "oos_vierge_start": OOS_VIERGE_START.isoformat()}}
    for name, fn, sig in (
        ("lab", _lab_overview, _sig(LAB_TRADES, LAB_CATALOGUE, LAB_BASKETS, LAB_PROGRAMME)),
        ("thanos", _thanos_overview, _sig(THANOS_LEDGER)),
    ):
        with _lock:
            hit = _cache.get(name)
        if hit and hit[0] == sig and not refresh:
            out[name] = hit[1]
            continue
        try:
            val = fn()
        except Exception as exc:  # un moteur muet vaut mieux qu'une page blanche
            log.exception("edge %s", name)
            val = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        with _lock:
            _cache[name] = (sig, val)
        out[name] = val
    counts: dict[str, int] = {}
    for row in (out.get("lab") or {}).get("legs", []) + (out.get("lab") or {}).get("baskets", []) + \
            (out.get("thanos") or {}).get("strategies", []):
        st = (row.get("decay") or {}).get("status", "insuffisant")
        counts[st] = counts.get(st, 0) + 1
    out["counts"] = counts
    out["status_label"] = STATUS_LABEL
    return out


# ── OOS vierge : configuration, registre, cycle hebdomadaire ─────────────────

# Noms des actifs du laboratoire → symboles du courtier du VPS (modifiables dans data/edge/oos_config.json).
DEFAULT_SYMBOLS = {"US100": "US100.cash", "GER40": "GER40.cash", "GOLD": "XAUUSD", "SP500": "US500.cash",
                   "WTI": "USOIL.cash", "BRENT": "UKOIL.cash", "JP225": "JP225.cash"}


def _default_targets() -> dict:
    """Cibles MT5 par défaut : jambes des paniers actifs dotées d'un EA, réglages du catalogue gelés."""
    cat = pd.read_parquet(LAB_CATALOGUE)
    targets: dict[str, dict] = {}
    for b in _active_baskets():
        for leg in b.get("jambes") or []:
            if leg in targets or leg not in cat.index:
                continue
            m = cat.loc[leg]
            ea = m["EA"] if isinstance(m["EA"], str) and m["EA"] else ""
            try:
                inputs = json.loads(m["réglages"]) if isinstance(m["réglages"], str) and m["réglages"] else {}
            except json.JSONDecodeError:
                inputs = {}
            targets[leg] = {
                "enabled": bool(ea),
                "expert": f"HoraclePF\\{ea}.ex5" if ea else "",
                "asset": str(m["actif"]),
                "symbol": DEFAULT_SYMBOLS.get(str(m["actif"]), str(m["actif"])),
                "timeframe": str(m["UT"]),
                "inputs": inputs,
                "note": "" if ea else "pas d'EA MT5 (ligne futures / Python) : hors moteur MT5",
            }
    return targets


def load_config() -> dict:
    EDGE_DIR.mkdir(parents=True, exist_ok=True)
    if OOS_CONFIG.exists():
        try:
            return json.loads(OOS_CONFIG.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.warning("oos_config.json illisible : configuration par défaut")
    cfg = {
        "start": OOS_VIERGE_START.isoformat(),
        "auto": True,
        "run_weekday": 5,  # samedi : marchés fermés, le VPS ne sert aucun compte en séance
        "run_hour": 6,
        "deposit": 100000,
        "currency": "USD",
        "risk_pct": 1.0,   # imposé au testeur : 1 R = 1 % du dépôt, d'où la conversion profit → R
        "risk_inputs": {"InpRisqueAuto": "false", "InpRisquePct": "1.0"},
        "model": 4,
        "targets": _default_targets(),
    }
    OOS_CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


def save_target(leg: str, patch: dict) -> dict:
    cfg = load_config()
    t = cfg["targets"].get(leg)
    if t is None:
        raise KeyError(leg)
    for k in ("enabled", "expert", "symbol", "timeframe", "inputs"):
        if k in patch:
            t[k] = patch[k]
    OOS_CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return t


def _hash_target(t: dict, cfg: dict) -> str:
    frozen = {k: t.get(k) for k in ("expert", "symbol", "timeframe", "inputs")}
    frozen["risk"] = cfg.get("risk_inputs")
    return hashlib.sha256(json.dumps(frozen, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def ledger() -> list[dict]:
    if not OOS_LEDGER.exists():
        return []
    rows = []
    for line in OOS_LEDGER.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _latest_entries() -> dict[tuple[str, str], dict]:
    """Dernier état connu de chaque (semaine, jambe) : le registre s'écrit en ajout seul, l'état courant est la
    dernière ligne de la clé."""
    out: dict[tuple[str, str], dict] = {}
    for r in ledger():
        out[(r["week"], r["leg"])] = r
    return out


def _append(entry: dict) -> None:
    EDGE_DIR.mkdir(parents=True, exist_ok=True)
    with OOS_LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def week_bounds(monday: date) -> tuple[date, date]:
    return monday, monday + timedelta(days=4)


def due_weeks(now: datetime, cfg: dict) -> list[date]:
    """Semaines closes (lundi → vendredi) depuis l'ouverture, rejouables à partir du samedi run_hour."""
    start = date.fromisoformat(cfg.get("start") or OOS_VIERGE_START.isoformat())
    out = []
    monday = start
    while True:
        run_at = datetime.combine(monday + timedelta(days=int(cfg.get("run_weekday", 5))), datetime.min.time()) \
            + timedelta(hours=int(cfg.get("run_hour", 6)))
        if run_at > now:
            break
        out.append(monday)
        monday += timedelta(days=7)
    return out


def _parse_num(s: str) -> float:
    s = (s or "").replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def trades_from_job(job_dir: Path) -> list[dict]:
    """Deals de sortie d'un rapport MT5 rapatrié (trades.csv du pipeline VPS), profit net en devise du dépôt."""
    f = job_dir / "trades.csv"
    if not f.exists():
        return []
    text = f.read_text(encoding="utf-8", errors="ignore")
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        low = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        direction = low.get("direction") or low.get("entry") or ""
        if direction.lower() not in ("out", "sortie", "in/out", "out by"):
            continue
        net = _parse_num(low.get("profit", "")) + _parse_num(low.get("commission", "")) + \
            _parse_num(low.get("echange", "") or low.get("swap", ""))
        out.append({"time": low.get("heure") or low.get("time") or "", "symbol": low.get("symbole") or low.get("symbol") or "",
                    "net": round(net, 2)})
    return out


def collect() -> list[dict]:
    """Rapatrie les jobs terminés : convertit les trades en R et clôt l'entrée du registre."""
    from . import store
    cfg = load_config()
    one_r = float(cfg.get("deposit", 100000)) * float(cfg.get("risk_pct", 1.0)) / 100.0
    closed = []
    for e in _latest_entries().values():
        if e.get("status") not in ("queued", "running"):
            continue
        job = store.vps_job(e.get("job_uid") or "")
        if not job:
            continue
        st = job.get("status")
        if st in ("queued", "running"):
            continue
        new = dict(e)
        new["at"] = datetime.now().isoformat(timespec="seconds")
        if st in ("completed", "done"):  # « completed » : statut écrit par vps.py
            trades = trades_from_job(Path(job.get("local_dir") or ""))
            rs = [round(t["net"] / one_r, 4) for t in trades] if one_r > 0 else []
            new.update({"status": "done", "trades": len(trades), "pnl": round(sum(t["net"] for t in trades), 2),
                        "R": rs, "R_sum": round(sum(rs), 4)})
        else:
            new.update({"status": "failed", "error": str(job.get("error") or st)[:300]})
        _append(new)
        closed.append(new)
    return closed


def _busy() -> bool:
    return any(e.get("status") in ("queued", "running") for e in _latest_entries().values())


MAX_ATTEMPTS = 2  # un essai et une reprise ; ensuite la mise en file automatique attend une intervention


def blocked_legs(week: str, cfg: dict) -> list[str]:
    """Jambes de la semaine qui ont échoué MAX_ATTEMPTS fois avec la configuration actuelle. Une seule suffit à
    arrêter la semaine : un testeur en panne échouerait sur toutes les jambes, avec une alerte à chaque essai.
    Changer la cible (donc son empreinte) ou lancer la semaine à la main (/api/edge/oos/run) repart."""
    rows = ledger()
    out = []
    for leg, t in cfg["targets"].items():
        h = _hash_target(t, cfg)
        if sum(1 for r in rows if r.get("status") == "failed" and r.get("week") == week
               and r.get("leg") == leg and r.get("hash") == h) >= MAX_ATTEMPTS:
            out.append(leg)
    return out


def queue_week(monday: date, *, dry_run: bool = False, legs: list[str] | None = None, max_jobs: int = 1) -> list[dict]:
    """Met en file la semaine `monday` pour les jambes manquantes ; `max_jobs` à la fois (un seul terminal MT5)."""
    from . import vps
    cfg = load_config()
    have = _latest_entries()
    frm, to = week_bounds(monday)
    week = monday.isoformat()
    base_hash = {r["leg"]: r.get("hash") for r in sorted(ledger(), key=lambda r: r["week"]) if r.get("hash")}
    queued = []
    for leg, t in cfg["targets"].items():
        if legs and leg not in legs:
            continue
        if len(queued) >= max_jobs:
            break
        prev = have.get((week, leg))
        if prev and prev.get("status") in ("queued", "running", "done", "skipped"):
            continue
        h = _hash_target(t, cfg)
        entry = {"week": week, "leg": leg, "from": frm.isoformat(), "to": to.isoformat(), "hash": h,
                 "expert": t.get("expert"), "symbol": t.get("symbol"), "timeframe": t.get("timeframe"),
                 "at": datetime.now().isoformat(timespec="seconds"),
                 "contaminated": bool(base_hash.get(leg) and base_hash[leg] != h)}
        if not t.get("enabled") or not t.get("expert"):
            entry.update({"status": "skipped", "error": t.get("note") or "cible désactivée"})
            _append(entry)
            continue
        params = {
            "expert": t["expert"], "symbol": t["symbol"], "timeframe": t["timeframe"],
            "from_date": frm.isoformat(), "to_date": to.isoformat(), "model": int(cfg.get("model", 4)),
            "deposit": cfg.get("deposit", 100000), "currency": cfg.get("currency", "USD"),
            "inputs": {**(t.get("inputs") or {}), **(cfg.get("risk_inputs") or {})},
            "strategy_id": f"edge:{leg}",
        }
        try:
            job = vps.create_job("mt5_backtest", params, dry_run=dry_run,
                                 title=f"OOS vierge {week} · {leg}", strategy_id=f"edge:{leg}")
            entry.update({"status": "prepared" if dry_run else "queued", "job_uid": job.get("job_uid")})
        except Exception as exc:
            entry.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]})
        if not dry_run:
            _append(entry)
        queued.append(entry)
    return queued


def tick(now: datetime | None = None) -> dict:
    """Passage périodique (5 min) : rapatrie, puis met en file la prochaine jambe d'une semaine due."""
    now = now or datetime.now()
    cfg = load_config()
    closed = collect()
    queued: list[dict] = []
    if cfg.get("auto", True) and not _busy():
        for monday in due_weeks(now, cfg):
            if blocked_legs(monday.isoformat(), cfg):
                continue
            queued = queue_week(monday)
            if queued:
                break
    return {"ok": True, "closed": len(closed), "queued": [q.get("leg") for q in queued]}


def oos_overview() -> dict:
    """Fenêtre OOS vierge : semaines, résultats par jambe et par panier, cumul contre la promesse de l'IS."""
    cfg = load_config()
    now = datetime.now()
    start = date.fromisoformat(cfg["start"])
    latest = _latest_entries()
    weeks = sorted({w for (w, _l) in latest} | {m.isoformat() for m in due_weeks(now, cfg)})
    cat = pd.read_parquet(LAB_CATALOGUE) if LAB_CATALOGUE.exists() else None
    legs = []
    for leg, t in cfg["targets"].items():
        cells = {w: latest.get((w, leg)) for w in weeks}
        rs = [x for w in weeks if (e := cells.get(w)) and e.get("status") == "done" and not e.get("contaminated")
              for x in (e.get("R") or [])]
        n = len(rs)
        mean = float(np.mean(rs)) if n else None
        e_is = _f(cat.loc[leg, "E[R] IS"]) if cat is not None and leg in cat.index else None
        z = None
        if n >= 5 and e_is is not None:
            sd = float(np.std(rs, ddof=1)) or 1.0
            z = (mean - e_is) / (sd / math.sqrt(n))
        legs.append({
            "id": leg, "enabled": bool(t.get("enabled")), "expert": t.get("expert"), "symbol": t.get("symbol"),
            "timeframe": t.get("timeframe"), "note": t.get("note", ""),
            "cells": {w: ({k: c.get(k) for k in ("status", "trades", "R_sum", "pnl", "error", "job_uid", "contaminated")}
                          if c else None) for w, c in cells.items()},
            "n": n, "R_sum": _f(sum(rs), 3) if n else 0.0, "e": _f(mean), "e_is": e_is, "z_vs_is": _f(z, 2),
            "verdict": (None if n < 5 else ("conforme à l'IS" if z is not None and z > -1.65 else "sous la promesse de l'IS")),
        })
    by_leg = {x["id"]: x for x in legs}
    baskets = []
    for b in _active_baskets():
        w = b.get("poids") or {}
        weekly = []
        for wk in weeks:
            tot, have_all = 0.0, True
            for leg in b.get("jambes") or []:
                c = (by_leg.get(leg) or {}).get("cells", {}).get(wk)
                if not c or c.get("status") != "done":
                    have_all = False
                    continue
                tot += float(w.get(leg, 1.0)) * float(c.get("R_sum") or 0.0)
            weekly.append({"week": wk, "R": _f(tot, 3), "complete": have_all})
        baskets.append({"id": b.get("code"), "name": b.get("nom"), "legs": b.get("jambes") or [],
                        "weekly": weekly, "R_sum": _f(sum(x["R"] or 0 for x in weekly), 3)})
    next_run = None
    monday = start
    while True:
        run_at = datetime.combine(monday + timedelta(days=int(cfg.get("run_weekday", 5))), datetime.min.time()) + \
            timedelta(hours=int(cfg.get("run_hour", 6)))
        if run_at > now:
            next_run = {"week": monday.isoformat(), "at": run_at.isoformat(timespec="minutes")}
            break
        monday += timedelta(days=7)
    return {
        "ok": True, "start": cfg["start"], "auto": cfg.get("auto", True), "risk_pct": cfg.get("risk_pct"),
        "deposit": cfg.get("deposit"), "weeks": weeks, "legs": legs, "baskets": baskets, "next_run": next_run,
        "busy": _busy(),
        "thanos_note": "Stratégies Thanos : pas d'EA MT5, hors du moteur hebdomadaire (suivi d'usure seulement).",
    }
