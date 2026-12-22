# Did changing electricity prices change what London households did?

In 2013, about 1,100 households in the Low Carbon London trial had electricity prices that changed by the half-hour. I want to find out whether that changed when and how much electricity they used, what it did to their bills, and which households responded most.

The households chose to join the price group, so comparisons with the others show an effect only under assumptions that I state and test where I can. My written plan, made before I compared the groups, is in [docs/analysis_plan.md](docs/analysis_plan.md).

## Milestones

| Milestone | Question | Result |
|---|---|---|
| 1 | Does a simple comparison of the two groups run from raw data to a chart? | The raw zip runs through to a table of 2013 means and a Power BI page that draws it. See below. |
| 2 | Can the data be trusted? | Not started |
| 3 | Did usage change? | Not started |
| 4 | What happened to bills? | Not started |
| 5 | What can a simple rule say about who responds? | Not started |
| 6 | Do models do better than that rule? | Not started |
| 7 | Can a reader try a what-if on their own bill? | Not started |
| 8 | Is it tested, checked and runnable by someone else? | Not started |
| 9 | Can a non-technical reader see the answer? | Not started |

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

## What I measured while running it

The sizes, times and memory below are from the files in [results](results), written by the code. The operating system and Docker are what I used.

| Item | Value |
|---|---|
| Raw file | 8,542,818,238 bytes of CSV (inside an 801,674,949 byte zip), 167,932,474 rows |
| Stored as Parquet | 505,315,797 bytes, the same 167,932,474 rows, 5.9 percent of the CSV size |
| Missing values in the raw file | 5,560 readings that are the word "Null", none unreadable in any other way, no unreadable timestamps |
| Repeated rows in the raw file | 115,453, all exact copies |
| Machine | Docker Desktop on Windows 11 with 8 CPUs and 3,921,321,984 bytes of memory for the Docker VM |
| Software | Python 3.12.16, Spark 4.3.0 |
| Ingest run time | 2 hours 13 minutes in total: unzip 288 s, count 1,139 s, write 2,691 s, checks 3,865 s |
| Ingest peak memory | 3,283,517,440 bytes, 83.7 percent of the VM |
| Comparison run time | profile 1,617 s, independent check 252 s |
| Comparison peak memory | 3,524,448,256 bytes, 89.9 percent of the VM |

The Parquet file has exactly as many rows as the CSV, but both counts come from the same Spark reader, so a line that reader skips is in neither. My own pandas count of the whole file, made outside this repository, was also 167,932,474 rows. As a second check, I rebuilt February 2013 with pandas and compared it with the Spark result: the reading counts are equal and the largest relative difference in a sum is 1.1e-16.

## How to run

You need Docker. The data is not in this repository, so download two files from the dataset page (see Data) and put them here:

- `data/raw/lcl/LCL-FullData.zip`
- `data/raw/tariffs/Tariffs.xlsx`

I ran everything with 3,921,321,984 bytes of memory for the Docker VM, and the peaks used 83.7 and 89.9 percent of it (see below). I have not tried a smaller setting, so it may fail.

Build the image and run the 28 tests:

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

`ingest` unzips the CSV and writes Parquet partitioned by year and month. `compare` writes the table above to `results/`. `export` writes the small tables that the Power BI report reads. Set `BI_DIR` to choose the folder for them, with a path that has no user name in it because Power BI saves the path inside its files. In PowerShell, run `$env:BI_DIR = "C:/bi/smart-meters"` first. In a Unix shell, put `BI_DIR=C:/bi/smart-meters` in front of the command. The report is the Power BI project `bi/smart_meters.pbip`. It needs Power BI Desktop on Windows and reads the files from `C:\bi\smart-meters`. Its design is in [docs/dashboard.md](docs/dashboard.md).

## Limits I know about

- **Volunteers against non-volunteers.** See above. Nothing so far is an effect of the prices.
- **The clock is not yet confirmed.** I read each time stamp as written. Every day has 48 half-hours, including 31 March and 27 October 2013, when the UK clocks changed. London local time would have 46 and 50. That looks like one continuous clock such as UTC, but I have not confirmed that the readings and the High, Low and Normal labels use the same clock. If they do not, the labels would be an hour off between late March and late October. Milestone 2 tests this before I trust any result by band.
- **The mean is weighted by readings.** It is total kWh over total readings, so a household with more readings counts for more. I have not yet worked out the version that counts each household equally.
- **The ingest runs close to the memory limit.** In the second full run from the zip, the log held 14 lines of `java.lang.OutOfMemoryError: Java heap space` from Spark tasks. Spark ran those tasks again and the run finished with exactly the same counts and the same comparison table, at a peak of 83.4 percent of the Docker memory. I did not keep the log of the first run, so I do not know whether it had them too. A smaller Docker VM may fail.
- **The second check covers one month.** February 2013 was rebuilt with pandas. The other eleven months rely on the same code. The check holds a whole month in memory, and the comparison run already used 89.9 percent of the Docker memory.
- **Not yet verified.** I ran the Power BI formulas once, in Power BI Desktop: the matrix on page 1 read "match" against the Python table in all six group and band rows. After pressing Refresh in Desktop the matrix still read "match" in all six rows, but that reloaded the same files, not a new export. I have not run them on another machine. The CI workflow in `.github/workflows` has not run because this repository has no remote. The 28 tests pass on my machine.

## Data

[SmartMeter Energy Consumption Data in London Households](https://data.london.gov.uk/dataset/smartmeter-energy-consumption-data-in-london-households-vqm0d) by UK Power Networks, licensed CC BY 4.0. The data is not stored in this repository. It is old and well studied, so nothing here is claimed as new.

Related work: [literature review](docs/literature_review.md).

## Licence

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, UK Power Networks.
