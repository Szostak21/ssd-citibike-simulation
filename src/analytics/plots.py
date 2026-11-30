"""Publication-quality vector (PDF) and raster (PNG) figures for the final report."""

from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib.gridspec import GridSpec

matplotlib.use("Agg")

SCENARIO_COLORS = {
    "A": "#D97706",  # Amber (Bazowy)
    "B": "#DB2777",  # Magenta (Reaktywny)
    "C": "#0284C7",  # Cyan-Blue (Predykcyjny)
}

SCENARIO_LABELS = {
    "A": "Scenariusz A (Bazowy, N=0)",
    "B": "Scenariusz B (Reaktywny)",
    "C": "Scenariusz C (Predykcyjny)",
}

PRESET_COLORS = {
    "S1": "#D97706",  # Amber
    "S2": "#DB2777",  # Magenta
    "S3": "#0284C7",  # Blue
    "S4": "#3B82F6",  # Rain Blue
    "S5": "#8B5CF6",  # Weekend Violet
    "S6": "#10B981",  # Infrastructure Emerald
}


def _apply_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10.5,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "--",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": True,
        "legend.framealpha": 0.92,
        "figure.dpi": 150,
    })


def _save_fig(fig: plt.Figure, out_dir: Path, stem: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [out_dir / f"{stem}.pdf", out_dir / f"{stem}.png"]
    fig.savefig(paths[0], bbox_inches="tight")
    fig.savefig(paths[1], dpi=300, bbox_inches="tight")
    plt.close(fig)
    return paths


def _lookup_kpi(
    kpi_summary: pl.DataFrame,
    scenario: str,
    n_vans: int,
    kpi: str,
    *,
    weather: str = "dry",
    day_type: str = "weekday",
) -> tuple[float, float] | None:
    sub = kpi_summary.filter(
        (pl.col("scenario") == scenario)
        & (pl.col("n_vans") == n_vans)
        & (pl.col("weather") == weather)
        & (pl.col("day_type") == day_type)
        & (pl.col("kpi") == kpi)
    )
    if sub.is_empty():
        return None
    mean_v = float(sub["mean"][0])
    ci_v = float(sub["ci_half"][0])
    if np.isnan(mean_v):
        return None
    return mean_v, 0.0 if np.isnan(ci_v) else ci_v


def plot_hourly_unserved(
    hourly_summary: pl.DataFrame,
    out_dir: Path,
    ref_n_vans: int = 4,
) -> list[Path]:
    """Plot 24h profile of unserved rental demand (%) with 95% CI bands for A, B, C."""
    _apply_style()
    fig, ax = plt.subplots(figsize=(9.5, 4.8))

    labels = {
        "A": "Scenariusz A — Bazowy (N=0)",
        "B": f"Scenariusz B — Reaktywny (N={ref_n_vans})",
        "C": f"Scenariusz C — Predykcyjny (N={ref_n_vans})",
    }

    n_reps = int(hourly_summary["n"].max()) if hourly_summary.height > 0 else 30

    for scen in ("A", "B", "C"):
        sub = hourly_summary.filter(pl.col("scenario") == scen).sort("hour")
        if sub.height == 0:
            continue
        hr = sub["hour"].to_numpy()
        mean = sub["fail_rent_pct_mean"].to_numpy()
        lo = sub["fail_rent_pct_ci_low"].to_numpy()
        hi = sub["fail_rent_pct_ci_high"].to_numpy()
        color = SCENARIO_COLORS[scen]
        ax.plot(hr, mean, marker="o", markersize=3.5, linewidth=2.2, color=color, label=labels[scen])
        ax.fill_between(hr, lo, hi, color=color, alpha=0.16)

    ax.axvspan(7.5, 9.5, color="#94A3B8", alpha=0.12, label="Szczyt poranny (8:00–9:30)")
    ax.axvspan(16.5, 19.0, color="#64748B", alpha=0.12, label="Szczyt popołudniowy (17:00–19:00)")

    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 2)])
    ax.set_xlim(0, 23)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Godzina doby")
    ax.set_ylabel("Nieobsłużone wypożyczenia [%]")
    ax.set_title(f"Dobowy profil nieobsłużonych klientów (średnia z {n_reps} replikacji ± 95% CI)")
    ax.legend(loc="upper left", fontsize=9)

    return _save_fig(fig, out_dir, "fig_hourly_unserved")


