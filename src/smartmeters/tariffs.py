"""Price bands and prices of the 2013 trial.

Tariffs.xlsx holds only the band label (High, Low or Normal) for every half-hour of 2013.
The prices, in pence per kWh, come from the data set page.
"""

from datetime import datetime, timedelta
from pathlib import Path

import openpyxl
import pandas as pd

TOU_PENCE_PER_KWH = {"High": 67.20, "Low": 3.99, "Normal": 11.76}
STD_PENCE_PER_KWH = 14.228
HALF_HOUR = timedelta(minutes=30)


def read_bands(xlsx_path: Path, year: int = 2013) -> pd.DataFrame:
    """Return one row per half-hour with columns ts (naive datetime, as written) and band.

    Raises if a label is unknown, a half-hour is missing or repeated, or the table does not run from
    the first half-hour of the year to the last. Every later join assumes it covers the whole year,
    and a short table would show up only as readings with no band.
    """
    workbook = openpyxl.load_workbook(xlsx_path, read_only=True)
    rows = list(workbook["Sheet1"].iter_rows(min_row=2, values_only=True))
    workbook.close()
    bands = pd.DataFrame(rows, columns=["ts", "band"])
    bands["ts"] = pd.to_datetime(bands["ts"])

    unknown = set(bands["band"]) - set(TOU_PENCE_PER_KWH)
    if unknown:
        raise ValueError(f"unknown price bands in {xlsx_path.name}: {sorted(unknown)}")
    if not (bands["ts"].diff().dropna() == HALF_HOUR).all():
        raise ValueError(f"{xlsx_path.name} has a gap or a repeated half-hour")
    first, last = datetime(year, 1, 1, 0, 0), datetime(year, 12, 31, 23, 30)
    found_first, found_last = bands["ts"].iloc[0], bands["ts"].iloc[-1]
    if found_first != first or found_last != last:
        raise ValueError(f"{xlsx_path.name} must cover {first} to {last}, not {found_first} to {found_last}")
    return bands


def price_pence_per_kwh(tariff_group: str, band: str) -> float | None:
    """Price paid by a household in a group during a band. None for a band that is not known."""
    if tariff_group == "Std":
        return STD_PENCE_PER_KWH
    return TOU_PENCE_PER_KWH.get(band)
