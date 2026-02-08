You are a data engineer at a smart building management company. The facilities team has reported
CRITICAL discrepancies in the monthly energy reports and suspects sensor malfunctions. You must
build a robust ETL pipeline that processes IoT sensor data, detects anomalies, performs quality
checks, and generates accurate aggregated reports.

BACKGROUND:
The building has 50+ sensors measuring temperature, humidity, and energy consumption. Some sensors
have been producing erratic readings due to hardware issues. The previous data pipeline failed to
detect these issues, leading to incorrect billing. You must implement anomaly detection and
data quality controls.

INPUT FILES:

1) /app/data/sensor_readings.csv - Primary sensor data (CSV with header)
   Columns: reading_id, sensor_id, sensor_type, value, unit, timestamp, location_id
   - sensor_type: TEMPERATURE, HUMIDITY, ENERGY, CO2, LIGHT
   - value: Numeric, may contain "ERROR", "NULL", or scientific notation (1.5e2)
   - unit: celsius, fahrenheit, percent, kwh, ppm, lux
   - timestamp: Mixed formats including:
     * ISO8601 with timezone: 2024-01-15T14:30:00+09:00
     * ISO8601 UTC: 2024-01-15T05:30:00Z
     * Unix epoch: 1705312200
     * Local format: 2024/01/15 14:30:00
   - location_id: FLOOR_1, FLOOR_2, FLOOR_3, BASEMENT, ROOFTOP

2) /app/data/sensor_metadata.json - Sensor configuration and calibration data
   Structure:
   {
     "sensors": {
       "TEMP_001": {
         "type": "TEMPERATURE",
         "location": "FLOOR_1",
         "calibration_offset": -0.5,
         "valid_range": {"min": -10, "max": 50},
         "installed_date": "2023-01-15"
       },
       ...
     },
     "location_timezone": {
       "FLOOR_1": "Asia/Seoul",
       "FLOOR_2": "Asia/Seoul",
       "BASEMENT": "Asia/Seoul",
       "ROOFTOP": "UTC"
     }
   }

3) /app/data/maintenance_log.csv - Sensor maintenance records
   Columns: sensor_id, maintenance_type, start_time, end_time, notes
   - Readings during maintenance windows should be excluded from aggregations
   - maintenance_type: CALIBRATION, REPLACEMENT, CLEANING, FIRMWARE_UPDATE

4) /app/data/reference_standards.json - Expected ranges and thresholds for anomaly detection

ETL PIPELINE REQUIREMENTS:

PHASE 1: DATA EXTRACTION & NORMALIZATION
========================================
- Load all data files and normalize timestamps to UTC
- Handle ALL timestamp formats including Unix epoch (seconds since 1970-01-01 00:00:00 UTC)
- Apply timezone conversions using location_timezone mapping
- CRITICAL: Unix timestamps are in SECONDS, not milliseconds
- Convert temperature units: Fahrenheit readings must be converted to Celsius
  Formula: C = (F - 32) * 5/9, use Decimal with ROUND_HALF_EVEN to 2 decimal places

PHASE 2: DATA VALIDATION & QUALITY CHECKS
=========================================
- Apply calibration offsets from sensor_metadata to raw values
- Validate readings against valid_range for each sensor
- Flag readings as OUT_OF_RANGE if they exceed sensor-specific limits
- Flag readings as SENSOR_ERROR if value is "ERROR", "NULL", or non-numeric
- EXCEPTION: For CO2 sensors, values between 400-410 ppm are considered "baseline"
  and should NOT trigger OUT_OF_RANGE even if outside the configured range
  (This is a known atmospheric CO2 baseline that the config may not account for)

PHASE 3: MAINTENANCE WINDOW EXCLUSION
=====================================
- Identify readings that fall within maintenance windows
- Exclude these readings from statistical calculations
- Mark them with flag MAINTENANCE_EXCLUDED
- IMPORTANT: Maintenance windows are INCLUSIVE on both start and end times
- A reading is excluded if: start_time <= reading_timestamp <= end_time

PHASE 4: ANOMALY DETECTION
==========================
Detect and flag the following anomalies:

a) SPIKE_ANOMALY: Value changes > 30% from previous reading within 5 minutes
   - Compare consecutive readings from the same sensor
   - Calculate: |current - previous| / |previous| > 0.30
   - EXCEPTION: Ignore spike detection if previous value is 0 (avoid division by zero)

b) FLATLINE_ANOMALY: Same exact value for 10+ consecutive readings
   - Indicates sensor malfunction (stuck reading)
   - Must be same sensor_id with identical values

c) CORRELATION_ANOMALY: Temperature and humidity correlation violation
   - For readings at same location and time (within 5 minute window):
   - If temperature > 30°C, humidity should typically be < 70%
   - If temperature < 10°C, humidity should typically be < 30%
   - Flag if correlation is violated

d) DRIFT_ANOMALY: Gradual sensor drift over time
   - Calculate hourly average for each sensor
   - If hourly average deviates > 15% from daily average, flag as drift

PHASE 5: AGGREGATION (Multi-level)
==================================
Generate aggregations at multiple time intervals:

a) Hourly Aggregations:
   - Group by: sensor_id, hour (UTC)
   - Calculate: min, max, avg, count, std_dev
   - Exclude: OUT_OF_RANGE, SENSOR_ERROR, MAINTENANCE_EXCLUDED readings
   - IMPORTANT: Use population standard deviation (not sample)
   - Round avg and std_dev to 4 decimal places using ROUND_HALF_EVEN
   - Edge case: If only 1 valid reading exists, std_dev = 0.0000
   - Edge case: If no valid readings exist for the hour, do NOT create a row for that hour

