// Publication-grade academic manuscript layout (strict <= 10 page target)
#set document(
  title: "How much does rainfall-sensitive slope scoring change road priorities along DN15 near Lake Bicaz?",
  author: ("László-Levente Lengyel", "Robert-Lucian Hatos", "Melisa Cedică"),
  keywords: (
    "Sentinel-1 InSAR",
    "European Ground Motion Service (EGMS)",
    "Wavelet transform coherence",
    "Road network vulnerability",
    "Lifeline Isolation Index",
    "Emergency healthcare access",
    "DN15",
    "Romania",
  ),
  date: datetime(year: 2026, month: 12, day: 12),
)

#set page(
  paper: "a4",
  margin: (top: 19mm, bottom: 19mm, left: 19.5mm, right: 19.5mm),
  header: context {
    if counter(page).get().first() > 1 {
      set text(font: "Source Sans Pro", size: 8pt, fill: luma(110))
      grid(
        columns: (1fr, auto),
        align(left)[_Rainfall-sensitive slope scoring and DN15 road priorities near Lake Bicaz_],
        align(right)[Bicaz Lifeline · Dec 2026],
      )
      v(-6pt)
      line(length: 100%, stroke: 0.4pt + luma(200))
    }
  },
  footer: context {
    set text(font: "Source Sans Pro", size: 8.5pt, fill: luma(100))
    align(center)[#counter(page).display("1 / 1", both: true)]
  },
)

#set text(
  font: "Libertinus Serif",
  size: 9.95pt,
  fill: rgb("#111827"),
  lang: "en",
)
#set par(justify: true, leading: 0.615em, spacing: 0.94em)
#set list(spacing: 0.53em)
#set enum(spacing: 0.53em)
#set math.equation(numbering: "(1)")
#show math.equation: set text(font: "New Computer Modern Math", size: 9.7pt)
#show math.equation.where(block: true): set block(above: 6.5pt, below: 6.5pt)

// Headings
#show heading.where(level: 1): it => {
  v(10.5pt, weak: true)
  set text(font: "Source Sans Pro", size: 11.6pt, weight: "bold", fill: rgb("#0f172a"))
  block(sticky: true, below: 5pt)[#it]
}
#show heading.where(level: 2): it => {
  v(7.8pt, weak: true)
  set text(font: "Source Sans Pro", size: 10.1pt, weight: "semibold", fill: rgb("#1e293b"))
  block(sticky: true, below: 4pt)[#it]
}
#show heading.where(level: 3): it => {
  v(5.8pt, weak: true)
  set text(font: "Source Sans Pro", size: 9.45pt, weight: "semibold", style: "italic", fill: rgb("#334155"))
  block(sticky: true, below: 3pt)[#it]
}

// Links
#show link: set text(fill: rgb("#1e40af"))

// Figures & Tables
#set figure(gap: 6pt)
#show figure.where(kind: table): set figure.caption(position: top)
#show figure.caption: it => {
  set text(font: "Source Sans Pro", size: 8.5pt, fill: rgb("#334155"))
  set par(justify: true, leading: 0.49em)
  block(width: 100%, align(left, it))
}
#show table: set text(font: "Source Sans Pro", size: 8.15pt, hyphenate: false)
#show table: set par(justify: false, leading: 0.47em)
#set table(
  stroke: (x, y) => (
    top: if y == 0 { 1.1pt + rgb("#0f172a") } else if y == 1 { 0.7pt + rgb("#334155") } else { 0.25pt + luma(220) },
    bottom: 0.7pt + rgb("#334155"),
  ),
  inset: (x: 4.3pt, y: 4.1pt),
  fill: (_, y) => if y == 0 { rgb("#f1f5f9") } else if calc.odd(y) { white } else { rgb("#f8fafc") },
)

#show raw: set text(font: "Source Code Pro", size: 8.1pt)

// --- Title Block ---
#align(center)[
  #text(font: "Source Sans Pro", size: 15.2pt, weight: "bold", fill: rgb("#0f172a"))[
    How much does rainfall-sensitive slope scoring change road priorities along DN15 near Lake Bicaz?
  ]
  #v(4.5pt)
  #text(font: "Source Sans Pro", size: 9.8pt, weight: "semibold", fill: rgb("#1e293b"))[
    László-Levente Lengyel, Robert-Lucian Hatos, Melisa Cedică
  ]
  #v(2pt)
  #text(font: "Source Sans Pro", size: 8.5pt, style: "italic", fill: luma(100))[
    Bicaz Lifeline Project — RealizeX3 · December 2026
  ]
]

#v(5pt)

// Abstract Box
#block(
  width: 100%,
  fill: rgb("#f8fafc"),
  stroke: (left: 2.5pt + rgb("#1d4ed8"), rest: 0.5pt + rgb("#e2e8f0")),
  radius: 2pt,
  inset: (x: 10pt, y: 7pt),
)[
  #text(font: "Source Sans Pro", size: 9.1pt, weight: "bold", fill: rgb("#0f172a"))[Abstract]
  #v(2pt)
  #set text(size: 8.95pt)
  #set par(leading: 0.50em)
  Slopes moving fastest under satellite radar do not automatically coincide with the road segments whose failure disrupts emergency hospital access. We evaluated how four slope-scoring formulations alter road maintenance priorities along Romania’s national highway DN15 beside Lake Izvoru Muntelui (Lake Bicaz). The four indices represent static geomorphology (Model A), linear satellite ground velocity (Model B), piecewise-linear temporal deformation with harmonic seasonality (Model C), and rainfall-displacement wavelet coherence (Model D). Combining Copernicus DEM terrain metrics, 2020–2025 Sentinel-1 European Ground Motion Service (EGMS) displacement series, and ERA5-Land daily precipitation with a directed OpenStreetMap routing graph, we simulated single-link closures across all 131 physical DN15 segments and measured travel-time impacts to two provisional hospital proxies for 23,208 assigned residents. At the hillslope scale, temporal deformation (C) and rainfall synchronization (D) diverged markedly across the 19 radar-observed units (Spearman $rho = 0.516$; two of top five shared) and across the six units bordering assessed roads ($rho = 0.429$). When multiplied by the Lifeline Isolation Index (LII), however, composite physical-link priorities converged ($rho = 0.9955$), preserving the top nine links in identical order and retaining nine of the top ten. Three structural features drive this agreement: one 96.79 km#super[2] semi-basin (`S16`) supplies the dominant hazard multiplier to all nine leading links; nonzero LII values vary by more than 60-fold across the corridor (0.0065 median to 0.4014 maximum), overshadowing Model D’s 1.22-fold spread across contributing slopes (0.449–0.547); and Models C and D are parallel non-nested indices rather than controlled ablations. Closing the highest-ranked link beside the Bicaz hospital proxy disconnects zero modeled origins yet adds 25.9 minutes to the population-weighted mean trip (LII = 0.4014), showing why binary isolation metrics miss severe lifeline degradation. Consequently, corridor priorities hinge more on detour topology and spatial attribution scale than on slope-index formulation, leaving the incremental predictive value of rainfall open for nested validation.

  #v(3.5pt)
  #text(font: "Source Sans Pro", size: 8.4pt, fill: rgb("#334155"))[
    *Keywords:* Sentinel-1 InSAR · European Ground Motion Service (EGMS) · Wavelet transform coherence · Road network vulnerability · Lifeline Isolation Index · Emergency healthcare access · DN15, Romania
  ]
]

