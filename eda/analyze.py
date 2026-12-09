"""Predict puzzle family, cluster, and relate features to program length and to improvement.

Usage: py -3.13 eda/analyze.py  (after features.py) -> eda/scored_annotated.csv, eda/*.png, stdout summary
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.model_selection import cross_val_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ASSIGNED = [40, 98, 108, 154, 234, 248, 260, 261, 315, 323, 410, 434, 489, 503, 544, 576, 585, 713, 765, 863]
ASSIGNED = [f"scored_{i:04d}" for i in ASSIGNED]
FEATS = ["n_start", "max_start", "n_targets", "log10_limit", "log10_tmax", "log10_tmin", "log_spread",
         "close_frac", "smooth_mean", "near_smooth_mean", "start_div_mean"]

pr = pd.read_csv(os.path.join(HERE, "features_practice.csv"))
sc = pd.read_csv(os.path.join(HERE, "features_scored.csv"))

# 1. family classifier trained on the labelled practice set
rf = RandomForestClassifier(n_estimators=400, random_state=0)
acc = cross_val_score(rf, pr[FEATS], pr["family"], cv=5)
rf.fit(pr[FEATS], pr["family"])
sc["family_pred"] = rf.predict(sc[FEATS])
sc["family_conf"] = rf.predict_proba(sc[FEATS]).max(axis=1).round(2)
print(f"family classifier 5-fold accuracy on practice: {acc.mean():.3f} ± {acc.std():.3f}")
imp = sorted(zip(rf.feature_importances_, FEATS), reverse=True)
print("feature importance:", ", ".join(f"{f} {v:.2f}" for v, f in imp[:6]))
print("\npredicted family counts (scored):")
print(sc["family_pred"].value_counts().to_string())

# 2. unsupervised clusters, to check the families are real structure
X = StandardScaler().fit_transform(sc[FEATS])
km = KMeans(n_clusters=5, n_init=20, random_state=0).fit(X)
sc["cluster"] = km.labels_
print("\ncluster x predicted family:")
print(pd.crosstab(sc["cluster"], sc["family_pred"]).to_string())

# 3. length, excess over lower bound, and our own solver-to-solver improvement
sc["excess"] = sc["len_best"] - sc["lower_bound"]
sc["ops_per_target"] = (sc["len_best"] / sc["lower_bound"].clip(lower=1)).round(2)
sc["gain_base_to_best"] = sc["len_baseline"] - sc["len_best"]
sc["gain_s2_to_best"] = sc["len_solver2"] - sc["len_best"]
sc["gain_rel"] = (sc["gain_base_to_best"] / sc["len_baseline"]).round(3)
print("\nby predicted family (means):")
g = sc.groupby("family_pred")
print(g[["lower_bound", "len_baseline", "len_solver2", "len_best", "ops_per_target",
         "gain_base_to_best", "gain_s2_to_best"]].mean().round(1).to_string())
print("\nshare of total score:", (g["len_best"].sum() / sc["len_best"].sum()).round(3).to_dict())
print(f"total len_best {sc['len_best'].sum()}, total lower bound {sc['lower_bound'].sum()}")

print("\nSpearman correlation with ops_per_target and with relative gain:")
cor = sc[FEATS + ["ops_per_target", "gain_rel"]].corr(method="spearman")[["ops_per_target", "gain_rel"]]
print(cor.drop(["ops_per_target", "gain_rel"]).round(2).to_string())

# 4. assigned puzzles
sc["assigned"] = sc["id"].isin(ASSIGNED)
sc["ops_pct"] = sc["ops_per_target"].rank(pct=True).round(2)
sc["gain_pct"] = sc["gain_s2_to_best"].rank(pct=True).round(2)
cols = ["id", "family_pred", "family_conf", "cluster", "n_start", "n_targets", "lower_bound", "log10_limit",
        "len_baseline", "len_solver2", "len_best", "ops_per_target", "ops_pct", "gain_s2_to_best", "gain_pct"]
a = sc[sc["assigned"]][cols]
print("\nassigned puzzles:")
print(a.to_string(index=False))
print("\nassigned vs all, family mix:")
print(pd.concat([sc["family_pred"].value_counts(normalize=True).rename("all"),
                 a["family_pred"].value_counts(normalize=True).rename("assigned")], axis=1).round(2).to_string())

sc.to_csv(os.path.join(HERE, "scored_annotated.csv"), index=False)

# 5. plots
colors = {f: c for f, c in zip(sorted(sc["family_pred"].unique()),
                                ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"])}
fig, ax = plt.subplots(1, 2, figsize=(13, 5))
for f, d in sc.groupby("family_pred"):
    ax[0].scatter(d["log_spread"], d["near_smooth_mean"], s=10, alpha=.6, label=f, c=colors[f])
    ax[1].scatter(d["lower_bound"], d["len_best"], s=10, alpha=.6, label=f, c=colors[f])
aa = sc[sc["assigned"]]
for k in (0, 1):
    xs, ys = (aa["log_spread"], aa["near_smooth_mean"]) if k == 0 else (aa["lower_bound"], aa["len_best"])
    ax[k].scatter(xs, ys, s=60, facecolors="none", edgecolors="k", label="assigned")
ax[0].set(xlabel="log10 spread of targets", ylabel="mean near-smoothness", title="Puzzle families (predicted)")
ax[1].set(xlabel="lower bound (new targets)", ylabel="our best length", title="Length vs lower bound")
ax[1].plot([0, 35], [0, 35], "k--", lw=.7)
ax[0].legend(fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(HERE, "families.png"), dpi=110)
print("\nwrote eda/scored_annotated.csv, eda/families.png")
