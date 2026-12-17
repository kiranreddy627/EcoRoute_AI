from datetime import datetime, timezone

from backend.extensions import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def isoformat_utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


class Bin(db.Model):
    __tablename__ = "bins"

    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    city = db.Column(
        db.String(80), nullable=False, default="Hyderabad", server_default="Hyderabad"
    )
    zone = db.Column(db.String(80), nullable=False, default="Unassigned")
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)
    capacity_kg = db.Column(db.Float, nullable=False, default=120)
    fill_pct = db.Column(db.Float, nullable=False, default=0)
    weight_kg = db.Column(db.Float, nullable=False, default=0)
    gas_ppm = db.Column(db.Float, nullable=False, default=0)
    lid_open = db.Column(db.Boolean, nullable=False, default=False)
    battery_v = db.Column(db.Float, nullable=False, default=4.0)
    last_seen_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    readings = db.relationship(
        "BinReading", back_populates="bin", cascade="all, delete-orphan"
    )
    alerts = db.relationship("Alert", back_populates="bin")

    def status(self, gas_alert_ppm=1000):
        if self.fill_pct >= 90 or self.gas_ppm >= gas_alert_ppm:
            return "Critical"
        if self.fill_pct >= 70:
            return "Warning"
        return "Normal"

    def to_dict(self, offline_after_minutes=60, gas_alert_ppm=1000):
        now = utc_now()
        online = bool(
            self.last_seen_at
            and (now - self.last_seen_at).total_seconds()
            <= offline_after_minutes * 60
        )
        return {
            "id": self.id,
            "device_id": self.device_id,
            "name": self.name,
            "city": self.city,
            "zone": self.zone,
            "lat": self.lat,
            "lon": self.lon,
            "capacity_kg": self.capacity_kg,
            "fill_pct": round(self.fill_pct, 1),
            "weight_kg": round(self.weight_kg, 1),
            "gas_ppm": round(self.gas_ppm, 1),
            "lid_open": self.lid_open,
            "battery_v": round(self.battery_v, 2),
            "status": self.status(gas_alert_ppm),
            "online": online,
            "last_seen_at": isoformat_utc(self.last_seen_at),
        }


class BinReading(db.Model):
    __tablename__ = "bin_readings"

    id = db.Column(db.Integer, primary_key=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id"), nullable=False, index=True)
    fill_pct = db.Column(db.Float, nullable=False)
    weight_kg = db.Column(db.Float, nullable=False)
    gas_ppm = db.Column(db.Float, nullable=False, default=0)
    lid_open = db.Column(db.Boolean, nullable=False, default=False)
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)
    battery_v = db.Column(db.Float, nullable=False, default=4.0)
    recorded_at = db.Column(db.DateTime, nullable=False, default=utc_now, index=True)

    bin = db.relationship("Bin", back_populates="readings")

    def to_dict(self):
        return {
            "id": self.id,
            "bin_id": self.bin_id,
            "fill_pct": round(self.fill_pct, 1),
            "weight_kg": round(self.weight_kg, 1),
            "gas_ppm": round(self.gas_ppm, 1),
            "lid_open": self.lid_open,
            "battery_v": round(self.battery_v, 2),
            "recorded_at": isoformat_utc(self.recorded_at),
        }


class WasteScan(db.Model):
    __tablename__ = "waste_scans"

    id = db.Column(db.Integer, primary_key=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id"), nullable=True, index=True)
    filename = db.Column(db.String(255), nullable=False)
    waste_class = db.Column(db.String(40), nullable=False)
    confidence = db.Column(db.Float, nullable=False)
    compartment = db.Column(db.String(40), nullable=False)
    auto_sorted = db.Column(db.Boolean, nullable=False, default=False)
    model_name = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    bin = db.relationship("Bin")

    def to_dict(self):
        return {
            "id": self.id,
            "bin_id": self.bin_id,
            "filename": self.filename,
            "waste_class": self.waste_class,
            "confidence": round(self.confidence, 3),
            "compartment": self.compartment,
            "auto_sorted": self.auto_sorted,
            "model_name": self.model_name,
            "created_at": isoformat_utc(self.created_at),
        }


class RoutePlan(db.Model):
    __tablename__ = "route_plans"

    id = db.Column(db.Integer, primary_key=True)
    truck_count = db.Column(db.Integer, nullable=False)
    capacity_kg = db.Column(db.Float, nullable=False)
    fill_threshold = db.Column(db.Float, nullable=False)
    shift_hours = db.Column(db.Float, nullable=False)
    total_distance_km = db.Column(db.Float, nullable=False, default=0)
    fuel_l = db.Column(db.Float, nullable=False, default=0)
    co2_kg = db.Column(db.Float, nullable=False, default=0)
    plan_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    def to_dict(self):
        import json

        result = json.loads(self.plan_json)
        result.update(
            {
                "id": self.id,
                "total_distance_km": round(self.total_distance_km, 2),
                "fuel_l": round(self.fuel_l, 2),
                "co2_kg": round(self.co2_kg, 2),
                "created_at": isoformat_utc(self.created_at),
            }
        )
        return result


class CollectionLog(db.Model):
    __tablename__ = "collection_logs"

    id = db.Column(db.Integer, primary_key=True)
    route_plan_id = db.Column(
        db.Integer, db.ForeignKey("route_plans.id"), nullable=True, index=True
    )
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id"), nullable=False, index=True)
    truck_id = db.Column(db.String(64), nullable=False)
    weight_kg = db.Column(db.Float, nullable=False)
    distance_km = db.Column(db.Float, nullable=False, default=0)
    collected_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    bin = db.relationship("Bin")

    def to_dict(self):
        return {
            "id": self.id,
            "route_plan_id": self.route_plan_id,
            "bin_id": self.bin_id,
            "truck_id": self.truck_id,
            "weight_kg": round(self.weight_kg, 1),
            "distance_km": round(self.distance_km, 2),
            "collected_at": isoformat_utc(self.collected_at),
        }


class Alert(db.Model):
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id"), nullable=True, index=True)
    alert_type = db.Column(db.String(40), nullable=False)
    severity = db.Column(db.String(20), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    resolved_at = db.Column(db.DateTime, nullable=True)

    bin = db.relationship("Bin", back_populates="alerts")

    def to_dict(self):
        return {
            "id": self.id,
            "bin_id": self.bin_id,
            "device_id": self.bin.device_id if self.bin else None,
            "alert_type": self.alert_type,
            "severity": self.severity,
            "message": self.message,
            "created_at": isoformat_utc(self.created_at),
            "resolved_at": isoformat_utc(self.resolved_at),
        }