= 1. Introduction

Along the left shoreline of Lake Izvoru Muntelui (Lake Bicaz) in Neamț County, north-eastern Romania, recurrent hillslope instability damages roadbeds, retaining walls, and bridge approaches on national road DN15. Field mapping by Cimpoeșu, Codru, and Grozavu (2025) cataloged 73 landslide-affected sites along the Poiana Teiului–Bicaz sector and noted a six-month closure of DN15 from July to December 2019 for stabilization works. While historical damage inventories confirm that slope instability threatens corridor integrity, emergency managers face a separate operational question: _which road closures would impose the greatest delay on residents reaching hospital care, and how sensitive are inspection priorities to the choice of slope hazard index?_

Spaceborne multi-temporal Interferometric Synthetic Aperture Radar (MT-InSAR) enables continuous deformation screening across mountainous corridors (Wasowski & Bovenga, 2014). Across Europe, the Copernicus European Ground Motion Service (EGMS) distributes calibrated Sentinel-1 displacement histories at both a 100 m decomposed two-dimensional (2D) grid and roughly 20 m line-of-sight (LOS) persistent scatterers (Crosetto et al., 2020). Because deep-seated and reactivated landslides respond nonlinearly to antecedent rainfall and pore-pressure diffusion (Iverson, 2000; Handwerger et al., 2019), hazard scoring has increasingly shifted from constant linear velocity toward piecewise trend-break detection and non-stationary time-frequency coupling via wavelet transform coherence (WTC; Torrence & Compo, 1998; Grinsted, Moore, & Jevrejeva, 2004).

Transport vulnerability frameworks evaluate link criticality from the travel-cost penalty incurred when individual segments are severed (Jenelius, Petersen, & Mattsson, 2006; Mattsson & Jenelius, 2015; Koks et al., 2019). Integrated landslide-road assessments typically multiply a slope hazard indicator by a network disruption metric to rank finite maintenance budgets (Postance et al., 2017). Even so, multiplicative screening indices can behave unexpectedly when hillslope mapping units are far coarser than road segments (Alvioli et al., 2016) or when consequence variance swamps hazard-score variance.

Here we construct a reproducible screening pipeline for DN15 and examine three questions:
1. *Sensitivity across scales:* To what extent do road priorities diverge relative to hillslope rankings when hospital-access closure burdens are weighted by static terrain (Model A), mean InSAR velocity (Model B), temporal changepoint deformation (Model C), or rainfall-displacement coherence (Model D)?
2. *Drivers of convergence and boundary swaps:* Why do top-ranked links remain invariant across hazard models while marginal links near a ten-site inspection cutoff trade positions?
3. *Nature of lifeline disruption:* Within a mountainous valley with limited bypass geometry, how much of the modeled healthcare-access burden stems from protracted detours rather than complete disconnection?

Throughout this evaluation, Models A through D serve as deterministic, model-conditioned prioritization indices rather than calibrated annual failure probabilities. We explicitly audit how mapping-unit scale, network extent, and historical-inventory artifacts bound operational conclusions.

= 2. Study Area and Data

National road DN15 follows the Bistrița Valley and the northern margin of Lake Izvoru Muntelui across the Eastern Carpathians. Geomorphological and radar processing encompasses an approximately 90 km corridor extending from Toplița through Borsec, Poiana Largului, Hangu, Buhalnița, and Bicaz to Piatra Neamț (25.30–26.42°E), partitioned into 38 hillslope units (Figure 1). Because the network disruption analysis targets emergency hospital access around Lake Bicaz, closure simulations evaluate all physical DN15 links intersecting a focused core window (25.85–26.20°E, 46.88–47.18°N). Six of the 38 hillslope units (S1, S2, S5, S6, S15, S16) intersect or buffer those assessed road segments, and all six contain dense Sentinel-1 radar observations.

The 38 hillslope polygons were delineated automatically from the 30 m Copernicus GLO-30 DEM (`EPSG:3844`) using Priority-Flood depression filling and D8 flow accumulation within a 2.5 km buffer around DN15. Grid cells exceeding a 40-cell flow-accumulation threshold defined connected drainage axes, which were then divided into left- and right-bank hydrological semi-basins and filtered to polygons of at least 9,000 m#super[2] intersecting a 1.5 km corridor buffer. Because drainage paths were not subdivided at minor tributary junctions (unlike parameter-optimized slope-unit schemes such as Alvioli et al., 2016), several valley-wall semi-basins span tens to hundreds of square kilometers (up to 184.48 km#super[2] for S2). Table 1 lists the datasets integrated into the pipeline.

#figure(
  table(
    columns: (1.15fr, 1.55fr, 1.45fr, 2.05fr),
    align: (left, left, left, left),
    [*Layer / Dataset*], [*Source & Product*], [*Resolution & Coverage*], [*Corridor Role*],
    [*Elevation & terrain*], [Copernicus DEM GLO-30 (ESA & Airbus, 2022)], [30 m (`EPSG:3844` working CRS)], [Delineation of 38 hillslope units; slope, aspect, TPI, TWI, Model A ($H_A$)],
    [*InSAR 2D motion*], [Sentinel-1 EGMS L3 Ortho (U + E; Crosetto et al., 2020)], [100 m grid; 303 epochs (Dec 2020–Nov 2025, 6 d median)], [20,925 QA scatterers (99.95% kept; 1.7 mm median RMSE); 13 units ($n_"L3" >= 10$)],
    [*InSAR \~20 m LOS*], [Sentinel-1 EGMS L2B Calibrated LOS (tracks 007, 109 DESC; 058, 131 ASC)], [\~20 m scatterers; 200–203 epochs (Dec 2020–Nov 2025)], [49 archives; 889,217 QA corridor scatterers (coh $ >= 0.70$, RMSE $ <= 5$ mm); 6 densified units],
    [*Hydro-meteorology*], [ERA5-Land daily reanalysis (Muñoz-Sabater et al., 2021)], [6 corridor stations; 2,192 days (2020–2025)], [Daily rainfall (813.0 mm/yr mean) & 3-layer soil moisture; 7–90 d causal windows],
    [*Road network*], [OpenStreetMap via OSMnx (Boeing, 2017)], [Directed travel-time graph (`EPSG:4326` export)], [5,993 nodes, 13,422 directed edges; 131 physical DN15 links (255 directed edges)],
    [*Population*], [GHSL GHS-POP R2023A (Schiavina et al., 2023)], [100 m grid; 2020 epoch], [24,406 window residents; 23,208 (95.1%) snapped to 961 road nodes ($ <= 1$ km)],
    [*Hospitals*], [Provisional vehicle-access proxies], [2 point locations], [Bicaz (46.9204°N, 26.0871°E) & Târgu Neamț (47.2081°N, 26.3589°E)],
  ),
  caption: [Datasets, spatial-temporal resolutions, and operational roles across the DN15 corridor and Lake Bicaz closure window.],
)

