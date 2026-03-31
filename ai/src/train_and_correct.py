#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import List, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train PM2.5 correction model from merged hourly data.")
    parser.add_argument("--input_csv", required=True)
    parser.add_argument("--model_name", required=True, choices=["SILAM", "CMAQ"])
    parser.add_argument("--output_dir", default="/app/outputs")
    parser.add_argument("--valid_ratio", type=float, default=0.2)
    parser.add_argument("--min_rows", type=int, default=30)
    parser.add_argument("--target_col", default="pm25_obs")
    return parser.parse_args()


def ensure_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def unique_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def add_time_features(df: pd.DataFrame, time_col: str) -> pd.DataFrame:
    df = df.copy()
    dt = pd.to_datetime(df[time_col])

    df["hour"] = dt.dt.hour
    df["day"] = dt.dt.day
    df["month"] = dt.dt.month
    df["dayofweek"] = dt.dt.dayofweek

    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24.0)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24.0)

    return df


def add_group_lag_features(
    df: pd.DataFrame,
    station_col: str,
    time_col: str,
    col: str,
    lags=(1, 3, 6, 12),
) -> pd.DataFrame:
    df = df.copy()
    df = df.sort_values([station_col, time_col]).reset_index(drop=True)

    group = df.groupby(station_col, group_keys=False)
    for lag in lags:
        df[f"{col}_lag_{lag}"] = group[col].shift(lag)

    return df


def add_group_roll_features(
    df: pd.DataFrame,
    station_col: str,
    time_col: str,
    col: str,
    windows=(3, 6, 12),
) -> pd.DataFrame:
    df = df.copy()
    df = df.sort_values([station_col, time_col]).reset_index(drop=True)

    shifted = df.groupby(station_col)[col].shift(1)

    for win in windows:
        df[f"{col}_rollmean_{win}"] = (
            shifted.groupby(df[station_col])
            .rolling(win, min_periods=1)
            .mean()
            .reset_index(level=0, drop=True)
        )

        df[f"{col}_rollstd_{win}"] = (
            shifted.groupby(df[station_col])
            .rolling(win, min_periods=1)
            .std()
            .reset_index(level=0, drop=True)
        )

    return df


def time_split(df: pd.DataFrame, time_col: str, valid_ratio: float) -> Tuple[pd.DataFrame, pd.DataFrame]:
    df = df.sort_values(time_col).reset_index(drop=True)
    split_idx = int(len(df) * (1 - valid_ratio))
    split_idx = max(1, min(split_idx, len(df) - 1))

    train_df = df.iloc[:split_idx].copy()
    valid_df = df.iloc[split_idx:].copy()
    return train_df, valid_df


def train_model(X_train: pd.DataFrame, y_train: pd.Series) -> XGBRegressor:
    model = XGBRegressor(
        booster="gblinear",
        n_estimators=150,
        learning_rate=0.05,
        objective="reg:squarederror",
        reg_alpha=0.1,
        reg_lambda=1.0,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)
    return model


def evaluate(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)

    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mae = float(mean_absolute_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))

    eps = 1e-6
    mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(np.abs(y_true), eps))) * 100.0)
    smape = float(
        np.mean(
            2.0 * np.abs(y_pred - y_true) / np.maximum(np.abs(y_true) + np.abs(y_pred), eps)
        ) * 100.0
    )

    mbe = float(np.mean(y_pred - y_true))

    pearson_r = None
    if len(y_true) > 1:
        corr_matrix = np.corrcoef(y_true, y_pred)
        if corr_matrix.shape == (2, 2) and not np.isnan(corr_matrix[0, 1]):
            pearson_r = float(corr_matrix[0, 1])

    return {
        "RMSE": rmse,
        "MAE": mae,
        "R2": r2,
        "MAPE_percent": mape,
        "sMAPE_percent": smape,
        "MBE": mbe,
        "Pearson_r": pearson_r,
    }

