"""Do models find who responded better than the simple rules? Milestone 6.

    python -m smartmeters.models compare   # on the working households, committed before the next step
    python -m smartmeters.models sealed    # once, on the households nobody has scored
    python -m smartmeters.models charts    # draw docs/figures/m6_*.svg from the result files

The rules are in docs/analysis_plan.md (the milestone 6 entry). Every output holds group totals only.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import QuantileTransformer

from smartmeters.home_profile import WINDOW
from smartmeters.panel import VERSIONS
from smartmeters.responders import (
    FOLDS,
    HOME_DIR,
    SEEDS,
    SPLIT_SEED,
    TOP,
    cuts,
    features,
    folds,
    interval,
    load,
    rank_correlation,
    resampled,
    share_found,
)
from smartmeters.svgplot import bar_chart
from smartmeters.usage_change import PANEL_DIR, RESULTS_DIR, load_days

# Half-hours of the day, first and one past the last. The evening share comes from responders.py.
SHARES = {"night_share": (0, 12), "morning_share": (12, 18), "late_share": (40, 46)}
INPUTS = (
    "size",
    "evening_share",
    "night_share",
    "morning_share",
    "late_share",
    "weekend_ratio",
    "peak",
    "base",
    "december_ratio",
    "day_variation",
    "low_days",
)
RULE_INPUTS = ["evening_share", "size"]
# Simpler kinds first, and within a kind the more restrained setting first: ties go to the earlier one.
SETTINGS = {
    "ridge": [{"alpha": a} for a in (1000, 100, 10, 1)],
    "forest": [{"min_samples_leaf": n} for n in (50, 25, 10)],
    "boosting": [{"max_leaf_nodes": n, "max_iter": k} for n in (3, 8) for k in (50, 150)],
}
TREES = 500
BARS = ("size_rule", "two_rule_line")
CLOSE = 0.01  # a simpler kind this near the best one wins
WORST = 0.05


def habits(profile: pd.DataFrame, days: pd.DataFrame, households: pd.Index) -> pd.DataFrame:
    """The eleven inputs, one row per household. What cannot be computed is left missing.

    `profile` is home_profile.py's table of the 2012 window. `days` holds household days of any dates;
    only those inside the window are used.
    """
    out = features(profile, households)[["size", "evening_share"]]
    part = profile[profile["household_id"].isin(households)]

    def mean_use(rows: pd.DataFrame, *by: str) -> pd.Series:
        sums = rows.groupby(["household_id", *by])[["kwh", "readings"]].sum()
        return sums["kwh"] / sums["readings"]

    def ratio(top: pd.Series, bottom: pd.Series) -> pd.Series:
        bottom = bottom.reindex(households)
        return top.reindex(households) / bottom.where(bottom > 0)

    total = part.groupby("household_id")["kwh"].sum()
    for name, (first, past) in SHARES.items():
        block = part[part["slot"].between(first, past - 1)].groupby("household_id")["kwh"].sum()
        out[name] = ratio(block.reindex(households, fill_value=0.0), total)
    weekend = part["weekend"].astype(bool)
    out["weekend_ratio"] = ratio(mean_use(part[weekend]), mean_use(part[~weekend]))
    average_day = mean_use(part, "slot").unstack("slot")
    out["peak"] = ratio(average_day.max(axis=1), average_day.mean(axis=1))
    out["base"] = ratio(average_day.min(axis=1), average_day.mean(axis=1))
    by_month = mean_use(part, "month").unstack("month")
    out["december_ratio"] = ratio(by_month[12], by_month[10])

    first, last = (pd.Timestamp(d) for d in WINDOW)
    full = days[
        days["household_id"].isin(households) & days["day"].between(first, last) & (days["readings"] == 48)
    ]
    daily = full.groupby("household_id")["kwh"]
    out["day_variation"] = ratio(daily.std(), daily.mean())
    low = full["kwh"] < 0.5 * daily.transform("median")
    out["low_days"] = low.groupby(full["household_id"]).mean().reindex(households)
    return out[list(INPUTS)]


def make(kind: str, setting: dict):
    """An unfitted model. Missing inputs get the training median."""
    if kind == "ridge":
        ranks = QuantileTransformer(n_quantiles=100)
        return make_pipeline(SimpleImputer(strategy="median"), ranks, Ridge(**setting))
    if kind == "forest":
        forest = RandomForestRegressor(n_estimators=TREES, max_features=1 / 3, random_state=0, **setting)
        return make_pipeline(SimpleImputer(strategy="median"), forest)
    if kind == "boosting":
        boosting = HistGradientBoostingRegressor(
            learning_rate=0.05, min_samples_leaf=20, early_stopping=False, random_state=0, **setting
        )
        return make_pipeline(SimpleImputer(strategy="median"), boosting)
    raise ValueError(f"unknown kind of model: {kind}")


def pulled_in(y: np.ndarray) -> np.ndarray:
    """Training cuts with the values beyond the 1st and 99th percentile moved to it."""
    return np.clip(y, *np.percentile(y, [1, 99]))


def best_setting(kind: str, x: np.ndarray, y: np.ndarray, seed: int) -> tuple[int, list[float]]:
    """The place of the best setting, by average rank correlation over inner folds, and all averages."""
    fold = folds(len(y), seed)
    averages = []
    for setting in SETTINGS[kind]:
        scores = []
        for f in range(FOLDS):
            train, held = fold != f, fold == f
            guess = make(kind, setting).fit(x[train], pulled_in(y[train])).predict(x[held])
            # A model that gives everyone the same number ranks nobody.
            scores.append(rank_correlation(guess, y[held]) if np.ptp(guess) > 0 else 0.0)
        averages.append(float(np.mean(scores)))
    return int(np.argmax(averages)), averages


def one_fold(kind: str, x: np.ndarray, y: np.ndarray, seed: int, f: int, shuffle: bool) -> dict:
    """Fit on four folds, setting chosen inside them, and predict the fifth."""
    fold = folds(len(y), seed)
    train, held = fold != f, fold == f
    place, averages = best_setting(kind, x[train], y[train], seed)
    fitted = pulled_in(y[train])
    model = make(kind, SETTINGS[kind][place]).fit(x[train], fitted)
    out = {
        "kind": kind,
        "seed": seed,
        "fold": f,
        "held": held,
        "guess": model.predict(x[held]),
        "training_mean": fitted.mean(),
        "setting": place,
        "inner_scores": averages,
    }
    if shuffle:
        rng = np.random.default_rng(seed)
        out["shuffled"] = {}
        for column in range(x.shape[1]):
            changed = x[held].copy()
            changed[:, column] = rng.permutation(changed[:, column])
            out["shuffled"][column] = model.predict(changed)
    return out


def out_of_fold(x: np.ndarray, y: np.ndarray, kinds: tuple[str, ...], shuffle: bool = False) -> list[dict]:
    """Every kind, seed and fold, spread over the processor cores."""
    jobs = [(k, seed, f) for k in kinds for seed in SEEDS for f in range(FOLDS)]
    return Parallel(n_jobs=-1)(delayed(one_fold)(k, x, y, seed, f, shuffle) for k, seed, f in jobs)


def assemble(parts: list[dict], size: int, column: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(full predictions, predictions less the training average), one row per seed."""
    full = np.empty((len(SEEDS), size))
    centred = np.empty_like(full)
    for p in parts:
        guess = p["guess"] if column is None else p["shuffled"][column]
        row = list(SEEDS).index(p["seed"])
        full[row, p["held"]] = guess
        centred[row, p["held"]] = guess - p["training_mean"]
    return full, centred


