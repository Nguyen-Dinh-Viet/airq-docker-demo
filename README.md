# AI Air Quality Forecast Correction Demo for Hanoi

## 1. Giới thiệu

Đây là project demo ứng dụng **trí tuệ nhân tạo để hiệu chỉnh dự báo chất lượng không khí**, tập trung vào chỉ số **PM2.5** tại Hà Nội.

Project sử dụng:

- **Dữ liệu quan trắc thật** từ các trạm AQI tại Hà Nội
- **Dự báo thô từ mô hình SILAM** (`.nc4`)
- **Dự báo / biến khí tượng từ mô hình CMAQ** (`.nc`)
- **Mô hình hồi quy XGBoost (`gblinear`)** để hiệu chỉnh PM2.5
- **PostgreSQL** để lưu trữ dữ liệu và kết quả
- **Streamlit** để hiển thị dashboard trực quan
- **Docker + Docker Compose** để đóng gói, cô lập và chạy toàn bộ hệ thống

Mục tiêu của project là biến một pipeline nghiên cứu thành một hệ thống demo có thể:

- đọc dữ liệu thật
- train mô hình AI
- so sánh forecast thô và forecast sau hiệu chỉnh
- hiển thị dashboard theo trạm / theo ngày / theo giờ
- vẽ bản đồ nhiệt PM2.5 tại Hà Nội
- lưu dữ liệu và kết quả vào cơ sở dữ liệu

---

## 2. Mục tiêu khoa học và kỹ thuật

### 2.1. Mục tiêu khoa học

Project **không thay thế mô hình vật lý** như SILAM hoặc CMAQ.

Thay vào đó, AI được dùng để:

- nhận forecast thô từ mô hình nền
- kết hợp với dữ liệu trạm quan trắc lịch sử
- học sai lệch giữa forecast và thực tế
- sinh ra **PM2.5 đã hiệu chỉnh** có độ phù hợp tốt hơn với quan trắc

### 2.2. Mục tiêu kỹ thuật

Project cần chạy được ổn định trên:

- Windows + Docker Desktop + WSL2
- Ubuntu trong WSL
- CPU thông thường

Mô hình AI được chọn là:

- `XGBRegressor`
- `booster="gblinear"`

để:

- train nhanh
- giảm phụ thuộc GPU
- phù hợp với dữ liệu demo và môi trường Docker

---

## 3. Kiến trúc tổng thể

Hệ thống gồm 3 service chính:

### 3.1. `db`
PostgreSQL container dùng để lưu:

- danh sách trạm
- dữ liệu AQI đã chuẩn hóa
- forecast theo trạm của SILAM / CMAQ
- prediction sau hiệu chỉnh của AI

### 3.2. `ai`
Service xử lý toàn bộ pipeline:

- ingest AQI
- extract SILAM theo trạm
- extract CMAQ theo trạm
- merge dữ liệu train
- train mô hình
- lưu DB
- render bản đồ nhiệt

### 3.3. `ui`
Service Streamlit để hiển thị dashboard:

- so sánh forecast thô và forecast sau AI
- chỉ số đánh giá mô hình
- bản đồ PM2.5 tại Hà Nội
- lọc theo trạm / ngày / giờ
- cảnh báo demo

---

## 4. Luồng xử lý dữ liệu

Pipeline hiện tại chạy theo thứ tự:

### Bước 1. Ingest AQI thật
Đọc các file Excel AQI theo giờ và theo ngày.

Kết quả:

- `data/processed/aqi_hourly.csv`
- `data/processed/aqi_daily.csv`

### Bước 2. Extract SILAM theo trạm
Đọc các file `PM_*.nc4` hoặc `pm_*.nc4` của SILAM.

Kết quả:

- `data/processed/silam_station_hourly.csv`

### Bước 3. Extract CMAQ theo trạm
Đọc các file `.nc` của CMAQ trong folder đầu vào.

Kết quả:

- `data/processed/cmaq_station_hourly.csv`

### Bước 4. Merge dữ liệu train theo từng nhánh
Tạo 2 nhánh tách biệt:

- AQI + SILAM
- AQI + CMAQ

Kết quả:

- `data/processed/merged_training_hourly_silam.csv`
- `data/processed/merged_training_hourly_cmaq.csv`