def plot_fleet_pareto(
    kpi_summary: pl.DataFrame,
    out_dir: Path,
    weather: str = "dry",
    day_type: str = "weekday",
) -> list[Path]:
    """Plot fleet-size saturation / Pareto curve (H4 & H5): n_vans vs service_rate_pct."""
    _apply_style()
    fig, ax = plt.subplots(figsize=(9.0, 5.0))

    sub = kpi_summary.filter(
        (pl.col("weather") == weather)
        & (pl.col("day_type") == day_type)
        & (pl.col("kpi") == "service_rate_pct")
    )

    all_y: list[float] = []
    base = sub.filter(pl.col("scenario") == "A")
    if base.height > 0:
        b_mean = float(base["mean"][0])
        b_lo = float(base["ci_low"][0])
        b_hi = float(base["ci_high"][0])
        all_y.extend([b_lo, b_hi])
        ax.axhline(
            b_mean,
            color=SCENARIO_COLORS["A"],
            linestyle="--",
            linewidth=1.8,
            label=f"Scenariusz A — Bazowy (N=0): {b_mean:.2f}%",
        )
        ax.axhspan(b_lo, b_hi, color=SCENARIO_COLORS["A"], alpha=0.10)

    coords: dict[str, dict[int, float]] = {}
    for scen in ("B", "C"):
        sc = sub.filter(pl.col("scenario") == scen).sort("n_vans")
        if sc.height == 0:
            continue
        x = sc["n_vans"].to_numpy()
        y = sc["mean"].to_numpy()
        y_err = sc["ci_half"].to_numpy()
        all_y.extend((y - y_err).tolist())
        all_y.extend((y + y_err).tolist())
        coords[scen] = dict(zip(x.tolist(), y.tolist(), strict=True))
        color = SCENARIO_COLORS[scen]
        ax.errorbar(
            x,
            y,
            yerr=y_err,
            marker="s" if scen == "B" else "o",
            markersize=6,
            linewidth=2.3,
            capsize=4,
            color=color,
            label=SCENARIO_LABELS[scen],
        )

    y_span = (max(all_y) - min(all_y)) if len(all_y) >= 2 else 2.0
    if all_y:
        ax.set_ylim(min(all_y) - 0.14 * y_span, max(all_y) + 0.24 * y_span)

    # Dynamic H5 annotation (C at N=4 vs B at N=6) without hardcoded comparison symbol
    if "C" in coords and "B" in coords and 4 in coords["C"] and 6 in coords["B"]:
        c4, b6 = coords["C"][4], coords["B"][6]
        diff_pp = c4 - b6
        cmp_sym = ">" if c4 > b6 else ("≈" if abs(diff_pp) < 0.05 else "<")
        ax.annotate(
            f"H5: C(4)={c4:.2f}% {cmp_sym} B(6)={b6:.2f}% ({diff_pp:+.2f} pp)",
            xy=(4, c4),
            xytext=(2.1, c4 + 0.16 * y_span),
            arrowprops={"arrowstyle": "->", "color": SCENARIO_COLORS["C"], "lw": 1.3},
            fontsize=8.8,
            fontweight="bold",
            color=SCENARIO_COLORS["C"],
            bbox={"boxstyle": "round,pad=0.3", "fc": "white", "ec": SCENARIO_COLORS["C"], "alpha": 0.9},
        )

    # Highlight higher-scale crossover C(6) > B(8) if present
    if "C" in coords and "B" in coords and 6 in coords["C"] and 8 in coords["B"]:
        c6, b8 = coords["C"][6], coords["B"][8]
        if c6 > b8:
            ax.annotate(
                f"C(6)={c6:.2f}% > B(8)={b8:.2f}%",
                xy=(6, c6),
                xytext=(5.45, c6 + 0.12 * y_span),
                arrowprops={"arrowstyle": "->", "color": "#0369A1", "lw": 1.1},
                fontsize=8.2,
                color="#0369A1",
                bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "#CBD5E1", "alpha": 0.9},
            )

    ax.set_xticks([1, 2, 4, 6, 8])
    ax.set_xlabel("Liczba furgonetek relokacyjnych N")
    ax.set_ylabel("Obsłużony popyt [%]")
    ax.set_title("Krzywa nasycenia floty: jakość obsługi vs liczba furgonetek (95% CI)")
    ax.legend(loc="lower right", fontsize=9)

    return _save_fig(fig, out_dir, "fig_fleet_pareto")


