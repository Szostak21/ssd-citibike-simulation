from __future__ import annotations

import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl

from common import contracts
from common.config import (
    EXT,
    GRID_ANGLE_DEG,
    NEIGHBOR_RADIUS_M,
    PROCESSED,
    ROOT,
    SCHEMA_VERSION,
    SOURCE_MONTH,
)
from common.geo import in_area, manhattan_m

DEFAULT_HOTSPOTS_CSV = ROOT / "reports" / "hotspots_top15.csv"


def _select_hotspot_ids(
    stations: list,
    lambda_df: pl.DataFrame,
    hotspots_csv: Path | None,
    top_k: int,
) -> list[str]:
    known = {s.station_id for s in stations}
    csv_path = hotspots_csv if hotspots_csv is not None else DEFAULT_HOTSPOTS_CSV
    if csv_path.exists():
        df = pl.read_csv(csv_path, schema_overrides={"station_id": pl.String})
        if "station_id" in df.columns:
            ids = [str(sid) for sid in df["station_id"].to_list() if str(sid) in known]
            if ids:
                return ids[: int(top_k)]

    wk = lambda_df.filter((pl.col("station_id") != EXT) & pl.col("station_id").is_in(list(known)))
    if "day_type" in wk.columns and wk.filter(pl.col("day_type") == "weekday").height > 0:
        wk = wk.filter(pl.col("day_type") == "weekday")
    ranked = (
        wk.group_by("station_id")
        .agg((pl.col("lambda").sum() + pl.col("return_rate").sum()).alias("activity"))
        .sort("activity", descending=True)
        .head(int(top_k))
    )
    return [str(sid) for sid in ranked["station_id"].to_list()]


def _pick_satellite_coords(
    parent_lat: float,
    parent_lon: float,
    existing_lat: list[float],
    existing_lon: list[float],
) -> tuple[float, float]:
    k_lat = 110_574.0
    k_lon = 111_320.0 * math.cos(math.radians(parent_lat))
    base_rad = math.radians(GRID_ANGLE_DEG)
    ex_lat = np.asarray(existing_lat, dtype=np.float64)
    ex_lon = np.asarray(existing_lon, dtype=np.float64)

    best_pt: tuple[float, float] | None = None
    best_min_dist = -1.0

    for dist_m in (180.0, 140.0, 110.0, 75.0):
        for k in range(8):
            ang = base_rad + k * (math.pi / 4.0)
            dx = dist_m * math.cos(ang)
            dy = dist_m * math.sin(ang)
            cand_lat = parent_lat + dy / k_lat
            cand_lon = parent_lon + dx / k_lon
            if not bool(in_area([cand_lat], [cand_lon])[0]):
                continue
            d_all = manhattan_m(cand_lat, cand_lon, ex_lat, ex_lon)
            min_d = float(np.min(d_all)) if d_all.size else dist_m
            if min_d > best_min_dist:
                best_min_dist = min_d
                best_pt = (round(cand_lat, 6), round(cand_lon, 6))
        if best_pt is not None and best_min_dist >= 80.0:
            return best_pt

    if best_pt is not None:
        return best_pt
    return round(parent_lat, 6), round(parent_lon, 6)


def _rebuild_neighbors(stations: list) -> list:
    n = len(stations)
    lats = np.array([s.lat for s in stations], dtype=np.float64)
    lons = np.array([s.lon for s in stations], dtype=np.float64)
    ids = [s.station_id for s in stations]
    dist = manhattan_m(lats[:, None], lons[:, None], lats[None, :], lons[None, :])

    rebuilt = []
    for i, st in enumerate(stations):
        nbs = [ids[j] for j in range(n) if j != i and dist[i, j] <= NEIGHBOR_RADIUS_M]
        rebuilt.append(st.model_copy(update={"idx": i, "neighbors": nbs}))
    return rebuilt


def _save_stations(stations: list, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_month": SOURCE_MONTH,
        "stations": [s.model_dump() for s in stations],
    }
    contracts.write_json(payload, path)
    contracts.validate_stations(path)


def _split_lambda(
    lambda_df: pl.DataFrame,
    parent_to_sat: dict[str, str],
    split_share: float,
) -> pl.DataFrame:
    keep_share = 1.0 - float(split_share)
    parents = list(parent_to_sat.keys())
    map_df = pl.DataFrame({"station_id": parents, "_sat_id": [parent_to_sat[p] for p in parents]})

    unchanged = lambda_df.filter(~pl.col("station_id").is_in(parents))
    hit = lambda_df.filter(pl.col("station_id").is_in(parents)).join(map_df, on="station_id", how="inner")

    parent_rows = hit.with_columns(
        (pl.col("rent_count").cast(pl.Float64) * keep_share).round().cast(pl.Int32).alias("rent_count"),
        (pl.col("lambda_raw") * keep_share).alias("lambda_raw"),
        (pl.col("lambda") * keep_share).alias("lambda"),
        (pl.col("return_rate") * keep_share).alias("return_rate"),
    ).drop("_sat_id")

    sat_rows = hit.with_columns(
        pl.col("_sat_id").alias("station_id"),
        (
            pl.col("rent_count")
            - (pl.col("rent_count").cast(pl.Float64) * keep_share).round().cast(pl.Int32)
        )
        .cast(pl.Int32)
        .alias("rent_count"),
        (pl.col("lambda_raw") * float(split_share)).alias("lambda_raw"),
        (pl.col("lambda") * float(split_share)).alias("lambda"),
        (pl.col("return_rate") * float(split_share)).alias("return_rate"),
    ).drop("_sat_id")

    cols = list(contracts.LAMBDA_SCHEMA.keys())
    return pl.concat([unchanged.select(cols), parent_rows.select(cols), sat_rows.select(cols)])


