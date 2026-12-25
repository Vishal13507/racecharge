"""From sensor error to lost km, for a solar car.

Charge error -> reserve the driver must keep -> km that can't be used.
All car numbers live in car.csv and all sensor numbers in sensors.csv. Change them there.
"""
import csv
import json
import math

from battery_data import HERE, load_cell

NO_SENSOR = "No current sensor"
RULES = {
    "every part": "Every sensor that meets its datasheet: all limits add up the bad way at once.",
    "95 in 100": "95 of 100 sensors: each limit is taken as 3 standard deviations, combined by chance.",
}


def load_car():
    with open(HERE / "car.csv", encoding="utf-8") as f:
        return {row["name"]: float(row["value"]) for row in csv.DictReader(f)}


def load_sensors():
    """Sensors as dictionaries. A blank cell means the datasheet gives no value: it becomes None."""
    with open(HERE / "sensors.csv", encoding="utf-8") as f:
        sensors = list(csv.DictReader(f))
    for s in sensors:
        for key in s:
            if key == "price_usd" or key.startswith(("offset", "gain", "noise", "overload", "range", "in_stock")):
                s[key] = float(s[key]) if s[key] else None
    return sensors


def load_corrector_effect():
    return json.loads((HERE / "results" / "corrector_effect.json").read_text())


def pack(car, cell):
    """Battery amp-hours, energy and full range, built up from one cell."""
    amp_hours = car["cells_in_parallel"] * cell["capacity_ah"]
    wh = amp_hours * car["cells_in_series"] * cell["average_volts"]
    return dict(amp_hours=amp_hours, wh=wh, km=wh / car["wh_per_km"])


def sensor_limits(sensor, car, zeroed=False, after_overload=False):
    """Worst steady error (pack amps), gain error (%) and noise (amps) in a hot battery box."""
    drift = sensor["offset_drift_a_per_c"]
    offset = sensor["offset_a"]
    if zeroed and drift is not None:
        offset = 0.0  # zeroing at rest removes this part; warming up later brings drift back
    offset += (drift or 0.0) * car["degrees_above_25c"]
    if after_overload:
        offset += sensor["overload_offset_a"]
    gain = sensor["gain_percent"]
    gain += (sensor["gain_drift_percent_per_c"] or 0.0) * car["degrees_above_25c"]
    return offset, gain, sensor["noise_a"] or 0.0


def steepest_table_slope(cell):
    """Most % of charge that 1 mV can hide, found at the flattest part of the voltage table."""
    t = cell["rest_table"]
    return max(100 * (c1 - c0) / (1000 * (v1 - v0)) for (c0, v0), (c1, v1) in zip(t, t[1:]))


def error_parts(sensor, car, cell, effect, corrector, **options):
    """Largest charge error from each cause, in % of a full battery."""
    if sensor is None:
        return dict(method=effect["own_without_sensor"], offset=0.0, gain=0.0, noise=0.0,
                    capacity=effect["per_percent_gain"] * car["capacity_error_percent"],
                    voltmeter=effect["per_millivolt"] * car["voltmeter_error_mv"])
    offset, gain, noise = sensor_limits(sensor, car, **options)
    if corrector:
        # The pack sensor's error is shared by the parallel cells.
        n = car["cells_in_parallel"]
        return dict(method=effect["own"],
                    offset=effect["per_amp_offset"] * offset / n,
                    gain=effect["per_percent_gain"] * gain,
                    noise=effect["per_amp_noise"] * noise / n,
                    # A capacity 1% off changes the count just as a gain 1% off does.
                    capacity=effect["per_percent_gain"] * car["capacity_error_percent"],
                    voltmeter=effect["per_millivolt"] * car["voltmeter_error_mv"])
    hours = car["hours_between_resets"]
    amp_hours = pack(car, cell)["amp_hours"]
    return dict(method=0.0,
                offset=100 * offset * hours / amp_hours,           # grows every hour
                gain=gain * car["battery_used_between_resets"],    # grows with charge used
                # Random noise mostly cancels: it grows with the square root of the readings.
                noise=100 * 3 * noise * math.sqrt(hours * 3600 * car["seconds_per_reading"])
                      / 3600 / amp_hours,
                capacity=car["capacity_error_percent"] * car["battery_used_between_resets"],
                # The morning reset reads a rested voltage, so the voltmeter's error starts the day.
                voltmeter=steepest_table_slope(cell) * car["voltmeter_error_mv"])


def reserve_percent(parts, rule="every part"):
    """Charge to keep back so the car isn't stranded, in % of a full battery."""
    if rule == "every part":
        return min(100.0, sum(parts.values()))
    # The method's own error and battery fade are not luck, so they always count in full.
    chance = [parts[k] / 3 for k in ("offset", "gain", "noise", "voltmeter")]
    return min(100.0, parts["method"] + parts["capacity"] + 1.645 * math.sqrt(sum(x * x for x in chance)))


def compare(sensors, car, cell, effect, corrector=True, rule="every part", **options):
    """One row per sensor: reserve, lost km, km gained over no sensor, and km per dollar.

    corrector can be True, False or "best" (whichever keeps the smaller reserve for that sensor).
    """
    full_km = pack(car, cell)["km"]
    none = reserve_percent(error_parts(None, car, cell, effect, True), rule)
    rows = [dict(name=NO_SENSOR, price_usd=0.0, corrector=True, too_small=False, in_stock=True, reserve_percent=none,
                 lost_km=full_km * none / 100, km_gained=0.0, km_per_dollar=0.0,
                 parts=error_parts(None, car, cell, effect, True))]
    for s in sensors:
        choices = [True, False] if corrector == "best" else [corrector]
        tries = [(error_parts(s, car, cell, effect, c, **options), c) for c in choices]
        parts, used = min(tries, key=lambda t: reserve_percent(t[0], rule))
        reserve = reserve_percent(parts, rule)
        gained = full_km * (none - reserve) / 100
        rows.append(dict(name=s["name"], price_usd=s["price_usd"], corrector=used,
                         # Above its range a sensor stops counting. The ranking can't show that.
                         too_small=s["range_a"] < car["peak_pack_amps"],
                         in_stock=s["in_stock"] > 0,
                         reserve_percent=reserve, lost_km=full_km * reserve / 100,
                         km_gained=gained, km_per_dollar=gained / s["price_usd"], parts=parts))
    return rows


def ranking(rows):
    """Sensor names, best km per dollar first."""
    return [r["name"] for r in sorted(rows, key=lambda r: -r["km_per_dollar"])
            if r["name"] != NO_SENSOR]


def best_to_buy_today(rows):
    """Best km per dollar among sensors in stock and big enough for the car. None if there is none."""
    good = [r for r in rows if r["name"] != NO_SENSOR and r["in_stock"] and not r["too_small"]]
    return max(good, key=lambda r: r["km_per_dollar"])["name"] if good else None
