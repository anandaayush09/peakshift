# How to run it on the real data

To try the steps without the data, use the demo in the [README](../README.md).

You need Docker. The data is not in this repository, so download two files from the [dataset page](https://data.london.gov.uk/dataset/smartmeter-energy-consumption-data-in-london-households-vqm0d) (UK Power Networks, CC BY 4.0) and put them here:

- `data/raw/lcl/LCL-FullData.zip`
- `data/raw/tariffs/Tariffs.xlsx`

I ran everything with 3,921,321,984 bytes of memory for the Docker VM, and the peaks used 83.7 and 89.9 percent of it (see the table below). I have not tried a smaller setting, so it may fail.

Build the image and run the tests:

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

`ingest` unzips the CSV and writes Parquet partitioned by year and month. `compare` writes the table of 2013 means to `results/`. `export` writes the small tables that the Power BI report reads. Set `BI_DIR` to choose the folder for them, with a path that has no user name in it because Power BI saves the path inside its files. In PowerShell, run `$env:BI_DIR = "C:/bi/smart-meters"` first. In a Unix shell, put `BI_DIR=C:/bi/smart-meters` in front of the command. The report is the Power BI project `bi/smart_meters.pbip`. It needs Power BI Desktop on Windows and reads the files from `C:\bi\smart-meters`. Its design is in [dashboard.md](dashboard.md).

## What I measured while running it

The sizes, times and memory below are from the files in [results](../results), written by the code, except the times of the two household tables. The operating system and Docker are what I used.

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
