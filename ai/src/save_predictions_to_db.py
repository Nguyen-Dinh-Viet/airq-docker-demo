#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text


DATA_ROOT = Path("/app/data")
OUTPUT_ROOT = Path("/app/outputs")


def build_db_url() -> str:
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST", "db")
    port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME")
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db_name}"


def safe_read_csv(path: Path) -> pd.DataFrame | None:
    if not path.exists() or path.stat().st_size == 0:
        return None
    try:
        return pd.read_csv(path)
    except Exception:
        return None


def truncate_table(engine, table_name: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(f'TRUNCATE TABLE "{table_name}" RESTART IDENTITY'))


def load_table(engine, table_name: str, df: pd.DataFrame | None, truncate: bool = False) -> None:
    if df is None or df.empty:
        print(f"Skip empty table: {table_name}")
        return

    if truncate:
        truncate_table(engine, table_name)

    df.to_sql(table_name, engine, if_exists="append", index=False)
    print(f"Loaded {len(df):,} rows into {table_name}")


def pick_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            out[col] = None
    return out[columns].copy()


def normalize_stations(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    cols = ["station_id", "station_name", "display_name", "lat", "lon", "city"]
    return pick_columns(df, cols)


def normalize_aqi_hourly(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    out = pick_columns(
        df,
        ["station_id", "station_name", "datetime", "aqi_vn", "pm10_obs", "pm25_obs", "source_file"],
    )
    out["datetime"] = pd.to_datetime(out["datetime"], errors="coerce")
    return out


def normalize_aqi_daily(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    out = pick_columns(
        df,
        ["station_id", "station_name", "date", "aqi_vn", "pm10_obs", "pm25_obs", "source_file"],
    )
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.date
    return out


def normalize_silam_forecast(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    out = df.copy()
    out = out.rename(
        columns={
            "silam_pm25_raw": "pm25_raw",
            "silam_pm10_raw": "pm10_raw",
        }
    )

    out["rh_model"] = None
    out["ta_model"] = None
    out["pres_model"] = None

    out = pick_columns(
        out,
        [
            "model_name",
            "station_id",
            "station_name",
            "datetime",
            "pm25_raw",
            "pm10_raw",
            "rh_model",
            "ta_model",
            "pres_model",
            "grid_lat",
            "grid_lon",
            "source_file",
        ],
    )
    out["datetime"] = pd.to_datetime(out["datetime"], errors="coerce")
    return out


def normalize_cmaq_forecast(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    out = df.copy()
    out = out.rename(
        columns={
            "cmaq_rh": "rh_model",
            "cmaq_ta": "ta_model",
            "cmaq_pres": "pres_model",
            "cmaq_pm25_raw": "pm25_raw",
        }
    )

    out["pm10_raw"] = None
    out["grid_lat"] = None
    out["grid_lon"] = None

    out = pick_columns(
        out,
        [
            "model_name",
            "station_id",
            "station_name",
            "datetime",
            "pm25_raw",
            "pm10_raw",
            "rh_model",
            "ta_model",
            "pres_model",
            "grid_lat",
            "grid_lon",
            "source_file",
        ],
    )
    out["datetime"] = pd.to_datetime(out["datetime"], errors="coerce")
    return out


def normalize_prediction_hourly(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    # CHỈ GIỮ các cột đúng với schema ai_predictions_hourly
    out = pick_columns(
        df,
        [
            "model_name",
            "station_id",
            "datetime",
            "aqi_vn",
            "pm10_obs",
            "pm25_obs",
            "pm25_raw",
            "pm25_corrected",
        ],
    )
    out["datetime"] = pd.to_datetime(out["datetime"], errors="coerce")
    return out


def normalize_prediction_daily(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None

    # CHỈ GIỮ các cột đúng với schema ai_predictions_daily
    out = pick_columns(
        df,
        [
            "model_name",
            "station_id",
            "date",
            "aqi_vn",
            "pm10_obs",
            "pm25_obs",
            "pm25_raw",
            "pm25_corrected",
        ],
    )
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.date
    return out


def main() -> None:
    engine = create_engine(build_db_url(), pool_pre_ping=True)

    stations = normalize_stations(safe_read_csv(DATA_ROOT / "raw" / "stations_hanoi.csv"))
    aqi_hourly = normalize_aqi_hourly(safe_read_csv(DATA_ROOT / "processed" / "aqi_hourly.csv"))
    aqi_daily = normalize_aqi_daily(safe_read_csv(DATA_ROOT / "processed" / "aqi_daily.csv"))

    silam_hourly = normalize_silam_forecast(safe_read_csv(DATA_ROOT / "processed" / "silam_station_hourly.csv"))
    cmaq_hourly = normalize_cmaq_forecast(safe_read_csv(DATA_ROOT / "processed" / "cmaq_station_hourly.csv"))

    pred_hourly_silam = normalize_prediction_hourly(safe_read_csv(OUTPUT_ROOT / "corrected_forecast_hourly_silam.csv"))
    pred_daily_silam = normalize_prediction_daily(safe_read_csv(OUTPUT_ROOT / "corrected_forecast_daily_silam.csv"))

    pred_hourly_cmaq = normalize_prediction_hourly(safe_read_csv(OUTPUT_ROOT / "corrected_forecast_hourly_cmaq.csv"))
    pred_daily_cmaq = normalize_prediction_daily(safe_read_csv(OUTPUT_ROOT / "corrected_forecast_daily_cmaq.csv"))

    # 1) stations
    load_table(engine, "stations", stations, truncate=True)

    # 2) AQI
    load_table(engine, "aqi_hourly", aqi_hourly, truncate=True)
    load_table(engine, "aqi_daily", aqi_daily, truncate=True)

    # 3) model forecast
    model_frames = []
    if silam_hourly is not None and not silam_hourly.empty:
        model_frames.append(silam_hourly)
    if cmaq_hourly is not None and not cmaq_hourly.empty:
        model_frames.append(cmaq_hourly)

    if model_frames:
        model_forecast = pd.concat(model_frames, ignore_index=True)
        load_table(engine, "model_forecast_hourly", model_forecast, truncate=True)
    else:
        print("Skip empty table: model_forecast_hourly")

    # 4) predictions
    load_table(engine, "ai_predictions_hourly", pred_hourly_silam, truncate=True)
    load_table(engine, "ai_predictions_daily", pred_daily_silam, truncate=True)

    if pred_hourly_cmaq is not None and not pred_hourly_cmaq.empty:
        load_table(engine, "ai_predictions_hourly", pred_hourly_cmaq, truncate=False)

    if pred_daily_cmaq is not None and not pred_daily_cmaq.empty:
        load_table(engine, "ai_predictions_daily", pred_daily_cmaq, truncate=False)

    print("=== SAVE TO DB DONE ===")


if __name__ == "__main__":
    main()