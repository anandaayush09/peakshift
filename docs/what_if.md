# What if your price changed every half hour? (milestone 7)

A one-page app where a reader puts in their own yearly use and sees what the 2013 trial prices would have done to it. Its numbers come from `results/m7_whatif.csv`, written by `src/smartmeters/whatif.py`. What the screen shows was fixed in [analysis_plan.md](analysis_plan.md) before it was built.

![The app](figures/m7_screen.jpg)

To run it, after building the image:

```
docker compose run --rm -p 127.0.0.1:8501:8501 app streamlit run app/streamlit_app.py --server.address 0.0.0.0 --browser.serverAddress localhost
```

Then open http://localhost:8501. The last option stops Streamlit looking up your public address to print it.

## 1. Whose use stands in for the reader's?

**Why.** A yearly figure in kWh does not say when the electricity was used, and the price depends on when.

**What I did.** I took the flat-price households with at least 95 percent of the half-hours of 2013, who never saw the changing prices. For each I worked out what a kWh would have cost at the changing prices, from the shares of its use at expensive and cheap times. The reader's yearly kWh is multiplied by the figure for the middle household, and by the 5th and 95th percentile for the range. A reader can also say how their evening use (5pm to 8pm) compares; those groups are thirds of the households by their evening share in late 2012.

**What I found** (`results/m7_whatif.csv`). 4,032 households. With nothing moved, the mean and median saving in pounds match the milestone 4 bills exactly; the step stops if they do not. Households that used nothing all year have no price per kWh and are left out.

For 3,100 kWh a year, about the middle of these households:

| Evening use | Middle household saves | 9 in 10 fall between | Share that pays less |
|---|---|---|---|
| Not said | 6 pounds | 13 more and 23 less | 74 percent |
| Less than most | 13 pounds | 2 more and 31 less | 93 percent |
| About the same | 7 pounds | 8 more and 18 less | 83 percent |
| More than most | 1 pound more | 19 more and 12 less | 47 percent |

**What I understand.** The one middle figure hides how much the timing matters: a household with more evening use than most is about as likely to pay more as less.

## 2. What does moving use do?

**What I did.** A slider charges a share of the reader's expensive-time use at the normal price. A second choice applies what price-group households did compared with the flat-price group (milestone 3): their share of use fell 0.31 points at expensive times and rose 0.40 points at cheap times.

**What I found.** At 3,100 kWh, moving a tenth of expensive-time use raises the middle saving from 6 to 16 pounds, and the share of households that pay less from 74 to 94 percent. For households with more evening use than most, that share goes from 47 to 84 percent. The trial households' change alone takes the middle saving to 13 pounds.

**What I understand.** A small shift is enough to turn most would-be losers into savers. The chart's right-hand end, where all expensive-time use moves, shows the arithmetic and not something a household could do.

## What this does not show

- Today's prices. These are the 2013 trial's.
- A full bill: no standing charge, VAT or the trial's safety net.
- What a particular home would pay. The range is how much homes differ; a home can fall outside it.
- How homes outside this trial use electricity, or homes with electric heating or cars today.
- The time zone of the readings is unknown. Other ways of lining up the price labels put the middle saving at 3,100 kWh between 6 and 8 pounds.

## Deployment and limits

The app runs locally with the command above. It is not hosted. To put it on Streamlit Community Cloud, the entry file would be `app/streamlit_app.py`. By Streamlit's documentation the `app/requirements.txt` beside it is used, which installs only Streamlit and pandas; I have not tried this. The documentation (read December 2026) also says free apps sleep after 12 hours without visitors and have limited memory.

The app stores nothing a reader types, and usage statistics are switched off in `.streamlit/config.toml`.