def compute_improvement(raw_metrics: dict | None, corrected_metrics: dict) -> dict | None:
    if not raw_metrics:
        return None

    def lower_is_better(raw_val, corr_val):
        if raw_val is None or corr_val is None:
            return None
        if abs(raw_val) < 1e-12:
            return None
        return float((raw_val - corr_val) / abs(raw_val) * 100.0)

    def higher_is_better(raw_val, corr_val):
        if raw_val is None or corr_val is None:
            return None
        denom = max(abs(raw_val), 1e-12)
        return float((corr_val - raw_val) / denom * 100.0)

    return {
        "RMSE_improvement_percent": lower_is_better(raw_metrics.get("RMSE"), corrected_metrics.get("RMSE")),
        "MAE_improvement_percent": lower_is_better(raw_metrics.get("MAE"), corrected_metrics.get("MAE")),
        "MAPE_improvement_percent": lower_is_better(raw_metrics.get("MAPE_percent"), corrected_metrics.get("MAPE_percent")),
        "sMAPE_improvement_percent": lower_is_better(raw_metrics.get("sMAPE_percent"), corrected_metrics.get("sMAPE_percent")),
        "R2_improvement_percent": higher_is_better(raw_metrics.get("R2"), corrected_metrics.get("R2")),
        "Pearson_r_improvement_percent": higher_is_better(raw_metrics.get("Pearson_r"), corrected_metrics.get("Pearson_r")),
    }


def build_model_commentary(model_name: str, raw_metrics: dict | None, corrected_metrics: dict, improvement: dict | None) -> list[str]:
    comments = []

    if raw_metrics is None:
        comments.append(
            f"Nhánh {model_name} chưa có đủ metric dự báo thô để so sánh trực tiếp với mô hình AI."
        )
        return comments

    rmse_gain = improvement.get("RMSE_improvement_percent") if improvement else None
    mae_gain = improvement.get("MAE_improvement_percent") if improvement else None
    r2_gain = improvement.get("R2_improvement_percent") if improvement else None
    mbe = corrected_metrics.get("MBE")

    if rmse_gain is not None:
        if rmse_gain > 0:
            comments.append(
                f"RMSE của mô hình AI tốt hơn dự báo thô {model_name} khoảng {rmse_gain:.2f}%."
            )
        elif rmse_gain < 0:
            comments.append(
                f"RMSE của mô hình AI chưa cải thiện so với dự báo thô {model_name}; đang giảm {-rmse_gain:.2f}% về chất lượng theo RMSE."
            )
        else:
            comments.append(
                f"RMSE của mô hình AI gần như không thay đổi so với dự báo thô {model_name}."
            )

    if mae_gain is not None:
        if mae_gain > 0:
            comments.append(
                f"MAE giảm khoảng {mae_gain:.2f}%, cho thấy sai số tuyệt đối trung bình đã được thu hẹp."
            )
        elif mae_gain < 0:
            comments.append(
                f"MAE chưa giảm, cần xem lại feature hoặc phạm vi thời gian train của nhánh {model_name}."
            )

    if r2_gain is not None:
        if r2_gain > 0:
            comments.append(
                f"R² tăng khoảng {r2_gain:.2f}%, nghĩa là mô hình AI giải thích biến thiên PM2.5 tốt hơn dự báo thô."
            )
        elif r2_gain < 0:
            comments.append(
                f"R² chưa được cải thiện, mô hình AI vẫn chưa tận dụng tốt toàn bộ tín hiệu đầu vào của nhánh {model_name}."
            )

    if mbe is not None:
        if mbe > 2:
            comments.append("MBE dương khá rõ, mô hình AI đang có xu hướng dự báo cao hơn thực tế.")
        elif mbe < -2:
            comments.append("MBE âm khá rõ, mô hình AI đang có xu hướng dự báo thấp hơn thực tế.")
        else:
            comments.append("MBE nhỏ, thiên lệch trung bình của mô hình AI đang ở mức chấp nhận được.")

    return comments


