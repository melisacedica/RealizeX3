"""Visualizations for Person 1 (EGMS point map, dual-axis plots, WTC scalograms & hydrology)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Approximate DN15 / Bicaz Lake corridor trace & key landmarks (WGS84 lon, lat)
_DN15_CORRIDOR = np.array(
    [
        [25.955, 47.118],
        [25.967, 47.108],  # Poiana Largului
        [25.986, 47.084],
        [26.002, 47.062],
        [26.018, 47.044],  # Hangu
        [26.034, 47.022],
        [26.047, 47.003],  # Buhalnița
        [26.062, 46.985],
        [26.074, 46.968],  # Izvorul Alb
        [26.088, 46.953],
        [26.098, 46.942],  # Bicaz Dam
        [26.095, 46.912],  # Bicaz Town
    ]
)

_BICAZ_LANDMARKS = [
    ("Poiana Largului", 25.967, 47.108),
    ("Hangu", 26.018, 47.044),
    ("Buhalnița", 26.047, 47.003),
    ("Izvorul Alb", 26.074, 46.968),
    ("Bicaz Dam", 26.098, 46.942),
]


def _add_watermark(ax: Any, watermark: str | None, fontsize: int = 18) -> None:
    if not watermark:
        return
    ax.text(
        0.5,
        0.5,
        watermark,
        transform=ax.transAxes,
        fontsize=fontsize,
        fontweight="bold",
        color="crimson",
        alpha=0.18,
        ha="center",
        va="center",
        rotation=18,
        clip_on=True,
        zorder=20,
    )


def _velocity_to_hex(vel: float, vlim: float) -> str:
    cmap = matplotlib.colormaps["RdBu_r"]
    norm_v = float(np.clip((vel + vlim) / (2.0 * vlim), 0.0, 1.0))
    r, g, b, _ = cmap(norm_v)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def _write_leaflet_map(
    df: pd.DataFrame,
    html_path: Path,
    vlim: float,
    title: str,
    watermark: str | None,
) -> Path:
    records = []
    for _, row in df.head(5000).iterrows():
        vel = float(row.get("mean_velocity", 0.0))
        coh = row.get("temporal_coherence", np.nan)
        rmse = row.get("rmse", np.nan)
        records.append(
            {
                "pid": str(row.get("pid", "")),
                "slope_id": str(row.get("slope_id", "unassigned")),
                "lat": round(float(row["lat"]), 6),
                "lon": round(float(row["lon"]), 6),
                "vel": round(vel, 2),
                "coh": round(float(coh), 3) if pd.notna(coh) else None,
                "rmse": round(float(rmse), 2) if pd.notna(rmse) else None,
                "color": _velocity_to_hex(vel, vlim),
            }
        )

    center_lat = float(df["lat"].mean()) if not df.empty else 47.025
    center_lon = float(df["lon"].mean()) if not df.empty else 26.035
    banner = (
        f'<div style="background:#b91c1c;color:#fff;padding:6px 12px;font-weight:bold;">'
        f"{watermark}</div>"
        if watermark
        else ""
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>{title}</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    body {{ margin:0; font-family: system-ui, sans-serif; }}
    #header {{ padding: 8px 14px; background: #0f172a; color: #f8fafc; font-size: 14px; }}
    #map {{ width: 100%; height: calc(100vh - 64px); }}
  </style>
</head>
<body>
  <div id="header"><strong>{title}</strong> — {len(df)} QA-filtered EGMS scatterers</div>
  {banner}
  <div id="map"></div>
  <script>
    const map = L.map('map').setView([{center_lat:.5f}, {center_lon:.5f}], 11);
    L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
      attribution: '&copy; OpenStreetMap contributors'
    }}).addTo(map);
    const pts = {json.dumps(records)};
    pts.forEach(p => {{
      L.circleMarker([p.lat, p.lon], {{
        radius: 5, color: '#1e293b', weight: 0.7, fillColor: p.color, fillOpacity: 0.85
      }}).bindPopup(
        `<b>${{p.pid}}</b><br/>Slope: ${{p.slope_id}}<br/>` +
        `Velocity: ${{p.vel}} mm/yr<br/>Coherence: ${{p.coh ?? 'N/A'}}<br/>` +
        `RMSE: ${{p.rmse ?? 'N/A'}} mm`
      ).addTo(map);
    }});
  </script>
</body>
</html>
"""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html, encoding="utf-8")
    return html_path


