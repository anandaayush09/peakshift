# Analysis plan

Written on 2026-12-21, before any 2013 result was compared between the two groups. Later changes are listed under "Deviations" with a date and a reason.

## Question

Did the 2013 dynamic time-of-use (dToU) prices in the Low Carbon London trial change when and how much households used electricity? What would that have done to their bills? Which households responded most?

## Groups and a caution

The ToU group (`stdorToU` = ToU) paid High 67.20p, Low 3.99p or Normal 11.76p per kWh, depending on the half-hour. The Std group paid a flat 14.228p. Households chose to join the ToU group, so the groups were not assigned at random. Every comparison below describes volunteers against non-volunteers. A causal reading rests on one assumption, parallel trends: without the new prices, both groups would have moved alike from 2012 to 2013. I test it where I can and I name selection as a limitation.

## Windows

- Pre-period: 2012. Trial year: 2013. Readings after 2013 are not used in the main estimate.
- Price band per half-hour comes from `Tariffs.xlsx` (High, Low, Normal labels for every half-hour of 2013).
- The timestamp convention (GMT or local time) is checked in the data audit before any band join is trusted. A different convention than the one assumed is recorded as a dated deviation.

## Outcomes

1. kWh per half-hour.
2. Daily kWh per household.
3. Share of daily kWh used in High half-hours.
4. Share of daily kWh used in Low half-hours.

Outcome 1 is the headline. Outcomes 2 to 4 are supporting and are reported with their intervals, not ranked by p-value.

## Main model (milestone 3)

1. Event-study plot of the monthly gap between groups before 2013, shown first. The pre-period coefficients are also tested jointly at the 5 percent level. If that test rejects, the result is labelled an association, not an effect.
2. Difference-in-differences, 2012 against 2013, with household and date fixed effects and standard errors clustered by household.

Secondary check: during High and Low half-hours, compare ToU against Std at the same clock times, relative to the same clock times on non-event days.

## Exclusions, fixed now

- Households with fewer than 90 days of readings in 2012 or in 2013.
  - The 2013 rule uses information from after the prices started, and a ToU household that left the trial early could be dropped by it. I report how many households each group loses under the 2013 rule, and I rerun the main model without that rule as a check.
- Null kWh values and exact duplicate rows. Both are counted and reported, not hidden.
- Anything else found in the data audit (milestone 2) is added to "Deviations" before it is applied.

## Decision rule for the design

Difference-in-differences needs enough ToU households with a usable 2012. Rule written before the check: if fewer than 300 ToU households have at least 90 days of 2012 readings, the main design becomes the within-2013 event-window comparison and difference-in-differences becomes a secondary check. A first look at the file counted 1,026 ToU households with at least 90 days of 2012 readings. The rule is met and difference-in-differences stays the main design.

## Bills (milestone 4)

Each household's 2013 consumption priced at the dToU schedule against 14.228p flat, for both groups. Real bills had a safety net (no one paid more than on the old tariff), so this is what households would have paid at listed prices, not what they paid.

## Responders (milestones 5 and 6)

- Target: for ToU households only, the change in mean kWh in High half-hours in 2013, against the same clock times on non-event days in 2013. Std households were never exposed to High prices, so they are not part of this model. Milestone 5 may refine the definition, but only as a dated deviation.
- Features: pre-2013 readings only. Each feature gets a written check that it was available before the target period.
- Split by household, so no household is in both training and test data. A dummy baseline and a simple rule ("share of use in the evening peak") come before any model.
- Several random seeds, reported as mean and spread. Test data is touched once.

## Milestone 1 comparison

Milestone 1 reports the mean kWh per half-hour in 2013 by group and price band. It is descriptive only. It does not remove the difference between volunteers and non-volunteers and I will not call it an effect.

## Timestamp check (milestone 2)

Written on 2026-12-22, before the test below was run. What I had already seen: the readings have 48 half-hours on every day, including 31 March and 27 October 2013, and `Tariffs.xlsx` has exactly 17,520 rows. The labels come in three-hour blocks that start at 23:00, 02:00, 05:00, 08:00, 11:00, 14:00, 17:00 and 20:00 as written, in every month. I had not yet compared any group with the labels moved.

