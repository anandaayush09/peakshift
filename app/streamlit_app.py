"""One screen: what the 2013 London trial prices would have done to a year's electricity cost.

streamlit run app/streamlit_app.py
"""

import os
from pathlib import Path

import altair as alt
import bill
import pandas as pd
import streamlit as st

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "results" / "m7_whatif.csv"
DATA = Path(os.environ.get("WHATIF_DATA", DEFAULT_DATA))
LINES = {
    "saving_high": "1 home in 20 saves more than this",
    "saving": "Middle home",
    "saving_low": "1 home in 20 saves less than this",
}
POUND = "\u00a3"


def pounds(amount: float) -> str:
    return f"{POUND}{amount:,.0f}"


def than_flat(saving: float) -> str:
    """A saving in words, so that nobody has to read a minus sign."""
    return f"{pounds(abs(saving))} {'more' if round(saving) < 0 else 'less'}"


def paying_less(share: float) -> str:
    """How many homes would pay less. Never rounds "almost every home" up to all of them."""
    if 0.95 <= share < 1:
        return "Nearly all"
    return f"About {round(share * 10)} in 10"


@st.cache_data
def read(path: str) -> pd.DataFrame:
    return bill.load(Path(path))


def chart(table: pd.DataFrame, kwh: float, evening: str, chosen: int | None) -> alt.Chart:
    """The yearly saving against the share of expensive-time use moved. Line style tells the lines apart."""
    rows = [
        {"moved": move, "who": label, "saving": bill.quote(table, kwh, evening, str(move))[name]}
        for move in bill.MOVES
        for name, label in LINES.items()
    ]
    lines = (
        alt.Chart(pd.DataFrame(rows))
        .mark_line()
        .encode(
            x=alt.X("moved:Q", title="Expensive-time use moved (%)"),
            y=alt.Y("saving:Q", title=f"Saving in a year ({POUND})"),
            strokeDash=alt.StrokeDash("who:N", title=None, sort=list(LINES.values())),
            color=alt.Color("who:N", title=None, sort=list(LINES.values())),
        )
    )
    zero = alt.Chart(pd.DataFrame({"saving": [0]})).mark_rule(color="gray").encode(y="saving:Q")
    layers = zero + lines
    if chosen is not None:
        layers += alt.Chart(pd.DataFrame({"moved": [chosen]})).mark_rule().encode(x="moved:Q")
    return layers.configure_legend(orient="bottom", direction="vertical", labelLimit=320)


st.set_page_config(page_title="Changing electricity prices: what if?", layout="centered")
st.title("What if your electricity price changed every half hour?")
st.write(
    "In 2013 some London homes paid 67.20p per kWh at expensive times, 3.99p at cheap times and 11.76p "
    "otherwise. Most others paid a flat 14.228p. Put in your own use to see what a year would have cost "
    "each way."
)
st.warning(
    "These are the trial's 2013 prices, not today's. Energy only: no standing charge or VAT. Not advice."
)

if not DATA.exists():
    st.error(f"The figures file {DATA.name} is missing. Create it with: python -m smartmeters.whatif")
    st.stop()
table = read(str(DATA))
typical = int(round(table.loc[("aligned", "all", "0"), "median_kwh"], -2))

defaults = {"kwh": typical, "evening": "all", "move": 0, "trial": False}
for key, value in defaults.items():
    st.session_state.setdefault(key, value)

st.number_input(
    "Electricity you use in a year (kWh)",
    min_value=100,
    max_value=30000,
    step=100,
    key="kwh",
    help=f"Your bill shows it. The middle home in the trial used about {typical:,} kWh.",
)
st.radio(
    "From 5pm to 8pm, how much of your electricity do you use, compared with other homes?",
    list(bill.EVENING),
    format_func=bill.EVENING.get,
    key="evening",
)
st.slider(
    "Share of your expensive-time use that you move to normal-price times (%)",
    0,
    100,
    step=5,
    key="move",
    disabled=st.session_state["trial"],
)
st.checkbox("Instead, apply the change the trial households made", key="trial")
st.button("Start again", on_click=lambda: st.session_state.update(defaults))

kwh, evening = st.session_state["kwh"], st.session_state["evening"]
if kwh is None:
    st.info("Enter your yearly use to see the result.")
    st.stop()
move = "trial" if st.session_state["trial"] else str(st.session_state["move"])
result = bill.quote(table, kwh, evening, move)

left, right = st.columns(2)
left.metric("A year at the flat price", pounds(result["flat"]))
right.metric("A year at the changing prices", pounds(result["changing"]))
st.subheader(f"The middle home like yours would pay {than_flat(result['saving'])} a year")
st.write(
    "Homes use electricity at different times, so yours could differ. 9 in 10 homes like this would pay "
    f"between {than_flat(result['saving_low'])} and {than_flat(result['saving_high'])} a year than at the "
    f"flat price. {paying_less(result['share_paying_less'])} would pay less."
)
st.altair_chart(chart(table, kwh, evening, None if move == "trial" else int(move)), width="stretch")
if move == "trial":
    st.caption("The chart is about moving use. It does not show the trial households' change.")

with st.expander("Where these numbers come from"):
    low, high = bill.other_labels(table, kwh, evening, move)
    st.markdown(
        f"- {result['households']:,} flat-price households of the Low Carbon London trial, with their use in "
        "2013 priced both ways. They never saw the changing prices.\n"
        "- Moved use is charged at the normal price, not the cheap one.\n"
        "- The trial households' change is what the price group did compared with the flat-price group: a "
        "little less use at expensive times and a little more at cheap times.\n"
        "- It is not certain how the price times line up with the meter readings. The other ways of lining "
        f"them up put the middle home between {than_flat(low)} and {than_flat(high)}.\n"
        "- Data: UK Power Networks, SmartMeter Energy Consumption Data in London Households, CC BY 4.0."
    )
