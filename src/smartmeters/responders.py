"""Who responded, and can a simple rule say? Milestone 5, from the tables home_profile.py builds.

    python -m smartmeters.responders check    # can households be told apart? run and committed first
    python -m smartmeters.responders rules    # score the two simple rules
    python -m smartmeters.responders charts   # draw docs/figures/m5_*.svg from the result files

The rules are in docs/analysis_plan.md (Responders and the milestone 5 entry). The sealed test
households are dropped as soon as the tables are read. Every output holds group totals only.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from smartmeters.did import Z_95
from smartmeters.panel import VERSIONS
from smartmeters.svgplot import line_chart
from smartmeters.usage_change import (
    GROUPS,
    PANEL_DIR,
    RESULTS_DIR,
    eligible,
    load_days,
    readings_by_year,
)

HOME_DIR = Path("/scratch/home")
TEST_SHARE = 0.25  # 251 of the 1,004 ToU households
SPLIT_SEED = 2026
FOLDS = 5
SEEDS = range(5)
RESAMPLES = 2000
TOP = 0.2
# Half-hour of the day, first and one past the last: 17:00 to 20:00, and 17:00 to 23:00 as a rerun.
EVENINGS = {"evening_share": (34, 40), "evening_share_to_23": (34, 46)}
RULES = ("evening_share", "size", "evening_share_to_23")
RERUNS = ("evening_share_to_23",)
ODD_MONTHS = (1, 3, 5, 7, 9, 11)
EVEN_MONTHS = (2, 4, 6, 8, 10, 12)


def split_homes(households: pd.Index) -> tuple[pd.Index, pd.Index]:
    """(households to work with, sealed test households). Depends only on the identifiers."""
    ids = np.array(sorted(households))
    order = np.random.default_rng(SPLIT_SEED).permutation(len(ids))
    sealed = round(TEST_SHARE * len(ids))
    return pd.Index(sorted(ids[order[sealed:]])), pd.Index(sorted(ids[order[:sealed]]))


def folds(households: int, seed: int) -> np.ndarray:
    """A fold number for each of the households, taken in sorted order. Milestone 6 uses the same."""
    order = np.random.default_rng(seed).permutation(households)
    out = np.empty(households, dtype=int)
    out[order] = np.arange(households) % FOLDS
    return out


def cuts(contrast: pd.DataFrame, version: str, months: tuple[int, ...] = tuple(range(1, 13))) -> pd.DataFrame:
    """One row per household: the High less Normal difference, the cut and the percent cut.

    The cut is the flat group's average difference less the household's own, so more is less use.
    """
    part = contrast[
        (contrast["version"] == version) & (contrast["band"] == "High") & contrast["month"].isin(months)
    ]
    totals = (
        part.groupby(["household_id", "tariff_group"])[["weighted", "usual_weighted", "weight"]]
        .sum()
        .reset_index("tariff_group")
    )
    difference = totals["weighted"] / totals["weight"]
    usual = totals["usual_weighted"] / totals["weight"]
    share = difference / usual.where(usual > 0)
    std = totals["tariff_group"] == "Std"
    return pd.DataFrame(
        {
            "tariff_group": totals["tariff_group"],
            "difference": difference,
            "cut": difference[std].mean() - difference,
            "percent_cut": share[std].mean() - share,
        }
    )


def features(profile: pd.DataFrame, households: pd.Index) -> pd.DataFrame:
    """The inputs of the rules, one row per household, from the 2012 window.

    A household that used nothing gets the median evening share. Raises if one has no readings.
    """
    part = profile[profile["household_id"].isin(households)]
    total = part.groupby("household_id")[["kwh", "readings"]].sum().reindex(households)
    if total["readings"].isna().any():
        raise ValueError("a household has no readings in the input window")
    out = pd.DataFrame({"size": total["kwh"] / total["readings"]})
    for name, (first, past) in EVENINGS.items():
        evening = part[part["slot"].between(first, past - 1)].groupby("household_id")["kwh"].sum()
        share = evening.reindex(households, fill_value=0.0) / total["kwh"].where(total["kwh"] > 0)
        out[name] = share.fillna(share.median())
    return out


def rank_correlation(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman's: the correlation of the ranks. Pairs with a missing value are left out."""
    pairs = pd.DataFrame({"a": a, "b": b}).dropna().rank()
    return float(np.corrcoef(pairs["a"], pairs["b"])[0, 1])


