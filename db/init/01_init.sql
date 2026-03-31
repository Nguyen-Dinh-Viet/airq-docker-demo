CREATE TABLE IF NOT EXISTS stations (
    station_id VARCHAR(50) PRIMARY KEY,
    station_name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255),
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    city VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS aqi_hourly (
    id SERIAL PRIMARY KEY,
    station_id VARCHAR(50) NOT NULL,
    station_name VARCHAR(255),
    datetime TIMESTAMP NOT NULL,
    aqi_vn DOUBLE PRECISION,
    pm10_obs DOUBLE PRECISION,
    pm25_obs DOUBLE PRECISION,
    source_file VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS aqi_daily (
    id SERIAL PRIMARY KEY,
    station_id VARCHAR(50) NOT NULL,
    station_name VARCHAR(255),
    date DATE NOT NULL,
    aqi_vn DOUBLE PRECISION,
    pm10_obs DOUBLE PRECISION,
    pm25_obs DOUBLE PRECISION,
    source_file VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS model_forecast_hourly (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(50) NOT NULL,
    station_id VARCHAR(50) NOT NULL,
    station_name VARCHAR(255),
    datetime TIMESTAMP NOT NULL,
    pm25_raw DOUBLE PRECISION,
    pm10_raw DOUBLE PRECISION,
    rh_model DOUBLE PRECISION,
    ta_model DOUBLE PRECISION,
    pres_model DOUBLE PRECISION,
    grid_lat DOUBLE PRECISION,
    grid_lon DOUBLE PRECISION,
    source_file VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS ai_predictions_hourly (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(50) NOT NULL,
    station_id VARCHAR(50) NOT NULL,
    datetime TIMESTAMP NOT NULL,
    aqi_vn DOUBLE PRECISION,
    pm10_obs DOUBLE PRECISION,
    pm25_obs DOUBLE PRECISION,
    pm25_raw DOUBLE PRECISION,
    pm25_corrected DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ai_predictions_daily (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(50) NOT NULL,
    station_id VARCHAR(50) NOT NULL,
    date DATE NOT NULL,
    aqi_vn DOUBLE PRECISION,
    pm10_obs DOUBLE PRECISION,
    pm25_obs DOUBLE PRECISION,
    pm25_raw DOUBLE PRECISION,
    pm25_corrected DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);