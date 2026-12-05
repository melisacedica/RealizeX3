# Review of the computed road rankings

Reviewed on 5 December 2026 against the generated shared handoffs, canonical
ranking and all 131 physical-link scenarios. The numerical integration passed:
source identities, exposure formula, risk calculations, rank assignment,
coverage and sensitivity outputs agree with their recorded inputs. This review
addresses interpretation and additional sensitivity; it leaves the canonical
60-minute ranking unchanged.

The outputs support a reproducible **preliminary, model-conditioned road
prioritization**. Validated prediction or operational routing claims require
the additional work below.

## Findings that affect research claims

### C versus D compares alternative scores, not a nested rainfall increment

`insar_hydro/models.py` constructs Model C from fitted segment velocities and
change-point evidence. Model D constructs a separate index from hydro-response
coherence, significant coherence area and lag correlation, gated by displacement
activity. D does not consume `H_C` or extend C's fitted predictor with rainfall.
See `compute_model_c_changepoints` and `compute_model_d_hydro_wtc`, particularly
the score formulas around lines 743–753 and 1133–1142.

Consequently, the current result can be described as **comparison of temporal
kinematic and hydro-response prioritization scores**. It cannot establish the
incremental predictive benefit of adding rainfall to the same Model C. That
research claim would require a controlled C-versus-C-plus-rainfall design,
common validation outcomes and a defined performance measure. Align the paper's
wording with the implemented models, or agree that additional experiment before
claiming incremental improvement. No model formulas were changed in this review.

### Historical inventory is unsuitable as independent validation until audited

`extract_cimpoesu_2025.py` forces a target count of 73: it can remove nearby
detections and insert snapped midpoint records when fewer points are found
(lines 115–135). It assigns evenly spaced chainages using `linspace` (line 141),
location sectors by row index, and the rehabilitation flag `True` to every row
(lines 143–162). The exported schema does not distinguish detected symbols
from any inserted midpoint records. This review did not rerun the extraction
or establish how many rows, if any, were inserted in the recorded run.

The 73 current records map to only **13 assessed physical links**, with as many
as **19 records on one link**. They are not 73 independent road-segment tests.
The all-true rehabilitation column also provides no contrasting group.

Before validation, preserve the actual digitized detections and their source
evidence, audit the georeferencing, distinguish interpolated records, and define
the spatial unit and validation sampling protocol. Absence of a recorded impact
must not automatically be treated as an observed negative. Historical records
were not used to calculate the rankings or to claim predictive accuracy here.

### Broad slope units and LII dominate the apparent ranking stability

Only six slope units contribute to the assessed corridor. Their reported areas
range from **9.81 to 184.48 km²**. Of 514 assessed slope/edge pairs, **432 have
zero recorded distance** and **408 have contact ratio 1**. Slope `16`, approximately
**96.79 km²**, supplies the winning hazard score for the leading nine physical
links under both C and D. Those links share the same per-slope score within each
model; the first seven also have exposure weight 1, while the other two have
slightly smaller geometric weights. The C/D hazard ratio is constant within
this subset, so their relative ordering agrees and strongly follows LII weighted
by the common geometry proxy.

| Model | Physical-link Spearman correlation between LII and risk score |
|---|---:|
| A | 0.998986 |
| B | 0.997694 |
| C | 0.997256 |
| D | 0.998756 |

This explains why the top priorities change little across models. It is not
evidence that rainfall contains no useful information: broad spatial units,
exposure aggregation and a common consequence measure constrain this comparison.
Describe the results at the scale supported by the slope delineation. More
localized hazard attribution would require reviewed sub-units or a physically
supported runout/exposure method, followed by updated team handoffs.

## Sensitivity reviewed at physical-link level

The review holds hazards and geometric exposures fixed and applies the existing
30/60/120-minute LII values to each physical link. The 60-minute results reproduce
the canonical ranking; risk scores decrease monotonically as the delay cap
increases. Rank changes are measured against the 60-minute max-aggregation
baseline across 131 physical links, with minimum ranks for ties.

