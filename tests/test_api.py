import sqlite3
from io import BytesIO
<<<<<<< HEAD
from pathlib import Path
=======
>>>>>>> origin/master
from urllib.parse import parse_qs, urlparse

from PIL import Image

from backend.app import create_app
from backend.extensions import db
from backend.models import Alert, Bin, BinReading, CollectionLog, RoutePlan
from backend.services.classification import classify_image
from scripts.import_kaggle_telemetry import import_csv
from scripts.train_waste_classifier import train
from backend.services.classification import load_kaggle_classifier


def make_client():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_DATA": False,
            "WASTE_MODEL_PATH": "missing-waste-model.joblib",
        }
    )
    return app, app.test_client()


def register_bin(client, device_id="BIN-TEST", **fields):
    payload = {
        "device_id": device_id,
        "name": "Test bin",
        "zone": "Market",
        "lat": 17.3851,
        "lon": 78.4868,
        "capacity_kg": 120,
    }
    payload.update(fields)
    return client.post("/api/bins", json=payload)


def test_telemetry_validates_persists_and_raises_alerts():
    app, client = make_client()
    assert register_bin(client).status_code == 201

    response = client.post(
        "/api/telemetry",
        json={
            "device_id": "BIN-TEST",
            "fill_pct": 96,
            "weight_kg": 110,
            "gas_ppm": 1500,
            "lid_open": False,
            "battery_v": 3.8,
        },
    )

    assert response.status_code == 201
    assert response.json["status"] == "Critical"
    with app.app_context():
        assert BinReading.query.count() == 1
        assert {alert.alert_type for alert in Alert.query.all()} == {
            "overflow_risk",
            "gas_alarm",
        }


def test_invalid_telemetry_is_rejected_without_writing():
    app, client = make_client()
    register_bin(client)

    response = client.post(
        "/api/telemetry",
        json={
            "device_id": "BIN-TEST",
            "fill_pct": 101,
            "weight_kg": 20,
            "gas_ppm": 10,
            "battery_v": 4,
        },
    )

    assert response.status_code == 400
    with app.app_context():
        assert BinReading.query.count() == 0


def test_route_plan_respects_truck_capacity_and_collection_resets_bin():
    app, client = make_client()
    register_bin(client, "BIN-A")
    register_bin(client, "BIN-B", lat=17.386, lon=78.487)
    for device_id, weight in (("BIN-A", 70), ("BIN-B", 65)):
        client.post(
            "/api/telemetry",
            json={
                "device_id": device_id,
                "fill_pct": 80,
                "weight_kg": weight,
                "gas_ppm": 100,
                "battery_v": 4,
            },
        )

    response = client.post(
        "/api/routes/plan",
        json={"truck_count": 1, "capacity_kg": 100, "fill_threshold": 70},
    )
    plan_data = response.json["route_plan"]

    assert response.status_code == 201
    assert plan_data["visited_bins"] == 1
    assert len(plan_data["unassigned_bin_ids"]) == 1
    route = plan_data["routes"][0]
    collected = client.post(
        "/api/collections",
        json={
            "bin_id": route["stops"][0]["bin_id"],
            "truck_id": route["truck_id"],
            "route_plan_id": plan_data["id"],
        },
    )
    assert collected.status_code == 201
    assert collected.json["bin"]["fill_pct"] == 0
    with app.app_context():
        assert RoutePlan.query.count() == 1
        assert CollectionLog.query.count() == 1


