from __future__ import annotations

import argparse
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl
from scipy import stats

from analytics.hotspots import FIGURES_DIR, REPORTS_DIR, compute_station_hotspots, plot_s6_new_stations
from common import contracts
from common.config import (
    HORIZON_MIN_DEFAULT,
    INIT_FILL,
    LAMBDA_PARQUET,
    OD_PARQUET,
    OUTPUTS,
    PROCESSED,
    SLOTS,
    STATIONS_JSON,
    THR_HIGH_DEFAULT,
    THR_LOW_DEFAULT,
    VAN_CAPACITY_DEFAULT,
)
from engine.demand_gen import DemandTable, build_demand_table, generate_customer_stream
from engine.des import SimulationEngine, format_run_id
from engine.infrastructure import apply_infrastructure
from strategies.base import ScenarioA
from strategies.predictive import ScenarioC


@dataclass(frozen=True, slots=True)
class S6Variant:
    variant_id: str
    label: str
    scenario: str
    n_vans: int
    infra: str
    save_snapshot: bool = False


S6_VARIANTS: tuple[S6Variant, ...] = (
    S6Variant("S1_base", "S1: Bazowy (0 vanów)", "A", 0, "base", False),
    S6Variant("S6a_expand_0", "S6a: Rozbudowa doków (+375, 0 vanów)", "A", 0, "expand", True),
    S6Variant("S6b_new_0", "S6b: +15 nowych stacji (0 vanów)", "A", 0, "new_stations", True),
    S6Variant("S3_pred_4", "S3: Predykcyjny (4 vany C, baza)", "C", 4, "base", False),
    S6Variant("S6c_hybrid_2", "S6c: Hybryda (+15 stacji + 2 vany C)", "C", 2, "new_stations", True),
    S6Variant("S6d_hybrid_4", "S6d: Maksimum (+15 stacji + 4 vany C)", "C", 4, "new_stations", True),
)

_SHARED_MODES: dict[str, dict] = {}


def _build_return_rate(station_ids: list[str], lambda_df: pl.DataFrame) -> np.ndarray:
    n = len(station_ids)
    id_to_idx = {sid: i for i, sid in enumerate(station_ids)}
    sub = lambda_df.filter((pl.col("day_type") == "weekday") & pl.col("station_id").is_in(station_ids))
    ret = np.zeros((n, SLOTS), dtype=np.float64)
    if not sub.is_empty():
        s_idx = sub["station_id"].replace_strict(id_to_idx).to_numpy()
        slots = sub["slot"].to_numpy()
        ret[s_idx, slots] = sub["return_rate"].to_numpy()
    return ret


def _build_modes(
    stations_path: Path,
    lambda_path: Path,
    od_path: Path,
    hotspots_csv: Path,
    top_k: int,
    extra_docks: int,
    new_cap: int,
    split_share: float,
    save_dir: Path | None,
) -> dict[str, dict]:
    base_stations = contracts.validate_stations(stations_path).stations
    lambda_df = pl.read_parquet(lambda_path)
    od_df = pl.read_parquet(od_path)

    base_ids = [s.station_id for s in base_stations]
    base_table = build_demand_table(base_ids, lambda_df, od_df, day_type="weekday", weather_mult=1.0)
    base_lam_in = _build_return_rate(base_ids, lambda_df)
    base_lam_out = base_table.lam[: len(base_ids)]

    st_exp, _, _, st_exp_file = apply_infrastructure(
        "expand",
        base_stations,
        lambda_df,
        od_df,
        hotspots_csv=hotspots_csv,
        top_k=top_k,
        extra_docks=extra_docks,
        save_dir=save_dir,
    )
    st_new, lam_new, od_new, st_new_file = apply_infrastructure(
        "new_stations",
        base_stations,
        lambda_df,
        od_df,
        hotspots_csv=hotspots_csv,
        top_k=top_k,
        new_station_capacity=new_cap,
        split_share=split_share,
        save_dir=save_dir,
    )
    new_ids = [s.station_id for s in st_new]
    new_table = build_demand_table(new_ids, lam_new, od_new, day_type="weekday", weather_mult=1.0)
    new_lam_in = _build_return_rate(new_ids, lam_new)

    return {
        "base": {
            "stations": base_stations,
            "station_ids": base_ids,
            "stations_file": "stations.json",
            "stream_key": "base",
            "table": base_table,
            "lam_out": base_lam_out,
            "lam_in": base_lam_in,
        },
        "expand": {
            "stations": st_exp,
            "station_ids": base_ids,
            "stations_file": st_exp_file,
            "stream_key": "base",
            "table": base_table,
            "lam_out": base_lam_out,
            "lam_in": base_lam_in,
        },
        "new_stations": {
            "stations": st_new,
            "station_ids": new_ids,
            "stations_file": st_new_file,
            "stream_key": "new_stations",
            "table": new_table,
            "lam_out": new_table.lam[: len(new_ids)],
            "lam_in": new_lam_in,
        },
    }


