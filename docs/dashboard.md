# Power BI report

## Who it is for and the question

A reader who decides whether time-varying electricity prices are worth offering, and who does not write code. The first page answers one question: in 2013, did households on the time-of-use tariff use power differently from households on the flat tariff, and when?

It is a comparison of volunteers with non-volunteers. The households chose their tariff, so a gap on this page is not the effect of the prices (see `analysis_plan.md`). The report says so in a banner.

Status: the tables and the measures below are written and the tables are checked in Python. The report itself is built in Power BI Desktop, which needs Windows. I loaded the five files and ran these measures in Power BI Desktop once: the matrix on page 1 read "match" in all six group and band rows, and the total rows were blank. Page 1 is built and saved as a Power BI project in `bi/`. Both slicers are set not to filter the matrix, and I tested both. Ticking "True" in the weekend slicer, and ticking January in the month slicer, changed both charts and left the matrix as it was. I cleared each one afterwards. I also pressed Refresh once: Desktop reloaded all five tables from the same files and the matrix still read "match" in all six rows. That was a reload of the existing files, not of a new export. I have not run the project on another machine.

## Data model

All tables are CSV files written by `python -m smartmeters.export`. They hold group totals only, never a household row.

```mermaid
erDiagram
    dim_date ||--o{ fact_group_halfhour : date_key
    dim_half_hour ||--o{ fact_group_halfhour : half_hour
    dim_price_band ||--o{ fact_group_halfhour : band
```

| Table | One row per | Columns |
|---|---|---|
| `fact_group_halfhour` | tariff group, day, half-hour of the day | `tariff_group` (Std or ToU), `date_key`, `half_hour` (0 to 47), `band`, `readings`, `sum_kwh` |
| `dim_date` | day of 2013 | `date_key`, `date`, `year`, `month`, `month_name`, `day_name`, `is_weekend` |
| `dim_half_hour` | half-hour of the day | `half_hour`, `clock_time` |
| `dim_price_band` | price band | `band`, `sort_order` (Low, Normal, High), `tou_price_pence_per_kwh`, `std_price_pence_per_kwh` |
| `check_python_naive_comparison` | group and band | the Python result, loaded on its own and not related to the others |

The fact table holds sums and counts, not means. A mean stored per row would invite averaging averages, which weights a quiet half-hour as much as a busy one. `readings` counts the readings behind `sum_kwh`: at one half-hour of one day it is the number of households that reported.

## Measures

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

## Page 1 layout

1. A banner: "This compares households that chose the time-of-use tariff with households that did not. The gap is not the effect of the prices."
2. A clustered column chart. Axis: `dim_price_band[band]`, sorted by `sort_order`. Values: `Mean kWh ToU` and `Mean kWh Std`. It shows the six numbers of the comparison.
3. A line chart. Axis: `dim_half_hour[clock_time]`. Values: `Mean kWh ToU` and `Mean kWh Std`. It shows the day, half-hour by half-hour.
4. A matrix. Rows: `fact_group_halfhour[tariff_group]` and `dim_price_band[band]`. Values: `Reading count`, `Mean kWh per half-hour`, `Python mean`, `Matches Python`. Slicers must not filter this matrix, because it checks the whole year.
5. Slicers for `dim_date[month_name]` and `dim_date[is_weekend]`, applied to visuals 2 and 3 only. Set `month_name` to sort by `month`, or the slicer lists April before January.

## The saved project

`bi/smart_meters.pbip` opens in Power BI Desktop. The model and the page are text files under `bi/smart_meters.SemanticModel/` and `bi/smart_meters.Report/`, so a change shows up in a Git diff. `bi/.gitignore` leaves out the two things Desktop keeps only for this machine: a cached copy of the data and settings tied to the Windows account.

The project expects the five CSV files in `C:\bi\smart-meters`. To use another folder, change the `DataFolder` parameter in Power Query.

The file's regional settings are English (United Kingdom) for reading the CSV files and for showing numbers, so the total reads 93,024,217. Desktop first built the model with my Windows region, English (India), and Desktop does not let a model's own language change afterwards: I tried editing it in the text files and Desktop refused to open the project. `model.tmdl` therefore still says `culture: en-IN`. It does not change any number or format on the page.

The line chart used to scroll sideways and cut off the labels after 20:00, because 48 labels need at least 20 pixels each and the chart was too narrow. It is now 1,240 wide and the bar chart 580 wide, so all 48 half-hours, from 00:00 to 23:30, show without a scroll bar. Earlier I had noted axis labels with seconds ("00:30:00"); in the final check the labels read "00:30" and I did not find a cause for the earlier ones.

Automatic date tables are switched off (Options, Current file, Data load, Auto date/time), so the model holds only the five tables above and no hidden date tables.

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

The other tables use the same steps with these types:

| Table | Column types |
|---|---|
| `dim_date` | `date_key` whole number, `date` date, `year` and `month` whole number, `month_name` and `day_name` text, `is_weekend` true or false |
| `dim_half_hour` | `half_hour` whole number, `clock_time` text |
| `dim_price_band` | `band` text, `sort_order` whole number, both prices decimal number |
| `check_python_naive_comparison` | `tariff_group` and `band` text, `readings` whole number, `mean_kwh_per_half_hour` and `price_pence_per_kwh` decimal number |

To refresh after a new run, write the tables and press Refresh in Power BI:

```powershell
$env:BI_DIR = "C:/bi/smart-meters"; docker compose run --rm app python -m smartmeters.export
```

The folder path holds no user name, because Power BI saves the data path inside its files.

## Limits

- No live link. Publishing needs the Power BI service. A screenshot and a PDF export are planned for milestone 9 and are not in this repository yet. Opening the project needs Power BI Desktop on Windows.
- Group totals only. The report cannot show a household.
- The timestamp convention (GMT or local time) is not settled yet, so the bands are joined on the timestamp as written.
