import csv
import io
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from flask import Blueprint, Response, current_app, jsonify, render_template, request
from PIL import Image, UnidentifiedImageError
from sqlalchemy import desc, or_

from backend.cities import CITY_CENTERS, DEFAULT_CITY
from backend.extensions import db
from backend.models import (
    Alert,
    Bin,
    BinReading,
    CollectionLog,
    RoutePlan,
    WasteScan,
    isoformat_utc,
    utc_now,
)
<<<<<<< HEAD
from backend.services.classification import classify_image, load_kaggle_classifier
=======
from backend.services.classification import classify_image
>>>>>>> origin/master
from backend.services.prediction import estimate_fill_rate, predict_hours_to_full
from backend.services.routing import GAS_ALERT_PPM, plan_routes

api = Blueprint("api", __name__, url_prefix="/api")
web = Blueprint("web", __name__)
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
<<<<<<< HEAD
MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024
=======
>>>>>>> origin/master


def _error(message, status):
    return jsonify({"error": message}), status


def _number(payload, key, *, minimum=None, maximum=None, required=True):
    value = payload.get(key)
    if value is None and not required:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{key} must be a number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{key} must be a number.") from error
    if not math.isfinite(number):
        raise ValueError(f"{key} must be finite.")
    if minimum is not None and number < minimum:
        raise ValueError(f"{key} must be at least {minimum}.")
    if maximum is not None and number > maximum:
        raise ValueError(f"{key} must be no more than {maximum}.")
    return number


