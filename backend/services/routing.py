import math

from backend.services.prediction import estimate_fill_rate, predict_hours_to_full

FUEL_L_PER_KM = 0.4
CO2_KG_PER_L = 2.68
GAS_ALERT_PPM = 1000


def haversine_km(point_a, point_b):
    lat1, lon1 = math.radians(point_a[0]), math.radians(point_a[1])
    lat2, lon2 = math.radians(point_b[0]), math.radians(point_b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 6371.0 * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def _tour_distance(depot, stops):
    points = [depot, *[(stop.lat, stop.lon) for stop in stops], depot]
    return sum(haversine_km(points[i], points[i + 1]) for i in range(len(points) - 1))


def _nearest_neighbour(depot, stops):
    remaining = list(stops)
    ordered = []
    current = depot
    while remaining:
        next_stop = min(
            remaining,
            key=lambda stop: haversine_km(current, (stop.lat, stop.lon)),
        )
        ordered.append(next_stop)
        remaining.remove(next_stop)
        current = (next_stop.lat, next_stop.lon)
    return ordered


def _two_opt(depot, stops):
    best = list(stops)
    best_distance = _tour_distance(depot, best)
    improved = True
    while improved:
        improved = False
        for start in range(len(best) - 1):
            for end in range(start + 1, len(best)):
                candidate = best[:start] + list(reversed(best[start : end + 1])) + best[end + 1 :]
                distance = _tour_distance(depot, candidate)
                if distance + 1e-9 < best_distance:
                    best, best_distance = candidate, distance
                    improved = True
                    break
            if improved:
                break
    return best


def plan_routes(
    bins,
    *,
    depot,
    truck_count,
    capacity_kg,
    fill_threshold=70,
    shift_hours=8,
    current_hour=12,
    weekday=0,
    gas_alert_ppm=GAS_ALERT_PPM,
):
    selected = []
    selection_reasons = {}
    for waste_bin in bins:
        readings = sorted(waste_bin.readings, key=lambda item: item.recorded_at)[-12:]
        rate = estimate_fill_rate(readings)
        forecast = predict_hours_to_full(
            fill_pct=waste_bin.fill_pct,
            rate_pct_per_hour=rate,
            zone=waste_bin.zone,
            hour=current_hour,
            weekday=weekday,
        )["hours_to_full"]
        reasons = []
        if waste_bin.fill_pct >= fill_threshold:
            reasons.append("fill_threshold")
        if waste_bin.gas_ppm >= gas_alert_ppm:
            reasons.append("gas_alarm")
        if forecast <= shift_hours:
            reasons.append("predicted_full_within_shift")
        if reasons:
            selected.append(waste_bin)
            selection_reasons[waste_bin.id] = reasons

    depot = (float(depot[0]), float(depot[1]))
    angular = sorted(
        selected,
        key=lambda item: math.atan2(item.lon - depot[1], item.lat - depot[0]),
    )
    groups = []
    group_weights = []
    unassigned = []
    for waste_bin in angular:
        if waste_bin.weight_kg > capacity_kg:
            unassigned.append(waste_bin)
            continue
        target = next(
            (
                index
                for index, load in enumerate(group_weights)
                if load + waste_bin.weight_kg <= capacity_kg
            ),
            None,
        )
        if target is None and len(groups) < truck_count:
            groups.append([])
            group_weights.append(0.0)
            target = len(groups) - 1
        if target is None:
            unassigned.append(waste_bin)
            continue
        groups[target].append(waste_bin)
        group_weights[target] += waste_bin.weight_kg

    routes = []
    total_distance = 0.0
    for index, group in enumerate(groups, start=1):
        ordered = _two_opt(depot, _nearest_neighbour(depot, group))
        load = sum(item.weight_kg for item in ordered)
        distance = _tour_distance(depot, ordered)
        total_distance += distance
        previous = depot
        stops = []
        for waste_bin in ordered:
            leg_km = haversine_km(previous, (waste_bin.lat, waste_bin.lon))
            stops.append(
                {
                    "bin_id": waste_bin.id,
                    "device_id": waste_bin.device_id,
                    "name": waste_bin.name,
                    "lat": waste_bin.lat,
                    "lon": waste_bin.lon,
                    "weight_kg": round(waste_bin.weight_kg, 1),
                    "fill_pct": round(waste_bin.fill_pct, 1),
                    "selection_reasons": selection_reasons[waste_bin.id],
                    "leg_km": round(leg_km, 3),
                }
            )
            previous = (waste_bin.lat, waste_bin.lon)
        routes.append(
            {
                "truck_id": f"TRUCK-{index:02d}",
                "load_kg": round(load, 1),
                "capacity_kg": round(capacity_kg, 1),
                "distance_km": round(distance, 2),
                "stops": stops,
            }
        )

    fuel = total_distance * FUEL_L_PER_KM
    return {
        "routes": routes,
        "selected_bin_ids": [item.id for item in selected],
        "unassigned_bin_ids": [item.id for item in unassigned],
        "visited_bins": sum(len(route["stops"]) for route in routes),
        "total_distance_km": round(total_distance, 2),
        "fuel_l": round(fuel, 2),
        "co2_kg": round(fuel * CO2_KG_PER_L, 2),
        "distance_basis": "straight-line haversine estimate; not road routing",
    }
