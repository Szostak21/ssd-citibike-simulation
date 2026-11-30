from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

from common import contracts
from common.config import EXT, SLOTS
from common.geo import in_area
from engine.demand_gen import build_demand_table, generate_customer_stream
from engine.des import SimulationEngine
from engine.infrastructure import apply_infrastructure
from strategies.base import ScenarioA


def _synthetic_network() -> tuple[list[contracts.Station], pl.DataFrame, pl.DataFrame]:
    coords = [
        ("5997.10", "Midtown East", 40.7540, -73.9750, 50),
        ("6098.10", "East Village", 40.7290, -73.9840, 40),
        ("ST_03", "West Village", 40.7340, -74.0030, 45),
        ("ST_04", "Flatiron", 40.7420, -73.9890, 60),
    ]
    stations = [
        contracts.Station(
            idx=i,
            station_id=sid,
            gbfs_id=None,
            name=name,
            lat=lat,
            lon=lon,
            capacity=cap,
            capacity_source="gbfs",
            aliases=[],
            neighbors=[],
        )
        for i, (sid, name, lat, lon, cap) in enumerate(coords)
    ]
    sids = [s.station_id for s in stations]

    lam_rows = []
    for dt in ("weekday", "weekend"):
        for slot in range(SLOTS):
            for idx, sid in enumerate(sids + [EXT]):
                base_rate = 12.0 - idx * 2.0 if sid != EXT else 4.0
                if dt == "weekend":
                    base_rate *= 0.6
                lam_rows.append(
                    {
                        "station_id": sid,
                        "day_type": dt,
                        "slot": slot,
                        "rent_count": int(base_rate * 4),
                        "n_days": 15,
                        "lambda_raw": base_rate * 0.9,
                        "exposure_frac": 0.9,
                        "lambda": base_rate,
                        "return_rate": base_rate,
                    }
                )
    lambda_df = pl.DataFrame(lam_rows, schema=contracts.LAMBDA_SCHEMA)

    od_rows = []
    all_nodes = sids + [EXT]
    for dt in ("weekday", "weekend"):
        for hr in range(24):
            for o_id in all_nodes:
                dests = [d for d in all_nodes if not (o_id == EXT and d == EXT)]
                p = 1.0 / len(dests)
                for d_id in dests:
                    od_rows.append(
                        {
                            "day_type": dt,
                            "hour": hr,
                            "origin_id": o_id,
                            "dest_id": d_id,
                            "n_trips": 10,
                            "prob": p,
                            "dur_mu": 6.4,
                            "dur_sigma": 0.4,
                            "dur_median_s": 600.0,
                        }
                    )
    od_df = pl.DataFrame(od_rows, schema=contracts.OD_SCHEMA)
    return stations, lambda_df, od_df


def test_apply_infrastructure_expand(tmp_path: Path):
    stations, lambda_df, od_df = _synthetic_network()
    hs_csv = tmp_path / "hotspots.csv"
    pl.DataFrame({"station_id": ["5997.10", "6098.10"]}).write_csv(hs_csv)

    st_exp, lam_exp, od_exp, fname = apply_infrastructure(
        "expand",
        stations,
        lambda_df,
        od_df,
        hotspots_csv=hs_csv,
        top_k=2,
        extra_docks=25,
        save_dir=tmp_path,
    )
    assert fname == "stations_s6_expand.json"
    assert (tmp_path / fname).exists()
    contracts.validate_stations(tmp_path / fname)
    cap_by_id = {s.station_id: s.capacity for s in st_exp}
    assert cap_by_id["5997.10"] == 75
    assert cap_by_id["6098.10"] == 65
    assert cap_by_id["ST_03"] == 45
    assert lam_exp.height == lambda_df.height
    assert od_exp.height == od_df.height


def test_apply_infrastructure_new_stations_and_des_smoke(tmp_path: Path):
    stations, lambda_df, od_df = _synthetic_network()
    hs_csv = tmp_path / "hotspots.csv"
    pl.DataFrame({"station_id": ["5997.10", "6098.10"]}).write_csv(hs_csv)

    st_new, lam_new, od_new, fname = apply_infrastructure(
        "new_stations",
        stations,
        lambda_df,
        od_df,
        hotspots_csv=hs_csv,
        top_k=2,
        new_station_capacity=48,
        split_share=0.35,
        save_dir=tmp_path,
    )
    assert fname == "stations_s6_new.json"
    assert len(st_new) == len(stations) + 2
    contracts.validate_stations(tmp_path / fname)

    new_ids = [s.station_id for s in st_new]
    contracts.validate_lambda(lam_new, new_ids)
    contracts.validate_od(od_new, new_ids)

    # 1
    assert lam_new["lambda"].sum() == pytest.approx(lambda_df["lambda"].sum(), rel=1e-9)
    assert lam_new["return_rate"].sum() == pytest.approx(lambda_df["return_rate"].sum(), rel=1e-9)

    # 2
    sats = [s for s in st_new if s.station_id.startswith("NEW_")]
    assert len(sats) == 2
    for sat in sats:
        assert bool(in_area([sat.lat], [sat.lon])[0])
        assert len(sat.neighbors) >= 1
        assert sat.capacity == 48
    by_id = {s.station_id: s for s in st_new}
    assert "NEW_01" in by_id["5997.10"].neighbors
    assert "5997.10" in by_id["NEW_01"].neighbors

    # 3
    table = build_demand_table(new_ids, lam_new, od_new, day_type="weekday", weather_mult=1.0)
    stream = generate_customer_stream(table, seed=1)
    eng = SimulationEngine(
        stations=st_new,
        strategy=ScenarioA(),
        seed=1,
        day_type="weekday",
        weather="dry",
        stations_file=fname,
    )
    res = eng.run(stream, record_snapshots=True, extra_params={"preset": "S6", "infra": "new_stations"})
    snap_path = tmp_path / "A_n0_s1_infra-new_stations.json"
    contracts.write_json(res.snapshots, snap_path)
    contracts.validate_snapshots(snap_path, new_ids)
