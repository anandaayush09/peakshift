# Do models pick out who responds better than the simple rules? (milestone 6)

[Milestone 5](responders.md) found that two facts from late 2012, evening share and size, say a little about which households cut use when the price was High. This page asks whether models with more of the same readings say more. Every number comes from a file in `results/` written by the code in `src/smartmeters/`. The rules were written in [analysis_plan.md](analysis_plan.md) before any model was fitted.

The short answer: not clearly. The best model, a random forest, scored a little above the rules on the households used to choose it, by less than the data can tell apart from zero. On the households nobody had scored, it did not beat size alone.

To rerun it inside the container after milestone 5:

```
python -m smartmeters.models compare
python -m smartmeters.models sealed
python -m smartmeters.models charts
```

`sealed` refuses to run while `results/m6_sealed.json` exists.

## 1. What does a model get to see, and what does it have to beat?

**Why.** A score on households a method was built from flatters it, and a score means little without something to beat.

**What I did.** The thing to predict is the same as in milestone 5: each price-group household's cut in High half-hours of 2013, in kWh. The inputs are eleven habits worked out from 1 October to 31 December 2012: size, the share of use in the evening, night, morning and late evening, weekend against weekday use, the highest and lowest half-hour of the average day, December against October, how much use changes from day to day, and the share of very low days. All of them are known before the first changing price.

I compared three kinds of model (ridge regression, a random forest and gradient boosting), eleven settings in all. Settings were chosen only among the training households, in folds inside folds. The bars were the size rule and a straight line on evening share and size together. A model does better only if its lead over both has a 95 percent interval wholly above zero. The inner search and every outer score used the 753 working households of milestone 5. The other 251 were not touched until section 3.

## 2. Does any model beat the rules?

**What I found** (`results/m6_compare.csv`), 753 households.

| | Rank correlation with the cut (95 percent interval) | Share of the total cut in the top fifth |
|---|---|---|
| Evening rule | 0.13 (0.05 to 0.20) | 27 percent |
| Size rule | 0.15 (0.07 to 0.22) | 32 percent |
| Line on both rules | 0.17 (0.09 to 0.24) | 34 percent |
| Ridge | 0.16 (0.09 to 0.23) | 31 percent |
| Random forest | 0.18 (0.11 to 0.25) | 33 percent |
| Gradient boosting | 0.15 (0.08 to 0.21) | 31 percent |

The forest has the highest score, so it is the winner by the rule I wrote. Its lead is 0.031 over size (interval -0.026 to 0.086) and 0.011 over the line (-0.040 to 0.065). Both include zero. Guessing how much each household cut, the forest's error is 1.8 percent below that of giving everyone the average, and the line's is 1.4 percent below.

![How well each method ranks households](figures/m6_compare.svg)

The forest's score is not the weather-driven movement of the flat group: fitted on the price group and applied to flat-price households, it reaches -0.07. The other three label alignments give the same picture, with the forest at 0.16 to 0.17 and no model clearly ahead of both bars (`results/m6_compare.csv`).

## 3. What happens on households nobody has scored?

**Why.** I picked the winner by looking at scores, so those scores can still be a little lucky.

**What I did.** I committed the winner and its setting, then fitted it on all 753 households and scored the 251 sealed ones, once.

**What I found** (`results/m6_sealed.json`).

| | Rank correlation with the cut (95 percent interval) | Share of the total cut in the top fifth |
|---|---|---|
| Evening rule | 0.15 (0.02 to 0.28) | 26 percent |
| Size rule | 0.28 (0.15 to 0.41) | 40 percent |
| Line on both rules | 0.27 (0.13 to 0.40) | 43 percent |
| Random forest | 0.27 (0.14 to 0.40) | 43 percent |

The forest is 0.008 below size (interval -0.107 to 0.095) and 0.009 above the line (-0.077 to 0.094). The sealed households do not confirm a gain. Their scores are higher for every method, and their intervals are wide, so I take that as the luck of which households they are.

![The same methods on the sealed households](figures/m6_sealed.svg)

## 4. What does the forest lean on, and where does it fail?

**What I did.** I mixed up one input at a time among held-out households and measured how much the score fell. I also split the households by size, and looked at the 5 percent with the largest errors.

**What I found** (`results/m6_inputs.csv`, `results/m6_slices.csv`).

- Size carries most of it: without it the score falls by 0.080 (interval 0.021 to 0.136). December against October (0.018) and the lowest half-hour of the day (0.013) come next, with intervals that reach just below zero. Evening share and the rest add nothing I can measure once the others are there.
- Within the smallest third of households the rank correlation is 0.18, within the middle third 0.10 and within the largest third 0.04.
- The 38 households with the largest errors are big (0.38 kWh per half-hour against 0.21 for the rest) and cut a great deal: about 0.07 kWh on average, against 0.019 predicted.
- In every size group about one household in four has a cut below zero: it used more than usual in High half-hours, after allowing for the flat group.

**What I understand.**

- The extra habits add little to what size already says. The line on two rules does about as well as the best model, and a person can explain it.
- The model cannot foresee the few large households that cut a great deal. Much of what decides a household's response is not visible in how it used electricity beforehand.
- Milestone 5 found that ranking households by their own response in other months finds 60 percent of the cut in the top fifth. The gap from 33 to 60 percent is not closed by these inputs.

## Run record

The settings, seeds, folds and inner scores of every run are in `results/m6_runs.csv`. The runs used:

| Item | Value |
|---|---|
| Code | commit `47de3da` (`src/smartmeters/models.py`) |
| Libraries | scikit-learn 1.10.0 and the rest of `uv.lock` |
| Data: monthly figures per household | SHA-256 begins `07e6e1e001167e3f` |
| Data: October to December 2012 profile | SHA-256 begins `a9b3bc1fb64fdc1b` (its files read together) |
| Data: household by day table | SHA-256 begins `6c19e14aff4ff271` (its files read together) |
| Seeds | 0 to 4 for the folds, 2026 for the sealed draw and the resamples |

## What this does not show

- Households chose the price group, so this is about volunteers.
- The inputs cover one autumn and early winter. A full year might say more.
- The response is one year of one trial, and a single household's figure is noisy.
- The file says nothing about income, home size or people, so I cannot check whether choosing households this way would favour some kinds over others. See the [model card](model_card.md).
- A larger model search or other kinds of model might do better. I did not try them.