**Question.** Do the readings and the High, Low and Normal labels use the same clock? If the readings are UTC and the labels are London time, every label from April to October is one hour (two half-hours) off.

**Data.** The 2013 group profile from milestone 1: kWh sums and reading counts by group, date, half-hour and band, with no household in it.

**Test.**
1. For every half-hour t, let r(t) be the mean kWh of the ToU group divided by the mean kWh of the Std group. The Std group never saw the prices, so it takes out the time of day and the weather.
2. For each shift s from -4 to +4 half-hours, give t the label that the file has at t + s half-hours. Let High(s) be the mean of r(t) over the half-hours labelled High, and Low(s) the same for Low.
3. The right alignment should have the lowest High(s) and the highest Low(s), because ToU households use less when the price is high and more when it is low.
4. Do this separately for winter (1 January to 30 March and 28 October to 31 December) and summer (1 April to 26 October). The two days when the clocks changed are left out.
5. Each gap, such as High(s) minus High(0), gets a 95 percent interval from 2,000 resamples of whole days.

**Decision, fixed now.**
- The clocks agree as written if, in both seasons, no shift has a High(s) below High(0) with an interval for the gap that excludes zero.
- If in winter shift 0 is the best but in summer another shift s has High(s) below High(0) with an interval that excludes zero, the summer labels are offset by s half-hours (s = +2 means the labels are London time and the readings are UTC). From then on the join adds that shift for the summer dates, and I record it under "Deviations" with the date.
- Anything else, such as winter not at 0, a flat curve, or High and Low disagreeing, is reported as unresolved. I then do not trust any result by band until it is resolved.

**Second look, readings only.** For the Std group, I compare the average daily profile of winter (December to February) with summer (June to August) over 05:00 to 10:00 and report the shift that makes them most alike. A shift of 0 fits readings in London time and a shift near -2 fits readings in UTC. This is a clue about the readings, not the decision above.

## Deviations

- **2026-12-22, timestamp convention.** The check above came out **unresolved** under the rule I fixed first. In winter the best shift is -1 (30 minutes), not 0, for both High and Low, and the intervals exclude zero. In summer the best shift is +1. Results are in `results/m2_clock_test.csv` and `results/m2_clock_test.json`.
  - What I looked at after seeing that, and which is not part of the rule (`results/m2_clock_by_month.csv`): the best shift is -1 in January to March, +1 in April to October and -1 in November. In the fortnight before 27 October it is +1 and in the fortnight after it is -1. The readings-only check gives a lag of -2 half-hours. December has too little contrast to say (its best shift jumps to -4), and the fortnight after 31 March has no High or Low half-hours.
  - A reading that fits all of it: the readings are in UTC and the labels are in London time, which differ by two half-hours in summer, and a reading is stamped at the end of its half-hour while a label is stamped at its start, which is one half-hour. The one half-hour part could also be households reacting late to a price. I cannot tell the two apart from the data, and I have not checked the data set's documentation.
  - From now on a reading is joined to the label at its London local time minus 30 minutes. Milestone 3 repeats its main result with the labels as written and with the alignment moved by one half-hour either way. The alignment was chosen from 2013 data that also holds the outcome, so it can only make the response to High and Low look a little larger, and I say so wherever I use it.
  - Until a result is rerun with this alignment, every number by band that uses the labels as written (milestone 1) is as written, not aligned.
- **2026-12-23, what the data audit changes.** Details and numbers are in `docs/data_audit.md`. Nothing below is applied before it is listed here.
  - **Rows removed.** Null kWh values and rows off the half-hour grid are the same 5,560 rows. The plan already removes null values, so no count changes. The 12 removed in 2013 are among them.
  - **No cap on kWh, no zeros removed.** The largest reading is 10.76 kWh, under the 11.5 kWh a 100 A supply allows in half an hour. Zero is a possible reading (2,002,920 of them, 1.19 percent), so it stays.
  - **What "90 days" means.** At least 4,320 readings (90 times 48) after null values and repeats are removed, in 2012 and in 2013. Under this rule 3,917 of 4,411 Std households and 1,004 of 1,117 ToU households with 2013 readings remain.
  - **Sensitivity runs added for milestone 3**, each reported next to the main result: (a) without the 26 households whose readings are more than half zero; (b) only households with at least 180 days of readings in 2012 (8,640 readings), because households joined all through 2012 and many have a short before period; (c) the 2013 half of the 90-day rule dropped, as already planned.
  - **The event study shows how many households contribute in each month**, since the 2012 sample grows from 63 Std and 13 ToU households on 30 November 2011 to 4,403 and 1,116 on 31 October 2012.
  - **No missing readings are filled in.** The models use the readings that exist.
  - **Weighting.** The ratio of ToU to Std mean use differs by at most 0.003 between weighting by readings and weighting by households, so the choice does not change the headline. Both are reported in milestone 3.
