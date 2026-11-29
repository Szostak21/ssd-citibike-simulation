from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import polars as pl
import pytest

from analytics.plots import generate_all_figures
from analytics.stats import (
    SENSITIVITY_GROUP_COLS,
    ci95,
    enrich_runs,
    evaluate_hypotheses,
    filter_default_params,
    paired_test,
    summarize_hourly,
    summarize_kpis,
)
from common.config import MOCK
from common.contracts import validate_metrics


def _make_run_row(
    run_id: str,
    scenario: str,
    seed: int,
    n_vans: int,
    *,
    van_capacity: int = 25,
    thr_low: float = 0.1,
    thr_high: float = 0.9,
    horizon_min: int | None = None,
    weather: str = "dry",
    day_type: str = "weekday",
    demand_total: int = 100_000,
    fail_rent: int = 10_000,
    fail_return: int = 5_000,
    empty_min: float = 30_000.0,
    full_min: float = 20_000.0,
    van_km: float = 0.0,
    bikes_moved: int = 0,
) -> dict:
    eff_h = (60 if scenario == "C" else 0) if horizon_min is None else horizon_min
    rentals_ok = max(0, demand_total - fail_rent)
    return {
        "run_id": run_id,
        "scenario": scenario,
        "seed": seed,
        "n_vans": n_vans,
        "van_capacity": van_capacity,
        "thr_low": thr_low,
        "thr_high": thr_high,
        "horizon_min": eff_h,
        "weather": weather,
        "day_type": day_type,
        "demand_total": demand_total,
        "rentals_ok": rentals_ok,
        "fail_rent": fail_rent,
        "fail_return": fail_return,
        "walk_redirect": int(fail_rent * 0.35),
        "empty_station_min": empty_min,
        "full_station_min": full_min,
        "van_km": van_km,
        "bikes_moved": bikes_moved,
    }


