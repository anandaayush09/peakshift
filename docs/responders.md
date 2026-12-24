# What can a simple rule say about who responds? (milestone 5)

Milestone 3 found that the price group, on average, used less when the price was High. This page asks which households did that, and whether something known before the prices started could have picked them out. Every number comes from a file in `results/` written by the code in `src/smartmeters/`. The rules were written in [analysis_plan.md](analysis_plan.md) before any household's response was looked at.

The short answer: households do differ, and the difference is a steady one. But two simple facts from late 2012, how much of its use a household has in the evening and how much it uses at all, find only a small part of it.

To rerun it inside the container after milestone 3:

```
python -m smartmeters.home_profile
python -m smartmeters.responders check
python -m smartmeters.responders rules
python -m smartmeters.responders charts
```

## 1. How do I measure one household's response?

**Why.** A household's use on a High day also depends on the weather and on habits. The measure has to take out as much of that as it can.

**What I did.** For each household I took its mean use in High half-hours less its mean use in Normal half-hours at the same clock time in the same month of 2013. Then I took the flat-price group's average of the same figure and subtracted the household's own. I call that the household's cut: a positive number means it used less than usual when the price was High, after allowing for what the flat group did.

A quarter of the price-group households (251) are sealed away. I will use them once, at the end of milestone 6, to test the final comparison. Every price-group figure here comes from the other 753.

**What I found.** Over all 1,004 price-group households the average cut is 0.0146 kWh per half-hour, the same as milestone 3 (`results/m5_spread.json`).

## 2. Can households be told apart at all?

**Why.** One household's figure is noisy. If the differences between households are only noise, no rule can predict them.

**What I did.** I asked two things before scoring any rule. How many price-group households cut more than 95 percent of flat-price households appear to? About 5 percent would be expected if nobody responded more than the flat group seems to. And does a household's cut in odd months agree with its cut in even months?

**What I found** (`results/m5_spread.json`).

- 23 percent of price-group households are above the flat group's 95th percentile (95 percent interval 19 to 26).
- The rank correlation between odd and even months is 0.40 in the price group (0.32 to 0.47) and 0.01 in the flat group (-0.03 to 0.04). A rank correlation is 0 when two orderings have nothing to do with each other and 1 when they are the same.
- A published study of this trial reports that 41 percent of households responded on purpose. It used a different method, so the two figures are not comparable.

**What I understand.** The response is real and it belongs to the household: whoever cut more in the odd months tended to cut more in the even ones. Because a single year is noisy, even a perfect rule could only reach a rank correlation of roughly 0.75.

## 3. Does a simple rule pick out who responds?

**Why.** Anything more complicated has to do better than something a person could say in one sentence.

**What I did.** Two rules, each using only 1 October to 31 December 2012: the share of a household's use between 17:00 and 20:00, and its size (mean use per half-hour). I ranked households by each and compared the order with their cuts in 2013. A rule counts as working if that rank correlation is above zero and also clearly higher than the same correlation in the flat group.

**What I found** (`results/m5_rules.csv`), 753 price-group households.

| | Evening share | Size |
|---|---|---|
| Rank correlation with the cut (95 percent interval) | 0.13 (0.06 to 0.20) | 0.15 (0.07 to 0.22) |
| The same in the flat group | 0.04 | -0.08 |
| Share of the total cut in the top fifth (random is 20) | 27 percent (21 to 35) | 32 percent (23 to 41) |
| Error of a straight line, against guessing the average | 0.7 percent lower | 0.6 percent lower |
| Rank correlation with the cut as a share of usual use | 0.10 | -0.03 |
| Works by my rule | yes, in 3 of 4 label alignments | yes, in all 4 |

By fifth of evening share, the price group's average cut is 0.008 kWh per half-hour in the lowest fifth and 0.020 in the highest, with a dip in the middle (`results/m5_by_fifth.csv`).

![Cut by fifth of evening share](figures/m5_by_fifth.svg)

A rerun of the evening rule with 17:00 to 23:00 is weaker (rank correlation 0.09, top fifth 24 percent) and passes in only 2 of 4 alignments.

**What I understand.**

- Both rules pass, and both are weak. Knowing either one barely changes the guess for one household.
- Size works only in kWh. Bigger households cut more kWh because they use more; they do not cut a bigger share of their use.
- Evening share is a small sign of responsiveness that shows in kWh and in share of use. It is the less stable of the two, and part of it also appears in the flat group.

## 4. How much is left to find?

**What I did.** I ranked each household by its own cut in half of the months and counted the cut in the other half. This is a yardstick and not a usable rule, because it needs the response itself.

**What I found** (`results/m5_picked.csv`). The top fifth ranked this way holds 60 percent of the total cut, against 27 and 32 percent for the two rules.

![How much of the total cut a ranking finds](figures/m5_picked.svg)

**What I understand.** Much more is there to be predicted than these two rules find. Milestone 6 asks whether models with more of the 2012 readings can find some of it.

## What this does not show

- Households chose the price group, so this is about volunteers. Others might respond differently.
- One season of 2012 is the only input. A full year before the prices might say more.
- The sample needs 90 days of readings in 2013, which could not be known beforehand.
- The cut is a comparison within 2013. It does not show whether use moved to other hours.
- The time zone of the readings is unknown, so the results are shown for four alignments.
