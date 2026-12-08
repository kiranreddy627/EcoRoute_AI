import math
from datetime import timedelta

from backend.extensions import db
from backend.models import Alert, Bin, BinReading, utc_now


def seed_demo_data():
    """Create a deterministic, clearly synthetic 24-bin city-zone demonstration."""
    now = utc_now()
    center_lat, center_lon = 17.3850, 78.4867
    fill_levels = [
        88, 87, 78, 35, 19, 84, 93, 72, 31, 61, 65, 25,
        43, 68, 91, 56, 22, 64, 38, 86, 47, 33, 69, 61,
    ]
    zones = ("Market", "Commercial", "Residential", "Industrial")
    for index, fill in enumerate(fill_levels, start=1):
        angle = index * 2.399
        radius = 0.012 + (index % 5) * 0.004
        lat = center_lat + radius * math.cos(angle)
        lon = center_lon + radius * math.sin(angle)
        zone = zones[(index - 1) % len(zones)]
        capacity = 120.0
        weight = round(capacity * fill / 100 * 0.9, 1)
        device_id = f"BIN-{index:03d}"
        waste_bin = Bin(
            device_id=device_id,
            name=f"{zone} bin {index:02d}",
            zone=zone,
            lat=lat,
            lon=lon,
            capacity_kg=capacity,
            fill_pct=fill,
            weight_kg=weight,
            gas_ppm=1120 if index == 15 else 260 + (index % 5) * 35,
            lid_open=False,
            battery_v=3.55 + (index % 5) * 0.1,
            last_seen_at=now,
        )
        db.session.add(waste_bin)
        db.session.flush()
        for offset in range(12, -1, -1):
            recorded_at = now - timedelta(hours=offset)
            historical_fill = max(0.0, fill - offset * 0.42)
            db.session.add(BinReading(
                bin_id=waste_bin.id,
                fill_pct=historical_fill,
                weight_kg=weight * historical_fill / max(fill, 1),
                gas_ppm=waste_bin.gas_ppm,
                lid_open=False,
                lat=lat,
                lon=lon,
                battery_v=waste_bin.battery_v,
                recorded_at=recorded_at,
            ))
        if fill >= 90:
            db.session.add(
                Alert(
                    bin_id=waste_bin.id,
                    alert_type="overflow_risk",
                    severity="critical",
                    message=f"{device_id} is at {fill}% capacity.",
                )
            )
        if waste_bin.gas_ppm >= 1000:
            db.session.add(
                Alert(
                    bin_id=waste_bin.id,
                    alert_type="gas_alarm",
                    severity="critical",
                    message=f"{device_id} has a high gas reading.",
                )
            )
    db.session.commit()
