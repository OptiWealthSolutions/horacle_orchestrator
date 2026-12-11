"""Taux de base conditionné par un déclencheur (un événement daté), avant 2021 puis 2021 et après.

Déclencheurs testés, tous calculables sur les barres du Hub depuis 2011 :
  big_up / big_dn : séance à plus de 2,5 σ (σ = écart type des 60 séances précédentes)
  ext_up / ext_dn : premier jour où la clôture passe à plus de 3 ATR de sa moyenne 50 j
Pour chacun, deux paris : suivre et contrer. Cible = invalidation = 1 W ; horizon 15 séances.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from base_rate_lib import ASSETS, H, bars, features, outcomes, wilson  # noqa: E402

SPLIT = pd.Timestamp("2021-01-01")
rows = []
for sym in ASSETS:
    d = bars(sym)
    if d is None:
        continue
    f = features(d)
    W = f.W.values
    lr = np.log(d.close).diff()
    sd = lr.rolling(60).std().shift(1)
    z1 = (lr / sd).values
    z50 = f.z50.values
    prev = np.roll(z50, 1)
    trig = {
        "big_up": z1 >= 2.5, "big_dn": z1 <= -2.5,
        "ext_up": (z50 >= 3) & (prev < 3), "ext_dn": (z50 <= -3) & (prev > -3),
    }
    oL, _ = outcomes(d, W, 1)
    oS, _ = outcomes(d, W, -1)
    for name, m in trig.items():
        m = np.nan_to_num(m).astype(bool)
        up = name.endswith("up")
        for bet in ("suivre", "contrer"):
            o = oL if (up == (bet == "suivre")) else oS
            for i in np.flatnonzero(m & np.isfinite(o)):
                rows.append((sym, name, bet, d.index[i] >= SPLIT, o[i]))
    base = np.concatenate([oL[np.isfinite(oL)], oS[np.isfinite(oS)]])
    rows.append((sym, "aucun", "-", None, np.nan))

df = pd.DataFrame([r for r in rows if r[1] != "aucun"], columns=["sym", "trig", "bet", "test", "y"])
df["test"] = df["test"].astype(bool)
print("lignes", len(df))
out = []
for (t, b), g in df.groupby(["trig", "bet"]):
    tr, te = g[~g.test], g[g.test]
    out.append({"declencheur": t, "pari": b, "n_avant": len(tr), "win_avant": round(tr.y.mean(), 3),
                "n_apres": len(te), "win_apres": round(te.y.mean(), 3),
                "ic95_apres": [round(x, 3) for x in wilson(int(te.y.sum()), len(te))]})
print(pd.DataFrame(out).to_string(index=False))
print("taux brut (tous jours, 1 W contre 1 W, 15 séances) ≈ 0,355 (prototype précédent)")
