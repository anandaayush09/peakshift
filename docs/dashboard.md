# Power BI report

## Who it is for and the question

A reader who decides whether time-varying electricity prices are worth offering, and who does not write code. Five pages, one question each:

| Page | Question |
|---|---|
| 1 | Did changing prices change what London households did? |
| 2 | When do homes use electricity? |
| 3 | What happened to bills? |
| 4 | Who responded most? |
| 5 | Can I trust these numbers? |

The households chose the changing price, so no page says the prices would do the same to anyone else (see [analysis_plan.md](analysis_plan.md)). Page 1 says so beside the figures.

The report does no analysis of its own. `python -m smartmeters.export` writes its tables from the 2013 group profile and from the files in `results/`, and the report only draws them. The what-if calculator is not in it: that is the app in [what_if.md](what_if.md).

## The pages

Pictures from Power BI's own PDF export, so the report can be read without Power BI: [all five pages as one PDF](figures/m9_power_bi_report.pdf). The filters on page 2 work only in Power BI.

![Page 1: use at expensive times 5.8 percent lower, at cheap times 4.4 percent higher, 13 pounds a year saved, and a warning that the homes volunteered](figures/m9_1_answer.png)

![Page 2: average use through the day in London time, both groups lowest before dawn and highest in the early evening](figures/m9_2_day.png)

![Page 3: 86 percent of changing-price homes paid less, how the yearly savings are spread and where they came from](figures/m9_3_bills.png)

![Page 4: bigger homes cut more, but no way of picking a fifth of homes beforehand finds much more than a third of the cut](figures/m9_4_who.png)

![Page 5: how sure each finding is, the check against Python saying match in all six rows, and what the trial cannot say](figures/m9_5_trust.png)

I opened the project in Power BI Desktop, refreshed it and tried both filters on page 2. With July chosen the evening peak moves from 19:00 to 21:30 for the flat price and 22:00 for the changing price.

## Data model

All tables are CSV files written by `python -m smartmeters.export`. They hold group totals only, never a household row.

```mermaid
erDiagram
    dim_date ||--o{ fact_group_halfhour : date_key
    dim_half_hour ||--o{ fact_group_halfhour : half_hour
    dim_price_band ||--o{ fact_group_halfhour : band
```

| Table | One row per | Holds |
|---|---|---|
| `fact_group_halfhour` | tariff group, London day, half-hour of the day, price band | `readings`, `sum_kwh` |
| `dim_date` | London day | month, weekday or weekend |
| `dim_half_hour` | half-hour of the day | `clock_time` |
| `dim_price_band` | price band | both prices |
| `check_python_naive_comparison` | group and band | the Python result, not related to the others |
| `report_headline` | one row | the figures at the top of pages 1 and 3 |
| `report_price_response` | group and expensive or cheap times | change against usual use |
| `report_saving_spread` | 5 pound step of yearly saving | share of each group's homes |
| `report_saving_parts` | part of the saving | pounds a year |
| `report_cut_by_size` | group and fifth by size | cut at expensive times |
| `report_picking` | way of picking a fifth of homes | share of the total cut found |
| `report_findings` | finding | estimate, likely range and how sure |

The `report_` tables are not related to the others, so a filter on one page does not change the figures on another.

**Time.** The day and half-hour are London time at the start of the half-hour, reading each time stamp as UTC marking the end. The data does not state its time zone ([data_audit.md](data_audit.md)). The price band beside each row is the one in the trial's file for the stamp as written, which is what the first comparison and the check on page 5 use. The first stamp of 2013 falls at 23:30 on 31 December 2012 in London, so December holds that one half-hour of 2012 too.

## Numbers on the pages

Each figure drawn or written on a page, and the file it comes from. A test builds these rows again from the files.

| Page | What | Shown | File in `results/` |
|---|---|---|---|
| 1 | Share of use at expensive times | -5.8% | `m3_usage_change.csv` |
| 1 | Share of use at cheap times | +4.4% | `m3_usage_change.csv` |
| 1 | Saved in a year | 13 pounds | `m4_bills_summary.json` |
| 1 | Homes compared, changing and flat price | 1,004 and 3,918 | `m3_usage_change_summary.json` |
| 1 | Change from usual, expensive times, changing and flat price | -0.0121 and +0.0025 | `m3_within_2013.csv` |
| 1 | Change from usual, cheap times, changing and flat price | +0.0139 and +0.0012 | `m3_within_2013.csv` |
| 3 | Paid less, changing and flat price | 86% and 74% | `m4_yearly_bills.csv` |
| 3 | Saving from moving use and from the tariff | 8.8 and 4.6 | `m4_split.csv` |
| 4 | Cut by size, changing price, smallest to biggest | 0.0081, 0.0104, 0.0105, 0.0199, 0.0232 | `m5_by_fifth.csv` |
| 4 | Cut by size, flat price, smallest to biggest | 0.0017, 0.0011, 0.0009, -0.0006, -0.0031 | `m5_by_fifth.csv` |
| 4 | Share of the cut found: random, evening use, size, best model, own later response | 20%, 27%, 32%, 33%, 60% | `m5_picked.csv`, `m6_compare.csv` |
| 5 | Use when expensive | -0.0146, -0.0165 to -0.0127 | `m3_within_2013.csv` |
| 5 | Use when cheap | +0.0127, +0.0108 to +0.0147 | `m3_within_2013.csv` |
| 5 | Total use, percent | -2.6, -4.1 to -1.1 | `m3_usage_change.csv` |
| 5 | Saving from moving use, pounds | 8.8, 7.5 to 10.1 | `m4_split.csv` |
| 5 | Picking by size, rank correlation | 0.15, 0.07 to 0.22 | `m5_rules.csv` |