def test_city_switch_filters_bins_and_google_maps_follows_stop_order():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_DATA": True,
            "WASTE_MODEL_PATH": "missing-waste-model.joblib",
        }
    )
    client = app.test_client()

    dashboard = client.get("/api/dashboard?city=Bengaluru")

    assert dashboard.status_code == 200
    assert dashboard.json["selected_city"] == "Bengaluru"
    assert set(dashboard.json["cities"]) == {"Bengaluru", "Hyderabad", "Mumbai"}
    assert len(dashboard.json["bins"]) == 12
    assert {item["city"] for item in dashboard.json["bins"]} == {"Bengaluru"}

    response = client.post(
        "/api/routes/plan",
        json={
            "city": "Bengaluru",
            "truck_count": 1,
            "capacity_kg": 2000,
            "fill_threshold": 0,
            "shift_hours": 0,
        },
    )

    assert response.status_code == 201
    plan = response.json["route_plan"]
    assert plan["city"] == "Bengaluru"
    assert plan["depot"] == [12.9716, 77.5946]
    route = plan["routes"][0]
    assert len(route["stops"]) == 12
    assert len(route["navigation_segments"]) == 3
    first_segment = parse_qs(urlparse(route["navigation_segments"][0]).query)
    assert first_segment["destination"] == [
        f"{route['stops'][3]['lat']},{route['stops'][3]['lon']}"
    ]
    assert first_segment["waypoints"] == [
        "|".join(f"{stop['lat']},{stop['lon']}" for stop in route["stops"][:3])
    ]
    assert client.get("/api/dashboard?city=Atlantis").status_code == 400


def test_existing_database_migrates_bins_to_hyderabad_city(tmp_path):
    database_path = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE bins (
                id INTEGER PRIMARY KEY,
                device_id VARCHAR(64) NOT NULL UNIQUE,
                name VARCHAR(120) NOT NULL,
                zone VARCHAR(80) NOT NULL,
                lat FLOAT NOT NULL,
                lon FLOAT NOT NULL,
                capacity_kg FLOAT NOT NULL,
                fill_pct FLOAT NOT NULL,
                weight_kg FLOAT NOT NULL,
                gas_ppm FLOAT NOT NULL,
                lid_open BOOLEAN NOT NULL,
                battery_v FLOAT NOT NULL,
                last_seen_at DATETIME,
                created_at DATETIME NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO bins (device_id, name, zone, lat, lon, capacity_kg, "
            "fill_pct, weight_kg, gas_ppm, lid_open, battery_v, created_at) "
            "VALUES ('BIN-OLD', 'Legacy bin', 'Market', 17.38, 78.48, 120, "
            "50, 60, 200, 0, 4, CURRENT_TIMESTAMP)"
        )

    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
            "SEED_DEMO_DATA": False,
            "WASTE_MODEL_PATH": "missing-waste-model.joblib",
        }
    )

    with app.app_context():
        migrated_bin = Bin.query.filter_by(device_id="BIN-OLD").one()
        assert migrated_bin.city == "Hyderabad"
        assert migrated_bin.name == "Legacy bin"