def build_feature_table(df: pd.DataFrame, target_col: str) -> Tuple[pd.DataFrame, List[str], str | None]:
    df = df.copy()

    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
    df = df.dropna(subset=["station_id", "datetime", target_col]).reset_index(drop=True)

    # Lưu sẵn station_id gốc trước khi one-hot
    df["station_id_original"] = df["station_id"].astype(str)

    df = add_time_features(df, "datetime")
    df = add_group_lag_features(df, "station_id", "datetime", target_col, lags=(1, 3, 6, 12))
    df = add_group_roll_features(df, "station_id", "datetime", target_col, windows=(3, 6, 12))

    if "aqi_vn" in df.columns:
        df = add_group_lag_features(df, "station_id", "datetime", "aqi_vn", lags=(1, 3))

    if "pm10_obs" in df.columns:
        df = add_group_lag_features(df, "station_id", "datetime", "pm10_obs", lags=(1, 3, 6))

    raw_pm25_col = None
    for candidate in ["silam_pm25_raw", "cmaq_pm25_raw", "cmaq_pm25_proxy", "pm25_raw"]:
        if candidate in df.columns:
            raw_pm25_col = candidate
            break

    feature_cols: List[str] = []

    time_features = [
        "hour",
        "day",
        "month",
        "dayofweek",
        "hour_sin",
        "hour_cos",
    ]
    feature_cols += [c for c in time_features if c in df.columns]

    common_features = [
        "aqi_vn",
        "pm10_obs",
        "grid_lat",
        "grid_lon",
        "silam_pm25_raw",
        "silam_pm10_raw",
        "silam_aqi_raw",
        "cmaq_rh",
        "cmaq_ta",
        "cmaq_pres",
    ]
    feature_cols += [c for c in common_features if c in df.columns]

    lag_features = [
        f"{target_col}_lag_1",
        f"{target_col}_lag_3",
        f"{target_col}_lag_6",
        f"{target_col}_lag_12",
        f"{target_col}_rollmean_3",
        f"{target_col}_rollmean_6",
        f"{target_col}_rollmean_12",
        f"{target_col}_rollstd_3",
        f"{target_col}_rollstd_6",
        f"{target_col}_rollstd_12",
        "aqi_vn_lag_1",
        "aqi_vn_lag_3",
        "pm10_obs_lag_1",
        "pm10_obs_lag_3",
        "pm10_obs_lag_6",
    ]
    feature_cols += [c for c in lag_features if c in df.columns]

    # Dùng prefix khác để tránh đụng với station_name
    df = pd.get_dummies(df, columns=["station_id"], prefix="stn", drop_first=False)
    station_dummy_cols = [c for c in df.columns if c.startswith("stn_")]
    feature_cols += station_dummy_cols

    feature_cols = unique_preserve_order(feature_cols)

    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.dropna(subset=[target_col] + feature_cols).reset_index(drop=True)

    return df, feature_cols, raw_pm25_col


