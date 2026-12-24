import numpy as np
import pandas as pd
import pytest

from smartmeters.did import chi2_sf, fit, joint_test


def made_up(seed=1, effect=0.3, noise=0.5):
    """30 households over 12 dates with rows missing, unequal weights and two terms."""
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame([(h, d) for h in range(30) for d in range(12)], columns=["home", "date"])
    frame = frame[rng.random(len(frame)) > 0.25].reset_index(drop=True)
    treated = frame["home"] < 12
    after = frame["date"] >= 6
    frame["both"] = (treated & after).astype(float)
    frame["other"] = rng.normal(size=len(frame))
    frame["weight"] = rng.integers(1, 49, len(frame))
    home_effect = rng.normal(size=30)[frame["home"]]
    date_effect = rng.normal(size=12)[frame["date"]]
    frame["y"] = home_effect + date_effect + effect * frame["both"] + noise * rng.normal(size=len(frame))
    return frame


def dummy_regression(frame, unit, terms):
    """The same model with every dummy written out, clustered by home."""
    design = np.column_stack(
        [
            frame[terms].to_numpy(float),
            pd.get_dummies(frame[unit]).to_numpy(float),
            pd.get_dummies(frame["date"], drop_first=True).to_numpy(float),
        ]
    )
    root = np.sqrt(frame["weight"].to_numpy(float))
    scaled = design * root[:, None]
    coef = np.linalg.lstsq(scaled, frame["y"] * root, rcond=None)[0]
    residual = (frame["y"] - design @ coef) * root
    bread = np.linalg.pinv(scaled.T @ scaled)
    homes = frame["home"].to_numpy()
    scores = np.array([scaled[homes == h].T @ residual[homes == h] for h in np.unique(homes)])
    count = len(scores)
    cov = bread @ scores.T @ scores @ bread * count / (count - 1)
    k = len(terms)
    return coef[:k], cov[:k, :k]


@pytest.mark.parametrize("unit", ["home", "home_half"])
def test_matches_the_regression_with_every_dummy(unit):
    frame = made_up()
    # A unit finer than the cluster, as in the household by calendar month check.
    frame["home_half"] = frame["home"] * 10 + (frame["date"] % 2)
    terms = ["both", "other"]

    result = fit(frame["y"], frame[terms], frame[unit], frame["date"], frame["weight"], cluster=frame["home"])
    coef, cov = dummy_regression(frame, unit, terms)

    assert result.coef == pytest.approx(coef, rel=1e-7)
    assert result.cov == pytest.approx(cov, rel=1e-6)
    assert (result.households, result.rows) == (30, len(frame))


def test_recovers_a_planted_effect_and_finds_none_when_there_is_none():
    exact = made_up(noise=0.0)
    result = fit(exact["y"], exact[["both"]], exact["home"], exact["date"], exact["weight"])
    assert result.coef[0] == pytest.approx(0.3)

    nothing = made_up(effect=0.0)
    table = fit(nothing["y"], nothing[["both"]], nothing["home"], nothing["date"], nothing["weight"]).table()
    assert table["low"][0] < 0 < table["high"][0]


def test_a_term_that_never_changes_within_a_home_is_refused():
    frame = made_up()
    frame["treated"] = (frame["home"] < 12).astype(float)

    with pytest.raises(ValueError, match="told apart"):
        fit(frame["y"], frame[["treated"]], frame["home"], frame["date"], frame["weight"])


@pytest.mark.parametrize("value, df", [(3.841459, 1), (5.991465, 2), (19.675138, 11), (21.026070, 12)])
def test_chi2_sf_matches_the_five_percent_table(value, df):
    assert chi2_sf(value, df) == pytest.approx(0.05, abs=1e-6)


def test_joint_test_of_one_term_is_its_squared_t_value():
    frame = made_up()
    result = fit(frame["y"], frame[["both", "other"]], frame["home"], frame["date"], frame["weight"])
    row = result.table().iloc[0]

    outcome = joint_test(result, ["both"])

    assert outcome["statistic"] == pytest.approx((row["estimate"] / row["se"]) ** 2)
    assert outcome["df"] == 1