def share_found(score: np.ndarray, cut: np.ndarray, fraction: float) -> float:
    """Share of the total cut held by the households that the score puts first."""
    first = np.argsort(-score, kind="stable")[: round(fraction * len(cut))]
    return float(cut[first].sum() / cut.sum())


def resampled(statistic, *columns: np.ndarray) -> np.ndarray:
    """The statistic on RESAMPLES draws of households with repeats. The draws are the same every run."""
    rng = np.random.default_rng(SPLIT_SEED)
    size = len(columns[0])
    return np.array(
        [statistic(*(c[rows] for c in columns)) for rows in rng.integers(0, size, (RESAMPLES, size))]
    )


def interval(draws: np.ndarray) -> tuple[float, float]:
    low, high = np.percentile(draws, [2.5, 97.5])
    return float(low), float(high)


def _spread(values: pd.Series) -> dict:
    values = values.dropna()
    low, high = np.percentile(values, [25, 75])
    return {
        "households": int(len(values)),
        "sd": float(values.std()),
        "interquartile_range": float(high - low),
    }


def _beyond(tou: np.ndarray, std: np.ndarray) -> dict:
    """Share of ToU households above the 95th percentile of the flat group, with its interval."""
    tou, std = tou[~np.isnan(tou)], std[~np.isnan(std)]
    rng = np.random.default_rng(SPLIT_SEED)
    draws = [
        np.mean(rng.choice(tou, len(tou)) > np.percentile(rng.choice(std, len(std)), 95))
        for _ in range(RESAMPLES)
    ]
    low, high = interval(np.array(draws))
    return {"share": float(np.mean(tou > np.percentile(std, 95))), "low": low, "high": high}


def can_tell_apart(contrast: pd.DataFrame) -> dict:
    """The check before any rule: spread, odd against even months, and who is beyond the flat group."""
    by_labels = {}
    for version in VERSIONS:
        year = cuts(contrast, version)
        halves = cuts(contrast, version, ODD_MONTHS)[["tariff_group", "cut"]].join(
            cuts(contrast, version, EVEN_MONTHS)["cut"], rsuffix="_even", how="inner"
        )
        out: dict = {}
        for group in GROUPS:
            part = year[year["tariff_group"] == group]
            pair = halves[halves["tariff_group"] == group]
            odd, even = pair["cut"].to_numpy(), pair["cut_even"].to_numpy()
            r = rank_correlation(odd, even)
            low, high = interval(resampled(rank_correlation, odd, even))
            out[group] = {
                "cut_kwh": _spread(part["cut"]),
                "percent_cut": _spread(part["percent_cut"]),
                "mean_cut_kwh": float(part["cut"].mean()),
                "odd_even_rank_correlation": {"value": r, "low": low, "high": high},
                # Spearman-Brown: how well a perfect rule could rank a full year this noisy. Approximate.
                "highest_reachable_correlation": float(np.sqrt(2 * r / (1 + r))) if r > 0 else 0.0,
            }
        tou, std = year[year["tariff_group"] == "ToU"], year[year["tariff_group"] == "Std"]
        out["beyond_flat_95th"] = _beyond(tou["cut"].to_numpy(), std["cut"].to_numpy())
        out["beyond_flat_95th_percent_cut"] = _beyond(
            tou["percent_cut"].to_numpy(), std["percent_cut"].to_numpy()
        )
        out["distinguishable"] = bool(out["beyond_flat_95th"]["low"] > 0.05)
        by_labels[version] = out
    return by_labels


def errors(x: np.ndarray, y: np.ndarray) -> dict:
    """A straight line on x against the training average, out of fold, for each seed."""
    runs: dict[str, list] = {"rmse": [], "rmse_baseline": [], "mae": [], "mae_baseline": []}
    for seed in SEEDS:
        fold = folds(len(y), seed)
        line, average = np.empty(len(y)), np.empty(len(y))
        for f in range(FOLDS):
            train, held = fold != f, fold == f
            slope, start = np.polyfit(x[train], y[train], 1)
            line[held] = start + slope * x[held]
            average[held] = y[train].mean()
        for name, guess in (("", line), ("_baseline", average)):
            runs[f"rmse{name}"].append(np.sqrt(np.mean((y - guess) ** 2)))
            runs[f"mae{name}"].append(np.mean(np.abs(y - guess)))
    out = {name: float(np.mean(values)) for name, values in runs.items()}
    gain = 1 - np.array(runs["rmse"]) / np.array(runs["rmse_baseline"])
    return out | {"rmse_gain_lowest_seed": float(gain.min()), "rmse_gain_highest_seed": float(gain.max())}