def main() -> None:
    args = parse_args()
    ensure_dir(args.output_dir)

    input_df = pd.read_csv(args.input_csv)
    dataset, feature_cols, raw_pm25_col = build_feature_table(input_df, args.target_col)

    if len(dataset) < args.min_rows:
        raise ValueError(
            f"Dữ liệu hợp lệ sau feature engineering quá ít: {len(dataset)} < {args.min_rows}"
        )

    train_df, valid_df = time_split(dataset, "datetime", args.valid_ratio)

    feature_cols = unique_preserve_order([c for c in feature_cols if c in train_df.columns])

    X_train = train_df[feature_cols].copy()
    X_valid = valid_df[feature_cols].copy()

    X_train = X_train.loc[:, ~X_train.columns.duplicated()].copy()
    X_valid = X_valid.loc[:, ~X_valid.columns.duplicated()].copy()

    y_train = train_df[args.target_col]
    y_valid = valid_df[args.target_col]

    model = train_model(X_train, y_train)
    valid_pred = np.clip(model.predict(X_valid), 0, None)

    metrics_corrected = evaluate(y_valid.values, valid_pred)

    metrics_raw = None
    if raw_pm25_col is not None and raw_pm25_col in valid_df.columns:
        metrics_raw = evaluate(y_valid.values, valid_df[raw_pm25_col].values)

    improvement_summary = compute_improvement(metrics_raw, metrics_corrected)
    model_commentary = build_model_commentary(
        args.model_name,
        metrics_raw,
        metrics_corrected,
        improvement_summary,
    )   

    slug = args.model_name.lower()

    # Output validation
    valid_out_cols = ["station_id_original", "datetime", args.target_col]
    for c in ["aqi_vn", "pm10_obs", "grid_lat", "grid_lon", raw_pm25_col]:
        if c and c in valid_df.columns and c not in valid_out_cols:
            valid_out_cols.append(c)

    valid_out = valid_df[valid_out_cols].copy()
    valid_out = valid_out.rename(
        columns={
            "station_id_original": "station_id",
            args.target_col: "pm25_obs",
        }
    )

    if raw_pm25_col and raw_pm25_col in valid_out.columns:
        valid_out = valid_out.rename(columns={raw_pm25_col: "pm25_raw"})

    valid_out["pm25_corrected_pred"] = valid_pred
    valid_out["model_name"] = args.model_name
    valid_out.to_csv(f"{args.output_dir}/predicted_validation_{slug}.csv", index=False)

    # Train full
    X_full = dataset[feature_cols].copy()
    X_full = X_full.loc[:, ~X_full.columns.duplicated()].copy()

    final_model = train_model(X_full, dataset[args.target_col])
    full_pred = np.clip(final_model.predict(X_full), 0, None)

    corrected_cols = ["station_id_original", "datetime", args.target_col]
    for c in ["aqi_vn", "pm10_obs", "grid_lat", "grid_lon", raw_pm25_col]:
        if c and c in dataset.columns and c not in corrected_cols:
            corrected_cols.append(c)

    corrected_out = dataset[corrected_cols].copy()
    corrected_out = corrected_out.rename(
        columns={
            "station_id_original": "station_id",
            args.target_col: "pm25_obs",
        }
    )

    if raw_pm25_col and raw_pm25_col in corrected_out.columns:
        corrected_out = corrected_out.rename(columns={raw_pm25_col: "pm25_raw"})
    else:
        corrected_out["pm25_raw"] = np.nan

    corrected_out["pm25_corrected"] = full_pred
    corrected_out["model_name"] = args.model_name

    corrected_out = corrected_out.sort_values(["station_id", "datetime"]).reset_index(drop=True)
    corrected_out.to_csv(f"{args.output_dir}/corrected_forecast_hourly_{slug}.csv", index=False)

    # Aggregate daily
    corrected_out["date"] = pd.to_datetime(corrected_out["datetime"]).dt.date.astype(str)

    agg_cols = {}
    for c in ["aqi_vn", "pm10_obs", "pm25_obs", "pm25_raw", "pm25_corrected"]:
        if c in corrected_out.columns:
            agg_cols[c] = "mean"

    daily_out = (
        corrected_out.groupby(["model_name", "station_id", "date"], as_index=False)
        .agg(agg_cols)
        .sort_values(["station_id", "date"])
        .reset_index(drop=True)
    )

    daily_out.to_csv(f"{args.output_dir}/corrected_forecast_daily_{slug}.csv", index=False)

    report = {
        "model_name": args.model_name,
        "n_samples_total": int(len(dataset)),
        "n_train": int(len(train_df)),
        "n_valid": int(len(valid_df)),
        "n_features": int(len(feature_cols)),
        "features": feature_cols,
        "stations": sorted(corrected_out["station_id"].astype(str).unique().tolist()),
        "time_min": str(corrected_out["datetime"].min()),
        "time_max": str(corrected_out["datetime"].max()),
        "validation_metrics_corrected": metrics_corrected,
        "validation_metrics_raw": metrics_raw,
        "improvement_summary": improvement_summary,
        "model_commentary": model_commentary,
    }

    with open(f"{args.output_dir}/metrics_{slug}.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("=== TRAIN DONE ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()