def plot_cost_efficiency(
    kpi_summary: pl.DataFrame,
    out_dir: Path,
    weather: str = "dry",
    day_type: str = "weekday",
) -> list[Path]:
    """Plot cost-efficiency bar chart (H3): saved clients per van km across fleet sizes."""
    _apply_style()
    fig, ax = plt.subplots(figsize=(8.8, 4.7))

    sub = kpi_summary.filter(
        (pl.col("weather") == weather)
        & (pl.col("day_type") == day_type)
        & (pl.col("kpi") == "saved_total_per_km")
        & (pl.col("scenario").is_in(["B", "C"]))
    )

    fleets = sorted(sub["n_vans"].unique().to_list())
    x = np.arange(len(fleets))
    width = 0.36
    max_top = 0.0

    for idx, scen in enumerate(("B", "C")):
        sc = sub.filter(pl.col("scenario") == scen).sort("n_vans")
        means = sc["mean"].to_numpy()
        errs = np.nan_to_num(sc["ci_half"].to_numpy(), nan=0.0)
        offset = (-width / 2) if idx == 0 else (width / 2)
        bars = ax.bar(
            x + offset,
            means,
            width,
            yerr=errs,
            capsize=4,
            color=SCENARIO_COLORS[scen],
            alpha=0.88,
            label=SCENARIO_LABELS[scen],
        )
        for bar, val, err in zip(bars, means, errs, strict=True):
            top = float(val + err)
            max_top = max(max_top, top)
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                top + 0.35,
                f"{val:.1f}",
                ha="center",
                va="bottom",
                fontsize=8.5,
                fontweight="bold",
            )

    ax.set_xticks(x)
    ax.set_xticklabels([f"N={n}" for n in fleets])
    ax.set_ylim(0, max(1.0, max_top * 1.18))
    ax.set_xlabel("Wielkość floty furgonetek")
    ax.set_ylabel("Uratowani klienci / 1 km vana [os./km]")
    ax.set_title("Efektywność kosztowa relokacji (H3): uniknięte straty popytu na 1 km (95% CI)")
    ax.legend(loc="upper right", fontsize=9)

    return _save_fig(fig, out_dir, "fig_cost_efficiency")


def plot_kpi_summary(
    kpi_summary: pl.DataFrame,
    out_dir: Path,
    ref_n_vans: int = 4,
    weather: str = "dry",
    day_type: str = "weekday",
) -> list[Path]:
    """Plot 2x2 summary of core KPIs for A (N=0), B (N=ref), C (N=ref) with 95% CI."""
    _apply_style()
    fig, axes = plt.subplots(2, 2, figsize=(10.4, 7.0))

    panels = [
        ("fail_rent", "Utracone wypożyczenia [os./dzień]"),
        ("fail_return", "Nieudane zwroty [os./dzień]"),
        ("unavailability_min", "Niedostępność stacji [stacjo-min]"),
        ("van_km", "Dystans furgonetek [km/dzień]"),
    ]

    sub = kpi_summary.filter(
        (pl.col("weather") == weather)
        & (pl.col("day_type") == day_type)
        & (
            ((pl.col("scenario") == "A") & (pl.col("n_vans") == 0))
            | ((pl.col("scenario").is_in(["B", "C"])) & (pl.col("n_vans") == ref_n_vans))
        )
    )

    scen_order = ["A", "B", "C"]
    x_labels = ["A (Bazowy)", f"B (Reaktywny, N={ref_n_vans})", f"C (Predykcyjny, N={ref_n_vans})"]
    colors = [SCENARIO_COLORS[s] for s in scen_order]

    for ax, (kpi, title) in zip(axes.flat, panels, strict=True):
        means, errs = [], []
        for s in scen_order:
            row = sub.filter((pl.col("scenario") == s) & (pl.col("kpi") == kpi))
            means.append(float(row["mean"][0]) if row.height else 0.0)
            errs.append(float(row["ci_half"][0]) if row.height else 0.0)
        bars = ax.bar(range(3), means, yerr=errs, capsize=4, color=colors, alpha=0.88, width=0.55)
        max_top = max((m + e for m, e in zip(means, errs, strict=True)), default=1.0)
        ax.set_ylim(0, max(1.0, max_top * 1.18))
        for bar, val, err in zip(bars, means, errs, strict=True):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + err + max_top * 0.025,
                f"{val:,.0f}",
                ha="center",
                va="bottom",
                fontsize=8.8,
                fontweight="bold",
            )
        ax.set_xticks(range(3))
        ax.set_xticklabels(x_labels, fontsize=8.5)
        ax.set_title(title, fontsize=10.5)

    fig.suptitle(
        f"Porównanie kluczowych KPI dla floty referencyjnej N={ref_n_vans} (średnia ± 95% CI)",
        fontsize=12.5,
        fontweight="bold",
        y=1.01,
    )
    fig.tight_layout()
    return _save_fig(fig, out_dir, "fig_kpi_summary")


