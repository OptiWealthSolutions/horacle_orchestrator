"""Scan des déclencheurs de prix et de COT (docs/macroanalysis.md §3), taux de base sur une grille FIXE.

Grille choisie avant de voir les résultats, la même pour tous : cible 0,75 W, invalidation 1 W, 15 séances.
Déclencheurs : séance à 3 σ (2,5 à 3 σ : simple alerte, listée à la fin) ; premier jour à 3 ATR de la moyenne 50 j ; entrée du net long COT sous le 10e ou
au-dessus du 90e centile (156 semaines). Historique COT : API publique de la CFTC (Legacy, futures seuls), utilisable à
partir de la clôture du vendredi. Un cas par horizon ; le taux brut est celui du même actif et du même sens.
Usage, depuis le dossier du Hub : .venv/bin/python <ce fichier> [--json sortie]
"""
import json
import sys

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from base_rate_lib import bars, features, wilson

TGT, STP, H, SIG, ATR = 0.75, 1.0, 15, 3.0, 3.0
ALERT = 2.5
SPLIT = pd.Timestamp("2021-01-01")
ASSETS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD", "EURGBP", "EURJPY", "GBPJPY", "AUDJPY",
          "NZDJPY", "CADJPY", "CHFJPY", "EURCHF", "GBPCHF", "AUDCHF", "EURAUD", "GBPAUD", "EURNZD", "GBPNZD", "EURCAD", "GBPCAD",
          "AUDCAD", "AUDNZD", "NZDCAD", "CADCHF", "XAUUSD", "XAGUSD", "COPPER", "WTIUSD", "BRENT", "NATGAS", "SP500",
          "NAS100", "DOW30", "US2000", "DAX40", "BTC"]
# contrat CFTC, actif, sens du contrat face à l'actif
COT = {"EURUSD": ("099741", 1), "GBPUSD": ("096742", 1), "USDJPY": ("097741", -1), "USDCHF": ("092741", -1), "USDCAD": ("090741", -1),
       "AUDUSD": ("232741", 1), "NZDUSD": ("112741", 1), "XAUUSD": ("088691", 1), "XAGUSD": ("084691", 1), "COPPER": ("085692", 1),
       "WTIUSD": ("067651", 1), "NATGAS": ("023651", 1), "SP500": ("13874A", 1), "NAS100": ("209742", 1)}


def cot(code):
    r = requests.get("https://publicreporting.cftc.gov/resource/6dca-aqww.json", timeout=60, params={
        "$select": "report_date_as_yyyy_mm_dd as d,noncomm_positions_long_all as l,noncomm_positions_short_all as s",
        "$where": f"cftc_contract_market_code='{code}'", "$order": "d", "$limit": 5000})
    r.raise_for_status()
    x = pd.DataFrame(r.json())
    x.index = pd.to_datetime(x.d).dt.normalize()
    lo, sh = x.l.astype(float), x.s.astype(float)
    n = 100 * lo / (lo + sh)
    return n[~n.index.duplicated(keep="last")]


def play(d, W, side, tgt=TGT, stp=STP, h=H):
    """Résultat en R de chaque entrée à la clôture : cible, invalidation (touchée, hypothèse prudente) ou horizon."""
    c, hi, lo = d.close.values, d.high.values, d.low.values
    n = len(c)
    win, r, days, mae = (np.full(n, np.nan) for _ in range(4))
    for i in range(n - h):
        w = W[i]
        if not np.isfinite(w) or w <= 0:
            continue
        up, dn = (hi[i + 1:i + 1 + h] - c[i]) * 1.0, (c[i] - lo[i + 1:i + 1 + h]) * 1.0
        fav, adv = (up, dn) if side > 0 else (dn, up)
        jt = int(np.argmax(fav >= tgt * w)) if (fav >= tgt * w).any() else 99
        js = int(np.argmax(adv >= stp * w)) if (adv >= stp * w).any() else 99
        win[i] = float(jt < js)
        r[i] = tgt / stp if jt < js else -1.0 if js < 99 else side * (c[i + h] - c[i]) / (stp * w)
        days[i] = jt + 1 if jt < js else np.nan
        mae[i] = adv[:min(jt, js, h - 1) + 1].max() / (stp * w)
    return win, r, days, mae


def thin(ids, step=H):
    keep, last = [], -10 ** 9
    for i in ids:
        if i - last >= step:
            keep.append(int(i))
            last = i
    return keep