#figure(
  image("figures/fig1_study_area.png", width: 100%),
  caption: [Study corridor from Toplița to Piatra Neamț (38 hillslope units) surrounding the Lake Bicaz closure assessment window (dashed red rectangle; 131 physical links, 23,208 allocated residents). Shaded polygons mark the six radar-observed hillslope units (S1, S2, S5, S6, S15, S16) intersecting assessed DN15 links, annotated with polygon area. Road network © OpenStreetMap contributors.],
)

= 3. Methods

== 3.1 Multi-resolution InSAR ingestion, hydrological alignment, and hazard indices (Models A–D)

=== Radar geometry and kinematic-core extraction
To pair full 2D vertical and east–west displacement geometry with dense sampling along narrow road cuts, we combined two Copernicus EGMS products spanning December 2020 through November 2025. Across four intersecting 100 km ETRS89-LAEA Level 3 Ortho tiles (`E54N27`, `E54N28`, `E55N27`, `E55N28`), 20,925 of 20,935 scatterers (99.95%) satisfied quality filters requiring at least 100 valid epochs and temporal fit $"RMSE" <= 5.0$ mm (median $"RMSE" = 1.7$ mm over 303 epochs with a 6.0-day median revisit). Because the DN15 valley trends roughly NNW–SSE, active valley-wall slopes move primarily along east–west and vertical axes. Matched vertical ($U$) and east–west ($E$) series on active pixels ($(v_U^2 + v_E^2)^(1 slash 2) >= 1.0$ mm/yr) were therefore projected onto each pixel’s 2D along-motion unit vector:

$ d_parallel (t) = -(v_U d_U (t) + v_E d_E (t)) / sqrt(v_U^2 + v_E^2), quad v_"mean" = -sqrt(v_U^2 + v_E^2). $

Where 100 m L3 pixels are sparse on narrow or partly vegetated slopes, we incorporated 49 EGMS Level 2B (\~20 m Calibrated LOS) archives across four Sentinel-1 tracks (descending tracks 007 and 109; ascending tracks 058 and 131). Retaining scatterers with temporal coherence $ >= 0.70$ and $"RMSE" <= 5.0$ mm yielded 889,217 quality-checked corridor points, aggregated strictly within individual orbits so opposite-look geometries never cancel east–west motion.

Scatterers were matched to the 38 hillslope polygons in `EPSG:3844` via a non-duplicating two-step spatial join (interior containment followed by a 50 m nearest-boundary snap). Large valley-wall semi-basins covering 60–184 km#super[2] contain hundreds to thousands of stable valley-floor scatterers that dilute localized landslide signals if averaged uniformly. For polygons containing $> 15$ scatterers, we therefore retained the full scatterer count while extracting a localized *kinematic core* (defined as the dominant active cluster within a 1,500 m complete-linkage diameter in `EPSG:3035`, falling back to the fastest 10% velocity tail), aggregated with inverse-$"RMSE"^2$ weights.

Across the six assessed corridor units, these kinematic cores comprise three to six active L3 pixels (3 for S16 and S6; 4 for S1; 5 for S15 and S5; 6 for S2), isolating active movement ($-3.30$ to $-9.53$ mm/yr) from polygon-wide means ($-0.85$ to $-1.77$ mm/yr). Thirteen units with $n_"L3" >= 10$ retained L3 2D kinematics; six units with sparse or absent L3 coverage (S10, S13, S17, S18, S23, S36) adopted their highest-sensitivity 1D L2B track; and 19 closed-canopy forested units with zero C-band scatterers defaulted to static terrain scores ($H_B = H_C = H_D = H_A$). All six units intersecting assessed DN15 links belong to the 13 full L3 2D group.

=== Hydro-meteorological forcing
Daily ERA5-Land total precipitation and three-layer volumetric soil moisture (0–7, 7–28, and 28–100 cm; Muñoz-Sabater et al., 2021) were extracted at six stations spanning the 90 km corridor over 2020–2025 (2,192 days; corridor mean precipitation 813.0 mm/yr, daily maximum 31.4 mm on 29 August 2021, wettest 30-day window 209.4 mm ending 23 June 2020). Each hillslope polygon was paired with its nearest station, and cumulative rainfall was integrated over strictly backward-looking windows (7, 14, 30, 60, and 90 days, with 30 days as baseline) aligned to radar epochs to prevent future leakage.

=== Four hazard scoring indices (Models A–D)
Each hillslope unit received four dimensionless hazard scores normalized to $[0, 1]$ (Table 2).

#figure(
  table(
    columns: (1.2fr, 1.5fr, 1.35fr, 2.15fr),
    align: (left, left, left, left),
    [*Index*], [*Mechanism emphasized*], [*Primary inputs*], [*Score behavior*],
    [*A · Terrain* ($H_A$)], [Static topographic predisposition], [Copernicus GLO-30 DEM], [Weighted sum of normalized slope, TWI, $|"TPI"|$, and northness],
    [*B · Mean motion* ($H_B$)], [Persistent multi-year creep rate], [EGMS displacement series], [Monotonic saturation scaling of OLS linear velocity magnitude],
    [*C · Temporal deform.* ($H_C$)], [Non-stationary acceleration / breaks], [EGMS displacement series], [Piecewise-linear + harmonic fit (mBIC); rewards high segment rate & shifts],
    [*D · Rainfall response* ($H_D$)], [Hydro-mechanical synchronization], [EGMS + ERA5-Land 30 d rain], [Combines Morlet WTC peak, significant COI area & lag corr., gated by amplitude],
  ),
  caption: [Conceptual summary of the four slope hazard indices evaluated across the DN15 corridor.],
)

*Model A (static geomorphology)* combines 2nd–98th percentile normalized terrain derivatives, whereas *Model B (mean motion)* applies a saturating hyperbolic scaling to OLS linear velocity $v$ (mm/yr; cross-checked against Theil–Sen slope):

$ H_A = 0.50 (0.65 tilde(s)_"mean" + 0.35 tilde(s)_"max") + 0.25 tilde(w)_"TWI" + 0.15 tilde(p)_("|TPI|") + 0.10 (cos(alpha) + 1)/2, quad H_B = (|v|) / (|v| + 8.0), $