def _init_spawn_worker(*args) -> None:
    _SHARED_MODES.clear()
    _SHARED_MODES.update(_build_modes(*args, save_dir=None))


def _run_seed_bundle(seed: int, snap_dir: Path | None) -> tuple[int, list[dict], float]:
    t0 = time.time()
    streams: dict[str, list] = {}
    rows: list[dict] = []

    for var in S6_VARIANTS:
        mctx = _SHARED_MODES[var.infra]
        skey = mctx["stream_key"]
        if skey not in streams:
            table: DemandTable = mctx["table"]
            streams[skey] = generate_customer_stream(table, seed=seed)

        if var.scenario == "A":
            strategy = ScenarioA(
                van_capacity=VAN_CAPACITY_DEFAULT,
                thr_low=THR_LOW_DEFAULT,
                thr_high=THR_HIGH_DEFAULT,
            )
            h_min = 0
        else:
            strategy = ScenarioC(
                n_vans=var.n_vans,
                van_capacity=VAN_CAPACITY_DEFAULT,
                thr_low=THR_LOW_DEFAULT,
                thr_high=THR_HIGH_DEFAULT,
                horizon_min=HORIZON_MIN_DEFAULT,
                lam_out=mctx["lam_out"],
                lam_in=mctx["lam_in"],
            )
            h_min = HORIZON_MIN_DEFAULT

        base_id = format_run_id(
            var.scenario,
            var.n_vans,
            seed,
            van_capacity=VAN_CAPACITY_DEFAULT,
            thr_low=THR_LOW_DEFAULT,
            thr_high=THR_HIGH_DEFAULT,
            horizon_min=h_min,
            weather="dry",
            day_type="weekday",
        )
        run_id = base_id if var.infra == "base" else f"{base_id}_infra-{var.infra}"
        record_snap = snap_dir is not None and seed == 1 and var.save_snapshot

        eng = SimulationEngine(
            stations=mctx["stations"],
            strategy=strategy,
            seed=seed,
            day_type="weekday",
            weather="dry",
            init_fill=INIT_FILL,
            stations_file=mctx["stations_file"],
        )
        extra_params = {"weather_mult": 1.0, "infra": var.infra}
        if var.infra != "base":
            extra_params["preset"] = "S6"
        res = eng.run(
            streams[skey],
            record_snapshots=record_snap,
            extra_params=extra_params,
            run_id=run_id,
        )

        if record_snap and snap_dir is not None:
            snap_dir.mkdir(parents=True, exist_ok=True)
            snap_path = snap_dir / f"{run_id}.json"
            contracts.write_json(res.snapshots, snap_path)
            contracts.validate_snapshots(snap_path, mctx["station_ids"])

        rr = res.run_row
        fail_total = int(rr["fail_rent"]) + int(rr["fail_return"])
        unavail = float(rr["empty_station_min"]) + float(rr["full_station_min"])
        sl_pct = 100.0 * float(rr["rentals_ok"]) / max(float(rr["demand_total"]), 1.0)
        rows.append(
            {
                "variant_id": var.variant_id,
                "label": var.label,
                "scenario": var.scenario,
                "n_vans": var.n_vans,
                "infra": var.infra,
                "seed": seed,
                "demand_total": int(rr["demand_total"]),
                "rentals_ok": int(rr["rentals_ok"]),
                "service_rate_pct": sl_pct,
                "fail_rent": int(rr["fail_rent"]),
                "fail_return": int(rr["fail_return"]),
                "fail_total": fail_total,
                "unavailability_min": unavail,
                "van_km": float(rr["van_km"]),
                "bikes_moved": int(rr["bikes_moved"]),
            }
        )
    return seed, rows, time.time() - t0


