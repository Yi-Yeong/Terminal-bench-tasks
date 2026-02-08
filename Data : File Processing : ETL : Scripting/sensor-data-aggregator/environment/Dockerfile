FROM python:3.13-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Create output and data directories
RUN mkdir -p /app/output /app/data

# Copy input data files
COPY data/sensor_readings.csv /app/data/sensor_readings.csv
COPY data/sensor_metadata.json /app/data/sensor_metadata.json
COPY data/maintenance_log.csv /app/data/maintenance_log.csv
COPY data/reference_standards.json /app/data/reference_standards.json