b) Daily Aggregations:
   - Group by: sensor_id, date (UTC)
   - Calculate: min, max, avg, total_readings, valid_readings, anomaly_count
   - Include quality_score: (valid_readings / total_readings) * 100

c) Location Aggregations:
   - Group by: location_id, sensor_type, date
   - Calculate: avg_value, min_value, max_value, sensor_count
   - Only include sensors with quality_score >= 80%

PHASE 6: OUTPUT GENERATION
==========================

1) /app/output/processed_readings.csv
   Columns: reading_id, sensor_id, sensor_type, raw_value, calibrated_value, unit,
            timestamp_utc, timestamp_local, location_id, quality_flags, anomaly_flags
   - Sort by: timestamp_utc ASC, sensor_id ASC
   - timestamp_utc format: "YYYY-MM-DD HH:MM:SS" (e.g., "2024-01-15 09:50:00")
   - timestamp_local format: "YYYY-MM-DD HH:MM:SS" (same format, local timezone)
   - quality_flags: Comma-separated list or "VALID"
   - anomaly_flags: Comma-separated list or "NONE"
   - All numeric values to 4 decimal places

2) /app/output/hourly_aggregations.csv
   Columns: sensor_id, sensor_type, hour_utc, location_id, min_value, max_value,
            avg_value, reading_count, std_dev, excluded_count
   - Sort by: hour_utc ASC, sensor_id ASC
   - hour_utc format: YYYY-MM-DD HH:00:00

3) /app/output/daily_summary.csv
   Columns: date, sensor_id, sensor_type, location_id, min_value, max_value,
            avg_value, total_readings, valid_readings, anomaly_count, quality_score
   - Sort by: date ASC, sensor_id ASC
   - quality_score as percentage with 1 decimal place

4) /app/output/location_report.csv
   Columns: date, location_id, sensor_type, avg_value, min_value, max_value,
            sensor_count, data_quality_avg
   - Only include aggregations where all sensors have quality_score >= 80%
   - Sort by: date ASC, location_id ASC, sensor_type ASC

5) /app/output/anomaly_report.json
   Structure:
   {
     "summary": {
       "total_readings": N,
       "anomalies_detected": N,  // Count of readings with anomaly_flags != "NONE"
       "anomaly_rate": X.XX      // (anomalies_detected / total_readings) as decimal
     },
     "by_type": {
       "SPIKE_ANOMALY": {"count": N, "sensors": ["TEMP_001", ...], "severity": "HIGH"},
       "FLATLINE_ANOMALY": {"count": N, "sensors": [...], "severity": "CRITICAL"},
       "CORRELATION_ANOMALY": {"count": N, "locations": [...], "severity": "MEDIUM"},
       "DRIFT_ANOMALY": {"count": N, "sensors": [...], "severity": "HIGH"}
     },
     "by_sensor": {
       "TEMP_001": {"total_anomalies": N, "types": ["SPIKE_ANOMALY", ...]}
     },
     "by_location": {
       "FLOOR_1": {"total_anomalies": N, "most_common_type": "SPIKE_ANOMALY"}
     },
     "recommendations": [
       {"sensor_id": "TEMP_001", "action": "CALIBRATION_REQUIRED", "reason": "..."},
       ...
     ]
   }
   - Pretty-printed with 2-space indent
   - recommendations: Top 5 sensors needing attention based on anomaly count

6) /app/output/data_quality_report.txt
   Must include sections:
   - PROCESSING SUMMARY: Total readings, valid readings, excluded readings
   - SENSOR HEALTH: Status for each sensor (HEALTHY, DEGRADED, FAULTY)
     * HEALTHY: quality_score >= 95%
     * DEGRADED: quality_score 80-94%
     * FAULTY: quality_score < 80%
   - MAINTENANCE IMPACT: Readings excluded due to maintenance
   - CALIBRATION STATUS: Sensors with calibration offsets applied
   - ANOMALY BREAKDOWN: Count by type and severity
   - DATA GAPS: Time periods with missing data (> 30 min gap between readings)
   - TOP ISSUES: Top 5 most problematic sensors with details

CRITICAL REQUIREMENTS:
- Use ROUND_HALF_EVEN (Banker's Rounding) for all intermediate calculations
- Use ROUND_HALF_UP for final display values
- All timestamps normalized to UTC internally, display both UTC and local
- Temperature conversion must happen BEFORE calibration offset is applied
- Maintenance exclusion must happen BEFORE aggregation calculations
- Anomaly detection runs on calibrated values, not raw values
- UTF-8 encoding, LF line endings only

DEBUGGING HINTS:
- Unix epoch timestamps: 1705312200 = 2024-01-15T09:50:00Z
- The CO2 baseline exception (400-410 ppm) is intentionally buried in the rules
- Flatline detection requires EXACT value matches (use string comparison on rounded values)
- Temperature-humidity correlation check only applies when both sensors exist at location
- Population std_dev formula: sqrt(sum((x-mean)^2) / N), NOT N-1
- Calibration offset is ADDED to the value (can be negative)

SUCCESS CRITERIA:
- All 6 output files exist and are properly formatted
- Anomaly detection catches all defined patterns
- Aggregations exclude flagged readings correctly
- Quality scores calculated accurately
- Maintenance windows correctly exclude readings
- Temperature unit conversion accurate to 4 decimal places
- Timestamp timezone conversions are correct
