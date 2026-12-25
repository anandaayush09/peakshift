"""The demo itself runs the whole pipeline (CI runs it). These check that it can say no."""

import numpy as np

from smartmeters import demo


def test_a_found_gap_far_from_the_planted_one_does_not_agree():
    assert demo.gap_row("High", -0.040, -0.043)[3]
    assert not demo.gap_row("High", -0.040, -0.046)[3]
    assert not demo.gap_row("High", -0.040, 0.0)[3]
    assert demo.gap_row("High", 0.0, 0.003)[3]
    assert not demo.gap_row("High", 0.0, -0.006)[3]


def test_only_price_group_homes_respond_and_only_when_asked(monkeypatch):
    monkeypatch.setattr(demo, "HOMES", {"Std": 1, "ToU": 1})
    rng = np.random.default_rng(demo.SEED)
    bands = demo.schedule(rng)

    std, tou = [home[4] for home in demo.household_readings(rng, bands, respond=True)]
    none = [home[4] for home in demo.household_readings(rng, bands, respond=False)]

    assert abs(std["High"]) < 1e-12 and abs(std["Low"]) < 1e-12
    assert tou["High"] < 0 < tou["Low"]
    assert all(abs(effect[band]) < 1e-12 for effect in none for band in ("High", "Low"))
