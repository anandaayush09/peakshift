# Did usage change? (milestone 3)

The dynamic tariff group (ToU) used less than the flat group (Std) in 2013, but they may have used less before. This page compares each household with itself, 2012 against 2013, and asks whether the ToU group moved differently from the Std group. Every number comes from a file in `results/` written by the code in `src/smartmeters/`. The rules were written in [analysis_plan.md](analysis_plan.md) before the two years were compared.

The short answer: ToU households shifted use out of High half-hours and into Low ones, and they used a little less in total (about 2.6 percent). The shift is clear. The fall in total is small against how much the gap between the groups moves by itself.

To rerun it inside the container after the earlier milestones:

```
python -m smartmeters.panel
python -m smartmeters.usage_change pretrend
python -m smartmeters.usage_change answer
python -m smartmeters.usage_change charts
```

## The sample

A day is the London date of a reading's time minus 30 minutes. A household needs at least 4,320 readings (90 full days) in 2012 and in 2013, which keeps 3,918 Std and 1,004 ToU households. The audit counted 3,917 Std: one household starts on 3 October 2012 and reaches 4,320 only with the reading stamped at midnight on 1 January 2013, which now counts towards 31 December. The 2013 readings in the day table match milestone 1 exactly once the two midnight stamps at the year ends are moved (`results/m3_panel_summary.json`).

## 1. Did the groups move together before the prices?

**Why.** The comparison only says something about the prices if, without them, the two groups would have moved alike. 2012 is the only place to look.

**What I did.** For each month of 2012 I estimated how far the gap between the groups was from its December value, with household and date effects and errors clustered by household. I tested January to November jointly at 5 percent. I ran and committed this before computing any 2013 usage figure.

**What I found.** The joint test does not reject (p = 0.18, `results/m3_pretrend_summary.json`). The monthly gaps lie between -0.0070 and +0.0076 kWh per half-hour of December's (`results/m3_pretrend.csv`). The largest is 3.9 percent of what a ToU household used in a half-hour. January 2012 has only 84 ToU households in the sample, so the early months are wide.

**What I understand.** I found no sign that the groups were drifting apart, but the test is not sharp: a drift as large as the effect below could hide in it. The gap also has a season. It is wider in winter than in summer, in both years.

![The gap between the groups, month by month](figures/m3_monthly_gap.svg)

## 2. Did total use change?

**Why.** Prices could make households use less, or only move when they use it.

**What I did.** The headline is mean kWh per half-hour of a household's day, weighted by the number of readings, with household effects, date effects and one term for ToU in 2013. I reran it five ways. The percent is the estimate against what ToU use would have been, which is the 2013 ToU mean minus the estimate.

**What I found** (`results/m3_usage_change.csv`).

| Run | kWh per half-hour (95 percent interval) | Percent | Std / ToU households |
|---|---|---|---|
| Headline | -0.0052 (-0.0082 to -0.0023) | -2.6 | 3,918 / 1,004 |
| Same season (household by calendar month effects) | -0.0056 (-0.0086 to -0.0025) | -3.0 | 3,897 / 998 |
| Without households more than half zero | -0.0052 (-0.0082 to -0.0022) | -2.6 | 3,900 / 999 |
| At least 8,640 readings in 2012 | -0.0067 (-0.0098 to -0.0035) | -3.4 | 3,345 / 845 |
| Without the 2013 half of the 90-day rule | -0.0052 (-0.0082 to -0.0023) | -2.6 | 4,037 / 1,019 |
| Households weighted equally | -0.0049 (-0.0080 to -0.0019) | -2.5 | 3,918 / 1,004 |

On days with all 48 readings, daily use fell by 0.246 kWh (0.104 to 0.388), also 2.6 percent. A check without a model, the average household's change in each group, gives -0.0039 kWh per half-hour (`results/m3_usage_change_summary.json`).

**What I understand.** All six runs agree in sign and are close in size, and the same-season check does not disagree with the headline by the rule I had written. Month against the same month, the gap in 2013 is below the gap in 2012 in eleven of twelve months, all but February (`results/m3_monthly_gap.csv`). Still, in the fit over both years the gap moves by up to 0.009 around its December 2012 value within 2012 alone, which is more than the headline. The interval measures differences between households, not that kind of drift. I read the fall as small and likely, not as settled.

## 3. Did use move out of the High half-hours?

**Why.** This is what the tariff asks of a household.

**What I did.** Two comparisons. First, the share of a household's daily use that falls in High (and in Low) half-hours, 2012 against 2013; for 2012 each half-hour takes the label of the same clock time 364 days later. Second, inside 2013 only: each household's use in High (or Low) half-hours less its use in Normal ones at the same clock time in the same month, then ToU against Std. The labels are used four ways because the clock is not settled: as chosen (London time minus 30 minutes), as written, and moved half an hour either way.

**What I found** (`results/m3_usage_change.csv`, `results/m3_within_2013.csv`).

| Labels | Change in High share, points | Change in Low share, points | 2013: High, kWh per half-hour | 2013: Low, kWh per half-hour |
|---|---|---|---|---|
| Chosen alignment | -0.31 (-0.34 to -0.27) | +0.40 (+0.35 to +0.44) | -0.0146 (-0.0165 to -0.0127) | +0.0127 (+0.0108 to +0.0147) |
| As written | -0.27 (-0.30 to -0.24) | +0.35 (+0.30 to +0.39) | -0.0131 (-0.0149 to -0.0113) | +0.0117 (+0.0098 to +0.0136) |
| Half an hour later | -0.27 (-0.31 to -0.24) | +0.36 (+0.31 to +0.40) | -0.0130 (-0.0148 to -0.0112) | +0.0118 (+0.0099 to +0.0137) |
| Half an hour earlier | -0.28 (-0.31 to -0.24) | +0.35 (+0.31 to +0.39) | -0.0134 (-0.0153 to -0.0116) | +0.0118 (+0.0099 to +0.0137) |

With the chosen alignment the High share is 5.8 percent below what it would have been (5.28 points), and the Low share 4.4 percent above (8.96 points).

![Change in the High and Low shares](figures/m3_share_change.svg)

**What I understand.** Both comparisons say the same thing under every alignment: ToU households used less when the price was high and more when it was low. The second needs no 2012 data, so it does not depend on the two groups having moved together over time. The alignment I chose gives the largest figures, which is expected because I chose it on 2013 data. Part of what left High half-hours may have gone to Normal ones next to them, which makes the High figure in the second comparison look larger than the net saving.

The trial report (UK Power Networks, close-down report) gives an average response of about 50 W. My High figure with the chosen alignment, 0.0146 kWh per half-hour, is about 29 W. The same report also gives 56 W in winter and 34 W in summer for the response to High prices, which is closer to mine. I have not checked how either was measured, so I compare no further.

## What this does not show

- Households chose to join the price group. Moving together in 2012 makes a fair comparison more believable; it does not prove one.
- Households joined through 2012, so the year before is not a steady group.
- The time zone of the readings is not stated by the data page or the trial report. The total does not depend on the price labels; the High and Low results are shown four ways.
- These are averages. Who responded is the question of milestones 5 and 6, and what it did to bills is milestone 4.
