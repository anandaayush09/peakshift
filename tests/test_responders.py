from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pytest

from smartmeters import responders
from smartmeters.panel import VERSIONS


def test_the_sealed_quarter_is_fixed_by_the_identifiers_alone():
    ids = pd.Index([f"H{i:04d}" for i in range(1004)])

    work, sealed = responders.split_homes(ids)

    assert (len(work), len(sealed)) == (753, 251)
    assert not set(work) & set(sealed)
    assert set(work) | set(sealed) == set(ids)
    again = responders.split_homes(ids[::-1])
    assert again[0].equals(work) and again[1].equals(sealed)


def test_every_household_is_in_exactly_one_fold():
    fold = responders.folds(753, seed=0)

    assert sorted(np.bincount(fold).tolist()) == [150, 150, 151, 151, 151]
    assert (fold == responders.folds(753, seed=0)).all()
    assert (fold != responders.folds(753, seed=1)).any()


def test_inputs_by_hand():
    profile = pd.DataFrame(
        {
            "household_id": ["A"] * 3 + ["B"],
            "slot": [34, 40, 10, 10],
            "readings": [1, 1, 2, 4],
            "kwh": [1.0, 1.0, 2.0, 0.0],
        }
    )

    out = responders.features(profile, pd.Index(["A", "B"]))

    assert out.loc["A", "size"] == pytest.approx(1.0)
    assert out.loc["A", "evening_share"] == pytest.approx(0.25)
    assert out.loc["A", "evening_share_to_23"] == pytest.approx(0.5)
    assert out.loc["B", "evening_share"] == pytest.approx(0.25)  # used nothing: the median
    with pytest.raises(ValueError, match="no readings"):
        responders.features(profile, pd.Index(["A", "C"]))


def contrast_rows(effects: dict, groups: dict, noise: float = 0.0) -> pd.DataFrame:
    """Twelve months per household and version: difference = the household's effect plus noise."""
    rng = np.random.default_rng(11)
    frame = pd.DataFrame(
        [(h, groups[h], v, "High", m) for h in effects for v in VERSIONS for m in range(1, 13)],
        columns=["household_id", "tariff_group", "version", "band", "month"],
    )
    difference = frame["household_id"].map(effects) + rng.normal(0, noise, len(frame))
    frame["weight"] = 10
    frame["weighted"] = 10 * difference
    frame["usual_weighted"] = 10 * 0.2
    return frame


def test_cuts_by_hand():
    contrast = contrast_rows({"S1": 0.01, "S2": 0.03, "T1": -0.02}, {"S1": "Std", "S2": "Std", "T1": "ToU"})

    contrast.loc[contrast["household_id"] == "S2", "usual_weighted"] = 0.0

    out = responders.cuts(contrast, "aligned")

    assert np.isnan(out.loc["S2", "percent_cut"])  # no usual use: no share, and no infinity

    assert out.loc["T1", "cut"] == pytest.approx(0.04)  # flat mean 0.02 less -0.02
    assert out.loc["T1", "percent_cut"] == pytest.approx(0.15)  # S1 alone: 0.05 less -0.1
    assert out.loc["S1", "cut"] == pytest.approx(0.01)


