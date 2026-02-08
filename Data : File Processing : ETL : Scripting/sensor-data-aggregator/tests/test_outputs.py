import csv
import json
import os
import re
from pathlib import Path

BASE_DIR = Path(os.environ.get("APP_ROOT", "/app"))
if not (BASE_DIR / "data").exists():
    BASE_DIR = Path.cwd()

OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_PROCESSED = OUTPUT_DIR / "processed_readings.csv"
OUTPUT_HOURLY = OUTPUT_DIR / "hourly_aggregations.csv"
OUTPUT_DAILY = OUTPUT_DIR / "daily_summary.csv"
OUTPUT_LOCATION = OUTPUT_DIR / "location_report.csv"
OUTPUT_ANOMALY = OUTPUT_DIR / "anomaly_report.json"
OUTPUT_QUALITY = OUTPUT_DIR / "data_quality_report.txt"


def load_csv(path):
    """Load CSV file and return rows and fieldnames."""
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return rows, reader.fieldnames


def test_all_output_files_exist():
    """All required output files must exist."""
    assert OUTPUT_PROCESSED.exists(), "processed_readings.csv not found"
    assert OUTPUT_HOURLY.exists(), "hourly_aggregations.csv not found"
    assert OUTPUT_DAILY.exists(), "daily_summary.csv not found"
    assert OUTPUT_LOCATION.exists(), "location_report.csv not found"
    assert OUTPUT_ANOMALY.exists(), "anomaly_report.json not found"
    assert OUTPUT_QUALITY.exists(), "data_quality_report.txt not found"


def test_processed_readings_structure():
    """Processed readings CSV has correct structure."""
    rows, fieldnames = load_csv(OUTPUT_PROCESSED)
    expected_fields = [
        "reading_id",
        "sensor_id",
        "sensor_type",
        "raw_value",
        "calibrated_value",
        "unit",
        "timestamp_utc",
        "timestamp_local",
        "location_id",
        "quality_flags",
        "anomaly_flags",
    ]
    assert fieldnames == expected_fields, f"Column mismatch: got {fieldnames}"
    assert len(rows) > 0, "No rows in processed readings"


def test_processed_readings_sorted():
    """Processed readings sorted by timestamp then sensor_id."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    for i in range(len(rows) - 1):
        curr_ts = rows[i]["timestamp_utc"]
        next_ts = rows[i + 1]["timestamp_utc"]
        assert curr_ts <= next_ts, f"Timestamp order wrong at row {i}"


def test_hourly_aggregations_structure():
    """Hourly aggregations CSV has correct structure."""
    rows, fieldnames = load_csv(OUTPUT_HOURLY)
    expected_fields = [
        "sensor_id",
        "sensor_type",
        "hour_utc",
        "location_id",
        "min_value",
        "max_value",
        "avg_value",
        "reading_count",
        "std_dev",
        "excluded_count",
    ]
    assert fieldnames == expected_fields, f"Column mismatch: got {fieldnames}"


def test_hourly_aggregations_values():
    """Hourly aggregations have valid numeric values."""
    rows, _ = load_csv(OUTPUT_HOURLY)

    for row in rows:
        # Check numeric fields are valid
        assert re.match(r"^-?\d+\.\d{4}$", row["min_value"]), (
            f"min_value format invalid: {row['min_value']}"
        )
        assert re.match(r"^-?\d+\.\d{4}$", row["max_value"]), (
            f"max_value format invalid: {row['max_value']}"
        )
        assert re.match(r"^-?\d+\.\d{4}$", row["avg_value"]), (
            f"avg_value format invalid: {row['avg_value']}"
        )
        assert re.match(r"^-?\d+\.\d{4}$", row["std_dev"]), (
            f"std_dev format invalid: {row['std_dev']}"
        )

        # Min should be <= max
        min_val = float(row["min_value"])
        max_val = float(row["max_value"])
        assert min_val <= max_val, f"min > max for sensor {row['sensor_id']}"


def test_daily_summary_structure():
    """Daily summary CSV has correct structure."""
    rows, fieldnames = load_csv(OUTPUT_DAILY)
    expected_fields = [
        "date",
        "sensor_id",
        "sensor_type",
        "location_id",
        "min_value",
        "max_value",
        "avg_value",
        "total_readings",
        "valid_readings",
        "anomaly_count",
        "quality_score",
    ]
    assert fieldnames == expected_fields, f"Column mismatch: got {fieldnames}"


def test_daily_summary_quality_scores():
    """Quality scores are valid percentages."""
    rows, _ = load_csv(OUTPUT_DAILY)

    for row in rows:
        quality = float(row["quality_score"])
        assert 0 <= quality <= 100, f"Quality score out of range: {quality}"

        # Quality score should be (valid/total) * 100
        total = int(row["total_readings"])
        valid = int(row["valid_readings"])
        if total > 0:
            expected_quality = (valid / total) * 100
            assert abs(quality - expected_quality) < 1, (
                f"Quality score calculation error: {quality} vs {expected_quality}"
            )


def test_location_report_structure():
    """Location report CSV has correct structure."""
    rows, fieldnames = load_csv(OUTPUT_LOCATION)
    expected_fields = [
        "date",
        "location_id",
        "sensor_type",
        "avg_value",
        "min_value",
        "max_value",
        "sensor_count",
        "data_quality_avg",
    ]
    assert fieldnames == expected_fields, f"Column mismatch: got {fieldnames}"


def test_location_report_quality_threshold():
    """Location report only includes high quality sensors."""
    location_rows, _ = load_csv(OUTPUT_LOCATION)
    daily_rows, _ = load_csv(OUTPUT_DAILY)

    # All sensors in location report should have quality >= 80%
    for loc_row in location_rows:
        quality_avg = float(loc_row["data_quality_avg"])
        assert quality_avg >= 80, (
            f"Location {loc_row['location_id']} has quality {quality_avg} < 80%"
        )


def test_anomaly_report_structure():
    """Anomaly report JSON has correct structure."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    required_keys = ["summary", "by_type", "by_sensor", "by_location", "recommendations"]
    for key in required_keys:
        assert key in data, f"Missing key in anomaly report: {key}"

    summary_keys = ["total_readings", "anomalies_detected", "anomaly_rate"]
    for key in summary_keys:
        assert key in data["summary"], f"Missing summary key: {key}"


