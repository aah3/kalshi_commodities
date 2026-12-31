"""Follow the hedgers (Kang, Rouwenhorst and Tang 2020): what commercial traders bought last week.

The frozen rule is docs/perps/rules/strategy-hedgers.md. A report is used only from the first
settlement after it was published.

python -m perps.hedgers    download the weekly CFTC position reports (free)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import requests
from pandas.tseries.holiday import USFederalHolidayCalendar

from perps import config, supply_gap as sg

SOURCE = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"  # futures only, commercial and non-commercial
CODES = {"CL": "067651", "BZ": "06765T", "RB": "111659", "HO": "022651", "NG": "023651", "ZC": "002602", "ZW": "001602",
         "KE": "001612", "ZS": "005602", "ZM": "026603", "ZL": "007601", "LE": "057642", "HE": "054642"}
FILE = config.DATA_DIR / "clean" / "cftc_positions.parquet"
SIDE, FEWEST, MIN_DAYS_LEFT = 4, 9, 30
LAST_WEEKLY = pd.Timestamp("2026-12-08")  # reports come twice a week after this one

# Published too late for the rule: shutdowns of 2013, 2018-19 and 2025, and the ION cyberattack of 2023.
LATE = [("2013-10-01", "2013-10-29"), ("2018-12-24", "2019-02-26"), ("2023-01-31", "2023-03-14"), ("2025-09-30", "2025-12-16")]
# Corrected days after publication in markets used here; the first figures are not kept anywhere.
CORRECTED = ["2012-11-27", "2017-03-28", "2019-03-26", "2019-10-15"]
# Federal offices closed, beyond the regular holidays.
CLOSED = ["2012-10-29", "2012-10-30", "2012-12-24", "2014-12-26", "2018-12-05", "2018-12-24", "2019-12-24", "2020-12-24",
          "2024-12-24", "2025-01-09", "2025-12-24", "2025-12-26"]
MOVED = {"2014-12-23": "2014-12-30"}  # announced by the CFTC


def download() -> pd.DataFrame:
    fields = {"open_interest": "open_interest_all", "hedgers_long": "comm_positions_long_all", "hedgers_short": "comm_positions_short_all",
              "speculators_long": "noncomm_positions_long_all", "speculators_short": "noncomm_positions_short_all"}
    out = []
    for market, code in CODES.items():
        got = requests.get(SOURCE, timeout=60, params={"$limit": 5000, "$order": "report_date_as_yyyy_mm_dd", "$where":
                           f"cftc_contract_market_code='{code}' and report_date_as_yyyy_mm_dd>='2010-05-01'"})
        got.raise_for_status()
        raw = pd.DataFrame(got.json())
        table = pd.DataFrame({k: pd.to_numeric(raw[v]) for k, v in fields.items()})
        table.insert(0, "report", pd.to_datetime(raw["report_date_as_yyyy_mm_dd"]))
        table.insert(0, "market", market)
        assert not table["report"].duplicated().any() and table.notna().all().all(), market
        out.append(table)
    return pd.concat(out, ignore_index=True)


def net_buying(positions: pd.DataFrame, who: str = "hedgers") -> pd.DataFrame:
    """Week's change in net long contracts, as a share of open interest a week before: report x market."""
    rows = positions[positions["report"] <= LAST_WEEKLY]
    net = rows.assign(net=rows[f"{who}_long"] - rows[f"{who}_short"]).pivot(index="report", columns="market", values="net")
    interest = rows.pivot(index="report", columns="market", values="open_interest")
    change = net.diff() / interest.shift(1)
    apart = pd.Series(change.index, change.index).diff().dt.days
    return change[apart.between(6, 8)]


def usable(report: pd.Timestamp) -> bool:
    late = any(pd.Timestamp(a) <= report <= pd.Timestamp(b) for a, b in LATE)
    return not late and report not in pd.DatetimeIndex(CORRECTED)


def releases(reports: pd.DatetimeIndex) -> pd.Series:
    """Day each report came out: Friday, or the next working day after it if a holiday fell in that week."""
    span = pd.Timedelta(days=30)
    holidays = USFederalHolidayCalendar().holidays(reports.min() - span, reports.max() + span).union(pd.DatetimeIndex(CLOSED))
    out = {}
    for report in reports:
        monday = report - pd.Timedelta(days=report.weekday())
        friday = monday + pd.Timedelta(days=4)
        day = friday
        if len(holidays[(holidays >= monday) & (holidays <= friday)]):
            day = friday + pd.Timedelta(days=3)
            while day in holidays:
                day += pd.Timedelta(days=1)
        out[report] = pd.Timestamp(MOVED.get(str(report.date()), day))
    return pd.Series(out)


def decisions(reports: pd.DatetimeIndex, days: pd.DatetimeIndex) -> pd.Series:
    """The session before the fill. The fill is the first settlement on a later day than the release."""
    place = days.searchsorted(releases(reports).to_numpy(), side="right")
    known = (place > 0) & (place < len(days))
    return pd.Series(days[place[known] - 1], reports[known])


def contracts(futures: sg.Futures) -> pd.Series:
    """Each day, the nearest contract with at least 30 days left to trade."""
    table = futures.settle.sort_index(axis=1)
    last = futures.last_day[table.columns].to_numpy()
    left = (last[None, :] - table.index.to_numpy()[:, None]) / np.timedelta64(1, "D")
    good = table.notna().to_numpy() & (left >= MIN_DAYS_LEFT)
    found = pd.Series(table.columns.astype(object)[good.argmax(axis=1)], table.index, dtype=object)
    return found[good.any(axis=1)]


def shares(score: pd.Series) -> pd.Series:
    """Buy the four that hedgers bought most, sell the four they sold most, equal dollars, two times the account."""
    order = score.dropna().sort_values(kind="stable").index
    return pd.Series({**dict.fromkeys(order[-SIDE:], 1.0), **dict.fromkeys(order[:SIDE], -1.0)}) / SIDE


def main() -> None:
    table = download()
    FILE.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(FILE, index=False)
    print(table.groupby("market")["report"].agg(["min", "max", "count"]))


if __name__ == "__main__":
    main()