where $tilde(s)_"mean"$ and $tilde(s)_"max"$ denote normalized mean and capped maximum slope ($ <= 58 degree$), $tilde(w)_"TWI"$ is the topographic wetness index, $tilde(p)_("|TPI|")$ is absolute topographic position index, and $alpha$ is mean slope aspect.

*Model C (temporal deformation)* jointly fits a linear trend, annual and semi-annual Fourier harmonics, and $K in {0, 1, 2}$ continuous hinge knots (30-day candidate spacing, minimum 180-day segment duration) selected sequentially using a modified Bayesian Information Criterion (mBIC; Schwarz, 1978) that adds a $2 ln n$ penalty per knot to suppress spurious breaks. Defining $v_"pre"$ and $v_"post"$ as the initial and final segment velocities, $Delta v = v_"post" - v_"pre"$ as the net velocity change, $v_"eff" = max(|v_"pre"|, |v_"post"|) + 0.75 |Delta v|$, and $v_"term" = v_"eff" / (v_"eff" + 8.0)$, the score rewards sustained speed and statistically supported regime shifts:

$ H_C = "clip"(v_"term" + 0.25 (1 - e^(-Delta "mBIC" slash 25)) (|Delta v|) / (|Delta v| + 5.0) (1 - v_"term"), 0, 1). $

*Model D (rainfall response)* resamples each displacement series to a regular 6-day grid and evaluates both a centered three-sample (\~18-day) smoothed creep rate and linearly detrended reversible displacement against 30-day antecedent rainfall. Two coupling metrics are computed: causal lagged correlation ($0$–$90$ days) and Morlet WTC ($omega_0 = 6.0$; Torrence & Compo, 1998; Grinsted et al., 2004) inside the Cone of Influence (COI) across 14–540 day periods, evaluated at the 95th percentile against 40 AR(1) red-noise surrogates per scale. The detrended mode replaces the creep-rate mode only when both its significant COI fraction and peak lag correlation exceed those of creep rate. Model D then weights the 98th-percentile squared coherence inside the valid COI band ($C_98$), significant COI area fraction ($f_"sig"$), and absolute lag correlation ($|r_"lag"|$), gated by the 95th-percentile displacement excursion from the initial epoch ($D_95$, mm) so stationary noise cannot outrank active slides:

$ H_D = "clip"([(0.40 C_98 + 0.35 min(1, f_"sig" / 0.35) + 0.25 |r_"lag"|) (0.35 + 0.65 D_95 / (D_95 + 4.0))], 0, 1). $

Comparing Equations (3) and (4) highlights a vital structural property: $H_C$ and $H_D$ are independently formulated, non-nested indices rather than nested regressions. Replacing Model C with Model D therefore measures how two distinct physical scoring rules alter road rankings, not the incremental predictive value of adding rainfall to a fixed kinematic baseline.

== 3.2 From slope polygons to road links

Hillslope polygons lying within 250 m of a mapped road were buffered by 150 m where mean slope reached $ >= 20 degree$ and by 75 m otherwise. For each intersecting slope $s$ and directed road edge $e$, we computed shortest distance $d_(s,e)$ (m) from the unbuffered polygon and the fraction $r_(s,e) in [0, 1]$ of edge length inside the buffer, yielding a purely geometric exposure weight rounded to four decimal places:

$ w_"exp" (s,e) = "clip"(exp(-d_(s,e) / 100) (0.4 + 0.6 r_(s,e)), 0.01, 1). $

Each association also carries a categorical multiplier $w_"cat" (s,e)$ of $1.0$ (_direct_), $0.5$ (_probable_), or $0.25$ (_indirect or uncertain_). In the upstream crosswalk, _direct_ status is assigned whenever a slope has at least three EGMS scatterers and $d_(s,e) <= 150$ m, making it a geometric and radar-density rule rather than field verification of a landslide runout path. Across the assessed DN15 corridor, the six contributing units produced 514 slope–edge pairs spanning all 255 assessed directed edges (100% of the 131 physical links); 432 pairs had $d_(s,e) = 0$ m, 408 had $r_(s,e) = 1$, and every pair carried the _direct_ classification.

== 3.3 Road network, population allocation, LII, and composite priority ranking

The frozen OpenStreetMap routing graph (built via OSMnx; Boeing, 2017) comprises 5,993 nodes and 13,422 directed edges weighted by estimated free-flow travel time across 25.62–26.42°E and 46.76–47.29°N. Within the Lake Bicaz closure window (25.85–26.20°E, 46.88–47.18°N), we isolated 131 physical DN15 links (124 two-way links and 7 one-way links; 255 directed edges). For each single-link ($N - 1$) closure, all matching directed representations of that physical link were removed while keeping parallel routes open, and shortest travel times were recomputed via reverse multi-source Dijkstra routing to the nearest of two provisional emergency-hospital vehicle-access proxies (Bicaz hospital, Strada Barajului 31; Târgu Neamț hospital, Ștefan cel Mare 35), allowing origins to switch hospitals after closure.

Residential population from GHS-POP R2023A (2020 epoch, 100 m; Schiavina et al., 2023) was snapped once per populated grid cell to the nearest eligible road node within 1 km. Out of 24,406 estimated residents inside the window, 23,208 (95.1%) mapped onto 961 road nodes, while 1,198 residents beyond 1 km were excluded rather than misclassified as road-isolated. All 961 assigned origins held finite baseline travel times and constant population weights across the 131 closure runs.

For a closure $e$, let $cal(O)_0$ denote baseline-served origins with populations $P_i$, split post-closure into origins losing paths to both hospitals ($cal(O)_"lost" (e)$) and origins retaining access ($cal(O)_"ret" (e)$) with added travel time $Delta t_i (e) >= 0$ (minutes). The *Lifeline Isolation Index (LII)* expresses the population-weighted mean disruption in $[0, 1]$:

$ "LII"(e) = 1 / (sum_(i in cal(O)_0) P_i) [ sum_(i in cal(O)_"lost" (e)) P_i + sum_(i in cal(O)_"ret" (e)) P_i dot min(1, max(0, Delta t_i (e)) / T_max) ], $

with a reference delay cap $T_max = 60$ min (so a 30-minute detour adds 0.50 burden). Because LII blends isolation and delay, we also track newly isolated population and uncapped population-weighted mean delay separately.

For each hazard index $m in {A, B, C, D}$, the composite *priority score* for edge $e$ multiplies LII by the highest weighted hazard among intersecting slopes $cal(S)(e)$:

$ R_m (e) = "LII"(e) dot max_(s in cal(S)(e)) [ H_m (s) w_"exp" (s,e) w_"cat" (s,e) ]. $

Opposite directions of every two-way link were verified to yield identical LII, hazard attribution, and priority scores, and the 255 directed edges were collapsed to 131 physical links (with minimum rank assigned to ties) to avoid double-counting two-way bottlenecks. Model pairs were compared by Spearman rank correlation ($rho$) and top-10 membership overlap. Sensitivity analyses examined: (1) replacing $max_s [dot]$ in Equation (7) with a capped sum $min(1, sum_s [dot])$; (2) varying the delay cap $T_max in {30, 60, 120}$ min; and (3) applying direct-only or equal exposure category weights.

