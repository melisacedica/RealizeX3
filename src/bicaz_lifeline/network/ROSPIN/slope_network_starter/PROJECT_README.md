# Project Summary — Landslide Monitoring and Road-Network Vulnerability

## 1. The idea

Our project investigates how landslides could disrupt roads and isolate communities in mountainous regions of Romania.

We want to combine **satellite measurements of ground movement, rainfall data, terrain information, and road-network analysis** to identify which road sections deserve the most attention.

The central idea is that **the most dangerous landslide location isn't necessarily the one with the greatest ground movement**. A moderately unstable slope affecting the only access road to a village might have much greater consequences than a rapidly moving slope near a road with several alternatives.

We're interested in both sides of the problem:

1. **Physical hazard:** Which slopes are moving, how are they moving, and how does their movement relate to rainfall?
2. **Infrastructure consequences:** If a landslide disrupts a road, which communities become isolated, and how much harder does emergency access become?

## 2. Where we're studying it

Our preferred case study is **Bicaz Lake and the DN15 road corridor in Neamț County**.

This is a mountainous region where landslides have historically damaged road infrastructure.

A 2025 study by Cimpoeșu and colleagues documented **73 locations where landslides affected roads or associated infrastructure** in the area. DN15 was also closed for approximately six months in 2019 for stabilization and rehabilitation works.

This gives us a real-world problem with documented consequences, rather than a purely hypothetical scenario.

However, we first need to verify that the available satellite deformation measurements provide sufficient coverage. If not, we'll choose another Carpathian study area.

## 3. What data we'll use

**Sentinel-1 / EGMS — Ground movement**

Sentinel-1 radar satellites observe the Earth's surface. The European Ground Motion Service (EGMS) processes these observations into time series showing how individual ground locations have moved over several years.

We'll primarily use EGMS Level 2B measurements covering 2020–2025.

This allows us to examine average movement, changes in movement rates, and potentially seasonal behaviour.

**ERA5-Land — Rainfall and soil moisture**

Historical weather data will help us investigate whether rainfall is associated with changes in slope movement.

For example, does a slope consistently accelerate several weeks after periods of heavy precipitation?

We may also investigate Bicaz Lake's water-level fluctuations, which are known to influence local slope stability.

**Copernicus DEM — Terrain**

A digital elevation model provides information about the landscape, including slope steepness, orientation and topography.

We'll use it to understand the terrain surrounding roads and satellite measurement points.

**OpenStreetMap — Road network**

OpenStreetMap provides the roads and their connections.

We'll convert these into a mathematical graph, where intersections are nodes and road sections are edges.

Additional population, settlement and essential-service data will help us estimate the consequences of road disruption.

## 4. How the research works

### Step 1 — Identify potentially unstable slopes

We obtain satellite ground-motion measurements and locate them relative to terrain and roads.

We examine which slopes are moving, how quickly, and whether their movement changes over time.

An important limitation is that satellite radar doesn't observe every slope equally well, especially in forested or geometrically unfavourable terrain.

### Step 2 — Investigate rainfall–deformation relationships

We compare historical ground movement with rainfall.

We'll start with relatively simple methods, such as correlations with rainfall accumulated over different periods and time lags.

If the data support it, we'll also use **wavelet coherence**, a time-frequency analysis technique that can identify whether two signals exhibit related patterns at particular timescales.

For example, a slope might show a recurring seasonal response to rainfall with a measurable delay.

This does **not** mean we can predict exactly when a landslide will occur. We're studying relationships in historical observations, not building a real-time early-warning system.

### Step 3 — Connect unstable slopes to roads

We determine which road sections are plausibly exposed to the slopes we're studying.

This requires more than simply measuring the distance between a road and a satellite point. We'll consider terrain geometry, mapped landslide areas and the relationship between slopes and roads.

The result is a set of road sections with different levels of potential landslide exposure.

### Step 4 — Simulate road disruptions

We construct a graph of the regional road network.

We then simulate scenarios where selected road sections become impassable.

For each scenario, we calculate consequences such as:

- Which settlements lose road access to essential services.
- How much travel distances or times increase.
- Whether alternative routes exist.
- How many people could be affected.

These are hypothetical disruption scenarios, not predictions that particular roads will fail.

### Step 5 — Compare different prioritization methods

This is the main scientific experiment.

We compare four approaches:

| Model | Information used |
|---|---|
| **A — Static** | Landslide susceptibility and road-network consequences |
| **B — Ground motion** | Model A + average satellite-measured deformation |
| **C — Temporal** | Model B + changes and patterns in deformation over time |
| **D — Hydrological** | Model C + rainfall–deformation relationships |

The key question is whether **Model D provides meaningfully different or more useful road priorities than Model C**.

If rainfall relationships don't add useful information, that's still a valid scientific finding.

We'll assess how rankings change, how stable they are under different assumptions, and how well they agree with independent historical evidence where available.

## 5. What makes this research different?

Existing research already covers individual parts of the problem:

- Satellite monitoring of landslide deformation.
- Relationships between rainfall and landslide movement.
- Road-network vulnerability to natural hazards.
- Combining InSAR observations with infrastructure risk assessments.

We're **not claiming that nobody has combined satellite observations and road-network analysis before**.

Our specific contribution is testing whether the *temporal relationship between rainfall and observed ground movement* provides additional information for prioritizing road infrastructure according to the consequences of its disruption.

In simpler terms:

**Does understanding how slopes respond to rainfall help us identify which roads are most important to monitor or protect?**

## 6. What we'll deliver in five weeks

Our goal is a small but scientifically defensible case study, not an operational disaster-prediction platform.

By 11 December, we aim to produce:

- A reproducible Python-based analysis pipeline.
- Maps of observed ground movement and exposed roads.
- Rainfall–deformation analysis for selected slopes.
- Road-disruption scenarios showing community isolation and accessibility losses.
- A comparison of the four prioritization approaches.
- A short research paper, figures and presentation.

A dashboard or interactive visualization would be useful, but the research results take priority.

## 7. How we can divide the work

**Member 1 — Satellite deformation analysis**

Obtain EGMS data, process displacement time series, investigate velocity changes and temporal patterns, and implement wavelet analysis if feasible.

**Member 2 — Hydrology and geographical analysis**

Obtain rainfall and terrain data, investigate rainfall–deformation relationships, identify landslide-exposed slopes and roads, and collect historical impact records.

**Member 3 — Road-network analysis**

Build the road graph, model road closures, estimate settlement isolation and emergency accessibility, and implement the prioritization comparison.

We'll need to coordinate closely because the three components depend on one another.

## 8. The biggest risks

**Insufficient satellite observations:** EGMS might not provide enough reliable measurements near the slopes and roads we want to study.

**Insufficient temporal information:** Five to six years of observations might not support robust wavelet conclusions, particularly at longer timescales.

**Insufficient validation data:** Historical road damage is documented, but we may not have precise locations and dates for enough events to evaluate predictive performance.

That's why our first task is to check the actual data before committing to the more advanced analysis.

## 9. The bottom line

We're trying to connect three questions:

**Where is the ground moving?**

**How does that movement relate to rainfall?**

**What happens to nearby communities if the affected roads become unusable?**

The project's value comes from connecting physical observations to practical consequences.

Even if we cannot predict landslides, we can investigate whether satellite-observed deformation dynamics help us prioritize infrastructure monitoring and disaster preparedness more intelligently.