def plot_egms_point_map(
    egms_points: pd.DataFrame,
    output_path: Path | str,
    title: str = "Bicaz Lake & DN15 — Sentinel-1 EGMS Scatterer Mean Velocity",
    watermark: str | None = None,
    html_output_path: Path | str | None = None,
) -> Path:
    """Render EGMS spatial coverage and velocity map around Bicaz Lake & DN15."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    df = egms_points.dropna(subset=["lon", "lat"]).copy()
    vel = (
        pd.to_numeric(df["mean_velocity"], errors="coerce").fillna(0.0)
        if "mean_velocity" in df.columns
        else pd.Series(0.0, index=df.index)
    )
    vlim = max(12.0, float(np.percentile(np.abs(vel), 95)) if len(vel) else 15.0)
    vlim = float(np.ceil(vlim / 2.0) * 2.0)

    fig, ax = plt.subplots(figsize=(9.5, 8.2), dpi=160)
    ax.set_facecolor("#f4f6f8")

    # DN15 reference trace
    ax.plot(
        _DN15_CORRIDOR[:, 0],
        _DN15_CORRIDOR[:, 1],
        color="#334155",
        linewidth=2.2,
        linestyle="--",
        alpha=0.75,
        label="DN15 Corridor (approx.)",
        zorder=2,
    )

    sc = ax.scatter(
        df["lon"],
        df["lat"],
        c=vel,
        cmap="RdBu_r",
        vmin=-vlim,
        vmax=vlim,
        s=32,
        edgecolors="#1e293b",
        linewidths=0.35,
        alpha=0.9,
        zorder=4,
    )
    cbar = fig.colorbar(sc, ax=ax, shrink=0.82, pad=0.02)
    cbar.set_label("Mean Velocity (mm/yr; negative = away/downslope)", fontsize=10)

    for name, lx, ly in _BICAZ_LANDMARKS:
        ax.scatter([lx], [ly], marker="^", s=55, color="#0f172a", zorder=5)
        offset = (-68, 4) if name == "Bicaz Dam" else (6, 4)
        ax.annotate(
            name,
            (lx, ly),
            xytext=offset,
            textcoords="offset points",
            fontsize=8.5,
            fontweight="bold",
            color="#0f172a",
            bbox={"boxstyle": "round,pad=0.2", "fc": "white", "alpha": 0.78, "ec": "none"},
            zorder=6,
        )

    coh_med = (
        float(df["temporal_coherence"].median())
        if "temporal_coherence" in df.columns and df["temporal_coherence"].notna().any()
        else np.nan
    )
    stats_lines = [
        f"QA-filtered points: {len(df):,}",
        f"Velocity range: [{vel.min():.1f}, {vel.max():.1f}] mm/yr" if len(vel) else "Empty",
    ]
    if np.isfinite(coh_med):
        stats_lines.append(f"Median coherence: {coh_med:.2f}")
    ax.text(
        0.02,
        0.03,
        "\n".join(stats_lines),
        transform=ax.transAxes,
        fontsize=9,
        bbox={"boxstyle": "round,pad=0.4", "fc": "white", "ec": "#cbd5e1", "alpha": 0.92},
        zorder=10,
    )

    _add_watermark(ax, watermark, fontsize=13)
    ax.margins(x=0.18, y=0.06)
    ax.set_title(title, fontsize=12.5, fontweight="bold", pad=12)
    ax.set_xlabel("Longitude (°E, WGS84)", fontsize=10)
    ax.set_ylabel("Latitude (°N, WGS84)", fontsize=10)
    ax.grid(True, linestyle=":", alpha=0.45)
    ax.legend(loc="upper right", frameon=True)
    ax.set_aspect(1.0 / np.cos(np.radians(47.0)))
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)

    if html_output_path is not None:
        _write_leaflet_map(df, Path(html_output_path), vlim, title, watermark)

    return out


def plot_dual_axis_displacement_rainfall(
    displacement_ts: pd.Series | pd.DataFrame,
    rainfall_ts: pd.DataFrame,
    title: str,
    output_path: Path | str,
    model_c_fit: pd.Series | None = None,
    model_b_vel: float | None = None,
    changepoint_date: str | None = None,
    watermark: str | None = None,
) -> Path:
    """Render a dual-axis plot of InSAR displacement (mm) vs. ERA5 rainfall & soil moisture."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if isinstance(displacement_ts, pd.DataFrame):
        col = "disp_mm" if "disp_mm" in displacement_ts.columns else displacement_ts.columns[0]
        disp = displacement_ts[col].dropna().sort_index()
    else:
        disp = displacement_ts.dropna().sort_index()

    hydro = rainfall_ts.sort_index()
    has_sm = "soil_moisture_l1" in hydro.columns and hydro["soil_moisture_l1"].notna().any()

    if has_sm:
        fig, (ax1, ax_sm) = plt.subplots(
            2, 1, figsize=(11.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [3.0, 1.1]}
        )
    else:
        fig, ax1 = plt.subplots(figsize=(11.5, 5.2))
        ax_sm = None

    # Right axis: 30-day antecedent cumulative rainfall
    ax_rain = ax1.twinx()
    rain_col = "rain_cum_30d" if "rain_cum_30d" in hydro.columns else "precip_mm"
    ax_rain.fill_between(
        hydro.index,
        0.0,
        hydro[rain_col],
        color="#3b82f6",
        alpha=0.22,
        step="mid",
        label="30-day Antecedent Rainfall (mm)" if rain_col == "rain_cum_30d" else "Rain (mm)",
    )
    ax_rain.set_ylabel("30-day Antecedent Rain (mm)", color="#1d4ed8", fontsize=10)
    ax_rain.tick_params(axis="y", labelcolor="#1d4ed8")
    ax_rain.set_ylim(bottom=0.0, top=max(float(hydro[rain_col].max()) * 1.25, 10.0))

    # Left axis: InSAR displacement & model overlays
    ax1.set_zorder(ax_rain.get_zorder() + 1)
    ax1.patch.set_visible(False)
    ax1.plot(
        disp.index,
        disp.to_numpy(dtype=float),
        marker="o",
        markersize=2.8,
        linewidth=1.1,
        color="#0f172a",
        alpha=0.82,
        label="InSAR Displacement (mm)",
    )

    if model_b_vel is not None:
        secs = pd.DatetimeIndex(disp.index).to_numpy(dtype="datetime64[s]").astype(np.int64)
        t_yr = (secs - secs[0]) / (365.25 * 86400.0)
        b_line = float(disp.iloc[0]) + model_b_vel * t_yr
        ax1.plot(
            disp.index,
            b_line,
            linestyle="--",
            linewidth=1.4,
            color="#64748b",
            label=f"Model B Linear ({model_b_vel:+.1f} mm/yr)",
        )

    if model_c_fit is not None and not model_c_fit.empty:
        ax1.plot(
            model_c_fit.index,
            model_c_fit.to_numpy(dtype=float),
            linewidth=2.0,
            color="#dc2626",
            label="Model C Piecewise + Seasonal",
        )

    if changepoint_date is not None and pd.notna(changepoint_date) and str(
        changepoint_date
    ).strip():
        cp_ts = pd.Timestamp(changepoint_date)
        if pd.notna(cp_ts):
            ax1.axvline(
                cp_ts,
                color="#b91c1c",
                linestyle=":",
                linewidth=1.8,
                label=f"Changepoint ({cp_ts.strftime('%Y-%m-%d')})",
            )

    ax1.axhline(0.0, color="#94a3b8", linewidth=0.7, linestyle="-")
    ax1.set_ylabel("Cumulative Displacement (mm)", color="#0f172a", fontsize=10)
    ax1.grid(True, linestyle=":", alpha=0.45)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax_rain.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="lower left", fontsize=8.5, ncol=2, frameon=True)
    ax1.set_title(title, fontsize=12, fontweight="bold", pad=10)
    _add_watermark(ax1, watermark)

    if ax_sm is not None:
        ax_sm.plot(
            hydro.index,
            hydro["soil_moisture_l1"],
            color="#0d9488",
            linewidth=1.3,
            label="Soil Moisture 0–7 cm",
        )
        if "soil_moisture_l2" in hydro.columns and hydro["soil_moisture_l2"].notna().any():
            ax_sm.plot(
                hydro.index,
                hydro["soil_moisture_l2"],
                color="#0369a1",
                linewidth=1.2,
                linestyle="--",
                label="Soil Moisture 7–28 cm",
            )
        ax_sm.set_ylabel("Soil Moist.\n(m³/m³)", fontsize=9)
        ax_sm.grid(True, linestyle=":", alpha=0.45)
        ax_sm.legend(loc="upper right", fontsize=8, ncol=2)
        ax_sm.xaxis.set_major_locator(mdates.YearLocator())
        ax_sm.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    else:
        ax1.xaxis.set_major_locator(mdates.YearLocator())
        ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def plot_wtc_scalogram(
    wtc_result: dict[str, Any],
    dates: pd.DatetimeIndex,
    title: str,
    output_path: Path | str,
    watermark: str | None = None,
) -> Path:
    """Plot Wavelet Transform Coherence (WTC) scalogram with 95% significance & COI."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wtc = wtc_result["wtc"]
    periods = wtc_result["periods"]
    coi = wtc_result["coi"]
    sig95 = wtc_result["sig95"][:, None]
    phase = wtc_result["phase"]

    fig, ax = plt.subplots(figsize=(11.0, 5.0), dpi=160)
    t_num = mdates.date2num(dates.to_pydatetime())
    log2_p = np.log2(periods)

    cf = ax.contourf(t_num, log2_p, wtc, levels=np.linspace(0.0, 1.0, 21), cmap="viridis")
    cbar = fig.colorbar(cf, ax=ax, pad=0.02)
    cbar.set_label("Wavelet Coherence (R²)", fontsize=10)

    # 95% AR(1) significance contour
    if np.any(wtc >= sig95) and np.any(wtc < sig95):
        ax.contour(
            t_num,
            log2_p,
            wtc - sig95,
            levels=[0.0],
            colors=["white"],
            linewidths=1.6,
        )

    # Cone of Influence shading
    coi_log2 = np.log2(np.clip(coi, periods.min(), periods.max() * 1.5))
    ax.plot(t_num, coi_log2, color="#f8fafc", linestyle="--", linewidth=1.3, label="COI")
    ax.fill_between(
        t_num,
        coi_log2,
        float(log2_p.max()),
        color="black",
        alpha=0.28,
        hatch="///",
    )

    # Phase arrows where coherence is elevated
    step_t = max(1, len(t_num) // 24)
    step_s = max(1, len(periods) // 10)
    sub_wtc = wtc[::step_s, ::step_t]
    sub_phase = phase[::step_s, ::step_t]
    tt, pp = np.meshgrid(t_num[::step_t], log2_p[::step_s])
    show = sub_wtc >= 0.65
    if np.any(show):
        ax.quiver(
            tt[show],
            pp[show],
            np.cos(sub_phase[show]),
            np.sin(sub_phase[show]),
            color="white",
            scale=32,
            width=0.0025,
            headwidth=3.5,
            alpha=0.85,
        )

    tick_periods = [
        p for p in (16, 32, 64, 128, 256, 365, 512) if periods.min() <= p <= periods.max()
    ]
    if tick_periods:
        ax.set_yticks(np.log2(tick_periods))
        ax.set_yticklabels([f"{p}d" for p in tick_periods])
    ax.invert_yaxis()
    ax.xaxis_date()
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    _add_watermark(ax, watermark)
    ax.set_title(title, fontsize=11.5, fontweight="bold", pad=10)
    ax.set_ylabel("Period (days, log₂ scale)", fontsize=10)
    ax.set_xlabel("Year", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def plot_era5_hydrology_overview(era5_daily: pd.DataFrame, output_path: Path | str) -> Path:
    """Plot real 2020-2025 ERA5-Land daily/30-day rainfall and soil moisture for Bicaz."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = era5_daily.sort_index()
    rain_30 = df["precip_mm"].rolling(30, min_periods=1).sum()

    fig, (ax_p, ax_sm) = plt.subplots(
        2, 1, figsize=(11.5, 6.0), sharex=True, gridspec_kw={"height_ratios": [1.3, 1.0]}
    )

    ax_p.bar(
        df.index, df["precip_mm"], width=1.5, color="#60a5fa", alpha=0.65, label="Daily Precip"
    )
    ax_p2 = ax_p.twinx()
    ax_p2.plot(df.index, rain_30, color="#1e3a8a", linewidth=1.4, label="30-day Cumulative Rain")
    ax_p.set_ylabel("Daily Rain (mm/day)", color="#2563eb")
    ax_p2.set_ylabel("30-day Rain (mm)", color="#1e3a8a")
    ax_p.set_title(
        "Bicaz Lake & DN15 Corridor — Real ERA5-Land Hydrological Forcing (2020–2025)",
        fontsize=12,
        fontweight="bold",
    )
    ax_p.grid(True, linestyle=":", alpha=0.4)

    if "soil_moisture_l1" in df.columns:
        ax_sm.plot(df.index, df["soil_moisture_l1"], color="#0d9488", label="Layer 1 (0–7 cm)")
    if "soil_moisture_l2" in df.columns:
        ax_sm.plot(df.index, df["soil_moisture_l2"], color="#0284c7", label="Layer 2 (7–28 cm)")
    if "soil_moisture_l3" in df.columns:
        ax_sm.plot(
            df.index,
            df["soil_moisture_l3"],
            color="#475569",
            linestyle="--",
            label="Layer 3 (28–100 cm)",
        )
    ax_sm.set_ylabel("Vol. Soil Water (m³/m³)")
    ax_sm.grid(True, linestyle=":", alpha=0.4)
    ax_sm.legend(loc="upper right", ncol=3, fontsize=8.5)
    ax_sm.xaxis.set_major_locator(mdates.YearLocator())
    ax_sm.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out
