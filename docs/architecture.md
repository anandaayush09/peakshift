# How the pieces fit

The raw file is 168 million readings. Spark reduces it to tables of a few thousand households, and from there pandas is enough. Every step reads files and writes files, so any step can be rerun on its own.

```mermaid
flowchart TD
    zip[LCL-FullData.zip] --> ingest
    ingest --> parquet[(readings in Parquet)]
    tariffs[Tariffs.xlsx] --> compare
    tariffs --> panel
    parquet --> compare --> profile[(group by half-hour)]
    profile --> export --> powerbi[Power BI report]
    figures[(figures in results/)] --> export
    profile --> clock
    parquet --> audit
    parquet --> panel --> days[(household by day)]
    days --> usage[usage_change]
    days --> bills
    days --> home[home_profile]
    parquet --> home --> homes[(household profile)]
    days --> responders
    homes --> responders
    homes --> models
    days --> whatif
    homes --> whatif
    whatif --> csv[m7_whatif.csv] --> app[Streamlit app]
```

## Steps

"Scratch" is a Docker volume for files that are large or hold one row per household. `results/` holds group figures, with one exception: `m2_audit_odd_rows.csv` lists the 5,560 rows that are not readings one by one, with their group and time and no household id.

| Step | Reads | Writes |
|---|---|---|
| `ingest` | the zip | Parquet by year and month (scratch), `m1_ingest_summary.json` |
| `compare` | Parquet, tariffs | group by half-hour (scratch), `m1_naive_*` |
| `export` | group by half-hour, the usage, bill and responder files in `results/` | tables for the Power BI report |
| `clock` | group by half-hour, tariffs | `m2_clock_*` |
| `audit`, `audit daily` | Parquet | `m2_audit_*`, one row per household (scratch) |
| `weighting` | Parquet, tariffs | `m2_weighting_check.csv`, `m2_exclusion_counts.json` |
| `audit_report` | the audit outputs | `m2_*.svg`, `m2_audit_household_summary.json` |
| `panel` | Parquet, tariffs | household by day, High and Low contrasts (scratch), `m3_panel_summary.json` |
| `usage_change` | household by day, household audit | `m3_*` |
| `bills` | household by day, `m3_usage_change.csv` | `m4_*` |
| `home_profile` | Parquet, panel tables | household profile and monthly contrasts (scratch), `m5_profile_summary.json` |
| `responders` | the two household tables | `m5_*` |
| `models` | the two household tables, `m5_*` | `m6_*` |
| `whatif` | the two household tables, `m3_*`, `m4_*` | `m7_whatif.csv` |
| app | `m7_whatif.csv` | nothing |

`python -m smartmeters.demo` runs ingest, compare, clock, audit, panel, usage change, bills, home profile, responders and what-if on made-up households, in a temporary folder.

## Choices that shape it

- **Spark only where the data is large.** The household-by-day table is small enough for pandas, which is simpler to test.
- **Month by month.** The Docker machine has under 4 GB, so the large steps work one month file at a time.
- **No database.** Everything is a file. The app reads one small CSV and stores nothing.
- **Checks inside the steps.** A step stops if its counts or figures disagree with an earlier one, for example `whatif` against the bills of milestone 4.