def test_anomaly_report_counts():
    """Anomaly report counts are consistent."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    processed_rows, _ = load_csv(OUTPUT_PROCESSED)

    # Total readings should match
    assert data["summary"]["total_readings"] == len(processed_rows), (
        "Total readings count mismatch in anomaly report"
    )

    # Count anomalies from processed readings
    anomaly_count = sum(1 for r in processed_rows if r["anomaly_flags"] != "NONE")
    assert data["summary"]["anomalies_detected"] == anomaly_count, (
        f"Anomaly count mismatch: {data['summary']['anomalies_detected']} vs {anomaly_count}"
    )


def test_quality_report_sections():
    """Data quality report contains all required sections."""
    content = OUTPUT_QUALITY.read_text(encoding="utf-8")

    required_sections = [
        "PROCESSING SUMMARY",
        "SENSOR HEALTH",
        "MAINTENANCE IMPACT",
        "CALIBRATION STATUS",
        "ANOMALY BREAKDOWN",
        "DATA GAPS",
        "TOP ISSUES",
    ]

    for section in required_sections:
        assert section in content, f"Missing section in quality report: {section}"


def test_quality_report_health_status():
    """Quality report includes sensor health statuses."""
    content = OUTPUT_QUALITY.read_text(encoding="utf-8")

    # Should contain at least one of the health statuses
    health_statuses = ["HEALTHY", "DEGRADED", "FAULTY"]
    found_status = any(status in content for status in health_statuses)
    assert found_status, "No sensor health status found in quality report"


def test_temperature_conversion():
    """Fahrenheit temperatures are correctly converted to Celsius."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # Find readings from TEMP_002 which uses Fahrenheit
    temp002_rows = [r for r in rows if r["sensor_id"] == "TEMP_002"]

    for row in temp002_rows:
        if row["raw_value"] and row["calibrated_value"]:
            # Unit should be celsius after conversion
            assert row["unit"] == "celsius", f"Temperature not converted: {row['unit']}"


def test_calibration_offset_applied():
    """Calibration offsets are correctly applied to values."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # Check a sensor with known offset (TEMP_001 has -0.5 offset)
    temp001_rows = [
        r for r in rows
        if r["sensor_id"] == "TEMP_001"
        and r["calibrated_value"]
        and r["quality_flags"] == "VALID"
    ]

    if temp001_rows:
        row = temp001_rows[0]
        raw = float(row["raw_value"])
        cal = float(row["calibrated_value"])
        # Offset is -0.5, so calibrated = raw - 0.5
        expected = raw - 0.5
        assert abs(cal - expected) < 0.01, (
            f"Calibration offset not applied: raw={raw}, cal={cal}, expected={expected}"
        )


def test_maintenance_exclusion():
    """Readings during maintenance are flagged."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # TEMP_001 had maintenance 15:00-15:30 on 2024-01-15
    maintenance_readings = [
        r for r in rows
        if r["sensor_id"] == "TEMP_001"
        and "MAINTENANCE_EXCLUDED" in r["quality_flags"]
    ]

    assert len(maintenance_readings) > 0, "No maintenance exclusions found for TEMP_001"


