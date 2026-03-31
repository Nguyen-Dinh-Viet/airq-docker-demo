#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List, Tuple

import numpy as np
import pandas as pd
import xarray as xr
from pyproj import Proj


PM25_SPECIES_CANDIDATES = [
    "ASO4I", "ASO4J",
    "ANO3I", "ANO3J",
    "ANH4I", "ANH4J",
    "AECI", "AECJ",
    "AORGCJ", "AORGCI",
    "APOCI", "APOCJ",
    "ALVPO1I", "ALVPO1J",
    "ASVPO1I", "ASVPO1J",
    "ASVPO2I", "ASVPO2J",
    "ALVOO1I", "ALVOO2I",
    "ALVOO1J", "ALVOO2J",
    "ASVOO1I", "ASVOO2I",
    "ASVOO1J", "ASVOO2J",
    "AISO1J", "AISO2J", "AISO3J",
    "ATRP1J", "ATRP2J",
    "ASQTJ", "AALKJ",
    "AOTHRI", "AOTHRJ",
    "ACLJ", "ACLI",
    "ASIJ", "AFEJ", "ATIJ", "ACAJ", "AMGJ", "AKJ",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract CMAQ station timeseries from multiple .nc files.")
    parser.add_argument("--stations_csv", default="/app/data/raw/stations_hanoi.csv")
    parser.add_argument("--cmaq_dir", default="/app/data/raw/cmaq")
    parser.add_argument("--output_csv", default="/app/data/processed/cmaq_station_hourly.csv")
    return parser.parse_args()


def ensure_parent(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def list_cmaq_files(folder: str) -> List[Path]:
    files = sorted(Path(folder).glob("*.nc"))
    if not files:
        raise ValueError(f"Không tìm thấy file CMAQ .nc nào trong {folder}")
    return files


def open_cmaq_dataset(path: Path) -> xr.Dataset:
    last_error = None
    for engine in ["netcdf4", "h5netcdf", None]:
        try:
            if engine is None:
                return xr.open_dataset(path)
            return xr.open_dataset(path, engine=engine)
        except Exception as e:
            last_error = e
    raise RuntimeError(f"Không mở được file CMAQ: {path}. Lỗi cuối: {last_error}")


def build_ioapi_lcc_proj(ds: xr.Dataset) -> Proj:
    return Proj(
        proj="lcc",
        lat_1=float(ds.attrs["P_ALP"]),
        lat_2=float(ds.attrs["P_BET"]),
        lat_0=float(ds.attrs["YCENT"]),
        lon_0=float(ds.attrs["XCENT"]),
        a=6370000.0,
        b=6370000.0,
        units="m",
        no_defs=True,
    )


def station_to_row_col(ds: xr.Dataset, lat: float, lon: float) -> Tuple[int, int]:
    proj = build_ioapi_lcc_proj(ds)
    x, y = proj(lon, lat)

    xorig = float(ds.attrs["XORIG"])
    yorig = float(ds.attrs["YORIG"])
    xcell = float(ds.attrs["XCELL"])
    ycell = float(ds.attrs["YCELL"])
    ncols = int(ds.attrs["NCOLS"])
    nrows = int(ds.attrs["NROWS"])

    col = int(np.floor((x - xorig) / xcell))
    row = int(np.floor((y - yorig) / ycell))

    col = max(0, min(ncols - 1, col))
    row = max(0, min(nrows - 1, row))
    return row, col


def tflag_to_datetime(tflag_row: np.ndarray) -> pd.Timestamp:
    date_code = int(tflag_row[0])
    time_code = int(tflag_row[1])

    hh = time_code // 10000
    mm = (time_code % 10000) // 100
    ss = time_code % 100

    dt = pd.to_datetime(str(date_code), format="%Y%j")
    dt = dt + pd.to_timedelta(hh, unit="h")
    dt = dt + pd.to_timedelta(mm, unit="m")
    dt = dt + pd.to_timedelta(ss, unit="s")
    return pd.Timestamp(dt)


def safe_extract_var(ds: xr.Dataset, var_name: str, t_idx: int, row_idx: int, col_idx: int) -> float:
    if var_name not in ds:
        return np.nan

    da = ds[var_name]
    if da.ndim == 4:
        return float(da.isel(TSTEP=t_idx, LAY=0, ROW=row_idx, COL=col_idx).values)

    raise ValueError(f"Biến {var_name} có ndim={da.ndim}, chưa được hỗ trợ.")


def compute_cmaq_pm25_proxy(ds: xr.Dataset, t_idx: int, row_idx: int, col_idx: int) -> Tuple[float, int]:
    total = 0.0
    count = 0

    for species in PM25_SPECIES_CANDIDATES:
        if species in ds:
            val = safe_extract_var(ds, species, t_idx, row_idx, col_idx)
            if not np.isnan(val):
                total += float(val)
                count += 1

    if count == 0:
        return np.nan, 0

    return float(total), count


def extract_model_run_time(ds: xr.Dataset) -> str | None:
    candidate_attrs = ["EXEC_ID", "CDATE", "SDATE", "WDATE"]
    meta = {}
    for key in candidate_attrs:
        if key in ds.attrs:
            meta[key] = ds.attrs[key]
    return str(meta) if meta else None


def extract_single_cmaq_file(path: Path, stations_df: pd.DataFrame) -> List[dict]:
    ds = open_cmaq_dataset(path)

    try:
        if "TFLAG" not in ds:
            raise ValueError(f"File CMAQ {path.name} không có biến TFLAG")

        model_run_time = extract_model_run_time(ds)
        time_values = ds["TFLAG"][:, 0, :].values
        datetimes = [tflag_to_datetime(row) for row in time_values]

        rows: List[dict] = []
        for _, station in stations_df.iterrows():
            row_idx, col_idx = station_to_row_col(
                ds,
                lat=float(station["lat"]),
                lon=float(station["lon"]),
            )

            for t_idx, dt in enumerate(datetimes):
                cmaq_pm25_raw, species_count = compute_cmaq_pm25_proxy(ds, t_idx, row_idx, col_idx)

                rows.append(
                    {
                        "model_name": "CMAQ",
                        "station_id": station["station_id"],
                        "station_name": station["station_name"],
                        "datetime": dt.strftime("%Y-%m-%d %H:%M:%S"),
                        "model_run_time": model_run_time,
                        "row_idx": row_idx,
                        "col_idx": col_idx,
                        "cmaq_rh": safe_extract_var(ds, "RH", t_idx, row_idx, col_idx),
                        "cmaq_ta": safe_extract_var(ds, "TA", t_idx, row_idx, col_idx),
                        "cmaq_pres": safe_extract_var(ds, "PRES", t_idx, row_idx, col_idx),
                        "cmaq_pm25_raw": cmaq_pm25_raw,
                        "cmaq_pm25_species_count": species_count,
                        "source_file": path.name,
                    }
                )

        return rows

    finally:
        ds.close()


def main() -> None:
    args = parse_args()
    ensure_parent(args.output_csv)

    stations_df = pd.read_csv(args.stations_csv)
    required_station_cols = {"station_id", "station_name", "lat", "lon"}
    missing_station_cols = required_station_cols - set(stations_df.columns)
    if missing_station_cols:
        raise ValueError(f"Thiếu cột trong stations CSV: {sorted(missing_station_cols)}")

    cmaq_files = list_cmaq_files(args.cmaq_dir)

    all_rows: List[dict] = []
    for path in cmaq_files:
        all_rows.extend(extract_single_cmaq_file(path, stations_df))

    out_df = pd.DataFrame(all_rows)
    out_df["datetime"] = pd.to_datetime(out_df["datetime"], errors="coerce")
    out_df = out_df.sort_values(["station_id", "datetime"]).reset_index(drop=True)
    out_df.to_csv(args.output_csv, index=False)

    print("=== EXTRACT CMAQ DONE ===")
    print(f"Output: {args.output_csv}")
    print(f"Rows  : {len(out_df):,}")
    print(out_df.groupby("station_id")["datetime"].agg(["min", "max", "count"]).to_string())


if __name__ == "__main__":
    main()