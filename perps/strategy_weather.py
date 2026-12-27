"""Test of trading energy on weather forecasts. Stages: build, check, final, explain, report.

See docs/perps/rules/strategy-weather.md.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
import pandas as pd

from perps import carry, config, load, tearsheet, trend, weather
from perps.backtest import Config, Result, random_direction, run
from perps.stats import best_of_many, by_period, daily_returns, part, sharpe, trade_table, weekly_range
from perps.strategy1 import CHECK_FROM, DRAWS, FINAL_FROM, STAGE_END, measure, without_best_month

NAME = "strategy_weather"
TABLES = config.REPORT_DIR / "tables"
WTI, BRENT, GAS, RBOB, DIESEL = carry.ROOTS
RULES = {"R": "Forecast change", "O": "Outlook", "S": "Season so far"}
# Markets, cities, winter only.
GROUPS = {"gas": ([GAS], tuple(weather.US), False), "diesel": ([DIESEL], weather.NORTHEAST, True),
          "oil": ([WTI, BRENT, RBOB], tuple(weather.US), False)}
READINGS = {f"{r} {g}": (r, g) for r in RULES for g in GROUPS}
REACHED = {**dict.fromkeys(READINGS, "build"), "O gas": "check"}


@lru_cache
def region(cities: tuple) -> weather.Weather:
    return weather.region(weather.read("forecasts"), weather.read("actuals"), cities)


def dates(days: pd.DataFrame) -> pd.DatetimeIndex:
    """Trading date of each candle, which is stamped 21:00 UTC that day."""
    return pd.DatetimeIndex(days["end"]).tz_localize(None).normalize()


class Test:
    """One reading. No price from a later stage is loaded."""

    def __init__(self, reading: str, stage: str):
        self.rule, group = READINGS[reading]
        self.markets, cities, winter_only = GROUPS[group]
        self.curves = {m: carry.until(carry.curve(m), STAGE_END[stage]) for m in self.markets}
        self.days = {m: c.days for m, c in self.curves.items()}
        self.sides = {}
        for m, d in self.days.items():
            day = dates(d)
            side = weather.SIDES[self.rule](region(cities), day)
            self.sides[m] = side.where(weather.allowed(day, winter_only), 0.0)
        self.table = weather.targets(self.sides, self.days)

    def simulate(self, table=None, cost: float = 1.0, funding: str = "zero", markets=None) -> Result:
        table, markets = self.table if table is None else table, markets or self.markets
        built = {}
        for m in markets:
            built[m] = carry.market(m, self.curves[m], np.sign(table[m].dropna()))
            if funding == "stressed":
                built[m].funding = pd.DataFrame({"time": self.days[m]["end"], "rate": load.stress_rate(m), "against": True})
        return run(built, table[list(markets)].dropna(how="all"), Config(cost_multiplier=cost))

    def without(self, market: str) -> Result:
        rest = {m: s for m, s in self.sides.items() if m != market}
        return self.simulate(weather.targets(rest, self.days), markets=list(rest))


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def _draw(args) -> float:
    test, seed, start = args
    flipped = random_direction(test.table.ffill().fillna(0.0), seed)
    flipped = flipped.where(flipped.ne(flipped.shift()))  # an unchanged share means no order
    return sharpe(daily_returns(part(test.simulate(flipped).equity, start)), draws=1)[0]


def evaluate(reading: str, stage: str, pool) -> tuple[dict, list[dict], pd.Series, pd.DataFrame]:
    test = Test(reading, stage)
    main = test.simulate()
    trades = trade_table(main)
    start = trades["opened"].min() if stage == "build" else CHECK_FROM
    equity, p = part(main.equity, start), main.parts()
    trades = trades[trades["opened"] >= start]
    low, high = weekly_range(trades, "opened", "net_bp")
    row = {"reading": reading, "stage": stage, "from": equity.index[0].date(), "to": equity.index[-1].date(),
           "trades": len(trades), "gross_bp": trades["gross_bp"].mean(), "cost_bp": trades["cost_bp"].mean(),
           "net_bp": trades["net_bp"].mean(), "net_bp_low95": low, "net_bp_high95": high,
           "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])

    def total(**options) -> float:
        return grown(part(test.simulate(**options).equity, start))

    row |= {"return_1.5x_costs": total(cost=1.5), "return_no_costs": total(cost=1e-9),
            "return_stressed_funding": total(funding="stressed"), "return_without_best_month": without_best_month(equity)}
    if len(test.markets) > 1:
        left_out = {m: grown(part(test.without(m).equity, start)) for m in test.markets}
        row |= {"worst_left_out": min(left_out, key=left_out.get), "return_worst_left_out": min(left_out.values())}
    others = list(pool.map(_draw, [(test, s, start) for s in range(DRAWS)], chunksize=10))
    row |= {"random_sharpe_median": np.nanmedian(others), "random_beaten_pct": np.mean([row["sharpe"] > s for s in others]) * 100}
    if stage == "final":
        row |= {"return_2024_2025": grown(part(equity, None, FINAL_FROM)), "return_2026": grown(part(equity, FINAL_FROM))}
    periods = [{"reading": reading, "stage": stage, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename(reading), trades.assign(reading=reading)


def stage(name: str, readings: list[str]) -> None:
    with ProcessPoolExecutor() as pool:
        done = [evaluate(r, name, pool) for r in readings]
    table = pd.DataFrame([d[0] for d in done])
    chances = best_of_many(pd.concat([d[2] for d in done], axis=1, sort=True).fillna(0.0), tries=len(READINGS))
    table["chance_if_no_edge"] = chances.to_numpy()
    periods = pd.DataFrame([p for d in done for p in d[1]])
    table.round(4).to_csv(TABLES / f"{NAME}_{name}.csv", index=False)
    periods.round(4).to_csv(TABLES / f"{NAME}_{name}_periods.csv", index=False)
    pd.concat([d[3] for d in done]).to_csv(TABLES / f"{NAME}_{name}_trades.csv", index=False, float_format="%.4f")
    print(table.round(3).T.to_string())
    print(periods.pivot(index="period", columns="reading", values="return").round(3).to_string())


# Explanation only: same-day moves and actual temperatures. Nothing here can be traded.

COMPARED = {**{m: "energy" for m in carry.ROOTS}, "KXGOLDPERP": "metal", "KXSILVERPERP": "metal"}
MIN_SEASON_DAYS = 0.9


def closes(market: str) -> pd.Series:
    """What holding the market earned, by date."""
    days = carry.curve(market).days if market in carry.ROOTS else trend.days_for(market)
    return pd.Series(days["close"].to_numpy(), dates(days))


def fit(x: pd.Series, y: pd.Series) -> dict:
    """Slope of y on x with a 95% range that allows for uneven swings, and the correlation."""
    import statsmodels.api as sm

    d = pd.concat({"x": x, "y": y}, axis=1, sort=True).dropna()
    model = sm.OLS(d["y"], sm.add_constant(d["x"])).fit(cov_type="HC3", use_t=True)
    low, high = model.conf_int().loc["x"]
    return {"n": len(d), "slope": model.params["x"], "low95": low, "high95": high, "correlation": d["x"].corr(d["y"])}


def same_day(market: str) -> list[dict]:
    """Settlement-to-settlement move, in bp, for a one-standard-deviation forecast change."""
    found = region(tuple(weather.US) if market != DIESEL else weather.NORTHEAST)
    move = closes(market).pct_change() * 1e4
    kind = pd.Series(weather.season(found.revision.index), found.revision.index)
    rows = []
    for name, sign in (("winter", 1), ("summer", -1)):
        x = found.revision[kind == sign]
        spans = {"all": x, "before 2020": x[:"2019"], "2020 on": x["2020":]}
        rows += [{"market": market, "season": name, "period": k, **fit(v, move)} for k, v in spans.items()]
    return rows


def timing(market: str) -> list[dict]:
    """The same, for price moves one and two trading days before the forecast's own day.

    Added after the same-day result was seen, to find out whether the market moves first:
    most of what is new in a midnight forecast was already in the runs of the day before.
    """
    found = region(tuple(weather.US) if market != DIESEL else weather.NORTHEAST)
    move = closes(market).pct_change() * 1e4
    kind = pd.Series(weather.season(found.revision.index), found.revision.index)
    return [{"market": market, "season": name, "days_before": lead, **fit(found.revision[kind == sign], move.shift(lead))}
            for name, sign in (("winter", 1), ("summer", -1)) for lead in (0, 1, 2)]


def months(market: str) -> pd.DataFrame:
    """Each month's price move, and its demand less normal a day in degrees Celsius."""
    found = region(tuple(weather.US) if market != DIESEL else weather.NORTHEAST)
    close = closes(market)
    last = close.groupby(close.index.to_period("M")).last()
    out = pd.DataFrame({"move": last.pct_change()}).iloc[1:]
    kind = weather.season(out.index.to_timestamp())
    for i, (name, sign) in enumerate((("heat", 1), ("cool", -1))):
        gap = found.actual[name] - weather.normal(found.actual[name], found.actual.index)
        monthly = gap.groupby(gap.index.to_period("M")).agg(["mean", "count"])
        good = monthly["mean"].where(monthly["count"] >= MIN_SEASON_DAYS * monthly.index.days_in_month / 1.05)
        out.loc[kind == sign, "demand_gap"] = good.reindex(out.index)[kind == sign]
    return out.assign(season=np.where(kind == 1, "winter", np.where(kind == -1, "summer", "")))[kind != 0]