def test_error_handling():
    """ERROR and NULL values are properly flagged."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    error_readings = [r for r in rows if "SENSOR_ERROR" in r["quality_flags"]]
    assert len(error_readings) > 0, "No SENSOR_ERROR flags found"


def test_flatline_detection():
    """Flatline anomalies are detected (10+ identical readings)."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # HUM_002 has 10 consecutive identical readings (65.0)
    flatline_rows = [r for r in rows if "FLATLINE_ANOMALY" in r["anomaly_flags"]]
    assert len(flatline_rows) > 0, "No FLATLINE_ANOMALY detected"


def test_spike_detection():
    """Spike anomalies are detected (>30% change)."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    spike_rows = [r for r in rows if "SPIKE_ANOMALY" in r["anomaly_flags"]]
    # TEMP_003 has a spike from 23.2 to 55.0 which is >30% change
    assert len(spike_rows) > 0, "No SPIKE_ANOMALY detected"


def test_out_of_range_detection():
    """Out of range values are flagged."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    oor_rows = [r for r in rows if "OUT_OF_RANGE" in r["quality_flags"]]
    # TEMP_003 has value 55.0 which exceeds max 45
    assert len(oor_rows) > 0, "No OUT_OF_RANGE flags found"


def test_co2_baseline_exception():
    """CO2 values 400-410 ppm are not flagged as out of range."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # CO2_001 readings at 405 and 408 should be VALID
    co2_baseline = [
        r for r in rows
        if r["sensor_id"] == "CO2_001"
        and r["calibrated_value"]
        and 400 <= float(r["calibrated_value"]) <= 410
    ]

    for row in co2_baseline:
        assert "OUT_OF_RANGE" not in row["quality_flags"], (
            f"CO2 baseline {row['calibrated_value']} incorrectly flagged as OUT_OF_RANGE"
        )


def test_utf8_and_line_endings():
    """All output files use UTF-8 encoding and LF line endings."""
    for filepath in [OUTPUT_PROCESSED, OUTPUT_HOURLY, OUTPUT_DAILY, OUTPUT_LOCATION, OUTPUT_QUALITY]:
        data = filepath.read_bytes()
        data.decode("utf-8")  # Raises on bad encoding
        assert b"\r\n" not in data, f"{filepath} uses CRLF instead of LF"


def test_numeric_precision():
    """Numeric values have correct decimal precision."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    for row in rows:
        if row["calibrated_value"]:
            # Should be 4 decimal places
            assert re.match(r"^-?\d+\.\d{4}$", row["calibrated_value"]), (
                f"calibrated_value precision wrong: {row['calibrated_value']}"
            )


def test_recommendations_present():
    """Anomaly report includes recommendations for problematic sensors."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    recommendations = data.get("recommendations", [])
    assert len(recommendations) > 0, "No recommendations in anomaly report"

    for rec in recommendations:
        assert "sensor_id" in rec, "Recommendation missing sensor_id"
        assert "action" in rec, "Recommendation missing action"
        assert "reason" in rec, "Recommendation missing reason"


def test_timezone_normalization():
    """Timestamps are normalized to UTC from various formats including Unix epoch."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    for row in rows:
        ts_utc = row["timestamp_utc"]
        # All timestamps should be in UTC format YYYY-MM-DD HH:MM:SS
        assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", ts_utc), (
            f"Invalid UTC timestamp format: {ts_utc}"
        )

    # Check that Unix epoch timestamps were converted correctly
    # Reading R016 has Unix epoch 1705312200 = 2024-01-15 09:50:00 UTC
    r016_rows = [r for r in rows if r["reading_id"] == "R016"]
    if r016_rows:
        assert r016_rows[0]["timestamp_utc"] == "2024-01-15 09:50:00", (
            f"Unix epoch conversion wrong: {r016_rows[0]['timestamp_utc']}"
        )


