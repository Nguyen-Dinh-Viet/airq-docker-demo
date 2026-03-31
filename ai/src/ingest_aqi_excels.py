#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List

import pandas as pd


STATION_NAME_MAP: Dict[str, Dict[str, str]] = {
    "556 nguyen van cu": {
        "station_id": "HN_NVC",
        "station_name": "556 Nguyễn Văn Cừ",
    },
    "cong vien nhan chinh": {
        "station_id": "HN_NC",
        "station_name": "Công viên Nhân Chính",
    },
    "so 1 duong giai phong": {
        "station_id": "HN_GP",
        "station_name": "Đường Giải Phóng",
    },
    "so 1 đường giải phóng": {
        "station_id": "HN_GP",
        "station_name": "Đường Giải Phóng",
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest AQI Excel files to processed CSV.")
    parser.add_argument("--hourly_dir", default="/app/data/raw/aqi/hourly")
    parser.add_argument("--daily_dir", default="/app/data/raw/aqi/daily")
    parser.add_argument("--output_hourly_csv", default="/app/data/processed/aqi_hourly.csv")
    parser.add_argument("--output_daily_csv", default="/app/data/processed/aqi_daily.csv")
    return parser.parse_args()


def ensure_parent(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def normalize_text(s: str) -> str:
    s = str(s).strip().lower()

    replacements = {
        "đ": "d",
        "à": "a", "á": "a", "ạ": "a", "ả": "a", "ã": "a",
        "â": "a", "ầ": "a", "ấ": "a", "ậ": "a", "ẩ": "a", "ẫ": "a",
        "ă": "a", "ằ": "a", "ắ": "a", "ặ": "a", "ẳ": "a", "ẵ": "a",
        "è": "e", "é": "e", "ẹ": "e", "ẻ": "e", "ẽ": "e",
        "ê": "e", "ề": "e", "ế": "e", "ệ": "e", "ể": "e", "ễ": "e",
        "ì": "i", "í": "i", "ị": "i", "ỉ": "i", "ĩ": "i",
        "ò": "o", "ó": "o", "ọ": "o", "ỏ": "o", "õ": "o",
        "ô": "o", "ồ": "o", "ố": "o", "ộ": "o", "ổ": "o", "ỗ": "o",
        "ơ": "o", "ờ": "o", "ớ": "o", "ợ": "o", "ở": "o", "ỡ": "o",
        "ù": "u", "ú": "u", "ụ": "u", "ủ": "u", "ũ": "u",
        "ư": "u", "ừ": "u", "ứ": "u", "ự": "u", "ử": "u", "ữ": "u",
        "ỳ": "y", "ý": "y", "ỵ": "y", "ỷ": "y", "ỹ": "y",
    }

    for k, v in replacements.items():
        s = s.replace(k, v)

    s = " ".join(s.replace("_", " ").split())
    return s


def infer_station_from_filename(path: str) -> Dict[str, str]:
    file_name = Path(path).stem
    norm = normalize_text(file_name)

    for key, value in STATION_NAME_MAP.items():
        if key in norm:
            return value

    raise ValueError(f"Không nhận diện được trạm từ tên file: {path}")


def list_excel_files(folder: str) -> List[str]:
    paths = []
    for p in sorted(Path(folder).glob("*.xlsx")):
        if "zone.identifier" in p.name.lower():
            continue
        paths.append(str(p))
    return paths


def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    rename_map = {
        "Datetime": "datetime",
        "VN_AQI": "aqi_vn",
        "VN_AQI ": "aqi_vn",
        "PM-10": "pm10_obs",
        "PM-2-5": "pm25_obs",
    }

    df = df.rename(columns=rename_map)

    expected = {"datetime", "aqi_vn", "pm10_obs", "pm25_obs"}
    missing = expected - set(df.columns)
    if missing:
        raise ValueError(f"Thiếu cột bắt buộc: {sorted(missing)}")

    return df[["datetime", "aqi_vn", "pm10_obs", "pm25_obs"]].copy()


def read_aqi_excel(path: str, is_daily: bool) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name="Data")
    df = standardize_columns(df)

    df["datetime"] = pd.to_datetime(df["datetime"], dayfirst=True, errors="coerce")
    if df["datetime"].isna().any():
        bad_rows = df.loc[df["datetime"].isna()].head(5)
        raise ValueError(f"Lỗi parse datetime ở file {path}.\nVí dụ lỗi:\n{bad_rows}")

    for col in ["aqi_vn", "pm10_obs", "pm25_obs"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    station_info = infer_station_from_filename(path)
    df["station_id"] = station_info["station_id"]
    df["station_name"] = station_info["station_name"]
    df["source_file"] = Path(path).name

    if is_daily:
        df["date"] = df["datetime"].dt.date.astype(str)
        df = df[["station_id", "station_name", "date", "aqi_vn", "pm10_obs", "pm25_obs", "source_file"]]
        df = df.sort_values(["station_id", "date"]).reset_index(drop=True)
    else:
        df = df[["station_id", "station_name", "datetime", "aqi_vn", "pm10_obs", "pm25_obs", "source_file"]]
        df = df.sort_values(["station_id", "datetime"]).reset_index(drop=True)

    return df


def ingest_folder(folder: str, is_daily: bool) -> pd.DataFrame:
    files = list_excel_files(folder)
    if not files:
        raise ValueError(f"Không tìm thấy file Excel trong thư mục: {folder}")

    frames = []
    for f in files:
        frames.append(read_aqi_excel(f, is_daily=is_daily))

    out = pd.concat(frames, ignore_index=True)
    out = out.drop_duplicates().reset_index(drop=True)
    return out


def main() -> None:
    args = parse_args()

    ensure_parent(args.output_hourly_csv)
    ensure_parent(args.output_daily_csv)

    hourly_df = ingest_folder(args.hourly_dir, is_daily=False)
    daily_df = ingest_folder(args.daily_dir, is_daily=True)

    hourly_df.to_csv(args.output_hourly_csv, index=False)
    daily_df.to_csv(args.output_daily_csv, index=False)

    print("=== INGEST AQI DONE ===")
    print(f"Hourly rows: {len(hourly_df):,} -> {args.output_hourly_csv}")
    print(f"Daily rows : {len(daily_df):,} -> {args.output_daily_csv}")

    print("Hourly coverage:")
    print(hourly_df.groupby("station_id")["datetime"].agg(["min", "max", "count"]).to_string())

    print("Daily coverage:")
    print(daily_df.groupby("station_id")["date"].agg(["min", "max", "count"]).to_string())


if __name__ == "__main__":
    main()