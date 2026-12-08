import math
from datetime import timedelta

from backend.cities import CITY_CENTERS
from backend.extensions import db
from backend.models import Alert, Bin, BinReading, utc_now


def _seed_city_bins(city, prefix, center, fill_levels, critical_indices):
    now = utc_now()
    zones = ("Market", "Commercial", "Residential", "Industrial")
    for index, fill in enumerate(fill_levels, start=1):
        device_id = f"{prefix}-{index:03d}"
        if Bin.query.filter_by(device_id=device_id).first() is not None:
            continue
        angle = index * 2.399
        radius = 0.012 + (index % 5) * 0.004
        lat = center[0] + radius * math.cos(angle)
        lon = center[1] + radius * math.sin(angle)
        zone = zones[(index - 1) % len(zones)]
        capacity = 120.0
        weight = round(capacity * fill / 100 * 0.9, 1)
        gas_ppm = (
            1120
            if index in critical_indices
            else 260 + (index % 5) * 35
        )
        waste_bin = Bin(
            device_id=device_id,
            name=f"{zone} bin {index:02d}",
            city=city,
            zone=zone,
            lat=lat,
            lon=lon,
            capacity_kg=capacity,
            fill_pct=fill,
            weight_kg=weight,
            gas_ppm=gas_ppm,
            lid_open=False,
            battery_v=3.55 + (index % 5) * 0.1,
            last_seen_at=now,
        )
        db.session.add(waste_bin)
        db.session.flush()
        for offset in range(12, -1, -1):
            recorded_at = now - timedelta(hours=offset)
            historical_fill = max(0.0, fill - offset * 0.42)
            db.session.add(
                BinReading(
                    bin_id=waste_bin.id,
                    fill_pct=historical_fill,
                    weight_kg=weight * historical_fill / max(fill, 1),
                    gas_ppm=waste_bin.gas_ppm,
                    lid_open=False,
                    lat=lat,
                    lon=lon,
                    battery_v=waste_bin.battery_v,
                    recorded_at=recorded_at,
                )
            )
        if fill >= 90:
            db.session.add(
                Alert(
                    bin_id=waste_bin.id,
                    alert_type="overflow_risk",
                    severity="critical",
                    message=f"{device_id} is at {fill}% capacity.",
                )
            )
        if gas_ppm >= 1000:
            db.session.add(
                Alert(
                    bin_id=waste_bin.id,
                    alert_type="gas_alarm",
                    severity="critical",
                    message=f"{device_id} has a high gas reading.",
                )
            )
    db.session.commit()


def seed_demo_data():
    """Create deterministic synthetic bin networks for three sample cities."""
    _seed_city_bins(
        "Hyderabad",
        "BIN",
        CITY_CENTERS["Hyderabad"],
        [
            88, 87, 78, 35, 19, 84, 93, 72, 31, 61, 65, 25,
            43, 68, 91, 56, 22, 64, 38, 86, 47, 33, 69, 61,
        ],
        {15},
    )
    _seed_city_bins(
        "Bengaluru",
        "BLR-BIN",
        CITY_CENTERS["Bengaluru"],
        [92, 78, 34, 81, 66, 55, 95, 43, 73, 28, 88, 64],
        {7},
    )
    _seed_city_bins(
        "Mumbai",
        "MUM-BIN",
        CITY_CENTERS["Mumbai"],
        [84, 92, 61, 73, 39, 95, 46, 80, 54, 31, 77, 68],
        {6},
    )