def plot_weather_and_weekend(
    kpi_summary: pl.DataFrame,
    hourly_by_regime: dict[tuple[str, str], pl.DataFrame] | None,
    out_dir: Path,
    ref_n_vans: int = 4,
) -> list[Path]:
    """Two-panel comparison of weekday dry (S1/S3) vs heavy rain (S4) vs weekend (S5).

    Panel A (left, stacked): service_rate_pct [%] and fail_total [ops/day] with 95% CI.
    Panel B (right): 24h hourly profile of unserved rentals (%) showing weekend shift & rain flattening.
    """
    _apply_style()
    fig = plt.figure(figsize=(14.8, 6.4))
    gs = GridSpec(
        2,
        2,
        figure=fig,
        width_ratios=[1.12, 1.08],
        height_ratios=[1.0, 1.0],
        wspace=0.28,
        hspace=0.24,
        top=0.84,
    )
    ax_sl = fig.add_subplot(gs[0, 0])
    ax_fail = fig.add_subplot(gs[1, 0], sharex=ax_sl)
    ax_hr = fig.add_subplot(gs[:, 1])

    candidates = [
        ("A", 0, "dry", "weekday", "S1: Rob.\nA (N=0)", "#D97706"),
        ("C", ref_n_vans, "dry", "weekday", f"S3: Rob.\nC (N={ref_n_vans})", "#0284C7"),
        ("A", 0, "rain", "weekday", "S4: Deszcz\nA (N=0)", "#93C5FD"),
        ("C", 2, "rain", "weekday", "S4: Deszcz\nC (N=2)", "#2563EB"),
        ("A", 0, "dry", "weekend", "S5: Wknd\nA (N=0)", "#C4B5FD"),
        ("C", ref_n_vans, "dry", "weekend", f"S5: Wknd\nC (N={ref_n_vans})", "#7C3AED"),
    ]

    labels: list[str] = []
    colors: list[str] = []
    sl_means: list[float] = []
    sl_errs: list[float] = []
    fail_means: list[float] = []
    fail_errs: list[float] = []

    for scen, n_v, wx, dt, lbl, col in candidates:
        sl = _lookup_kpi(kpi_summary, scen, n_v, "service_rate_pct", weather=wx, day_type=dt)
        ft = _lookup_kpi(kpi_summary, scen, n_v, "fail_total", weather=wx, day_type=dt)
        if sl is None:
            continue
        if ft is None:
            fr = _lookup_kpi(kpi_summary, scen, n_v, "fail_rent", weather=wx, day_type=dt) or (0.0, 0.0)
            fret = _lookup_kpi(kpi_summary, scen, n_v, "fail_return", weather=wx, day_type=dt) or (0.0, 0.0)
            ft = (fr[0] + fret[0], float(np.hypot(fr[1], fret[1])))
        labels.append(lbl)
        colors.append(col)
        sl_means.append(sl[0])
        sl_errs.append(sl[1])
        fail_means.append(ft[0])
        fail_errs.append(ft[1])

    x = np.arange(len(labels))
    if len(labels) > 0:
        bars_sl = ax_sl.bar(x, sl_means, yerr=sl_errs, capsize=3.5, color=colors, alpha=0.90, width=0.62)
        sl_min = min(m - e for m, e in zip(sl_means, sl_errs, strict=True))
        sl_max = max(m + e for m, e in zip(sl_means, sl_errs, strict=True))
        y_lo = max(0.0, np.floor(sl_min - 2.0))
        y_hi = min(100.5, sl_max + 2.4)
        ax_sl.set_ylim(y_lo, y_hi)
        for bar, val, err in zip(bars_sl, sl_means, sl_errs, strict=True):
            ax_sl.text(
                bar.get_x() + bar.get_width() / 2,
                val + err + (y_hi - y_lo) * 0.03,
                f"{val:.2f}%",
                ha="center",
                va="bottom",
                fontsize=8.3,
                fontweight="bold",
            )
        ax_sl.set_ylabel("Poziom obsługi [%]")
        ax_sl.set_title("Panel A: Poziom obsługi i łączne odrzucenia (95% CI)", fontsize=10.8, pad=8)
        plt.setp(ax_sl.get_xticklabels(), visible=False)

        bars_fail = ax_fail.bar(x, fail_means, yerr=fail_errs, capsize=3.5, color=colors, alpha=0.90, width=0.62)
        fail_max = max((m + e for m, e in zip(fail_means, fail_errs, strict=True)), default=1.0)
        ax_fail.set_ylim(0, max(1.0, fail_max * 1.22))
        for bar, val, err in zip(bars_fail, fail_means, fail_errs, strict=True):
            ax_fail.text(
                bar.get_x() + bar.get_width() / 2,
                val + err + fail_max * 0.03,
                f"{val:,.0f}",
                ha="center",
                va="bottom",
                fontsize=8.3,
                fontweight="bold",
            )
        ax_fail.set_ylabel("Łączne odrzucenia [os./d]")
        ax_fail.set_xticks(x)
        ax_fail.set_xticklabels(labels, fontsize=8.3)

    # Panel B: 24h hourly unserved rental profiles across regimes
    regimes = hourly_by_regime or {}
    curve_specs = [
        (("dry", "weekday"), "A", "S1: Roboczy sucho — A (N=0)", "#D97706", "--", 1.8),
        (("dry", "weekday"), "C", f"S3: Roboczy sucho — C (N={ref_n_vans})", "#0284C7", "-", 2.3),
        (("rain", "weekday"), "C", "S4: Ulewny deszcz — C (N=2)", "#2563EB", "-", 2.2),
        (("dry", "weekend"), "A", "S5: Weekend — A (N=0)", "#A78BFA", "--", 1.8),
        (("dry", "weekend"), "C", f"S5: Weekend — C (N={ref_n_vans})", "#7C3AED", "-", 2.3),
    ]
    plotted = 0
    max_hr_y = 0.0
    for key, scen, lbl, col, ls, lw in curve_specs:
        df_h = regimes.get(key)
        if df_h is None or df_h.height == 0:
            continue
        sub_h = df_h.filter(pl.col("scenario") == scen).sort("hour")
        if sub_h.height == 0:
            continue
        hr = sub_h["hour"].to_numpy()
        mean = sub_h["fail_rent_pct_mean"].to_numpy()
        lo = sub_h["fail_rent_pct_ci_low"].to_numpy()
        hi = sub_h["fail_rent_pct_ci_high"].to_numpy()
        max_hr_y = max(max_hr_y, float(np.nanmax(hi)))
        ax_hr.plot(hr, mean, linestyle=ls, linewidth=lw, marker="o", markersize=3.0, color=col, label=lbl)
        ax_hr.fill_between(hr, lo, hi, color=col, alpha=0.12)
        plotted += 1

    ax_hr.axvspan(7.5, 9.5, color="#94A3B8", alpha=0.13, label="Szczyt poranny (8:00–9:30)")
    ax_hr.axvspan(16.5, 19.0, color="#64748B", alpha=0.13, label="Szczyt popołudniowy (17:00–19:00)")
    ax_hr.set_xticks(range(0, 24, 2))
    ax_hr.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 2)], fontsize=8.5)
    ax_hr.set_xlim(0, 23)
    ax_hr.set_ylim(0, max(25.0, max_hr_y * 1.28))
    ax_hr.set_xlabel("Godzina doby")
    ax_hr.set_ylabel("Nieobsłużone wypożyczenia [%]")
    ax_hr.set_title(
        "Panel B: Dobowy profil odrzuceń (95% CI)\n(brak szczytu porannego w weekend i spłaszczenie w deszczu)",
        fontsize=10.4,
        pad=8,
    )
    if plotted > 0:
        ax_hr.legend(loc="upper left", ncol=2, fontsize=7.8, columnspacing=0.9, handlelength=1.8)
    else:
        ax_hr.text(
            0.5,
            0.5,
            "Brak danych godzinowych dla reżimów pogodowych/weekendowych",
            transform=ax_hr.transAxes,
            ha="center",
            va="center",
            fontsize=9.5,
            color="#64748B",
        )

    fig.suptitle(
        "Wpływ warunków zewnętrznych: dzień roboczy (S1/S3) vs ulewny deszcz (S4) vs weekend (S5)",
        fontsize=13,
        fontweight="bold",
        y=0.97,
    )
    return _save_fig(fig, out_dir, "fig_weather_and_weekend")


