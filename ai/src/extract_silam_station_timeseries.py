#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd
import xarray as xr


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract SILAM station timeseries from PM/pm .nc4 files.")
    parser.add_argument("--stations_csv", default="/app/data/raw/stations_hanoi.csv")
    parser.add_argument("--silam_dir", default="/app/data/raw/silam")
    parser.add_argument("--output_csv", default="/app/data/processed/silam_station_hourly.csv")
    parser.add_argument("--pm25_var", default="cnc_PM2_5")
    parser.add_argument("--pm10_var", default="cnc_PM10")
    parser.add_argument("--aqi_var", default="AQI")
    parser.add_argument("--aqisrc_var", default="AQISRC")
    return parser.parse_args()


def ensure_parent(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def open_silam_dataset(path: Path) -> xr.Dataset:
    last_error = None
    for engine in ["h5netcdf", "netcdf4", None]:
        try:
            if engine is None:
                return xr.open_dataset(path)
            return xr.open_dataset(path, engine=engine)
        except Exception as e:
            last_error = e
    raise RuntimeError(f"Không mở được file SILAM: {path}. Lỗi cuối: {last_error}")


def list_silam_files(folder: str) -> List[Path]:
    all_files = sorted(Path(folder).glob("*.nc4"))
    files = [p for p in all_files if p.stem.lower().startswith("pm_")]
    if not files:
        raise ValueError(f"Không tìm thấy file SILAM PM/pm nào trong {folder}")
    return files


def parse_datetime_from_filename(path: Path) -> pd.Timestamp | None:
    m = re.match(r"(?i)^pm_(\d{10})$", path.stem)
    if not m:
        return None
    return pd.to_datetime(m.group(1), format="%Y%m%d%H", errors="coerce")


def extract_valid_time(ds: xr.Dataset, path: Path) -> pd.Timestamp:
    if "time" in ds.coords and ds["time"].size > 0:
        try:
            return pd.Timestamp(ds["time"].values[0])
        except Exception:
            pass

    dt = parse_datetime_from_filename(path)
    if dt is not None and not pd.isna(dt):
        return dt

    raise ValueError(f"Không xác định được thời gian forecast valid time của file {path.name}")


def extract_model_run_time(ds: xr.Dataset) -> str | None:
    candidate_attrs = [
        "_CoordinateModelRunDate",
        "SIMULATION_START_DATE",
        "model_run_time",
    ]
    for key in candidate_attrs:
        if key in ds.attrs:
            return str(ds.attrs[key])
    return None


def nearest_index_1d(values: np.ndarray, target: float) -> int:
    return int(np.argmin(np.abs(values - target)))


def safe_extract_var(ds: xr.Dataset, var_name: str, lat_idx: int, lon_idx: int) -> float:
    if var_name not in ds:
        return np.nan

    da = ds[var_name]

    if da.ndim == 3:
        return float(da.isel(time=0, lat=lat_idx, lon=lon_idx).values)

    if da.ndim == 2:
        return float(da.isel(lat=lat_idx, lon=lon_idx).values)

    raise ValueError(f"Biến {var_name} có ndim={da.ndim}, chưa được hỗ trợ.")


def validate_required_structure(ds: xr.Dataset, path: Path, pm25_var: str, pm10_var: str) -> None:
    missing = []
    if "lat" not in ds.coords:
        missing.append("lat")
    if "lon" not in ds.coords:
        missing.append("lon")
    if "time" not in ds.coords:
        missing.append("time")
    if pm25_var not in ds:
        missing.append(pm25_var)
    if pm10_var not in ds:
        missing.append(pm10_var)

    if missing:
        raise ValueError(f"File {path.name} thiếu các thành phần bắt buộc: {missing}")


def extract_single_file(
    path: Path,
    stations_df: pd.DataFrame,
    pm25_var: str,
    pm10_var: str,
    aqi_var: str,
    aqisrc_var: str,
) -> List[dict]:
    ds = open_silam_dataset(path)

    try:
        validate_required_structure(ds, path, pm25_var, pm10_var)

        lat_values = ds["lat"].values
        lon_values = ds["lon"].values

        valid_time = extract_valid_time(ds, path)
        model_run_time = extract_model_run_time(ds)

        rows = []
        for _, station in stations_df.iterrows():
            station_lat = float(station["lat"])
            station_lon = float(station["lon"])

            lat_idx = nearest_index_1d(lat_values, station_lat)
            lon_idx = nearest_index_1d(lon_values, station_lon)

            rows.append(
                {
                    "model_name": "SILAM",
                    "station_id": station["station_id"],
                    "station_name": station["station_name"],
                    "datetime": valid_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "model_run_time": model_run_time,
                    "grid_lat": float(lat_values[lat_idx]),
                    "grid_lon": float(lon_values[lon_idx]),
                    "silam_pm25_raw": safe_extract_var(ds, pm25_var, lat_idx, lon_idx),
                    "silam_pm10_raw": safe_extract_var(ds, pm10_var, lat_idx, lon_idx),
                    "silam_aqi_raw": safe_extract_var(ds, aqi_var, lat_idx, lon_idx),
                    "silam_aqisrc_raw": safe_extract_var(ds, aqisrc_var, lat_idx, lon_idx),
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

    silam_files = list_silam_files(args.silam_dir)

    all_rows = []
    for file_path in silam_files:
        all_rows.extend(
            extract_single_file(
                file_path,
                stations_df=stations_df,
                pm25_var=args.pm25_var,
                pm10_var=args.pm10_var,
                aqi_var=args.aqi_var,
                aqisrc_var=args.aqisrc_var,
            )
        )

    out_df = pd.DataFrame(all_rows)
    out_df["datetime"] = pd.to_datetime(out_df["datetime"], errors="coerce")
    out_df = out_df.sort_values(["station_id", "datetime"]).reset_index(drop=True)
    out_df.to_csv(args.output_csv, index=False)

    print("=== EXTRACT SILAM DONE ===")
    print(f"Output: {args.output_csv}")
    print(f"Rows  : {len(out_df):,}")
    print(out_df.groupby("station_id")["datetime"].agg(["min", "max", "count"]).to_string())


if __name__ == "__main__":
    main()