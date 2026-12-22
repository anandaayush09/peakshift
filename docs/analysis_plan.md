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

## Deviations

None yet.