def two_rule_line(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The straight line on evening share and size, in the same folds. `x` holds those two only."""
    parts = []
    for seed in SEEDS:
        fold = folds(len(y), seed)
        for f in range(FOLDS):
            train, held = fold != f, fold == f
            fitted = pulled_in(y[train])
            guess = LinearRegression().fit(x[train], fitted).predict(x[held])
            parts.append({"seed": seed, "held": held, "guess": guess, "training_mean": fitted.mean()})
    return assemble(parts, len(y))


def average_rank(scores: np.ndarray, y: np.ndarray) -> float:
    """Rank correlation with the cuts, averaged over the seeds (the columns of `scores`).

    A column that scores every household alike ranks nothing and counts as 0, the value for no use.
    """
    ranks = pd.DataFrame(scores).rank().to_numpy()
    ranks -= ranks.mean(axis=0)
    target = pd.Series(y).rank().to_numpy()
    target -= target.mean()
    spread = np.sqrt((ranks**2).sum(axis=0) * (target**2).sum())
    together = ranks.T @ target
    return float(np.mean(np.divide(together, spread, out=np.zeros_like(together), where=spread > 0)))


def average_top(scores: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean([share_found(column, y, TOP) for column in scores.T]))


def summarise(scores: dict[str, np.ndarray], y: np.ndarray) -> tuple[pd.DataFrame, dict]:
    """Scores with intervals and, for all but the bars, the lead over each bar. Also returns the draws.

    `scores` maps a name to one column per seed. A rule has a single column.
    """
    draws = {name: resampled(average_rank, s, y) for name, s in scores.items()}
    rows = []
    for name, s in scores.items():
        row: dict = {"name": name, "rank": average_rank(s, y)}
        row["rank_low"], row["rank_high"] = interval(draws[name])
        row["top_fifth_share"] = average_top(s, y)
        row["top_fifth_low"], row["top_fifth_high"] = interval(resampled(average_top, s, y))
        for bar in BARS:
            if name not in (*BARS, "evening_rule"):
                row[f"lead_{bar}"] = row["rank"] - average_rank(scores[bar], y)
                row[f"lead_{bar}_low"], row[f"lead_{bar}_high"] = interval(draws[name] - draws[bar])
        rows.append(row)
    return pd.DataFrame(rows).set_index("name"), draws


def rmse(full: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(np.sqrt(np.mean((full - y) ** 2, axis=-1))))


def compare(table: pd.DataFrame, kinds: tuple[str, ...] = tuple(SETTINGS)) -> tuple[pd.DataFrame, list, dict]:
    """All models and bars on one label version. Returns the scores, the fold results and the draws."""
    x, y = table[list(INPUTS)].to_numpy(), table["cut"].to_numpy()
    parts = out_of_fold(x, y, kinds)
    scores = {"evening_rule": table[["evening_share"]].to_numpy(), "size_rule": table[["size"]].to_numpy()}
    line_full, line = two_rule_line(table[RULE_INPUTS].to_numpy(), y)
    scores["two_rule_line"], full = line.T, {"two_rule_line": line_full}
    for kind in kinds:
        full[kind], centred = assemble([p for p in parts if p["kind"] == kind], len(y))
        scores[kind] = centred.T
    result, draws = summarise(scores, y)
    result["rmse"] = pd.Series({name: rmse(f, y) for name, f in full.items()})
    average = np.empty((len(SEEDS), len(y)))
    for row, seed in enumerate(SEEDS):
        fold = folds(len(y), seed)
        for f in range(FOLDS):
            average[row, fold == f] = y[fold != f].mean()
    result["rmse_average_guess"] = rmse(average, y)
    return result, parts, draws


def verdict(leads: list[float], lows: list[float]) -> str:
    """What the sealed households say: the winner's leads over the bars and their lower interval ends."""
    if min(lows) > 0:
        return "confirms a gain"
    return "points the same way" if min(leads) > 0 else "does not confirm a gain"


def check_milestone_5(result: pd.DataFrame, published: pd.DataFrame) -> None:
    """The rules and the average guess must give back milestone 5's numbers, or the data has changed."""
    published = published[published["labels"] == "aligned"].set_index("rule")
    pairs = {
        f"{rule} {ours}": (result.loc[f"{short}_rule", ours], published.loc[rule, ours])
        for rule, short in (("evening_share", "evening"), ("size", "size"))
        for ours in ("rank", "top_fifth_share")
    }
    pairs["average guess"] = (result["rmse_average_guess"].iloc[0], published.loc["size", "rmse_baseline"])
    wrong = {name: pair for name, pair in pairs.items() if not np.isclose(*pair, rtol=0, atol=1e-9)}
    if wrong:
        raise RuntimeError(f"these do not match milestone 5: {wrong}")


def winner_of(ranks: dict[str, float]) -> str:
    """The best kind, or a simpler one that is within CLOSE of it."""
    best = max(ranks.values())
    return next(kind for kind in SETTINGS if kind in ranks and ranks[kind] >= best - CLOSE)


def run_log(parts: list[dict]) -> pd.DataFrame:
    """One row per model, setting, seed and fold: its inner score and whether it was chosen."""
    rows = []
    for p in parts:
        for place, (setting, score) in enumerate(zip(SETTINGS[p["kind"]], p["inner_scores"], strict=True)):
            rows.append(
                {
                    "model": p["kind"],
                    "setting": json.dumps(setting),
                    "seed": p["seed"],
                    "fold": p["fold"],
                    "inner_rank": score,
                    "chosen": place == p["setting"],
                }
            )
    return pd.DataFrame(rows)


def input_losses(table: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Rank correlation lost when one input is shuffled among the held-out households."""
    x, y = table[list(INPUTS)].to_numpy(), table["cut"].to_numpy()
    parts = out_of_fold(x, y, (kind,), shuffle=True)
    whole = assemble(parts, len(y))[1].T
    rows = []
    for column, name in enumerate(INPUTS):
        without = assemble(parts, len(y), column)[1].T
        both = np.hstack([whole, without])
        seeds = len(SEEDS)
        lost = resampled(lambda s, c, n=seeds: average_rank(s[:, :n], c) - average_rank(s[:, n:], c), both, y)
        low, high = interval(lost)
        rows.append(
            {
                "input": name,
                "rank_lost": average_rank(whole, y) - average_rank(without, y),
                "low": low,
                "high": high,
            }
        )
    return pd.DataFrame(rows).sort_values("rank_lost", ascending=False)


def slices(table: pd.DataFrame, parts: list[dict], kind: str) -> pd.DataFrame:
    """The winner by household size, and on the largest errors. Group figures only."""
    y = table["cut"].to_numpy()
    full, centred = assemble([p for p in parts if p["kind"] == kind], len(y))
    guess = full.mean(axis=0)
    error = np.abs(guess - y)
    third = pd.qcut(
        table["size"].rank(method="first"), 3, labels=["smallest", "middle", "largest"]
    ).to_numpy()
    worst = error >= np.sort(error)[-round(WORST * len(y))]
    groups = {f"{name} third": third == name for name in ("smallest", "middle", "largest")}
    groups |= {"largest 5 percent of errors": worst, "all other households": ~worst}
    rows = []
    for name, rows_in in groups.items():
        rows.append(
            {
                "group": name,
                "households": int(rows_in.sum()),
                "rank": average_rank(centred.T[rows_in], y[rows_in]),
                "mean_size": float(table["size"][rows_in].mean()),
                "mean_cut": float(y[rows_in].mean()),
                "mean_predicted_cut": float(guess[rows_in].mean()),
                "share_using_more": float((y[rows_in] < 0).mean()),
                "rmse": rmse(full[:, rows_in], y[rows_in]),
            }
        )
    return pd.DataFrame(rows)


def tables(panel_dir: Path, home_dir: Path) -> tuple[pd.DataFrame, dict[str, pd.Index], pd.DataFrame]:
    """The monthly figures, the households by role, and the inputs of all of them."""
    contrast, work, sealed, std = load(panel_dir, home_dir)
    roles = {"work": work, "sealed": sealed, "std": std}
    profile = pd.read_parquet(home_dir / "profile")
    days = load_days(panel_dir, ["household_id", "day", "readings", "kwh"], WINDOW[0].year, WINDOW[1].year)
    # By role, because features() fills a missing evening share with the median of the rows it is given.
    inputs = pd.concat([habits(profile, days, households) for households in roles.values()])
    return contrast, roles, inputs


def final_model(kind: str, table: pd.DataFrame) -> tuple[Any, dict]:
    """The winner fitted on every row of `table`, with its setting chosen by folds inside it."""
    x, y = table[list(INPUTS)].to_numpy(), table["cut"].to_numpy()
    setting = SETTINGS[kind][best_setting(kind, x, y, seed=0)[0]]
    return make(kind, setting).fit(x, pulled_in(y)), setting


def run_compare(
    panel_dir: Path = PANEL_DIR, home_dir: Path = HOME_DIR, results_dir: Path = RESULTS_DIR
) -> dict:
    contrast, roles, inputs = tables(panel_dir, home_dir)
    contrast = contrast[~contrast["household_id"].isin(roles["sealed"])]
    rows = []
    for version in VERSIONS:
        year = cuts(contrast, version)
        table = inputs.loc[roles["work"]].join(year["cut"], how="inner")
        result, parts, draws = compare(table)
        rows.append(result.reset_index().assign(labels=version, households=len(table)))
        if version != "aligned":
            continue
        check_milestone_5(result, pd.read_csv(results_dir / "m5_rules.csv"))
        kind = winner_of({k: result.loc[k, "rank"] for k in SETTINGS})
        model, setting = final_model(kind, table)
        flat = inputs.loc[roles["std"]].join(year["cut"], how="inner")
        flat_guess = model.predict(flat[list(INPUTS)].to_numpy())[:, None]
        flat_draws = resampled(average_rank, flat_guess, flat["cut"].to_numpy())
        # Different households, so the order of the draws is broken before taking the gap.
        gap = interval(draws[kind] - np.random.default_rng(SPLIT_SEED).permutation(flat_draws))
        best = result.loc[kind]
        summary = {
            "households": {"working": len(table), "sealed": len(roles["sealed"]), "Std": len(flat)},
            "winner": kind,
            "setting": setting,
            "rank": best["rank"],
            "flat_group_rank": average_rank(flat_guess, flat["cut"].to_numpy()),
            "gap_to_flat_group": gap,
            "lead": {b: [best[f"lead_{b}"], best[f"lead_{b}_low"], best[f"lead_{b}_high"]] for b in BARS},
            "does_better": bool(all(best[f"lead_{b}_low"] > 0 for b in BARS) and gap[0] > 0),
        }
        run_log(parts).to_csv(results_dir / "m6_runs.csv", index=False, lineterminator="\n")
        input_losses(table, kind).to_csv(results_dir / "m6_inputs.csv", index=False, lineterminator="\n")
        slices(table, parts, kind).to_csv(results_dir / "m6_slices.csv", index=False, lineterminator="\n")
    pd.concat(rows).to_csv(results_dir / "m6_compare.csv", index=False, lineterminator="\n")
    (results_dir / "m6_winner.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(pd.concat(rows).round(4).to_string(index=False))
    print(json.dumps(summary, indent=2))
    return summary


def run_sealed(
    panel_dir: Path = PANEL_DIR, home_dir: Path = HOME_DIR, results_dir: Path = RESULTS_DIR
) -> dict:
    target = results_dir / "m6_sealed.json"
    if target.exists():
        raise SystemExit(f"{target} exists: the sealed households have been scored and are used only once")
    chosen = json.loads((results_dir / "m6_winner.json").read_text())
    contrast, roles, inputs = tables(panel_dir, home_dir)
    year = cuts(contrast, "aligned")
    work = inputs.loc[roles["work"]].join(year["cut"], how="inner")
    sealed = inputs.loc[roles["sealed"]].join(year["cut"], how="inner")
    model, setting = final_model(chosen["winner"], work)
    if setting != chosen["setting"]:
        raise RuntimeError(f"the setting is {setting}, not the committed {chosen['setting']}")
    line = LinearRegression().fit(work[RULE_INPUTS].to_numpy(), pulled_in(work["cut"].to_numpy()))

    y = sealed["cut"].to_numpy()
    guesses = {
        "two_rule_line": line.predict(sealed[RULE_INPUTS].to_numpy()),
        chosen["winner"]: model.predict(sealed[list(INPUTS)].to_numpy()),
    }
    scores = {
        "evening_rule": sealed[["evening_share"]].to_numpy(),
        "size_rule": sealed[["size"]].to_numpy(),
        **{name: guess[:, None] for name, guess in guesses.items()},
    }
    result, _ = summarise(scores, y)
    result["rmse"] = pd.Series({name: rmse(guess, y) for name, guess in guesses.items()})
    best = result.loc[chosen["winner"]]
    rows = result.reset_index().astype(object)
    summary = {
        "households": len(sealed),
        "winner": chosen["winner"],
        "setting": setting,
        "verdict": verdict([best[f"lead_{b}"] for b in BARS], [best[f"lead_{b}_low"] for b in BARS]),
        "rmse_average_guess": rmse(np.full(len(y), work["cut"].mean()), y),
        "scores": rows.where(rows.notna(), None).to_dict("records"),
    }
    target.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


NAMES = {
    "evening_rule": "Evening rule",
    "size_rule": "Size rule",
    "two_rule_line": "Both rules",
    "ridge": "Ridge",
    "forest": "Forest",
    "boosting": "Boosting",
}


def run_charts(results_dir: Path = RESULTS_DIR, figures_dir: Path = Path("/work/docs/figures")) -> None:
    table = pd.read_csv(results_dir / "m6_compare.csv")
    table = table[table["labels"] == "aligned"].set_index("name")
    svg = bar_chart(
        [NAMES[name] for name in table.index],
        list(table["rank"]),
        "How well each method ranks households it has not seen",
        "753 working households",
        "Rank correlation with the cut",
        intervals=list(zip(table["rank_low"], table["rank_high"], strict=True)),
    )
    (figures_dir / "m6_compare.svg").write_text(svg + "\n", encoding="utf-8")

    sealed = json.loads((results_dir / "m6_sealed.json").read_text())["scores"]
    svg = bar_chart(
        [NAMES[row["name"]] for row in sealed],
        [row["rank"] for row in sealed],
        "The same methods on the sealed households",
        "251 households, scored once",
        "Rank correlation with the cut",
        intervals=[(row["rank_low"], row["rank_high"]) for row in sealed],
    )
    (figures_dir / "m6_sealed.svg").write_text(svg + "\n", encoding="utf-8")


def main(argv: list[str]) -> None:
    steps: dict[str, Callable] = {"compare": run_compare, "sealed": run_sealed, "charts": run_charts}
    if len(argv) != 1 or argv[0] not in steps:
        raise SystemExit(f"usage: python -m smartmeters.models [{'|'.join(steps)}]")
    steps[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
