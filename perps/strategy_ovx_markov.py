"""OVX regimes from a Markov switching model. Stages: regimes, compare, build, check, final, report.

See docs/perps/rules/strategy-ovx-markov.md.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, fear, load, regimes, tearsheet, trend
from perps.stats import (_week_draws, best_of_many, by_period, count_weeks, daily_returns, few_weeks_range, part,
                         sharpe)
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, active, measure, simulate, without_best_month

MODELS = {"lasting": regimes.TAILS, "spikes": None}  # fat-tailed errors, normal errors
TREND_DAYS = 21
STORE = load.CLEAN / "regimes"
TABLES = config.REPORT_DIR / "tables"
DRAWS = 5000
READINGS = [(r, g, f) for r in ("spikes only", "always") for g in fear.GROUPS for f in ("daily", "weekly")]
TRIES = 34  # 18 median readings, 8 comparisons, 8 readings here
RANDOM = 200
# These stopped at the cost check, before 2024. The rest stopped after 2024-2025.
STOPPED_EARLY = {("always", "oil", "daily"), ("always", "energy", "daily")}


def changes() -> pd.Series:
    """OVX's daily log changes, percent."""
    return np.log(fear.ovx()).diff().dropna() * 100


def build_regimes(name: str) -> None:
    table = regimes.live(changes(), tails=MODELS[name])
    STORE.mkdir(parents=True, exist_ok=True)
    table.to_parquet(STORE / f"{name}.parquet")


def chance(name: str, end: pd.Timestamp) -> pd.Series:
    """Tomorrow's chance of stress, as known at each close before ``end``."""
    ahead = pd.read_parquet(STORE / f"{name}.parquet")["ahead"]
    return ahead[ahead.index < end]


def next_moves(tickers: list[str], end: pd.Timestamp) -> pd.DataFrame:
    """What each close could still earn: next open to the open after, at equal risk, before costs.

    held: long the group. followed: long or short by the sign of the past month.
    """
    held, followed = {}, {}
    for t in tickers:
        frame = trend.days_for(t)
        frame = frame[frame["end"] < end].set_index("end")
        size = trend.RISK / trend.yearly_vol(frame["close"], trend.VOL_DAYS)
        move = (frame["open"].shift(-2) / frame["open"].shift(-1) - 1) * size
        held[t] = move
        followed[t] = move * np.sign(frame["close"] / frame["close"].shift(TREND_DAYS) - 1)
    return pd.DataFrame({"held": pd.DataFrame(held).mean(axis=1), "followed": pd.DataFrame(followed).mean(axis=1)})


def contrast(values: pd.Series, stress: pd.Series) -> dict:
    """Average in each regime and the gap between them, in bp a day, with 95% ranges by week."""
    v = values.dropna() * 1e4
    s = stress.reindex(v.index).dropna().astype(bool)
    v = v[s.index]
    y, on = v.to_numpy(), s.to_numpy().astype(float)
    off = 1 - on
    sums = _week_draws(v.index, np.column_stack([y * off, off, y**2 * off, y * on, on, y**2 * on]), DRAWS, 0)
    whole = np.array([[(y * off).sum(), off.sum(), (y**2 * off).sum(), (y * on).sum(), on.sum(), (y**2 * on).sum()]])

    def shapes(a):
        calm, wild = a[:, 0] / a[:, 1], a[:, 3] / a[:, 4]
        ratio = np.sqrt((a[:, 5] / a[:, 4] - wild**2) / (a[:, 2] / a[:, 1] - calm**2))
        return {"calm": calm, "stress": wild, "gap": wild - calm, "risk_ratio": ratio}

    out = {"days": len(v), "stress_days_pct": on.mean() * 100}
    point, drawn, weeks = shapes(whole), shapes(sums), count_weeks(v.index)
    for key, value in point.items():
        low, high = few_weeks_range(drawn[key], value[0], weeks)
        out |= {key: value[0], f"{key}_low95": low, f"{key}_high95": high}
    error = np.nanstd(drawn["gap"])
    out["gap_t"] = point["gap"][0] / error
    # The smallest true gap this much data would find four times in five.
    out["gap_needed"] = 2.8 * error
    return out


def compare() -> pd.DataFrame:
    """Do the regimes differ? Data before 2024 only."""
    rows = []
    past = changes()
    past = past[past.index < CHECK_FROM]
    for name, tails in MODELS.items():
        ahead = chance(name, CHECK_FROM)
        hindsight = regimes.smoothed(past, tails).reindex(ahead.index)
        names = {**fear.GROUPS, **{config.FUNDS[t]: [t] for t in fear.GROUPS["energy"]}}
        for group, tickers in names.items():
            moves = next_moves(tickers, CHECK_FROM)
            same_day = _same_day(tickers)
            for measure, values, stress in (
                ("held", moves["held"], ahead > 0.5), ("followed", moves["followed"], ahead > 0.5),
                ("hindsight", same_day, hindsight > 0.5)):
                rows.append({"model": name, "group": group, "measure": measure,
                             "decides": measure != "hindsight" and group in fear.GROUPS, **contrast(values, stress)})
    table = pd.DataFrame(rows)
    table["passes_gate"] = table["decides"] & (table["gap_low95"] * table["gap_high95"] > 0)
    return table


