#!/bin/sh
set -e

echo "=== Step 1: Ingest AQI ==="
python /app/src/ingest_aqi_excels.py

echo "=== Step 2: Extract SILAM ==="
python /app/src/extract_silam_station_timeseries.py \
  --stations_csv /app/data/raw/stations_hanoi.csv \
  --silam_dir /app/data/raw/silam \
  --output_csv /app/data/processed/silam_station_hourly.csv

echo "=== Step 3: Extract CMAQ ==="
python /app/src/extract_cmaq_station_timeseries.py \
  --stations_csv /app/data/raw/stations_hanoi.csv \
  --cmaq_dir /app/data/raw/cmaq \
  --output_csv /app/data/processed/cmaq_station_hourly.csv || true

echo "=== Step 4: Merge SILAM branch ==="
python /app/src/merge_training_data.py --model_name SILAM

echo "=== Step 5: Merge CMAQ branch ==="
python /app/src/merge_training_data.py --model_name CMAQ || true

echo "=== Step 6: Train SILAM ==="
python /app/src/train_and_correct.py \
  --input_csv /app/data/processed/merged_training_hourly_silam.csv \
  --model_name SILAM \
  --output_dir /app/outputs

echo "=== Step 7: Train CMAQ ==="
python /app/src/train_and_correct.py \
  --input_csv /app/data/processed/merged_training_hourly_cmaq.csv \
  --model_name CMAQ \
  --output_dir /app/outputs || true

echo "=== Step 8: Save DB ==="
python /app/src/save_predictions_to_db.py || true

echo "=== Step 9: Render SILAM maps ==="
python /app/src/render_heatmap.py \
  --stations_csv /app/data/raw/stations_hanoi.csv \
  --input_csv /app/outputs/corrected_forecast_hourly_silam.csv \
  --model_name SILAM \
  --resolution hourly \
  --output_dir /app/outputs/maps || true

python /app/src/render_heatmap.py \
  --stations_csv /app/data/raw/stations_hanoi.csv \
  --input_csv /app/outputs/corrected_forecast_daily_silam.csv \
  --model_name SILAM \
  --resolution daily \
  --output_dir /app/outputs/maps || true

echo "=== Step 10: Render CMAQ maps if available ==="
if [ -f /app/outputs/corrected_forecast_hourly_cmaq.csv ]; then
  python /app/src/render_heatmap.py \
    --stations_csv /app/data/raw/stations_hanoi.csv \
    --input_csv /app/outputs/corrected_forecast_hourly_cmaq.csv \
    --model_name CMAQ \
    --resolution hourly \
    --output_dir /app/outputs/maps || true
fi

if [ -f /app/outputs/corrected_forecast_daily_cmaq.csv ]; then
  python /app/src/render_heatmap.py \
    --stations_csv /app/data/raw/stations_hanoi.csv \
    --input_csv /app/outputs/corrected_forecast_daily_cmaq.csv \
    --model_name CMAQ \
    --resolution daily \
    --output_dir /app/outputs/maps || true
fi

echo "=== Pipeline finished ==="