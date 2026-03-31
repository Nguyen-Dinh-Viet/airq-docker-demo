#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import os
from pathlib import Path

import folium
from folium.plugins import HeatMap
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from streamlit_folium import st_folium


st.set_page_config(
    page_title="AI dự báo chất lượng không khí - Hà Nội",
    page_icon="🌫️",
    layout="wide",
)

OUTPUT_DIR = Path("/app/outputs")
MAP_DIR = OUTPUT_DIR / "maps"
ALERT_DIR = OUTPUT_DIR / "alerts"
ALERT_FILE = ALERT_DIR / "last_alert.json"


def inject_css() -> None:
    st.markdown(
        """
        <style>
        :root {
            --bg-soft: #f5f7fb;
            --card-bg: #ffffff;
            --text-main: #1f2937;
            --text-sub: #6b7280;
            --accent-1: #2563eb;
            --accent-2: #0f766e;
            --accent-3: #d97706;
            --accent-4: #dc2626;
            --border-soft: #e5e7eb;
            --shadow-soft: 0 8px 24px rgba(15, 23, 42, 0.08);
            --radius-lg: 18px;
        }

        .main {
            background: linear-gradient(180deg, #f8fafc 0%, #eef4ff 100%);
        }

        .hero-box {
            background: linear-gradient(135deg, #0f172a 0%, #1d4ed8 55%, #0ea5e9 100%);
            color: white;
            padding: 24px 28px;
            border-radius: 24px;
            box-shadow: var(--shadow-soft);
            margin-bottom: 18px;
        }

        .hero-title {
            font-size: 34px;
            font-weight: 800;
            margin-bottom: 6px;
        }

        .hero-subtitle {
            font-size: 16px;
            opacity: 0.92;
            line-height: 1.6;
        }

        .section-title {
            font-size: 22px;
            font-weight: 800;
            color: var(--text-main);
            margin: 20px 0 10px 0;
        }

        .metric-card {
            background: var(--card-bg);
            border: 1px solid var(--border-soft);
            border-radius: var(--radius-lg);
            padding: 18px 18px 14px 18px;
            box-shadow: var(--shadow-soft);
            min-height: 120px;
        }

        .metric-label {
            color: var(--text-sub);
            font-size: 13px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 8px;
        }

        .metric-value {
            color: var(--text-main);
            font-size: 28px;
            font-weight: 800;
            line-height: 1.1;
        }

        .metric-sub {
            margin-top: 8px;
            color: var(--text-sub);
            font-size: 13px;
            line-height: 1.5;
        }

        .metric-chip {
            display: inline-block;
            margin-top: 10px;
            padding: 6px 10px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 700;
        }

        .chip-good {
            background: rgba(15, 118, 110, 0.12);
            color: #0f766e;
        }

        .chip-bad {
            background: rgba(220, 38, 38, 0.12);
            color: #b91c1c;
        }

        .chip-neutral {
            background: rgba(37, 99, 235, 0.10);
            color: #1d4ed8;
        }

        .panel-box {
            background: white;
            border: 1px solid var(--border-soft);
            border-radius: 20px;
            padding: 18px 20px;
            box-shadow: var(--shadow-soft);
            margin-bottom: 16px;
        }

        .comment-box {
            background: linear-gradient(135deg, rgba(37, 99, 235, 0.08), rgba(14, 165, 233, 0.10));
            border-left: 5px solid #2563eb;
            border-radius: 16px;
            padding: 16px 18px;
            margin-bottom: 12px;
            color: #0f172a;
            line-height: 1.6;
        }

        .subtle-note {
            color: var(--text-sub);
            font-size: 14px;
            line-height: 1.6;
        }

        .back-to-top {
            position: fixed;
            right: 24px;
            bottom: 24px;
            z-index: 9999;
            background: linear-gradient(135deg, #1d4ed8, #0ea5e9);
            color: white !important;
            text-decoration: none !important;
            padding: 12px 16px;
            border-radius: 999px;
            font-weight: 700;
            box-shadow: 0 10px 22px rgba(29, 78, 216, 0.30);
        }

        div[role="radiogroup"] {
            gap: 10px !important;
            background: rgba(255, 255, 255, 0.72);
            border: 1px solid rgba(229, 231, 235, 0.95);
            border-radius: 18px;
            padding: 8px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
            margin-bottom: 18px;
            flex-wrap: wrap !important;
        }

        div[role="radiogroup"] > label {
            margin: 0 !important;
            min-height: 46px;
            border-radius: 14px !important;
            border: 1px solid transparent !important;
            background: transparent !important;
            transition: all 0.22s ease-in-out;
            padding: 0 !important;
            overflow: hidden;
        }

        div[role="radiogroup"] > label:hover {
            background: rgba(37, 99, 235, 0.06) !important;
            border-color: rgba(37, 99, 235, 0.14) !important;
            transform: translateY(-1px);
        }

        div[role="radiogroup"] > label > div {
            padding: 11px 18px !important;
            font-weight: 700 !important;
            font-size: 15px !important;
            color: #475569 !important;
        }

        div[role="radiogroup"] > label[data-baseweb="radio"] input:checked + div {
            background: linear-gradient(135deg, #1d4ed8 0%, #0ea5e9 100%) !important;
            color: white !important;
            border-radius: 14px !important;
            box-shadow: 0 10px 20px rgba(29, 78, 216, 0.22);
        }

        /* Fallback style for some Streamlit/BaseWeb versions */
        div[role="radiogroup"] label:has(input:checked) {
            background: linear-gradient(135deg, #1d4ed8 0%, #0ea5e9 100%) !important;
            border-color: rgba(29, 78, 216, 0.15) !important;
            box-shadow: 0 10px 20px rgba(29, 78, 216, 0.22);
        }

        div[role="radiogroup"] label:has(input:checked) > div {
            color: white !important;
        }

        /* Hide default radio circles */
        div[role="radiogroup"] input[type="radio"] {
            display: none !important;
        }

        /* Small screen tuning */
        @media (max-width: 900px) {
            div[role="radiogroup"] > label > div {
                padding: 10px 14px !important;
                font-size: 14px !important;
            }
        }

        .alert-banner {
            background: linear-gradient(135deg, rgba(255, 247, 237, 0.96), rgba(254, 242, 242, 0.96));
            border: 1px solid rgba(248, 113, 113, 0.22);
            border-left: 6px solid #dc2626;
            border-radius: 20px;
            padding: 18px 20px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
            margin-bottom: 18px;
        }

        .alert-banner-title {
            font-size: 20px;
            font-weight: 800;
            color: #991b1b;
            margin-bottom: 6px;
        }

        .alert-banner-meta {
            font-size: 13px;
            color: #7f1d1d;
            margin-bottom: 10px;
            line-height: 1.5;
        }

        .alert-banner-message {
            font-size: 16px;
            font-weight: 600;
            color: #111827;
            line-height: 1.6;
        }

        /* ===== Segmented controls ===== */
        div[data-baseweb="button-group"] {
            border-radius: 18px !important;
            padding: 6px !important;
            background: rgba(255, 255, 255, 0.82) !important;
            border: 1px solid rgba(229, 231, 235, 0.95) !important;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06) !important;
            gap: 8px !important;
        }

        div[data-baseweb="button-group"] button {
            border-radius: 14px !important;
            border: none !important;
            min-height: 44px !important;
            font-weight: 700 !important;
            font-size: 15px !important;
            color: #475569 !important;
            background: transparent !important;
            transition: all 0.22s ease-in-out;
        }

        div[data-baseweb="button-group"] button:hover {
            background: rgba(37, 99, 235, 0.06) !important;
            transform: translateY(-1px);
        }

        div[data-baseweb="button-group"] button[aria-pressed="true"] {
            background: linear-gradient(135deg, #1d4ed8 0%, #0ea5e9 100%) !important;
            color: white !important;
            box-shadow: 0 10px 22px rgba(29, 78, 216, 0.22) !important;
        }

        div[data-baseweb="button-group"] button[aria-pressed="true"] * {
            color: white !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def build_db_url() -> str:
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST", "db")
    port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME")
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db_name}"


@st.cache_resource
def get_engine():
    return create_engine(build_db_url(), pool_pre_ping=True)


def safe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()
    
@st.cache_data(ttl=3)
def load_last_alert() -> dict:
    if not ALERT_FILE.exists() or ALERT_FILE.stat().st_size == 0:
        return {}

    try:
        with open(ALERT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_last_alert(payload: dict) -> None:
    ALERT_DIR.mkdir(parents=True, exist_ok=True)
    with open(ALERT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def render_alert_banner(alert_payload: dict, stations_df: pd.DataFrame) -> None:
    if not alert_payload:
        return

    station_id = alert_payload.get("station_id", "Tất cả")
    station_name = station_label(stations_df, station_id) if not stations_df.empty else station_id

    model_name = alert_payload.get("model_name", "N/A")
    resolution = alert_payload.get("resolution", "N/A")
    time_key = alert_payload.get("time_key", "N/A")
    message = alert_payload.get("message", "")

    st.markdown(
        f"""
        <div class="alert-banner">
            <div class="alert-banner-title">⚠️ Cảnh báo đang phát</div>
            <div class="alert-banner-meta">
                <b>Mô hình:</b> {model_name} &nbsp;&nbsp;|&nbsp;&nbsp;
                <b>Trạm:</b> {station_name} &nbsp;&nbsp;|&nbsp;&nbsp;
                <b>Chế độ:</b> {resolution} &nbsp;&nbsp;|&nbsp;&nbsp;
                <b>Thời điểm:</b> {time_key}
            </div>
            <div class="alert-banner-message">{message}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data
def load_stations_from_db() -> pd.DataFrame:
    engine = get_engine()
    query = """
        SELECT station_id, station_name, display_name, lat, lon, city
        FROM stations
        ORDER BY station_id
    """
    try:
        df = pd.read_sql(text(query), engine)
        if df.empty:
            return pd.DataFrame(columns=["station_id", "station_name", "display_name", "lat", "lon", "city"])
        return df
    except Exception as e:
        st.warning(f"Không đọc được danh sách trạm từ database: {e}")
        return pd.DataFrame(columns=["station_id", "station_name", "display_name", "lat", "lon", "city"])


@st.cache_data
def load_prediction_files(model_name: str):
    slug = model_name.lower()

    hourly = safe_read_csv(OUTPUT_DIR / f"corrected_forecast_hourly_{slug}.csv")
    daily = safe_read_csv(OUTPUT_DIR / f"corrected_forecast_daily_{slug}.csv")

    metrics_path = OUTPUT_DIR / f"metrics_{slug}.json"
    metrics = {}
    if metrics_path.exists():
        with open(metrics_path, "r", encoding="utf-8") as f:
            metrics = json.load(f)

    if not hourly.empty and "datetime" in hourly.columns:
        hourly["datetime"] = pd.to_datetime(hourly["datetime"], errors="coerce")
        hourly["date"] = hourly["datetime"].dt.date.astype(str)
        hourly["hour"] = hourly["datetime"].dt.hour

    if not daily.empty and "date" in daily.columns:
        daily["date"] = daily["date"].astype(str)

    return hourly, daily, metrics


@st.cache_data
def load_all_model_metrics() -> dict:
    result = {}
    for model_name in ["SILAM", "CMAQ"]:
        metrics_path = OUTPUT_DIR / f"metrics_{model_name.lower()}.json"
        if metrics_path.exists():
            with open(metrics_path, "r", encoding="utf-8") as f:
                result[model_name] = json.load(f)
    return result


@st.cache_data
def load_grid_json(model_name: str, resolution: str) -> pd.DataFrame:
    slug = model_name.lower()
    path = MAP_DIR / f"grid_{resolution}_{slug}.json"

    if not path.exists():
        return pd.DataFrame()

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return pd.DataFrame(data)


def station_label(stations_df: pd.DataFrame, station_id: str) -> str:
    if station_id == "Tất cả":
        return "Tất cả"

    row = stations_df[stations_df["station_id"] == station_id]
    if row.empty:
        return station_id

    display_name = row.iloc[0].get("display_name")
    if pd.notna(display_name) and str(display_name).strip():
        return str(display_name)

    return str(row.iloc[0]["station_name"])


def fmt_number(value, digits: int = 2) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "N/A"
    return f"{value:.{digits}f}"


def chip_class_from_delta(delta) -> str:
    if delta is None or (isinstance(delta, float) and pd.isna(delta)):
        return "chip-neutral"
    if delta > 0:
        return "chip-good"
    if delta < 0:
        return "chip-bad"
    return "chip-neutral"


def render_metric_card(title: str, value: str, subtitle: str = "", chip_text: str = "", chip_class: str = "chip-neutral"):
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{title}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-sub">{subtitle}</div>
            {f'<span class="metric-chip {chip_class}">{chip_text}</span>' if chip_text else ""}
        </div>
        """,
        unsafe_allow_html=True,
    )


def plot_comparison(df: pd.DataFrame, station_choice: str, resolution: str):
    fig, ax = plt.subplots(figsize=(10, 4.8))

    if station_choice != "Tất cả":
        df = df[df["station_id"] == station_choice].copy()
        title_suffix = station_choice
    else:
        title_suffix = "Trung bình các trạm"
        group_key = "datetime" if resolution == "hourly" else "date"
        numeric_cols = [c for c in ["pm25_raw", "pm25_corrected", "pm25_obs", "aqi_vn"] if c in df.columns]
        df = df.groupby(group_key, as_index=False)[numeric_cols].mean()

    x_col = "datetime" if resolution == "hourly" else "date"

    if "pm25_raw" in df.columns:
        ax.plot(df[x_col], df["pm25_raw"], label="PM2.5 thô", linewidth=2.2)

    if "pm25_corrected" in df.columns:
        ax.plot(df[x_col], df["pm25_corrected"], label="PM2.5 sau AI", linewidth=2.4)

    if "pm25_obs" in df.columns:
        ax.plot(df[x_col], df["pm25_obs"], label="PM2.5 quan trắc", linestyle="--", linewidth=2.0)

    ax.set_title(f"So sánh PM2.5 - {title_suffix}")
    ax.set_xlabel("Thời gian")
    ax.set_ylabel("PM2.5 (µg/m³)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.autofmt_xdate()
    plt.tight_layout()
    return fig


def build_map(snapshot_grid: pd.DataFrame, stations_df: pd.DataFrame, station_choice: str, snapshot_pred: pd.DataFrame):
    if stations_df.empty:
        return folium.Map(location=[21.0285, 105.8542], zoom_start=11, tiles="CartoDB positron")

    if station_choice == "Tất cả":
        center_lat = stations_df["lat"].mean()
        center_lon = stations_df["lon"].mean()
        zoom = 11
    else:
        row = stations_df[stations_df["station_id"] == station_choice].iloc[0]
        center_lat = row["lat"]
        center_lon = row["lon"]
        zoom = 13

    m = folium.Map(location=[center_lat, center_lon], zoom_start=zoom, tiles="CartoDB positron")

    if not snapshot_grid.empty:
        heat_data = snapshot_grid[["lat", "lon", "pm25_corrected"]].values.tolist()
        HeatMap(
            heat_data,
            radius=18,
            blur=14,
            max_zoom=14,
            min_opacity=0.45,
        ).add_to(m)

    popup_df = snapshot_pred.copy() if not snapshot_pred.empty else pd.DataFrame()

    for _, row in stations_df.iterrows():
        station_id = row["station_id"]

        popup_text = f"<b>{row['display_name']}</b><br>({row['lat']:.5f}, {row['lon']:.5f})"

        if not popup_df.empty:
            sub = popup_df[popup_df["station_id"] == station_id]
            if not sub.empty:
                latest = sub.iloc[0]
                if "pm25_raw" in latest.index:
                    popup_text += f"<br>PM2.5 thô: {fmt_number(latest.get('pm25_raw'))}"
                if "pm25_corrected" in latest.index:
                    popup_text += f"<br>PM2.5 AI: {fmt_number(latest.get('pm25_corrected'))}"
                if "pm25_obs" in latest.index:
                    popup_text += f"<br>PM2.5 quan trắc: {fmt_number(latest.get('pm25_obs'))}"
                if "aqi_vn" in latest.index:
                    popup_text += f"<br>VN_AQI: {fmt_number(latest.get('aqi_vn'))}"

        color = "red" if station_choice != "Tất cả" and row["station_id"] == station_choice else "blue"

        folium.Marker(
            [row["lat"], row["lon"]],
            popup=popup_text,
            tooltip=row["display_name"],
            icon=folium.Icon(color=color, icon="info-sign"),
        ).add_to(m)

    return m


def build_comparison_table(all_metrics: dict) -> pd.DataFrame:
    rows = []

    for model_name, payload in all_metrics.items():
        payload = payload or {}

        raw = payload.get("validation_metrics_raw") or {}
        corrected = payload.get("validation_metrics_corrected") or {}
        improvement = payload.get("improvement_summary") or {}

        rows.append(
            {
                "Mô hình": model_name,
                "RMSE thô": raw.get("RMSE"),
                "RMSE AI": corrected.get("RMSE"),
                "Cải thiện RMSE (%)": improvement.get("RMSE_improvement_percent"),
                "MAE thô": raw.get("MAE"),
                "MAE AI": corrected.get("MAE"),
                "Cải thiện MAE (%)": improvement.get("MAE_improvement_percent"),
                "R2 thô": raw.get("R2"),
                "R2 AI": corrected.get("R2"),
                "Cải thiện R2 (%)": improvement.get("R2_improvement_percent"),
            }
        )

    return pd.DataFrame(rows)


inject_css()
st.markdown('<div id="top"></div>', unsafe_allow_html=True)

stations_df = load_stations_from_db()
all_metrics = load_all_model_metrics()

current_alert = load_last_alert()

model_options = []
for model_name in ["SILAM", "CMAQ"]:
    path = OUTPUT_DIR / f"corrected_forecast_hourly_{model_name.lower()}.csv"
    if path.exists():
        model_options.append(model_name)

if not model_options:
    st.warning("Chưa có output prediction nào. Hãy kiểm tra service ai.")
    st.stop()

st.markdown(
    """
    <div class="hero-box">
        <div class="hero-title">Dashboard AI dự báo chất lượng không khí - Hà Nội</div>
        <div class="hero-subtitle">
            So sánh dự báo thô của mô hình nền với kết quả sau khi AI hiệu chỉnh,
            theo dõi PM2.5 theo trạm / ngày / giờ và trực quan hóa bản đồ nhiệt tại Hà Nội.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

render_alert_banner(current_alert, stations_df)

model_name = st.sidebar.selectbox("Chọn mô hình", model_options)

hourly_df, daily_df, metrics = load_prediction_files(model_name)

if hourly_df.empty and daily_df.empty:
    st.warning(f"Không có dữ liệu output hợp lệ cho {model_name}.")
    st.stop()

station_options = ["Tất cả"]
if not stations_df.empty:
    station_options += stations_df["station_id"].dropna().astype(str).tolist()

station_choice = st.sidebar.selectbox(
    "Chọn trạm",
    station_options,
    format_func=lambda x: station_label(stations_df, x),
)

resolution = st.sidebar.segmented_control(
    "Chế độ hiển thị",
    ["Theo giờ", "Theo ngày"],
    default="Theo giờ",
    selection_mode="single",
    key="display_mode_segmented",
)

if resolution is None:
    resolution = "Theo giờ"

if resolution == "Theo giờ":
    df = hourly_df.copy()
    if df.empty:
        st.warning("Không có dữ liệu hourly.")
        st.stop()

    available_dates = sorted(df["date"].dropna().unique().tolist())
    selected_date = st.sidebar.selectbox("Chọn ngày", available_dates)

    hours_for_day = sorted(df.loc[df["date"] == selected_date, "hour"].dropna().astype(int).unique().tolist())
    selected_hour = st.sidebar.selectbox("Chọn giờ", hours_for_day)

    snapshot_time_key = f"{selected_date} {int(selected_hour):02d}:00:00"

    chart_df = df[df["date"] == selected_date].copy()
    snapshot_pred = df[(df["date"] == selected_date) & (df["hour"] == selected_hour)].copy()

    grid_df = load_grid_json(model_name, "hourly")
    snapshot_grid = grid_df[grid_df["time_key"] == snapshot_time_key].copy() if not grid_df.empty else pd.DataFrame()

else:
    df = daily_df.copy()
    if df.empty:
        st.warning("Không có dữ liệu daily.")
        st.stop()

    available_dates = sorted(df["date"].dropna().unique().tolist())
    selected_date = st.sidebar.selectbox("Chọn ngày", available_dates)

    snapshot_time_key = selected_date
    chart_df = df.copy()
    snapshot_pred = df[df["date"] == selected_date].copy()

    grid_df = load_grid_json(model_name, "daily")
    snapshot_grid = grid_df[grid_df["time_key"] == snapshot_time_key].copy() if not grid_df.empty else pd.DataFrame()

if station_choice != "Tất cả":
    snapshot_pred = snapshot_pred[snapshot_pred["station_id"] == station_choice].copy()

raw_metrics = metrics.get("validation_metrics_raw") or {}
corr_metrics = metrics.get("validation_metrics_corrected") or {}
improve = metrics.get("improvement_summary") or {}
comments = metrics.get("model_commentary") or []

col_a, col_b, col_c, col_d = st.columns(4)
with col_a:
    render_metric_card(
        "RMSE sau AI",
        fmt_number(corr_metrics.get("RMSE")),
        subtitle=f"RMSE thô: {fmt_number(raw_metrics.get('RMSE'))}",
        chip_text=f"{fmt_number(improve.get('RMSE_improvement_percent'))}% cải thiện" if improve.get("RMSE_improvement_percent") is not None else "",
        chip_class=chip_class_from_delta(improve.get("RMSE_improvement_percent")),
    )

with col_b:
    render_metric_card(
        "MAE sau AI",
        fmt_number(corr_metrics.get("MAE")),
        subtitle=f"MAE thô: {fmt_number(raw_metrics.get('MAE'))}",
        chip_text=f"{fmt_number(improve.get('MAE_improvement_percent'))}% cải thiện" if improve.get("MAE_improvement_percent") is not None else "",
        chip_class=chip_class_from_delta(improve.get("MAE_improvement_percent")),
    )

with col_c:
    render_metric_card(
        "R² sau AI",
        fmt_number(corr_metrics.get("R2")),
        subtitle=f"R² thô: {fmt_number(raw_metrics.get('R2'))}",
        chip_text=f"{fmt_number(improve.get('R2_improvement_percent'))}% cải thiện" if improve.get("R2_improvement_percent") is not None else "",
        chip_class=chip_class_from_delta(improve.get("R2_improvement_percent")),
    )

with col_d:
    render_metric_card(
        "sMAPE sau AI",
        fmt_number(corr_metrics.get("sMAPE_percent")),
        subtitle=f"sMAPE thô: {fmt_number(raw_metrics.get('sMAPE_percent'))}",
        chip_text=f"{fmt_number(improve.get('sMAPE_improvement_percent'))}% cải thiện" if improve.get("sMAPE_improvement_percent") is not None else "",
        chip_class=chip_class_from_delta(improve.get("sMAPE_improvement_percent")),
    )

# st.markdown('<div class="panel-box">', unsafe_allow_html=True)

# st.markdown(
#     '<div class="section-title" style="margin-top: 0; margin-bottom: 10px;">Điều hướng dashboard</div>',
#     unsafe_allow_html=True,
# )

# st.markdown('<div class="panel-box">', unsafe_allow_html=True)

st.markdown(
    '<div class="section-title" style="margin-top: 0; margin-bottom: 10px;">Điều hướng dashboard</div>',
    unsafe_allow_html=True,
)

section = st.segmented_control(
    "Điều hướng",
    ["Tổng quan mô hình", "Biểu đồ & đánh giá", "Bản đồ Hà Nội", "Bảng dữ liệu"],
    default="Tổng quan mô hình",
    selection_mode="single",
    key="main_section_nav",
)

if section is None:
    section = "Tổng quan mô hình"

st.markdown('</div>', unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)

if section == "Tổng quan mô hình":
    st.markdown('<div class="section-title">So sánh mô hình nền và mô hình AI sau khi train</div>', unsafe_allow_html=True)

    comparison_df = build_comparison_table(all_metrics)
    if not comparison_df.empty:
        st.dataframe(comparison_df, width="stretch", hide_index=True)

    st.markdown('<div class="section-title">Nhận xét tự động</div>', unsafe_allow_html=True)
    if comments:
        for c in comments:
            st.markdown(f'<div class="comment-box">• {c}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="comment-box">Chưa có nhận xét tự động cho mô hình hiện tại.</div>', unsafe_allow_html=True)

    with st.container():
        # st.markdown('<div class="panel-box">', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="subtle-note">
            <b>Mô hình đang xem:</b> {model_name}<br>
            <b>Số mẫu train:</b> {metrics.get("n_train", "N/A")}<br>
            <b>Số mẫu validation:</b> {metrics.get("n_valid", "N/A")}<br>
            <b>Số đặc trưng:</b> {metrics.get("n_features", "N/A")}
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

elif section == "Biểu đồ & đánh giá":
    st.markdown('<div class="section-title">Biểu đồ dự báo thô và sau hiệu chỉnh</div>', unsafe_allow_html=True)
    fig = plot_comparison(chart_df, station_choice, "hourly" if resolution == "Theo giờ" else "daily")
    st.pyplot(fig)

    st.markdown('<div class="section-title">Đánh giá chi tiết</div>', unsafe_allow_html=True)
    detail_rows = [
        {
            "Chỉ số": "RMSE",
            "Dự báo thô": raw_metrics.get("RMSE"),
            "Sau AI": corr_metrics.get("RMSE"),
            "Cải thiện (%)": improve.get("RMSE_improvement_percent"),
        },
        {
            "Chỉ số": "MAE",
            "Dự báo thô": raw_metrics.get("MAE"),
            "Sau AI": corr_metrics.get("MAE"),
            "Cải thiện (%)": improve.get("MAE_improvement_percent"),
        },
        {
            "Chỉ số": "MAPE (%)",
            "Dự báo thô": raw_metrics.get("MAPE_percent"),
            "Sau AI": corr_metrics.get("MAPE_percent"),
            "Cải thiện (%)": improve.get("MAPE_improvement_percent"),
        },
        {
            "Chỉ số": "sMAPE (%)",
            "Dự báo thô": raw_metrics.get("sMAPE_percent"),
            "Sau AI": corr_metrics.get("sMAPE_percent"),
            "Cải thiện (%)": improve.get("sMAPE_improvement_percent"),
        },
        {
            "Chỉ số": "R²",
            "Dự báo thô": raw_metrics.get("R2"),
            "Sau AI": corr_metrics.get("R2"),
            "Cải thiện (%)": improve.get("R2_improvement_percent"),
        },
        {
            "Chỉ số": "MBE",
            "Dự báo thô": raw_metrics.get("MBE"),
            "Sau AI": corr_metrics.get("MBE"),
            "Cải thiện (%)": None,
        },
        {
            "Chỉ số": "Pearson r",
            "Dự báo thô": raw_metrics.get("Pearson_r"),
            "Sau AI": corr_metrics.get("Pearson_r"),
            "Cải thiện (%)": improve.get("Pearson_r_improvement_percent"),
        },
    ]
    st.dataframe(pd.DataFrame(detail_rows), width="stretch", hide_index=True)

elif section == "Bản đồ Hà Nội":
    st.markdown('<div class="section-title">Bản đồ PM2.5 tại Hà Nội</div>', unsafe_allow_html=True)

    map_obj = build_map(snapshot_grid, stations_df, station_choice, snapshot_pred)

    map_key_parts = [model_name, resolution, selected_date, station_choice]
    if resolution == "Theo giờ":
        map_key_parts.append(str(selected_hour))

    map_key = "hanoi_map_" + "_".join(str(x).replace(" ", "_") for x in map_key_parts)

    st_folium(
        map_obj,
        width=None,
        height=640,
        key=map_key,
    )

    st.markdown(
        """
        <div class="subtle-note">
        Bản đồ đang hiển thị trường PM2.5 đã hiệu chỉnh bằng AI, nội suy từ các trạm quan trắc.
        Đây là lớp trực quan hóa để theo dõi xu hướng không gian tại Hà Nội.
        </div>
        """,
        unsafe_allow_html=True,
    )

elif section == "Bảng dữ liệu":
    st.markdown('<div class="section-title">Bảng số liệu tại thời điểm / ngày đang chọn</div>', unsafe_allow_html=True)

    display_cols = [
        c for c in
        ["model_name", "station_id", "datetime", "date", "aqi_vn", "pm10_obs", "pm25_obs", "pm25_raw", "pm25_corrected"]
        if c in snapshot_pred.columns
    ]
    st.dataframe(snapshot_pred[display_cols], width="stretch", hide_index=True)

st.markdown('<div class="section-title">Trung tâm cảnh báo</div>', unsafe_allow_html=True)

# st.markdown('<div class="panel-box">', unsafe_allow_html=True)

default_alert_text = "Cảnh báo PM2.5 tăng cao tại Hà Nội, đề nghị hạn chế hoạt động ngoài trời."

alert_text = st.text_area(
    "Nội dung cảnh báo",
    value=default_alert_text,
    height=110,
    key="alert_text_box",
)

col_alert_1, col_alert_2 = st.columns([1, 1])

with col_alert_1:
    send_alert = st.button("Gửi cảnh báo", type="primary")

with col_alert_2:
    clear_alert = st.button("Xóa cảnh báo")

if send_alert:
    payload = {
        "model_name": model_name,
        "station_id": station_choice,
        "resolution": resolution,
        "time_key": snapshot_time_key,
        "message": alert_text,
        "status": "demo_sent",
    }
    save_last_alert(payload)
    st.cache_data.clear()
    st.success("Đã gửi cảnh báo và cập nhật ngay trên trang chủ.")
    st.rerun()

if clear_alert:
    if ALERT_FILE.exists():
        ALERT_FILE.unlink()
    st.cache_data.clear()
    st.success("Đã xóa cảnh báo hiện tại.")
    st.rerun()

st.markdown('</div>', unsafe_allow_html=True)

st.markdown(
    '<a class="back-to-top" href="#top">↑ Back to top</a>',
    unsafe_allow_html=True,
)