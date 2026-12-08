import argparse
import csv
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import create_app
from backend.extensions import db
from backend.models import Bin, BinReading, utc_now


def _number(row, names, *, default=None, required=False):
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            try:
                number = float(value)
            except (TypeError, ValueError) as error:
                raise ValueError(f"{name} must be numeric, got {value!r}.") from error
            if not math.isfinite(number):
                raise ValueError(f"{name} must be finite.")
            return number
    if required:
        raise ValueError(f"Missing required column; expected one of {', '.join(names)}.")
    return default


def _timestamp(row):
    for name in ("recorded_at", "timestamp", "ts", "datetime"):
        value = row.get(name)
        if value:
            try:
                parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            except ValueError as error:
                raise ValueError(f"{name} must be an ISO-8601 timestamp.") from error
            if parsed.tzinfo:
                return parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
    return None


def _prepare_row(row, line_number):
    normalized = {key.strip().casefold(): value for key, value in row.items() if key}
    source_id = normalized.get("bin_id")
    if not source_id:
        raise ValueError(f"Row {line_number}: bin_id is required.")
    device_id = f"KAGGLE-{source_id.strip()}"
    if len(device_id) > 64:
        raise ValueError(f"Row {line_number}: bin_id is too long.")
    lat = _number(normalized, ("latitude", "lat"), required=True)
    lon = _number(normalized, ("longitude", "lon"), required=True)
    fill_pct = _number(
        normalized, ("bin_fill_level", "fill_pct", "fill_level"), required=True
    )
    weight_kg = _number(
        normalized, ("waste_weight", "weight_kg", "weight"), default=0
    )
    capacity_kg = _number(
        normalized, ("capacity_kg", "bin_capacity_kg"), default=120
    )
    gas_ppm = _number(normalized, ("gas_ppm",), default=0)
    battery_v = _number(normalized, ("battery_v",), default=None)
    if battery_v is None:
        battery_level = _number(normalized, ("battery_level",), default=None)
        if battery_level is None:
            battery_v = 4.0
        else:
            percentage = battery_level * 100 if battery_level <= 1 else battery_level
            battery_v = 3 + 1.2 * min(100, max(0, percentage)) / 100
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError(f"Row {line_number}: coordinates are outside valid ranges.")
    if not 0 <= fill_pct <= 100 or weight_kg < 0 or capacity_kg <= 0:
        raise ValueError(f"Row {line_number}: invalid fill, weight, or capacity.")
    if not 0 <= battery_v <= 5 or gas_ppm < 0:
        raise ValueError(f"Row {line_number}: invalid battery voltage or gas reading.")
    zone = (
        normalized.get("collection_zone")
        or normalized.get("zone")
        or "Kaggle import"
    )
    return {
        "device_id": device_id,
        "name": f"Kaggle bin {source_id.strip()}",
        "zone": zone[:80],
        "lat": lat,
        "lon": lon,
        "fill_pct": fill_pct,
        "weight_kg": weight_kg,
        "capacity_kg": capacity_kg,
        "gas_ppm": gas_ppm,
        "battery_v": battery_v,
        "lid_open": str(normalized.get("lid_open", "")).casefold() in {"true", "1", "yes"},
        "recorded_at": _timestamp(normalized),
    }