The spread of savings on page 3 is drawn from `m4_saving_spread.csv`. Page 3's shares and spread count homes with at least 95 percent of 2013 (1,032 and 4,034); the split of the saving and page 1 use the homes of milestone 3. The wording under "How sure" on page 5 is my judgement, written in `export.py`; the figures beside it are from the files.

## Measures

The first nine measures compare 2013 means and check them against Python.

```dax
Reading count = SUM ( fact_group_halfhour[readings] )
Total kWh = SUM ( fact_group_halfhour[sum_kwh] )
Mean kWh per half-hour = DIVIDE ( [Total kWh], [Reading count] )
Mean kWh ToU = CALCULATE ( [Mean kWh per half-hour], fact_group_halfhour[tariff_group] = "ToU" )
Mean kWh Std = CALCULATE ( [Mean kWh per half-hour], fact_group_halfhour[tariff_group] = "Std" )
ToU to Std ratio = DIVIDE ( [Mean kWh ToU], [Mean kWh Std] )
```

The first measure is called `Reading count`, not `Readings`, because DAX ignores case and the fact table already has a column `readings`. Power BI refused to create a measure with the same name as a column in the same table.

The mean is total kWh over total readings, so it is weighted by readings, not by households. This is the same definition as the Python comparison.

Checking the report against Python:

```dax
Python mean =
LOOKUPVALUE (
    check_python_naive_comparison[mean_kwh_per_half_hour],
    check_python_naive_comparison[tariff_group], SELECTEDVALUE ( fact_group_halfhour[tariff_group] ),
    check_python_naive_comparison[band], SELECTEDVALUE ( dim_price_band[band] )
)
Difference to Python =
IF ( ISBLANK ( [Python mean] ), BLANK (), [Mean kWh per half-hour] - [Python mean] )
Matches Python =
IF (
    ISBLANK ( [Difference to Python] ),
    BLANK (),
    IF ( ABS ( [Difference to Python] ) < 0.0000005, "match", "MISMATCH" )
)
```

On a subtotal or total row there is no single group and band, so `Python mean` is blank. In DAX a blank counts as 0 in a subtraction, so without the blank checks those rows would read "MISMATCH".

The Python file is rounded to six decimals, so a difference under 0.0000005 is rounding. The export recomputes the six group and band means from the fact table before it writes anything, and stops if a reading count differs or a mean differs by more than that. It prints the largest difference when it runs. I do not keep that figure in a results file.

The `report_` tables have one measure for each column they draw, a `SUM` or `MAX` of a single value with a number format. They are in the `.tmdl` files under `bi/smart_meters.SemanticModel/definition/tables/`.

## The saved project

`bi/smart_meters.pbip` opens in Power BI Desktop. The model and the pages are text files under `bi/smart_meters.SemanticModel/` and `bi/smart_meters.Report/`, so a change shows up in a Git diff. `bi/.gitignore` leaves out the two things Desktop keeps only for this machine: a cached copy of the data and settings tied to the Windows account.

The project expects the CSV files in `C:\bi\smart-meters`. To use another folder, change the `DataFolder` parameter in Power Query.

The file's regional settings are English (United Kingdom) for reading the CSV files and for showing numbers, so the total reads 93,024,217. Desktop first built the model with my Windows region, English (India), and Desktop does not let a model's own language change afterwards: I tried editing it in the text files and Desktop refused to open the project. `model.tmdl` therefore still says `culture: en-IN`. It does not change any number or format on the page.

Automatic date tables are switched off (Options, Current file, Data load, Auto date/time), so the model holds no hidden date tables.

## Refreshing the data

The data folder is a parameter named `DataFolder` in Power Query. Each table reads its file from it. The file holds plain text, so every column needs a type, and the culture is given so that a decimal point reads as one on any regional setting:

```powerquery
let
    Source = Csv.Document ( File.Contents ( DataFolder & "\fact_group_halfhour.csv" ), [Delimiter = ",", Encoding = 65001] ),
    Headers = Table.PromoteHeaders ( Source, [PromoteAllScalars = true] ),
    Typed = Table.TransformColumnTypes (
        Headers,
        { {"tariff_group", type text}, {"date_key", Int64.Type}, {"half_hour", Int64.Type},
          {"band", type text}, {"readings", Int64.Type}, {"sum_kwh", type number} },
        "en-US"
    )
in
    Typed
```

The other tables use the same steps. The types of the first five:

| Table | Column types |
|---|---|
| `dim_date` | `date_key` whole number, `date` date, `year` and `month` whole number, `month_name`, `day_name` and `day_type` text, `is_weekend` true or false |
| `dim_half_hour` | `half_hour` whole number, `clock_time` text |
| `dim_price_band` | `band` text, `sort_order` whole number, both prices decimal number |
| `check_python_naive_comparison` | `tariff_group` and `band` text, `readings` whole number, `mean_kwh_per_half_hour` and `price_pence_per_kwh` decimal number |

The `report_` tables type text columns as text, the sort columns and household counts as whole numbers and everything else as decimal numbers.

To refresh after a new run, write the tables and press Refresh on the Home ribbon. It reloads every table. The "Refresh now" button in the yellow bar fills only tables that have no data, so a table with an old copy stays old, and the check on page 5 does not show it when only the time of day has changed:

```powershell
$env:BI_DIR = "C:/bi/smart-meters"; docker compose run --rm app python -m smartmeters.export
```

The folder path holds no user name, because Power BI saves the data path inside its files.

## Limits

- No live link. Publishing needs the Power BI service. Opening the project needs Power BI Desktop on Windows.
- Group totals only. The report cannot show a household.
- The pages were built and looked at on one machine.
