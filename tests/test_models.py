from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pytest
from joblib import parallel_config
from test_responders import contrast_rows
from threadpoolctl import threadpool_limits

from smartmeters import models, responders


@pytest.fixture
def small(monkeypatch):
    """Fewer seeds, settings, trees, label versions and resamples.

    Threads, so that the workers see the changes too, each with one thread of its own for the sums.
    """
    monkeypatch.setattr(models, "SEEDS", range(2))
    monkeypatch.setattr(models, "VERSIONS", ("aligned", "written"))
    monkeypatch.setattr(models, "TREES", 60)
    monkeypatch.setattr(responders, "RESAMPLES", 200)
    settings = {"ridge": [{"alpha": 100}, {"alpha": 1}], "forest": [{"min_samples_leaf": 10}]}
    settings["boosting"] = [{"max_leaf_nodes": 3, "max_iter": 50}]
    monkeypatch.setattr(models, "SETTINGS", settings)
    with parallel_config(backend="threading"), threadpool_limits(limits=1):
        yield


def profile_of(household: str, kwh: dict) -> pd.DataFrame:
    """October to December, weekdays and weekends, 48 half-hours; `kwh` gives the exceptions to 1 kWh."""
    rows = [
        (household, m, w, s, 10, 10 * kwh.get((m, w, s), kwh.get(s, 1.0)))
        for m in (10, 11, 12)
        for w in (False, True)
        for s in range(48)
    ]
    return pd.DataFrame(rows, columns=["household_id", "month", "weekend", "slot", "readings", "kwh"])


def days_of(household: str, daily: list[float], start: str) -> pd.DataFrame:
    dates = pd.date_range(start, periods=len(daily))
    return pd.DataFrame({"household_id": household, "day": dates, "readings": 48, "kwh": daily})


def test_habits_by_hand_and_no_day_of_2013_reaches_them():
    # 1 kWh in every half-hour, but 3 from 02:00 to 02:30 and none from 21:00 to 21:30.
    profile = profile_of("A", {4: 3.0, 42: 0.0})
    days = days_of("A", [10.0, 10.0, 10.0, 2.0], "2012-10-01")

    out = models.habits(profile, days, pd.Index(["A"])).loc["A"]

    mean = 49 / 48
    assert out["size"] == pytest.approx(mean)
    assert out["night_share"] == pytest.approx(14 / 49)
    assert out["morning_share"] == pytest.approx(6 / 49)
    assert out["evening_share"] == pytest.approx(6 / 49)
    assert out["late_share"] == pytest.approx(5 / 49)
    assert (out["peak"], out["base"]) == (pytest.approx(3 / mean), 0.0)
    assert out["weekend_ratio"] == pytest.approx(1.0)
    assert out["december_ratio"] == pytest.approx(1.0)
    assert out["day_variation"] == pytest.approx(4.0 / 8.0)
    assert out["low_days"] == pytest.approx(0.25)

    later = pd.concat([days, days_of("A", [500.0, 0.0], "2013-01-01")])
    pd.testing.assert_series_equal(models.habits(profile, later, pd.Index(["A"])).loc["A"], out)


def test_a_household_that_used_nothing_gets_missing_ratios_and_a_prediction():
    nothing = profile_of("B", {s: 0.0 for s in range(48)})
    profile = pd.concat([profile_of("A", {}), nothing])
    days = pd.concat([days_of(h, [v] * 5, "2012-10-01") for h, v in (("A", 48.0), ("B", 0.0))])

    out = models.habits(profile, days, pd.Index(["A", "B"]))

    missing = ["night_share", "weekend_ratio", "peak", "december_ratio", "day_variation"]
    assert out.loc["B", missing].isna().all()
    assert not np.isinf(out.to_numpy()).any()
    x = np.vstack([np.random.default_rng(0).uniform(size=(60, len(models.INPUTS))), out.to_numpy()])
    model = models.make("ridge", {"alpha": 1}).fit(x, x[:, 0])
    assert np.isfinite(model.predict(x)).all()


def test_the_seed_average_agrees_with_the_milestone_5_score():
    rng = np.random.default_rng(4)
    scores, y = rng.integers(0, 9, (50, 3)).astype(float), rng.normal(size=50)

    expected = np.mean([responders.rank_correlation(column, y) for column in scores.T])

    assert models.average_rank(scores, y) == pytest.approx(expected)


def test_a_simpler_kind_wins_when_it_is_close():
    assert models.winner_of({"ridge": 0.195, "forest": 0.20, "boosting": 0.18}) == "ridge"
    assert models.winner_of({"ridge": 0.15, "forest": 0.195, "boosting": 0.20}) == "forest"
    assert models.winner_of({"ridge": 0.10, "forest": 0.12, "boosting": 0.20}) == "boosting"


def test_the_sealed_verdict():
    assert models.verdict([0.2, 0.1], [0.05, 0.01]) == "confirms a gain"
    assert models.verdict([0.2, 0.1], [0.05, -0.01]) == "points the same way"
    assert models.verdict([-0.008, 0.009], [-0.11, -0.08]) == "does not confirm a gain"


def random_table(rng, households=400) -> pd.DataFrame:
    return pd.DataFrame(rng.uniform(size=(households, len(models.INPUTS))), columns=list(models.INPUTS))


def test_models_find_a_pattern_that_no_single_rule_can_see(small):
    rng = np.random.default_rng(6)
    table = random_table(rng)
    both = (table["night_share"] > 0.5) == (table["weekend_ratio"] > 0.5)
    table["cut"] = 0.03 * both + rng.normal(0, 0.01, len(table))

    result, _, _ = models.compare(table)

    assert result.loc["forest", "rank"] > 0.3  # a hard pattern: two inputs that only matter together
    assert result.loc["forest", "lead_size_rule_low"] > 0
    assert result.loc["forest", "lead_two_rule_line_low"] > 0
    assert result.loc["ridge", "lead_size_rule_low"] < 0.1  # a straight line cannot see it


