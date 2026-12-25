# Did changing electricity prices change what London households did?

**Short answer.** When the price was High, households on the changing prices used about 0.015 kWh less per half-hour than usual for that time of day, moved some use to cheap times, and paid about 13 pounds a year less than on the flat price. They had volunteered, so this does not prove that the prices would do the same to anyone.

In 2013, about 1,100 households in the Low Carbon London trial had electricity prices that changed by the half-hour. I want to find out whether that changed when and how much electricity they used, what it did to their bills, and which households responded most.

The households chose to join the price group, so comparisons with the others show an effect only under assumptions that I state and test where I can. My written plan, made before I compared the groups, is in [docs/analysis_plan.md](docs/analysis_plan.md).

## Milestones

| Milestone | Question | Result |
|---|---|---|
| 1 | Does a simple comparison of the two groups run from raw data to a chart? | The raw zip runs through to a table of 2013 means and a Power BI page that draws it. See below. |
| 2 | Can the data be trusted? | Mostly. The readings and the price labels are half an hour apart in a way that changes with the clock change, 5,560 rows are not readings, no value is impossible, and households joined through 2012. See below and [docs/data_audit.md](docs/data_audit.md). |
| 3 | Did usage change? | Yes, mostly in timing. Price-group households moved use from High half-hours to Low ones and used about 2.6 percent less in total, a smaller and less certain finding. See below and [docs/usage_change.md](docs/usage_change.md). |
| 4 | What happened to bills? | At listed prices a price-group household saved about 13 pounds a year against the flat price, part of it from the tariff being cheaper anyway. See below and [docs/bills.md](docs/bills.md). |
| 5 | What can a simple rule say about who responds? | A little. Households differ and the difference is steady, but evening use and size before the prices find only a small part of it. See below and [docs/responders.md](docs/responders.md). |
| 6 | Do models do better than that rule? | Not clearly. The best model led the rules by less than the data can tell apart from zero, and on households held back until the end it did not beat size alone. See below and [docs/models.md](docs/models.md). |
| 7 | Can a reader try a what-if on their own bill? | Yes, in a one-page app that runs locally. It puts the reader's yearly use through the 2013 prices. See below and [docs/what_if.md](docs/what_if.md). |
| 8 | Is it tested, checked and runnable by someone else? | Yes on my machine: one command runs the real steps on made-up households and finds what was planted in them. The new GitHub checks have not run yet. See below. |
| 9 | Can a non-technical reader see the answer? | Not started |

## Try it without the data

You need Docker. This builds the image and runs the real steps, from a raw zip to the figures behind the app, on 60 households that the code makes up:

```sh
docker compose build
docker compose run --rm app python -m smartmeters.demo
```

The households have a known response to the prices planted in them, and the command ends by comparing what the steps found with it. It took 28 to 32 minutes on my laptop, which had under 1 GB of memory free; I have not timed it on a freer machine. With `--no-response` nothing is planted and the steps must find nothing. None of its figures is about London. The models of milestone 6 and the Power BI report are not part of it.

How the pieces fit is in [docs/architecture.md](docs/architecture.md), the data in [docs/data_card.md](docs/data_card.md), and hosting in [docs/hosting.md](docs/hosting.md).

## Milestone 1: what it shows so far

The first comparison is deliberately simple. For 2013 it takes the mean electricity use per half-hour for each group and for each price band. The "ToU" group paid a price that changed by the half-hour, the "Std" group paid a flat 14.228p per kWh.

| Group | Price band | Price (pence per kWh) | Readings | Mean kWh per half-hour |
|---|---|---|---|---|
| Std | High | 14.228 | 3,335,609 | 0.257945 |
| Std | Low | 14.228 | 7,016,376 | 0.216298 |
| Std | Normal | 14.228 | 63,792,795 | 0.211978 |
| ToU | High | 67.20 | 849,851 | 0.225607 |
| ToU | Low | 3.99 | 1,787,739 | 0.208968 |
| ToU | Normal | 11.76 | 16,241,847 | 0.193927 |

The bands come from the trial's tariff file. A Std household always paid the flat price, so for Std the band only says which half-hours were High, Low or Normal for the other group.

In 2013 there were 4,411 Std and 1,117 ToU households with readings. After removing 12 missing values and 63,608 exact duplicate rows from 93,087,837 rows, 93,024,217 readings are used, and none was left without a band.

**This gap is not the effect of the prices.** The ToU group used less than the Std group in every band, relative to Std about 12.5 percent less in High, 3.4 percent less in Low and 8.5 percent less in Normal. The households chose their tariff, and all of 2013 is under the new prices, so this table cannot say how much of each gap is the prices and how much is who chose to join. The 2012 readings, from before the prices, can show how much was there already. Separating the two is the work of milestones 2 and 3. The comparison above only describes what the two groups did.