def seasons(market: str) -> pd.DataFrame:
    """One row per whole winter or summer. A winter is named by the year it ends."""
    m = months(market)
    year = m.index.year + ((m["season"] == "winter") & (m.index.month >= 11))
    grouped = m.groupby(["season", year.rename("year")])
    out = grouped.agg(move=("move", lambda r: (1 + r).prod() - 1), demand_gap=("demand_gap", "mean"), months=("demand_gap", "count"))
    whole = out["months"] == np.where(out.index.get_level_values(0) == "winter", 5, 4)
    return out[whole].drop(columns="months").reset_index()


def climate() -> pd.DataFrame:
    """Average demand a day in each winter and summer since 1991."""
    actual = region(tuple(weather.US)).actual
    kind = weather.season(actual.index)
    rows = []
    for name, sign, column, least in (("winter", 1, "heat", 150), ("summer", -1, "cool", 120)):
        days = actual[column][kind == sign]
        year = days.index.year + ((sign == 1) & (days.index.month >= 11))
        got = days.groupby(year).agg(["mean", "count"])
        rows.append(got[got["count"] >= least][["mean"]].rename_axis("year").reset_index().assign(season=name))
    return pd.concat(rows, ignore_index=True)


def scatter(every: pd.DataFrame, path) -> None:
    """One dot per winter or summer: demand against what holding the market earned."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    shown = {GAS: "Natural gas", DIESEL: "Diesel", WTI: "WTI crude", RBOB: "Gasoline"}
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "text.color": tearsheet.INK,
                         "axes.labelcolor": tearsheet.QUIET, "xtick.color": tearsheet.QUIET, "ytick.color": tearsheet.QUIET}):
        figure, axes = plt.subplots(2, len(shown), figsize=(13, 6.8), sharey=True, sharex="row", facecolor=tearsheet.SURFACE)
        for line, (name, sense) in zip(axes, (("winter", "colder"), ("summer", "hotter")), strict=True):
            for ax, (market, title) in zip(line, shown.items(), strict=True):
                d = every[(every["market"] == market) & (every["season"] == name)]
                found = fit(d["demand_gap"], d["move"])
                ends = np.array([d["demand_gap"].min(), d["demand_gap"].max()])
                clear = found["low95"] * found["high95"] > 0
                ax.plot(ends, d["move"].mean() + found["slope"] * (ends - d["demand_gap"].mean()), lw=2,
                        color=tearsheet.SERIES[0] if clear else "#b0b0b0", zorder=1)
                ax.scatter(d["demand_gap"], d["move"], s=48, color=tearsheet.SERIES[0], edgecolor=tearsheet.SURFACE, lw=1.5, zorder=2)
                for r in d.nlargest(1, "move").itertuples():
                    ax.annotate(str(r.year), (r.demand_gap, r.move), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=8)
                for r in d.nsmallest(1, "move").itertuples():
                    ax.annotate(str(r.year), (r.demand_gap, r.move), xytext=(0, -13), textcoords="offset points", ha="center", fontsize=8)
                ax.set_title(f"{title}, {name}", loc="left", fontsize=10, weight="bold")
                ax.set_ylim(-0.85, 1.15)
                ax.yaxis.set_major_formatter(PercentFormatter(1, 0))
                ax.axhline(0, color="#b0b0b0", lw=1, zorder=0)
                ax.grid(axis="y", color=tearsheet.GRID, lw=0.8)
                ax.set_axisbelow(True)
                ax.spines[:].set_visible(False)
                ax.tick_params(length=0)
                ax.set_xlabel(f"Degrees C a day against normal, {sense} to the right", fontsize=8)
        figure.suptitle("Only gas in winter follows the weather clearly: price move over each season, 2011 to 2026", x=0.01, y=0.985,
                        ha="left", fontsize=13, weight="bold")
        figure.text(0.01, 0.925, "Blue line: the 95% range of the slope excludes zero. Grey line: it does not. Actual temperatures, so this is hindsight.",
                    color=tearsheet.QUIET)
        figure.tight_layout(rect=(0, 0, 1, 0.92), h_pad=2)
        figure.savefig(path, dpi=130, facecolor=tearsheet.SURFACE, metadata={"Software": None})
        plt.close(figure)


def explain() -> None:
    daily = pd.DataFrame([r for m in COMPARED for r in same_day(m)])
    earlier = pd.DataFrame([r for m in COMPARED for r in timing(m)])
    earlier.round(4).to_csv(TABLES / f"{NAME}_timing.csv", index=False)
    print(earlier.round(3).to_string())
    longer, every = [], []
    for m in COMPARED:
        for span, table in (("month", months(m)), ("season", seasons(m))):
            every.append(table.assign(market=m, span=span) if span == "season" else pd.DataFrame())
            for name, part_ in table.groupby("season"):
                longer.append({"market": m, "span": span, "season": name, **fit(part_["demand_gap"], part_["move"])})
    longer, every, trend_ = pd.DataFrame(longer), pd.concat(every, ignore_index=True), climate()
    daily.round(4).to_csv(TABLES / f"{NAME}_same_day.csv", index=False)
    longer.round(4).to_csv(TABLES / f"{NAME}_longer.csv", index=False)
    every.round(4).to_csv(TABLES / f"{NAME}_seasons.csv", index=False)
    trend_.round(4).to_csv(TABLES / f"{NAME}_climate.csv", index=False)
    scatter(every, tearsheet.CHARTS / f"{NAME}_seasons.png")
    print(daily.round(3).to_string())
    print(longer.round(4).to_string())
    print(every.pivot(index=["season", "year"], columns="market", values="move").round(2).to_string())
    for name, t in trend_.groupby("season"):
        slope = fit(t["year"].astype(float), t["mean"] / t["mean"].mean())
        print(name, {k: round(v * 10, 4) if k in ("slope", "low95", "high95") else v for k, v in slope.items()}, "a decade")


def report() -> None:
    """Statistics and charts of what was already opened. Runs no new stage."""
    for rule, title in RULES.items():
        sheet = []
        for reading, reached in REACHED.items():
            if READINGS[reading][0] != rule:
                continue
            test = Test(reading, reached)
            result = test.simulate()
            began = part(result.equity, trade_table(result)["opened"].min())
            held = pd.DataFrame({m: s.abs() for m, s in test.table.items()})
            lines = {"Before costs": part(test.simulate(cost=1e-9).equity, began.index[0]),
                     "Always long at the same times": part(test.simulate(held).equity, began.index[0])}
            sheet.append(tearsheet.Reading(f"{title}, {READINGS[reading][1]}", result, began,
                                           None if reached == "build" else CHECK_FROM, lines))
        name = f"{NAME}_{title.lower().replace(' ', '_')}"
        table = tearsheet.save(name, f"Weather, {title.lower()}: cumulative P&L, share of starting account", sheet, main="Net of all costs")
        print(tearsheet.markdown(table))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "explain", "report"])
    parser.add_argument("--readings", nargs="+", choices=list(READINGS), default=list(READINGS), help="readings still alive")
    args = parser.parse_args()
    if args.stage == "report":
        report()
    elif args.stage == "explain":
        explain()
    else:
        stage(args.stage, args.readings)


if __name__ == "__main__":
    main()