def test_classification_without_trained_model_never_auto_sorts():
    _app, client = make_client()
    image = Image.new("RGB", (32, 32), color="white")
    upload = BytesIO()
    image.save(upload, format="PNG")
    upload.seek(0)

    response = client.post(
        "/api/classify",
        data={"image": (upload, "item.png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    assert response.json["auto_sorted"] is False
    assert response.json["manual_sort_required"] is True
    assert response.json["confidence"] < 0.65


<<<<<<< HEAD
def test_classification_rejects_image_larger_than_10_mib():
    _app, client = make_client()
    upload = BytesIO(b"x" * (10 * 1024 * 1024 + 1))

    response = client.post(
        "/api/classify",
        data={"image": (upload, "large.png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 413
    assert response.json["error"] == "Image exceeds the 10 MB upload limit."


=======
>>>>>>> origin/master
def test_classification_model_hook_maps_confident_waste_to_compartment():
    class Model:
        def predict(self, _image):
            return "Organic", 0.91

    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_DATA": False,
            "CNN_MODEL_HOOK": Model(),
        }
    )
    client = app.test_client()
    image = Image.new("RGB", (32, 32), color="green")
    upload = BytesIO()
    image.save(upload, format="PNG")
    upload.seek(0)

    response = client.post(
        "/api/classify",
        data={"image": (upload, "food.png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    assert response.json["waste_class"] == "Organic"
    assert response.json["compartment"] == "Wet-Organic"
    assert response.json["auto_sorted"] is True


<<<<<<< HEAD
def test_bundled_classifier_scans_and_saves_result():
    model_path = Path(__file__).resolve().parents[1] / "models_store" / "waste_classifier.joblib"
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_DATA": False,
            "WASTE_MODEL_PATH": str(model_path),
        }
    )
    client = app.test_client()
    image = Image.new("RGB", (160, 160), color=(38, 132, 72))
    upload = BytesIO()
    image.save(upload, format="PNG")
    upload.seek(0)

    response = client.post(
        "/api/classify",
        data={"image": (upload, "sample.png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    assert response.json["model_name"] == "KaggleWasteClassifier"
    assert 0 <= response.json["confidence"] <= 1
    assert response.json["manual_sort_required"] is (
        not response.json["auto_sorted"]
    )
    assert response.json["scan"]["model_name"] == "KaggleWasteClassifier"


=======
>>>>>>> origin/master
def test_kaggle_classifier_training_artifact_loads(tmp_path):
    dataset = tmp_path / "dataset"
    for label, color in (("plastic", "blue"), ("biological", "green")):
        folder = dataset / label
        folder.mkdir(parents=True)
        for index in range(6):
            image = Image.new("RGB", (20 + index, 20 + index), color=color)
            image.save(folder / f"{index}.png")

    model_path = tmp_path / "waste_classifier.joblib"
    result = train(dataset, model_path, max_per_class=6)
    classifier = load_kaggle_classifier(model_path)
    prediction = classifier.predict(Image.new("RGB", (32, 32), color="green"))
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_DATA": False,
            "WASTE_MODEL_PATH": str(model_path),
        }
    )

    assert result["training_images"] == 12
    assert result["model_path"] == str(model_path.resolve())
    assert prediction[0] in {"Organic", "Plastic"}
    assert 0 <= prediction[1] <= 1
    assert app.test_client().get("/api/health").json["waste_classifier_loaded"] is True


<<<<<<< HEAD
def test_classifier_loads_after_training_without_restarting_app(tmp_path):
    model_path = tmp_path / "waste_classifier.joblib"
    dataset = tmp_path / "dataset"
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_DATA": False,
            "WASTE_MODEL_PATH": str(model_path),
        }
    )
    client = app.test_client()
    assert client.get("/api/health").json["waste_classifier_loaded"] is False

    for label, color in (("plastic", "blue"), ("biological", "green")):
        folder = dataset / label
        folder.mkdir(parents=True)
        for index in range(6):
            Image.new("RGB", (20 + index, 20 + index), color=color).save(
                folder / f"{index}.png"
            )
    train(dataset, model_path, max_per_class=6)

    assert client.get("/api/health").json["waste_classifier_loaded"] is True
    image = Image.new("RGB", (32, 32), color="green")
    upload = BytesIO()
    image.save(upload, format="PNG")
    upload.seek(0)
    response = client.post(
        "/api/classify",
        data={"image": (upload, "food.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    assert response.json["model_name"] == "KaggleWasteClassifier"


=======
>>>>>>> origin/master
def test_balanced_kaggle_categories_train_with_manual_review_labels(tmp_path):
    dataset = tmp_path / "dataset"
    categories = {
        "cardboard": "brown",
        "e-waste": "red",
        "glass": "cyan",
        "metal": "gray",
        "organic": "green",
        "paper": "white",
        "plastic": "blue",
        "textile": "purple",
        "trash": "black",
    }
    for label, color in categories.items():
        folder = dataset / label
        folder.mkdir(parents=True)
        for index in range(5):
            Image.new("RGB", (20 + index, 20 + index), color=color).save(
                folder / f"{index}.png"
            )

    result = train(dataset, tmp_path / "balanced.joblib", max_per_class=5)

    assert set(result["classes"]) == {
        "Cardboard",
        "Glass",
        "Hazardous / E-waste",
        "Metal",
        "Organic",
        "Paper",
        "Plastic",
        "Uncertain",
    }


def test_uncertain_model_output_never_auto_sorts():
    class Model:
        def predict(self, _image):
            return "Uncertain", 0.99

    result = classify_image(Image.new("RGB", (16, 16)), Model())

    assert result.auto_sorted is False
    assert result.compartment == "Manual Sort"


def test_kaggle_csv_import_dry_run_uses_snapshot_when_timestamp_missing(tmp_path):
    csv_path = tmp_path / "kaggle.csv"
    csv_path.write_text(
        "bin_id,collection_zone,latitude,longitude,bin_fill_level,waste_weight,battery_level\n"
        "8,Market,17.38,78.48,72,80,65\n"
        "8,Market,17.38,78.48,75,84,60\n"
        "9,Residential,17.39,78.49,40,44,90\n",
        encoding="utf-8",
    )

    result = import_csv(csv_path, dry_run=True)

    assert result["rows_read"] == 3
    assert result["bins"] == 2
    assert result["readings_to_import"] == 2
    assert result["snapshot_mode"] is True
    assert result["dry_run"] is True


def test_csv_export_contains_readings_and_route_history():
    _app, client = make_client()
    register_bin(client)
    client.post(
        "/api/telemetry",
        json={
            "device_id": "BIN-TEST",
            "fill_pct": 75,
            "weight_kg": 80,
            "gas_ppm": 200,
            "battery_v": 4,
        },
    )
    client.post("/api/routes/plan", json={"truck_count": 1})

    response = client.get("/api/export-csv")

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "Reading" in response.get_data(as_text=True)
    assert "Route" in response.get_data(as_text=True)


def test_csv_export_includes_scans_and_collections_without_relationship_errors():
    _app, client = make_client()
    bin_id = register_bin(client).json["bin"]["id"]
    client.post(
        "/api/telemetry",
        json={
            "device_id": "BIN-TEST",
            "fill_pct": 75,
            "weight_kg": 80,
            "gas_ppm": 200,
            "battery_v": 4,
        },
    )
    image = Image.new("RGB", (32, 32), color="white")
    upload = BytesIO()
    image.save(upload, format="PNG")
    upload.seek(0)
    scan = client.post(
        "/api/classify",
        data={"image": (upload, "sample.png"), "bin_id": str(bin_id)},
        content_type="multipart/form-data",
    )
    assert scan.status_code == 201
    collection = client.post("/api/collections", json={"bin_id": bin_id})
    assert collection.status_code == 201

    response = client.get("/api/export-csv")
    exported = response.get_data(as_text=True)

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "Scan" in exported
    assert "Collection" in exported
    assert "BIN-TEST" in exported


def test_dashboard_and_prediction_endpoints_work():
    app, client = make_client()
    register_bin(client)
    client.post(
        "/api/telemetry",
        json={
            "device_id": "BIN-TEST",
            "fill_pct": 75,
            "weight_kg": 80,
            "gas_ppm": 200,
            "battery_v": 4,
        },
    )
    with app.app_context():
        waste_bin = Bin.query.first()
        bin_id = waste_bin.id

    assert client.get("/api/dashboard").json["summary"]["total_bins"] == 1
    prediction = client.get(f"/api/predict-fill/{bin_id}")
    assert prediction.status_code == 200
    assert prediction.json["hours_to_full"] >= 0
    assert prediction.json["model_metrics"]["data_source"] == "synthetic demo data"
    assert client.get("/").status_code == 200
    about = client.get("/about")
    assert about.status_code == 200
    assert "API REFERENCE" in about.get_data(as_text=True)
    assert client.get("/favicon.ico").status_code == 200