| Variant | C top-ten overlap | D top-ten overlap | Maximum C rank movement | Maximum D rank movement |
|---|---:|---:|---:|---:|
| Direct-only categories | 10/10 | 10/10 | 0 | 0 |
| Equal category weights | 10/10 | 10/10 | 0 | 0 |
| Capped-sum aggregation | 9/10 | 9/10 | 12 | 17 |
| 30-minute delay cap | 8/10 | 9/10 | 20 | 27 |
| 120-minute delay cap | 10/10 | 10/10 | 2 | 0 |

The highest-priority link remains
`single_11599876643_4856079971_0` under C and D at all three caps. Its LII is
0.429229 at 30 minutes, 0.401357 at 60 minutes and 0.215730 at 120 minutes.
Its modeled closure adds a population-weighted 25.89 minutes among residents
retaining access and newly isolates no allocated residents from both hospitals.
The earlier case map remains applicable to these fixed routes.

All 514 assessed pairs carry the producer's `direct` label, so unchanged
category-variant rankings are expected. The label is assigned partly from EGMS
point counts and distance in the P2 generator (lines 120–128), rather than
independent evidence of a direct physical impact path. The current variants
do not establish robustness to uncertain exposure mechanisms.

## Operational assumptions to review first

The leading link is a short DN15 segment immediately near the Bicaz hospital
proxy. Its importance is conditional on that service location and the modeled
access roads. The recorded example origin changes from 2.7 minutes to Bicaz
hospital to 71.4 minutes to Târgu Neamț after closure. Verify the hospital vehicle
entrance and eligible service access before presenting that change operationally.
Both facility points are explicitly marked as provisional proxies in
`network/pilot/facilities.csv`.

The exported road geometry bounds are approximately
`[25.62449, 46.75538, 26.41681, 47.28748]`, smaller than the configured extended
network bbox `[25.30, 46.60, 26.65, 47.45]`. Larger-extent detour sensitivity and
road-passability checks remain outstanding. These limits do not invalidate
the computed routes within the frozen graph, but they bound their interpretation.

## Review artifacts and practical next steps

The following compact artifacts are under `data/processed/p3_network/evaluation/`:

- `review_attribution.csv`: winning slope IDs and weighted hazard scores for
  every assessed directed edge under each model, including ties.
- `review_delay_cap_rankings.csv`: all four model scores and ranks at all three
  delay caps, one row per physical link and cap (393 rows).
- `review_sensitivity_summary.csv`: physical-link top-ten changes, correlations,
  maximum rank movements and entered/removed priorities for each variant.
- `review_summary.json`: attribution, spatial-scale and inventory concentration
  diagnostics.
- `review.manifest.json`: hashes of all review inputs, including the inspected
  source code and assumptions, and hashes of these review artifacts.

The review is derived from existing outputs: `H_m * exposure * category_weight`
is grouped by directed edge to trace the maximum; equal directed representations
are collapsed to physical closure scenarios; that fixed hazard is multiplied
by each scenario's exported per-cap LII and ranks are recomputed. The baseline
60-minute scores/ranks, monotonic cap behavior and unchanged input hashes were
checked explicitly. No graph download, origin resnapping, hazard rescore or
historical validation was performed.

Before submission:

1. Use the supported preliminary interpretation and explain the non-nested C/D
   comparison in the paper and presentation.
2. Verify the leading case's hospital entrance/access and check the regional
   detour assumption; retain the provisional service qualification meanwhile.
3. Audit the historical extraction before any accuracy, improvement or validation
   statistics are reported.
4. Present physical-link comparisons, the delay-cap sensitivity and the role of
   coarse slope units alongside the selected case maps.

The computational results can be reviewed and committed with these limitations
explicit. The scientific issues above do not require fabricating missing data or
silently changing the supplied Models A–D scores.