### Bước 5. Train mô hình AI
Train mô hình hiệu chỉnh PM2.5.

Kết quả:

- `outputs/corrected_forecast_hourly_silam.csv`
- `outputs/corrected_forecast_daily_silam.csv`
- `outputs/metrics_silam.json`
- `outputs/corrected_forecast_hourly_cmaq.csv`
- `outputs/corrected_forecast_daily_cmaq.csv`
- `outputs/metrics_cmaq.json`

### Bước 6. Save DB
Lưu dữ liệu đầu vào, forecast và prediction vào PostgreSQL.

### Bước 7. Render bản đồ
Sinh bản đồ nhiệt PM2.5 tại Hà Nội.

Kết quả:

- `outputs/maps/grid_hourly_silam.json`
- `outputs/maps/grid_daily_silam.json`
- `outputs/maps/heatmap_latest_hourly_silam.png`
- `outputs/maps/heatmap_latest_daily_silam.png`
- và các file tương tự cho CMAQ nếu nhánh đó có output

### Bước 8. Hiển thị UI
Dashboard đọc:

- dữ liệu trạm từ PostgreSQL
- prediction và metrics từ `outputs/`
- bản đồ từ `outputs/maps/`

---

## 5. Cấu trúc thư mục project

```text
airq-docker-demo/
├─ docker-compose.yml
├─ .env
├─ README.md
│
├─ ai/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  ├─ entrypoint.sh
│  └─ src/
│     ├─ ingest_aqi_excels.py
│     ├─ extract_silam_station_timeseries.py
│     ├─ extract_cmaq_station_timeseries.py
│     ├─ merge_training_data.py
│     ├─ train_and_correct.py
│     ├─ save_predictions_to_db.py
│     └─ render_heatmap.py
│
├─ db/
│  └─ init/
│     └─ 01_init.sql
│
├─ ui/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ app.py
│
├─ data/
│  ├─ raw/
│  │  ├─ stations_hanoi.csv
│  │  ├─ aqi/
│  │  │  ├─ hourly/
│  │  │  └─ daily/
│  │  ├─ silam/
│  │  └─ cmaq/
│  │
│  ├─ processed/
│  └─ maps/
│
└─ outputs/
   ├─ corrected_forecast_hourly_silam.csv
   ├─ corrected_forecast_daily_silam.csv
   ├─ metrics_silam.json
   ├─ corrected_forecast_hourly_cmaq.csv
   ├─ corrected_forecast_daily_cmaq.csv
   ├─ metrics_cmaq.json
   └─ maps/
```

---

## 6. Dữ liệu đầu vào

### 6.1. Dữ liệu AQI

Thư mục:

- `data/raw/aqi/hourly/`
- `data/raw/aqi/daily/`

Mỗi file Excel nên có sheet `Data` và các cột chính:

- `Datetime`
- `VN_AQI`
- `PM-10`
- `PM-2-5`

Ví dụ tên file:

- `Hà Nội_ 556 Nguyễn Văn Cừ_20260325.xlsx`
- `Hà Nội_ Công viên Nhân Chính_20260325.xlsx`
- `Hà Nội_ Số 1 Đường Giải Phóng_20260325.xlsx`

### 6.2. File trạm

File:

- `data/raw/stations_hanoi.csv`

Ví dụ:

```csv
station_id,station_name,display_name,lat,lon,city
HN_NVC,556 Nguyễn Văn Cừ,556 Nguyễn Văn Cừ,21.0488,105.8869,Hà Nội
HN_NC,Công viên Nhân Chính,Công viên Nhân Chính,21.0034,105.8007,Hà Nội
HN_GP,Đường Giải Phóng,Đường Giải Phóng,20.9804,105.8412,Hà Nội
```

### 6.3. Dữ liệu SILAM

Thư mục:

- `data/raw/silam/`

Project hiện hỗ trợ các file `.nc4` dạng:

- `PM_YYYYMMDDHH.nc4`
- hoặc `pm_YYYYMMDDHH.nc4`

Các biến nên có:

- `time`
- `lat`
- `lon`
- `cnc_PM2_5`
- `cnc_PM10`
- `AQI`
- `AQISRC` (không bắt buộc nhưng nên có)

### 6.4. Dữ liệu CMAQ

Thư mục:

- `data/raw/cmaq/`

