# Did changing electricity prices change what London households did?

In 2013, about 1,100 households in the Low Carbon London trial had electricity prices that changed by the half-hour. I want to find out whether that changed when and how much electricity they used, what it did to their bills, and which households responded most.

The households chose to join the price group, so comparisons with the others show an effect only under assumptions that I state and test where I can.

## Milestones

| Milestone | Question | Result |
|---|---|---|
| 1 | Does a simple comparison of the two groups run from raw data to a chart? | In progress |
| 2 | Can the data be trusted? | Not started |
| 3 | Did usage change? | Not started |
| 4 | What happened to bills? | Not started |
| 5 | What can a simple rule say about who responds? | Not started |
| 6 | Do models do better than that rule? | Not started |
| 7 | Can a reader try a what-if on their own bill? | Not started |
| 8 | Is it tested, checked and runnable by someone else? | Not started |
| 9 | Can a non-technical reader see the answer? | Not started |

## How to run

You need Docker.

```sh
docker compose build
docker compose run --rm app pytest -p no:cacheprovider
```

## Data

[SmartMeter Energy Consumption Data in London Households](https://data.london.gov.uk/dataset/smartmeter-energy-consumption-data-in-london-households-vqm0d) by UK Power Networks, licensed CC BY 4.0. The data is not stored in this repository. It is old and well studied, so nothing here is claimed as new.

Related work: [literature review](docs/literature_review.md).

## Licence

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, UK Power Networks.