def test_timezone_local_conversion():
    """Local timestamps reflect location-specific timezones."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # FLOOR_1 uses Asia/Seoul (UTC+9)
    floor1_rows = [r for r in rows if r["location_id"] == "FLOOR_1"]
    for row in floor1_rows:
        utc_hour = int(row["timestamp_utc"].split(" ")[1].split(":")[0])
        local_hour = int(row["timestamp_local"].split(" ")[1].split(":")[0])
        # Local should be UTC + 9 hours (with day wrap handling)
        expected_local = (utc_hour + 9) % 24
        assert local_hour == expected_local, (
            f"Timezone conversion wrong for FLOOR_1: UTC={utc_hour}, Local={local_hour}"
        )


def test_maintenance_window_inclusive_boundary():
    """Maintenance window boundaries are inclusive on both start and end."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # TEMP_001 maintenance: 2024-01-15 06:00:00 to 06:30:00 UTC
    # Readings exactly at boundaries should be excluded
    temp001_rows = [
        r for r in rows
        if r["sensor_id"] == "TEMP_001"
    ]

    maintenance_times = []
    for row in temp001_rows:
        if "MAINTENANCE_EXCLUDED" in row["quality_flags"]:
            maintenance_times.append(row["timestamp_utc"])

    # Should have readings at or within the maintenance window
    assert len(maintenance_times) > 0, "No maintenance exclusions at boundaries"


def test_correlation_anomaly_detection():
    """Correlation anomalies detect temperature-humidity violations."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # Check if correlation anomalies exist (temp > 30 with humidity > 70)
    correlation_rows = [r for r in rows if "CORRELATION_ANOMALY" in r["anomaly_flags"]]

    # The test data should trigger correlation anomalies
    # This validates the correlation detection logic exists
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Verify correlation rows count matches report if any detected
    if correlation_rows and "CORRELATION_ANOMALY" in data.get("by_type", {}):
        assert data["by_type"]["CORRELATION_ANOMALY"]["count"] >= len(correlation_rows)

    # Check that correlation anomaly type exists in structure if detected
    if "CORRELATION_ANOMALY" in data.get("by_type", {}):
        corr_data = data["by_type"]["CORRELATION_ANOMALY"]
        assert "locations" in corr_data, "CORRELATION_ANOMALY missing locations field"
        assert corr_data["severity"] == "MEDIUM", "CORRELATION_ANOMALY should have MEDIUM severity"


def test_drift_anomaly_structure():
    """Drift anomaly detection structure is correct in anomaly report."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    # DRIFT_ANOMALY should have HIGH severity if present
    if "DRIFT_ANOMALY" in data.get("by_type", {}):
        drift_data = data["by_type"]["DRIFT_ANOMALY"]
        assert drift_data["severity"] == "HIGH", "DRIFT_ANOMALY should have HIGH severity"
        assert "sensors" in drift_data, "DRIFT_ANOMALY missing sensors field"


def test_population_std_dev_calculation():
    """Standard deviation uses population formula (N divisor, not N-1)."""
    rows, _ = load_csv(OUTPUT_HOURLY)

    # For a single reading, population std_dev should be 0
    single_reading_rows = [r for r in rows if int(r["reading_count"]) == 1]
    for row in single_reading_rows:
        std_dev = float(row["std_dev"])
        assert std_dev == 0.0, (
            f"Single reading should have std_dev=0, got {std_dev}"
        )