def stat(d, W, ids, side):
    win, r, days, mae = play(d, W, side)
    ok = np.isfinite(win)
    ids = [i for i in thin(ids) if ok[i]]
    if len(ids) < 2:
        return {"n": len(ids)}
    y = win[ids]
    pre = np.array([d.index[i] < SPLIT for i in ids])
    ci = wilson(int(y.sum()), len(y))
    return {"n": len(y), "win": round(100 * y.mean()), "ic": [round(100 * x) for x in ci], "brut": round(100 * win[ok].mean()),
            "R": round(float(r[ids].mean()), 2), "R_brut": round(float(r[ok].mean()), 2), "pre": [int(pre.sum()), round(100 * y[pre].mean()) if pre.any() else None],
            "post": [int((~pre).sum()), round(100 * y[~pre].mean()) if (~pre).any() else None], "tenue": float(np.nanmedian(days[ids])) if y.any() else None,
            "last5": [int(v) for v in y[-5:]]}


def scan():
    out = []
    for sym in ASSETS:
        d = bars(sym)
        if d is None:
            print("barres absentes", sym, file=sys.stderr)
            continue
        f = features(d)
        W, z50 = f.W.values, f.z50.values
        lr = np.log(d.close).diff()
        z1 = (lr / lr.rolling(60).std().shift(1)).values
        prev = np.roll(z50, 1)
        for i in range(len(d) - 5, len(d)):
            if ALERT <= abs(z1[i]) < SIG:
                print(f"alerte {sym} {d.index[i].date()} {z1[i]:+.2f} σ", file=sys.stderr)
        trig = {"séance +": z1 >= SIG, "séance -": z1 <= -SIG, "extension +": (z50 >= ATR) & (prev < ATR), "extension -": (z50 <= -ATR) & (prev > -ATR)}
        extra = {}
        if sym in COT:
            code, sg = COT[sym]
            try:
                n = cot(code)
            except Exception as e:
                print("COT", sym, type(e).__name__, file=sys.stderr)
                n = None
            if n is not None and len(n) > 200:
                p = n.rolling(156).apply(lambda x: 100 * (x <= x[-1]).mean(), raw=True)
                lo, hi = (p <= 10) & (p.shift() > 10), (p >= 90) & (p.shift() < 90)
                for nm, m in (("COT bas", lo), ("COT haut", hi)):
                    pos = [int(i) for t in p.index[m] if (i := d.index.searchsorted(t + pd.Timedelta(days=3))) < len(d)]
                    v = np.zeros(len(d), bool)
                    v[pos] = True
                    trig[nm] = v
                extra = {"cot_pct": round(float(p.iloc[-1]), 1), "cot_date": str(p.index[-1].date()), "cot_n": len(n)}
        for nm, m in trig.items():
            m = np.nan_to_num(np.asarray(m, float)).astype(bool)
            ids = np.flatnonzero(m)
            age = len(d) - 1 - ids[-1] if len(ids) else 999
            live = age <= 4 or (nm == "COT bas" and extra.get("cot_pct", 50) <= 10) or (nm == "COT haut" and extra.get("cot_pct", 50) >= 90)
            if not live:
                continue
            for side in (1, -1):
                out.append({"sym": sym, "trig": nm, "age": int(age), "side": "long" if side > 0 else "short", "date": str(d.index[ids[-1]].date()),
                            "close": round(float(d.close.iloc[-1]), 5), "last": str(d.index[-1].date()), "z1": round(float(z1[ids[-1]]), 2), "z50": round(float(z50[-1]), 2),
                            "W": round(float(W[-1]), 5), **extra, **stat(d, W, ids, side)})
    return out


if __name__ == "__main__":
    res = sorted(scan(), key=lambda r: -(r.get("R", -9) - r.get("R_brut", 0)))
    for r in res:
        print(r["sym"], r["trig"], f"il y a {r['age']} s.", r["side"], "n", r.get("n"), "réussite", r.get("win"), r.get("ic"), "brut", r.get("brut"), "R", r.get("R"), r.get("R_brut"),
              "avant", r.get("pre"), "après", r.get("post"), "5 derniers", r.get("last5"), "σ", r["z1"], "cot", r.get("cot_pct"))
    if "--json" in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index("--json") + 1], "w"), ensure_ascii=False, indent=1)
