"""The arithmetic behind the what-if screen.

It needs pandas only, not Spark or the project package, so a small free host can run the screen.
"""

from pathlib import Path

import pandas as pd

EVENING = {
    "all": "I am not sure",
    "less": "Less than most homes",
    "typical": "About the same as most",
    "more": "More than most homes",
}
MOVES = tuple(range(0, 101, 5))


def load(path: Path) -> pd.DataFrame:
    """The figures written by `python -m smartmeters.whatif`, one row per labels, evening group and move."""
    return pd.read_csv(path, dtype={"move": str}).set_index(["labels", "evening", "move"])


def quote(table: pd.DataFrame, kwh: float, evening: str, move: str, labels: str = "aligned") -> dict:
    """A year in pounds for `kwh`: the flat cost, and the saving for the middle, low and high home."""
    row = table.loc[(labels, evening, move)]
    flat = kwh * row["flat_pence"] / 100
    low, middle, high = (kwh * row[name] / 100 for name in ("rate_p5", "rate_p50", "rate_p95"))
    return {
        "flat": flat,
        "changing": flat - middle,
        "saving": middle,
        "saving_low": low,
        "saving_high": high,
        "share_paying_less": float(row["share_paying_less"]),
        "households": int(row["households"]),
    }


def other_labels(table: pd.DataFrame, kwh: float, evening: str, move: str) -> tuple[float, float]:
    """How far the middle saving moves across the ways of lining up price labels with readings."""
    versions = table.index.get_level_values("labels").unique()
    savings = [quote(table, kwh, evening, move, version)["saving"] for version in versions]
    return min(savings), max(savings)