= 4. Results

== 4.1 Slope rankings diverge across models and expose compressed dynamic range in Model D

Hillslope rankings depended strongly on whether static terrain, kinematics, or rainfall synchronization was emphasized. Across all 19 radar-observed units, static geomorphology (Model A) showed virtually no rank association with any satellite index ($rho = -0.186$ vs. B, $-0.107$ vs. C, $-0.026$ vs. D). Mean velocity (B) and temporal deformation (C) tracked one another closely on rapid slopes ($rho = 0.867$, four of top five shared), whereas *Models C and D diverged* ($rho = 0.516$, sharing only two of their top five units; in the earlier 14-unit L3-only baseline, $rho = 0.156$ with the same 2/5 overlap). Varying Model D’s antecedent precipitation window across 7, 14, 30, 60, and 90 days kept slope ordering stable ($rho = 0.921$ at 7 d, $0.932$ at 14 d, $0.967$ at 60 d, and $0.951$ at 90 d relative to the 30-day reference).

Across the six hillslope units intersecting assessed DN15 links (Table 3), Models C and D correlated at $rho = 0.429$. Unit S2 (Hangu / Ruginești, 184.48 km#super[2]) recorded the fastest 6-pixel kinematic core ($-9.53$ mm/yr vs. $-1.42$ mm/yr polygon-wide) and a sharp February 2025 acceleration ($Delta v = -7.31$ mm/yr), ranking first under Model C ($H_C = 0.805$) yet fifth of six under Model D ($H_D = 0.473$).

Conversely, Unit S16 (Alexandru cel Bun / Bistrița, 96.79 km#super[2]) exhibited steady deceleration from $-13.56$ to $-8.62$ mm/yr following a June 2021 hinge ($Delta v = +4.93$ mm/yr, 3-pixel core mean $-6.58$ mm/yr vs. $-0.85$ mm/yr polygon mean, $H_C = 0.719$) and led Model D among corridor slopes ($H_D = 0.547$), reaching $C_98 = 0.959$ at a 77.4-day dominant lag. As Figure 2 illustrates, however, only 11.0% of S16’s valid time–frequency domain inside the COI passed the 95% AR(1) surrogate test, concentrated in the annual cycle and intermittent sub-seasonal episodes.

Table 3 also exposes an acute scale compression: across the six contributing units, *$H_D$ spans the narrowest dynamic range of all four models* ($0.449$–$0.547$, a *1.22×* max/min ratio, $"SD" = 0.034$), compared with $H_A$ (1.47×, SD = 0.073), $H_C$ (1.66×, SD = 0.117), and $H_B$ (1.86×, SD = 0.086).

#figure(
  table(
    columns: (0.50fr, 1.40fr, 0.70fr, 1.20fr, 0.72fr, 0.70fr, 0.98fr, 0.50fr, 0.50fr, 0.50fr, 0.56fr),
    align: (left, left, right, right, right, right, right, right, right, right, right),
    [*ID*], [*Locality*], [*Area (km#super[2])*], [*L3 / core (L2B)*], [*Vel. (mm/yr)*], [*$Delta v$ (mm/yr)*], [*Peak WTC (Sig.)*], [*$H_A$*], [*$H_B$*], [*$H_C$*], [*$H_D$*],
    [S2], [Hangu / Ruginești], [184.48], [1,698 / 6 (51k)], [$-9.53$], [$-7.31$], [0.861 (8.2%)], [0.551], [0.544], [*0.805*], [0.473],
    [S16], [Alex. cel Bun / Bistrița], [96.79], [2,497 / 3 (173k)], [$-6.58$], [$+4.93$], [*0.959 (11.0%)*], [0.535], [0.451], [0.719], [*0.547*],
    [S1], [Hangu / Ruginești], [113.39], [1,063 / 4 (36k)], [$-8.02$], [$-2.26$], [0.875 (8.6%)], [0.374], [0.501], [0.682], [0.512],
    [S15], [Piatra Neamț], [60.96], [1,603 / 5 (121k)], [$-6.18$], [$+1.78$], [0.914 (7.7%)], [0.389], [0.436], [0.577], [0.497],
    [S6], [Chirițeni / E. Shore], [19.53], [94 / 3 (1.5k)], [$-5.76$], [$-2.20$], [0.900 (7.6%)], [0.481], [0.419], [0.565], [0.483],
    [S5], [Bicaz Dam], [9.81], [34 / 5 (0.7k)], [$-3.30$], [$-4.73$], [0.874 (8.5%)], [0.458], [0.292], [0.487], [0.449],
    table.hline(stroke: 0.7pt + rgb("#334155")),
    [_Spread_], [_Max / Min_], [_18.8×_], [—], [—], [—], [—], [_1.47×_], [_1.86×_], [_1.66×_], [*_1.22×_*],
    [_SD_], [_Sample std. dev._], [—], [—], [—], [—], [—], [_0.073_], [_0.086_], [_0.117_], [*_0.034_*],
  ),
  caption: [Physical attributes, kinematic-core radar summaries, and hazard scores (Models A–D) for the six hillslope units intersecting assessed DN15 links (sorted by $H_C$; areas in `EPSG:3844`; L2B counts rounded for readability). Bold text denotes column maxima and Model D’s compressed spread (SD = 0.034 vs. 0.073–0.117 for A–C).],
)

#figure(
  placement: top,
  image("figures/fig2_su16_signal.png", width: 85%),
  caption: [Displacement and hydrological coupling for Unit S16 (labeled `SU_16` in panels; Alexandru cel Bun / Bistrița, the dominant hazard multiplier for all top-9 DN15 links). (a) EGMS L3 2D kinematic-core displacement with Model B linear trend ($-6.6$ mm/yr), Model C piecewise-linear plus harmonic fit, 30-day ERA5-Land rainfall, and volumetric soil moisture. (b) Morlet WTC ($R^2$) between 30-day precipitation and creep rate; white contours enclose 95% AR(1) significance inside the dashed COI, showing why $C_98 = 0.959$ coincides with 11.0% significant COI area.],
)

== 4.2 Road priorities converge sharply, with localized boundary swaps at rank 10

Despite pronounced differences at the hillslope scale, all six pairwise combinations of hazard indices produced virtually identical priority rankings across the 131 physical DN15 links (Table 4). Pairwise Spearman correlations spanned $rho = 0.9955$ (C–D) to $rho = 0.9993$ (B–C), with nine or ten of the top ten links shared in every pair.

#figure(
  table(
    columns: (2.6fr, 1.0fr, 1.2fr),
    align: (left, right, right),
    [*Pair of indices*], [*Spearman’s $rho$*], [*Shared links in top 10*],
    [Terrain and mean motion (A–B)], [0.9985], [9 / 10],
    [Terrain and temporal deformation (A–C)], [0.9985], [9 / 10],
    [Terrain and rainfall response (A–D)], [0.9975], [10 / 10],
    [Mean motion and temporal deformation (B–C)], [0.9993], [10 / 10],
    [Mean motion and rainfall response (B–D)], [0.9959], [9 / 10],
    [Temporal deformation and rainfall response (C–D)], [0.9955], [9 / 10],
  ),
  caption: [Pairwise agreement between composite priority rankings across all 131 physical DN15 links (60-minute delay cap, max-slope aggregation).],
)

Moving from Model C to Model D shifted the numeric rank of 88 of the 131 links, with a median absolute shift of one place overall (two places among shifted links) and a maximum shift of 12 places. All four models preserved the exact ordering of the top nine physical links (Figure 3). Divergence emerged directly at the tenth inspection slot:
- *Ruginești S* (`single_12213983840_2954471112_0`, LII = 0.1145) dropped from rank 10 under Model C to rank 14 under Model D. Under C, Unit S2 supplies its highest exposure-weighted hazard ($H_C w_"exp" w_"cat" = 0.743$), whereas under D the winning slope switches to Unit S1 with a lower effective score ($0.507$).
- *Chirițeni Shore* (`single_13394582801_1804028866_0`, LII = 0.1296) rose from rank 15 under Model C to rank 10 under Model D. Driven by Unit S6 at full exposure ($w_"exp" = w_"cat" = 1.0$) under both models ($H_C = 0.565$, $H_D = 0.483$), its 13.2% higher LII overcomes the narrow 4.9% effective-$H_D$ margin separating S6 from S1 ($0.483$ vs. $0.507$).

When an agency’s monitoring budget covers ten sites, this single boundary swap alters field allocation. Inspecting the uncollapsed 255-row directed edge table would hide the turnover because two-way links occupy paired ranks, yielding 10/10 overlap between C and D.

#figure(
  placement: top,
  image("figures/fig3_road_priorities.png", width: 98%),
  caption: [Road-level priority convergence and boundary rank swaps. (a) Spatial distribution of Model C priority scores ($R_C$) across the 131 assessed DN15 links over simplified contributing slope footprints, marking the leading Bicaz bottleneck and the C\#10/C\#15 rank swap. (b) Top-15 physical links ordered by Model C across Models A–D. Ranks 1–9 all inherit Unit S16 as their winning multiplier; swaps begin at rank 10 across Units S2, S1, and S6.],
)

== 4.3 Travel delay accounts for the largest modeled closure consequence

Across the 131 single-link closures, 125 links yielded a nonzero hospital-access burden (median nonzero LII = 0.0065, maximum = 0.4014). Under every hazard model, rank 1 belonged to a 68 m DN15 link immediately beside the Bicaz hospital access proxy (`single_11599876643_4856079971_0`, LII = 0.4014; $R_C = 0.289$, $R_D = 0.220$). Removing this link isolated zero allocated residents (every one of the 961 origins retained a valid path), but raised the population-weighted mean trip across all 23,208 residents by 25.9 minutes. For the most heavily affected node E (237 residents in Bicaz), access shifted from Bicaz hospital (2.7 minutes) to Târgu Neamț via a 71.4-minute regional detour (Figure 4).

In contrast, only one closure across the entire 131-link sweep severed all routes to both hospitals (`single_282320566_6333478821_0`, LII = 0.0033, LII rank 75, C rank 76, D rank 75). That edge isolated a single road node carrying 1.55 estimated gridded residents, a fractional small-area artifact rather than village-scale isolation. Binary disconnection counts therefore overlook the dominant lifeline vulnerability along DN15.

#figure(
  placement: top,
  image("figures/fig4_case01_closure.png", width: 96%),
  caption: [Hospital accessibility before and after closing the top-ranked DN15 physical link (`single_11599876643_4856079971_0`). (a) Baseline travel time to the nearest provisional hospital proxy across all 961 populated nodes (marker area proportional to population). (b) Added travel time among still-connected origins after closure C (LII = 0.4014; +25.9 min population-weighted mean delay; 0 isolated residents), highlighting node E (237 residents) rerouted from Bicaz (2.7 min) to Târgu Neamț (71.4 min). Road data © OpenStreetMap contributors; population from GHS-POP 2020.],
)

