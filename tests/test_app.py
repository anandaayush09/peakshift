from pathlib import Path

import bill
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def made_up(path: Path) -> Path:
    """The middle home saves 0.1p per kWh when nothing moves, and 0.01p more for each 5 percent moved."""
    rows = []
    for labels in ("aligned", "written"):
        for evening in bill.EVENING:
            for move in [*map(str, bill.MOVES), "trial"]:
                middle = 0.1 + (0.05 if move == "trial" else int(move) / 500)
                middle += 0.2 if labels == "written" else 0.0
                rows.append((labels, evening, move, 100, middle - 1, middle, middle + 1, 0.7, 3000, 14.0))
    columns = ["labels", "evening", "move", "households", "rate_p5", "rate_p50", "rate_p95"]
    columns += ["share_paying_less", "median_kwh", "flat_pence"]
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False)
    return path


def test_a_quote_by_hand(tmp_path):
    table = bill.load(made_up(tmp_path / "figures.csv"))

    out = bill.quote(table, 3000, "all", "0")

    assert (out["flat"], out["saving"], out["changing"]) == pytest.approx((420.0, 3.0, 417.0))
    assert (out["saving_low"], out["saving_high"]) == pytest.approx((-27.0, 33.0))
    assert bill.other_labels(table, 3000, "all", "0") == pytest.approx((3.0, 9.0))


def test_almost_every_home_is_not_said_to_be_all_of_them(monkeypatch, tmp_path):
    data = made_up(tmp_path / "figures.csv")
    table = pd.read_csv(data, dtype={"move": str})
    table["share_paying_less"] = 0.974
    table.to_csv(data, index=False)

    at = screen(monkeypatch, data)

    assert any("Nearly all would pay less." in m.value for m in at.markdown)


def screen(monkeypatch, data: Path) -> AppTest:
    monkeypatch.setenv("WHATIF_DATA", str(data))
    return AppTest.from_file(APP, default_timeout=60).run()


def test_the_screen_follows_the_inputs_and_starts_again(monkeypatch, tmp_path):
    at = screen(monkeypatch, made_up(tmp_path / "figures.csv"))
    assert not at.exception
    assert [m.value for m in at.metric] == ["\u00a3420", "\u00a3417"]

    at.number_input(key="kwh").set_value(6000).run()
    assert [m.value for m in at.metric] == ["\u00a3840", "\u00a3834"]

    at.slider(key="move").set_value(100).run()
    assert at.metric[1].value == "\u00a3822"
    assert "\u00a318 less a year" in at.subheader[0].value

    at.checkbox(key="trial").check().run()
    assert at.slider(key="move").disabled
    assert at.metric[1].value == "\u00a3831"

    at.button[0].click().run()
    assert [m.value for m in at.metric] == ["\u00a3420", "\u00a3417"]
    assert not at.checkbox(key="trial").value


def test_a_missing_figures_file_is_explained(monkeypatch, tmp_path):
    at = screen(monkeypatch, tmp_path / "nothing.csv")

    assert not at.exception
    assert "is missing" in at.error[0].value


def test_the_shipped_figures_answer_every_choice(monkeypatch):
    monkeypatch.delenv("WHATIF_DATA", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and not at.error

    table = bill.load(Path(APP).parents[1] / "results" / "m7_whatif.csv")
    for evening in bill.EVENING:
        for move in [*map(str, bill.MOVES), "trial"]:
            out = bill.quote(table, 3000, evening, move)
            assert out["saving_low"] <= out["saving"] <= out["saving_high"]