def _same_day(tickers: list[str]) -> pd.Series:
    """Close-to-close move of the same day, at equal risk. Not tradable: for description."""
    out = {}
    for t in tickers:
        close = trend.days_for(t).set_index("end")["close"]
        close = close[close.index < CHECK_FROM]
        size = (trend.RISK / trend.yearly_vol(close, trend.VOL_DAYS)).shift(1)
        out[t] = close.pct_change() * size
    return pd.DataFrame(out).mean(axis=1)


def regime_chart() -> None:
    """OVX with the stress chance, and what oil earned in each regime, before 2024."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    blue, orange, _ = tearsheet.SERIES
    index = fear.ovx()
    titles = {"lasting": "Lasting regimes", "spikes": "Spikes"}
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "text.color": tearsheet.INK,
                         "xtick.color": tearsheet.QUIET, "ytick.color": tearsheet.QUIET}):
        figure, axes = plt.subplots(2, 2, figsize=(13, 7), facecolor=tearsheet.SURFACE, sharex=True)
        for row, name in zip(axes, MODELS, strict=True):
            ahead = chance(name, CHECK_FROM)
            on = ahead > 0.5
            level = index.reindex(ahead.index)
            row[0].plot(level.index, level, color=tearsheet.INK, lw=0.9)
            row[0].set_yscale("log")
            row[0].set_yticks([20, 40, 80, 160, 320])
            row[0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}"))
            row[0].minorticks_off()
            row[0].fill_between(level.index, 0, 1, where=on, transform=row[0].get_xaxis_transform(),
                                color=orange, alpha=0.25, lw=0, step="post")
            row[0].set_title(f"{titles[name]}: OVX, stressed days shaded", loc="left",
                             fontsize=10, weight="bold")
            held = next_moves(fear.GROUPS["oil"], CHECK_FROM)["held"].reindex(ahead.index).fillna(0)
            totals = [held.where(keep, 0).cumsum() for keep in (~on, on)]
            higher = totals[0].iloc[-1] > totals[1].iloc[-1]
            for total, color, word, lift in ((totals[0], blue, "calm days", 5 if higher else -5),
                                             (totals[1], orange, "stressed days", -5 if higher else 5)):
                row[1].plot(total.index, total, color=color, lw=1.6)
                row[1].annotate(f"{word} {total.iloc[-1]:+.0%}", (total.index[-1], total.iloc[-1]), xytext=(5, lift),
                                textcoords="offset points", va="center", color=color, weight="bold")
            row[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
            row[1].axhline(0, color="#b0b0b0", lw=1, zorder=0)
            row[1].set_title("Holding oil next day, summed by regime, before costs", loc="left", fontsize=10,
                             weight="bold")
        for ax in axes.flat:
            ax.grid(axis="y", color=tearsheet.GRID, lw=0.8)
            ax.set_axisbelow(True)
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0)
        figure.tight_layout(w_pad=3)
        figure.subplots_adjust(right=0.89)
        figure.savefig(tearsheet.CHARTS / "strategy_ovx_markov_regimes.png", dpi=130, metadata={"Software": None})
        plt.close(figure)


def follow_sides(rule: str, stress: pd.Series, days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Each market's own past-month direction; flat on calm days for "spikes only"."""
    sides = {}
    for t, frame in days.items():
        close = frame.set_index("end")["close"]
        past = close.shift(TREND_DAYS)
        sides[t] = np.sign(close / past - 1).where(past.notna()).reindex(stress.index)
    table = pd.DataFrame(sides)
    return table.mul(stress.astype(float), axis=0) if rule == "spikes only" else table


