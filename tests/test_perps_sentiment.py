from collections import Counter

import numpy as np
import pandas as pd
import pytest

from perps import oil_news, sestm


def made_up(n, seed, link=1.0):
    """Articles whose word mix follows a known tone, which also drives the return."""
    rng = np.random.default_rng(seed)
    good, bad = [f"good{c}" for c in "abcdefghij"], [f"bad{c}" for c in "abcdefghij"]
    plain = [f"plain{a}{b}" for a in "abcdefghijklmnop" for b in "abcdefghijklmnop"]
    tone = rng.uniform(0, 1, n)
    y = link * (tone - 0.5) + rng.normal(0, 0.2, n)
    bags = []
    for t in tone:
        k = rng.binomial(20, t)
        bags.append(Counter([*rng.choice(good, k), *rng.choice(bad, 20 - k), *rng.choice(plain, 60)]))
    return bags, y, tone


def test_finds_the_tone_behind_the_words():
    bags, y, _ = made_up(1500, 0)
    model, chosen = sestm.train(bags, y, np.arange(1500) >= 1100)
    new, _, tone = made_up(500, 1)
    assert np.corrcoef(model.score(new), tone)[0, 1] > 0.8
    weight = dict(zip(model.kept, model.positive - model.negative, strict=True))
    assert all(weight[f"good{c}"] > 0 > weight[f"bad{c}"] for c in "abcdefghij")
    assert chosen["kept"] in sestm.KEPT_WORDS


def test_no_link_gives_no_forecast():
    bags, y, _ = made_up(1500, 2, link=0.0)
    model, _ = sestm.train(bags, y, np.arange(1500) >= 1100)
    new, later, _ = made_up(1500, 3, link=0.0)
    score = model.score(new) - 0.5
    assert abs(np.sum(score * later)) < 3 * np.sqrt(np.sum(score**2) * later.var())


def test_article_without_known_words_is_neutral():
    bags, y, _ = made_up(600, 4)
    model, _ = sestm.train(bags, y, np.arange(600) >= 400)
    assert model.score([Counter({"zebra": 3}), Counter()]).tolist() == [0.5, 0.5]


def test_topics_match_the_least_squares_formula():
    bags, y, _ = made_up(300, 5)
    vocabulary = sestm.make_vocabulary(bags)
    d = sestm.count(bags, vocabulary)
    model = sestm.fit(d, y, vocabulary, 25, 0.0, 1.0)
    part = d[:, [vocabulary[w] for w in model.kept]].toarray()
    use = part.sum(1) > 0
    p = pd.Series(y).rank().to_numpy()[use] / 300
    guess = np.linalg.lstsq(np.column_stack([p, 1 - p]), part[use] / part[use].sum(1, keepdims=True), rcond=None)[0]
    guess = np.maximum(guess, 0) / np.maximum(guess, 0).sum(1, keepdims=True)
    assert np.allclose(model.positive, guess[0]) and np.allclose(model.negative, guess[1])


@pytest.mark.parametrize(("title", "wanted"), [
    ("Crude Oil Drops As Inventories Rise", True), ("OPEC meets", True), ("Boiling point", False),
    ("Palm oil prices jump", False), ("Olive Oil Maker Beats", False), ("WTI above $60", True)])
def test_about_oil(title, wanted):
    assert oil_news.about_oil(title) is wanted


def test_archive_row_with_quotes_and_line_breaks():
    row = b'\n12.0,2015-03-04 00:00:00 UTC,"Oil ""jumps"", again",XOM,https://a.b/c,,,"First, line\nsecond ""x"" line",s,s,s,s'
    m = oil_news.ROW.search(row)
    assert m[1] == b"2015-03-04" and oil_news._plain(m[2]) == 'Oil "jumps", again'
    assert oil_news._plain(m[4]) == 'First, line second "x" line'