Project hiện hỗ trợ nhiều file `.nc` trong cùng folder. File cần có:

- `TFLAG`
- projection IOAPI hợp lệ
- các biến khí tượng:
  - `RH`
  - `TA`
  - `PRES`

Ngoài ra project sẽ cố gắng tạo `cmaq_pm25_raw` từ một tập hợp các aerosol species phổ biến.

---

## 7. Yêu cầu môi trường

### 7.1. Trên Windows
Cần có:

- Windows 10/11
- Docker Desktop
- WSL2
- Ubuntu trong WSL

### 7.2. Kiểm tra Docker và WSL

Trong PowerShell:

```bash
wsl -l -v
docker version
docker compose version
```

---

## 8. Cài đặt project trong WSL

## Bước 1. Mở Ubuntu

```bash
wsl
```

## Bước 2. Vào thư mục làm việc

Ví dụ:

```bash
mkdir -p ~/projects
cd ~/projects
```

## Bước 3. Đưa project vào WSL

Ví dụ nếu bạn đã có source code:

```bash
cd ~/projects
# copy hoặc git clone project vào đây
```

## Bước 4. Kiểm tra quyền file

Nếu từng sửa file bằng `sudo` và bị lỗi permission:

```bash
cd ~/projects/airq-docker-demo
sudo chown -R $USER:$USER .
chmod -R u+rw .
find . -type d -exec chmod u+rwx {} \;
```

---

## 9. File `.env`

Tạo file `.env` ở root project.

Ví dụ:

```env
POSTGRES_DB=airq
POSTGRES_USER=airq_user
POSTGRES_PASSWORD=airq_password

DB_HOST=db
DB_PORT=5432
DB_NAME=airq
DB_USER=airq_user
DB_PASSWORD=airq_password
```

---

## 10. Cách chạy project từ đầu đến cuối

## 10.1. Chạy sạch hoàn toàn

Dùng khi bạn muốn:

- xóa container cũ
- xóa volume DB cũ
- xóa output cũ
- chạy lại từ đầu

```bash
cd ~/projects/airq-docker-demo
docker compose down -v
rm -rf outputs/*
mkdir -p outputs/maps outputs/alerts
rm -f data/processed/*.csv
docker compose build --no-cache ai ui
docker compose up
```

## 10.2. Chạy lại nhanh sau khi sửa code

```bash
cd ~/projects/airq-docker-demo
docker compose down
docker compose up --build
```

## 10.3. Chuỗi lệnh ngắn gọn nhất

```bash
cd ~/projects/airq-docker-demo
docker compose down
rm -rf outputs/*
mkdir -p outputs/maps outputs/alerts
rm -f data/processed/*.csv
docker compose up --build
```

---

## 11. Quy trình chạy từng bước để debug

Nếu bạn muốn chạy từng script riêng trong WSL để kiểm tra:

### 11.1. Tạo môi trường ảo

```bash
cd ~/projects/airq-docker-demo
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r ai/requirements.txt
```

### 11.2. Ingest AQI

```bash
python ai/src/ingest_aqi_excels.py \
  --hourly_dir data/raw/aqi/hourly \
  --daily_dir data/raw/aqi/daily \
  --output_hourly_csv data/processed/aqi_hourly.csv \
  --output_daily_csv data/processed/aqi_daily.csv
```

### 11.3. Extract SILAM

```bash
python ai/src/extract_silam_station_timeseries.py \
  --stations_csv data/raw/stations_hanoi.csv \
  --silam_dir data/raw/silam \
  --output_csv data/processed/silam_station_hourly.csv
```

### 11.4. Extract CMAQ

```bash
python ai/src/extract_cmaq_station_timeseries.py \
  --stations_csv data/raw/stations_hanoi.csv \
  --cmaq_dir data/raw/cmaq \
  --output_csv data/processed/cmaq_station_hourly.csv
```

### 11.5. Merge dữ liệu train

```bash
python ai/src/merge_training_data.py \
  --model_name SILAM \
  --aqi_hourly_csv data/processed/aqi_hourly.csv \
  --silam_csv data/processed/silam_station_hourly.csv \
  --cmaq_csv data/processed/cmaq_station_hourly.csv \
  --output_dir data/processed

python ai/src/merge_training_data.py \
  --model_name CMAQ \
  --aqi_hourly_csv data/processed/aqi_hourly.csv \
  --silam_csv data/processed/silam_station_hourly.csv \
  --cmaq_csv data/processed/cmaq_station_hourly.csv \
  --output_dir data/processed
```