def score_rule(tou: pd.DataFrame, std: pd.DataFrame, rule: str) -> dict:
    """Scores of one rule. `tou` and `std` hold the inputs and the cuts, one row per household."""
    row, draws = {}, {}
    for name, part in (("", tou), ("flat_", std)):
        x, y = part[rule].to_numpy(), part["cut"].to_numpy()
        draws[name] = resampled(rank_correlation, x, y)
        row[f"{name}rank"] = rank_correlation(x, y)
        row[f"{name}rank_low"], row[f"{name}rank_high"] = interval(draws[name])
    # The two groups are different households, so their draws are independent of each other.
    shuffled = np.random.default_rng(SPLIT_SEED).permutation(draws["flat_"])
    row["gap"] = row["rank"] - row["flat_rank"]
    row["gap_low"], row["gap_high"] = interval(draws[""] - shuffled)

    x, y, percent = (tou[c].to_numpy() for c in (rule, "cut", "percent_cut"))
    row["percent_rank"] = rank_correlation(x, percent)
    row["percent_rank_low"], row["percent_rank_high"] = interval(resampled(rank_correlation, x, percent))
    row["top_fifth_share"] = share_found(x, y, TOP)
    row["top_fifth_low"], row["top_fifth_high"] = interval(
        resampled(lambda s, c: share_found(s, c, TOP), x, y)
    )
    row |= errors(x, y)
    row["works"] = bool(row["rank_low"] > 0 and row["gap_low"] > 0)
    return row | {"households_tou": int(len(tou)), "households_std": int(len(std))}


def fifths(table: pd.DataFrame, rule: str) -> list[dict]:
    """Mean input and cut in each fifth of households, ordered by the rule."""
    fifth = pd.qcut(table[rule].rank(method="first"), 5, labels=False) + 1
    rows = []
    for number, part in table.groupby(fifth):
        half = Z_95 * part["cut"].std() / np.sqrt(len(part))
        rows.append(
            {
                "fifth": int(number),
                "households": int(len(part)),
                "mean_input": float(part[rule].mean()),
                "mean_cut_kwh": float(part["cut"].mean()),
                "low": float(part["cut"].mean() - half),
                "high": float(part["cut"].mean() + half),
                "median_percent_cut": float(part["percent_cut"].median()),
            }
        )
    return rows


def picked(tou: pd.DataFrame, odd: pd.Series, even: pd.Series) -> pd.DataFrame:
    """Share of the total cut found against the share of households picked.

    `own_other_months` ranks each household by its own cut in half of the months and counts the cut
    in the other half, both ways round. It is what watching the household respond would give.
    """
    pair = pd.concat([odd.rename("odd"), even.rename("even")], axis=1).reindex(tou.index).dropna()
    rows = []
    for fraction in np.linspace(0, 1, 21):
        row = {"households_picked": float(fraction)}
        for rule in RULES:
            row[rule] = share_found(tou[rule].to_numpy(), tou["cut"].to_numpy(), fraction)
        ways = [("odd", "even"), ("even", "odd")]
        row["own_other_months"] = float(
            np.mean([share_found(pair[a].to_numpy(), pair[b].to_numpy(), fraction) for a, b in ways])
        )
        rows.append(row | {"random": float(fraction)})
    return pd.DataFrame(rows)


def load(panel_dir: Path, home_dir: Path) -> tuple[pd.DataFrame, pd.Index, pd.Index, pd.Index]:
    """Monthly figures of the sample, and the households: ToU to work with, sealed ToU, and Std."""
    keys = ["household_id", "tariff_group", "day", "readings"]
    counts = readings_by_year(load_days(panel_dir, keys, 2012, 2013))
    sample = eligible(counts)
    groups = counts.loc[sample, "tariff_group"]
    contrast = pd.read_csv(home_dir / "contrast_by_month.csv")
    work, sealed = split_homes(groups.index[groups == "ToU"])
    return contrast[contrast["household_id"].isin(sample)], work, sealed, groups.index[groups == "Std"]