def _extract_s6_row(s6_summary: pl.DataFrame | None) -> dict[str, float | str] | None:
    if s6_summary is None or s6_summary.is_empty():
        return None
    cols = set(s6_summary.columns)
    required = {"service_rate_pct_mean", "fail_total_mean"}
    if not (required <= cols):
        return None

    chosen = s6_summary
    if {"scenario", "n_vans", "infra"} <= cols:
        c2_new = s6_summary.filter(
            (pl.col("scenario") == "C") & (pl.col("n_vans") == 2) & (pl.col("infra") == "new_stations")
        )
        if not c2_new.is_empty():
            chosen = c2_new
        else:
            any_new = s6_summary.filter(pl.col("infra") == "new_stations")
            if not any_new.is_empty():
                chosen = any_new

    row = chosen.row(0, named=True)
    scen = str(row.get("scenario", "C"))
    n_vans = int(row.get("n_vans", 2))
    return {
        "id": "S6",
        "label": f"S6: Nowe Stacje\n({scen}, N={n_vans}, +15 st.)",
        "sl_mean": float(row["service_rate_pct_mean"]),
        "sl_ci": float(row.get("service_rate_pct_ci95", 0.0) or 0.0),
        "fail_mean": float(row["fail_total_mean"]),
        "fail_ci": float(row.get("fail_total_ci95", 0.0) or 0.0),
        "van_km": float(row.get("van_km_mean", 0.0) or 0.0),
        "color": PRESET_COLORS["S6"],
    }