## Milestone 2: what the audit found

I checked the data before modelling it. The full write-up, with the reason for each step, is in [docs/data_audit.md](docs/data_audit.md).

- **The clock.** The readings and the High, Low and Normal labels are not on exactly the same clock. Moving the labels by half an hour gives the deepest drop in ToU use in High half-hours, in one direction in winter and the other in summer, and the best shift changes where the clocks change. By the rule I wrote before running the test, the result is "unresolved". I do not know the cause. A reading that fits is that the readings are in UTC, the labels are in London time, and the readings are stamped at the end of the half-hour. I later read the data page and the trial report; neither gives a time zone. From now on I join with that alignment and repeat the main result with the labels as written. The change is recorded in the plan.
- **Null rows.** The 5,560 rows with no kWh are also the only rows off the half-hour grid. 5,548 of them are in December 2012. They are not readings.
- **Values.** No value is negative. The largest is 10.76 kWh in half an hour, under the 11.5 kWh that a 100 A supply allows. 2,002,920 readings (1.19 percent) are zero.
- **Gaps.** Most households are almost complete (median 0.08 percent missing). Missing readings come as whole days, in bursts such as June 2012 and January 2014.
- **Who and when.** No household changes group. Households joined through 2012: 63 Std and 13 ToU households had a reading on 30 November 2011, and 4,403 and 1,116 on 31 October 2012. The year before the prices is therefore not a steady group.
- **What the rules cost.** Requiring 90 days of readings in 2012 and in 2013 keeps 3,917 of 4,411 Std and 1,004 of 1,117 ToU households. Weighting by readings or by households changes the ToU to Std ratio by at most 0.003.

![Households with a reading, by date](docs/figures/m2_households_by_date.svg)

## Milestone 3: did usage change?

I compared each household with itself, 2012 against 2013, and asked whether the price group (3,918 flat-price and 1,004 price-group households) moved differently. The full page, with the reason for each step, is in [docs/usage_change.md](docs/usage_change.md).

- **Before the prices.** Month by month in 2012 the joint test does not reject that the two groups moved together (p = 0.18). The test is not sharp.
- **Total use.** Price-group households used 0.0052 kWh less per half-hour than they otherwise would have (95 percent interval 0.0023 to 0.0082), about 2.6 percent. Five reruns agree in sign and size. The gap between the groups moves by itself by more than this within 2012, so I read it as small and likely, not settled.
- **Timing.** Their share of use fell by 0.31 points in High half-hours and rose by 0.40 points in Low ones. Inside 2013 alone they used 0.0146 kWh less than usual for that clock time in High half-hours and 0.0127 more in Low ones. The direction is the same under all four ways of lining up the price labels.

This rests on the two groups moving alike without the prices, and households chose their group.

![The gap between the groups, month by month](docs/figures/m3_monthly_gap.svg)

## Milestone 4: what happened to bills?

I priced each household's readings at the changing prices and at the flat price. The full page is [docs/bills.md](docs/bills.md).

- **Yearly cost.** At listed prices a price-group household saved 14 pounds a year on average (median 10) on a bill of about 480, and 86 percent of them paid less. The flat-price group, which never saw the prices, would have saved 8 pounds without changing anything, and about a quarter of it would have paid more.
- **Why they saved.** On the milestone 3 households the price group's 13.4 pounds splits into about 8.8 that goes with moving use to cheaper times and 4.6 from the tariff itself. The 2012 check for this split failed, so it is an association. Compared with the flat group instead, the part from habits is about 6 pounds.
- **Not paid amounts.** A safety net meant nobody paid more than on the old tariff. Standing charges and VAT are left out.

![What price-group households saved](docs/figures/m4_split.svg)

## Milestone 5: who responded?

I measured how much each price-group household cut its use when the price was High, and asked whether two facts from late 2012 could have picked those households out. The full page is [docs/responders.md](docs/responders.md).

- **Households differ.** 23 percent cut more than 95 percent of flat-price households appear to, and a household's cut in odd months agrees with its cut in even months (rank correlation 0.40, against 0.01 in the flat group).
- **Simple rules find a little.** Picking the fifth with the highest evening share finds 27 percent of the total cut, and the biggest fifth finds 32 percent, against 20 percent at random. Ranking households by their own response in other months finds 60 percent.
- **Size is not the same as response.** Bigger households cut more kWh, and I see no sign that they cut a bigger share of their use.
- **A quarter is held back.** 251 price-group households are not used yet, to test milestone 6.