def import_csv(csv_path, *, dry_run=False):
    csv_path = Path(csv_path)
    if not csv_path.is_file():
        raise ValueError(f"CSV file not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = {str(header).strip().casefold() for header in (reader.fieldnames or [])}
        required_groups = (
            {"bin_id"},
            {"latitude", "lat"},
            {"longitude", "lon"},
            {"bin_fill_level", "fill_pct", "fill_level"},
        )
        if any(not (group & headers) for group in required_groups):
            raise ValueError(
                "CSV must contain bin_id, latitude/lat, longitude/lon, and "
                "bin_fill_level/fill_pct."
            )
        rows = []
        for line_number, row in enumerate(reader, start=2):
            try:
                rows.append(_prepare_row(row, line_number))
            except ValueError as error:
                raise ValueError(f"Invalid CSV row: {error}") from error

    has_timestamps = bool(
        headers & {"recorded_at", "timestamp", "ts", "datetime"}
    )
    if has_timestamps:
        readings = rows
        snapshot_mode = False
    else:
        latest_by_bin = {}
        for row in rows:
            latest_by_bin[row["device_id"]] = row
        readings = list(latest_by_bin.values())
        snapshot_mode = True

    if dry_run:
        return {
            "source": csv_path.name,
            "rows_read": len(rows),
            "bins": len({row["device_id"] for row in rows}),
            "readings_to_import": len(readings),
            "snapshot_mode": snapshot_mode,
            "dry_run": True,
        }

    app = create_app({"SEED_DEMO_DATA": False})
    with app.app_context():
        existing_bins = {
            waste_bin.device_id: waste_bin
            for waste_bin in Bin.query.filter(
                Bin.device_id.in_({row["device_id"] for row in readings})
            ).all()
        }
        now = utc_now()
        prepared_readings = []
        imported_ids = set()
        for row in readings:
            waste_bin = existing_bins.get(row["device_id"])
            if waste_bin is None:
                waste_bin = Bin(
                    device_id=row["device_id"],
                    name=row["name"],
                    zone=row["zone"],
                    lat=row["lat"],
                    lon=row["lon"],
                    capacity_kg=row["capacity_kg"],
                )
                db.session.add(waste_bin)
                existing_bins[row["device_id"]] = waste_bin
            waste_bin.name = row["name"]
            waste_bin.zone = row["zone"]
            waste_bin.lat = row["lat"]
            waste_bin.lon = row["lon"]
            waste_bin.capacity_kg = row["capacity_kg"]
            waste_bin.fill_pct = row["fill_pct"]
            waste_bin.weight_kg = row["weight_kg"]
            waste_bin.gas_ppm = row["gas_ppm"]
            waste_bin.battery_v = row["battery_v"]
            waste_bin.lid_open = row["lid_open"]
            timestamp = row["recorded_at"] or now
            if waste_bin.last_seen_at is None or timestamp >= waste_bin.last_seen_at:
                waste_bin.last_seen_at = timestamp
            prepared_readings.append((waste_bin, row, timestamp))
            imported_ids.add(waste_bin.device_id)

        db.session.flush()
        existing_keys = {
            (bin_id, recorded_at)
            for bin_id, recorded_at in db.session.query(
                BinReading.bin_id, BinReading.recorded_at
            ).filter(BinReading.bin_id.in_([item[0].id for item in prepared_readings]))
        }
        inserted = 0
        for waste_bin, row, timestamp in prepared_readings:
            key = (waste_bin.id, timestamp)
            if key in existing_keys:
                continue
            db.session.add(
                BinReading(
                    bin_id=waste_bin.id,
                    fill_pct=row["fill_pct"],
                    weight_kg=row["weight_kg"],
                    gas_ppm=row["gas_ppm"],
                    lid_open=row["lid_open"],
                    lat=row["lat"],
                    lon=row["lon"],
                    battery_v=row["battery_v"],
                    recorded_at=timestamp,
                )
            )
            existing_keys.add(key)
            inserted += 1
        db.session.commit()
        return {
            "source": csv_path.name,
            "rows_read": len(rows),
            "bins": len(imported_ids),
            "readings_imported": inserted,
            "snapshot_mode": snapshot_mode,
            "dry_run": False,
        }


def main():
    parser = argparse.ArgumentParser(
        description="Import Kaggle smart-bin telemetry CSV into EcoRoute SQLite."
    )
    parser.add_argument("--csv", required=True, help="Path to extracted Kaggle CSV")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    print(import_csv(args.csv, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
