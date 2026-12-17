from functools import lru_cache

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

ZONE_TYPES = ("Residential", "Commercial", "Market", "Industrial")


def _features(hour, weekday, zone, fill_pct, rate_pct_per_hour, temperature):
    zone_name = zone if zone in ZONE_TYPES else "Residential"
    return [
        float(hour),
        float(weekday),
        *[float(zone_name == item) for item in ZONE_TYPES],
        float(fill_pct),
        float(rate_pct_per_hour),
        float(temperature),
    ]


@lru_cache(maxsize=1)
def _trained_model():
    rng = np.random.default_rng(42)
    rows = []
    targets = []
    for _ in range(2000):
        hour = int(rng.integers(0, 24))
        weekday = int(rng.integers(0, 7))
        zone = ZONE_TYPES[int(rng.integers(0, len(ZONE_TYPES)))]
        fill = float(rng.uniform(5, 98))
        rate = float(rng.uniform(0.25, 4.5))
        temperature = float(rng.uniform(10, 42))
        peak_factor = 1.18 if hour in (7, 8, 9, 17, 18, 19) else 1.0
        weekend_factor = 1.12 if weekday >= 5 and zone in ("Market", "Commercial") else 1.0
        zone_factor = {
            "Residential": 1.0,
            "Commercial": 1.16,
            "Market": 1.28,
            "Industrial": 0.82,
        }[zone]
        effective_rate = rate * peak_factor * weekend_factor * zone_factor
        hours = max(0.0, (100.0 - fill) / effective_rate)
        hours += float(rng.normal(0, 0.35))
        rows.append(_features(hour, weekday, zone, fill, rate, temperature))
        targets.append(max(0.0, hours))

    x_train, x_test, y_train, y_test = train_test_split(
        np.asarray(rows), np.asarray(targets), test_size=0.2, random_state=42
    )
    model = GradientBoostingRegressor(
        n_estimators=250, max_depth=3, random_state=42, loss="huber"
    )
    model.fit(x_train, y_train)
    metrics = {
        "r2": round(float(r2_score(y_test, model.predict(x_test))), 3),
        "mae_hours": round(float(mean_absolute_error(y_test, model.predict(x_test))), 2),
        "training_rows": len(rows),
        "data_source": "synthetic demo data",
    }
    return model, metrics


def predict_hours_to_full(
    *,
    fill_pct,
    rate_pct_per_hour,
    zone,
    hour,
    weekday,
    temperature=24.0,
):
    model, metrics = _trained_model()
    if fill_pct >= 100:
        hours = 0.0
    else:
        row = np.asarray(
            [
                _features(
                    hour,
                    weekday,
                    zone,
                    fill_pct,
                    max(0.1, rate_pct_per_hour),
                    temperature,
                )
            ]
        )
        hours = max(0.0, float(model.predict(row)[0]))
    return {"hours_to_full": round(hours, 2), "model_metrics": metrics}


def estimate_fill_rate(readings):
    """Estimate a non-negative hourly fill rate from timestamped readings."""
    ordered = sorted(readings, key=lambda reading: reading.recorded_at)
    if len(ordered) < 2:
        return 1.2
    first, last = ordered[0], ordered[-1]
    elapsed_hours = (last.recorded_at - first.recorded_at).total_seconds() / 3600
    if elapsed_hours <= 0:
        return 1.2
    return max(0.1, (last.fill_pct - first.fill_pct) / elapsed_hours)
