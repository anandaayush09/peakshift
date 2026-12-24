# Model card: who cuts use when the price is High

## What it is

A random forest of 500 trees with at least 50 households in a leaf, from scikit-learn. It takes eleven habits from October to December 2012 and predicts how much a household cut its use, in kWh per half-hour, in the High price half-hours of 2013. It is not saved as a file: `python -m smartmeters.models` rebuilds it from the data.

## Intended use

To answer a study question: can household response be foreseen from past use? It is not meant for choosing households to enrol, price or bill. It does not do clearly better than a straight line on two facts.

## Training data

753 households of the Low Carbon London trial that chose the dynamic price (UK Power Networks, CC BY 4.0), with at least 90 days of readings in 2012 and in 2013. A further 251 were held back and scored once.

## How well it works

| Households | Rank correlation with the cut | Share of the total cut in the top fifth |
|---|---|---|
| 753, out of fold | 0.18 (0.11 to 0.25) | 33 percent |
| 251, sealed, scored once | 0.27 (0.14 to 0.40) | 43 percent |

A rank correlation of 0 means no link and 1 means the same order. Picking households at random finds 20 percent.

## By slice

By size, the rank correlation is 0.18 in the smallest third, 0.10 in the middle and 0.04 in the largest. The largest errors are big households that cut a great deal.

## Limits

- The households are volunteers from London in 2012 and 2013.
- One autumn and early winter of inputs, and one year of response.
- The file has no income, home size or household type, so fairness across such groups cannot be checked.
- The time zone of the readings is unknown; results are given for four ways of lining up the price labels.

Details: [models.md](models.md).