- **2026-12-24, rules fixed before milestone 3 compares 2012 with 2013.** No 2012 against 2013 comparison between the groups had been looked at when this was written.
  - **What the sources say about time.** The data set page and the trial report (UK Power Networks, close-down report) give no time zone and do not say whether a stamp marks the start or the end of a half-hour. The alignment above stays a choice made from the data. The report does say that price changes were announced at 08:00 the day before.
  - **A day** is the London date of the reading's time minus 30 minutes, reading the stamps as UTC. 2012 and 2013 mean these days. The same days are used for every label version; only the High, Low or Normal label moves.
  - **Sample.** At least 4,320 readings in 2012 and in 2013, as above.
  - **Headline.** Outcome: a household's mean kWh per half-hour on a day, weighted by its number of readings. Model: household effects, date effects and one term for ToU in 2013. This gives the same estimate and clustered error as one row per half-hour, because the term only changes by household and date.
  - **Percent.** The estimate divided by the ToU mean in 2013 minus the estimate, which is what ToU use would have been.
  - **Daily kWh and the High and Low shares** use days with exactly 48 readings, and leave out the two days the clocks change. A share is not defined on a day with no use.
  - **High and Low in 2012.** Each 2012 half-hour gets the label of the same clock time 364 days later, which is the same weekday. 1 and 2 January 2012 have no such day in 2013 and drop out of the shares.
  - **Event study.** ToU times month, with December 2012 as the reference month. The joint test covers January to November 2012 and is run on 2012 alone.
  - **Same-season check.** The headline model with household by calendar month effects, keeping household months that exist in both years. It disagrees with the headline if the sign differs or if the headline estimate is outside its 95 percent interval. If they disagree I report the headline as uncertain.
  - **Within 2013.** For each household, mean kWh in High half-hours minus mean kWh in Normal half-hours at the same clock time in the same month, weighted by the number of High readings; the same for Low. Then ToU households against Std households. Low and High moves can also shift use into nearby Normal half-hours, so this is not a net saving.
  - **Reruns beside the headline:** same-season; without households whose readings are more than half zero; only households with at least 8,640 readings in 2012; without the 2013 half of the 90-day rule; every household weighted equally. The High and Low results are also shown with the labels as written and moved one half-hour either way.

