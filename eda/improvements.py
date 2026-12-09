"""Which puzzles improved in public notebooks, per cluster and per subgroup.

Usage: py -3.13 eda/improvements.py  (after features.py with pub_* columns and analyze.py)
"improved" = shorter in goodpjw2008's 9 Dec 06:38 UTC output (pub_0638) than in jinusun's 8 Dec 22:35 UTC output (pub_2235).
"""
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
s = pd.read_csv(os.path.join(HERE, "scored_annotated.csv"))
s["improved"] = s.pub_2235 > s.pub_0638
s["ops_pub"] = s.pub_0638 / s.lower_bound.clip(lower=1)
g = s.groupby("cluster").agg(n=("id", "size"), top_family=("family_pred", lambda x: x.value_counts().index[0]),
                             median_log10_limit=("log10_limit", "median"), ops_per_target=("ops_pub", "mean"),
                             improved=("improved", "sum"))
g["rate_pct"] = (100 * g.improved / g.n).round(1)
print(g.round(2).to_string())
i12 = (s.family_pred == "independent") & s.log10_limit.between(11, 12.7, inclusive="right")
print(f"independent, limit ~1e12: {s[i12].improved.sum()} of {i12.sum()} improved; others: {s[~i12].improved.sum()} of {(~i12).sum()}")
print("improved:", ", ".join(s[s.improved].id))
