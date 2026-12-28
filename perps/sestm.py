"""Sentiment learned from returns: SESTM of Ke, Kelly and Xiu (2019), https://www.nber.org/papers/w26186.

1. Screen: keep words that come with up days clearly more, or clearly less, often than half the time.
2. Learn: how often each kept word appears in the best and in the worst news, with returns replaced by ranks.
3. Score: the tone between 0 (worst) and 1 (best) that makes an article's words most likely, pulled toward 0.5.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from itertools import product

import numpy as np
import pandas as pd
from scipy import sparse

WORD = re.compile(r"[a-z]{3,}")
STOP = frozenset("""about above after again all also and any are because been before being below between both but can could did does
doing down during each few for from further had has have having her here hers him his how into its itself just more most not now off
once only other our ours out over own same she should some such than that the their theirs them then there these they this those
through too under until very was were what when where which while who whom why will with would you your yours may might must shall
via per inc corp ltd llc com www http https said says according""".split()) - {"down", "below", "above", "under", "over"}
KEPT_WORDS = (25, 50, 100)  # positive and negative words each
RARE = (0.86, 0.88, 0.90, 0.92, 0.94)  # share of words dropped for being in too few articles
PULL = (1.0, 5.0, 10.0)
TONES = np.linspace(0.0005, 0.9995, 1999)


def words(text: str) -> Counter:
    return Counter(w for w in WORD.findall(text.lower()) if w not in STOP)


def count(bags: list[Counter], vocabulary: dict[str, int]) -> sparse.csr_matrix:
    rows, columns, values = [], [], []
    for i, bag in enumerate(bags):
        for w, n in bag.items():
            j = vocabulary.get(w)
            if j is not None:
                rows.append(i), columns.append(j), values.append(n)
    return sparse.csr_matrix((values, (rows, columns)), shape=(len(bags), len(vocabulary)), dtype=float)


def make_vocabulary(bags: list[Counter]) -> dict[str, int]:
    seen = Counter(w for bag in bags for w in bag)
    return {w: j for j, w in enumerate(sorted(seen))}


@dataclass
class Model:
    kept: list[str]
    positive: np.ndarray  # share of the kept words' mentions in the best news
    negative: np.ndarray
    share_up: np.ndarray  # how often each word came with an up day
    pull: float

    def score(self, bags: list[Counter]) -> np.ndarray:
        """One tone an article; 0.5 when it has none of the kept words."""
        d = count(bags, {w: j for j, w in enumerate(self.kept)})
        return tone(d, self.positive, self.negative, self.pull)


def tone(d: sparse.csr_matrix, positive: np.ndarray, negative: np.ndarray, pull: float) -> np.ndarray:
    mix = np.outer(positive, TONES) + np.outer(negative, 1 - TONES)
    total = np.asarray(d.sum(axis=1)).ravel()
    fit = np.asarray(d @ np.log(np.maximum(mix, 1e-12))) / np.maximum(total, 1)[:, None]
    fit = fit + pull * np.log(TONES * (1 - TONES))
    return np.where(total > 0, TONES[fit.argmax(axis=1)], 0.5)


def ranks(y: np.ndarray) -> np.ndarray:
    return pd.Series(y).rank().to_numpy() / len(y)


def fit(d: sparse.csr_matrix, y: np.ndarray, vocabulary: dict[str, int], kept: int, rare: float, pull: float) -> Model:
    has = (d > 0).astype(float)
    articles = np.asarray(has.sum(axis=0)).ravel()
    up = np.asarray(has.T @ (y > 0).astype(float)).ravel()
    common = articles >= max(np.quantile(articles[articles > 0], rare), 2)
    share = np.where(common, up / np.maximum(articles, 1), np.nan)
    # The usual share of up days, so that a rising market does not make every word positive.
    lean = share - (y > 0).mean()
    order = np.argsort(np.where(np.isnan(lean), 0, lean), kind="stable")
    chosen = [j for j in [*order[:kept], *order[::-1][:kept]] if common[j] and lean[j] != 0]
    chosen = np.array(sorted(set(chosen)))
    part = d[:, chosen]
    total = np.asarray(part.sum(axis=1)).ravel()
    use = total > 0
    shares = sparse.diags(1 / total[use]) @ part[use]
    p = ranks(y)[use]
    w = np.vstack([p, 1 - p])
    topics = np.linalg.solve(w @ w.T, w @ shares.toarray()).T
    topics = np.maximum(topics, 0)
    topics = topics / topics.sum(axis=0)
    names = np.array(list(vocabulary))
    return Model(list(names[chosen]), topics[:, 0], topics[:, 1], share[chosen], pull)


def train(bags: list[Counter], y: np.ndarray, check: np.ndarray) -> tuple[Model, dict]:
    """Choose the settings on the articles marked ``check``, then refit on all of them."""
    y = np.asarray(y, dtype=float)
    early = [b for b, c in zip(bags, check, strict=True) if not c]
    late = [b for b, c in zip(bags, check, strict=True) if c]
    vocabulary = make_vocabulary(early)
    d, goal = count(early, vocabulary), ranks(y[check])
    best = None
    for kept, rare in product(KEPT_WORDS, RARE):
        model = fit(d, y[~check], vocabulary, kept, rare, 1.0)
        seen = count(late, {w: j for j, w in enumerate(model.kept)})
        for pull in PULL:
            loss = np.abs(tone(seen, model.positive, model.negative, pull) - goal).mean()
            if best is None or loss < best[0] - 1e-12:
                best = loss, {"kept": kept, "rare": rare, "pull": pull}
    vocabulary = make_vocabulary(bags)
    return fit(count(bags, vocabulary), y, vocabulary, **best[1]), {**best[1], "check_loss": best[0]}
