import pandas as pd
import pytest

from smartmeters import bills, whatif
from smartmeters.panel import VERSIONS


def day(household, group, kwh, high, low, readings=17520) -> dict:
    """A whole year in one row, with the same High and Low use under every label version."""
    row = {"household_id": household, "tariff_group": group, "readings": readings, "kwh": kwh}
    for version in VERSIONS:
        row |= {f"high_kwh_{version}": high, f"low_kwh_{version}": low}
    return row


def test_saving_per_kwh_by_hand_and_moving_high_use():
    homes = pd.DataFrame({"high": [0.1], "low": [0.2]})

    # Changing price: 0.1 x 67.20 + 0.2 x 3.99 + 0.7 x 11.76 = 15.75; flat 14.228.
    assert whatif.saving_rate(homes)[0] == pytest.approx(14.228 - 15.75)
    # All High use charged at Normal: 0.2 x 3.99 + 0.8 x 11.76 = 10.206.
    assert whatif.saving_rate(homes, move=1.0)[0] == pytest.approx(14.228 - 10.206)
    # A shift cannot make the High share negative.
    shifted = whatif.saving_rate(homes, high_shift=-0.5, low_shift=0.0)[0]
    assert shifted == pytest.approx(whatif.saving_rate(homes, move=1.0)[0])


def test_the_same_saving_as_the_milestone_4_bills():
    year = pd.DataFrame([day("A", "Std", 3000, 200, 500), day("B", "Std", 5000, 600, 400, 17000)])

    homes = whatif.shares(year, "aligned")
    pounds = whatif.saving_rate(homes) * homes["yearly_kwh"] / 100

    expected = bills.yearly_bills(year, "aligned")["saving"]
    pd.testing.assert_series_equal(pounds, expected, check_names=False)


def test_homes_with_too_few_readings_are_left_out():
    year = pd.DataFrame([day("A", "Std", 3000, 200, 500), day("B", "Std", 100, 1, 1, 1000)])

    assert whatif.shares(year, "aligned").index.tolist() == ["A"]


def test_a_home_that_used_nothing_counts_as_saving_nothing_in_the_check():
    year = pd.DataFrame([day("A", "Std", 3000, 200, 500), day("B", "Std", 0, 0, 0)])
    saving = bills.yearly_bills(year, "aligned")["saving"]
    published = pd.DataFrame(
        [
            {
                "labels": "aligned",
                "sample": "at_least_95_percent_of_2013",
                "group": "Std",
                "households": 2,
                "mean_saving": saving.mean(),
                "median_saving": saving.median(),
            }
        ]
    )

    whatif.check_milestone_4(whatif.shares(year, "aligned"), published, "aligned")


def made_up():
    """Nine flat-price homes whose evening share and High share rise together, and one price-group home."""
    rows = [day(f"S{i}", "Std", 3000, 100 + 50 * i, 500) for i in range(9)]
    year = pd.DataFrame([*rows, day("T0", "ToU", 3000, 100, 500)])
    profile = pd.DataFrame(
        [
            (f"S{i}", 10, False, slot, 10, 1.0 + (i if 34 <= slot < 40 else 0))
            for i in range(9)
            for slot in range(48)
        ],
        columns=["household_id", "month", "weekend", "slot", "readings", "kwh"],
    )
    usage = pd.DataFrame(
        [
            {"outcome": f"{band}_share_points", "run": "headline", "labels": v, "estimate": points}
            for v in VERSIONS
            for band, points in (("high", -0.3), ("low", 0.4))
        ]
    )
    published = []
    for v in VERSIONS:
        saving = bills.yearly_bills(year[year["tariff_group"] == "Std"], v)["saving"]
        published.append(
            {
                "labels": v,
                "sample": "at_least_95_percent_of_2013",
                "group": "Std",
                "households": len(saving),
                "mean_saving": saving.mean(),
                "median_saving": saving.median(),
            }
        )
    return year, profile, usage, pd.DataFrame(published)


def test_the_table_has_every_choice_and_only_flat_price_homes():
    year, profile, usage, published = made_up()

    out = whatif.table(year, profile, usage, published)

    assert len(out) == len(VERSIONS) * 4 * (len(whatif.MOVES) + 1)
    one = out[out["labels"] == "aligned"].set_index(["evening", "move"])
    assert one.loc[("all", "0"), "households"] == 9
    assert [one.loc[(g, "0"), "households"] for g in whatif.EVENING_GROUPS] == [3, 3, 3]
    # More evening use goes with more High use here, so those homes save less.
    assert one.loc[("less", "0"), "rate_p50"] > one.loc[("more", "0"), "rate_p50"]
    # Moving High use never lowers the saving, and the trial change helps a little.
    moved = [one.loc[("all", str(m)), "rate_p50"] for m in whatif.MOVES]
    assert moved == sorted(moved)
    assert one.loc[("all", "trial"), "rate_p50"] > one.loc[("all", "0"), "rate_p50"]


def test_a_figure_that_does_not_match_milestone_4_stops_the_step():
    year, profile, usage, published = made_up()
    published.loc[0, "mean_saving"] += 0.001

    with pytest.raises(RuntimeError, match="do not match milestone 4"):
        whatif.table(year, profile, usage, published)