def _ci95_half(arr: np.ndarray) -> float:
    n = len(arr)
    if n < 2:
        return 0.0
    std = float(np.std(arr, ddof=1))
    return float(stats.t.ppf(0.975, df=n - 1) * std / np.sqrt(n))


def _paired_p(x: np.ndarray, y: np.ndarray) -> float:
    diff = x - y
    if len(diff) < 2 or np.allclose(diff, 0.0):
        return 1.0
    shapiro_p = float(stats.shapiro(diff).pvalue) if 3 <= len(diff) <= 5000 else 1.0
    if shapiro_p >= 0.05:
        return float(stats.ttest_rel(x, y).pvalue)
    return float(stats.wilcoxon(x, y, zero_method="wilcox").pvalue)


def summarize_s6(raw_df: pl.DataFrame) -> pl.DataFrame:
    base_sub = raw_df.filter(pl.col("variant_id") == "S1_base").sort("seed")
    base_fail = base_sub["fail_total"].to_numpy().astype(float)

    records: list[dict] = []
    for var in S6_VARIANTS:
        sub = raw_df.filter(pl.col("variant_id") == var.variant_id).sort("seed")
        sl = sub["service_rate_pct"].to_numpy().astype(float)
        fr = sub["fail_rent"].to_numpy().astype(float)
        fret = sub["fail_return"].to_numpy().astype(float)
        ft = sub["fail_total"].to_numpy().astype(float)
        unav = sub["unavailability_min"].to_numpy().astype(float)
        km = sub["van_km"].to_numpy().astype(float)
        dem = sub["demand_total"].to_numpy().astype(float)
        saved = base_fail - ft
        p_val = 1.0 if var.variant_id == "S1_base" else _paired_p(ft, base_fail)

        records.append(
            {
                "variant_id": var.variant_id,
                "label": var.label,
                "scenario": var.scenario,
                "n_vans": var.n_vans,
                "infra": var.infra,
                "n_reps": int(sub.height),
                "demand_total_mean": round(float(np.mean(dem)), 1),
                "service_rate_pct_mean": round(float(np.mean(sl)), 2),
                "service_rate_pct_ci95": round(_ci95_half(sl), 2),
                "fail_rent_mean": round(float(np.mean(fr)), 1),
                "fail_rent_ci95": round(_ci95_half(fr), 1),
                "fail_return_mean": round(float(np.mean(fret)), 1),
                "fail_total_mean": round(float(np.mean(ft)), 1),
                "fail_total_ci95": round(_ci95_half(ft), 1),
                "unavailability_min_mean": round(float(np.mean(unav)), 1),
                "unavailability_min_ci95": round(_ci95_half(unav), 1),
                "van_km_mean": round(float(np.mean(km)), 1),
                "saved_total_mean": round(float(np.mean(saved)), 1),
                "p_vs_base": float(f"{p_val:.3e}"),
            }
        )
    return pl.DataFrame(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Scenario S6 infrastructure experiments (CRN).")
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--top-k", type=int, default=15)
    parser.add_argument("--extra-docks", type=int, default=25)
    parser.add_argument("--new-cap", type=int, default=48)
    parser.add_argument("--split-share", type=float, default=0.35)
    parser.add_argument("--hotspot-seeds", type=int, default=5)
    parser.add_argument("--recompute-hotspots", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    hotspots_csv = REPORTS_DIR / "hotspots_top15.csv"
    if args.recompute_hotspots or not hotspots_csv.exists():
        hs_seeds = tuple(range(1, args.hotspot_seeds + 1))
        hotspots_df = compute_station_hotspots(seeds=hs_seeds, top_k=args.top_k, out_csv=hotspots_csv)
    else:
        hotspots_df = pl.read_csv(hotspots_csv, schema_overrides={"station_id": pl.String}).head(args.top_k)

    print(f"[S6] Building base/expand/new_stations tables ({args.top_k} hotspots)...", flush=True)
    _SHARED_MODES.clear()
    _SHARED_MODES.update(
        _build_modes(
            STATIONS_JSON,
            LAMBDA_PARQUET,
            OD_PARQUET,
            hotspots_csv,
            args.top_k,
            args.extra_docks,
            args.new_cap,
            args.split_share,
            save_dir=PROCESSED,
        )
    )
    print(f"[S6] Tables ready in {time.time() - t0:.1f}s.", flush=True)

    seed_list = list(range(1, args.seeds + 1))
    default_workers = min(8, len(seed_list), os.cpu_count() or 4)
    max_workers = args.workers if args.workers is not None else default_workers
    snap_dir = OUTPUTS / "snapshots"

    all_rows: list[dict] = []
    if max_workers <= 1 or len(seed_list) == 1:
        for i, seed in enumerate(seed_list, start=1):
            s_val, rows, dt_s = _run_seed_bundle(seed, snap_dir)
            all_rows.extend(rows)
            print(f"  [{i:>2}/{len(seed_list)}] seed={s_val:>2} done in {dt_s:.1f}s", flush=True)
    else:
        use_fork = "fork" in multiprocessing.get_all_start_methods()
        if use_fork:
            ctx = multiprocessing.get_context("fork")
            pool_kw = {"max_workers": max_workers, "mp_context": ctx}
        else:
            init_args = (
                STATIONS_JSON,
                LAMBDA_PARQUET,
                OD_PARQUET,
                hotspots_csv,
                args.top_k,
                args.extra_docks,
                args.new_cap,
                args.split_share,
            )
            pool_kw = {
                "max_workers": min(4, max_workers),
                "initializer": _init_spawn_worker,
                "initargs": init_args,
            }
        with ProcessPoolExecutor(**pool_kw) as pool:
            futs = [pool.submit(_run_seed_bundle, s, snap_dir) for s in seed_list]
            for i, fut in enumerate(as_completed(futs), start=1):
                s_val, rows, dt_s = fut.result()
                all_rows.extend(rows)
                if i % 5 == 0 or i == len(seed_list):
                    print(f"  [{i:>2}/{len(seed_list)}] seed={s_val:>2} done in {dt_s:.1f}s", flush=True)

    raw_df = pl.DataFrame(all_rows)
    summary_df = summarize_s6(raw_df)
    summary_csv = REPORTS_DIR / "s6_infrastructure_summary.csv"
    summary_csv.parent.mkdir(parents=True, exist_ok=True)
    summary_df.write_csv(summary_csv)

    png_path, pdf_path = plot_s6_new_stations(
        _SHARED_MODES["base"]["stations"],
        _SHARED_MODES["new_stations"]["stations"],
        hotspots_df,
        summary_df,
        out_dir=FIGURES_DIR,
    )

    dt = time.time() - t0
    print(f"[S6] Completed {raw_df.height} runs ({args.seeds} seeds x {len(S6_VARIANTS)} variants) in {dt:.1f}s")
    print(
        summary_df.select(
            "variant_id",
            "service_rate_pct_mean",
            "service_rate_pct_ci95",
            "fail_total_mean",
            "saved_total_mean",
            "van_km_mean",
            "p_vs_base",
        )
    )
    print(f"[S6] Saved: {hotspots_csv}, {summary_csv}, {png_path}, {pdf_path}")


if __name__ == "__main__":
    main()
