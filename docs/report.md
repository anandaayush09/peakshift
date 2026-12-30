# Did changing electricity prices change what London households did?

The whole study in one place. Each milestone has a short entry here and a fuller page where there is one. Every number comes from a file in `results/` written by the code in `src/smartmeters/`, or from the pages linked.

## Summary

In 2013 about 1,100 households in the Low Carbon London trial had electricity prices set by the half-hour: High 67.20p, Low 3.99p, Normal 11.76p per kWh, announced a day ahead. The others paid a flat 14.228p. I compared the two groups, and each household with itself the year before.

- **Timing changed.** Measured against flat-price households, when the price was High, price-group households used about 0.015 kWh less per half-hour than usual for that time of day, and about 0.013 more when it was Low.
- **Total use fell a little,** by about 2.6 percent. This is small and not settled.
- **Their use cost less** at listed prices: about 13 pounds a year less than the same use at the flat price, about two thirds of it going with moving use and one third from the tariff itself.
- **Who responded** differs a lot between households, and little known beforehand picks them out. Size helps most.
- **The households volunteered,** so none of this shows that the same prices would do the same to anyone.

## The data

[SmartMeter Energy Consumption Data in London Households](https://data.london.gov.uk/dataset/smartmeter-energy-consumption-data-in-london-households-vqm0d), UK Power Networks, CC BY 4.0: 167,932,474 half-hourly readings from 5,566 households, November 2011 to February 2014, of which 1,123 had the changing price. More in the [data card](data_card.md). The plan for the comparisons was written before I made them: [analysis_plan.md](analysis_plan.md).

## The first version

Before any careful method, the raw file was run to one table of 2013 means by group and price band, and a first Power BI page.

```mermaid
flowchart LR
    zip[LCL-FullData.zip] --> ingest[ingest: Parquet by month]
    ingest --> compare[compare: mean by group and band]
    tariffs[Tariffs.xlsx] --> compare
    compare --> export[export: star schema]
    export --> report[Power BI page]
```

Its table of 2013 means is under milestone 1. The price group used less in every band, which by itself says nothing about the prices: the households chose their tariff. Most of the later work is about separating the two.

## Milestone 1: does a simple comparison run end to end?

**Why.** To test that the data could really be read and joined on one laptop before building on it.

**What I did.** Converted the CSV to Parquet with Spark, joined the price labels, and compared group means, with a pandas rebuild of one month as a second check.

**What I found.** It runs. The Parquet copy is 5.9 percent of the CSV's size with the same row count, and the pandas month matched.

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

**What I understand.** The plain gap answers the wrong question, but it was the baseline everything later had to explain.

## Milestone 2: can the data be trusted?

**Why.** A wrong clock or a broken meter would move every later number.

**What I did.** Tested how the readings line up with the price labels, looked for impossible values, gaps and changes of group. Full page: [data_audit.md](data_audit.md).

**What I found.**

- **The clock.** The readings and the High, Low and Normal labels are not on exactly the same clock. Moving the labels by half an hour gives the deepest drop in ToU use in High half-hours, in one direction in winter and the other in summer, and the best shift changes where the clocks change. By the rule I wrote before running the test, the result is "unresolved". I do not know the cause. A reading that fits is that the readings are in UTC, the labels are in London time, and the readings are stamped at the end of the half-hour. I later read the data page and the trial report; neither gives a time zone. From now on I join with that alignment and repeat the main result with the labels as written. The change is recorded in the plan.
- **Null rows.** 5,560 rows are not readings: they have no kWh, and they are the only rows off the half-hour grid. 5,548 of them are in December 2012.
- **Values.** No value is negative. The largest is 10.76 kWh in half an hour, under the 11.5 kWh that a 100 A supply allows. 2,002,920 readings (1.19 percent) are zero.
- **Gaps.** Most households are almost complete (median 0.08 percent missing). Missing readings come as whole days, in bursts such as June 2012 and January 2014.
- **Who and when.** No household changes group. Households joined through 2012: 63 Std and 13 ToU households had a reading on 30 November 2011, and 4,403 and 1,116 on 31 October 2012. The year before the prices is therefore not a steady group.
- **What the rules cost.** Requiring 90 days of readings in 2012 and in 2013 keeps 3,917 of 4,411 Std and 1,004 of 1,117 ToU households. Weighting by readings or by households changes the ToU to Std ratio by at most 0.003.

![Households with a reading, by date](figures/m2_households_by_date.svg)

**What I understand.** I read the stamps as UTC marking the end of each half-hour, recorded that as a change to the plan, and show the main price results under four ways of lining up the labels.

## Milestone 3: did usage change?

**Why.** The first question of the study.

**What I did.** A difference-in-differences: each household against itself, 2012 to 2013, price group against flat group (3,918 flat-price and 1,004 price-group households), with errors clustered by household. Before that I checked the groups moved together in 2012. A second comparison stays inside 2013. Full page: [usage_change.md](usage_change.md).

**What I found.**

- **Before the prices.** Month by month in 2012 the joint test does not reject that the two groups moved together (p = 0.18). The test is not sharp.
- **Total use.** Price-group households used 0.0052 kWh less per half-hour than they otherwise would have (95 percent interval 0.0023 to 0.0082), about 2.6 percent. Five reruns agree in sign and size. The gap between the groups moves by itself by more than this within 2012, so I read it as small and likely, not settled.
- **Timing.** Their share of use fell by 0.31 points in High half-hours and rose by 0.40 points in Low ones. Inside 2013 alone they used 0.0146 kWh less than usual for that clock time in High half-hours and 0.0127 more in Low ones, both measured against flat-price households. The direction is the same under all four ways of lining up the price labels.

This rests on the two groups moving alike without the prices, and households chose their group.

![The gap between the groups, month by month](figures/m3_monthly_gap.svg)

**What I understand.** The shift in timing is clear and does not depend on 2012. The fall in total is smaller than how much the gap between the groups moves by itself, so I call it likely and not settled.

## Milestone 4: what happened to bills?

**Why.** A share of use is not money.

**What I did.** Priced every household's readings both ways and split the price group's saving into the part that goes with moving use and the part the tariff gives anyone. Full page: [bills.md](bills.md).

**What I found.**

- **Yearly cost.** At listed prices a price-group household saved 14 pounds a year on average (median 10) on a bill of about 480, and 86 percent of them paid less. The flat-price group, which never saw the prices, would have saved 8 pounds without changing anything, and about a quarter of it would have paid more.
- **Why they saved.** On the milestone 3 households the price group's 13.4 pounds splits into about 8.8 that goes with moving use to cheaper times and 4.6 from the tariff itself. The 2012 check for this split failed, so it is an association. Compared with the flat group instead, the part from habits is about 6 pounds. The 13.4 averages over complete days, so it is a little under the 14 above, which averages each household's year.
- **Not paid amounts.** A safety net meant nobody paid more than on the old tariff. Standing charges and VAT are left out.

![What price-group households saved](figures/m4_split.svg)

**What I understand.** The saving is real money and small against a bill of about 480 pounds. The split failed its 2012 check, so it is an association.

## Milestone 5: what can a simple rule say about who responds?

**Why.** If some households respond much more than others, an offer could be aimed.

**What I did.** Measured each household's own cut at High times, checked that differences are more than noise, then ranked households by two facts from late 2012. A quarter of the price group was set aside unseen. Full page: [responders.md](responders.md).

**What I found.**

- **Households differ.** 23 percent cut more than 95 percent of flat-price households appear to, and a household's cut in odd months agrees with its cut in even months (rank correlation 0.40, against 0.01 in the flat group).
- **Simple rules find a little.** Picking the fifth with the highest evening share finds 27 percent of the total cut, and the biggest fifth finds 32 percent, against 20 percent at random. Ranking households by their own response in other months finds 60 percent.
- **Size is not the same as response.** Bigger households cut more kWh, and I see no sign that they cut a bigger share of their use.
- **A quarter is held back.** 251 price-group households are not used yet, to test milestone 6.

![How much of the total cut a ranking finds](figures/m5_picked.svg)

**What I understand.** Households differ and the difference is steady, but simple facts find only a small part of it.

## Milestone 6: do models do better than that rule?

**Why.** More of the same readings might say more than two numbers.

**What I did.** Ridge regression, a random forest and gradient boosting on eleven habits from late 2012, with settings chosen inside folds, then one score on the households set aside. Full page: [models.md](models.md); [model card](model_card.md).

**What I found.**

- **Not clearly.** A random forest scored highest: a rank correlation of 0.18 with the cut, against 0.15 for size and 0.17 for a straight line on both rules. Its leads of 0.031 and 0.011 have intervals that include zero.
- **The sealed households agree.** On 251 households scored once, the forest reached 0.27, size 0.28 and the line 0.27.
- **Size does most of the work.** Without it the forest's score falls by 0.080. The largest errors are big households that cut far more than predicted.

![How well each method ranks households](figures/m6_compare.svg)

**What I understand.** Not clearly better. A straight line on two numbers does about as well and can be explained.

## Milestone 7: can a reader try a what-if on their own bill?

**Why.** An average saving says little about one home.

**What I did.** A one-page app puts a yearly figure in kWh through the use patterns of 4,032 flat-price households. Full page: [what_if.md](what_if.md).

**What I found.**

- **Without changing anything,** the middle home using 3,100 kWh a year would have saved 6 pounds; 9 in 10 homes fall between paying 13 pounds more and 23 less.
- **Timing matters.** Among homes with more evening use than most, only 47 percent would have paid less. Moving a tenth of their expensive-time use raises that to 84 percent.
- **Limits.** 2013 prices, energy only, flat-price homes of one trial. Not advice.

![The what-if app](figures/m7_screen.jpg)

**What I understand.** Timing decides who gains.

## Milestone 8: is it tested, checked and runnable by someone else?

**Why.** Until then only I had run it.

**What I did.** A demo that runs the real steps on made-up households with a planted response, type, licence and package checks set up to run on every push (they have not run on GitHub yet), and documents on [architecture](architecture.md), the [data](data_card.md) and [hosting](hosting.md).

**What I found.** From a fresh clone the demo agreed with what was planted on every check. It takes about half an hour on my laptop, far longer than I aimed for.

**What I understand.** The demo shows that the steps work; it says nothing about London.

## Milestone 9: can a non-technical reader see the answer?

**Why.** The people who would decide on such a tariff will not read code.

**What I did.** Five Power BI pages, one question each, drawn only from tables the code exports, with the day in London time. I opened the project in Power BI Desktop, refreshed it, tried both filters and saved the pages as pictures and a PDF. Full page: [dashboard.md](dashboard.md).

**What I found.**

- The first page gives the answer in three figures with the caution beside them.
- The check against Python says "match" in all six group and price band rows.
- The season moves the evening peak: 19:00 over the whole year, and in July 21:30 for the flat price and 22:00 for the changing price.
- Tests of the files passed while the screen was still wrong. Charts printed field names as subtitles, a table hid its last row behind a scroll bar, and the day chart was drawn from an old copy of the data.

![Page 1 of the report](figures/m9_1_answer.png)

**What I understand.** Showing how sure each figure is takes as much room as the figures, and a report has to be looked at, not only tested. I have not yet shown it to someone who does not know the project.

## Final results

| Question | Answer | How sure |
|---|---|---|
| Did use move out of expensive times? | Yes: about 0.015 kWh less per half-hour when High, about 0.013 more when Low, against flat-price homes | Clear, under every way of lining up the labels |
| Did total use fall? | By about 2.6 percent | Likely, not settled |
| What happened to bills? | About 13 pounds a year cheaper than the same use at the flat price | At listed prices; the split between habits and tariff is an association |
| Who responded most? | Differs a lot; bigger homes cut more kWh | Households differ: clear. Picking them beforehand: weak |
| Would it work for anyone? | Not known | The households volunteered |

## Conclusion

For households that chose it, a price that changes by the half-hour moved some use from expensive to cheap times, and at listed prices their use cost a little less than it would have at the flat price. Someone deciding whether to offer such prices should expect a modest shift from volunteers, should not expect to pick in advance who will respond, and should not read these figures as what would happen if households were moved onto the tariff without asking. To learn that needs a trial that assigns the price at random, or makes it the default.

## How the work was checked

- The comparisons were written down before they were run, and the 2012 checks were committed before the 2013 results.
- One month of the 2013 table was rebuilt with pandas and compared with Spark.
- The households set aside for the models were scored once; the step refuses to run again.
- Tests cover the steps, and check the numbers in the README, in this report and on the Power BI pages against the result files.
- The demo plants a known response and checks that the steps find it, and finds none when none is planted.

The limits and what I would do next are in [LIMITATIONS_AND_FUTURE_SCOPE.md](../LIMITATIONS_AND_FUTURE_SCOPE.md). Sources are in the [literature review](literature_review.md).
