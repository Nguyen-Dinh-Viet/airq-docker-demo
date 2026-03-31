#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render Hanoi heatmap from corrected forecast.")
    parser.add_argument("--stations_csv", default="/app/data/raw/stations_hanoi.csv")
    parser.add_argument("--input_csv", required=True)
    parser.add_argument("--model_name", required=True, choices=["SILAM", "CMAQ"])
    parser.add_argument("--resolution", required=True, choices=["hourly", "daily"])
    parser.add_argument("--output_dir", default="/app/outputs/maps")
    parser.add_argument("--grid_km", type=float, default=1.5)
    return parser.parse_args()


def ensure_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def build_grid_from_station_extent(stations_df: pd.DataFrame, grid_km: float) -> Tuple[np.ndarray, np.ndarray]:
    lat_min = stations_df["lat"].min() - 0.10
    lat_max = stations_df["lat"].max() + 0.10
    lon_min = stations_df["lon"].min() - 0.10
    lon_max = stations_df["lon"].max() + 0.10

    mean_lat = (lat_min + lat_max) / 2.0
    lat_step = grid_km / 111.0
    lon_step = grid_km / (111.0 * math.cos(math.radians(mean_lat)))

    lats = np.arange(lat_min, lat_max + lat_step, lat_step)
    lons = np.arange(lon_min, lon_max + lon_step, lon_step)
    return lats, lons


def idw_interpolate(station_lats, station_lons, station_vals, grid_lats, grid_lons, power=2.0):
    lat_mesh, lon_mesh = np.meshgrid(grid_lats, grid_lons, indexing="ij")
    grid_points = np.column_stack([lat_mesh.ravel(), lon_mesh.ravel()])
    station_points = np.column_stack([station_lats, station_lons])

    diff = grid_points[:, None, :] - station_points[None, :, :]
    dist = np.sqrt((diff[:, :, 0] ** 2) + (diff[:, :, 1] ** 2))
    dist = np.where(dist < 1e-12, 1e-12, dist)

    weights = 1.0 / np.power(dist, power)
    pred = np.sum(weights * station_vals[None, :], axis=1) / np.sum(weights, axis=1)
    return pred.reshape(len(grid_lats), len(grid_lons))


def export_png(grid_lats, grid_lons, grid_vals, title, out_png):
    lat_mesh, lon_mesh = np.meshgrid(grid_lats, grid_lons, indexing="ij")
    fig, ax = plt.subplots(figsize=(8, 7))
    sc = ax.scatter(lon_mesh.ravel(), lat_mesh.ravel(), c=grid_vals.ravel(), cmap="inferno", s=18, marker="s")
    cbar = plt.colorbar(sc, ax=ax)
    cbar.set_label("PM2.5 đã hiệu chỉnh (µg/m³)")
    ax.set_title(title)
    ax.set_xlabel("Kinh độ")
    ax.set_ylabel("Vĩ độ")
    ax.grid(alpha=0.2)
    plt.tight_layout()
    plt.savefig(out_png, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    args = parse_args()
    ensure_dir(args.output_dir)

    stations_df = pd.read_csv(args.stations_csv)
    pred_df = pd.read_csv(args.input_csv)

    stations_df = stations_df[["station_id", "station_name", "display_name", "lat", "lon"]].copy()
    pred_df = pred_df.merge(stations_df, on="station_id", how="left")

    if pred_df[["lat", "lon"]].isna().any().any():
        raise ValueError("Thiếu lat/lon cho một số station_id trong prediction.")

    grid_lats, grid_lons = build_grid_from_station_extent(stations_df, args.grid_km)

    if args.resolution == "hourly":
        pred_df["time_key"] = pd.to_datetime(pred_df["datetime"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    else:
        pred_df["time_key"] = pred_df["date"].astype(str)

    records = []
    unique_time_keys = sorted(pred_df["time_key"].dropna().unique().tolist())

    latest_key = unique_time_keys[-1] if unique_time_keys else None
    latest_grid = None

    for time_key, frame_df in pred_df.groupby("time_key"):
        frame_df = frame_df.dropna(subset=["pm25_corrected", "lat", "lon"])
        if frame_df.empty:
            continue

        grid_vals = idw_interpolate(
            frame_df["lat"].to_numpy(dtype=float),
            frame_df["lon"].to_numpy(dtype=float),
            frame_df["pm25_corrected"].to_numpy(dtype=float),
            grid_lats,
            grid_lons,
            power=2.0,
        )

        if time_key == latest_key:
            latest_grid = grid_vals

        for i, lat in enumerate(grid_lats):
            for j, lon in enumerate(grid_lons):
                records.append(
                    {
                        "model_name": args.model_name,
                        "resolution": args.resolution,
                        "time_key": time_key,
                        "lat": float(lat),
                        "lon": float(lon),
                        "pm25_corrected": float(grid_vals[i, j]),
                    }
                )

    slug = args.model_name.lower()

    out_json = f"{args.output_dir}/grid_{args.resolution}_{slug}.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False)

    if latest_grid is not None and latest_key is not None:
        out_png = f"{args.output_dir}/heatmap_latest_{args.resolution}_{slug}.png"
        title = f"Hà Nội - PM2.5 corrected ({args.model_name}, {args.resolution}) - {latest_key}"
        export_png(grid_lats, grid_lons, latest_grid, title, out_png)

    print("=== RENDER MAP DONE ===")
    print(f"JSON: {out_json}")
    if latest_grid is not None:
        print(f"PNG : {out_png}")


if __name__ == "__main__":
    main()