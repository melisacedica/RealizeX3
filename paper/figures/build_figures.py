"""Generate polished 300-DPI publication figures for DN15_RESEARCH_PAPER."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import MultiPolygon, Polygon

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[1]
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 10.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.linewidth": 0.7,
        "figure.dpi": 300,
    }
)


def _clean_display_geom(geom):
    """Fill tiny DEM raster holes purely for clean cartographic shading."""
    g = geom.buffer(0)
    if isinstance(g, Polygon):
        g = Polygon(g.exterior)
    elif isinstance(g, MultiPolygon):
        parts = [Polygon(p.exterior) for p in g.geoms if p.area > 1e-6]
        g = MultiPolygon(parts) if parts else g
    return g.buffer(0.0025).buffer(-0.0020).simplify(0.0012, preserve_topology=True)


def load_common():
    su = gpd.read_file(REPO / "data/shared/slope_units.gpkg").to_crs("EPSG:4326")
    su["slope_id"] = su["slope_id"].astype(str)
    su["geom_clean"] = su.geometry.apply(_clean_display_geom)
    hz = pd.read_csv(REPO / "data/shared/slope_hazards.csv")
    hz["slope_id"] = hz["slope_id"].astype(str)
    su = su.merge(hz, on="slope_id", how="left")

    rd = gpd.read_file(REPO / "data/shared/road_edges.gpkg")
    if rd.crs is None:
        rd = rd.set_crs("EPSG:4326")
    else:
        rd = rd.to_crs("EPSG:4326")

    rank = pd.read_csv(REPO / "data/processed/p3_network/evaluation/physical_link_rankings.csv")
    attr = (
        pd.read_csv(REPO / "data/processed/p3_network/evaluation/review_attribution.csv")
        .drop_duplicates("scenario_id")
    )
    fac = pd.read_csv(REPO / "src/bicaz_lifeline/network/pilot/facilities.csv")
    return su, rd, rank, attr, fac


def build_fig1_study_area(su, rd, rank, fac):
    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=300)
    ax.set_facecolor("#f8fafc")

    # Background road network (clipped lightly by axis limits)
    rd.plot(ax=ax, color="#d5dce3", linewidth=0.45, alpha=0.85, zorder=1)

    su_plot = su.set_geometry("geom_clean")

    # 3 background categories of non-contributing slopes
    contrib_ids = {"1", "2", "5", "6", "15", "16"}
    bg = su_plot[~su_plot["slope_id"].isin(contrib_ids)]
    bg_prior = bg[bg["insar_coverage"] == "prior_fallback"]
    bg_l2b = bg[bg["insar_coverage"] == "egms_l2b_densified"]
    bg_l3 = bg[bg["insar_coverage"] == "egms_l3_2d"]

    bg_prior.plot(ax=ax, facecolor="#cbd5e1", edgecolor="#94a3b8", linewidth=0.35, alpha=0.55, zorder=2)
    bg_l2b.plot(ax=ax, facecolor="#bfdbfe", edgecolor="#60a5fa", linewidth=0.45, alpha=0.65, zorder=2)
    bg_l3.plot(ax=ax, facecolor="#fde68a", edgecolor="#d97706", linewidth=0.45, alpha=0.60, zorder=2)

    # 6 assessed contributing slope units with distinct clean fills
    contrib_colors = {
        "2": ("#ef4444", "S2 · 184.5 km²"),
        "1": ("#f97316", "S1 · 113.4 km²"),
        "16": ("#7c3aed", "S16 · 96.8 km²"),
        "15": ("#0ea5e9", "S15 · 61.0 km²"),
        "6": ("#10b981", "S6 · 19.5 km²"),
        "5": ("#eab308", "S5 · 9.8 km²"),
    }
    for sid, (col, _) in contrib_colors.items():
        sub = su_plot[su_plot["slope_id"] == sid]
        sub.plot(ax=ax, facecolor=col, edgecolor=col, linewidth=1.0, alpha=0.30, zorder=3)
        sub.boundary.plot(ax=ax, color=col, linewidth=1.1, alpha=0.85, zorder=3)

    # Assessed 131 physical DN15 links
    dn15 = rd[rd["edge_id"].isin(rank["representative_edge_id"])]
    dn15.plot(ax=ax, color="#0f172a", linewidth=2.3, zorder=5)

    # Study window dashed rectangle [25.85, 46.88, 26.20, 47.18]
    rect = mpatches.Rectangle(
        (25.85, 46.88),
        26.20 - 25.85,
        47.18 - 46.88,
        linewidth=1.5,
        edgecolor="#b91c1c",
        facecolor="none",
        linestyle="--",
        zorder=6,
    )
    ax.add_patch(rect)
    ax.text(
        26.025,
        47.173,
        "DN15 closure window (131 links · 23,208 residents)",
        fontsize=7.6,
        fontweight="bold",
        color="#991b1b",
        ha="center",
        va="top",
        bbox=dict(boxstyle="round,pad=0.24", fc="white", ec="#fca5a5", alpha=0.94),
        zorder=8,
    )

    # Hospitals
    for _, row in fac.iterrows():
        ax.scatter(
            row["lon"],
            row["lat"],
            marker="*",
            s=190,
            color="#dc2626",
            edgecolor="black",
            linewidth=0.7,
            zorder=9,
        )

    ax.annotate(
        "Târgu Neamț\nhospital proxy",
        xy=(26.3589, 47.2081),
        xytext=(26.24, 47.218),
        fontsize=8,
        fontweight="bold",
        color="#111827",
        ha="right",
        va="center",
        arrowprops=dict(arrowstyle="->", color="#374151", lw=0.8),
        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#d1d5db", alpha=0.92),
        zorder=10,
    )
    ax.annotate(
        "Bicaz hospital\nproxy",
        xy=(26.0871, 46.9204),
        xytext=(25.955, 46.842),
        fontsize=8,
        fontweight="bold",
        color="#111827",
        ha="center",
        va="center",
        arrowprops=dict(arrowstyle="->", color="#374151", lw=0.9),
        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#d1d5db", alpha=0.92),
        zorder=10,
    )

    # Clean non-overlapping callouts for the 6 contributing slope units
    slope_callouts = {
        "2": ((25.97, 47.085), (25.73, 47.125), "S2 (184.5 km²)\nHangu / Ruginești"),
        "1": ((26.065, 47.035), (26.225, 47.075), "S1 (113.4 km²)\nHangu / Ruginești"),
        "6": ((26.115, 46.978), (26.245, 47.005), "S6 (19.5 km²)\nChirițeni / E. Shore"),
        "5": ((26.115, 46.956), (26.245, 46.956), "S5 (9.8 km²) · Bicaz Dam"),
        "16": ((26.165, 46.895), (26.16, 46.835), "S16 (96.8 km²)\nAlexandru cel Bun / Bistrița\n(wins top 9 road links)"),
        "15": ((26.38, 46.895), (26.38, 46.838), "S15 (61.0 km²)\nPiatra Neamț"),
    }
    for sid, (xy, xytext, text) in slope_callouts.items():
        col = contrib_colors[sid][0]
        ax.annotate(
            text,
            xy=xy,
            xytext=xytext,
            fontsize=7.4,
            fontweight="bold" if sid in {"16", "2", "1", "6"} else "normal",
            color="#111827",
            ha="center",
            va="center",
            arrowprops=dict(arrowstyle="->", color=col, lw=1.0),
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=col, lw=0.9, alpha=0.94),
            zorder=10,
        )

    # Town context labels in western corridor (cleanly placed away from polygons)
    towns = [
        ("Toplița", 25.35, 46.925, (25.35, 46.872)),
        ("Borsec", 25.57, 46.97, (25.57, 47.022)),
        ("Poiana Largului", 25.966, 47.107, (26.075, 47.125)),
        ("Piatra Neamț", 26.37, 46.927, (26.38, 46.975)),
    ]
    for name, tx, ty, (lx, ly) in towns:
        ax.scatter(tx, ty, marker="^", s=24, color="#334155", zorder=7)
        ax.annotate(
            name,
            xy=(tx, ty),
            xytext=(lx, ly),
            fontsize=7.5,
            color="#334155",
            ha="center",
            va="center",
            arrowprops=dict(arrowstyle="-", color="#94a3b8", lw=0.6),
            zorder=8,
        )

    ax.set_xlim(25.24, 26.52)
    ax.set_ylim(46.805, 47.245)
    ax.set_xlabel("Longitude (°E, WGS84)")
    ax.set_ylabel("Latitude (°N, WGS84)")
    ax.set_title(
        "DN15 Corridor Study Area: 38 Hillslope Units, 6 Assessed Contributing Slopes, and Hospital Network",
        pad=8,
    )
    ax.grid(True, linestyle=":", linewidth=0.45, color="#cbd5e1", zorder=0)

    # Legend
    handles = [
        Line2D([0], [0], color="#0f172a", lw=2.3, label="Assessed DN15 links (131)"),
        Line2D([0], [0], color="#d5dce3", lw=1.2, label="Saved OSM road network"),
        mpatches.Patch(facecolor="none", edgecolor="#b91c1c", linestyle="--", lw=1.3, label="Closure study window"),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#dc2626", markeredgecolor="k", markersize=10, label="Hospital access proxy (2)"),
        mpatches.Patch(facecolor="#7c3aed", edgecolor="#7c3aed", alpha=0.35, label="Contributing L3 slopes (6)"),
        mpatches.Patch(facecolor="#fde68a", edgecolor="#d97706", alpha=0.6, label="Other L3 slopes (7)"),
        mpatches.Patch(facecolor="#bfdbfe", edgecolor="#60a5fa", alpha=0.65, label="L2B-densified slopes (6)"),
        mpatches.Patch(facecolor="#cbd5e1", edgecolor="#94a3b8", alpha=0.6, label="Forest prior fallback (19)"),
    ]
    ax.legend(
        handles=handles,
        loc="upper left",
        ncol=2,
        frameon=True,
        facecolor="white",
        edgecolor="#cbd5e1",
        framealpha=0.95,
        fontsize=7.3,
        handlelength=1.6,
    )

    fig.tight_layout()
    fig.savefig(OUT / "fig1_study_area.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("Saved fig1_study_area.png")


def build_fig2_su16_signal():
    """Compose clean 2-panel (a) displacement + rainfall & (b) WTC scalogram for SU_16."""
    img_a = Image.open(REPO / "outputs/figures/p1_dual_axis_SU_16.png").convert("RGB")
    img_b = Image.open(REPO / "outputs/figures/p1_wtc_SU_16.png").convert("RGB")

    # Normalize widths to match
    target_w = min(img_a.width, img_b.width)
    if img_a.width != target_w:
        img_a = img_a.resize((target_w, int(img_a.height * target_w / img_a.width)), Image.Resampling.LANCZOS)
    if img_b.width != target_w:
        img_b = img_b.resize((target_w, int(img_b.height * target_w / img_b.width)), Image.Resampling.LANCZOS)

    pad = 24
    canvas = Image.new("RGB", (target_w, img_a.height + img_b.height + pad), "white")
    canvas.paste(img_a, (0, 0))
    canvas.paste(img_b, (0, img_a.height + pad))

    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 58)
    except OSError:
        font = ImageFont.load_default()

    # Add crisp (a) and (b) panel badges
    for label, y0 in [("(a)", 18), ("(b)", img_a.height + pad + 18)]:
        bbox = draw.textbbox((26, y0), label, font=font)
        draw.rectangle(
            [bbox[0] - 10, bbox[1] - 6, bbox[2] + 10, bbox[3] + 10],
            fill="white",
            outline="#cbd5e1",
            width=2,
        )
        draw.text((26, y0), label, fill="#0f172a", font=font)

    canvas.save(OUT / "fig2_su16_signal.png", dpi=(300, 300))
    print("Saved fig2_su16_signal.png")


def build_fig3_road_priorities(su, rd, rank, attr):
    fig, (ax_map, ax_bar) = plt.subplots(
        1, 2, figsize=(11.4, 5.2), dpi=300, gridspec_kw={"width_ratios": [1.05, 1.18]}
    )

    # --- Panel (a): Clean corridor map with shaded contributing slopes ---
    ax_map.set_facecolor("#f8fafc")
    rd.plot(ax=ax_map, color="#e2e8f0", linewidth=0.45, zorder=1)

    su_plot = su.set_geometry("geom_clean")
    slope_styles = {
        "16": ("#ddd6fe", "#7c3aed", "S16 (96.8 km²)\nWins #1–#9"),
        "6": ("#a7f3d0", "#059669", "S6 (19.5 km²)"),
        "1": ("#fed7aa", "#ea580c", "S1 (113.4 km²)"),
        "2": ("#fecaca", "#dc2626", "S2 (184.5 km²)"),
        "5": ("#fef08a", "#ca8a04", "S5"),
    }
    for sid, (fc, ec, _) in slope_styles.items():
        sub = su_plot[su_plot["slope_id"] == sid]
        sub.plot(ax=ax_map, facecolor=fc, edgecolor=ec, linewidth=0.85, alpha=0.45, zorder=2)

    # Plot 131 physical links colored by risk_C (with thin dark casing so yellow links stay vivid)
    dn15 = rank.merge(rd[["edge_id", "geometry"]], left_on="representative_edge_id", right_on="edge_id")
    dn15 = gpd.GeoDataFrame(dn15, geometry="geometry", crs="EPSG:4326")
    dn15_attr = dn15.merge(attr, on="scenario_id")

    norm = Normalize(vmin=0.0, vmax=0.30)
    cmap = plt.get_cmap("YlOrRd")
    dn15_sorted = dn15_attr.sort_values("risk_C")
    dn15_sorted.plot(ax=ax_map, color="#334155", linewidth=3.4, alpha=0.35, zorder=3)
    for _, row in dn15_sorted.iterrows():
        col = cmap(norm(row["risk_C"]))
        lw = 3.0 if row["rank_C"] <= 15 else 2.0
        gpd.GeoSeries([row.geometry]).plot(ax=ax_map, color=col, linewidth=lw, zorder=4)

    # Highlight key links
    link1 = dn15_attr[dn15_attr["rank_C"] == 1].iloc[0]
    link10 = dn15_attr[dn15_attr["rank_C"] == 10].iloc[0]
    link15 = dn15_attr[dn15_attr["rank_C"] == 15].iloc[0]

    for row, mk_col in [(link1, "#991b1b"), (link10, "#9a3412"), (link15, "#1d4ed8")]:
        c = row.geometry.centroid
        ax_map.scatter(c.x, c.y, s=55, color=mk_col, edgecolor="white", linewidth=1.0, zorder=8)

    c1 = link1.geometry.centroid
    ax_map.annotate(
        "#1 Bicaz Hosp. (S16)\nLII = 0.401 · C = 0.289 · D = 0.220",
        xy=(c1.x, c1.y),
        xytext=(25.955, 46.872),
        fontsize=7.3,
        fontweight="bold",
        color="#7f1d1d",
        ha="center",
        va="center",
        arrowprops=dict(arrowstyle="->", color="#991b1b", lw=1.1),
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#991b1b", lw=0.9, alpha=0.95),
        zorder=9,
    )
    c10 = link10.geometry.centroid
    ax_map.annotate(
        "C#10 → D#14\nRuginești (S2 → S1)",
        xy=(c10.x, c10.y),
        xytext=(25.945, 46.995),
        fontsize=7.3,
        fontweight="bold",
        color="#9a3412",
        ha="center",
        va="center",
        arrowprops=dict(arrowstyle="->", color="#9a3412", lw=1.0),
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#c2410c", lw=0.9, alpha=0.95),
        zorder=9,
    )
    c15 = link15.geometry.centroid
    ax_map.annotate(
        "C#15 → D#10\nChirițeni (S6)",
        xy=(c15.x, c15.y),
        xytext=(26.205, 46.978),
        fontsize=7.3,
        fontweight="bold",
        color="#1e40af",
        ha="center",
        va="center",
        arrowprops=dict(arrowstyle="->", color="#1d4ed8", lw=1.0),
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#2563eb", lw=0.9, alpha=0.95),
        zorder=9,
    )

    # Clean slope region tags on map
    halo = [pe.withStroke(linewidth=2.5, foreground="white")]
    ax_map.text(25.885, 47.068, "S2\n(184.5 km²)", fontsize=7.3, color="#991b1b", fontweight="bold", ha="center", path_effects=halo, zorder=6)
    ax_map.text(26.165, 47.052, "S1\n(113.4 km²)", fontsize=7.3, color="#9a3412", fontweight="bold", ha="center", path_effects=halo, zorder=6)
    ax_map.text(26.205, 46.885, "S16\n(96.8 km²)", fontsize=7.3, color="#5b21b6", fontweight="bold", ha="center", path_effects=halo, zorder=6)

    sm = ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax_map, fraction=0.040, pad=0.02, shrink=0.80)
    cbar.set_label("Model C priority score ($R_C$)", fontsize=8.2)

    ax_map.set_xlim(25.82, 26.26)
    ax_map.set_ylim(46.85, 47.125)
    ax_map.set_xlabel("Longitude (°E)")
    ax_map.set_ylabel("Latitude (°N)")
    ax_map.set_title("(a) DN15 Priority Map (131 Links)", pad=7)
    ax_map.text(
        25.832,
        47.114,
        "ρ(C, D) = 0.9955 · Top-10 overlap = 9/10",
        fontsize=7.3,
        fontweight="bold",
        color="#1e293b",
        va="top",
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#cbd5e1", alpha=0.94),
        zorder=8,
    )
    ax_map.grid(True, linestyle=":", linewidth=0.45, color="#cbd5e1", zorder=0)

    # --- Panel (b): Top-15 grouped horizontal bar chart with human-readable labels ---
    top15 = rank.merge(attr, on="scenario_id").sort_values("rank_C").head(15).copy()
    human_names = {
        "single_11599876643_4856079971_0": "C#1/D#1 · Bicaz Hosp. N [S16]",
        "single_11599876643_384755230_0": "C#2/D#2 · Bicaz Town S [S16]",
        "single_384755229_384755230_0": "C#3/D#3 · Bicaz Junction [S16]",
        "single_1812937442_2886965911_0": "C#4/D#4 · Bicaz–Tarcău 1 [S16]",
        "single_384755228_4856079959_0": "C#5/D#5 · Bicaz Dam App. S [S16]",
        "single_2749489038_384755121_0": "C#6/D#6 · Bicaz–Tarcău 2 [S16]",
        "single_2749488992_2749489038_0": "C#7/D#7 · Bicaz–Tarcău 3 [S16]",
        "single_3605999157_384755019_0": "C#8/D#8 · Bicaz Dam App. N [S16]",
        "single_2886966186_384755164_0": "C#9/D#9 · Tarcău Valley [S16]",
        "single_12213983840_2954471112_0": "C#10/D#14 · Ruginești S [S2→S1]",
        "single_384754401_6520946807_0": "C#11/D#19 · Buhalnița S [S2]",
        "single_384754361_384754401_0": "C#12/D#18 · Buhalnița Mid [S2→S1]",
        "single_2954471280_6520946807_0": "C#13/D#16 · Ruginești N [S2→S1]",
        "single_384754322_384754361_0": "C#14/D#17 · Buhalnița N [S2→S1]",
        "single_13394582801_1804028866_0": "C#15/D#10 · Chirițeni Shore [S6]",
    }
    labels = [human_names[sid] for sid in top15["scenario_id"]]
    y = np.arange(len(top15))[::-1]
    bar_h = 0.19

    ax_bar.barh(y + 1.5 * bar_h, top15["risk_D"], height=bar_h, color="#dc2626", label="Model D (Rainfall WTC)")
    ax_bar.barh(y + 0.5 * bar_h, top15["risk_C"], height=bar_h, color="#d97706", label="Model C (Temporal / CP)")
    ax_bar.barh(y - 0.5 * bar_h, top15["risk_B"], height=bar_h, color="#2563eb", label="Model B (Mean Motion)")
    ax_bar.barh(y - 1.5 * bar_h, top15["risk_A"], height=bar_h, color="#64748b", label="Model A (Terrain)")

    # Visual divider between ranks 1-9 (S16 constant multiplier zone) and ranks 10-15
    ax_bar.axhline(5.5, color="#6d28d9", linestyle="--", linewidth=0.95, alpha=0.85)
    ax_bar.text(
        0.310,
        5.72,
        "▲ Ranks 1–9: all led by Slope 16 (identical order)",
        fontsize=7.0,
        color="#5b21b6",
        fontweight="bold",
        ha="right",
        va="bottom",
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.85),
    )
    ax_bar.text(
        0.310,
        5.28,
        "▼ Ranks 10–15: cross-slope swaps (S2/S1 vs. S6)",
        fontsize=7.0,
        color="#9a3412",
        fontweight="bold",
        ha="right",
        va="top",
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.85),
    )

    ax_bar.set_yticks(y)
    ax_bar.set_yticklabels(labels, fontsize=7.4)
    ax_bar.set_xlim(0.0, 0.315)
    ax_bar.set_xlabel("Dimensionless priority score ($R_m = \\mathrm{LII} \\times \\max_s[H_m \\cdot w_{\\mathrm{exp}} \\cdot w_{\\mathrm{cat}}]$)")
    ax_bar.set_title("(b) Top-15 DN15 Physical Links Across Models A–D", pad=7)
    ax_bar.grid(axis="x", linestyle=":", linewidth=0.5, color="#cbd5e1")
    ax_bar.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#cbd5e1", fontsize=7.5)

    fig.tight_layout()
    fig.savefig(OUT / "fig3_road_priorities.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("Saved fig3_road_priorities.png")


def build_fig4_case01(rd, fac):
    pop = gpd.read_file(REPO / "data/processed/p3_network/dn15_full/cases/case_01_population.geojson")
    rt = gpd.read_file(REPO / "data/processed/p3_network/dn15_full/cases/case_01_routes.geojson")
    meta = json.load(open(REPO / "data/processed/p3_network/dn15_full/cases/case_01.json"))

    closure_edges = rd[rd["edge_id"].isin(["11599876643_4856079971_0", "4856079971_11599876643_0"])]
    closure_pt = closure_edges.geometry.union_all().centroid

    ex = meta["example_route"]
    ex_lon, ex_lat = ex["lon"], ex["lat"]
    rt_after = rt[rt["scenario"] == "closure"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.9), dpi=300, sharex=True, sharey=True)

    # Size scaling for population origins
    sizes = 8 + 58 * np.sqrt(pop["population"].clip(lower=0) / pop["population"].max())

    # Panel (a): Baseline travel time
    ax1.set_facecolor("#fafafa")
    rd.plot(ax=ax1, color="#e2e8f0", linewidth=0.45, zorder=1)
    sc1 = ax1.scatter(
        pop.geometry.x,
        pop.geometry.y,
        c=pop["baseline_minutes"],
        s=sizes,
        cmap="viridis",
        vmin=0,
        vmax=58,
        alpha=0.88,
        edgecolors="none",
        zorder=3,
    )
    cbar1 = fig.colorbar(sc1, ax=ax1, fraction=0.042, pad=0.02, shrink=0.85)
    cbar1.set_label("Baseline travel time to nearest hospital (min)", fontsize=8)

    # Panel (b): Added travel time after closure
    ax2.set_facecolor("#fafafa")
    rd.plot(ax=ax2, color="#e2e8f0", linewidth=0.45, zorder=1)
    unaffected = pop[pop["additional_minutes"] <= 1e-6]
    affected = pop[pop["additional_minutes"] > 1e-6]
    sizes_unaff = 8 + 58 * np.sqrt(unaffected["population"].clip(lower=0) / pop["population"].max())
    sizes_aff = 8 + 58 * np.sqrt(affected["population"].clip(lower=0) / pop["population"].max())

    ax2.scatter(
        unaffected.geometry.x,
        unaffected.geometry.y,
        color="#cbd5e1",
        s=sizes_unaff,
        alpha=0.75,
        edgecolors="none",
        zorder=2,
    )
    sc2 = ax2.scatter(
        affected.geometry.x,
        affected.geometry.y,
        c=affected["additional_minutes"],
        s=sizes_aff,
        cmap="YlOrRd",
        vmin=0,
        vmax=72,
        alpha=0.92,
        edgecolors="#7f1d1d",
        linewidths=0.15,
        zorder=4,
    )
    rt_after.plot(ax=ax2, color="#1d4ed8", linewidth=2.0, zorder=5)
    cbar2 = fig.colorbar(sc2, ax=ax2, fraction=0.042, pad=0.02, shrink=0.85)
    cbar2.set_label("Added travel time among served origins (min)", fontsize=8)

    # Shared landmarks, hospitals, closure C, and example origin E (with clean non-overlapping callouts!)
    town_refs = [
        ("Poiana Largului", 25.966, 47.090),
        ("Hangu", 26.048, 47.037),
        ("Buhalnița", 26.100, 47.012),
    ]
    for ax in (ax1, ax2):
        for _, frow in fac.iterrows():
            ax.scatter(
                frow["lon"],
                frow["lat"],
                marker="*",
                s=165,
                color="#111827",
                edgecolor="white",
                linewidth=0.6,
                zorder=9,
            )
        ax.scatter(
            closure_pt.x,
            closure_pt.y,
            marker="D",
            s=52,
            color="#dc2626",
            edgecolor="black",
            linewidth=0.7,
            zorder=10,
        )
        ax.scatter(
            ex_lon,
            ex_lat,
            marker="o",
            s=46,
            color="#1d4ed8",
            edgecolor="white",
            linewidth=0.9,
            zorder=10,
        )

        # Clean leader annotations around Bicaz so NOTHING overlaps!
        ax.annotate(
            "Târgu Neamț hospital",
            xy=(26.3589, 47.2081),
            xytext=(26.31, 47.212),
            fontsize=7.5,
            fontweight="bold",
            ha="right",
            va="center",
            color="#111827",
            zorder=10,
        )
        ax.annotate(
            "Closure C &\nBicaz hospital",
            xy=(closure_pt.x, closure_pt.y),
            xytext=(26.175, 46.968),
            fontsize=7.3,
            fontweight="bold",
            color="#991b1b",
            ha="left",
            va="center",
            arrowprops=dict(arrowstyle="->", color="#dc2626", lw=0.9),
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#fca5a5", alpha=0.94),
            zorder=11,
        )
        ax.annotate(
            "Origin E (237 res.)",
            xy=(ex_lon, ex_lat),
            xytext=(25.985, 46.952),
            fontsize=7.3,
            fontweight="bold",
            color="#1e3a8a",
            ha="right",
            va="center",
            arrowprops=dict(arrowstyle="->", color="#1d4ed8", lw=0.9),
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#93c5fd", alpha=0.94),
            zorder=11,
        )
        for tname, tx, ty in town_refs:
            ax.text(
                tx,
                ty,
                tname,
                fontsize=7.0,
                color="#334155",
                ha="left",
                va="center",
                path_effects=[pe.withStroke(linewidth=2.3, foreground="white")],
                zorder=8,
            )

        ax.set_xlim(25.815, 26.425)
        ax.set_ylim(46.845, 47.232)
        ax.set_xlabel("Longitude (°E)")
        ax.grid(True, linestyle=":", linewidth=0.4, color="#cbd5e1", zorder=0)

    ax1.set_ylabel("Latitude (°N)")
    ax1.set_title("(a) Baseline Hospital Access (All 961 Origins Served)", pad=7)
    ax2.set_title("(b) After #1 Link Closure (LII = 0.4014 · +25.9 min Mean Delay)", pad=7)

    # Detour annotation on panel (b)
    ax2.text(
        26.31,
        47.065,
        "Detour for E:\n2.7 min (Bicaz)\n→ 71.4 min\n(Târgu Neamț)",
        fontsize=7.3,
        fontweight="bold",
        color="#1e3a8a",
        ha="right",
        va="center",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#93c5fd", alpha=0.95),
        zorder=11,
    )

    handles = [
        Line2D([0], [0], marker="D", color="w", markerfacecolor="#dc2626", markeredgecolor="k", markersize=6.5, label="Closure C (#1 DN15 link)"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#1d4ed8", markeredgecolor="k", markersize=6.5, label="Example origin E (max pop. × delay)"),
        Line2D([0], [0], color="#1d4ed8", lw=2.0, label="Post-closure fastest route from E"),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#111827", markeredgecolor="k", markersize=9.5, label="Provisional hospital proxy"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#cbd5e1", markersize=6, label="Unaffected origin (0 min added)"),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=3,
        frameon=True,
        facecolor="white",
        edgecolor="#cbd5e1",
        fontsize=7.6,
        bbox_to_anchor=(0.5, -0.045),
    )

    fig.tight_layout(rect=[0, 0.045, 1, 1])
    fig.savefig(OUT / "fig4_case01_closure.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("Saved fig4_case01_closure.png")


if __name__ == "__main__":
    su, rd, rank, attr, fac = load_common()
    build_fig1_study_area(su, rd, rank, fac)
    build_fig2_su16_signal()
    build_fig3_road_priorities(su, rd, rank, attr)
    build_fig4_case01(rd, fac)