def made_up(tmp_path, tou=80, std=80):
    """A panel where price-group households with more evening use in 2012 cut more in 2013."""
    rng = np.random.default_rng(3)
    ids = [f"T{i:03d}" for i in range(tou)] + [f"S{i:03d}" for i in range(std)]
    groups = {h: "ToU" if h.startswith("T") else "Std" for h in ids}
    share = dict(zip(ids, rng.uniform(0.1, 0.4, len(ids)), strict=True))
    effects = {h: -0.1 * share[h] if groups[h] == "ToU" else rng.normal(0, 0.003) for h in ids}
    contrast = contrast_rows(effects, groups, noise=0.004)

    (tmp_path / "days").mkdir()
    pd.DataFrame(
        [(h, groups[h], pd.Timestamp(f"{y}-06-01").date(), 5000) for h in ids for y in (2012, 2013)],
        columns=["household_id", "tariff_group", "day", "readings"],
    ).to_parquet(tmp_path / "days" / "part.parquet", index=False)
    contrast.to_csv(tmp_path / "contrast_by_month.csv", index=False)

    size = dict(zip(ids, rng.uniform(0.1, 0.5, len(ids)), strict=True))
    (tmp_path / "profile").mkdir()
    pd.DataFrame(
        [
            (h, slot, 100, 200 * size[h] * part)
            for h in ids
            for slot, part in ((34, share[h]), (10, 1 - share[h]))
        ],
        columns=["household_id", "slot", "readings", "kwh"],
    ).to_parquet(tmp_path / "profile" / "part.parquet", index=False)

    yearly = contrast[contrast["version"] == "aligned"].groupby(["household_id", "tariff_group"])
    mean = (yearly["weighted"].sum() / yearly["weight"].sum()).groupby("tariff_group").mean()
    pd.DataFrame({"band": ["High"], "labels": ["aligned"], "gap_kwh": [mean["ToU"] - mean["Std"]]}).to_csv(
        tmp_path / "m3_within_2013.csv", index=False
    )
    return contrast


def test_all_three_steps_find_the_planted_rule_and_never_read_the_sealed_households(tmp_path, monkeypatch):
    monkeypatch.setattr(responders, "RESAMPLES", 100)
    contrast = made_up(tmp_path)
    _, sealed = responders.split_homes(pd.Index([f"T{i:03d}" for i in range(80)]))

    spread = responders.run_check(tmp_path, tmp_path, tmp_path)
    responders.run_rules(tmp_path, tmp_path, tmp_path)
    responders.run_charts(tmp_path, tmp_path)

    assert spread["households"] == {"Std": 80, "ToU_used": 60, "ToU_sealed": 20}
    assert spread["by_labels"]["aligned"]["distinguishable"]
    rows = pd.read_csv(tmp_path / "m5_rules.csv")
    rows = rows[rows["labels"] == "aligned"].set_index("rule")
    assert rows.loc["evening_share", "works"] and rows.loc["evening_share", "rank"] > 0.7
    assert rows.loc["evening_share", "top_fifth_share"] > 0.25
    assert rows.loc["evening_share", "rmse"] < rows.loc["evening_share", "rmse_baseline"]
    assert not rows.loc["size", "works"]
    assert rows.loc["evening_share", "households_tou"] == 60
    curve = pd.read_csv(tmp_path / "m5_picked.csv")
    assert curve["evening_share"].iloc[[0, -1]].tolist() == pytest.approx([0.0, 1.0])
    ElementTree.parse(tmp_path / "m5_by_fifth.svg")
    ElementTree.parse(tmp_path / "m5_picked.svg")

    # Wild values for the sealed households must not move a single result.
    before = (tmp_path / "m5_rules.csv").read_text()
    contrast.loc[contrast["household_id"].isin(sealed), "weighted"] *= 100
    contrast.to_csv(tmp_path / "contrast_by_month.csv", index=False)
    responders.run_rules(tmp_path, tmp_path, tmp_path)
    assert (tmp_path / "m5_rules.csv").read_text() == before


def test_a_rule_that_knows_nothing_is_not_said_to_work(monkeypatch):
    monkeypatch.setattr(responders, "RESAMPLES", 200)
    rng = np.random.default_rng(8)
    table = pd.DataFrame(
        {"size": rng.uniform(size=300), "cut": rng.normal(size=300), "percent_cut": rng.normal(size=300)}
    )

    row = responders.score_rule(table, table.sample(frac=1, random_state=1), "size")

    assert abs(row["rank"]) < 0.15
    assert not row["works"]
    assert row["rmse"] == pytest.approx(row["rmse_baseline"], rel=0.02)