def plot_scenarios_overview_s1_s6(
    kpi_summary: pl.DataFrame,
    out_dir: Path,
    s6_summary: pl.DataFrame | None = None,
) -> list[Path]:
    """Presentation-ready overview comparing all frozen-contract scenarios S1–S6 side by side."""
    _apply_style()
    fig, (ax_sl, ax_fail) = plt.subplots(1, 2, figsize=(13.6, 5.2))

    specs = [
        ("S1", "A", 0, "dry", "weekday", "S1: Bazowy\n(A, N=0)"),
        ("S2", "B", 4, "dry", "weekday", "S2: Reaktywny\n(B, N=4)"),
        ("S3", "C", 4, "dry", "weekday", "S3: Predykcyjny\n(C, N=4)"),
        ("S4", "C", 2, "rain", "weekday", "S4: Deszcz\n(C, N=2)"),
        ("S5", "C", 4, "dry", "weekend", "S5: Weekend\n(C, N=4)"),
    ]

    entries: list[dict[str, float | str]] = []
    for sid, scen, n_v, wx, dt, lbl in specs:
        sl = _lookup_kpi(kpi_summary, scen, n_v, "service_rate_pct", weather=wx, day_type=dt)
        if sl is None:
            continue
        ft = _lookup_kpi(kpi_summary, scen, n_v, "fail_total", weather=wx, day_type=dt)
        if ft is None:
            fr = _lookup_kpi(kpi_summary, scen, n_v, "fail_rent", weather=wx, day_type=dt) or (0.0, 0.0)
            fret = _lookup_kpi(kpi_summary, scen, n_v, "fail_return", weather=wx, day_type=dt) or (0.0, 0.0)
            ft = (fr[0] + fret[0], float(np.hypot(fr[1], fret[1])))
        km = _lookup_kpi(kpi_summary, scen, n_v, "van_km", weather=wx, day_type=dt) or (0.0, 0.0)
        entries.append({
            "id": sid,
            "label": lbl,
            "sl_mean": sl[0],
            "sl_ci": sl[1],
            "fail_mean": ft[0],
            "fail_ci": ft[1],
            "van_km": km[0],
            "color": PRESET_COLORS[sid],
        })

    s6_entry = _extract_s6_row(s6_summary)
    if s6_entry is not None:
        entries.append(s6_entry)

    x = np.arange(len(entries))
    labels = [str(e["label"]) for e in entries]
    colors = [str(e["color"]) for e in entries]
    sl_means = [float(e["sl_mean"]) for e in entries]
    sl_cis = [float(e["sl_ci"]) for e in entries]
    fail_means = [float(e["fail_mean"]) for e in entries]
    fail_cis = [float(e["fail_ci"]) for e in entries]
    van_kms = [float(e["van_km"]) for e in entries]

    if entries:
        # Left panel: Service rate (%)
        bars_sl = ax_sl.bar(x, sl_means, yerr=sl_cis, capsize=4, color=colors, alpha=0.90, width=0.58)
        s1_sl = sl_means[0]
        ax_sl.axhline(s1_sl, color=PRESET_COLORS["S1"], linestyle="--", linewidth=1.3, alpha=0.75)
        sl_min = min(m - c for m, c in zip(sl_means, sl_cis, strict=True))
        sl_max = max(m + c for m, c in zip(sl_means, sl_cis, strict=True))
        y_lo = max(0.0, np.floor(sl_min - 2.0))
        y_hi = min(100.5, sl_max + 2.5)
        ax_sl.set_ylim(y_lo, y_hi)
        for bar, val, err in zip(bars_sl, sl_means, sl_cis, strict=True):
            ax_sl.text(
                bar.get_x() + bar.get_width() / 2,
                val + err + (y_hi - y_lo) * 0.025,
                f"{val:.2f}%",
                ha="center",
                va="bottom",
                fontsize=8.8,
                fontweight="bold",
            )
        ax_sl.set_xticks(x)
        ax_sl.set_xticklabels(labels, fontsize=8.4)
        ax_sl.set_ylabel("Poziom obsługi popytu [%]")
        ax_sl.set_title("Poziom obsługi popytu (średnia ± 95% CI)")

        # Right panel: Total unserved operations + daily van_km badge
        bars_f = ax_fail.bar(x, fail_means, yerr=fail_cis, capsize=4, color=colors, alpha=0.90, width=0.58)
        f_max = max((m + c for m, c in zip(fail_means, fail_cis, strict=True)), default=1.0)
        ax_fail.set_ylim(0, max(1.0, f_max * 1.24))
        for bar, val, err, km in zip(bars_f, fail_means, fail_cis, van_kms, strict=True):
            ax_fail.text(
                bar.get_x() + bar.get_width() / 2,
                val + err + f_max * 0.025,
                f"{val:,.0f}\n({km:.0f} km)",
                ha="center",
                va="bottom",
                fontsize=8.2,
                fontweight="bold",
            )
        ax_fail.set_xticks(x)
        ax_fail.set_xticklabels(labels, fontsize=8.4)
        ax_fail.set_ylabel("Nieobsłużone operacje [os./dzień]")
        ax_fail.set_title("Łączne straty (wypożyczenia + zwroty) i przebieg floty")

    scen_range = "S1–S6" if s6_entry is not None else "S1–S5"
    fig.suptitle(
        f"Zbiorcze porównanie scenariuszy symulacyjnych {scen_range} (30 replikacji CRN, 95% CI)",
        fontsize=12.8,
        fontweight="bold",
        y=1.01,
    )
    fig.tight_layout()
    return _save_fig(fig, out_dir, "fig_scenarios_overview_s1_s6")


