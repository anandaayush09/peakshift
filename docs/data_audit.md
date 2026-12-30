# Data audit (milestone 2)

Can the data be trusted? This page lists what I checked, what I found and what I changed because of it. Every number comes from a file in `results/` written by the code in `src/smartmeters/`. Charts are in `docs/figures/`. What I could not check is at the end.

The data: 167,932,474 half-hourly readings (kWh) from 5,566 households, 23 November 2011 to 28 February 2014. 4,443 households paid a flat price (Std) and 1,123 paid prices that changed by the half-hour (ToU).

To rerun the checks inside the container after the first milestone has produced the Parquet files:

```
python -m smartmeters.clock
python -m smartmeters.audit
python -m smartmeters.audit daily
python -m smartmeters.weighting
python -m smartmeters.audit_report
```

## 1. Do the readings and the price labels share a clock?

**Why.** The price band of each half-hour comes from a second file. If it uses a different clock from the readings, every join still runs but pairs the wrong half-hours.

**What I did.** I wrote the test and its decision rule in `docs/analysis_plan.md` and committed it before running it. For every half-hour I divided the ToU group's mean use by the Std group's mean use. The Std group never saw the prices, so the ratio removes most of the time of day, weather and season. I then gave each half-hour the label that the file has 1, 2, 3 or 4 half-hours earlier or later and asked which shift makes the ToU households' dip in High half-hours deepest. I did it separately for winter and summer, and put a 95 percent interval on each gap from 2,000 resamples of whole days.

**What I found.** By the rule I had written, the answer is "unresolved".

| Season | High-band ratio at shift 0 | Best shift | High-band ratio at best shift | Gap (95 percent interval) |
|---|---|---|---|---|
| Winter | 0.8724 | -1 | 0.8651 | -0.0073 (-0.0100 to -0.0046) |
| Summer | 0.8688 | +1 | 0.8638 | -0.0050 (-0.0065 to -0.0035) |

Month by month (`results/m2_clock_by_month.csv`, looked at after the main result, so descriptive only) the best shift is -1 from January to March, +1 from April to October and -1 in November, so it changes where the clocks change. A look at the Std morning rise alone gives a lag of -2 half-hours between summer and winter.

![Winter](figures/m2_clock_winter.svg)
![Summer](figures/m2_clock_summer.svg)

A second clue comes from the gaps in step 4. There are 5,729 gaps of a day or more inside a month. 5,720 of them start at 00:00 and 5,717 last a whole number of days plus one half-hour step. So a missing day is the block of readings stamped 00:30 to 00:00, which is how a day looks when each reading is stamped at the end of its half-hour.

**What I understand.** A reading that fits everything is that the readings are in UTC, the labels are in London time (a gap of two half-hours in summer only), and each reading is stamped at the end of its half-hour while each label is stamped at its start (one half-hour all year). The data cannot separate that from households reacting a little late to a price. I had not read the data set's documentation for its convention. (Read later, for milestone 3: the data page and the trial report give no time zone.) I recorded the result as a dated deviation: from now on a reading is joined to the label at its London local time minus 30 minutes, and milestone 3 repeats the main result with the labels as written and moved either way. I chose the alignment on 2013 data that also holds the outcome, so it can only make the response look a little larger, and I say so wherever I use it.

## 2. Are the timestamps on the half-hour grid, and what are the null rows?

**Why.** Every later step assumes one reading per half-hour.

**What I did.** I counted, per month and group, the rows whose time is not exactly on the hour or half-hour, the rows with no kWh, and the readings in each of the 48 half-hours of the day (`results/m2_audit_summary.json`, `results/m2_audit_odd_rows.csv`).

**What I found.** All 48 half-hours of the day are present (3,493,065 to 3,613,931 rows each). 5,560 rows are off the grid, and they are exactly the 5,560 rows whose kWh is "Null". No row has both a value and an off-grid time. 5,548 of them fall in December 2012: 4,431 Std rows and 1,117 ToU rows, close to the number of households in each group, with 668 distinct times. 5,521 of them are in the 15:00 hour of 18 December, and the first is 2012-12-18 15:13:26. 26 are on 19 December and 1 on 20 December. Twelve are in 2013. None falls outside December 2012 and 2013.

**What I understand.** These are not half-hour readings. On 18 December 2012 something wrote about one such row for nearly every household within the same hour. I do not know what. Removing them, as the plan already did, loses no electricity use.

## 3. Are the values plausible?

**Why.** One wrong value can drive a mean, and a unit mistake would shift a whole group.

**What I did.** I counted negative values, zeros and values above 5, 10, 11.5 and 20 kWh in a half-hour, by group and month. The 11.5 kWh line is the most a 100 A, 230 V supply can deliver in half an hour. I took it from the supply, not from the shape of the data, so the data could not choose its own cut-off.