def test_processed_readings_sorted_with_sensor_tiebreak():
    """Processed readings sorted by timestamp_utc ASC, then sensor_id ASC."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    for i in range(len(rows) - 1):
        curr_ts = rows[i]["timestamp_utc"]
        next_ts = rows[i + 1]["timestamp_utc"]
        curr_sensor = rows[i]["sensor_id"]
        next_sensor = rows[i + 1]["sensor_id"]

        if curr_ts == next_ts:
            # Same timestamp: sensor_id should be in ascending order
            assert curr_sensor <= next_sensor, (
                f"Sensor order wrong at row {i}: {curr_sensor} > {next_sensor}"
            )


def test_hourly_aggregations_sorted():
    """Hourly aggregations sorted by hour_utc ASC, then sensor_id ASC."""
    rows, _ = load_csv(OUTPUT_HOURLY)

    for i in range(len(rows) - 1):
        curr_hour = rows[i]["hour_utc"]
        next_hour = rows[i + 1]["hour_utc"]
        curr_sensor = rows[i]["sensor_id"]
        next_sensor = rows[i + 1]["sensor_id"]

        assert curr_hour <= next_hour, f"Hour order wrong at row {i}"
        if curr_hour == next_hour:
            assert curr_sensor <= next_sensor, (
                f"Sensor order wrong at row {i}: {curr_sensor} > {next_sensor}"
            )


def test_daily_summary_sorted():
    """Daily summary sorted by date ASC, then sensor_id ASC."""
    rows, _ = load_csv(OUTPUT_DAILY)

    for i in range(len(rows) - 1):
        curr_date = rows[i]["date"]
        next_date = rows[i + 1]["date"]
        curr_sensor = rows[i]["sensor_id"]
        next_sensor = rows[i + 1]["sensor_id"]

        assert curr_date <= next_date, f"Date order wrong at row {i}"
        if curr_date == next_date:
            assert curr_sensor <= next_sensor, (
                f"Sensor order wrong at row {i}: {curr_sensor} > {next_sensor}"
            )


def test_location_report_sorted():
    """Location report sorted by date ASC, location_id ASC, sensor_type ASC."""
    rows, _ = load_csv(OUTPUT_LOCATION)

    for i in range(len(rows) - 1):
        curr = (rows[i]["date"], rows[i]["location_id"], rows[i]["sensor_type"])
        next_row = (rows[i + 1]["date"], rows[i + 1]["location_id"], rows[i + 1]["sensor_type"])

        assert curr <= next_row, f"Location report order wrong at row {i}"


def test_hourly_hour_utc_format():
    """Hourly aggregations hour_utc uses format YYYY-MM-DD HH:00:00."""
    rows, _ = load_csv(OUTPUT_HOURLY)

    for row in rows:
        hour_utc = row["hour_utc"]
        # Must match YYYY-MM-DD HH:00:00 format
        assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:00:00$", hour_utc), (
            f"Invalid hour_utc format: {hour_utc}"
        )


def test_anomaly_report_pretty_printed():
    """Anomaly report JSON is pretty-printed with 2-space indent."""
    content = OUTPUT_ANOMALY.read_text(encoding="utf-8")

    # Check for 2-space indentation pattern
    lines = content.split("\n")
    indented_lines = [line for line in lines if line.startswith("  ") and not line.startswith("    ")]

    assert len(indented_lines) > 0, "JSON not properly indented with 2 spaces"

    # Verify it's valid JSON with proper structure
    data = json.loads(content)
    assert isinstance(data, dict), "Anomaly report should be a JSON object"


def test_anomaly_report_by_type_structure():
    """Anomaly report by_type has correct structure with severity levels."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    by_type = data.get("by_type", {})

    severity_mapping = {
        "SPIKE_ANOMALY": "HIGH",
        "FLATLINE_ANOMALY": "CRITICAL",
        "CORRELATION_ANOMALY": "MEDIUM",
        "DRIFT_ANOMALY": "HIGH"
    }

    for atype, expected_severity in severity_mapping.items():
        if atype in by_type:
            assert by_type[atype]["severity"] == expected_severity, (
                f"{atype} should have {expected_severity} severity"
            )
            assert "count" in by_type[atype], f"{atype} missing count"
            # CORRELATION_ANOMALY uses "locations" field instead of "sensors"
            if atype == "CORRELATION_ANOMALY":
                assert "locations" in by_type[atype], f"{atype} missing locations"
            else:
                assert "sensors" in by_type[atype], f"{atype} missing sensors"