def _parse_timestamp(value):
    if value is None:
        return utc_now()
    if not isinstance(value, str):
        raise ValueError("ts must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("ts must be an ISO-8601 timestamp.") from error
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _active_alert(bin_id, alert_type):
    return Alert.query.filter_by(
        bin_id=bin_id, alert_type=alert_type, resolved_at=None
    ).first()


def _set_alert(waste_bin, alert_type, severity, message, active):
    existing = _active_alert(waste_bin.id, alert_type)
    if active and existing is None:
        db.session.add(
            Alert(
                bin_id=waste_bin.id,
                alert_type=alert_type,
                severity=severity,
                message=message,
            )
        )
    elif not active and existing is not None:
        existing.resolved_at = utc_now()


def _refresh_offline_alerts(bins):
    timeout_minutes = current_app.config["OFFLINE_AFTER_MINUTES"]
    now = utc_now()
    for waste_bin in bins:
        offline = (
            waste_bin.last_seen_at is None
            or (now - waste_bin.last_seen_at).total_seconds() > timeout_minutes * 60
        )
        _set_alert(
            waste_bin,
            "device_offline",
            "warning",
            f"{waste_bin.device_id} has not reported recently.",
            offline,
        )


def _serialize_bin(waste_bin):
    return waste_bin.to_dict(
        offline_after_minutes=current_app.config["OFFLINE_AFTER_MINUTES"],
        gas_alert_ppm=current_app.config["GAS_ALERT_PPM"],
    )


<<<<<<< HEAD
def _waste_classifier():
    classifier = current_app.config.get("CNN_MODEL_HOOK")
    if classifier is not None:
        return classifier
    model_path = Path(current_app.config["WASTE_MODEL_PATH"])
    if not model_path.is_file():
        return None
    try:
        classifier = load_kaggle_classifier(model_path)
    except Exception:
        current_app.logger.exception(
            "Could not load the waste classifier at %s; scans will require manual review.",
            model_path,
        )
        return None
    current_app.config["CNN_MODEL_HOOK"] = classifier
    return classifier


=======
>>>>>>> origin/master
def _json_body():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    return payload


@web.get("/")
def dashboard():
    return render_template("dashboard.html")


@web.get("/about")
def about():
    return render_template("about.html")


@web.get("/favicon.ico")
def favicon():
    return current_app.send_static_file("favicon.svg")


@api.get("/health")
def health():
<<<<<<< HEAD
    classifier = _waste_classifier()
=======
    classifier = current_app.config["CNN_MODEL_HOOK"]
>>>>>>> origin/master
    return jsonify(
        {
            "status": "ok",
            "service": "EcoRoute AI",
            "waste_classifier_loaded": classifier is not None,
            "waste_classifier": (
                classifier.__class__.__name__ if classifier is not None else None
            ),
        }
    )


@api.get("/dashboard")
def dashboard_data():
    cities = [
        city
        for (city,) in db.session.query(Bin.city).distinct().order_by(Bin.city).all()
    ]
    if not cities:
        cities = [DEFAULT_CITY]
    requested_city = request.args.get("city")
    selected_city = requested_city or (
        DEFAULT_CITY if DEFAULT_CITY in cities else cities[0] if cities else None
    )
    if requested_city and requested_city not in cities:
        return _error("Unknown city; choose one of the available demo cities.", 400)
    if selected_city is None:
        bins = []
    else:
        bins = Bin.query.filter_by(city=selected_city).order_by(Bin.device_id).all()
    _refresh_offline_alerts(bins)
    bin_ids = [item.id for item in bins]
    alert_query = Alert.query.filter_by(resolved_at=None)
    if bin_ids:
        alert_query = alert_query.filter(
            or_(Alert.bin_id.in_(bin_ids), Alert.bin_id.is_(None))
        )
    else:
        alert_query = alert_query.filter(Alert.bin_id.is_(None))
    alerts = alert_query.order_by(desc(Alert.created_at)).limit(20).all()
    db.session.commit()
    return jsonify(
        {
            "cities": cities,
            "selected_city": selected_city,
            "bins": [_serialize_bin(item) for item in bins],
            "alerts": [item.to_dict() for item in alerts],
            "summary": {
                "total_bins": len(bins),
                "critical_bins": sum(
                    item.status(current_app.config["GAS_ALERT_PPM"]) == "Critical"
                    for item in bins
                ),
                "warning_bins": sum(
                    item.status(current_app.config["GAS_ALERT_PPM"]) == "Warning"
                    for item in bins
                ),
                "offline_bins": sum(
                    not _serialize_bin(item)["online"] for item in bins
                ),
            },
            "recent_readings": [
                item.to_dict()
                for item in BinReading.query.filter(
                    BinReading.bin_id.in_(bin_ids)
                )
                .order_by(desc(BinReading.recorded_at))
                .limit(36)
            ],
        }
    )


@api.route("/bins", methods=["GET", "POST"])
def bins():
    if request.method == "GET":
        results = Bin.query.order_by(Bin.device_id).all()
        _refresh_offline_alerts(results)
        db.session.commit()
        return jsonify({"bins": [_serialize_bin(item) for item in results]})
    try:
        payload = _json_body()
        device_id = payload.get("device_id")
        name = payload.get("name", device_id)
        city = payload.get("city", DEFAULT_CITY)
        zone = payload.get("zone", "Unassigned")
        if not isinstance(device_id, str) or not device_id.strip() or len(device_id) > 64:
            return _error("device_id must be a non-empty string of at most 64 characters.", 400)
        if Bin.query.filter_by(device_id=device_id.strip()).first():
            return _error("A bin with this device_id already exists.", 409)
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            return _error("name must be a non-empty string of at most 120 characters.", 400)
        if not isinstance(zone, str) or not zone.strip() or len(zone) > 80:
            return _error("zone must be a non-empty string of at most 80 characters.", 400)
        if not isinstance(city, str) or not city.strip() or len(city) > 80:
            return _error("city must be a non-empty string of at most 80 characters.", 400)
        waste_bin = Bin(
            device_id=device_id.strip(),
            name=name.strip(),
            city=city.strip(),
            zone=zone.strip(),
            lat=_number(payload, "lat", minimum=-90, maximum=90),
            lon=_number(payload, "lon", minimum=-180, maximum=180),
            capacity_kg=_number(
                payload, "capacity_kg", minimum=1, maximum=100000, required=False
            )
            or 120,
        )
        db.session.add(waste_bin)
        db.session.commit()
        return jsonify({"bin": _serialize_bin(waste_bin)}), 201
    except ValueError as error:
        db.session.rollback()
        return _error(str(error), 400)


@api.post("/telemetry")
def telemetry():
    try:
        payload = _json_body()
        device_id = payload.get("device_id")
        if not isinstance(device_id, str) or not device_id.strip():
            return _error("device_id is required.", 400)
        waste_bin = Bin.query.filter_by(device_id=device_id.strip()).first()
        if waste_bin is None:
            return _error("Unknown device_id; register the bin before sending telemetry.", 404)

        fill_pct = _number(payload, "fill_pct", minimum=0, maximum=100)
        weight_kg = _number(payload, "weight_kg", minimum=0, maximum=100000)
        gas_ppm = _number(payload, "gas_ppm", minimum=0, maximum=100000)
        battery_v = _number(payload, "battery_v", minimum=0, maximum=5)
        lat = _number(payload, "lat", minimum=-90, maximum=90, required=False)
        lon = _number(payload, "lon", minimum=-180, maximum=180, required=False)
        lid_open = payload.get("lid_open", False)
        if not isinstance(lid_open, bool):
            return _error("lid_open must be a boolean.", 400)
        recorded_at = _parse_timestamp(payload.get("ts"))
        waste_bin.fill_pct = fill_pct
        waste_bin.weight_kg = weight_kg
        waste_bin.gas_ppm = gas_ppm
        waste_bin.battery_v = battery_v
        waste_bin.lid_open = lid_open
        waste_bin.lat = lat if lat is not None else waste_bin.lat
        waste_bin.lon = lon if lon is not None else waste_bin.lon
        waste_bin.last_seen_at = recorded_at
        reading = BinReading(
            bin_id=waste_bin.id,
            fill_pct=fill_pct,
            weight_kg=weight_kg,
            gas_ppm=gas_ppm,
            lid_open=lid_open,
            lat=waste_bin.lat,
            lon=waste_bin.lon,
            battery_v=battery_v,
            recorded_at=recorded_at,
        )
        db.session.add(reading)
        _set_alert(
            waste_bin,
            "overflow_risk",
            "critical",
            f"{waste_bin.device_id} is at {fill_pct:.0f}% capacity.",
            fill_pct >= 90,
        )
        gas_limit = current_app.config["GAS_ALERT_PPM"]
        _set_alert(
            waste_bin,
            "gas_alarm",
            "critical",
            f"{waste_bin.device_id} reported {gas_ppm:.0f} ppm gas.",
            gas_ppm >= gas_limit,
        )
        _set_alert(
            waste_bin,
            "low_battery",
            "warning",
            f"{waste_bin.device_id} battery is low ({battery_v:.2f} V).",
            battery_v < 3.3,
        )
        _set_alert(waste_bin, "device_offline", "warning", "", False)
        db.session.commit()
        return jsonify(
            {
                "reading": reading.to_dict(),
                "bin": _serialize_bin(waste_bin),
                "status": waste_bin.status(gas_limit),
            }
        ), 201
    except ValueError as error:
        db.session.rollback()
        return _error(str(error), 400)


@api.get("/predict-fill/<int:bin_id>")
def predict_fill(bin_id):
    waste_bin = db.session.get(Bin, bin_id)
    if waste_bin is None:
        return _error("Bin not found.", 404)
    readings = BinReading.query.filter_by(bin_id=bin_id).order_by(
        BinReading.recorded_at
    ).all()
    rate = estimate_fill_rate(readings[-12:])
    now = utc_now()
    result = predict_hours_to_full(
        fill_pct=waste_bin.fill_pct,
        rate_pct_per_hour=rate,
        zone=waste_bin.zone,
        hour=now.hour,
        weekday=now.weekday(),
    )
    return jsonify(
        {
            "bin_id": waste_bin.id,
            "device_id": waste_bin.device_id,
            "fill_pct": waste_bin.fill_pct,
            "rate_pct_per_hour": round(rate, 2),
            "hours_to_full": result["hours_to_full"],
            "estimated_full_at": isoformat_utc(
                now.replace(tzinfo=None) + timedelta(hours=result["hours_to_full"])
            ),
            "model": "GradientBoostingRegressor",
            "model_metrics": result["model_metrics"],
        }
    )


@api.post("/classify")
def classify():
    upload = request.files.get("image")
    if upload is None or not upload.filename:
        return _error("Upload an image using the 'image' field.", 400)
    extension = Path(upload.filename).suffix.lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        return _error("Supported image types are JPG, PNG, and WebP.", 400)
<<<<<<< HEAD
    upload.stream.seek(0, 2)
    image_size = upload.stream.tell()
    upload.stream.seek(0)
    if image_size > MAX_IMAGE_UPLOAD_BYTES:
        return _error("Image exceeds the 10 MB upload limit.", 413)
=======
>>>>>>> origin/master
    try:
        image = Image.open(upload.stream)
        if image.width * image.height > 20_000_000:
            return _error("Image dimensions exceed the 20-megapixel limit.", 400)
        image.verify()
        upload.stream.seek(0)
        image = Image.open(upload.stream).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return _error("The uploaded file is not a valid image.", 400)
    bin_value = request.form.get("bin_id")
    waste_bin = None
    if bin_value:
        if not bin_value.isdigit():
            return _error("bin_id must be an integer.", 400)
        waste_bin = db.session.get(Bin, int(bin_value))
        if waste_bin is None:
            return _error("Bin not found.", 404)
<<<<<<< HEAD
    hook = _waste_classifier()
=======
    hook = current_app.config.get("CNN_MODEL_HOOK")
>>>>>>> origin/master
    try:
        result = classify_image(image, model_hook=hook)
    except ValueError as error:
        return _error(str(error), 422)
    scan = WasteScan(
        bin_id=waste_bin.id if waste_bin else None,
        filename=Path(upload.filename).name[:255],
        waste_class=result.waste_class,
        confidence=result.confidence,
        compartment=result.compartment,
        auto_sorted=result.auto_sorted,
        model_name=result.model_name,
    )
    db.session.add(scan)
    if result.waste_class == "Hazardous / E-waste" and result.auto_sorted:
        db.session.add(
            Alert(
                bin_id=waste_bin.id if waste_bin else None,
                alert_type="hazardous_waste",
                severity="warning",
                message="Hazardous or e-waste item detected; handle using local safety procedures.",
            )
        )
    db.session.commit()
    return jsonify({"scan": scan.to_dict(), **result.to_dict()}), 201


@api.post("/routes/plan")
def create_route_plan():
    try:
        payload = _json_body()
        city = payload.get("city", DEFAULT_CITY)
        if not isinstance(city, str) or not city.strip() or len(city) > 80:
            return _error("city must be a non-empty string of at most 80 characters.", 400)
        city = city.strip()
        available_cities = {
            name for (name,) in db.session.query(Bin.city).distinct().all()
        }
        if available_cities and city not in available_cities:
            return _error("Unknown city; choose one of the available demo cities.", 400)
        truck_value = payload.get("truck_count", 2)
        if isinstance(truck_value, bool) or not str(truck_value).isdigit():
            return _error("truck_count must be a whole number.", 400)
        truck_count = int(truck_value)
        capacity_kg = _number(
            payload, "capacity_kg", minimum=1, maximum=100000, required=False
        )
        capacity_kg = capacity_kg or 600
        fill_threshold = _number(
            payload, "fill_threshold", minimum=0, maximum=100, required=False
        )
        fill_threshold = 70 if fill_threshold is None else fill_threshold
        shift_hours = _number(
            payload, "shift_hours", minimum=0, maximum=24, required=False
        )
        shift_hours = 8 if shift_hours is None else shift_hours
        if truck_count < 1 or truck_count > 20:
            return _error("truck_count must be between 1 and 20.", 400)
        city_bins = Bin.query.filter_by(city=city).all()
        default_depot = CITY_CENTERS.get(city)
        if default_depot is None and city_bins:
            default_depot = (
                sum(item.lat for item in city_bins) / len(city_bins),
                sum(item.lon for item in city_bins) / len(city_bins),
            )
        default_depot = default_depot or CITY_CENTERS[DEFAULT_CITY]
        depot = payload.get("depot", list(default_depot))
        if not isinstance(depot, list) or len(depot) != 2:
            return _error("depot must be a [latitude, longitude] array.", 400)
        depot_lat = _number({"value": depot[0]}, "value", minimum=-90, maximum=90)
        depot_lon = _number({"value": depot[1]}, "value", minimum=-180, maximum=180)
        result = plan_routes(
            city_bins,
            depot=(depot_lat, depot_lon),
            truck_count=truck_count,
            capacity_kg=capacity_kg,
            fill_threshold=fill_threshold,
            shift_hours=shift_hours,
            gas_alert_ppm=current_app.config["GAS_ALERT_PPM"],
        )
        result["city"] = city
        result["depot"] = [depot_lat, depot_lon]
        for route in result["routes"]:
            route["navigation_segments"] = _google_maps_navigation_segments(
                route["stops"]
            )
        plan = RoutePlan(
            truck_count=truck_count,
            capacity_kg=capacity_kg,
            fill_threshold=fill_threshold,
            shift_hours=shift_hours,
            total_distance_km=result["total_distance_km"],
            fuel_l=result["fuel_l"],
            co2_kg=result["co2_kg"],
            plan_json=json.dumps(result),
        )
        db.session.add(plan)
        db.session.commit()
        return jsonify({"route_plan": plan.to_dict()}), 201
    except (ValueError, TypeError) as error:
        db.session.rollback()
        return _error(str(error), 400)


def _google_maps_navigation_segments(stops):
    segments = []
    start = 0
    while start < len(stops):
        segment_stops = stops[start : start + 4]
        params = {
            "api": "1",
            "destination": f"{segment_stops[-1]['lat']},{segment_stops[-1]['lon']}",
            "travelmode": "driving",
        }
        if start:
            previous = stops[start - 1]
            params["origin"] = f"{previous['lat']},{previous['lon']}"
        if len(segment_stops) > 1:
            params["waypoints"] = "|".join(
                f"{stop['lat']},{stop['lon']}" for stop in segment_stops[:-1]
            )
        segments.append(f"https://www.google.com/maps/dir/?{urlencode(params)}")
        start += 4
    return segments


@api.post("/collections")
def log_collection():
    try:
        payload = _json_body()
        bin_id = payload.get("bin_id")
        if isinstance(bin_id, bool):
            return _error("bin_id must be an integer.", 400)
        try:
            bin_id = int(bin_id)
        except (TypeError, ValueError):
            return _error("bin_id must be an integer.", 400)
        waste_bin = db.session.get(Bin, bin_id)
        if waste_bin is None:
            return _error("Bin not found.", 404)
        truck_id = payload.get("truck_id", "MANUAL")
        if not isinstance(truck_id, str) or not truck_id.strip() or len(truck_id) > 64:
            return _error("truck_id must be a non-empty string of at most 64 characters.", 400)
        route_plan_id = payload.get("route_plan_id")
        plan = None
        leg_km = 0.0
        if route_plan_id is not None:
            if isinstance(route_plan_id, bool) or not str(route_plan_id).isdigit():
                return _error("route_plan_id must be an integer.", 400)
            plan = db.session.get(RoutePlan, int(route_plan_id))
            if plan is None:
                return _error("Route plan not found.", 404)
            route_data = json.loads(plan.plan_json)
            route = next(
                (item for item in route_data["routes"] if item["truck_id"] == truck_id),
                None,
            )
            stop = next(
                (
                    item
                    for item in route["stops"]
                    if item["bin_id"] == waste_bin.id
                ),
                None,
            ) if route else None
            if stop is None:
                return _error("Bin is not assigned to this truck in the route plan.", 400)
            leg_km = float(stop["leg_km"])
        weight = _number(
            payload,
            "weight_kg",
            minimum=0,
            maximum=100000,
            required=False,
        )
        weight = waste_bin.weight_kg if weight is None else weight
        collection = CollectionLog(
            route_plan_id=plan.id if plan else None,
            bin_id=waste_bin.id,
            truck_id=truck_id.strip(),
            weight_kg=weight,
            distance_km=leg_km,
        )
        db.session.add(collection)
        waste_bin.fill_pct = 0
        waste_bin.weight_kg = 0
        waste_bin.last_seen_at = utc_now()
        reading = BinReading(
            bin_id=waste_bin.id,
            fill_pct=0,
            weight_kg=0,
            gas_ppm=waste_bin.gas_ppm,
            lid_open=False,
            lat=waste_bin.lat,
            lon=waste_bin.lon,
            battery_v=waste_bin.battery_v,
            recorded_at=waste_bin.last_seen_at,
        )
        db.session.add(reading)
        for alert_type in ("overflow_risk", "device_offline"):
            _set_alert(waste_bin, alert_type, "warning", "", False)
        db.session.commit()
        return jsonify({"collection": collection.to_dict(), "bin": _serialize_bin(waste_bin)}), 201
    except ValueError as error:
        db.session.rollback()
        return _error(str(error), 400)


@api.get("/alerts")
def alerts():
    active_only = request.args.get("active", "true").lower() != "false"
    query = Alert.query
    if active_only:
        query = query.filter_by(resolved_at=None)
    return jsonify(
        {
            "alerts": [
                item.to_dict()
                for item in query.order_by(desc(Alert.created_at)).limit(200)
            ]
        }
    )


@api.get("/export-csv")
def export_csv():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        ["Record ID", "Type", "Bin / Truck", "Summary", "Metrics", "Severity", "Timestamp"]
    )
    readings = (
        db.session.query(BinReading, Bin.device_id)
        .join(Bin, BinReading.bin_id == Bin.id)
        .order_by(BinReading.recorded_at)
    )
    for reading, device_id in readings:
        writer.writerow(
            [
                reading.id,
                "Reading",
                device_id,
                "Sensor telemetry",
                f"fill={reading.fill_pct:.1f}%; weight={reading.weight_kg:.1f}kg",
                "",
                isoformat_utc(reading.recorded_at),
            ]
        )
    scans = (
        db.session.query(WasteScan, Bin.device_id)
        .outerjoin(Bin, WasteScan.bin_id == Bin.id)
        .order_by(WasteScan.created_at)
    )
    for scan, device_id in scans:
        writer.writerow(
            [
                scan.id,
                "Scan",
                device_id or "",
                scan.waste_class,
                f"confidence={scan.confidence:.3f}; compartment={scan.compartment}",
                "",
                isoformat_utc(scan.created_at),
            ]
        )
    for plan in RoutePlan.query.order_by(RoutePlan.created_at):
        writer.writerow(
            [
                plan.id,
                "Route",
                f"{plan.truck_count} truck(s)",
                "Route plan",
                f"distance={plan.total_distance_km:.2f}km; fuel={plan.fuel_l:.2f}L; CO2={plan.co2_kg:.2f}kg",
                "",
                isoformat_utc(plan.created_at),
            ]
        )
    collections = (
        db.session.query(CollectionLog, Bin.device_id)
        .join(Bin, CollectionLog.bin_id == Bin.id)
        .order_by(CollectionLog.collected_at)
    )
    for collection, device_id in collections:
        writer.writerow(
            [
                collection.id,
                "Collection",
                f"{device_id} / {collection.truck_id}",
                "Bin collected",
                f"weight={collection.weight_kg:.1f}kg; distance={collection.distance_km:.2f}km",
                "",
                isoformat_utc(collection.collected_at),
            ]
        )
    alerts_with_bins = (
        db.session.query(Alert, Bin.device_id)
        .outerjoin(Bin, Alert.bin_id == Bin.id)
        .order_by(Alert.created_at)
    )
    for alert, device_id in alerts_with_bins:
        writer.writerow(
            [
                alert.id,
                "Alert",
                device_id or "",
                alert.message,
                alert.alert_type,
                alert.severity,
                isoformat_utc(alert.created_at),
            ]
        )
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="ecoroute_history.csv"'},
    )
