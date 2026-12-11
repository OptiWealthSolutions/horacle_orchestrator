"""Prototype du taux de base conditionnel, à partir des barres journalières du Hub (TradingView, 2011+).

Question : depuis un état comparable à aujourd'hui, combien de fois l'actif a-t-il touché la cible avant
l'invalidation dans l'horizon ? Cible et invalidation en unités de volatilité (W = ATR20 x racine de 5, soit une
semaine ordinaire), pour que 2013 et 2026 soient comparables.

État (connu à la clôture du jour, sans regard vers l'avant) :
  z50 : (clôture - moyenne 50 j) / ATR20, en 5 classes
  r20 : rendement 20 j / (vol journalière x racine de 20), en 3 classes
Puis test hors échantillon : la probabilité conditionnelle, apprise sur le passé seul, prédit-elle mieux que la
probabilité inconditionnelle ? (score de Brier, et réussite quand p >= 0,60).
"""
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/Users/leolombardini/Projets/Horacle Hub")
from src.intel import tv  # noqa: E402

ASSETS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD", "EURGBP", "GBPNZD", "XAUUSD",
          "XAGUSD", "WTIUSD", "SP500", "NAS100", "DAX40"]
H = 15            # horizon, séances
TGT, STP = 1.0, 1.0   # en W
MIN_N = 30
Z_BINS = [-np.inf, -2, -0.75, 0.75, 2, np.inf]
R_BINS = [-np.inf, -1, 1, np.inf]
TEST_FROM = pd.Timestamp("2021-01-01")


def bars(sym):
    d = tv.bars(sym, "1d", n=100000)
    if d is None or len(d) < 1500:
        return None
    d = d.copy()
    d.index = (pd.to_datetime(d.index) + pd.Timedelta(hours=6)).normalize()
    d = d[d.index.dayofweek < 5]
    return d[~d.index.duplicated(keep="last")]


def features(d):
    c, h, l = d.close, d.high, d.low
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(20).mean()
    z50 = (c - c.rolling(50).mean()) / atr
    lr = np.log(c).diff()
    r20 = np.log(c / c.shift(20)) / (lr.rolling(60).std() * np.sqrt(20))
    W = atr * np.sqrt(5)
    return pd.DataFrame({"z50": z50, "r20": r20, "W": W, "zb": pd.cut(z50, Z_BINS, labels=False),
                         "rb": pd.cut(r20, R_BINS, labels=False)})


def outcomes(d, W, direction):
    """1 si la cible est touchée avant l'invalidation dans H séances, 0 sinon (invalidation, horizon, ou les deux le
    même jour : compté perdu). NaN pour les H dernières séances."""
    c, h, l = d.close.values, d.high.values, d.low.values
    n = len(c)
    out = np.full(n, np.nan)
    days = np.full(n, np.nan)
    for i in range(n - H):
        w = W[i]
        if not np.isfinite(w) or w <= 0:
            continue
        if direction > 0:
            t, s = c[i] + TGT * w, c[i] - STP * w
            hit_t = h[i + 1:i + 1 + H] >= t
            hit_s = l[i + 1:i + 1 + H] <= s
        else:
            t, s = c[i] - TGT * w, c[i] + STP * w
            hit_t = l[i + 1:i + 1 + H] <= t
            hit_s = h[i + 1:i + 1 + H] >= s
        jt = np.argmax(hit_t) if hit_t.any() else 99
        js = np.argmax(hit_s) if hit_s.any() else 99
        out[i] = 1.0 if jt < js else 0.0
        days[i] = jt + 1 if jt < js else np.nan
    return out, days


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (mid - half, mid + half)


def thin(idx_mask, step=H):
    """Indices non chevauchants (un tirage tous les H jours) pour un intervalle honnête."""
    ids = np.flatnonzero(idx_mask)
    keep, last = [], -10 ** 9
    for i in ids:
        if i - last >= step:
            keep.append(i)
            last = i
    return np.array(keep, dtype=int)


