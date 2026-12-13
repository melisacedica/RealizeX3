# Bicaz Lifeline · Five-minute team talk

Six slides, 50 seconds each. The 558-word script averages 112 words per minute across the talk. Speaker headings and times are rehearsal cues.

## Person 1 · Ground motion and hydrology

### Slide 1 · 0:00–0:50 · Does rainfall change which DN15 roads we would inspect first?

Along DN15 beside Lake Bicaz, landslides repeatedly threaten a vital mountain lifeline. With limited budget, crews must decide which road sections to inspect first. Does knowing how hillsides respond to rain change those priorities? To answer that, we combined two five-year records shown here. First, the dots on this map are Sentinel-1 radar points tracking ground motion—combining vertical and east–west movement with denser line-of-sight coverage where data is sparse. Second, we paired them with daily rainfall and soil moisture at six locations, so we can see how each slope reacts to earlier rain.

### Slide 2 · 0:50–1:40 · Three ways to read a moving slope

To see what those paired records reveal, look at these black points—five years of movement on a hillside near Hangu and Ruginești. We read a moving slope in three ways. Model B tracks its average speed. Model C checks whether that speed shifts beyond seasonal cycles; the red dotted line marks a break in January 2025. Model D tests whether movement lines up with earlier rainfall. Across nineteen radar-observed hillslopes, C and D shared only two of their top five. To see what that means for roads, we first need to map the hillsides.


## Person 2 · GIS and geomorphology

### Slide 3 · 1:40–2:30 · Terrain gives each hillslope a baseline

Each colored area on this map is a hillslope unit. We used a thirty-metre elevation model to divide the wider corridor into thirty-eight units. For each one, Model A combines steepness, terrain wetness, position relative to the surrounding land, and the direction the slope faces. Darker shading indicates a higher terrain score. The same slope boundaries let us attach radar and rainfall results to the landscape. For the nineteen units without usable radar observations, we kept the terrain score. The next question is which roads each slope could affect.

### Slide 4 · 2:30–3:20 · Which road sections could a slope affect?

The shaded area is one mapped hillslope near Bicaz Dam. The orange lines show DN15 sections linked to it. We weighted each link using the distance to the slope and the share of each road section inside a buffer around it. Six slopes contributed to the road sections in our assessment. A mapped overlap gives us a location to investigate. Confirming that debris could reach the road takes field evidence. A published inventory documents seventy-three impact locations, but our reconstruction still needs checking. Now suppose one of the linked sections closes. What happens to the people who use it?


## Person 3 · Network analysis and rankings

### Slide 5 · 3:20–4:10 · A road closure can cost residents time

We closed each of the 131 physical road sections in turn. Using OpenStreetMap roads and population estimates for about 23,200 residents, we calculated the fastest trip to either of two hospitals. The Lifeline Isolation Index counts extra travel time and loss of access. In the highest-ranked closure, near Bicaz hospital, every populated origin still had a route. Yet the population-weighted average trip grew by almost twenty-six minutes. The orange line shows one example. A journey of under three minutes to Bicaz became a seventy-one-minute trip to Târgu Neamț.

### Slide 6 · 4:10–5:00 · Two slope scores, one change in the top ten

For each road, we multiplied the closure burden by the strongest exposure-weighted slope score. The first nine roads kept their order. One broad hillside supplied the leading slope score for all nine, so detours largely set their order. At the cutoff, follow the green line. That road rose from fifteenth under C to tenth under D, taking the last inspection slot. So switching to rainfall-response scoring changed one of ten priorities. Whether rainfall helps predict actual failures remains open. The next step is to check the hospital entrance, detours and slope connections in the field.

## Demo video · 2:00 live narration cues (Slide 8)

Minimal one-sentence cues synced to the green section banner in the top-right corner of the 2-minute demo video ([bicaz_lifeline_demo_2min.mp4](bicaz_lifeline_demo_2min.mp4)).

- **0:00 · Opening map (`What if DN15 closes?`):** Here’s our full workflow in motion—starting with a single closure near Bicaz, which turns a three-minute hospital trip into a seventy-one-minute detour.
- **0:20 · `01 / DATA EXTRACTION`:** First, we extract Copernicus terrain, five years of Sentinel-1 radar, daily rainfall, OpenStreetMap roads, and population.
- **0:38 · `02 / DATA INTEGRATION`:** We align those layers on shared slope and road IDs, and simulate all one hundred thirty-one road closures.
- **0:50 · `03 / MODELS A–D`:** Next, we score every slope four ways—from static terrain and average speed, to trend breaks and rainfall coherence.
- **1:22 · `04 / ROAD PRIORITY`:** Each road section is then ranked by combining slope hazard, road exposure, and hospital-access impact.
- **1:33 · `06 / PRIORITIZATION` → Closing card:** And here is the takeaway: nine of the top ten roads keep the exact same order, with only the tenth link changing—giving crews a clear shortlist for field review.

## Presenter references

The satellite figures and 19-slope comparison come from the [ground-motion and rainfall analysis](https://github.com/melisacedica/RealizeX3/blob/526257b/outputs/reports/p1_insar_hazard_report.md). The maps use the [shared terrain and exposure layers](../docs/SLOPE_SHARED_HANDOFF.md) and the [hospital closure case](../data/processed/p3_network/dn15_full/cases/case_01.json). The final chart uses [ranks for the 131 physical links](../data/processed/p3_network/evaluation/physical_link_rankings.csv).

If asked about historical validation, the exploratory analysis reported an area under the ROC curve of 0.844 for Model C across 38 hillslopes. The impact-point reconstruction and the sampling of unaffected locations still require independent checks before that value can support a prediction claim. [Exploratory results](https://github.com/melisacedica/RealizeX3/blob/526257b/data/processed/p1_insar_hydro/historical_validation_models.csv) · [Inventory review](../docs/NETWORK_RANKING_REVIEW.md)