== 4.4 Sensitivity to delay cap, slope aggregation, and exposure categories

Table 5 reports physical-link ranking stability relative to the 60-minute, max-slope reference configuration. The leading link next to Bicaz hospital held rank 1 under Models C and D in every variant, though its absolute LII shifted monotonically with the delay cap (0.4292 at 30 min, 0.4014 at 60 min, and 0.2157 at 120 min).

#figure(
  table(
    columns: (2.3fr, 0.9fr, 0.9fr, 1.0fr, 1.0fr),
    align: (left, right, right, right, right),
    [*Alternative modeling assumption*], [*C top-10 retained*], [*D top-10 retained*], [*Max shift (C)*], [*Max shift (D)*],
    [Sum weighted slope scores, capped at 1], [9 / 10], [9 / 10], [12 places], [17 places],
    [Cap travel delay at 30 minutes], [8 / 10], [9 / 10], [20 places], [27 places],
    [Cap travel delay at 120 minutes], [10 / 10], [10 / 10], [2 places], [0 places],
    [Direct-only or equal category weights], [10 / 10], [10 / 10], [0 places], [0 places],
  ),
  caption: [Sensitivity of Models C and D physical-link rankings ($n = 131$) relative to the 60-minute, max-slope reference.],
)

Lowering $T_max$ to 30 minutes caused the largest rearrangements (up to 20 places under C and 27 under D; 8/10 top-10 retention under C) because an earlier saturation cap increases the leverage of moderate detours relative to long cross-valley reroutes. Replacing max-slope aggregation with capped-sum aggregation shifted one boundary link under both C and D, admitting `single_1804028866_3605999157_0` into the top ten. Direct-only and equal category-weight variants produced zero rank changes purely because all 514 slope–edge associations carried the _direct_ label upstream; accordingly, those runs offer no test of physical runout uncertainty.

= 5. Discussion

== 5.1 Why did distinct slope indices yield nearly identical road priorities?

Three structural mechanisms explain why road rankings converged ($rho = 0.9955$) despite genuine slope-level divergence ($rho = 0.516$ across 19 observed units; $rho = 0.429$ across the six contributing units):

