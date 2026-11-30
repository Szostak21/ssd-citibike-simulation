from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib.lines import Line2D

from common import contracts
from common.config import (
    INIT_FILL,
    LAMBDA_PARQUET,
    MANHATTAN_POLYGON,
    OD_PARQUET,
    ROOT,
    STATIONS_JSON,
)
from engine.demand_gen import build_demand_table, generate_customer_stream
from engine.des import SimulationEngine
from strategies.base import ScenarioA

REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"


def compute_station_hotspots(
    seeds: tuple[int, ...] | list[int] = (1, 2, 3, 4, 5),
    top_k: int = 15,
    stations_path: Path = STATIONS_JSON,
    lambda_path: Path = LAMBDA_PARQUET,
    od_path: Path = OD_PARQUET,
    out_csv: Path | None = REPORTS_DIR / "hotspots_top15.csv",
) -> pl.DataFrame:
    stations = contracts.validate_stations(stations_path).stations
    station_ids = [s.station_id for s in stations]
    lambda_df = pl.read_parquet(lambda_path)
    od_df = pl.read_parquet(od_path)
    table = build_demand_table(station_ids, lambda_df, od_df, day_type="weekday", weather_mult=1.0)

    n = len(stations)
    sum_rent = np.zeros(n, dtype=np.float64)
    sum_ret = np.zeros(n, dtype=np.float64)

    for seed in seeds:
        stream = generate_customer_stream(table, seed=int(seed))
        eng = SimulationEngine(
            stations=stations,
            strategy=ScenarioA(),
            seed=int(seed),
            day_type="weekday",
            weather="dry",
            init_fill=INIT_FILL,
            stations_file=stations_path.name,
        )
        res = eng.run(stream, record_snapshots=True)
        for frame in res.snapshots["frames"]:
            sum_rent += np.asarray(frame["fail_rent"], dtype=np.float64)
            sum_ret += np.asarray(frame["fail_return"], dtype=np.float64)

    n_seeds = max(1, len(seeds))
    mean_rent = sum_rent / n_seeds
    mean_ret = sum_ret / n_seeds
    mean_tot = mean_rent + mean_ret

    df = (
        pl.DataFrame(
            {
                "station_id": station_ids,
                "name": [s.name for s in stations],
                "lat": [float(s.lat) for s in stations],
                "lon": [float(s.lon) for s in stations],
                "capacity": [int(s.capacity) for s in stations],
                "fail_rent_mean": np.round(mean_rent, 2),
                "fail_return_mean": np.round(mean_ret, 2),
                "fail_total_mean": np.round(mean_tot, 2),
                "dominant_issue": [
                    "deficit" if r >= f else "overflow" for r, f in zip(mean_rent, mean_ret, strict=True)
                ],
            }
        )
        .sort("fail_total_mean", descending=True)
        .head(int(top_k))
        .with_row_index("rank", offset=1)
    )

    if out_csv is not None:
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        df.write_csv(out_csv)

    return df