def run_check(
    panel_dir: Path = PANEL_DIR, home_dir: Path = HOME_DIR, results_dir: Path = RESULTS_DIR
) -> dict:
    contrast, work, sealed, std = load(panel_dir, home_dir)
    # All ToU households together must give back the figure milestone 3 published.
    every = cuts(contrast, "aligned")
    mean_cut = float(every.loc[every["tariff_group"] == "ToU", "cut"].mean())
    published = pd.read_csv(results_dir / "m3_within_2013.csv")
    published = published[(published["band"] == "High") & (published["labels"] == "aligned")]["gap_kwh"].iloc[
        0
    ]
    if not np.isclose(mean_cut, -published, rtol=0, atol=1e-9):
        raise RuntimeError(f"mean cut {mean_cut} does not match milestone 3 ({-published})")

    summary = {
        "households": {"Std": len(std), "ToU_used": len(work), "ToU_sealed": len(sealed)},
        "mean_cut_all_tou_kwh": mean_cut,
        "by_labels": can_tell_apart(contrast[~contrast["household_id"].isin(sealed)]),
    }
    (results_dir / "m5_spread.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


def run_rules(
    panel_dir: Path = PANEL_DIR, home_dir: Path = HOME_DIR, results_dir: Path = RESULTS_DIR
) -> dict:
    spread = json.loads((results_dir / "m5_spread.json").read_text())
    if not spread["by_labels"]["aligned"]["distinguishable"]:
        raise SystemExit("households cannot be told apart, so no rule is scored (see the analysis plan)")
    contrast, work, sealed, std = load(panel_dir, home_dir)
    contrast = contrast[~contrast["household_id"].isin(sealed)]
    profile = pd.read_parquet(home_dir / "profile")
    inputs = {"ToU": features(profile, work), "Std": features(profile, std)}

    scores, by_fifth = [], []
    for version in VERSIONS:
        year = cuts(contrast, version)
        tables = {g: inputs[g].join(year[["cut", "percent_cut"]], how="inner") for g in GROUPS}
        for rule in RULES:
            row = score_rule(tables["ToU"], tables["Std"], rule)
            scores.append({"labels": version, "rule": rule, "rerun": rule in RERUNS, **row})
            if version == "aligned":
                by_fifth += [{"rule": rule, "group": g, **r} for g in GROUPS for r in fifths(tables[g], rule)]
        if version == "aligned":
            odd, even = (cuts(contrast, version, m)["cut"] for m in (ODD_MONTHS, EVEN_MONTHS))
            curve = picked(tables["ToU"], odd, even)

    for name, table in (
        ("rules", pd.DataFrame(scores)),
        ("by_fifth", pd.DataFrame(by_fifth)),
        ("picked", curve),
    ):
        table.to_csv(results_dir / f"m5_{name}.csv", index=False, lineterminator="\n")
    print(pd.DataFrame(scores).round(4).T.to_string())
    print(curve.round(3).to_string(index=False))
    return {"scores": scores}


def run_charts(results_dir: Path = RESULTS_DIR, figures_dir: Path = Path("/work/docs/figures")) -> None:
    rows = pd.read_csv(results_dir / "m5_by_fifth.csv")
    rows = rows[rows["rule"] == "evening_share"]
    names = {"ToU": "Price group", "Std": "Flat group"}
    series, bands = {}, {}
    for group, name in names.items():
        part = rows[rows["group"] == group].sort_values("fifth")
        series[name] = list(part["mean_cut_kwh"])
        bands[name] = (list(part["low"]), list(part["high"]))
    svg = line_chart(
        ["least", "2nd", "3rd", "4th", "most"],
        series,
        "Cut in High half-hours, by evening share in late 2012",
        "Fifth of households by share of use from 17:00 to 20:00",
        "kWh per half-hour below usual",
        bands=bands,
    )
    (figures_dir / "m5_by_fifth.svg").write_text(svg + "\n", encoding="utf-8")

    curve = pd.read_csv(results_dir / "m5_picked.csv")
    lines = {
        "evening_share": "Evening share",
        "size": "Size",
        "own_other_months": "Own other months",
        "random": "Random",
    }
    svg = line_chart(
        [f"{100 * v:.0f}" for v in curve["households_picked"]],
        {name: list(100 * curve[column]) for column, name in lines.items()},
        "How much of the total cut a ranking finds",
        "Percent of price-group households picked",
        "Percent of the total cut",
    )
    (figures_dir / "m5_picked.svg").write_text(svg + "\n", encoding="utf-8")


def main(argv: list[str]) -> None:
    steps: dict[str, Callable] = {"check": run_check, "rules": run_rules, "charts": run_charts}
    if len(argv) != 1 or argv[0] not in steps:
        raise SystemExit(f"usage: python -m smartmeters.responders [{'|'.join(steps)}]")
    steps[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
