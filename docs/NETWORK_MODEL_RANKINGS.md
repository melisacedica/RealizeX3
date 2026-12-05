# Computed Models A–D road rankings

On 5 December 2026, the network ranking workflow joined Person 1's actual model
scores to Person 2's canonical geometry-only exposure links and the complete
DN15 single-link consequence assessment. The shared output is
`data/shared/lii_rankings.parquet`, with its source manifest beside it.
These are computed prioritization indices; physical exposure and historical
validation remain pending.

The [interpretation review](NETWORK_RANKING_REVIEW.md) traces the contributing
slopes, checks 30/60/120-minute ranking sensitivity, and records the model-design,
historical-inventory and operational limits that affect research claims.

## Coverage and method

All **255 assessed directed edges**, representing **131 physical DN15 links**,
have exposure mappings and complete Models A–D scores. There are **514 assessed
slope/edge pairs** from six EGMS-observed slopes (`1`, `2`, `5`, `6`, `15`, `16`).
None of the assessed links relies on Person 1's static-prior fallback units.
Another **5,013 mapped directed edges** fall outside the consequence assessment;
`coverage.csv` records them as `not_simulated` rather than assigning zero risk.

For each model `m`, the existing calculation is:

```text
risk_m(e) = LII(e) * max_s(H_m(s) * exposure_weight(s,e) * category_weight(s,e))
```

LII uses the completed GHSL-weighted assessment, the 60 minute delay cap and the
two Bicaz/Târgu Neamț hospital proxies. Category weights are direct=1,
probable=0.5 and indirect_or_uncertain=0.25. Person 2's geometric exposure weights
are used as supplied, rounded to four decimal places. Rank ties share the
minimum rank. Scores are dimensionless model-weighted consequence indices;
they do not quantify annual failure probabilities.

All assessed exposure pairs carry the producer's `direct` label. This explains
why the direct-only and equal-category sensitivity variants reproduce the
baseline exactly; these variants do not test mixed uncertainty categories in
this corridor. The labels still require physical exposure review.

## C versus D

| Measure | Directed edge table | Physical-link summary |
|---|---:|---:|
| Entries | 255 | 131 |
| C–D Spearman rank correlation | 0.995189 | 0.995537 |
| Shared entries in the top ten | 10 / 10 | 9 / 10 |
| Entries whose numeric rank changes | 175 | 88 |

Reverse directions remain separate rows in the canonical shared schema. To
describe bottlenecks, `physical_link_rankings.csv` retains one representative
per closure scenario and recomputes ranks among the 131 physical links. Every
group was checked to have identical LII, risk scores and consequence indicators
across its directed representations; no extra score aggregation was introduced.

The first nine physical links are identical and in the same order under C and D.
At the top-ten boundary, `single_12213983840_2954471112_0` moves from C rank 10 to
D rank 14, while `single_13394582801_1804028866_0` moves from C rank 15 to D rank 10.
Across all physical links, the median absolute movement is one place and the
maximum is twelve places. This run shows limited changes in the leading
priorities. Whether Model D improves prediction requires independent validation.

| Physical link / closure scenario | LII | C score | D score | C rank | D rank |
|---|---:|---:|---:|---:|---:|
| `single_11599876643_4856079971_0` | 0.401357 | 0.288696 | 0.219622 | 1 | 1 |
| `single_11599876643_384755230_0` | 0.400130 | 0.287814 | 0.218951 | 2 | 2 |
| `single_384755229_384755230_0` | 0.355440 | 0.255668 | 0.194497 | 3 | 3 |
| `single_1812937442_2886965911_0` | 0.203861 | 0.146637 | 0.111553 | 4 | 4 |
| `single_384755228_4856079959_0` | 0.190644 | 0.137130 | 0.104320 | 5 | 5 |

For the alternative capped-sum aggregation, Spearman correlation with the
baseline ranges from 0.991997 to 0.996952 across Models A–D. Directed top-ten
overlap is 80% for A, B and D, and 100% for C. These diagnostics describe
sensitivity to aggregation; they do not establish which assumption is correct.

## Artifacts

Diagnostics are under `data/processed/p3_network/evaluation/`:

| File | Content |
|---|---|
| `coverage.csv` | Ranked and mapped-but-unsimulated directed edges |
| `model_comparison.csv` | Six model-pair comparisons on directed rows |
| `sensitivity_rankings.csv` | All four models under four aggregation/category variants |
| `sensitivity_comparison.csv` | Each variant compared with its model's baseline |
| `physical_link_rankings.csv` | One row per physical closure, with ranks recomputed across physical links |
| `physical_model_comparison.csv` | Six comparisons on the 131 physical links |
| `run.json` | Audit description and checksums for source inputs and all ranking artifacts |

The independent audit recalculated every risk score and rank for all four models
and all four sensitivity variants, checked correlations/top-k membership against
the exported comparisons, and verified coverage and unchanged input checksums.
All 24 protected source/consequence files remained byte-for-byte unchanged.
The outputs and diagnostics are allowlisted for a future commit.

## Reproduce

From the repository root with `.[network,dev]` installed and the generated
[shared slope handoff](SLOPE_SHARED_HANDOFF.md) available:

```bash
MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network rank \
  --edge-metrics data/processed/p3_network/dn15_full/edge_metrics.csv \
  --links data/shared/slope_edge_links.parquet \
  --hazards data/shared/slope_hazards.parquet
```

Use `--overwrite` to explicitly replace an existing shared ranking. The explicit
`--edge-metrics` selects all assessed DN15 links; the command's pilot default uses
only five physical closures. This command regenerates the canonical ranking and
the first four diagnostics above. The audited physical summaries are derived as
follows; a later run also requires refreshed audit checksums:

```python
from pathlib import Path
import pandas as pd
from bicaz_lifeline.network.evaluation import compare_models

out = Path("data/processed/p3_network/evaluation")
metrics = pd.read_csv("data/processed/p3_network/dn15_full/edge_metrics.csv")
rows = pd.read_parquet("data/shared/lii_rankings.parquet").merge(
    metrics[["edge_id", "scenario_id"]], on="edge_id", validate="one_to_one"
)
columns = ["lii", "isolated_pop", "mean_delay_min"] + [f"risk_{m}" for m in "ABCD"]
assert rows.groupby("scenario_id")[columns].nunique(dropna=False).eq(1).all().all()
counts = rows.groupby("scenario_id").size()
physical = rows.sort_values("edge_id").drop_duplicates("scenario_id").copy()
physical = physical.rename(columns={"edge_id": "representative_edge_id"})
physical["directed_edges"] = physical.scenario_id.map(counts)
for model in "ABCD":
    physical[f"rank_{model}"] = physical[f"risk_{model}"].rank(
        ascending=False, method="min"
    ).astype(int)
physical = physical.sort_values(["rank_D", "scenario_id"])
physical.to_csv(out / "physical_link_rankings.csv", index=False)
compare_models(physical.rename(columns={"scenario_id": "edge_id"})).to_csv(
    out / "physical_model_comparison.csv", index=False
)
```
