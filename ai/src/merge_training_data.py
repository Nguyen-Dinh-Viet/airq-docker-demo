#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Merge AQI hourly with model forecast by branch.")
    parser.add_argument("--model_name", required=True, choices=["SILAM", "CMAQ"])
    parser.add_argument("--aqi_hourly_csv", default="/app/data/processed/aqi_hourly.csv")
    parser.add_argument("--silam_csv", default="/app/data/processed/silam_station_hourly.csv")
    parser.add_argument("--cmaq_csv", default="/app/data/processed/cmaq_station_hourly.csv")
    parser.add_argument("--output_dir", default="/app/data/processed")
    return parser.parse_args()


def ensure_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def read_csv_checked(path: str) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {path}")
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"File rỗng: {path}")
    return df


def normalize_datetime_col(df: pd.DataFrame, col: str = "datetime") -> pd.DataFrame:
    df = df.copy()
    if col not in df.columns:
        raise ValueError(f"Thiếu cột thời gian: {col}")
    df[col] = pd.to_datetime(df[col], errors="coerce")
    if df[col].isna().any():
        bad_rows = df.loc[df[col].isna()].head(5)
        raise ValueError(f"Lỗi parse datetime ở cột {col}. Ví dụ lỗi:\n{bad_rows}")
    return df


def main() -> None:
    args = parse_args()
    ensure_dir(args.output_dir)

    aqi_df = read_csv_checked(args.aqi_hourly_csv)
    aqi_df = normalize_datetime_col(aqi_df, "datetime")

    required_aqi_cols = {"station_id", "station_name", "datetime", "aqi_vn", "pm10_obs", "pm25_obs"}
    missing_aqi = required_aqi_cols - set(aqi_df.columns)
    if missing_aqi:
        raise ValueError(f"Thiếu cột trong AQI hourly: {sorted(missing_aqi)}")

    if args.model_name == "SILAM":
        model_df = read_csv_checked(args.silam_csv)
        model_df = normalize_datetime_col(model_df, "datetime")

        required_model_cols = {"station_id", "station_name", "datetime", "silam_pm25_raw"}
        missing_model = required_model_cols - set(model_df.columns)
        if missing_model:
            raise ValueError(f"Thiếu cột trong SILAM hourly: {sorted(missing_model)}")

        merged = aqi_df.merge(
            model_df,
            on=["station_id", "station_name", "datetime"],
            how="inner",
        )

        out_path = f"{args.output_dir}/merged_training_hourly_silam.csv"

    else:
        model_df = read_csv_checked(args.cmaq_csv)
        model_df = normalize_datetime_col(model_df, "datetime")

        required_model_cols = {"station_id", "station_name", "datetime", "cmaq_rh", "cmaq_ta", "cmaq_pres"}
        missing_model = required_model_cols - set(model_df.columns)
        if missing_model:
            raise ValueError(f"Thiếu cột trong CMAQ hourly: {sorted(missing_model)}")

        merged = aqi_df.merge(
            model_df,
            on=["station_id", "station_name", "datetime"],
            how="inner",
        )

        out_path = f"{args.output_dir}/merged_training_hourly_cmaq.csv"

    merged = merged.sort_values(["station_id", "datetime"]).reset_index(drop=True)
    merged.to_csv(out_path, index=False)

    print(f"=== MERGE {args.model_name} DONE ===")
    print(f"Output: {out_path}")
    print(f"Rows  : {len(merged):,}")

    if merged.empty:
        print("Cảnh báo: merged dataset đang rỗng.")
    else:
        print(merged.groupby("station_id")["datetime"].agg(["min", "max", "count"]).to_string())


if __name__ == "__main__":
    main()