def generate_all_figures(
    kpi_summary: pl.DataFrame,
    hourly_summary: pl.DataFrame,
    out_dir: Path,
    ref_n_vans: int = 4,
    weather: str = "dry",
    day_type: str = "weekday",
    hourly_by_regime: dict[tuple[str, str], pl.DataFrame] | None = None,
    s6_summary: pl.DataFrame | None = None,
) -> list[Path]:
    """Generate all 6 publication report figures (PDF + PNG = 12 files) and return created paths."""
    regimes = dict(hourly_by_regime) if hourly_by_regime is not None else {}
    if (weather, day_type) not in regimes and hourly_summary.height > 0:
        regimes[(weather, day_type)] = hourly_summary

    paths: list[Path] = []
    paths.extend(plot_hourly_unserved(hourly_summary, out_dir, ref_n_vans=ref_n_vans))
    paths.extend(plot_fleet_pareto(kpi_summary, out_dir, weather=weather, day_type=day_type))
    paths.extend(plot_cost_efficiency(kpi_summary, out_dir, weather=weather, day_type=day_type))
    paths.extend(plot_kpi_summary(kpi_summary, out_dir, ref_n_vans=ref_n_vans, weather=weather, day_type=day_type))
    paths.extend(plot_weather_and_weekend(kpi_summary, regimes, out_dir, ref_n_vans=ref_n_vans))
    paths.extend(plot_scenarios_overview_s1_s6(kpi_summary, out_dir, s6_summary=s6_summary))
    return paths