1. *Coarse semi-basin attribution scale:* Partitioning the DEM drainage network without tributary splits produced broad valley-wall polygons (9.81–184.48 km#super[2], Table 3). While kinematic-core clustering prevented radar dilution within each polygon, projecting a 3-pixel active cluster ($-6.58$ mm/yr vs. $-0.85$ mm/yr polygon average) across all 96.79 km#super[2] of Unit S16 made S16 the winning hazard source for all nine leading links under both C and D. Because ranks 1–7 also share $w_"exp" = 1.0$ and $w_"cat" = 1.0$, each hazard model applied a single constant multiplier across those seven segments, leaving their relative order dictated solely by LII.
2. *Multiplicative variance dominance by LII:* Outside S16, switching from Model C to Model D substantially reallocated slope attribution: S2 led 78 of 131 links under C (with S16 leading 37), whereas S1 led 60 links under D (dropping S2 to 23, while S5 won zero links under any model). Even so, raw LII correlated with all four composite priority scores at $rho = 0.9973$–$0.9990$. This dominance arises from dynamic-range mismatch in $R_m = "LII" times H_m$: nonzero LII spans more than 60-fold across the corridor (0.0065 to 0.4014, and 4.1-fold within the top 15), whereas $H_D$ varies by only 1.22-fold (0.449–0.547) across contributing slopes. Unless hazard scores span calibrated orders-of-magnitude failure probabilities or resolve sub-kilometer road cuts (Alvioli et al., 2016), network consequence geometry will dominate multiplicative indices.
3. *Non-nested index formulation:* Because Model D (Eq. 4) is constructed independently of Model C (Eq. 3), high rank correlation between $R_C$ and $R_D$ does not demonstrate that rainfall lacks predictive skill. Evaluating the incremental value of hydro-meteorological forcing requires a controlled nested ablation, adding precipitation predictors onto a fixed kinematic baseline and scoring both against independent failure records.

== 5.2 Implications for lifeline monitoring and emergency planning

Two operational lessons emerge for mountain highway management. First, continuous delay-based accessibility metrics are indispensable: a single-link closure beside Bicaz adds 25.9 minutes per resident across 23,208 people without severing connectivity, whereas binary isolation flags only a 1.55-resident grid artifact. Second, corridor-wide correlations above $rho = 0.995$ can mask consequential reordering at fixed budget thresholds ($k = 10$ sites), where adopting rainfall coherence (D) over temporal acceleration (C) shifts the tenth inspection slot from Ruginești (S2/S1) to Chirițeni (S6). Disaggregating semi-basins into road-cut scale slope units and physically modeled runout zones will likely differentiate hazard models far more effectively than further weight tuning at the present polygon scale.

== 5.3 Operational, routing, and radar-observation caveats

Several modeling boundaries constrain how these rankings should be applied operationally. Both Bicaz and Târgu Neamț hospital coordinates represent provisional vehicle-access proxies; because the rank-1 link sits directly beside the Bicaz proxy, verifying the exact emergency entrance and local bypass streets is the highest-priority field check. Furthermore, the exported OSM graph bounds (25.62–26.42°E, 46.76–47.29°N) are narrower than the configured extended detour window (25.30–26.65°E, 46.60–47.45°N), leaving wider regional detours, seasonal passability, inferred road speeds, hospital capacity, and external facilities untested.

Population and contingency assumptions introduce additional bounds. The 1,198 window residents located beyond the 1 km road-snapping threshold carry unmodeled access burdens, and our $N - 1$ sweep tests isolated single-link closures rather than concurrent multi-link failures during extreme storms. On the radar side, even after 49-archive L2B densification, 19 of the 38 units remain canopy-occluded under dense spruce forest and rely on static $H_A$, motivating L-band SAR (e.g., NISAR or ALOS-4) or airborne LiDAR surveys. Sentinel-1 polar orbits also exhibit minimal north–south sensitivity ($u_N approx -0.10$), six L2B-densified units outside the assessed DN15 subset remain 1D LOS estimates, and Model D’s 40-surrogate AR(1) Monte Carlo ensemble provides fast screening rather than the $ >= 300$ surrogates recommended for formal wavelet significance testing (Grinsted et al., 2004).

== 5.4 Why historical records were withheld from predictive validation

Although Cimpoeșu et al. (2025) provide valuable regional context across 73 DN15 impact locations, an audit of our automated map-extraction dataset revealed three artifacts that preclude rigorous quantitative validation (Guzzetti et al., 2012):
1. The extraction routine enforces an exact target count of 73 by pruning nearby detections and inserting snapped midpoint coordinates when fewer points are recovered, without flagging synthetic insertions.
2. Kilometer chainages, sector names, and an all-true 2019 rehabilitation attribute are generated deterministically by row index, leaving no un-rehabilitated control group.
3. The 73 extracted points collapse onto just 13 assessed physical links, with up to 19 points on a single link, violating spatial independence.

We therefore withheld this dataset from ROC-AUC or hit-rate validation claims. Credible predictive testing will require traceable primary field coordinates, explicit spatial observation units, and clear distinction between surveyed stable segments and unmapped gaps.

= 6. Conclusion

Across 131 physical links of Romania’s DN15 corridor near Lake Bicaz, four progressively richer slope hazard formulations (static terrain, mean InSAR velocity, temporal changepoint deformation, and rainfall-displacement wavelet coherence) yielded nearly indistinguishable road priorities ($rho = 0.9955$–$0.9993$), holding ranks 1–9 constant while swapping one site at the rank-10 cutoff. This stability reflects coarse semi-basin attribution (Unit S16 alone governs ranks 1–9) combined with LII variance dominance (>60-fold consequence range versus 1.22-fold Model D spread across contributing slopes). Practically, the top-ranked closure near Bicaz proves that emergency healthcare access can degrade severely (+25.9 minutes mean delay for 23,208 residents) with zero complete disconnections.

Before refining hazard index weights further, three steps are needed to convert this reproducible screening framework into validated operational guidance: (1) field-verify the Bicaz hospital emergency entrance, local bypasses, and extended regional detour routes; (2) subdivide broad semi-basins into road-cut slope units paired with audited landslide runout zones; and (3) compile primary, non-synthetic damage coordinates to conduct a controlled nested ablation testing whether rainfall forcing improves failure prediction over kinematic baselines.

= Data and Code Availability

All processing pipelines, schema validators, frozen OSMnx network and GHS-POP layers, slope hazard tables, physical-link rankings, sensitivity diagnostics, and cryptographic manifests are maintained in the RealizeX3 (`bicaz-lifeline`) repository (#link("https://github.com/melisacedica/RealizeX3")[github.com/melisacedica/RealizeX3]). Multi-resolution EGMS L3+L2B slope outputs correspond to branch revision `40ae086` (merged onto `main` at `526257b`), whereas canonical 131-link road rankings and evaluation tables were computed from revision `6ff5f0f`. All six slope units intersecting assessed DN15 links (`S1`, `S2`, `S5`, `S6`, `S15`, `S16`) retain byte-identical $H_A$–$H_D$ scores across both revisions; refreshing `data/shared/lii_rankings.manifest.json` updates only the manifest checksum without altering any score or rank. The audited automated map-extraction script is preserved at `src/bicaz_lifeline/extract_cimpoesu_2025.py`. Underlying datasets are publicly distributed via the Copernicus Data Space Ecosystem (DEM and EGMS), Copernicus Climate Data Store (ERA5-Land), OpenStreetMap, and the European Commission JRC (GHSL).

= Author Contributions

*László-Levente Lengyel* led Sentinel-1 EGMS L3/L2B InSAR processing, ERA5-Land hydro-meteorological alignment, changepoint and wavelet coherence modeling (Models B–D), synthesis visualization, and manuscript writing. *Melisa Cedică* led Copernicus GLO-30 DEM processing, hillslope unit delineation, static geomorphology scoring (Model A), slope-to-road exposure crosswalk construction, and historical inventory extraction. *Robert-Lucian Hatos* led OpenStreetMap routing graph construction, GHS-POP population allocation, single-link closure simulations, Lifeline Isolation Index (LII) computation, and Models A–D composite ranking and sensitivity analysis. All authors jointly defined the shared data contracts, audited validation limitations, and approved the final paper.

= Acknowledgments and Competing Interests

We acknowledge the European Union’s Copernicus Programme (Copernicus DEM, European Ground Motion Service, and ERA5-Land), the European Commission Joint Research Centre (GHSL), and OpenStreetMap contributors for open data access. The authors declare no competing interests.

= References

#set par(justify: false, hanging-indent: 1.4em, leading: 0.47em, spacing: 0.51em)
#set text(size: 8.55pt)

Alvioli, M., Marchesini, I., Reichenbach, P., Rossi, M., Ardizzone, F., Fiorucci, F., & Guzzetti, F. (2016). Automatic delineation of geomorphological slope units with _r.slopeunits_ v1.0 and their optimization for landslide susceptibility modeling. _Geoscientific Model Development_, 9(11), 3975–3991. https://doi.org/10.5194/gmd-9-3975-2016

Boeing, G. (2017). OSMnx: New methods for acquiring, constructing, analyzing, and visualizing complex street networks. _Computers, Environment and Urban Systems_, 65, 126–139. https://doi.org/10.1016/j.compenvurbsys.2017.05.004

Cimpoeșu, M. C., Codru, I. C., & Grozavu, A. (2025). Analysis of the impact of natural hazards on tourism on the left bank of Lake Izvoru Muntelui (North-Eastern Romania). _Carpathian Journal of Earth and Environmental Sciences_, 20(1), 107–120. https://doi.org/10.26471/cjees/2025/020/318

Crosetto, M., Solari, L., Mróz, M., Balasis-Levinsen, J., Casagli, N., Frei, M., Oyen, A., Moldestad, D. A., Bateson, L., Guerrieri, L., Comerci, V., & Andersen, H. S. (2020). The evolution of wide-area DInSAR: From regional and national services to the European Ground Motion Service. _Remote Sensing_, 12(12), 2043. https://doi.org/10.3390/rs12122043

European Space Agency (ESA), & Airbus. (2022). _Copernicus Digital Elevation Model (GLO-30)_. Copernicus Data Space Ecosystem. https://doi.org/10.5270/ESA-c5d3d65

Grinsted, A., Moore, J. C., & Jevrejeva, S. (2004). Application of the cross wavelet transform and wavelet coherence to geophysical time series. _Nonlinear Processes in Geophysics_, 11(5/6), 561–566. https://doi.org/10.5194/npg-11-561-2004

Guzzetti, F., Mondini, A. C., Cardinali, M., Fiorucci, F., Santangelo, M., & Chang, K.-T. (2012). Landslide inventory maps: New tools for an old problem. _Earth-Science Reviews_, 112(1–2), 42–66. https://doi.org/10.1016/j.earscirev.2012.02.001

Handwerger, A. L., Fielding, E. J., Huang, M.-H., Bennett, G. L., Liang, C., & Schulz, W. H. (2019). Widespread initiation, reactivation, and acceleration of landslides in the northern California Coast Ranges due to extreme rainfall. _Journal of Geophysical Research: Earth Surface_, 124(7), 1782–1797. https://doi.org/10.1029/2019JF005035

Iverson, R. M. (2000). Landslide triggering by rain infiltration. _Water Resources Research_, 36(7), 1897–1910. https://doi.org/10.1029/2000WR900090

Jenelius, E., Petersen, T., & Mattsson, L.-G. (2006). Importance and exposure in road network vulnerability analysis. _Transportation Research Part A: Policy and Practice_, 40(7), 537–560. https://doi.org/10.1016/j.tra.2005.11.003

Koks, E. E., Rozenberg, J., Zorn, C., Tariverdi, M., Vousdoukas, M., Fraser, S. A., Hall, J. W., & Hallegatte, S. (2019). A global multi-hazard risk analysis of road and railway infrastructure assets. _Nature Communications_, 10(1), 2677. https://doi.org/10.1038/s41467-019-10442-3

Mattsson, L.-G., & Jenelius, E. (2015). Vulnerability and resilience of transport systems – A discussion of recent research. _Transportation Research Part A: Policy and Practice_, 81, 16–34. https://doi.org/10.1016/j.tra.2015.06.002

Muñoz-Sabater, J., Dutra, E., Agustí-Panareda, A., Albergel, C., Arduini, G., Balsamo, G., Boussetta, S., Choulga, M., Harrigan, S., Hersbach, H., Martens, B., Miralles, D. G., Piles, M., Rodríguez-Fernández, N. J., Zsoter, E., Buontempo, C., & Thépaut, J.-N. (2021). ERA5-Land: A state-of-the-art global reanalysis dataset for land applications. _Earth System Science Data_, 13(9), 4349–4383. https://doi.org/10.5194/essd-13-4349-2021

Postance, B., Hillier, J., Dijkstra, T., & Dixon, N. (2017). Extending natural hazard impacts: An assessment of landslide disruptions on a national road transportation network. _Environmental Research Letters_, 12(1), 014010. https://doi.org/10.1088/1748-9326/aa5555

Schiavina, M., Freire, S., Carioli, A., & MacManus, K. (2023). _GHS-POP R2023A – GHS population grid multitemporal (1975–2030)_. European Commission, Joint Research Centre (JRC). https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE

Schwarz, G. (1978). Estimating the dimension of a model. _The Annals of Statistics_, 6(2), 461–464. https://doi.org/10.1214/aos/1176344136

Torrence, C., & Compo, G. P. (1998). A practical guide to wavelet analysis. _Bulletin of the American Meteorological Society_, 79(1), 61–78. #link("https://doi.org/10.1175/1520-0477(1998)079%3C0061:APGTWA%3E2.0.CO;2")[https:\/\/doi.org/10.1175/1520-0477(1998)079\<0061:APGTWA\>2.0.CO;2]

Wasowski, J., & Bovenga, F. (2014). Investigating landslides and unstable slopes with satellite Multi Temporal Interferometry: Current issues and future perspectives. _Engineering Geology_, 174, 103–138. https://doi.org/10.1016/j.enggeo.2014.03.003