def test_noise_gives_no_lead(small):
    rng = np.random.default_rng(7)
    table = random_table(rng).assign(cut=rng.normal(size=400))

    result, _, _ = models.compare(table)

    for kind in ("ridge", "forest", "boosting"):
        assert abs(result.loc[kind, "rank"]) < 0.15
        assert min(result.loc[kind, [f"lead_{b}_low" for b in models.BARS]]) < 0


def made_up(folder, tou=160, std=80) -> pd.DataFrame:
    """Files as the earlier steps leave them. Households with more night use cut more."""
    rng = np.random.default_rng(9)
    ids = [f"T{i:03d}" for i in range(tou)] + [f"S{i:03d}" for i in range(std)]
    groups = {h: "ToU" if h.startswith("T") else "Std" for h in ids}
    night = dict(zip(ids, rng.uniform(0.5, 3, len(ids)), strict=True))
    effects = {h: -0.01 * night[h] if groups[h] == "ToU" else rng.normal(0, 0.003) for h in ids}
    contrast = contrast_rows(effects, groups, noise=0.004)
    contrast.to_csv(folder / "contrast_by_month.csv", index=False)

    profile = []
    for h in ids:
        # Overall level and evening use vary on their own, so neither simple rule gives the night away.
        scale, evening = rng.uniform(0.3, 3), rng.uniform(0.5, 4)
        use = scale * rng.uniform(0.8, 1.2, 48)
        use[:12] *= night[h]
        use[34:40] *= evening
        profile.append(profile_of(h, dict(enumerate(use))))
    (folder / "profile").mkdir()
    pd.concat(profile).to_parquet(folder / "profile" / "part.parquet", index=False)
    window = [days_of(h, list(rng.uniform(20, 60, 92)), "2012-10-01") for h in ids]
    # One row a year with enough readings to pass the 90-day rule; not 48, so never a complete day.
    rule = [
        pd.DataFrame({"household_id": ids, "day": pd.Timestamp(f"{y}-06-01"), "readings": 5000, "kwh": 1.0})
        for y in (2012, 2013)
    ]
    days = pd.concat([*window, *rule], ignore_index=True)
    days["tariff_group"] = days["household_id"].map(groups)
    (folder / "days").mkdir()
    days.assign(day=days["day"].dt.date).to_parquet(folder / "days" / "part.parquet", index=False)
    return contrast


def test_the_sealed_households_are_unused_until_the_end_and_then_used_once(small, tmp_path):
    contrast = made_up(tmp_path)
    contrast_all, roles, inputs = models.tables(tmp_path, tmp_path)
    table = inputs.loc[roles["work"]].join(models.cuts(contrast_all, "aligned")["cut"])
    y = table["cut"].to_numpy()
    average = models.compare(table, ("ridge",))[0]["rmse_average_guess"].iloc[0]
    pd.DataFrame(
        [
            {
                "labels": "aligned",
                "rule": rule,
                "rank": responders.rank_correlation(table[rule].to_numpy(), y),
                "top_fifth_share": responders.share_found(table[rule].to_numpy(), y, responders.TOP),
                "rmse_baseline": average,
            }
            for rule in ("evening_share", "size")
        ]
    ).to_csv(tmp_path / "m5_rules.csv", index=False)

    summary = models.run_compare(tmp_path, tmp_path, tmp_path)

    assert summary["households"] == {"working": 120, "sealed": 40, "Std": 80}
    assert summary["does_better"]
    losses = pd.read_csv(tmp_path / "m6_inputs.csv")
    assert "night_share" in losses["input"].head(3).tolist()
    log = pd.read_csv(tmp_path / "m6_runs.csv")
    assert (log.groupby(["model", "seed", "fold"])["chosen"].sum() == 1).all()

    # Wild values for the sealed households must not move any result.
    names = ["m6_compare.csv", "m6_winner.json", "m6_runs.csv", "m6_inputs.csv", "m6_slices.csv"]
    before = [(tmp_path / n).read_text() for n in names]
    wild = contrast.copy()
    wild.loc[wild["household_id"].isin(roles["sealed"]), "weighted"] *= 100
    wild.to_csv(tmp_path / "contrast_by_month.csv", index=False)
    models.run_compare(tmp_path, tmp_path, tmp_path)
    assert [(tmp_path / n).read_text() for n in names] == before
    contrast.to_csv(tmp_path / "contrast_by_month.csv", index=False)

    final = models.run_sealed(tmp_path, tmp_path, tmp_path)
    assert final["households"] == 40 and final["winner"] == summary["winner"]
    assert final["verdict"] in ("confirms a gain", "points the same way")
    with pytest.raises(SystemExit, match="only once"):
        models.run_sealed(tmp_path, tmp_path, tmp_path)

    models.run_charts(tmp_path, tmp_path)
    ElementTree.parse(tmp_path / "m6_compare.svg")
    ElementTree.parse(tmp_path / "m6_sealed.svg")

    published = pd.read_csv(tmp_path / "m5_rules.csv")
    published.loc[1, "rank"] += 0.001
    published.to_csv(tmp_path / "m5_rules.csv", index=False)
    with pytest.raises(RuntimeError, match="do not match milestone 5"):
        models.run_compare(tmp_path, tmp_path, tmp_path)


def test_a_score_that_is_the_same_for_every_home_counts_as_no_use():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    both = np.column_stack([y, np.ones(4)])

    assert models.average_rank(np.ones((4, 1)), y) == 0.0
    assert models.average_rank(both, y) == pytest.approx(0.5)