def plot_s6_new_stations(
    stations_base: list,
    stations_new: list,
    hotspots_df: pl.DataFrame,
    summary_df: pl.DataFrame,
    out_dir: Path = FIGURES_DIR,
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    poly = np.array(MANHATTAN_POLYGON)

    fig, (ax_map, ax_bar) = plt.subplots(
        1,
        2,
        figsize=(14.5, 6.8),
        dpi=300,
        gridspec_kw={"width_ratios": [1.0, 1.25]},
    )
    fig.patch.set_facecolor("white")

    # Panel A
    poly_closed = np.vstack([poly, poly[0]])
    ax_map.plot(poly_closed[:, 0], poly_closed[:, 1], color="#334155", linewidth=1.2, alpha=0.85, zorder=1)
    ax_map.fill(poly_closed[:, 0], poly_closed[:, 1], color="#f8fafc", alpha=0.95, zorder=0)

    base_lon = [float(s.lon) for s in stations_base]
    base_lat = [float(s.lat) for s in stations_base]
    ax_map.scatter(base_lon, base_lat, s=11, c="#cbd5e1", edgecolors="none", alpha=0.75, zorder=2)

    hs_rows = hotspots_df.to_dicts()
    sat_stations = [s for s in stations_new if s.station_id.startswith("NEW_")]
    by_id = {s.station_id: s for s in stations_base}

    for idx, row in enumerate(hs_rows):
        color = "#dc2626" if row["dominant_issue"] == "deficit" else "#7c3aed"
        size = 38 + 110 * (row["fail_total_mean"] / max(hs_rows[0]["fail_total_mean"], 1.0))
        ax_map.scatter(
            [row["lon"]],
            [row["lat"]],
            s=size,
            c=color,
            edgecolors="#0f172a",
            linewidths=0.7,
            alpha=0.9,
            zorder=4,
        )
        if idx < len(sat_stations):
            sat = sat_stations[idx]
            parent = by_id.get(row["station_id"])
            if parent is not None:
                ax_map.plot(
                    [parent.lon, sat.lon],
                    [parent.lat, sat.lat],
                    color="#059669",
                    linewidth=1.1,
                    alpha=0.75,
                    zorder=3,
                )

    if sat_stations:
        ax_map.scatter(
            [float(s.lon) for s in sat_stations],
            [float(s.lat) for s in sat_stations],
            s=95,
            marker="*",
            c="#10b981",
            edgecolors="#064e3b",
            linewidths=0.6,
            zorder=5,
        )

    offsets = [(16, 10), (16, -16), (14, -14), (16, 16), (-14, 16)]
    for i, row in enumerate(hs_rows[:5]):
        dx, dy = offsets[i % len(offsets)]
        ha = "left" if dx > 0 else "right"
        short_name = row["name"].split("&")[0].strip()[:22]
        ax_map.annotate(
            f"#{row['rank']} {short_name}",
            xy=(row["lon"], row["lat"]),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=7.5,
            fontweight="bold",
            color="#0f172a",
            ha=ha,
            bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "#94a3b8", "alpha": 0.9},
            arrowprops={"arrowstyle": "-", "color": "#475569", "lw": 0.7},
            zorder=6,
        )

    legend_items = [
        Line2D([0], [0], marker="o", color="w", label="383 stacje bazowe", markerfacecolor="#cbd5e1", ms=6),
        Line2D(
            [0],
            [0],
            marker="o",
            color="w",
            label="Hotspot: deficyt (brak rowerów)",
            markerfacecolor="#dc2626",
            markeredgecolor="#0f172a",
            ms=8,
        ),
        Line2D(
            [0],
            [0],
            marker="o",
            color="w",
            label="Hotspot: przepełnienie (brak doków)",
            markerfacecolor="#7c3aed",
            markeredgecolor="#0f172a",
            ms=8,
        ),
        Line2D(
            [0],
            [0],
            marker="*",
            color="w",
            label=f"+{len(sat_stations)} nowych stacji satelitarnych (NEW_*)",
            markerfacecolor="#10b981",
            markeredgecolor="#064e3b",
            ms=11,
        ),
    ]
    ax_map.legend(handles=legend_items, loc="lower right", fontsize=8, framealpha=0.95)
    ax_map.set_title("A. Lokalizacja TOP-15 hotspotów i 15 nowych stacji (S6)", fontsize=11, fontweight="bold")
    ax_map.set_xlabel("Długość geograficzna [°E]", fontsize=9)
    ax_map.set_ylabel("Szerokość geograficzna [°N]", fontsize=9)
    ax_map.set_aspect(1.0 / np.cos(np.radians(40.735)))
    ax_map.grid(True, linestyle="--", alpha=0.25)

    # Panel B
    rows = summary_df.to_dicts()
    labels = [r["label"] for r in rows]
    sl_vals = np.array([float(r["service_rate_pct_mean"]) for r in rows])
    sl_ci = np.array([float(r["service_rate_pct_ci95"]) for r in rows])
    fail_vals = np.array([float(r["fail_total_mean"]) for r in rows])
    km_vals = np.array([float(r["van_km_mean"]) for r in rows])

    palette = {
        "S1_base": "#f59e0b",
        "S6a_expand_0": "#84cc16",
        "S6b_new_0": "#22c55e",
        "S3_pred_4": "#0ea5e9",
        "S6c_hybrid_2": "#14b8a6",
        "S6d_hybrid_4": "#047857",
    }
    colors = [palette.get(r["variant_id"], "#64748b") for r in rows]
    y_pos = np.arange(len(rows))

    bars = ax_bar.barh(
        y_pos,
        sl_vals,
        xerr=sl_ci,
        color=colors,
        edgecolor="#0f172a",
        linewidth=0.7,
        height=0.62,
        capsize=3.5,
        error_kw={"ecolor": "#0f172a", "lw": 1.0},
        zorder=3,
    )
    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(labels, fontsize=9, fontweight="bold")
    ax_bar.invert_yaxis()

    xmin = max(75.0, float(np.floor(sl_vals.min() - 1.5)))
    xmax = min(100.0, float(np.ceil(sl_vals.max() + 3.2)))
    ax_bar.set_xlim(xmin, xmax)
    ax_bar.axvline(sl_vals[0], color="#f59e0b", linestyle=":", linewidth=1.2, alpha=0.85, zorder=2)

    for bar, sl, ci, ft, km in zip(bars, sl_vals, sl_ci, fail_vals, km_vals, strict=True):
        km_txt = f" | {km:.0f} km" if km > 0.5 else " | 0 km"
        ax_bar.text(
            sl + ci + 0.15,
            bar.get_y() + bar.get_height() / 2.0,
            f"{sl:.2f}%  ({ft:,.0f} odrz.{km_txt})",
            va="center",
            ha="left",
            fontsize=8.2,
            color="#0f172a",
            fontweight="bold",
        )

    ax_bar.set_xlabel("Poziom obsługi popytu — service_rate_pct [%] (± 95% CI, 30 replikacji CRN)", fontsize=9)
    ax_bar.set_title("B. CAPEX (stacje/doki) vs OPEX (vany C) vs Hybryda", fontsize=11, fontweight="bold")
    ax_bar.grid(True, axis="x", linestyle="--", alpha=0.3, zorder=0)
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)

    fig.suptitle(
        "Scenariusz S6: Rozbudowa infrastruktury Citi Bike (nowe stacje i doki w TOP-15 hotspotach)",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])

    png_path = out_dir / "fig_s6_new_stations.png"
    pdf_path = out_dir / "fig_s6_new_stations.pdf"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    plt.close(fig)
    return png_path, pdf_path