![How much of the total cut a ranking finds](docs/figures/m5_picked.svg)

## Milestone 6: do models do better?

I gave three kinds of model eleven habits from late 2012 and asked whether any of them ranks households better than the two rules. The full page is [docs/models.md](docs/models.md), and the [model card](docs/model_card.md) says what the model is for and what it is not.

- **Not clearly.** A random forest scored highest: a rank correlation of 0.18 with the cut, against 0.15 for size and 0.17 for a straight line on both rules. Its leads of 0.031 and 0.011 have intervals that include zero.
- **The sealed households agree.** On 251 households scored once, the forest reached 0.27, size 0.28 and the line 0.27.
- **Size does most of the work.** Without it the forest's score falls by 0.080. The largest errors are big households that cut far more than predicted.

![How well each method ranks households](docs/figures/m6_compare.svg)

## Milestone 7: try it on your own use

A one-page app takes a yearly figure in kWh and shows what it would have cost at the flat price and at the 2013 changing prices, with the range across homes. The full page is [docs/what_if.md](docs/what_if.md).

- **Without changing anything,** the middle home using 3,100 kWh a year would have saved 6 pounds; 9 in 10 homes fall between paying 13 pounds more and 23 less.
- **Timing matters.** Among homes with more evening use than most, only 47 percent would have paid less. Moving a tenth of their expensive-time use raises that to 84 percent.
- **Limits.** 2013 prices, energy only, flat-price homes of one trial. Not advice.

![The what-if app](docs/figures/m7_screen.jpg)

```sh
docker compose run --rm -p 127.0.0.1:8501:8501 app streamlit run app/streamlit_app.py --server.address 0.0.0.0 --browser.serverAddress localhost
```

## What I measured while running it

The sizes, times and memory below are from the files in [results](results), written by the code, except the times of the two household tables. The operating system and Docker are what I used.

| Item | Value |
|---|---|
| Raw file | 8,542,818,238 bytes of CSV (inside an 801,674,949 byte zip), 167,932,474 rows |
| Stored as Parquet | 505,315,797 bytes, the same 167,932,474 rows, 5.9 percent of the CSV size |
| Missing values in the raw file | 5,560 readings that are the word "Null", none unreadable in any other way, no unreadable timestamps |
| Repeated rows in the raw file | 115,453, all exact copies |
| Machine | Docker Desktop on Windows 11 with 8 CPUs and 3,921,321,984 bytes of memory for the Docker VM |
| Software | Python 3.12.16, Spark 4.3.0, scikit-learn 1.10.0, Streamlit 1.69.0 |
| Ingest run time | 2 hours 13 minutes in total: unzip 288 s, count 1,139 s, write 2,691 s, checks 3,865 s |
| Ingest peak memory | 3,283,517,440 bytes, 83.7 percent of the VM |
| Comparison run time | profile 1,617 s, independent check 252 s |
| Household by day table (milestone 3) | about 3 hours 28 minutes, from the start and end of its log |
| Table per household (milestone 5) | about 20 minutes, from the start and end of its log |
| Model comparison (milestone 6) | 1,331 s with 4 worker processes |
| Comparison peak memory | 3,524,448,256 bytes, 89.9 percent of the VM |

The Parquet file has exactly as many rows as the CSV, but both counts come from the same Spark reader, so a line that reader skips is in neither. My own pandas count of the whole file, made outside this repository, was also 167,932,474 rows. As a second check, I rebuilt February 2013 with pandas and compared it with the Spark result: the reading counts are equal and the largest relative difference in a sum is 1.1e-16.

## Run it on the real data

You need Docker. The data is not in this repository, so download two files from the dataset page (see Data) and put them here:

- `data/raw/lcl/LCL-FullData.zip`
- `data/raw/tariffs/Tariffs.xlsx`

I ran everything with 3,921,321,984 bytes of memory for the Docker VM, and the peaks used 83.7 and 89.9 percent of it (see below). I have not tried a smaller setting, so it may fail.

Build the image and run the 141 tests:

```sh
docker compose build
docker compose run --rm app pytest -p no:cacheprovider
```

Run the three steps, one after the other. The first step took 2 hours 13 minutes on my machine in the first run and 4,119 seconds (about 69 minutes) in a second run from the zip. It needs about 9 GB of free space in a Docker volume.

```sh
docker compose run --rm app python -m smartmeters.ingest
```

```sh
docker compose run --rm app python -m smartmeters.compare
```

```sh
docker compose run --rm app python -m smartmeters.export
```

Then the audit of milestone 2, again one after the other. The first writes the clock test, the second and third the data checks, the fourth the weighting check and the last the charts in `docs/figures`:

```sh
docker compose run --rm app python -m smartmeters.clock
docker compose run --rm app python -m smartmeters.audit
docker compose run --rm app python -m smartmeters.audit daily
docker compose run --rm app python -m smartmeters.weighting
docker compose run --rm app python -m smartmeters.audit_report
```

The audit steps read the Parquet files one month at a time. I did not record how long they took.

Then milestone 3. The first command builds the household by day table and is the slow one. The other three read that table; `pretrend` looks at 2012 only and was run before `answer`.

```sh
docker compose run --rm app python -m smartmeters.panel
docker compose run --rm app python -m smartmeters.usage_change pretrend
docker compose run --rm app python -m smartmeters.usage_change answer
docker compose run --rm app python -m smartmeters.usage_change charts
```

Then milestone 4, which reads the same table. `before` looks at 2012 only and was run before `answer`.

```sh
docker compose run --rm app python -m smartmeters.bills before
docker compose run --rm app python -m smartmeters.bills answer
docker compose run --rm app python -m smartmeters.bills charts
```

Then milestone 5, which also reads the Parquet readings.

```sh
docker compose run --rm app python -m smartmeters.home_profile
docker compose run --rm app python -m smartmeters.responders check
docker compose run --rm app python -m smartmeters.responders rules
docker compose run --rm app python -m smartmeters.responders charts
```

Then milestone 6, which reads the tables milestones 3 and 5 left. `compare` was run and committed before `sealed`, and `sealed` refuses to run while its result file exists.

```sh
docker compose run --rm app python -m smartmeters.models compare
docker compose run --rm app python -m smartmeters.models sealed
docker compose run --rm app python -m smartmeters.models charts
```

Then the figures behind the what-if app:

```sh
docker compose run --rm app python -m smartmeters.whatif
```

`ingest` unzips the CSV and writes Parquet partitioned by year and month. `compare` writes the table above to `results/`. `export` writes the small tables that the Power BI report reads. Set `BI_DIR` to choose the folder for them, with a path that has no user name in it because Power BI saves the path inside its files. In PowerShell, run `$env:BI_DIR = "C:/bi/smart-meters"` first. In a Unix shell, put `BI_DIR=C:/bi/smart-meters` in front of the command. The report is the Power BI project `bi/smart_meters.pbip`. It needs Power BI Desktop on Windows and reads the files from `C:\bi\smart-meters`. Its design is in [docs/dashboard.md](docs/dashboard.md).

## Limits I know about

- **Volunteers against non-volunteers.** Households chose the price group. Milestone 3 compares change over time, which removes fixed differences between households but does not prove cause.
- **The clock is not settled.** The label test came out unresolved (see Milestone 2). The join I use from now on is a choice that fits the data, made on the same year that holds the outcome, so it can only make the response to High and Low look somewhat larger. Milestone 3 shows the High and Low results with the labels as written and moved either way; the total does not use the labels.
- **The mean is weighted by readings.** It is total kWh over total readings. I also computed the version that counts each household equally. The ToU to Std ratio differs by at most 0.003 between the two, so the choice does not change the picture.
- **The ingest runs close to the memory limit.** In the second full run from the zip, the log held 14 lines of `java.lang.OutOfMemoryError: Java heap space` from Spark tasks. Spark ran those tasks again and the run finished with exactly the same counts and the same comparison table, at a peak of 83.4 percent of the Docker memory. I did not keep the log of the first run, so I do not know whether it had them too. A smaller Docker VM may fail.
- **The second check covers one month.** February 2013 was rebuilt with pandas. The other eleven months rely on the same code. The check holds a whole month in memory, and the comparison run already used 89.9 percent of the Docker memory.
- **Not yet verified.** I ran the Power BI formulas once, in Power BI Desktop: the matrix on page 1 read "match" against the Python table in all six group and band rows. After pressing Refresh in Desktop the matrix still read "match" in all six rows, but that reloaded the same files, not a new export. I have not run them on another machine. The CI workflow in `.github/workflows` has run on GitHub on my pushes up to milestone 2 and finished with success. I read its status, not its log. The checks added since (types, licences, known security holes, the demo and the code scan) have not run there yet. The 141 tests pass on my machine.

## Data

[SmartMeter Energy Consumption Data in London Households](https://data.london.gov.uk/dataset/smartmeter-energy-consumption-data-in-london-households-vqm0d) by UK Power Networks, licensed CC BY 4.0. The data is not stored in this repository. It is old and well studied, so nothing here is claimed as new.

Related work: [literature review](docs/literature_review.md).

## Licence

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, UK Power Networks.