**What I found.** No negative value. The largest reading is 10.76 kWh (Std) and 7.57 kWh (ToU). 10,165 Std and 351 ToU readings are above 5 kWh. 13 Std readings are above 10 kWh, all from one household on four dates (`results/m2_audit_high_readings.json`). There are 2,002,920 zero readings, 1.19 percent of all rows. 3,919 households never read zero. 320 households read zero in more than 5 percent of their readings, and 26 in more than half (`results/m2_audit_household_summary.json`).

![Largest readings](figures/m2_largest_readings.svg)

**What I understand.** Nothing is impossible, so I apply no cap and I do not remove zeros. A zero could mean an empty home or a meter that did not report, and the data cannot say which. I will report a run without the 26 mostly-zero households. The 99.99th percentile that the audit also writes equals the largest reading every month, because the approximate-percentile function's default accuracy is as wide as that tail, so I do not use it.

## 4. How complete are the households?

**Why.** Missing readings can bias a mean if they are missing for a reason related to use.

**What I did.** For each household I compared the half-hours between its first and last reading with the ones it has, counting only stamps on the half-hour grid. I also found every gap of a day or more between two readings in the same month (`results/m2_audit_long_gaps.csv`). Gaps that cross a month boundary are not counted.

**What I found.** The median household is missing 0.08 percent of its span, the 99th percentile 3.7 percent, and the worst 42 percent. 136 households miss more than 1 percent, 40 more than 5 percent and 22 more than 10 percent. 5 households have no reading at all, only a row that says Null, and are left out of these figures. An earlier version of this page counted the off-grid Null rows as the start or end of a household's span, which gave 4.3 and 99.5 percent. The gap counts below still include those rows. Of 4,411 Std and 1,117 ToU households with 2013 readings, 4,034 and 1,032 have at least 95 percent of the 17,520 half-hours of 2013. Almost all long gaps are whole days (see step 1). They cluster in episodes where many households lose a day at once: June 2012 has 2,030 long gaps across 1,503 households, December 2012 has 505 across 478 and January 2014 has 730 across 625. Other months have between 0 and 356.

![Missing share](figures/m2_missing_share.svg)

**What I understand.** Most households are almost complete, and the missing data come as whole days, which look like failed uploads that hit many households together. That is not a pattern that depends on the household's own use, but I cannot prove it. I do not fill in missing readings. The models use the readings that exist.

## 5. Who is in which group, and when did they join?

**Why.** A before-and-after comparison needs the same households before and after.

**What I did.** I checked whether any household appears in both groups, and counted the households that have a reading on each date (`results/m2_audit_daily.csv`).

**What I found.** No household changes group (0 of 5,566). The sample was built up through 2012: 63 Std and 13 ToU households had a reading on 30 November 2011, 3,374 and 835 on 30 June 2012, and 4,403 and 1,116 on 31 October 2012. It then fell slowly: 4,402 and 1,111 on 1 January 2013, and 3,961 and 1,026 on 28 February 2014.

![Households by date](figures/m2_households_by_date.svg)

**What I understand.** The year before the new prices is not a steady group. Most households are present for only part of 2012. A plain comparison of 2012 with 2013 would compare different households at different times of the year. The event study will show how many households contribute in each month, and the main model gives each household its own baseline.

## 6. Does the weighting matter, and what do the exclusion rules cost?

**Why.** Milestone 1's mean gives a household with more readings more weight, and I had not checked how much that matters. The plan also drops households with less than 90 days of readings in 2012 or 2013, and I had not counted how many.

**What I did.** I computed each group's mean by band two ways, by total kWh over total readings and as the average of each household's own mean (`results/m2_weighting_check.csv`). I counted, per group, the households with at least 4,320 readings (90 times 48) in 2012 and in 2013 (`results/m2_exclusion_counts.json`).

**What I found.** The first kind of mean equals the milestone 1 table exactly. The ratio of ToU to Std use is 0.8746 against 0.8737 in the High band, 0.9661 against 0.9657 in Low and 0.9148 against 0.9122 in Normal. 3,917 of 4,411 Std households and 1,004 of 1,117 ToU households have enough readings in both years, so the rule removes 494 (11.2 percent) and 113 (10.1 percent). A further 119 Std and 15 ToU households have enough in 2012 but not in 2013.

**What I understand.** The weighting does not change the picture, so I use the simpler total-over-total mean and report the other beside it. The rule removes about the same share of each group, but the 2013 half of it can remove households that left early, so milestone 3 also runs without it.

## What I changed in the plan

The dated entries are under "Deviations" in `docs/analysis_plan.md`: the timestamp alignment, the sensitivity runs, the meaning of "90 days", the readings I remove and the ones I keep.

## What I did not check

- The data set's own documentation for the timestamp convention. (Read later, for milestone 3: the data page and the trial report give no time zone.)
- Why 5,521 null rows appear within one hour on 18 December 2012, and why whole days go missing together in June 2012 and January 2014.
- Whether the household with the 13 readings above 10 kWh has a fault, a business or a large heating load.
- Gaps that cross a month boundary, and whether missing days depend on the household's own use.
- Household details outside the readings file, such as home size, since I have not loaded them.