### 11.6. Train AI

```bash
python ai/src/train_and_correct.py \
  --input_csv data/processed/merged_training_hourly_silam.csv \
  --model_name SILAM \
  --output_dir outputs

python ai/src/train_and_correct.py \
  --input_csv data/processed/merged_training_hourly_cmaq.csv \
  --model_name CMAQ \
  --output_dir outputs
```

### 11.7. Render map

```bash
python ai/src/render_heatmap.py \
  --stations_csv data/raw/stations_hanoi.csv \
  --input_csv outputs/corrected_forecast_hourly_silam.csv \
  --model_name SILAM \
  --resolution hourly \
  --output_dir outputs/maps
```

---

## 12. Kết quả đầu ra mong đợi

Sau khi chạy thành công, bạn sẽ có:

### 12.1. Trong `data/processed/`

- `aqi_hourly.csv`
- `aqi_daily.csv`
- `silam_station_hourly.csv`
- `cmaq_station_hourly.csv`
- `merged_training_hourly_silam.csv`
- `merged_training_hourly_cmaq.csv`

### 12.2. Trong `outputs/`

- `corrected_forecast_hourly_silam.csv`
- `corrected_forecast_daily_silam.csv`
- `metrics_silam.json`
- `predicted_validation_silam.csv`
- `corrected_forecast_hourly_cmaq.csv`
- `corrected_forecast_daily_cmaq.csv`
- `metrics_cmaq.json`
- `predicted_validation_cmaq.csv`

### 12.3. Trong `outputs/maps/`

- `grid_hourly_silam.json`
- `grid_daily_silam.json`
- `heatmap_latest_hourly_silam.png`
- `heatmap_latest_daily_silam.png`
- và các file tương tự cho CMAQ nếu nhánh đó có output

### 12.4. Trong `outputs/alerts/`

- `last_alert.json`

---

## 13. Database PostgreSQL

## 13.1. Kiểm tra container DB

```bash
docker ps
```

Bạn phải thấy container kiểu:

- `airq_db`

## 13.2. Vào PostgreSQL

```bash
docker exec -it airq_db psql -U airq_user -d airq
```

## 13.3. Xem danh sách bảng

```sql
\dt
```

Bạn nên thấy:

- `stations`
- `aqi_hourly`
- `aqi_daily`
- `model_forecast_hourly`
- `ai_predictions_hourly`
- `ai_predictions_daily`

## 13.4. Kiểm tra số dòng

```sql
SELECT COUNT(*) FROM stations;
SELECT COUNT(*) FROM aqi_hourly;
SELECT COUNT(*) FROM aqi_daily;
SELECT COUNT(*) FROM model_forecast_hourly;
SELECT COUNT(*) FROM ai_predictions_hourly;
SELECT COUNT(*) FROM ai_predictions_daily;
```

---

## 14. Dashboard UI

Sau khi project chạy, mở trình duyệt tại:

```text
http://localhost:8501
```

Dashboard hiện tại hỗ trợ:

- chọn mô hình:
  - SILAM
  - CMAQ nếu có output
- chọn trạm:
  - Tất cả
  - 556 Nguyễn Văn Cừ
  - Công viên Nhân Chính
  - Đường Giải Phóng
- chọn chế độ:
  - Theo giờ
  - Theo ngày
- chọn ngày
- chọn giờ trong ngày
- xem các chỉ số đánh giá
- so sánh forecast thô và forecast sau AI
- xem nhận xét tự động
- xem bản đồ PM2.5 tại Hà Nội
- xem bảng dữ liệu
- gửi cảnh báo demo
- back to top

---

## 15. Ý nghĩa các file metrics

Ví dụ file:

- `outputs/metrics_silam.json`
- `outputs/metrics_cmaq.json`

Các metrics hiện có gồm:

- `RMSE`
- `MAE`
- `R2`
- `MAPE_percent`
- `sMAPE_percent`
- `MBE`
- `Pearson_r`

Ngoài ra còn có:

- so sánh metric giữa forecast thô và AI
- % cải thiện
- nhận xét tự động bằng tiếng Việt

Ý nghĩa thực tế:

- **RMSE / MAE**: sai số càng thấp càng tốt
- **R2**: càng cao càng tốt
- **MAPE / sMAPE**: đánh giá sai số tương đối
- **MBE**: xem mô hình có xu hướng dự báo cao hơn hay thấp hơn thực tế
- **Pearson_r**: mức độ tương quan giữa dự báo và quan trắc

---

## 16. Checklist xác nhận project chạy tốt

Bạn có thể xem project là chạy ổn nếu thỏa các điều sau:

### Dữ liệu processed đã sinh ra
- `aqi_hourly.csv`
- `aqi_daily.csv`
- `silam_station_hourly.csv`

### Merge train đã sinh ra
- `merged_training_hourly_silam.csv`

### Train SILAM đã xong
- `corrected_forecast_hourly_silam.csv`
- `corrected_forecast_daily_silam.csv`
- `metrics_silam.json`

### DB có dữ liệu
- bảng `stations`
- bảng `aqi_hourly`
- bảng `aqi_daily`
- bảng `model_forecast_hourly`
- bảng `ai_predictions_hourly`
- bảng `ai_predictions_daily`

### Map đã sinh
- `grid_hourly_silam.json`
- `grid_daily_silam.json`
- `heatmap_latest_hourly_silam.png`
- `heatmap_latest_daily_silam.png`

### UI hoạt động
- chọn được trạm
- chọn được ngày / giờ
- xem được metric
- xem được map
- gửi được cảnh báo demo

---

## 17. Điểm mạnh hiện tại của project

### 17.1. Nhánh SILAM
Hiện là nhánh mạnh nhất và ổn định nhất của project:

- có PM2.5 raw rõ ràng
- dễ so sánh forecast thô vs AI
- đầu vào và extractor đã khá ổn

### 17.2. Nhánh CMAQ
Đã đọc được nhiều file `.nc` và tạo feature theo trạm, nhưng vẫn nên coi là nhánh đang hoàn thiện thêm.

### 17.3. Dashboard
Đã vượt mức demo tối thiểu, có:

- giao diện trực quan
- chỉ số đánh giá rõ ràng
- so sánh mô hình nền và AI
- banner cảnh báo
- bản đồ Hà Nội

---

## 18. Hạn chế hiện tại

### 18.1. Với CMAQ
`cmaq_pm25_raw` hiện là một baseline working proxy từ các species aerosol phổ biến, chưa phải công thức chuẩn cuối cùng cho mọi cấu hình CMAQ.

### 18.2. Với bản đồ
Bản đồ PM2.5 hiện là **nội suy từ các trạm**, không phải trường mô phỏng không gian vật lý đầy đủ.

### 18.3. Với phạm vi trạm
Hiện project đang tập trung vào 3 trạm Hà Nội, nên đây là demo có định hướng thực tế nhưng chưa phải hệ thống vùng rộng hoàn chỉnh.

---

## 19. Hướng nâng cấp tiếp theo

Các hướng nâng cấp hợp lý sau này:

- chuẩn hóa `cmaq_pm25_raw` theo aerosol module cụ thể
- thêm bước sanity check đầu vào trước train
- thêm log metadata forecast run / valid time chi tiết hơn
- thêm bản đồ theo animation nhiều giờ
- thêm API backend phục vụ mobile/web
- thêm cơ chế lưu model đã train và reload model
- mở rộng thêm trạm quan trắc
- triển khai cảnh báo tự động theo ngưỡng AQI / PM2.5

---

## 20. Tóm tắt ngắn gọn

Đây là một project hoàn chỉnh ở mức demo nghiên cứu – triển khai, có thể:

- đọc dữ liệu AQI thật
- đọc forecast SILAM và CMAQ
- train AI hiệu chỉnh PM2.5
- lưu kết quả vào PostgreSQL
- hiển thị dashboard trực quan qua Streamlit
- sẵn sàng làm nền tảng để mở rộng thành hệ thống thực tế

Nếu bạn đang tìm một pipeline:

- dễ hiểu
- dễ cài trên Windows + WSL + Docker
- có thể demo ngay
- và có khả năng mở rộng tốt

thì đây là một cấu trúc rất phù hợp.

