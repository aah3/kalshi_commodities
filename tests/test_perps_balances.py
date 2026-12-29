import pandas as pd

from perps import balances


def test_table_reads_months_under_their_year():
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    blank = [None] * 11
    sheet = pd.DataFrame([
        ["Table of Contents", "Table 4a"] + [None] * 24,
        [None, None, 2009, *blank, 2010, *blank],
        [None, None, *months, *months],
        [None, "Inventories"] + [None] * 24,
        ["cosxpus", "Crude", *range(24)],
        ["other", "Not used", *range(24)],
    ])
    out = balances.table(sheet)
    assert set(out["series"]) == {"COSXPUS"}
    assert out.set_index("month")["value"][pd.Period("2010-03", "M")] == 14
