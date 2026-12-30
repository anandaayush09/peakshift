# What happened to bills? (milestone 4)

This page prices each household's electricity two ways, at the changing prices (High 67.20p, Low 3.99p, Normal 11.76p per kWh) and at the flat 14.228p, and asks what the price group saved and why. Every number comes from a file in `results/` written by the code in `src/smartmeters/`. The rules were written in [analysis_plan.md](analysis_plan.md) before any bill was computed, together with what I already knew from milestones 1 and 3.

The short answer: at listed prices a price-group household's use cost about 13 pounds a year less than the same use would have at the flat price, on a bill of about 480 pounds. Roughly two thirds of that goes with moving use to cheaper times and one third comes from the tariff itself. That split is an association, not a proven effect, because the check on 2012 failed.

To rerun it inside the container after milestone 3:

```
python -m smartmeters.bills before
python -m smartmeters.bills answer
python -m smartmeters.bills charts
```

## 1. What did households pay each way?

**Why.** A share of use is not money. A household cares what the year costs.

**What I did.** I took households with at least 95 percent of the half-hours of 2013 (4,034 Std and 1,032 ToU), priced all their readings both ways and scaled to a full year. Saving means flat cost less changing-price cost. These are energy costs at listed prices: no standing charge, VAT or safety net.

**What I found** (`results/m4_yearly_bills.csv`, labels aligned as in milestone 3).

| Pounds a year | Std | ToU |
|---|---|---|
| Flat cost, mean (median) | 532.9 (437.9) | 489.1 (410.9) |
| Changing-price cost, mean (median) | 524.8 (434.6) | 474.6 (399.1) |
| Saving, mean (median) | 8.1 (5.4) | 14.4 (10.5) |
| Households that pay less | 74 percent | 86 percent |
| Saving, 5th to 95th percentile | -13.2 to 35.8 | -6.3 to 49.9 |

![How the yearly saving is spread](figures/m4_saving_spread.svg)

**What I understand.** The changing tariff is cheaper on average even for households that never saw it: the Std group would have saved 8 pounds a year without changing anything. About a quarter of them would have paid more, and one in twenty would have paid at least 13 pounds more. The price group did better on both counts. The trial report says 95 percent of price-group households saved; I get 86 percent. I do not know how theirs was computed, and I changed nothing to move mine towards it. On all households of the milestone 3 sample the figures are close to these (Std 75 percent, ToU 86 percent).

## 2. Did the two groups' savings move together before the prices?

**Why.** To say how much of the saving came from behaviour, I need to know that without the prices the two groups' savings would have changed alike.

**What I did.** For 2012 I priced every day as if the 2013 schedule had applied (each half-hour takes the label of the same clock time 364 days later), and ran the month-by-month check of milestone 3 on the saving per day. I committed the result before splitting any 2013 saving.

**What I found.** The joint test rejects for all four label alignments (p between 0.0006 and 0.0033, `results/m4_before_summary.json`). The gap between the groups moves by up to about 2p a day around December (`results/m4_before_monthly.csv`). The saving itself swings widely from month to month, for the Std group from -14p to +20p a day, because the months have very different shares of High-price hours.

**What I understand.** By the rule I had written, the split below is an association. A likely reason for the failed check is that the two groups use electricity at different times of day, so each month's mix of prices treats them differently, but I have not tested that. The gaps are about as large as the figure I am trying to measure.

## 3. Where did the price group's saving come from?

**Why.** Some of it needs no effort: the tariff is cheaper on average. Only the rest can come from changed habits.

**What I did.** For the households and complete days of milestone 3 (3,918 Std and 1,004 ToU), the total is the ToU group's mean saving per day in 2013. The part that goes with moving use is the milestone 3 model (household and date effects) with the saving as the outcome. The part from the tariff is the total less that.

**What I found** (`results/m4_split.csv`), in pounds a year per household.

| Labels | Total saving | From moving use (95 percent interval) | From the tariff |
|---|---|---|---|
| Chosen alignment | 13.40 | 8.83 (7.54 to 10.11) | 4.57 |
| As written | 12.46 | 7.89 (6.67 to 9.10) | 4.57 |
| Half an hour later | 12.39 | 7.94 (6.72 to 9.15) | 4.45 |
| Half an hour earlier | 13.87 | 8.16 (6.92 to 9.39) | 5.71 |

Separately, and not part of the total: the 2.6 percent fall in use that milestone 3 found is worth about 12.8 pounds a year at the flat price (5.4 to 20.1). Milestone 3 calls that fall small and uncertain.

![What price-group households saved](figures/m4_split.svg)

**What I understand.** About 8 to 9 pounds goes with using electricity at cheaper times. That figure depends on what it is compared with. Set against what the Std group would have saved without changing (7.68 pounds), the price group's total is only 5.7 pounds higher. A rough check by hand, pricing milestone 3's changes in High and Low use, gives 1.9 to 2.2p a day against 2.4p from the model. So I read the part from changed habits as somewhere between 6 and 9 pounds a year: real money, but small against a bill of about 480 pounds.

## What this does not show

- What anyone actually paid. A safety net meant no household paid more than on the old tariff, and standing charges and VAT are left out.
- Cause. Households chose their group, and the 2012 check on savings failed.
- What another price schedule would do. These bills belong to the 2013 schedule; a different mix of High and Low hours would move them.
- The time zone of the readings is still unknown, so the split is shown four ways.
- Who saved because they responded. That is the question of milestones 5 and 6.
