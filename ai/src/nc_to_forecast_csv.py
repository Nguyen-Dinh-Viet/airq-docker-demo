#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Chuyển NetCDF subset thành forecast_from_silam.csv tại vị trí 1-2 trạm.
Cách làm:
- đọc danh sách trạm từ stations_hanoi.csv
- tự nhận diện biến thời gian, lat, lon, PM2.5
- lấy ô lưới gần nhất cho từng trạm
- xuất CSV: station_id, datetime, silam_pm25, grid_lat, grid_lon

Ví dụ:
python nc_to_forecast_csv.py \
  --stations_csv /app/data/raw/stations_hanoi.csv \
  --input_nc /app/data/subset/silam_hanoi_subset.nc \
  --output_csv /app/data/derived/forecast_from_silam.csv
"""

from __future__ import annotations

import argparse
import os
from typing import Optional, Tuple

import numpy as np
import pandas as pd
from netCDF4 import Dataset, num2date


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert subset NetCDF to forecast CSV for station points.")
    parser.add_argument("--stations_csv", required=True, help="CSV file with station_id, lat, lon.")
    parser.add_argument("--input_nc", required=True, help="Subset NetCDF file.")
    parser.add_argument("--output_csv", required=True, help="Output forecast CSV file.")
    parser.add_argument("--station_id_col", default="station_id", help="Station ID column name.")
    parser.add_argument("--lat_col", default="lat", help="Latitude column name in stations CSV.")
    parser.add_argument("--lon_col", default="lon", help="Longitude column name in stations CSV.")
    parser.add_argument("--lat_var", default=None, help="Optional latitude variable name in NetCDF.")
    parser.add_argument("--lon_var", default=None, help="Optional longitude variable name in NetCDF.")
    parser.add_argument("--time_var", default=None, help="Optional time variable name in NetCDF.")
    parser.add_argument("--pm_var", default=None, help="Optional PM2.5 variable name in NetCDF.")
    parser.add_argument("--level_index", type=int, default=0, help="Index to use for any extra vertical dimension.")
    return parser.parse_args()


def ensure_parent_dir(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def infer_coord_var(ds: Dataset, kind: str) -> str:
    candidates = []
    lower_kind = kind.lower()
    common_names = {
        "lat": ["lat", "latitude", "nav_lat", "y", "rlat"],
        "lon": ["lon", "longitude", "nav_lon", "x", "rlon"],
    }[lower_kind]

    for var_name, var in ds.variables.items():
        name_l = var_name.lower()
        std_name = str(getattr(var, "standard_name", "")).lower()
        long_name = str(getattr(var, "long_name", "")).lower()
        units = str(getattr(var, "units", "")).lower()

        score = 0
        if name_l in common_names:
            score += 5
        if lower_kind in std_name:
            score += 4
        if lower_kind in long_name:
            score += 3
        if lower_kind == "lat" and ("degrees_north" in units or units == "degree_north"):
            score += 4
        if lower_kind == "lon" and ("degrees_east" in units or units == "degree_east"):
            score += 4

        if score > 0:
            candidates.append((score, var_name))

    if not candidates:
        raise ValueError(f"Không nhận diện được biến {kind}. Các biến: {list(ds.variables.keys())}")

    candidates.sort(reverse=True)
    return candidates[0][1]


def infer_time_var(ds: Dataset) -> str:
    candidates = []
    for var_name, var in ds.variables.items():
        name_l = var_name.lower()
        std_name = str(getattr(var, "standard_name", "")).lower()
        units = str(getattr(var, "units", "")).lower()

        score = 0
        if name_l == "time":
            score += 8
        if "time" in name_l:
            score += 4
        if std_name == "time":
            score += 4
        if " since " in units:
            score += 6

        if score > 0:
            candidates.append((score, var_name))

    if not candidates:
        raise ValueError(f"Không nhận diện được biến thời gian. Các biến: {list(ds.variables.keys())}")

    candidates.sort(reverse=True)
    return candidates[0][1]


def infer_pm25_var(ds: Dataset) -> str:
    exact_candidates = {
        "pm25", "pm2_5", "pm2.5", "pm25_conc", "pm25conc",
        "cnc_pm2_5", "cnc_pm25", "pm25_surface", "surface_pm25"
    }
    candidates = []

    for var_name, var in ds.variables.items():
        name_l = var_name.lower()
        std_name = str(getattr(var, "standard_name", "")).lower()
        long_name = str(getattr(var, "long_name", "")).lower()
        units = str(getattr(var, "units", "")).lower()
        dims = tuple(d.lower() for d in var.dimensions)

        score = 0
        if name_l in exact_candidates:
            score += 10
        if "pm2.5" in name_l or "pm25" in name_l or "pm2_5" in name_l:
            score += 7
        if "pm2.5" in std_name or "pm25" in std_name or "particulate" in std_name:
            score += 5
        if "pm2.5" in long_name or "pm25" in long_name or "particulate" in long_name:
            score += 5
        if any(token in units for token in ["ug/m3", "µg/m3", "kg m-3", "g/m3"]):
            score += 1
        if "time" in dims:
            score += 1

        if score > 0:
            candidates.append((score, var_name))

    if not candidates:
        raise ValueError(
            "Không tự nhận diện được biến PM2.5. "
            "Hãy truyền rõ --pm_var. "
            f"Các biến hiện có: {list(ds.variables.keys())}"
        )

    candidates.sort(reverse=True)
    return candidates[0][1]


def read_time_values(ds: Dataset, time_var_name: str) -> pd.DatetimeIndex:
    time_var = ds.variables[time_var_name]
    raw = time_var[:]
    units = getattr(time_var, "units", None)
    calendar = getattr(time_var, "calendar", "standard")

    if units is None:
        raise ValueError(f"Biến thời gian '{time_var_name}' không có thuộc tính units.")

    dates = num2date(raw, units=units, calendar=calendar)
    datetimes = pd.to_datetime([str(d) for d in dates], errors="coerce")
    if datetimes.isna().any():
        raise ValueError("Không chuyển được toàn bộ mốc thời gian từ NetCDF sang pandas datetime.")
    return pd.DatetimeIndex(datetimes)


def get_grid_arrays(ds: Dataset, lat_var_name: str, lon_var_name: str) -> Tuple[np.ndarray, np.ndarray]:
    lat = np.asarray(ds.variables[lat_var_name][:], dtype=float)
    lon = np.asarray(ds.variables[lon_var_name][:], dtype=float)
    return lat, lon


def nearest_grid_index(station_lat: float, station_lon: float, lat_grid: np.ndarray, lon_grid: np.ndarray) -> Tuple[int, int, float, float]:
    if lat_grid.ndim == 1 and lon_grid.ndim == 1:
        lat_idx = int(np.argmin(np.abs(lat_grid - station_lat)))
        lon_idx = int(np.argmin(np.abs(lon_grid - station_lon)))
        return lat_idx, lon_idx, float(lat_grid[lat_idx]), float(lon_grid[lon_idx])

    if lat_grid.ndim == 2 and lon_grid.ndim == 2:
        dist2 = (lat_grid - station_lat) ** 2 + (lon_grid - station_lon) ** 2
        flat_idx = int(np.argmin(dist2))
        row_idx, col_idx = np.unravel_index(flat_idx, dist2.shape)
        return row_idx, col_idx, float(lat_grid[row_idx, col_idx]), float(lon_grid[row_idx, col_idx])

    raise NotImplementedError("Script hiện hỗ trợ lưới lat/lon 1D hoặc 2D.")


def extract_station_series(
    var,
    time_dim_name: str,
    lat_dims: Tuple[str, ...],
    lon_dims: Tuple[str, ...],
    row_idx: int,
    col_idx: int,
    level_index: int = 0,
) -> np.ndarray:
    indexer = []
    for dim_name in var.dimensions:
        if dim_name == time_dim_name:
            indexer.append(slice(None))
        elif len(lat_dims) == 1 and dim_name == lat_dims[0]:
            indexer.append(row_idx)
        elif len(lon_dims) == 1 and dim_name == lon_dims[0]:
            indexer.append(col_idx)
        elif len(lat_dims) == 2 and dim_name == lat_dims[0]:
            indexer.append(row_idx)
        elif len(lat_dims) == 2 and dim_name == lat_dims[1]:
            indexer.append(col_idx)
        elif len(lon_dims) == 2 and dim_name == lon_dims[0]:
            if lon_dims[0] not in lat_dims:
                indexer.append(row_idx)
        elif len(lon_dims) == 2 and dim_name == lon_dims[1]:
            if lon_dims[1] not in lat_dims:
                indexer.append(col_idx)
        else:
            indexer.append(level_index)

    data = var[tuple(indexer)]
    data = np.ma.filled(data, np.nan)
    data = np.asarray(data, dtype=float).squeeze()

    if data.ndim == 0:
        data = np.asarray([float(data)])

    if data.ndim != 1:
        raise ValueError(
            f"Sau khi cắt biến {var.name}, dữ liệu không còn 1 chiều theo thời gian. "
            f"Shape hiện tại: {data.shape}, dimensions gốc: {var.dimensions}"
        )

    return data


def main() -> None:
    args = parse_args()
    ensure_parent_dir(args.output_csv)

    stations = pd.read_csv(args.stations_csv)
    required_cols = {args.station_id_col, args.lat_col, args.lon_col}
    missing = required_cols - set(stations.columns)
    if missing:
        raise ValueError(f"Thiếu cột trong stations CSV: {sorted(missing)}")

    with Dataset(args.input_nc, "r") as ds:
        lat_var_name = args.lat_var or infer_coord_var(ds, "lat")
        lon_var_name = args.lon_var or infer_coord_var(ds, "lon")
        time_var_name = args.time_var or infer_time_var(ds)
        pm_var_name = args.pm_var or infer_pm25_var(ds)

        lat_grid, lon_grid = get_grid_arrays(ds, lat_var_name, lon_var_name)
        times = read_time_values(ds, time_var_name)

        pm_var = ds.variables[pm_var_name]
        time_dim_name = ds.variables[time_var_name].dimensions[0]
        lat_dims = ds.variables[lat_var_name].dimensions
        lon_dims = ds.variables[lon_var_name].dimensions

        rows = []
        for _, station in stations.iterrows():
            station_id = station[args.station_id_col]
            station_lat = float(station[args.lat_col])
            station_lon = float(station[args.lon_col])

            row_idx, col_idx, matched_lat, matched_lon = nearest_grid_index(
                station_lat=station_lat,
                station_lon=station_lon,
                lat_grid=lat_grid,
                lon_grid=lon_grid,
            )

            series = extract_station_series(
                var=pm_var,
                time_dim_name=time_dim_name,
                lat_dims=lat_dims,
                lon_dims=lon_dims,
                row_idx=row_idx,
                col_idx=col_idx,
                level_index=args.level_index,
            )

            if len(series) != len(times):
                raise ValueError(
                    f"Số mốc thời gian ({len(times)}) không khớp số giá trị series ({len(series)}) "
                    f"cho trạm {station_id}."
                )

            for dt, value in zip(times, series):
                rows.append(
                    {
                        "station_id": station_id,
                        "datetime": pd.Timestamp(dt).strftime("%Y-%m-%d %H:%M:%S"),
                        "silam_pm25": None if np.isnan(value) else float(value),
                        "grid_lat": matched_lat,
                        "grid_lon": matched_lon,
                    }
                )

    forecast_df = pd.DataFrame(rows)
    forecast_df = forecast_df.sort_values(["station_id", "datetime"]).reset_index(drop=True)
    forecast_df.to_csv(args.output_csv, index=False)

    print("=== ĐÃ TẠO FORECAST CSV ===")
    print(f"Input NetCDF : {args.input_nc}")
    print(f"Output CSV   : {args.output_csv}")
    print(f"Lat var      : {lat_var_name}")
    print(f"Lon var      : {lon_var_name}")
    print(f"Time var     : {time_var_name}")
    print(f"PM2.5 var    : {pm_var_name}")
    print(f"Số dòng      : {len(forecast_df)}")
    print(f"Số trạm      : {forecast_df['station_id'].nunique()}")


if __name__ == "__main__":
    main()