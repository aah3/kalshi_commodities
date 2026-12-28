"""From headlines to a daily risk index: filter, embed, score, summarize by day, standardize.

python -m perps.news_index models              # download the embedding models once, 100 MB
python -m perps.news_index score FACTOR        # embed and score a factor's headlines

Nothing here reads a price. Everything on day D uses headlines seen by 2 PM New York on D, half an hour before
oil settles, and is standardized against earlier days only.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import requests

from perps import config, headlines
from perps.news_factors import FACTORS, Factor

MODELS_DIR = config.DATA_DIR / "models"
OUT = config.DATA_DIR / "clean" / "news_index"
HUB = "https://huggingface.co"
# Name: repository, pinned version, network file, which output to pool. The first is the one used; the others check it.
MODELS = {
    "minilm": ("Xenova/all-MiniLM-L6-v2", "751bff37182d3f1213fa05d7196b954e230abad9", "onnx/model_quantized.onnx", "mean"),
    "bge": ("Xenova/bge-small-en-v1.5", "ea104dacec62c0de699686887e3f920caeb4f3e3", "onnx/model_quantized.onnx", "first"),
    "potion": ("minishlab/potion-base-8M", "bf8b056651a2c21b8d2565580b8569da283cab23", "model.safetensors", "lookup"),
}
MAIN_MODEL = "minilm"
BLOCK = 20_000  # headlines scored in one go
LONGEST = 32  # word pieces; headlines are shorter

CUT = 14  # New York hour. News seen later belongs to the next session.
WINDOW = 120  # sessions used to standardize, all before the day itself
SHORTEST = 60
FEWEST = 20  # headlines a day; fewer is flagged
PULL = 20  # a day's average is pulled to the recent average as if by this many typical headlines
FEWEST_FILES = 0.5  # share of a session's files that must exist
WARM_UP_END = "2015-12-31"  # headlines up to here set the cut-off for a strong headline, and are used for nothing else
LOADINGS_END = "2016-12-31"  # the principal component's weights come from sessions up to here
STRONG = 0.75  # quantile of warm-up scores above which a headline counts as strong
CLIP = 5.0


# Which headlines, and which session they belong to

def matches(text: pd.Series, factor: Factor) -> pd.Series:
    keep = pd.Series(True, text.index)
    for pattern in factor.about:
        keep &= text.str.contains(pattern, regex=True)
    if factor.never:
        keep &= ~text.str.contains(factor.never, regex=True)
    return keep


def session(seen: pd.Series, trading_days: pd.DatetimeIndex) -> pd.Series:
    """The trading day whose settlement comes first after the headline. After 2 PM, weekends and holidays roll on."""
    local = seen.dt.tz_convert(config.EASTERN).dt.tz_localize(None)
    day = local.dt.normalize() + pd.to_timedelta((local - local.dt.normalize() > pd.Timedelta(hours=CUT)).astype(int), "D")
    spot = trading_days.searchsorted(day)
    known = spot < len(trading_days)
    return pd.Series(trading_days[np.minimum(spot, len(trading_days) - 1)], seen.index).where(known)


def filtered(factor: Factor) -> pd.DataFrame:
    parts = []
    for path in sorted((headlines.OUT / "kept").glob("*.parquet")):
        month = pd.read_parquet(path)
        parts.append(month[matches(month["headline"], factor)])
    return pd.concat(parts, ignore_index=True)


# Embedding

def fetch_models() -> None:
    for name, (repo, version, network, _) in MODELS.items():
        folder = MODELS_DIR / name
        folder.mkdir(parents=True, exist_ok=True)
        for file in (network, "tokenizer.json"):
            path = folder / file.split("/")[-1]
            if not path.exists():
                got = requests.get(f"{HUB}/{repo}/resolve/{version}/{file}", timeout=300)
                got.raise_for_status()
                path.write_bytes(got.content)


class Embedder:
    """Sentence vectors of length one. ``raw`` keeps the length, for the distance check."""

    def __init__(self, name: str = MAIN_MODEL):
        from tokenizers import Tokenizer

        _, _, network, self.pool = MODELS[name]
        folder = MODELS_DIR / name
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(LONGEST)
        if self.pool == "lookup":
            from safetensors.numpy import load_file

            self.tokenizer.no_padding()
            self.table = load_file(folder / network.split("/")[-1])["embeddings"].astype(np.float32)
        else:
            import onnxruntime

            self.tokenizer.enable_padding()
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 1  # speed comes from scoring blocks side by side
            self.run = onnxruntime.InferenceSession(str(folder / network.split("/")[-1]), options, providers=["CPUExecutionProvider"])
            self.inputs = {i.name for i in self.run.get_inputs()}

    def raw(self, texts: list[str], batch: int = 256) -> np.ndarray:
        # Similar lengths together, so that little is spent on padding.
        order = np.argsort([len(t) for t in texts], kind="stable")
        parts = [self._batch([texts[i] for i in order[k:k + batch]]) for k in range(0, len(texts), batch)]
        out = np.empty((len(texts), parts[0].shape[1]), dtype=np.float32)
        out[order] = np.concatenate(parts)
        return out

    def __call__(self, texts: list[str]) -> np.ndarray:
        values = self.raw(texts)
        return values / np.maximum(np.linalg.norm(values, axis=1, keepdims=True), 1e-9)

    def _batch(self, texts: list[str]) -> np.ndarray:
        coded = self.tokenizer.encode_batch(texts, add_special_tokens=self.pool != "lookup")
        if self.pool == "lookup":
            return np.stack([self.table[c.ids].mean(0) if c.ids else np.zeros(self.table.shape[1], np.float32) for c in coded])
        ids, mask = (np.array([getattr(c, k) for c in coded], dtype=np.int64) for k in ("ids", "attention_mask"))
        feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        hidden = self.run.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
        if self.pool == "first":
            return hidden[:, 0]
        weight = mask[..., None].astype(np.float32)
        return (hidden * weight).sum(1) / weight.sum(1)


def many_scores(texts: list[str], factor: Factor, model: str) -> pd.DataFrame:
    # Sorted by length first: blocks of like headlines need little padding.
    order = sorted(texts, key=len)
    blocks = [order[k:k + BLOCK] for k in range(0, len(order), BLOCK)]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        parts = list(pool.map(scores, blocks, [factor] * len(blocks), [model] * len(blocks)))
    return pd.concat([p.set_index(pd.Index(b, name="headline")) for b, p in zip(blocks, parts, strict=True)])


def scores(texts: list[str], factor: Factor, model: str = MAIN_MODEL) -> pd.DataFrame:
    """Every way of scoring a headline, one column each. ``score`` is the one used: average cosine similarity."""
    embed = Embedder(model)
    values = embed.raw(texts)
    length = np.maximum(np.linalg.norm(values, axis=1, keepdims=True), 1e-9)
    unit = values / length
    main = embed(list(factor.premises))
    out = {"score": (unit @ main.T).mean(1), "score_max": (unit @ main.T).max(1),
           "easing": (unit @ embed(list(factor.easing)).T).mean(1)}
    center = embed.raw(list(factor.premises))
    out["nearness"] = -np.mean([np.linalg.norm(values - c, axis=1) for c in center], axis=0)
    for k, words in enumerate(factor.rewordings, 1):
        out[f"reworded_{k}"] = (unit @ embed(list(words)).T).mean(1)
    # Above zero: closer to escalation than to its opposite.
    out["direction"] = out["score"] - out["easing"]
    return pd.DataFrame(out).astype("float32")


def scored(factor: Factor, trading_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Every filtered headline with its session and scores. Sites repeat agency stories, so one row a wording a session."""
    path = OUT / factor.name / "scored.parquet"
    if not path.exists():
        raise FileNotFoundError(f"run: python -m perps.news_index score {factor.name}")
    table = pd.read_parquet(path)
    table["session"] = session(table["seen"], trading_days)
    return table.dropna(subset=["session"])