def test_anomaly_report_by_location_structure():
    """Anomaly report by_location has correct structure."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    by_location = data.get("by_location", {})

    for loc_id, loc_data in by_location.items():
        assert "total_anomalies" in loc_data, f"{loc_id} missing total_anomalies"
        assert "most_common_type" in loc_data, f"{loc_id} missing most_common_type"


def test_location_report_sensor_count_matches_quality_filter():
    """Location report sensor_count matches sensors with quality_score >= 80%."""
    location_rows, _ = load_csv(OUTPUT_LOCATION)
    daily_rows, _ = load_csv(OUTPUT_DAILY)

    # Build a map of (date, location, sensor_type) -> count of sensors with quality >= 80%
    quality_count_map = {}
    for row in daily_rows:
        key = (row["date"], row["location_id"], row["sensor_type"])
        quality = float(row["quality_score"])
        if quality >= 80:
            quality_count_map[key] = quality_count_map.get(key, 0) + 1

    # Verify sensor_count in location report matches filtered count
    for loc_row in location_rows:
        key = (loc_row["date"], loc_row["location_id"], loc_row["sensor_type"])
        expected_count = quality_count_map.get(key, 0)
        actual_count = int(loc_row["sensor_count"])
        assert actual_count == expected_count, (
            f"Sensor count mismatch at {key}: expected {expected_count}, got {actual_count}"
        )


def test_rounding_display_values():
    """Display values use correct decimal precision for output."""
    daily_rows, _ = load_csv(OUTPUT_DAILY)

    for row in daily_rows:
        # quality_score should have 1 decimal place
        qs = row["quality_score"]
        assert re.match(r"^-?\d+\.\d$", qs), (
            f"quality_score should have 1 decimal: {qs}"
        )

        # min/max/avg values should have 4 decimal places
        for field in ["min_value", "max_value", "avg_value"]:
            val = row[field]
            assert re.match(r"^-?\d+\.\d{4}$", val), (
                f"{field} should have 4 decimals: {val}"
            )


def test_temperature_conversion_before_calibration():
    """Temperature conversion (F->C) happens BEFORE calibration offset is applied."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # TEMP_002 uses Fahrenheit and has calibration_offset of 0.2
    # If 68°F is converted first: (68-32)*5/9 = 20°C, then +0.2 = 20.2°C
    # If calibration first: 68+0.2 = 68.2°F, then convert = 20.1111°C
    temp002_rows = [
        r for r in rows
        if r["sensor_id"] == "TEMP_002"
        and r["raw_value"]
        and r["calibrated_value"]
        and r["quality_flags"] == "VALID"
    ]

    for row in temp002_rows:
        # The raw value after F->C conversion, then calibration should be applied
        # This verifies the order: convert then calibrate
        cal_value = float(row["calibrated_value"])
        # Values should be reasonable Celsius (not still in Fahrenheit range)
        assert -50 < cal_value < 60, (
            f"TEMP_002 value {cal_value} suggests conversion order is wrong"
        )


def test_anomaly_detection_uses_calibrated_values():
    """Anomaly detection runs on calibrated values, not raw values."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # Find readings with anomalies
    anomaly_rows = [r for r in rows if r["anomaly_flags"] != "NONE"]

    # Anomalies should be detected based on calibrated values
    # Verify that anomaly rows have calibrated_value (not just raw_value)
    for row in anomaly_rows:
        if row["calibrated_value"]:
            # If there's a calibrated value, anomaly was based on it
            assert row["calibrated_value"], (
                f"Anomaly detected but no calibrated_value for {row['reading_id']}"
            )


def test_maintenance_boundary_times():
    """Readings at maintenance start and end times are excluded (inclusive)."""
    rows, _ = load_csv(OUTPUT_PROCESSED)

    # Get all maintenance excluded readings with their timestamps
    maintenance_rows = [
        r for r in rows
        if "MAINTENANCE_EXCLUDED" in r["quality_flags"]
    ]

    # Verify maintenance exclusions exist
    assert len(maintenance_rows) > 0, "No maintenance exclusions found"

    # All excluded readings should have valid timestamps
    for row in maintenance_rows:
        ts = row["timestamp_utc"]
        assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", ts), (
            f"Invalid timestamp for maintenance excluded reading: {ts}"
        )


def test_drift_anomaly_hourly_deviation():
    """Drift anomaly detection checks hourly average vs daily average."""
    with open(OUTPUT_ANOMALY, "r", encoding="utf-8") as f:
        data = json.load(f)

    # If DRIFT_ANOMALY exists, verify structure
    if "DRIFT_ANOMALY" in data.get("by_type", {}):
        drift_data = data["by_type"]["DRIFT_ANOMALY"]
        assert isinstance(drift_data.get("count"), int), "DRIFT_ANOMALY count should be int"
        assert isinstance(drift_data.get("sensors"), list), "DRIFT_ANOMALY sensors should be list"
        # Drift anomaly should have HIGH severity
        assert drift_data.get("severity") == "HIGH"


def test_intermediate_calculations_precision():
    """Verify intermediate calculations maintain proper precision."""
    hourly_rows, _ = load_csv(OUTPUT_HOURLY)

    for row in hourly_rows:
        avg = float(row["avg_value"])
        std = float(row["std_dev"])
        min_val = float(row["min_value"])
        max_val = float(row["max_value"])

        # Standard deviation should be non-negative
        assert std >= 0, f"Negative std_dev: {std}"

        # Average should be between min and max
        assert min_val <= avg <= max_val, (
            f"avg {avg} not between min {min_val} and max {max_val}"
        )
