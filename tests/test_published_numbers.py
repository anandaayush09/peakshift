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
    split = data("m4_bills_summary.json")["split_pounds_per_year"]
    saved = split["total"]
    # The text calls the tariff's part "a third". The saving is each home's own use priced both ways.
    assert round(3 * split["from_the_tariff"] / saved) == 1
    fell = -data("m3_usage_change_summary.json")["headline"]["estimate_percent"]
    null_rows = data("m2_audit_summary.json")["null_kwh_rows"]
    check(
        [
            f"used about {-high:.3f} kWh less per half-hour",
            f"their use cost about {saved:.0f} pounds a year less than the same use would have "
            "at the flat price, "
            "about a third of that from the tariff itself",
            f"about {fell:.1f} percent less in total",
            f"About {saved:.0f} pounds a year cheaper than the same use at the flat price",
            f"{null_rows:,} rows are not readings",
        ]
    )
    check(
        [
            f"used about {-high:.3f} kWh less per half-hour than usual for that time of day, "
            f"and about {low:.3f} more when it was Low",
            f"by about {fell:.1f} percent",
            f"about {saved:.0f} pounds a year less than the same use at the flat price",
            f"about {-high:.3f} kWh less per half-hour when High, about {low:.3f} more when Low",
            f"| By about {fell:.1f} percent |",
            f"| About {saved:.0f} pounds a year cheaper than the same use at the flat price |",
        ],
        "docs/report.md",
    )
    check(
        [f"household's use cost about {saved:.0f} pounds a year less than the same use would have"],
        "docs/bills.md",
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
