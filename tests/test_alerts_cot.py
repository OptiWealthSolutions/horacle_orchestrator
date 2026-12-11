from orchestrator import alerts


def row(code, net, band, **kw):
    # le Hub publie la part longue (50 = à plat) : net = 2 × part − 100
    share = lambda n: (n + 100) / 2  # noqa: E731
    return {"code": code, "name": code, "date": "2026-12-08", "net_pct": share(net),
            "band": [share(b) for b in band] + [share(net)], **kw}


def test_cot_flip_short_to_long_beyond_threshold():
    rows = [row("A", 6.0, [-12.0, -8.0, -2.0, 3.0]),        # vendeur (−8) → bande → +6 : bascule
            row("B", 6.0, [2.0, 4.0, 7.0, 5.5]),           # déjà acheteur : rien
            row("C", 3.0, [-10.0, -7.0]),                   # +3 reste dans la bande ±5 : rien
            row("D", -9.0, [12.0, 8.0, 1.0]),               # acheteur → vendeur
            row("E", 8.0, [-9.0, 7.0]),                     # déjà au-delà la semaine passée : rien
            row("F", 9.0, [-9.0], stale=True)]              # rapport périmé : rien
    got = {a["data"]["code"]: a for a in alerts.cot_flips(rows, 5, "2026-12-11")}
    assert set(got) == {"A", "D"}
    assert "net vendeur → net acheteur" in got["A"]["title"] and got["A"]["kind"] == "cot"
    assert "net acheteur → net vendeur" in got["D"]["title"]
    assert got["A"]["id"] == "cot:A:2026-12-08:1"


def test_cot_threshold_is_a_setting():
    from orchestrator import settings
    assert settings.SPEC["cot_flip_pct"][2] == ("mod", "alerts", "COT_FLIP_PCT")
