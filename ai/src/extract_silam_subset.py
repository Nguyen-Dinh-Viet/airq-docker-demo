#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Cắt một vùng NetCDF nhỏ quanh Hà Nội từ file SILAM/CMAQ đầy đủ.

Ví dụ:
python extract_silam_subset.py \
  --input_nc /app/data/raw/silam_full.nc \
  --output_nc /app/data/subset/silam_hanoi_subset.nc \
  --lat_min 20.8 --lat_max 21.3 \
  --lon_min 105.6 --lon_max 106.1
"""

from __future__ import annotations

import argparse
import os
from typing import Dict, Tuple, Optional

import numpy as np
from netCDF4 import Dataset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract Hanoi subset from a NetCDF file.")
    parser.add_argument("--input_nc", required=True, help="Path to full NetCDF file.")
    parser.add_argument("--output_nc", required=True, help="Path to subset NetCDF file.")
    parser.add_argument("--lat_min", type=float, required=True, help="Minimum latitude.")
    parser.add_argument("--lat_max", type=float, required=True, help="Maximum latitude.")
    parser.add_argument("--lon_min", type=float, required=True, help="Minimum longitude.")
    parser.add_argument("--lon_max", type=float, required=True, help="Maximum longitude.")
    parser.add_argument("--lat_var", default=None, help="Optional latitude variable name.")
    parser.add_argument("--lon_var", default=None, help="Optional longitude variable name.")
    return parser.parse_args()


def ensure_parent_dir(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def normalize_longitudes(lon: np.ndarray) -> np.ndarray:
    lon = np.asarray(lon, dtype=float)
    if np.nanmax(lon) > 180:
        return lon
    return lon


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
        if any(token == name_l for token in common_names):
            score += 2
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
        raise ValueError(
            f"Không tự nhận diện được biến tọa độ {kind}. "
            f"Các biến hiện có: {list(ds.variables.keys())}"
        )

    candidates.sort(reverse=True)
    return candidates[0][1]


def get_coord_info(ds: Dataset, lat_var: Optional[str], lon_var: Optional[str]) -> Tuple[str, str, np.ndarray, np.ndarray]:
    lat_name = lat_var or infer_coord_var(ds, "lat")
    lon_name = lon_var or infer_coord_var(ds, "lon")

    lat_data = np.asarray(ds.variables[lat_name][:])
    lon_data = np.asarray(ds.variables[lon_name][:])

    return lat_name, lon_name, lat_data, lon_data


def build_subset_indexers(
    lat_data: np.ndarray,
    lon_data: np.ndarray,
    lat_dims: Tuple[str, ...],
    lon_dims: Tuple[str, ...],
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
) -> Tuple[Dict[str, slice], Dict[str, Tuple[int, int]]]:
    dim_slices: Dict[str, slice] = {}
    debug_ranges: Dict[str, Tuple[int, int]] = {}

    if lat_data.ndim == 1 and lon_data.ndim == 1:
        lat_idx = np.where((lat_data >= lat_min) & (lat_data <= lat_max))[0]
        lon_idx = np.where((lon_data >= lon_min) & (lon_data <= lon_max))[0]

        if len(lat_idx) == 0 or len(lon_idx) == 0:
            raise ValueError("Không tìm thấy ô lưới nào nằm trong bounding box đã chọn.")

        lat_dim = lat_dims[0]
        lon_dim = lon_dims[0]
        dim_slices[lat_dim] = slice(int(lat_idx.min()), int(lat_idx.max()) + 1)
        dim_slices[lon_dim] = slice(int(lon_idx.min()), int(lon_idx.max()) + 1)
        debug_ranges[lat_dim] = (int(lat_idx.min()), int(lat_idx.max()))
        debug_ranges[lon_dim] = (int(lon_idx.min()), int(lon_idx.max()))
        return dim_slices, debug_ranges

    if lat_data.ndim == 2 and lon_data.ndim == 2:
        if lat_data.shape != lon_data.shape:
            raise ValueError("Biến lat/lon 2D phải có cùng shape.")

        if lat_dims != lon_dims:
            raise ValueError(
                f"Biến lat và lon 2D phải dùng cùng dimensions. "
                f"lat_dims={lat_dims}, lon_dims={lon_dims}"
            )

        mask = (
            (lat_data >= lat_min)
            & (lat_data <= lat_max)
            & (lon_data >= lon_min)
            & (lon_data <= lon_max)
        )
        rows, cols = np.where(mask)
        if len(rows) == 0 or len(cols) == 0:
            raise ValueError("Không tìm thấy ô lưới nào nằm trong bounding box đã chọn.")

        row_dim, col_dim = lat_dims
        row_min, row_max = int(rows.min()), int(rows.max())
        col_min, col_max = int(cols.min()), int(cols.max())

        dim_slices[row_dim] = slice(row_min, row_max + 1)
        dim_slices[col_dim] = slice(col_min, col_max + 1)
        debug_ranges[row_dim] = (row_min, row_max)
        debug_ranges[col_dim] = (col_min, col_max)
        return dim_slices, debug_ranges

    raise NotImplementedError(
        "Script hiện hỗ trợ lat/lon dạng 1D hoặc 2D. "
        f"Nhận được lat.ndim={lat_data.ndim}, lon.ndim={lon_data.ndim}"
    )


def copy_global_attributes(src: Dataset, dst: Dataset) -> None:
    dst.setncatts({attr: src.getncattr(attr) for attr in src.ncattrs()})


def create_dimensions(src: Dataset, dst: Dataset, dim_slices: Dict[str, slice]) -> None:
    for dim_name, dim in src.dimensions.items():
        if dim_name in dim_slices:
            start = dim_slices[dim_name].start or 0
            stop = dim_slices[dim_name].stop
            length = int(stop - start)
            dst.createDimension(dim_name, length)
        else:
            dst.createDimension(dim_name, None if dim.isunlimited() else len(dim))


def copy_variable(src_var, dst: Dataset, dim_slices: Dict[str, slice]) -> None:
    fill_value = getattr(src_var, "_FillValue", None)
    create_kwargs = {}
    if fill_value is not None:
        create_kwargs["fill_value"] = fill_value

    dst_var = dst.createVariable(src_var.name, src_var.datatype, src_var.dimensions, **create_kwargs)
    attrs = {attr: src_var.getncattr(attr) for attr in src_var.ncattrs() if attr != "_FillValue"}
    dst_var.setncatts(attrs)

    indexer = []
    for dim_name in src_var.dimensions:
        if dim_name in dim_slices:
            indexer.append(dim_slices[dim_name])
        else:
            indexer.append(slice(None))

    data = src_var[tuple(indexer)]
    dst_var[:] = data


def main() -> None:
    args = parse_args()
    ensure_parent_dir(args.output_nc)

    with Dataset(args.input_nc, "r") as src:
        lat_name, lon_name, lat_data, lon_data = get_coord_info(src, args.lat_var, args.lon_var)
        lat_dims = src.variables[lat_name].dimensions
        lon_dims = src.variables[lon_name].dimensions

        dim_slices, debug_ranges = build_subset_indexers(
            lat_data=lat_data,
            lon_data=normalize_longitudes(lon_data),
            lat_dims=lat_dims,
            lon_dims=lon_dims,
            lat_min=min(args.lat_min, args.lat_max),
            lat_max=max(args.lat_min, args.lat_max),
            lon_min=min(args.lon_min, args.lon_max),
            lon_max=max(args.lon_min, args.lon_max),
        )

        with Dataset(args.output_nc, "w", format=src.file_format) as dst:
            copy_global_attributes(src, dst)
            create_dimensions(src, dst, dim_slices)

            for var_name, src_var in src.variables.items():
                copy_variable(src_var, dst, dim_slices)

    print("=== ĐÃ TẠO FILE SUBSET ===")
    print(f"Input : {args.input_nc}")
    print(f"Output: {args.output_nc}")
    print(f"lat var: {lat_name}, lon var: {lon_name}")
    print(f"Dim slices: {debug_ranges}")


if __name__ == "__main__":
    main()