def follow_targets(sides: pd.DataFrame, days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Equal-risk weights, as fear.targets, with a side for each market."""
    table = pd.DataFrame({t: fear.targets(sides[t].dropna(), {t: days[t]})[t] for t in days}).ffill()
    table = table.div(table.notna().sum(axis=1), axis=0)
    return table.where(table.ne(table.shift()) | table.isna()).dropna(how="all")


def setup(reading: tuple[str, str, str], stage: str):
    rule, group, frequency = reading
    end = STAGE_END[stage]
    days = {t: trend.days_for(t) for t in fear.GROUPS[group]}
    days = {t: d[d["end"] < end].reset_index(drop=True) for t, d in days.items()}
    stress = chance("spikes", end) > 0.5
    return days, stress, fear.decisions(follow_sides(rule, stress, days), frequency)


def evaluate(job) -> tuple[dict, list[dict], pd.Series]:
    reading, stage = job
    rule, group, frequency = reading
    days, stress, sides = setup(reading, stage)
    start = None if stage == "build" else CHECK_FROM

    def result(wanted=sides, funding="zero", cost=1.0, markets=days):
        table = follow_targets(wanted, markets)
        return part(active(simulate(markets, table, funding, cost), table), start)

    def total(**changed):
        equity = result(**changed)
        return equity.iloc[-1] / equity.iloc[0] - 1

    name = {"rule": rule, "group": group, "frequency": frequency, "stage": stage}
    main = simulate(days, follow_targets(sides, days), "zero")
    equity, p = result(), main.parts()
    row = {**name, "from": equity.index[0].date(), "to": equity.index[-1].date(), "orders": len(main.fills),
           "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])
    row["return_1.5x_costs"], row["return_no_costs"] = total(cost=1.5), total(cost=1e-9)
    row["return_stressed_funding"] = total(funding="stressed")
    row["return_without_best_month"] = without_best_month(equity)
    left = {t: total(wanted=sides.drop(columns=t), markets={k: v for k, v in days.items() if k != t}) for t in days}
    row["worst_left_out"] = min(left, key=left.get)
    row["return_worst_left_out"] = min(left.values())
    others = []
    for seed in range(RANDOM):
        if rule == "spikes only":
            moved = fear.decisions(follow_sides(rule, fear.rotated(stress, seed), days), frequency)
        else:
            turn = np.random.default_rng(seed).integers(1, len(sides))
            moved = pd.DataFrame(np.roll(sides.fillna(0).to_numpy(), turn, axis=0), sides.index, sides.columns)
        returns = daily_returns(result(wanted=moved))
        if returns.std() > 0:  # a draw that never trades says nothing
            others.append(sharpe(returns, draws=1)[0])
    row["random_sharpe_median"] = np.median(others)
    row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s in others]) * 100
    if stage == "final":
        for word, piece in (("2024_2025", part(equity, None, FINAL_FROM)), ("2026", part(equity, FINAL_FROM))):
            row[f"return_{word}"] = piece.iloc[-1] / piece.iloc[0] - 1
    periods = [{**name, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename("/".join(reading))


def run_stage(stage: str, chosen: list[tuple[str, str, str]]) -> None:
    with ProcessPoolExecutor() as pool:
        done = list(pool.map(evaluate, [(c, stage) for c in chosen]))
    table = pd.DataFrame([d[0] for d in done])
    returns = pd.concat([d[2] for d in done], axis=1).fillna(0.0)
    table["chance_if_no_edge"] = best_of_many(returns, tries=TRIES).to_numpy()
    periods = pd.DataFrame([p for d in done for p in d[1]])
    table.round(4).to_csv(TABLES / f"strategy_ovx_markov_{stage}.csv", index=False)
    periods.round(4).to_csv(TABLES / f"strategy_ovx_markov_{stage}_periods.csv", index=False)
    print(table.round(3).T.to_string())
    print(periods.pivot(index="period", columns=["rule", "group", "frequency"], values="return").round(2).to_string())


def report() -> None:
    """Statistics and charts of what was already opened. Runs no new stage."""
    readings = []
    for reading in READINGS:
        stage = "build" if reading in STOPPED_EARLY else "check"
        days, stress, sides = setup(reading, stage)
        targets = follow_targets(sides, days)
        hold = follow_targets(sides.notna().astype(float).where(sides.notna()), days)
        result = simulate(days, targets, "zero")
        readings.append(tearsheet.Reading(
            f"{reading[1].capitalize()}, {reading[0]}, {reading[2]}", result, active(result, targets),
            None if stage == "build" else CHECK_FROM,
            {"Before fees and spread": active(simulate(days, targets, "zero", 1e-9), targets),
             "Long all the time at the same risk": active(simulate(days, hold, "zero"), hold)}))
    tearsheet.save("strategy_ovx_markov", "OVX Markov regimes, following the past month: cumulative P&L, share of "
                   "starting account", readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["regimes", "compare", *STAGE_END, "report"])
    parser.add_argument("--readings", nargs="+", metavar="RULE:GROUP:FREQUENCY",
                        help="readings still alive; default all")
    args = parser.parse_args()
    if args.stage in STAGE_END:
        run_stage(args.stage, [tuple(r.split(":")) for r in args.readings] if args.readings else READINGS)
        return
    if args.stage == "report":
        report()
        return
    if args.stage == "regimes":
        with ProcessPoolExecutor() as pool:
            list(pool.map(build_regimes, MODELS))
        return
    table = compare()
    table.round(3).to_csv(TABLES / "strategy_ovx_markov_compare.csv", index=False)
    regime_chart()
    print(table.round(2).to_string())


if __name__ == "__main__":
    main()