# One day at a time

def coverage(trading_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Files found and pages listed in each session, for all news."""
    log = headlines.log()
    log["session"] = session(log["seen"], trading_days)
    found = log["status"].eq(200) & log["listed"].gt(0)
    return pd.DataFrame({"files": found.groupby(log["session"]).mean(), "pages": log.groupby("session")["usable"].sum()})


def daily(table: pd.DataFrame, cover: pd.DataFrame, column: str, strong: float) -> pd.DataFrame:
    """A row per session: what the scores of that day's headlines look like.

    attention: total score above the strong mark, per 10,000 pages of all news. It rises when more of the world's
    news is about the factor and when that news fits the premises better, but not when the news grows as a whole.
    """
    once = table.drop_duplicates(["session", "headline"])
    group = once.groupby("session")[column]
    out = pd.DataFrame({"mean": group.mean(), "median": group.median(), "std": group.std(), "skew": group.skew(),
                        "count": group.size()}).reindex(cover.index)
    out["count"] = out["count"].fillna(0).astype(int)
    above = (table[column] - strong).clip(lower=0).groupby(table["session"]).sum()
    out["attention"] = 1e4 * above.reindex(cover.index).fillna(0) / cover["pages"].where(cover["pages"] > 0)
    out["share"] = table.groupby("session").size().reindex(cover.index).fillna(0) / cover["pages"].where(cover["pages"] > 0)
    out["pages"], out["files"] = cover["pages"], cover["files"]
    gone = out["files"] < FEWEST_FILES
    out.loc[gone, ["mean", "median", "std", "skew", "attention", "share"]] = np.nan
    out["missing"], out["few"] = gone, out["count"] < FEWEST
    # Few headlines make a noisy average: pull it toward what was usual before today.
    for c in ("mean", "median", "std", "skew"):
        usual = out[c].shift(1).rolling(WINDOW, min_periods=SHORTEST).mean()
        pulled = (out["count"] * out[c] + PULL * usual) / (out["count"] + PULL)
        out[c] = pulled.where(usual.notna(), out[c])
    return out


def standard(series: pd.Series, window: int = WINDOW, ewma: bool = False) -> pd.Series:
    """Distance from the average of earlier sessions, in their standard deviations. The day itself is never in the average."""
    past = series.shift(1)
    roll = past.ewm(halflife=window / 4, min_periods=SHORTEST) if ewma else past.rolling(window, min_periods=min(SHORTEST, window))
    return ((series - roll.mean()) / roll.std()).clip(-CLIP, CLIP)


def candidates(stats: pd.DataFrame, window: int = WINDOW, ewma: bool = False) -> pd.DataFrame:
    """Ways to turn the day's statistics into one index. The choice between them never looks at prices."""
    def z(series):
        return standard(series, window, ewma)

    attention = np.log1p(stats["attention"])
    four = pd.DataFrame({"mean": z(stats["mean"]), "std": z(stats["std"]), "skew": z(stats["skew"]), "attention": z(attention)})
    warm = four[:LOADINGS_END].dropna()
    values, vectors = np.linalg.eigh(warm.corr())
    first = vectors[:, -1] * np.sign(vectors[:, -1].sum())
    usual = attention.shift(1).ewm(halflife=10, min_periods=SHORTEST).mean()
    surprise = attention - usual
    jump = z(surprise)
    out = pd.DataFrame({
        "mean": four["mean"],
        "moments": four[["mean", "std", "skew"]].mean(axis=1, skipna=False),
        "attention": four["attention"],
        "component": (four @ first / np.sqrt(values[-1])).where(four.index > LOADINGS_END),
        "surprise": jump,
        "shocks": jump.clip(lower=0).fillna(0).ewm(halflife=5).mean().where(jump.notna()),
    })
    # The warm-up set the strong mark, so an index inside it would not be honest.
    out.loc[out.index <= WARM_UP_END] = np.nan
    return out


def strong_mark(table: pd.DataFrame, column: str, strong: float = STRONG) -> float:
    return float(table.loc[table["session"] <= WARM_UP_END, column].quantile(strong))


def index(factor: Factor, trading_days: pd.DatetimeIndex, column: str = "score", window: int = WINDOW,
          ewma: bool = False, strong: float = STRONG, table: pd.DataFrame | None = None, cover: pd.DataFrame | None = None) -> pd.DataFrame:
    table = scored(factor, trading_days) if table is None else table
    cover = coverage(trading_days) if cover is None else cover
    stats = daily(table, cover, column, strong_mark(table, column, strong))
    return stats.join(candidates(stats, window, ewma).add_prefix("z_"))


# Running

def score(factor: Factor, models=tuple(MODELS)) -> None:
    folder = OUT / factor.name
    folder.mkdir(parents=True, exist_ok=True)
    table = filtered(factor)
    log = headlines.log()
    print(f"{len(table):,} of {log['usable'].sum():,} usable headlines pass the filter ({len(table) / log['usable'].sum():.2%})")
    words = pd.Index(table["headline"].unique())
    print(f"{len(words):,} different wordings")
    for model in models:
        path = folder / f"scores_{model}.parquet"
        old = pd.read_parquet(path) if path.exists() else None
        new = list(words) if old is None else list(words.difference(old.index))
        if new:
            fresh = many_scores(new, factor, model)
            old = fresh if old is None else pd.concat([old, fresh])
            old.to_parquet(path)
        print(f"{model}: {len(new):,} scored", flush=True)
        columns = old if model == MAIN_MODEL else old[["score"]].rename(columns={"score": f"score_{model}"})
        table = table.join(columns, on="headline")
    table.to_parquet(folder / "scored.parquet", compression="zstd")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["models", "score"])
    parser.add_argument("factor", nargs="?", choices=list(FACTORS))
    args = parser.parse_args()
    if args.what == "models":
        fetch_models()
    else:
        score(FACTORS[args.factor])


if __name__ == "__main__":
    main()
