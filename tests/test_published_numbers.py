"""The numbers in the README and the documents under docs/, built again from the files in results/.

A number that is retyped, or a result that is rerun without its document, fails here. Each entry is a piece
of a sentence with its figures filled in from the result files.
"""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(name: str) -> list[dict]:
    with (ROOT / "results" / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def data(name: str) -> dict:
    return json.loads((ROOT / "results" / name).read_text(encoding="utf-8"))


def pick(file: str, **where) -> dict:
    (row,) = [r for r in rows(file) if all(r[key] == value for key, value in where.items())]
    return row


def check(claims: list[str], document: str = "README.md") -> None:
    text = (ROOT / document).read_text(encoding="utf-8")
    missing = [claim for claim in claims if claim not in text]
    assert not missing, f"{document} does not say: {missing}"


def test_the_data_and_the_first_comparison():
    ingest, audit = data("m1_ingest_summary.json"), data("m2_audit_summary.json")
    table = [
        f"| {r['tariff_group']} | {r['band']} | {r['price_pence_per_kwh']} | {int(r['readings']):,} | "
        f"{float(r['mean_kwh_per_half_hour']):.6f} |".replace("| 67.2 |", "| 67.20 |")
        for r in rows("m1_naive_comparison.csv")
    ]
    check(
        [
            *table,
            f"from {audit['households']:,} households",
            f"of which {audit['households_by_group']['ToU']:,} had the changing price",
            f"{audit['null_kwh_rows']:,} rows are not readings",
            f"{audit['zero_rows']:,} readings ({100 * audit['zero_rows'] / audit['rows']:.2f} percent)",
            f"The largest is {audit['kwh_max_by_group']['Std']:.2f} kWh",
        ],
        "docs/report.md",
    )
    check(
        [
            f"{ingest['csv_rows']:,} rows",
            f"{ingest['parquet_bytes']:,} bytes",
            f"{100 * ingest['parquet_bytes'] / ingest['csv_bytes']:.1f} percent of the CSV size",
            f"{ingest['key_duplicates']:,}, all exact copies",
            f"peaks used {100 * ingest['container_peak_bytes'] / ingest['vm_total_bytes']:.1f} and",
        ],
        "docs/running.md",
    )


def test_the_short_answer_at_the_top():
    high, low = (
        float(pick("m3_within_2013.csv", band=b, labels="aligned")["gap_kwh"]) for b in ("High", "Low")
    )
    saved = data("m4_bills_summary.json")["split_pounds_per_year"]["total"]
    fell = -data("m3_usage_change_summary.json")["headline"]["estimate_percent"]
    null_rows = data("m2_audit_summary.json")["null_kwh_rows"]
    check(
        [
            f"used about {-high:.3f} kWh less per half-hour",
            f"paid about {saved:.0f} pounds a year less",
            f"about {fell:.1f} percent less in total",
            f"About {saved:.0f} pounds a year less",
            f"{null_rows:,} rows are not readings",
        ]
    )
    check(
        [
            f"used about {-high:.3f} kWh less per half-hour than usual for that time of day, "
            f"and about {low:.3f} more when it was Low",
            f"by about {fell:.1f} percent",
            f"about {saved:.0f} pounds a year against the flat price",
            f"about {-high:.3f} kWh less per half-hour when High, about {low:.3f} more when Low",
            f"| By about {fell:.1f} percent |",
            f"| About {saved:.0f} pounds a year lower |",
        ],
        "docs/report.md",
    )


def test_usage_and_bills():
    usage = data("m3_usage_change_summary.json")
    headline, houses = usage["headline"], usage["households"]
    high_share = pick("m3_usage_change.csv", outcome="high_share_points", labels="aligned")
    low_share = pick("m3_usage_change.csv", outcome="low_share_points", labels="aligned")
    inside = {
        b: float(pick("m3_within_2013.csv", band=b, labels="aligned")["gap_kwh"]) for b in ("High", "Low")
    }
    # The report quotes the households of milestone 3; docs/bills.md has the wider sample beside them.
    bills = {
        r["group"]: {k: float(r[k]) for k in ("mean_saving", "median_saving", "share_paying_less")}
        for r in rows("m4_yearly_bills.csv")
        if r["labels"] == "aligned" and r["sample"] == "milestone_3_households"
    }
    split = data("m4_bills_summary.json")["split_pounds_per_year"]
    check(
        [
            f"({houses['Std']:,} flat-price and {houses['ToU']:,} price-group households)",
            f"(p = {data('m3_pretrend_summary.json')['joint_test']['p_value']:.2f})",
            f"used {-headline['estimate']:.4f} kWh less per half-hour than they otherwise would have "
            f"(95 percent interval {-headline['high']:.4f} to {-headline['low']:.4f}), "
            f"about {-headline['estimate_percent']:.1f} percent",
            f"fell by {-float(high_share['estimate']):.2f} points in High half-hours and rose by "
            f"{float(low_share['estimate']):.2f} points",
            f"used {-inside['High']:.4f} kWh less than usual for that clock time in High half-hours and "
            f"{inside['Low']:.4f} more",
            f"saved {bills['ToU']['mean_saving']:.0f} pounds a year on average "
            f"(median {bills['ToU']['median_saving']:.0f})",
            f"and {100 * bills['ToU']['share_paying_less']:.0f} percent of them paid less",
            f"would have saved {bills['Std']['mean_saving']:.0f} pounds without changing anything",
            f"{split['total']:.1f} pounds splits into about {split['from_moving_use']:.1f}",
            f"and {split['from_the_tariff']:.1f} from the tariff itself",
        ],
        "docs/report.md",
    )


def test_who_responded_and_the_models():
    spread = data("m5_spread.json")["by_labels"]["aligned"]
    picked = pick("m5_picked.csv", households_picked="0.2")
    scores = {r["name"]: r for r in rows("m6_compare.csv") if r["labels"] == "aligned"}
    sealed = {r["name"]: r for r in data("m6_sealed.json")["scores"]}
    forest = scores["forest"]
    check(
        [
            f"{100 * spread['beyond_flat_95th']['share']:.0f} percent cut more than 95 percent",
            f"(rank correlation {spread['ToU']['odd_even_rank_correlation']['value']:.2f}, against "
            f"{spread['Std']['odd_even_rank_correlation']['value']:.2f}",
            f"finds {100 * float(picked['evening_share']):.0f} percent of the total cut, "
            "and the biggest fifth "
            f"finds {100 * float(picked['size']):.0f} percent",
            f"finds {100 * float(picked['own_other_months']):.0f} percent",
            f"a rank correlation of {float(forest['rank']):.2f} with the cut, against "
            f"{float(scores['size_rule']['rank']):.2f} for size and "
            f"{float(scores['two_rule_line']['rank']):.2f} for a straight line",
            f"leads of {float(forest['lead_size_rule']):.3f} and {float(forest['lead_two_rule_line']):.3f}",
            f"the forest reached {sealed['forest']['rank']:.2f}, "
            f"size {sealed['size_rule']['rank']:.2f} and the "
            f"line {sealed['two_rule_line']['rank']:.2f}",
            f"falls by {float(pick('m6_inputs.csv', input='size')['rank_lost']):.3f}",
        ],
        "docs/report.md",
    )


def test_the_what_if_figures():
    def at(evening: str, move: str) -> dict:
        return pick("m7_whatif.csv", labels="aligned", evening=evening, move=move)

    def pounds(row: dict, column: str) -> float:
        return 3100 * float(row[column]) / 100

    middle, more, moved = at("all", "0"), at("more", "0"), at("more", "10")
    check(
        [
            f"would have saved {pounds(middle, 'rate_p50'):.0f} pounds; 9 in 10 homes fall between paying "
            f"{-pounds(middle, 'rate_p5'):.0f} pounds more and {pounds(middle, 'rate_p95'):.0f} less",
            f"only {100 * float(more['share_paying_less']):.0f} percent would have paid less",
            f"raises that to {100 * float(moved['share_paying_less']):.0f} percent",
        ],
        "docs/report.md",
    )


def test_the_report_pages():
    """The table in docs/dashboard.md of what each page shows, built again from the files."""
    usage = data("m3_usage_change_summary.json")["households"]
    split = data("m4_bills_summary.json")["split_pounds_per_year"]
    shares = {}
    for band in ("high", "low"):
        row = pick("m3_usage_change.csv", outcome=f"{band}_share_points", labels="aligned")
        change = float(row["estimate"])
        shares[band] = f"{100 * change / (float(row['tou_mean_2013']) - change):+.1f}%"
    within = {b: pick("m3_within_2013.csv", band=b, labels="aligned") for b in ("High", "Low")}
    paid = {
        g: float(
            pick("m4_yearly_bills.csv", labels="aligned", sample="at_least_95_percent_of_2013", group=g)[
                "share_paying_less"
            ]
        )
        for g in ("ToU", "Std")
    }
    parts = {
        part: pick("m4_split.csv", labels="aligned", part=part)
        for part in ("from_moving_use", "from_the_tariff")
    }
    by_size = {
        g: ", ".join(
            f"{float(pick('m5_by_fifth.csv', rule='size', group=g, fifth=str(n))['mean_cut_kwh']):.4f}"
            for n in range(1, 6)
        )
        for g in ("ToU", "Std")
    }
    top = pick("m5_picked.csv", households_picked="0.2")
    forest = pick("m6_compare.csv", name="forest", labels="aligned")
    found = [top["random"], top["evening_share"], top["size"], forest["top_fifth_share"]]
    found.append(top["own_other_months"])
    total = pick("m3_usage_change.csv", outcome="kwh_per_half_hour", run="headline")
    size = pick("m5_rules.csv", labels="aligned", rule="size")
    habits = parts["from_moving_use"]

    def signed(row: dict, column: str) -> str:
        return f"{float(row[column]):+.4f}"

    check(
        [
            f"| Share of use at expensive times | {shares['high']} |",
            f"| Share of use at cheap times | {shares['low']} |",
            f"| Saved in a year | {split['total']:.0f} pounds |",
            f"| {usage['ToU']:,} and {usage['Std']:,} |",
            *[
                f"| {signed(within[band], 'tou_difference_kwh')} and "
                f"{signed(within[band], 'std_difference_kwh')} |"
                for band in ("High", "Low")
            ],
            f"| {100 * paid['ToU']:.0f}% and {100 * paid['Std']:.0f}% |",
            f"| {float(habits['pounds_per_year']):.1f} and "
            f"{float(parts['from_the_tariff']['pounds_per_year']):.1f} |",
            f"| {by_size['ToU']} |",
            f"| {by_size['Std']} |",
            "| " + ", ".join(f"{100 * float(v):.0f}%" for v in found) + " |",
            *[
                f"| {signed(within[band], 'gap_kwh')}, {signed(within[band], 'low')} to "
                f"{signed(within[band], 'high')} |"
                for band in ("High", "Low")
            ],
            f"| {float(total['estimate_percent']):.1f}, {float(total['low_percent']):.1f} to "
            f"{float(total['high_percent']):.1f} |",
            f"| {float(habits['pounds_per_year']):.1f}, {float(habits['low_pounds']):.1f} to "
            f"{float(habits['high_pounds']):.1f} |",
            f"| {float(size['rank']):.2f}, {float(size['rank_low']):.2f} to {float(size['rank_high']):.2f} |",
        ],
        "docs/dashboard.md",
    )


def interval(row: dict, digits: int, value: str, low: str = "low", high: str = "high", sign: str = "") -> str:
    """An estimate with its interval, written the way the pages write it."""
    a, b, c = (format(float(row[key]), f"{sign}.{digits}f") for key in (value, low, high))
    return f"{a} ({b} to {c})"


def test_the_usage_page():
    usage, pretrend = data("m3_usage_change_summary.json"), data("m3_pretrend_summary.json")
    runs = [
        f"| {interval(r, 4, 'estimate')} | {float(r['estimate_percent']):.1f} | "
        f"{int(r['households_std']):,} / {int(r['households_tou']):,} |"
        for r in rows("m3_usage_change.csv")
        if r["outcome"] == "kwh_per_half_hour"
    ]
    daily = pick("m3_usage_change.csv", outcome="daily_kwh")
    shares = []
    for labels in ("aligned", "written", "later", "earlier"):
        cells = [
            interval(
                pick("m3_usage_change.csv", outcome=f"{band}_share_points", labels=labels),
                2,
                "estimate",
                sign="+",
            )
            for band in ("high", "low")
        ] + [
            interval(pick("m3_within_2013.csv", band=band, labels=labels), 4, "gap_kwh", sign="+")
            for band in ("High", "Low")
        ]
        shares.append(" | ".join(cells) + " |")
    moved = []
    for band in ("high", "low"):
        row = pick("m3_usage_change.csv", outcome=f"{band}_share_points", labels="aligned")
        before = float(row["tou_mean_2013"]) - float(row["estimate"])
        moved.append((100 * abs(float(row["estimate"])) / before, before))
    check(
        [
            *runs,
            *shares,
            f"(p = {pretrend['joint_test']['p_value']:.2f}",
            f"{pretrend['largest_monthly_gap_percent_of_tou_mean']:.1f} percent",
            f"daily use fell by {-float(daily['estimate']):.3f} kWh "
            f"({-float(daily['high']):.3f} to {-float(daily['low']):.3f})",
            f"gives {usage['plain_change_check']['difference']:.4f} kWh",
            f"{moved[0][0]:.1f} percent below what it would have been ({moved[0][1]:.2f} points)",
            f"{moved[1][0]:.1f} percent above ({moved[1][1]:.2f} points)",
        ],
        "docs/usage_change.md",
    )


def test_the_bills_page():
    yearly = {
        r["group"]: r
        for r in rows("m4_yearly_bills.csv")
        if r["labels"] == "aligned" and r["sample"] == "at_least_95_percent_of_2013"
    }

    def both(value: str, median: str) -> str:
        return " | ".join(
            f"{float(yearly[g][value]):.1f} ({float(yearly[g][median]):.1f})" for g in ("Std", "ToU")
        )

    split = []
    names = {
        "aligned": "Chosen alignment",
        "written": "As written",
        "later": "Half an hour later",
        "earlier": "Half an hour earlier",
    }
    for labels, name in names.items():
        total, moving, tariff = (
            pick("m4_split.csv", labels=labels, part=part)
            for part in ("total", "from_moving_use", "from_the_tariff")
        )
        split.append(
            f"| {name} | {float(total['pounds_per_year']):.2f} | "
            f"{interval(moving, 2, 'pounds_per_year', 'low_pounds', 'high_pounds')} | "
            f"{float(tariff['pounds_per_year']):.2f} |"
        )
    parts = data("m4_bills_summary.json")["split_pounds_per_year"]
    p_values = [v["joint_test"]["p_value"] for v in data("m4_before_summary.json")["by_labels"].values()]
    check(
        [
            f"| Flat cost, mean (median) | {both('mean_flat', 'median_flat')} |",
            f"| Changing-price cost, mean (median) | {both('mean_changing', 'median_changing')} |",
            f"| Saving, mean (median) | {both('mean_saving', 'median_saving')} |",
            f"| Households that pay less | {100 * float(yearly['Std']['share_paying_less']):.0f} percent | "
            f"{100 * float(yearly['ToU']['share_paying_less']):.0f} percent |",
            *split,
            f"(p between {min(p_values):.4f} and {max(p_values):.4f}",
            f"({parts['std_households_total']:.2f} pounds)",
            f"only {parts['total'] - parts['std_households_total']:.1f} pounds higher",
        ],
        "docs/bills.md",
    )


def test_the_responders_page():
    spread = data("m5_spread.json")
    aligned = spread["by_labels"]["aligned"]
    beyond = aligned["beyond_flat_95th"]
    tou, std = (aligned[g]["odd_even_rank_correlation"] for g in ("ToU", "Std"))
    evening, size, late = (
        pick("m5_rules.csv", labels="aligned", rule=r)
        for r in ("evening_share", "size", "evening_share_to_23")
    )
    fifths = [
        float(r["mean_cut_kwh"])
        for r in rows("m5_by_fifth.csv")
        if r["rule"] == "evening_share" and r["group"] == "ToU"
    ]
    check(
        [
            f"average cut is {spread['mean_cut_all_tou_kwh']:.4f} kWh",
            f"{100 * beyond['share']:.0f} percent of price-group households are above the flat group's 95th "
            f"percentile (95 percent interval {100 * beyond['low']:.0f} to {100 * beyond['high']:.0f})",
            f"is {tou['value']:.2f} in the price group ({tou['low']:.2f} to {tou['high']:.2f}) and "
            f"{std['value']:.2f} in the flat group ({std['low']:.2f} to {std['high']:.2f})",
            "| "
            + " | ".join(interval(r, 2, "rank", "rank_low", "rank_high") for r in (evening, size))
            + " |",
            "| " + " | ".join(f"{float(r['flat_rank']):.2f}" for r in (evening, size)) + " |",
            "| "
            + " | ".join(
                f"{100 * float(r['top_fifth_share']):.0f} percent "
                f"({100 * float(r['top_fifth_low']):.0f} to {100 * float(r['top_fifth_high']):.0f})"
                for r in (evening, size)
            )
            + " |",
            "| " + " | ".join(f"{float(r['percent_rank']):.2f}" for r in (evening, size)) + " |",
            f"{fifths[0]:.3f} kWh per half-hour in the lowest fifth and {fifths[-1]:.3f} in the highest",
            f"rank correlation {float(late['rank']):.2f}, top fifth "
            f"{100 * float(late['top_fifth_share']):.0f} percent",
        ],
        "docs/responders.md",
    )


def test_the_model_pages():
    names = {
        "evening_rule": "Evening rule",
        "size_rule": "Size rule",
        "two_rule_line": "Line on both rules",
        "ridge": "Ridge",
        "forest": "Random forest",
        "boosting": "Gradient boosting",
    }

    def line(row: dict, name: str) -> str:
        return (
            f"| {name} | {interval(row, 2, 'rank', 'rank_low', 'rank_high')} | "
            f"{100 * float(row['top_fifth_share']):.0f} percent |"
        )

    working = {r["name"]: r for r in rows("m6_compare.csv") if r["labels"] == "aligned"}
    sealed = {r["name"]: r for r in data("m6_sealed.json")["scores"]}
    winner = data("m6_winner.json")
    leads = [winner["lead"][k] for k in ("size_rule", "two_rule_line")]
    slices = {r["group"]: float(r["rank"]) for r in rows("m6_slices.csv")}
    size = pick("m6_inputs.csv", input="size")
    check(
        [
            *(line(working[key], name) for key, name in names.items()),
            *(
                line(sealed[key], names[key])
                for key in ("evening_rule", "size_rule", "two_rule_line", "forest")
            ),
            f"Its lead is {leads[0][0]:.3f} over size (interval {leads[0][1]:.3f} to {leads[0][2]:.3f}) and "
            f"{leads[1][0]:.3f} over the line ({leads[1][1]:.3f} to {leads[1][2]:.3f})",
            f"it reaches {winner['flat_group_rank']:.2f}",
            f"the score falls by {float(size['rank_lost']):.3f} (interval {float(size['low']):.3f} to "
            f"{float(size['high']):.3f})",
            f"is {slices['smallest third']:.2f}, within the middle third {slices['middle third']:.2f} and "
            f"within the largest third {slices['largest third']:.2f}",
        ],
        "docs/models.md",
    )
    check(
        [
            f"| 753, out of fold | {interval(working['forest'], 2, 'rank', 'rank_low', 'rank_high')} | "
            f"{100 * float(working['forest']['top_fifth_share']):.0f} percent |",
            "| 251, sealed, scored once | "
            f"{interval(sealed['forest'], 2, 'rank', 'rank_low', 'rank_high')} | "
            f"{100 * float(sealed['forest']['top_fifth_share']):.0f} percent |",
        ],
        "docs/model_card.md",
    )


def test_the_what_if_page():
    kwh = 3100

    def row(evening: str, move: str = "0", labels: str = "aligned") -> dict:
        return pick("m7_whatif.csv", labels=labels, evening=evening, move=move)

    def pounds(r: dict, column: str) -> int:
        return round(float(r[column]) * kwh / 100)

    def paying(r: dict) -> str:
        return f"{100 * float(r['share_paying_less']):.0f} percent"

    others = [pounds(row("all", labels=v), "rate_p50") for v in ("written", "later", "earlier")]
    check(
        [
            f"{int(row('all')['households']):,} households",
            f"| Not said | {pounds(row('all'), 'rate_p50')} pounds | "
            f"{-pounds(row('all'), 'rate_p5')} more and {pounds(row('all'), 'rate_p95')} less | "
            f"{paying(row('all'))} |",
            f"| Less than most | {pounds(row('less'), 'rate_p50')} pounds | "
            f"{-pounds(row('less'), 'rate_p5')} more and {pounds(row('less'), 'rate_p95')} less | "
            f"{paying(row('less'))} |",
            f"raises the middle saving from {pounds(row('all'), 'rate_p50')} to "
            f"{pounds(row('all', '10'), 'rate_p50')} pounds",
            f"from {paying(row('all'))[:-8]} to {paying(row('all', '10'))}",
            f"from {paying(row('more'))[:-8]} to {paying(row('more', '10'))}",
            f"the middle saving to {pounds(row('all', 'trial'), 'rate_p50')} pounds",
            f"between {min(others)} and {max(others)} pounds",
        ],
        "docs/what_if.md",
    )


def test_the_data_audit_page():
    audit, houses = data("m2_audit_summary.json"), data("m2_audit_household_summary.json")
    kept = data("m2_exclusion_counts.json")
    missing, over = audit["missing_share_quantiles"], audit["households_with_missing_share_over"]
    clock = []
    for season, shift in (("winter", "-1"), ("summer", "1")):
        at, best = (pick("m2_clock_test.csv", season=season, shift_half_hours=s) for s in ("0", shift))
        clock.append(
            f"| {season.title()} | {float(at['high_mean_ratio']):.4f} | {int(shift):+d} | "
            f"{float(best['high_mean_ratio']):.4f} | "
            f"{interval(best, 4, 'high_gap_to_shift0', 'high_gap_ci_low', 'high_gap_ci_high')} |"
        )
    gaps = sum(int(r["long_gaps"]) for r in rows("m2_audit_long_gaps.csv"))
    ratios = [
        f"{float(r['tou_over_std_reading_weighted_mean']):.4f} against "
        f"{float(r['tou_over_std_household_weighted_mean']):.4f}"
        for r in rows("m2_weighting_check.csv")
        if r["tariff_group"] == "ToU"
    ]
    check(
        [
            f"{audit['rows']:,} half-hourly readings (kWh) from {audit['households']:,} households",
            *clock,
            f"{gaps:,} gaps of a day or more",
            f"({audit['rows_per_slot_min']:,} to {audit['rows_per_slot_max']:,} rows each)",
            f"{audit['off_grid_rows']:,} rows are off the grid",
            f"largest reading is {audit['kwh_max_by_group']['Std']:.2f} kWh (Std) and "
            f"{audit['kwh_max_by_group']['ToU']:.2f} kWh (ToU)",
            f"{audit['rows_over_threshold_by_group']['Std']['5']:,} Std and "
            f"{audit['rows_over_threshold_by_group']['ToU']['5']:,} ToU readings are above 5 kWh",
            f"{audit['zero_rows']:,} zero readings",
            f"{houses['households_with_no_zero']:,} households never read zero",
            f"missing {100 * missing['p50']:.2f} percent of its span, the 99th percentile "
            f"{100 * missing['p99']:.1f} percent, and the worst {100 * missing['p100']:.0f} percent",
            f"{over['0.01']} households miss more than 1 percent, {over['0.05']} more than 5 percent and "
            f"{over['0.1']} more than 10 percent",
            *ratios,
            f"{kept['Std']['enough_in_both']:,} of {kept['Std']['any_reading_2013']:,} Std households and "
            f"{kept['ToU']['enough_in_both']:,} of {kept['ToU']['any_reading_2013']:,} ToU",
        ],
        "docs/data_audit.md",
    )