- **2026-12-24, rules fixed before any bill is computed (milestone 4).**
  - **What I already know.** From milestone 1, with the labels as written: at the changing prices Std households would have paid about 1.5 percent less without doing anything, and ToU households 2.7 percent less. From milestone 3: ToU households moved use out of High half-hours into Low ones, and used a little less (uncertain). The trial report says 95 percent of price-group households saved. So the results below are not blind.
  - **Bills.** Flat cost is kWh times 14.228p. Changing-price cost is High kWh times 67.20p plus Low kWh times 3.99p plus all other kWh times 11.76p. Saving is flat cost less changing-price cost. Half-hours with no label, which happen only at the edges of a year, count as Normal. Prices are as listed. Standing charges, VAT and the safety net are left out (I found no mention of the first two in the trial report's text).
  - **Splitting the saving.** Households and days are those of milestone 3: at least 4,320 readings in 2012 and in 2013, days with all 48 readings and a label for each, without the two days a year when the clocks change. The total is the average saving per day of ToU households in 2013. The part from moving use is the milestone 3 model (household effects, date effects, one term for ToU in 2013) with saving in pence per day as the outcome; 2012 days take the labels of the same clock time 364 days later. The part from the tariff itself is the total less that. Using less also changes the saving a little; that sits inside the first part. What using less itself was worth (milestone 3's change in daily kWh at 14.228p) is shown apart and is not part of the saving.
  - **Check before the split.** Saving per day, ToU times month in 2012 with December as the reference, joint test January to November at 5 percent, on 2012 alone. It is run and committed before the split. If it rejects, the split is called an association.
  - **Yearly bills.** Households with at least 16,644 readings in 2013 (95 percent of 17,520), with no 2012 rule. A yearly figure is the cost of all their 2013 readings times 17,520 over the number of readings. For both groups: average and median bill both ways, share of households paying less, and the 5th, 25th, 50th, 75th and 95th percentile of the saving. Also shown for the milestone 3 sample.
  - **Labels.** Everything is computed under all four alignments.
- **2026-12-24, rules fixed before any household's response is looked at (milestone 5).**
  - **What I already know.** From milestone 3: against the flat-price group, ToU households used about 0.0146 kWh per half-hour less than usual in High half-hours. Counted today, with no response looked at: every household in the sample has readings from October 2012 (the fewest has 3,695 of about 4,418). A published study of this trial (Schofield et al. 2016) reports 41 percent of households responding on purpose, by another method.
  - **Households.** Those of milestone 3: at least 4,320 readings in 2012 and in 2013.
  - **Test households, sealed.** 251 of the 1,004 ToU households, drawn once with a fixed seed from the sorted identifiers. Milestone 5 does not use them. They are used once, at the end of milestone 6. Every ToU figure in milestone 5 comes from the other 753.
  - **A household's cut.** Its difference is the milestone 3 within-2013 figure for one household: mean kWh in High half-hours less mean kWh in Normal half-hours at the same clock time in the same month, weighted by the number of High readings. The cut is the flat group's average difference less the household's own, so a positive cut means less use. Subtracting the flat group is a refinement of the target above.
  - **Percent cut.** The difference divided by the household's usual use (the Normal half-hours above), again as the flat group's average less the household's own. It gets a rank score only. Households with no usual use are left out of it and counted.
  - **Inputs.** Readings of 1 October to 31 December 2012 only, the same window for every household, with a day defined as before. Both inputs are therefore known before the first changing price. Rule 1, evening share: the share of a household's kWh between 17:00 and 20:00 London time. A rerun uses 17:00 to 23:00. Rule 2, size: mean kWh per half-hour. A household that used nothing in the window gets the median share. Rule 2, the common window and the flat-group check below are additions to the first plan.
  - **Can households be told apart?** Run and committed before any rule is scored: the spread of the difference in both groups, the rank correlation between each household's cut in odd and in even months, and the share of ToU households whose cut is above the 95th percentile of the flat group's. About 5 percent is expected if nobody responded more than the flat group appears to. I call households distinguishable if that share has a 95 percent interval wholly above 5 percent. If not, I stop before scoring a rule and report that.
  - **Scores.** The rank (Spearman) correlation between a rule and the cut; the share of the total cut found in the fifth of households the rule puts first (20 percent is what random picking gives); and the root mean squared error, with the mean absolute error beside it, of a straight line on the one input against giving every household the average of the training households, in 5 folds with 5 seeds (0 to 4). Intervals come from 2,000 resamples of households.
  - **A rule works** if its rank correlation has a 95 percent interval wholly above zero (more evening use, or a bigger household, means a bigger cut) and the gap between that correlation in the ToU and in the flat group also has an interval wholly above zero. Otherwise I say that I cannot tell.
  - **Labels.** The cut is computed under all four alignments. The inputs do not depend on the price labels.
- **2026-12-24, rules fixed before any model is fitted (milestone 6).**
  - **What I already know.** The milestone 5 results on the 753 working households: rank correlation 0.13 for evening share and 0.15 for size, 27 and 32 percent of the total cut in the top fifth, and 60 percent when a household is ranked by its own cut in other months. The 251 sealed households have not been scored.
  - **Target, households, folds, scores.** As in milestone 5: the cut in kWh, the 753 working households, 5 folds with seeds 0 to 4, rank correlation as the main score, with the share of the total cut in the top fifth and the root mean squared error beside it.
  - **Inputs.** Eleven, all from readings of 1 October to 31 December 2012, so each is known before the first changing price. Clock times are London time.
    1. Size: mean kWh per half-hour.
    2. Evening share: share of kWh from 17:00 to 20:00.
    3. Night share: 00:00 to 06:00.
    4. Morning share: 06:00 to 09:00.
    5. Late share: 20:00 to 23:00.
    6. Weekend ratio: mean use at weekends over mean use on weekdays.
    7. Peak: the highest half-hour of the household's average day over its mean.
    8. Base: the lowest half-hour of its average day over its mean.
    9. December ratio: mean use in December over October.
    10. Day variation: standard deviation of daily kWh over its mean, on days with all 48 readings.
    11. Low days: share of those days with less than half the household's median day.
    An input that cannot be computed, such as a ratio to zero, gets the median of the training households.
  - **Models.** Three kinds, 11 settings in all. Ridge regression on the rank of each input among the training households, with penalty 1000, 100, 10 or 1. Random forest of 500 trees, a third of the inputs tried at each split, with at least 50, 25 or 10 households in a leaf. Gradient boosting at learning rate 0.05 with at least 20 households in a leaf: 3 or 8 leaves a tree, 50 or 150 trees.
  - **Extreme households.** For fitting only, a cut beyond the 1st or 99th percentile of the training households is pulled in to that percentile. Scores always use the real cuts.
  - **Choosing settings.** Inside each training part, by 5 inner folds and the average rank correlation over them. The household being scored never takes part in choosing. On a tie the earlier setting in the list above wins, which is the more restrained one.
  - **Score of a model.** For each seed every household is predicted by a model that did not see it, less the average of that model's training cuts, so that differences between folds do not count as skill. The score is the average over the five seeds. The error uses the full prediction.
  - **Bars.** The size rule, and a straight line on evening share and size together, fitted in the same folds.
  - **Winner.** The highest average rank correlation. If a simpler kind is within 0.01 it wins instead; simpler means ridge, then forest, then boosting.
  - **A model does better** if its lead in rank correlation over both bars has a 95 percent interval wholly above zero (2,000 resamples of households), and its rank correlation is also clearly higher than the same model reaches on flat-price households. Otherwise I say that I found no clear gain.
  - **Sealed households, once.** The winner, its settings and the comparison are committed first. Then the winner is fitted on all 753 and scored on the 251, next to both rules, the straight line and the average. A lead over both bars with an interval above zero confirms a gain; a positive lead whose interval includes zero only points the same way; anything else does not confirm it. The code refuses to do this twice, and I report what comes out.
  - **What the sample can show.** By a rough calculation the 753 can show a lead of about 0.09 in rank correlation and the 251 about 0.16. A smaller gain could be missed.
  - **Also reported for the winner:** how much of the score is lost when one input is shuffled among the held-out households; the score for the smallest, middle and largest third of households; and what the largest 5 percent of errors have in common. The comparison is repeated under the other three alignments, but the winner is chosen on the main one.
- **2026-12-24, what the what-if screen shows, fixed before it is built (milestone 7).**
  - **Question.** What would the 2013 trial prices have done to a year's energy cost for a home that was on the flat price?
  - **Homes behind it.** Flat-price households with at least 16,644 readings in 2013, as in the milestone 4 yearly bills. They never saw the changing prices.
  - **A home's saving per kWh.** The flat price less its own average price at the changing prices, from the shares of its 2013 use in High and Low half-hours.
  - **The reader's figure.** Their yearly kWh times that saving per kWh, for the middle home, with the 5th and 95th percentile across homes as the range. It is energy at listed prices only.
  - **Evening use.** A reader can say how their evening use compares. The groups are thirds of the homes by the share of use from 17:00 to 20:00 in October to December 2012, or all homes if the reader is not sure.
  - **Moving use.** A share of the reader's High use, from 0 to 100 percent, is charged at the Normal price instead. A second choice applies the change in the High and Low shares of use that milestone 3 measured for price-group households.
  - **Check.** For all homes with nothing moved, the mean and median yearly saving must equal the milestone 4 figures.
  - **Labels.** The screen shows the chosen alignment and says how far the other three move the middle figure.
  - **Added 2026-12-24, after the check first stopped the step.** Some flat-price households with enough readings used nothing in 2013. A saving per kWh does not exist for them, so they are left out of the screen's figures. The check counts them as saving nothing, as the milestone 4 bills do.
