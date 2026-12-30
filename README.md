# Did changing electricity prices change what London households did?

**Short answer.** Measured against households on a flat price, when the price was High, households on the changing prices used about 0.015 kWh less per half-hour than usual for that time of day, and moved some use to cheap times. At listed prices, their use cost about 13 pounds a year less than the same use would have at the flat price, about a third of that from the tariff itself. They had volunteered, so this does not prove that the prices would do the same to anyone.

![Page 1 of the report: the answer in three figures](docs/figures/m9_1_answer.png)

In 2013, about 1,100 households in the Low Carbon London trial had electricity prices set by the half-hour. I wanted to know whether that changed when and how much electricity they used, what it did to their bills, and which households responded most. The households chose to join the price group, so comparisons with the others rest on assumptions that I state and test where I can. My written plan, made before I compared the groups, is in [docs/analysis_plan.md](docs/analysis_plan.md).

The whole study in one place is [docs/report.md](docs/report.md). The five report pages are in [docs/dashboard.md](docs/dashboard.md).

## Milestones

| Milestone | Question | What works | Result | Tag |
|---|---|---|---|---|
| 1 | Does a simple comparison run from raw data to a chart? | The raw zip runs through to a table of 2013 means | The price group used less in every band, which by itself says nothing about the prices | v0.1.0 |
| 2 | Can the data be trusted? | [A data audit](docs/data_audit.md) | Mostly. The readings and price labels are half an hour apart in a way that changes with the clock change; 5,560 rows are not readings | v0.2.0 |
| 3 | Did usage change? | [Two comparisons](docs/usage_change.md) | Yes, mostly in timing; about 2.6 percent less in total, which is less certain | v0.3.0 |
| 4 | What happened to bills? | [Bills at both prices](docs/bills.md) | About 13 pounds a year cheaper than the same use at the flat price, a third of it because the tariff was cheaper anyway | v0.4.0 |
| 5 | What can a simple rule say about who responds? | [Two rules](docs/responders.md) | A little; households differ and the difference is steady | v0.5.0 |
| 6 | Do models do better than that rule? | [Three kinds of model](docs/models.md) | Not clearly | v0.6.0 |
| 7 | Can a reader try a what-if on their own bill? | [A one-page app](docs/what_if.md) that runs locally | Timing decides who gains | v0.7.0 |
| 8 | Is it tested, checked and runnable by someone else? | A demo on made-up households, and checks set up to run on every push | The demo finds what was planted in it | v0.8.0 |
| 9 | Can a non-technical reader see the answer? | [Five Power BI pages](docs/dashboard.md) | Page 1 gives the answer and the caution together | v0.9.0 |

Version 1.0.0 is the finished project: the same work with the final report and the limits written up.

## Conclusion

For households that chose it, a price that changes by the half-hour moved some use from expensive to cheap times, and at listed prices their use cost a little less than it would have at the flat price. It says nothing sure about households that would be moved onto such a price without asking, and picking in advance who will respond did not work well. A trial that assigns the price at random, or makes it the default, would be needed for that.

## Try it without the data

You need Docker. This builds the image and runs the real steps, from a raw zip to the figures behind the app, on 60 households that the code makes up:

```sh
docker compose build
docker compose run --rm app python -m smartmeters.demo
```

The households have a known response to the prices planted in them, and the command ends by comparing what the steps found with it. It took 26 to 34 minutes on my laptop, which is short of memory; I have not timed it on a freer machine. With `--no-response` nothing is planted and the steps must find nothing. None of its figures is about London. The models of milestone 6 and the Power BI report are not part of it.

The what-if app:

```sh
docker compose run --rm -p 127.0.0.1:8501:8501 app streamlit run app/streamlit_app.py --server.address 0.0.0.0 --browser.serverAddress localhost
```

To run everything on the real data, with the times and memory I measured, see [docs/running.md](docs/running.md).

## Deployment and limits

The project runs on my laptop. The app is not hosted and I claim no production level. The newer checks in `.github/workflows` have passed only on my machine, not yet on GitHub.

- The households volunteered. Nothing here proves cause or says what others would do.
- The data does not state its time zone, and the way I line up readings with price labels is a choice made from the data.
- The fall in total use is small against how much the groups move apart on their own.
- The full run and the Power BI report have been done on one machine. [docs/hosting.md](docs/hosting.md) says how far the app is ready for a free host.

The full list and what I would do next: [LIMITATIONS_AND_FUTURE_SCOPE.md](LIMITATIONS_AND_FUTURE_SCOPE.md).

## What is where

| Folder | Holds |
|---|---|
| `src/smartmeters/` | the steps, from the raw zip to the report tables |
| `app/` | the what-if app |
| `bi/` | the Power BI project; it needs Power BI Desktop on Windows |
| `results/` | every published figure, as written by the code |
| `tests/` | the checks, including the figures in these documents |
| `docs/` | the report, one page per milestone, [architecture](docs/architecture.md), [data card](docs/data_card.md), [model card](docs/model_card.md) |

## Data, credits and licence

[SmartMeter Energy Consumption Data in London Households](https://data.london.gov.uk/dataset/smartmeter-energy-consumption-data-in-london-households-vqm0d) by UK Power Networks, licensed CC BY 4.0. The data is not stored in this repository. It is old and well studied, so nothing here is claimed as new. Related work: [literature review](docs/literature_review.md).

Code: MIT, see [LICENSE](LICENSE).