def _split_od(
    od_df: pl.DataFrame,
    parent_to_sat: dict[str, str],
    split_share: float,
) -> pl.DataFrame:
    keep_share = 1.0 - float(split_share)
    parents = list(parent_to_sat.keys())
    cols = list(contracts.OD_SCHEMA.keys())

    # 1
    dest_map = pl.DataFrame({"dest_id": parents, "_sat_dest": [parent_to_sat[p] for p in parents]})
    dest_unchanged = od_df.filter(~pl.col("dest_id").is_in(parents)).select(cols)
    dest_hit = od_df.filter(pl.col("dest_id").is_in(parents)).join(dest_map, on="dest_id", how="inner")

    dest_parent = dest_hit.with_columns(
        (pl.col("n_trips").cast(pl.Float64) * keep_share).round().cast(pl.Int32).alias("n_trips"),
        (pl.col("prob") * keep_share).alias("prob"),
    ).select(cols)
    dest_sat = dest_hit.with_columns(
        pl.col("_sat_dest").alias("dest_id"),
        (
            pl.col("n_trips")
            - (pl.col("n_trips").cast(pl.Float64) * keep_share).round().cast(pl.Int32)
        )
        .cast(pl.Int32)
        .alias("n_trips"),
        (pl.col("prob") * float(split_share)).alias("prob"),
    ).select(cols)
    step1 = pl.concat([dest_unchanged, dest_parent, dest_sat])

    # 2
    orig_map = pl.DataFrame({"origin_id": parents, "_sat_orig": [parent_to_sat[p] for p in parents]})
    orig_unchanged = step1.filter(~pl.col("origin_id").is_in(parents)).select(cols)
    orig_hit = step1.filter(pl.col("origin_id").is_in(parents)).join(orig_map, on="origin_id", how="inner")

    orig_parent = orig_hit.with_columns(
        (pl.col("n_trips").cast(pl.Float64) * keep_share).round().cast(pl.Int32).alias("n_trips"),
    ).select(cols)
    orig_sat = orig_hit.with_columns(
        pl.col("_sat_orig").alias("origin_id"),
        (
            pl.col("n_trips")
            - (pl.col("n_trips").cast(pl.Float64) * keep_share).round().cast(pl.Int32)
        )
        .cast(pl.Int32)
        .alias("n_trips"),
    ).select(cols)
    return pl.concat([orig_unchanged, orig_parent, orig_sat])


def apply_infrastructure(
    mode: str,
    stations: list,
    lambda_df: pl.DataFrame,
    od_df: pl.DataFrame,
    hotspots_csv: Path | None = None,
    top_k: int = 15,
    extra_docks: int = 25,
    new_station_capacity: int = 48,
    split_share: float = 0.35,
    save_dir: Path | None = PROCESSED,
) -> tuple[list, pl.DataFrame, pl.DataFrame, str]:
    if mode == "base":
        return list(stations), lambda_df, od_df, "stations.json"

    if mode not in ("expand", "new_stations"):
        raise ValueError(f"Unsupported infrastructure mode: {mode!r}")

    hotspot_ids = _select_hotspot_ids(stations, lambda_df, hotspots_csv, top_k)
    hotspot_set = set(hotspot_ids)

    if mode == "expand":
        stations_exp = [
            s.model_copy(update={"capacity": int(s.capacity) + int(extra_docks)})
            if s.station_id in hotspot_set
            else s.model_copy()
            for s in stations
        ]
        filename = "stations_s6_expand.json"
        if save_dir is not None:
            _save_stations(stations_exp, Path(save_dir) / filename)
        return stations_exp, lambda_df, od_df, filename

    if not (0.0 < float(split_share) < 1.0):
        raise ValueError(f"split_share must be in (0, 1), got {split_share}")

    by_id = {s.station_id: s for s in stations}
    ex_lat = [float(s.lat) for s in stations]
    ex_lon = [float(s.lon) for s in stations]

    satellites = []
    parent_to_sat: dict[str, str] = {}
    for rank_idx, pid in enumerate(hotspot_ids, start=1):
        parent = by_id[pid]
        sat_id = f"NEW_{rank_idx:02d}"
        sat_lat, sat_lon = _pick_satellite_coords(parent.lat, parent.lon, ex_lat, ex_lon)
        ex_lat.append(sat_lat)
        ex_lon.append(sat_lon)
        parent_to_sat[pid] = sat_id
        satellites.append(
            contracts.Station(
                idx=len(stations) + len(satellites),
                station_id=sat_id,
                gbfs_id=None,
                name=f"NEW: {parent.name} (Sat)",
                lat=sat_lat,
                lon=sat_lon,
                capacity=int(new_station_capacity),
                capacity_source="imputed",
                aliases=[],
                neighbors=[],
            )
        )

    stations_new = _rebuild_neighbors([s.model_copy() for s in stations] + satellites)
    lambda_mod = _split_lambda(lambda_df, parent_to_sat, float(split_share))
    od_mod = _split_od(od_df, parent_to_sat, float(split_share))

    filename = "stations_s6_new.json"
    if save_dir is not None:
        _save_stations(stations_new, Path(save_dir) / filename)

    return stations_new, lambda_mod, od_mod, filename