def _build_synthetic_dataset(seeds: range = range(1, 7)) -> tuple[pl.DataFrame, pl.DataFrame]:
    rows: list[dict] = []
    hourly_rows: list[dict] = []

    def _add(row: dict) -> None:
        rows.append(row)
        rid = row["run_id"]
        dem_h = max(1, row["demand_total"] // 24)
        fr_h = row["fail_rent"] // 24
        fret_h = row["fail_return"] // 24
        for h in range(24):
            hourly_rows.append({
                "run_id": rid,
                "hour": h,
                "demand": dem_h,
                "rentals_ok": max(0, dem_h - fr_h),
                "fail_rent": fr_h,
                "fail_return": fret_h,
                "empty_station_min": row["empty_station_min"] / 24.0,
                "full_station_min": row["full_station_min"] / 24.0,
            })

    for s in seeds:
        jitter = (s - 3) * 15
        # Weekday dry core scaling
        _add(_make_run_row(f"A_n0_s{s}", "A", s, 0, demand_total=108_000 + jitter, fail_rent=18_500 + jitter, fail_return=10_500, empty_min=52_000.0, full_min=40_000.0))
        for n_v, fr_b, fr_c, km_b, km_c in [
            (1, 17_400, 17_000, 125.0, 112.0),
            (2, 16_400, 15_800, 255.0, 232.0),
            (4, 14_700, 13_500, 520.0, 485.0),
            (6, 13_300, 11_700, 800.0, 750.0),
            (8, 12_200, 10_400, 1090.0, 1030.0),
        ]:
            _add(_make_run_row(
                f"B_n{n_v}_s{s}", "B", s, n_v,
                demand_total=108_000 + jitter, fail_rent=fr_b + jitter, fail_return=int(fr_b * 0.55),
                empty_min=45_000.0 - n_v * 2_000.0, full_min=36_000.0 - n_v * 1_500.0,
                van_km=km_b, bikes_moved=n_v * 800,
            ))
            _add(_make_run_row(
                f"C_n{n_v}_s{s}", "C", s, n_v,
                demand_total=108_000 + jitter, fail_rent=fr_c + jitter, fail_return=int(fr_c * 0.55),
                empty_min=43_000.0 - n_v * 2_200.0, full_min=34_000.0 - n_v * 1_600.0,
                van_km=km_c, bikes_moved=n_v * 850,
            ))

        # Weekday rain (S4)
        _add(_make_run_row(
            f"A_n0_s{s}_wx-rain", "A", s, 0, weather="rain",
            demand_total=59_400 + jitter, fail_rent=7_000 + jitter, fail_return=2_700,
            empty_min=31_000.0, full_min=19_000.0,
        ))
        _add(_make_run_row(
            f"B_n2_s{s}_wx-rain", "B", s, 2, weather="rain",
            demand_total=59_400 + jitter, fail_rent=5_200 + jitter, fail_return=1_800,
            empty_min=23_000.0, full_min=15_000.0, van_km=260.0, bikes_moved=1_500,
        ))
        _add(_make_run_row(
            f"C_n2_s{s}_wx-rain", "C", s, 2, weather="rain",
            demand_total=59_400 + jitter, fail_rent=4_600 + jitter, fail_return=1_700,
            empty_min=22_000.0, full_min=14_000.0, van_km=240.0, bikes_moved=1_650,
        ))

        # Weekend dry (S5)
        _add(_make_run_row(
            f"A_n0_s{s}_dt-weekend", "A", s, 0, day_type="weekend",
            demand_total=75_000 + jitter, fail_rent=9_500 + jitter, fail_return=4_200,
            empty_min=33_000.0, full_min=24_000.0,
        ))
        _add(_make_run_row(
            f"C_n4_s{s}_dt-weekend", "C", s, 4, day_type="weekend",
            demand_total=75_000 + jitter, fail_rent=5_400 + jitter, fail_return=2_500,
            empty_min=21_000.0, full_min=15_000.0, van_km=430.0, bikes_moved=2_800,
        ))

    runs_df = pl.DataFrame(rows)
    hourly_df = pl.DataFrame(hourly_rows)
    validate_metrics(runs_df, hourly_df)
    return runs_df, hourly_df


def test_ci95_and_paired_test():
    res = ci95([10.0, 12.0, 14.0, 12.0, 12.0])
    assert res["n"] == 5
    assert res["mean"] == 12.0
    assert res["ci_low"] < res["mean"] < res["ci_high"]

    x = [100.0, 102.0, 98.0, 105.0, 95.0, 101.0]
    y = [120.0, 121.0, 119.0, 125.0, 115.0, 122.0]
    pt = paired_test(x, y, alternative="less")
    assert pt["p_ttest"] < 0.001
    assert pt["p_wilcoxon"] < 0.05
    assert pt["p_primary"] < 0.05
    assert pt["mean_diff"] < 0

    zero_pt = paired_test([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert zero_pt["p_primary"] == 1.0


def test_analytics_and_plots_on_mock_metrics(tmp_path: Path):
    runs = pl.read_csv(MOCK / "mock_metrics_runs.csv")
    hourly = pl.read_csv(MOCK / "mock_metrics_hourly.csv")
    validate_metrics(runs, hourly)

    enriched = enrich_runs(runs)
    assert "service_rate_pct" in enriched.columns
    assert "saved_total_per_km" in enriched.columns
    assert "unavailability_min" in enriched.columns
    assert "fail_total" in enriched.columns

    kpi_summary = summarize_kpis(enriched)
    assert kpi_summary.height > 0
    assert {"mean", "ci_low", "ci_high", "ci_half"} <= set(kpi_summary.columns)

    hyp = evaluate_hypotheses(enriched, ref_n_vans=4)
    assert hyp["Hipoteza"].to_list() == ["H1", "H2", "H2b", "H3", "H4", "H5", "H6"]
    assert all(s == "Potwierdzona" for s in hyp["Status"].to_list())

    hourly_summary = summarize_hourly(hourly, runs, ref_n_vans=4)
    assert hourly_summary.height == 3 * 24

    paths = generate_all_figures(kpi_summary, hourly_summary, tmp_path / "figures", ref_n_vans=4)
    assert len(paths) == 12
    assert all(p.exists() and p.stat().st_size > 0 for p in paths)


def test_filter_default_params_excludes_sensitivity_variants():
    runs, hourly = _build_synthetic_dataset(seeds=range(1, 6))
    # Inject extreme outlier sensitivity variants for C(N=4) and B(N=4)
    sens_rows = []
    sens_hourly = []
    for s in range(1, 6):
        variants = [
            (f"C_n4_s{s}_H30", "C", 4, 25, 0.1, 0.9, 30),
            (f"C_n4_s{s}_H120", "C", 4, 25, 0.1, 0.9, 120),
            (f"C_n4_s{s}_K15", "C", 4, 15, 0.1, 0.9, 60),
            (f"C_n4_s{s}_K35", "C", 4, 35, 0.1, 0.9, 60),
            (f"C_n4_s{s}_thr20-80", "C", 4, 25, 0.2, 0.8, 60),
            (f"B_n4_s{s}_K15", "B", 4, 15, 0.1, 0.9, 0),
        ]
        for rid, scen, n_v, cap, t_lo, t_hi, h_min in variants:
            sens_rows.append(_make_run_row(
                rid, scen, s, n_v,
                van_capacity=cap, thr_low=t_lo, thr_high=t_hi, horizon_min=h_min,
                demand_total=108_000, fail_rent=95_000, fail_return=10_000,
                empty_min=99_000.0, full_min=99_000.0, van_km=500.0, bikes_moved=100,
            ))
            for h in range(24):
                sens_hourly.append({
                    "run_id": rid, "hour": h, "demand": 4500, "rentals_ok": 100,
                    "fail_rent": 4400, "fail_return": 100,
                    "empty_station_min": 1000.0, "full_station_min": 1000.0,
                })

    mixed_runs = pl.concat([runs, pl.DataFrame(sens_rows)])
    mixed_hourly = pl.concat([hourly, pl.DataFrame(sens_hourly)])

    filtered = filter_default_params(mixed_runs)
    assert filtered.height == runs.height

    enriched = enrich_runs(mixed_runs)
    base_kpi = summarize_kpis(enriched)
    c4_row = base_kpi.filter(
        (pl.col("scenario") == "C")
        & (pl.col("n_vans") == 4)
        & (pl.col("weather") == "dry")
        & (pl.col("day_type") == "weekday")
        & (pl.col("kpi") == "fail_rent")
    )
    assert c4_row.height == 1
    assert c4_row["n"][0] == 5
    # Must reflect clean ~13_500 mean, NOT polluted by 95_000 outliers
    assert c4_row["mean"][0] < 14_000.0

    # Sensitivity table keeps every variant cleanly separated
    sens_kpi = summarize_kpis(enriched, group_cols=SENSITIVITY_GROUP_COLS)
    h30_row = sens_kpi.filter(
        (pl.col("scenario") == "C")
        & (pl.col("n_vans") == 4)
        & (pl.col("horizon_min") == 30)
        & (pl.col("kpi") == "fail_rent")
    )
    assert h30_row.height == 1
    assert h30_row["n"][0] == 5
    assert h30_row["mean"][0] == pytest.approx(95_000.0)

    # Hourly aggregation must also ignore sensitivity variants (n == 5 per hour)
    hr_summary = summarize_hourly(mixed_hourly, mixed_runs, ref_n_vans=4)
    assert hr_summary.filter(pl.col("scenario") == "C")["n"].to_list() == [5] * 24

    # Hypothesis evaluation must not produce Cartesian joins and must still confirm H2
    hyp = evaluate_hypotheses(enriched, ref_n_vans=4)
    h2_row = hyp.filter(pl.col("Hipoteza") == "H2")
    assert h2_row["Status"][0] == "Potwierdzona"


def test_h6_weather_rain_vs_dry():
    runs, _ = _build_synthetic_dataset(seeds=range(1, 7))
    enriched = enrich_runs(runs)
    hyp = evaluate_hypotheses(enriched, ref_n_vans=4)
    h6 = hyp.filter(pl.col("Hipoteza") == "H6")
    assert h6.height == 1
    assert "rain vs dry" in h6["Metryka"][0]
    assert h6["Status"][0] == "Potwierdzona"
    assert h6["p_value"][0] < 0.05
    assert "-45.0%" in h6["Wynik A"][0]


def test_weekend_aggregation_and_new_figures(tmp_path: Path):
    runs, hourly = _build_synthetic_dataset(seeds=range(1, 6))
    enriched = enrich_runs(runs)
    kpi_summary = summarize_kpis(enriched)

    wknd_rows = kpi_summary.filter(
        (pl.col("day_type") == "weekend") & (pl.col("kpi") == "service_rate_pct")
    )
    assert wknd_rows.height == 2  # A(0) and C(4)
    assert set(wknd_rows["scenario"].to_list()) == {"A", "C"}
    assert wknd_rows["n"].to_list() == [5, 5]

    hourly_by_regime = {
        ("dry", "weekday"): summarize_hourly(hourly, runs, ref_n_vans=4, weather="dry", day_type="weekday"),
        ("rain", "weekday"): summarize_hourly(hourly, runs, ref_n_vans=2, weather="rain", day_type="weekday"),
        ("dry", "weekend"): summarize_hourly(hourly, runs, ref_n_vans=4, weather="dry", day_type="weekend"),
    }

    # Without S6 CSV
    paths_no_s6 = generate_all_figures(
        kpi_summary,
        hourly_by_regime[("dry", "weekday")],
        tmp_path / "figs_s1_s5",
        ref_n_vans=4,
        hourly_by_regime=hourly_by_regime,
        s6_summary=None,
    )
    assert len(paths_no_s6) == 12
    stems = {p.stem for p in paths_no_s6}
    assert {
        "fig_hourly_unserved",
        "fig_fleet_pareto",
        "fig_cost_efficiency",
        "fig_kpi_summary",
        "fig_weather_and_weekend",
        "fig_scenarios_overview_s1_s6",
    } == stems
    assert all(p.exists() and p.stat().st_size > 0 for p in paths_no_s6)

    # With synthetic S6 CSV matching Person 1's schema
    s6_df = pl.DataFrame([{
        "variant_id": "S6c",
        "label": "Hybryda (Nowe stacje + 2 vany)",
        "scenario": "C",
        "n_vans": 2,
        "infra": "new_stations",
        "n_reps": 30,
        "demand_total_mean": 107_851.0,
        "service_rate_pct_mean": 92.85,
        "service_rate_pct_ci95": 0.08,
        "fail_rent_mean": 7_700.0,
        "fail_rent_ci95": 110.0,
        "fail_return_mean": 4_100.0,
        "fail_total_mean": 11_800.0,
        "fail_total_ci95": 140.0,
        "unavailability_min_mean": 48_000.0,
        "unavailability_min_ci95": 600.0,
        "van_km_mean": 235.0,
        "saved_total_mean": 17_475.0,
        "p_vs_base": 1e-25,
    }])
    paths_with_s6 = generate_all_figures(
        kpi_summary,
        hourly_by_regime[("dry", "weekday")],
        tmp_path / "figs_s1_s6",
        ref_n_vans=4,
        hourly_by_regime=hourly_by_regime,
        s6_summary=s6_df,
    )
    assert len(paths_with_s6) == 12
    assert all(p.exists() and p.stat().st_size > 0 for p in paths_with_s6)


def test_analyze_experiments_blocks_silent_mock_fallback(tmp_path: Path):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "analyze_experiments.py"
    spec = importlib.util.spec_from_file_location("analyze_experiments_mod", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["analyze_experiments_mod"] = mod
    spec.loader.exec_module(mod)

    # 1. Missing files -> FileNotFoundError
    with pytest.raises(FileNotFoundError):
        mod.load_experiment_metrics(use_mock=False, metrics_dir=tmp_path / "missing")

    # 2. Too few rows (< 100) -> ValueError
    small_dir = tmp_path / "small"
    small_dir.mkdir()
    runs_small, hourly_small = _build_synthetic_dataset(seeds=range(1, 3))
    runs_small.write_csv(small_dir / "metrics_runs.csv")
    hourly_small.write_csv(small_dir / "metrics_hourly.csv")
    with pytest.raises(ValueError, match="< 100"):
        mod.load_experiment_metrics(use_mock=False, metrics_dir=small_dir)

    # 3. Explicit --mock works cleanly
    m_runs, m_hourly, src = mod.load_experiment_metrics(use_mock=True)
    assert src == "mock"
    assert m_runs.height > 0 and m_hourly.height > 0
