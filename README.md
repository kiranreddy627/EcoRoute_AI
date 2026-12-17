# EcoRoute AI

An end-to-end smart waste collection demo based on the project documentation:
Flask + SQLite telemetry, fill forecasting, cautious waste-image handling,
capacity-constrained route planning, collection logs, CSV export, and a
responsive operations dashboard.

## Run locally

<<<<<<< HEAD
The project supports Python 3.11, 3.12, and 3.13. Python 3.13 is the default
in `.python-version`; it is not the only supported version. From PowerShell,
open this project folder and install [uv](https://docs.astral.sh/uv/getting-started/installation/)
if it is not already installed:

```powershell
py -m pip install uv
```

Then set up and run the app:

```powershell
uv sync
uv run python run.py
```

uv creates `.venv`, installs a compatible Python if needed, and installs the
project dependencies. To use a specific supported Python, pass it to `uv sync`,
for example:

```powershell
uv sync --python 3.12
uv run python run.py
```

You can also use an already-installed Python 3.11-3.13 without uv:

```powershell
py -3.12 -m venv .venv
=======
Requires Python 3.10 or newer.

```powershell
py -m venv .venv
>>>>>>> origin/master
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

<<<<<<< HEAD
Replace `3.12` with the supported version installed on your system.

=======
>>>>>>> origin/master
Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The project overview and
full internal API reference are available at [http://127.0.0.1:5000/about](http://127.0.0.1:5000/about).
The first run creates
`backend/ecoroute.db` and seeds 48 clearly synthetic bins across Hyderabad,
Bengaluru, and Mumbai with recent readings. Use the dashboard's city selector to
switch the network shown and route plans.
Delete that database file to reset the demo. To run without sample records, set
`SEED_DEMO_DATA=False` in `backend/app.py` before startup.

Map tiles and chart libraries are loaded from their public CDNs; all application
logic and persistence run locally. Set `ECOROUTE_SECRET_KEY` for deployments.

## What is implemented

- **Bin monitoring:** Register bins, ingest validated HTTPS/REST telemetry, store
  readings, derive Normal / Warning / Critical status, and raise overflow, gas,
  low-battery, and offline alerts.
- **Fill prediction:** A cached Scikit-learn GradientBoostingRegressor is trained
  on deterministic synthetic fill behaviour and reports its own holdout metrics.
  Those metrics describe the generated data only and are not field performance.
- **Waste classification:** JPG, PNG, and WebP uploads are validated and recorded.
  A `CNNModelHook` extension point accepts trained model predictions. Without a
<<<<<<< HEAD
  compatible model artifact, scans are saved as `Uncertain` and never activate a
  sorter. The bundled joblib models were trained with scikit-learn 1.9.1, which
  is pinned in the dependency manifests because serialized estimators may not
  load across scikit-learn versions. If loading fails, the app logs the error and
  continues with manual review. Train the optional Kaggle image model using the
  instructions below.
=======
  model artifact, scans are saved as `Uncertain` and never activate a sorter.
  Train the optional Kaggle image model using the instructions below.
>>>>>>> origin/master
- **Route planning:** Selects bins above the fill threshold, with a gas alarm, or
  forecast to fill during the shift; uses angular sweep grouping, nearest-neighbour
  tours, and 2-opt improvement under each truck's weight capacity. Distance uses
  straight-line haversine estimates, not road-network directions. Each route
  also provides Google Maps navigation links with the ordered bin stops; routes
  longer than four stops are split into consecutive navigation segments.
- **Collections and exports:** Record completed collections, reset the bin's fill
  state, persist plans and activity in SQLite, and download CSV history.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET | `/api/dashboard?city=Hyderabad` | Selected city's bins, active alerts, readings, and summary |
| GET / POST | `/api/bins` | List or register bins |
| POST | `/api/telemetry` | Validate and store a device reading |
| GET | `/api/predict-fill/<bin_id>` | Forecast time to full |
| POST | `/api/classify` | Upload an image as multipart field `image` |
| POST | `/api/routes/plan` | Create and persist capacity-aware tours |
| POST | `/api/collections` | Record a pickup and reset its bin |
| GET | `/api/alerts?active=false` | List alerts (include resolved alerts) |
| GET | `/api/export-csv` | Download telemetry, scans, routes, collections, and alerts |

The browser pages are `GET /` (dashboard) and `GET /about` (project and API guide).
`POST /api/routes/plan` accepts a `city` field; if omitted, it plans Hyderabad.
Each returned route includes ordered Google Maps navigation segments.

Example telemetry:

```json
{
  "device_id": "BIN-023",
  "fill_pct": 88,
  "weight_kg": 105.6,
  "gas_ppm": 410,
  "lid_open": false,
  "lat": 17.385,
  "lon": 78.4867,
  "battery_v": 3.92,
  "ts": "2026-12-06T09:15:00Z"
}
```

Bins must first be registered with `POST /api/bins`. Gas alarm defaults to 1000
ppm and offline status defaults to 60 minutes; both are configurable in
`create_app`.

## Kaggle data integration

Kaggle data is not fetched automatically by the running app. Download the
datasets yourself using Kaggle's CLI after configuring your Kaggle API token;
the token and downloaded data remain local and should not be committed.

### Train image scanning

The [CC BY 4.0 New Trash Classification Dataset](https://www.kaggle.com/datasets/glhdamar/new-trash-classfication-dataset)
contains labeled images for cardboard, plastic, paper, metal, glass, organic,
e-waste, textile, and trash. Download and train a local histogram-gradient-boosting
classifier over HOG and RGB image features:

```powershell
python -m pip install kaggle
kaggle datasets download -d glhdamar/new-trash-classfication-dataset -p data/kaggle --unzip
python scripts/train_waste_classifier.py --dataset data/kaggle
python run.py
```

The training step writes `models_store/waste_classifier.joblib`; the app loads
<<<<<<< HEAD
it on startup and retries loading when the health endpoint or a scan is requested
if training completed after startup. Refresh the dashboard after training to
update its classifier status. E-waste maps to Hazardous / E-waste, organic maps to Wet-Organic,
=======
it on startup. E-waste maps to Hazardous / E-waste, organic maps to Wet-Organic,
>>>>>>> origin/master
and textile/trash map to Uncertain/manual review. The dataset is attributed to
Damar Galih and is licensed CC BY 4.0; it also combines images from its listed
source datasets. The model uses a held-out validation split and reports its
accuracy, but that score is not a real-world guarantee. Textile and trash map to Uncertain for manual review. Manual sorting remains
required for uncertain/low-confidence scans; connect physical servo hardware
separately.

### Import IoT telemetry

The [CC0 Waste Management Dataset](https://www.kaggle.com/datasets/commcollabs/waste-management-dataset)
describes 20,000 tabular observations with bin fill, weight, GPS, zone, and
battery fields. Download it and preview the import:

```powershell
kaggle datasets download -d commcollabs/waste-management-dataset -p data/kaggle --unzip
python scripts/import_kaggle_telemetry.py --csv data/kaggle/urban_waste_hotspot_dataset.csv --dry-run
python scripts/import_kaggle_telemetry.py --csv data/kaggle/urban_waste_hotspot_dataset.csv
```

The importer maps the available columns into EcoRoute bins/readings. If the CSV
has timestamps, it imports timestamped readings; this dataset description does
not list a timestamp, so it imports only the last CSV row per bin as a current
snapshot instead of inventing a time series. `battery_level` percentages are
converted to an estimated voltage. `odor_sensor_level` is not treated as ppm;
gas alarms require an actual `gas_ppm` column or device telemetry. Demo seed
records remain separate from imported `KAGGLE-*` bins.

No Kaggle dataset is needed to run the app: by default, it uses synthetic demo
telemetry and manual review for scans until you train the optional image model.

## Tests

```powershell
python -m pytest
```
