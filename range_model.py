"""From sensor error to lost km, for a solar car.

Charge error -> reserve the driver must keep -> km that can't be used.
All car numbers live in car.csv and all sensor numbers in sensors.csv. Change them there.
"""
import csv
import json
import math
from statistics import median

from battery_data import HERE, load_cell

NO_SENSOR = "No current sensor"
FULL_CELL_VOLTS = 4.2  # the lab charged every cell to this
RULES = {
    "every part": "Every sensor that meets its datasheet: all limits add up the bad way at once.",
    "95 in 100": "95 of 100 sensors: each limit is taken as 3 standard deviations, combined by chance.",
}

# ---------- Reading the files ----------

MUST_BE_NUMBERS = ["price_usd", "offset_a", "gain_percent", "range_a", "in_stock"]
DIVIDED_BY = ["cells_in_series", "cells_in_parallel", "wh_per_km", "seconds_per_reading"]
MAY_BE_BLANK = ["offset_drift_a_per_c", "gain_drift_percent_per_c", "noise_a",
                "overload_offset_a", "max_volts", "mv_per_amp"]


def read_rows(filename):
    # utf-8-sig also reads files that Excel saved as "CSV UTF-8".
    with open(HERE / filename, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{filename} has no rows.")
    return rows


def read_number(row, key, filename, may_be_blank=False):
    text = (row.get(key) or "").strip()
    if not text and may_be_blank:
        return None
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value >= 0):
        raise ValueError(f"{filename}, {row.get('name')}: {key} must be a plain number, "
                         f"0 or more. It is '{text}'.")
    return value


def load_car():
    car = {row["name"]: read_number(row, "value", "car.csv") for row in read_rows("car.csv")}
    for name in DIVIDED_BY:
        if car[name] == 0:
            raise ValueError(f"car.csv: {name} must be more than 0.")
    return car


def load_sensors():
    """Sensors as dictionaries. None means the datasheet gives no value."""
    sensors = read_rows("sensors.csv")
    for s in sensors:
        for key in MUST_BE_NUMBERS + MAY_BE_BLANK:
            s[key] = read_number(s, key, "sensors.csv", key in MAY_BE_BLANK)
        if s["price_usd"] == 0:
            raise ValueError(f"sensors.csv, {s['name']}: price_usd must be more than 0.")
    return sensors


def load_corrector_effect():
    """One dictionary of effects per test drive."""
    file = HERE / "results" / "corrector_effect.json"
    if not file.exists():
        raise FileNotFoundError(f"{file.name} is missing. Run: python corrector_effect.py")
    return json.loads(file.read_text())


def worst_drive(effect):
    """The largest value of each effect over all test drives."""
    drives = list(effect.values())
    return {key: max(d[key] for d in drives) for key in drives[0]}


# ---------- The battery ----------

def pack(car, cell):
    """Battery amp-hours, energy, range and full voltage, built up from one cell."""
    amp_hours = car["cells_in_parallel"] * cell["capacity_ah"]
    wh = amp_hours * car["cells_in_series"] * cell["average_volts"]
    return dict(amp_hours=amp_hours, wh=wh, km=wh / car["wh_per_km"],
                full_volts=car["cells_in_series"] * FULL_CELL_VOLTS)


def energy_below(percent, cell):
    """% of the battery's energy that sits in its last `percent` of charge.

    It is less than `percent`, because the voltage is lowest when the cell is nearly empty.
    Energy = volts x charge, so add up the area under the voltage table.
    """
    def area(top):
        total = 0.0
        for (c0, v0), (c1, v1) in zip(cell["rest_table"], cell["rest_table"][1:]):
            if top > c0:
                end = min(top, c1)
                v_end = v0 + (v1 - v0) * (end - c0) / (c1 - c0)
                total += (end - c0) * (v0 + v_end) / 2
        return total
    return 100 * area(percent / 100) / area(1.0)


def steepest_table_slope(cell):
    """Most % of charge that 1 mV can hide, found at the flattest part of the voltage table."""
    t = cell["rest_table"]
    return max(100 * (c1 - c0) / (1000 * (v1 - v0)) for (c0, v0), (c1, v1) in zip(t, t[1:]))


# ---------- Error from each cause, in % of a full battery ----------

def sensor_limits(sensor, car, zeroed=False, after_overload=False):
    """Worst steady error (pack amps), gain error (%) and noise (amps) in a hot battery box."""
    offset = sensor["offset_a"]
    if sensor["mv_per_amp"]:  # needs a separate converter chip, which adds its own error
        offset += car["converter_error_mv"] / sensor["mv_per_amp"]
    drift = sensor["offset_drift_a_per_c"]
    if zeroed and drift is not None:
        offset = 0.0  # zeroing at rest removes this part; warming up later brings drift back
    offset += (drift or 0.0) * car["degrees_above_25c"]
    if after_overload:
        offset += sensor["overload_offset_a"] or 0.0
    gain = sensor["gain_percent"]
    gain += (sensor["gain_drift_percent_per_c"] or 0.0) * car["degrees_above_25c"]
    return offset, gain, sensor["noise_a"] or 0.0


def parts_without_sensor(car, effect):
    """Corrector only, always assuming the same average current."""
    return dict(method=effect["own_without_sensor"], offset=0.0, gain=0.0, noise=0.0,
                capacity=effect["per_percent_gain"] * car["capacity_error_percent"],
                voltmeter=effect["per_millivolt"] * car["voltmeter_error_mv"])


def parts_with_corrector(sensor, car, effect, **options):
    """Each effect was measured on the lab drives. Multiply it by this sensor's error."""
    offset, gain, noise = sensor_limits(sensor, car, **options)
    n = car["cells_in_parallel"]  # the pack sensor's error is shared by the parallel cells
    return dict(method=effect["own"],
                offset=effect["per_amp_offset"] * offset / n,
                gain=effect["per_percent_gain"] * gain,
                noise=effect["per_amp_noise"] * noise / n,
                # A capacity 1% off changes the count just as a gain 1% off does.
                capacity=effect["per_percent_gain"] * car["capacity_error_percent"],
                voltmeter=effect["per_millivolt"] * car["voltmeter_error_mv"])


def parts_counter_alone(sensor, car, cell, **options):
    """Plain arithmetic: nothing pulls the count back until the next morning's reset."""
    offset, gain, noise = sensor_limits(sensor, car, **options)
    hours = car["hours_between_resets"]
    amp_hours = pack(car, cell)["amp_hours"]
    used = car["battery_used_between_resets"]
    readings = hours * 3600 / car["seconds_per_reading"]
    return dict(method=car["reset_error_percent"],       # the day starts from a voltage reading
                offset=100 * offset * hours / amp_hours,  # grows every hour
                gain=gain * used,                         # grows with charge used
                # Random noise mostly cancels: it grows with the square root of the readings.
                noise=100 * 3 * noise * math.sqrt(readings) * car["seconds_per_reading"]
                      / 3600 / amp_hours,
                capacity=car["capacity_error_percent"] * used,
                voltmeter=steepest_table_slope(cell) * car["voltmeter_error_mv"])


def reserve_percent(parts, rule="every part"):
    """Charge to keep back so the car isn't stranded, in % of a full battery."""
    if rule == "every part":
        return min(100.0, sum(parts.values()))
    # The method's own error and battery fade are not luck, so they always count in full.
    chance = [parts[k] / 3 for k in ("offset", "gain", "noise", "voltmeter")]
    return min(100.0, parts["method"] + parts["capacity"]
               + 1.645 * math.sqrt(sum(x * x for x in chance)))


# ---------- Comparing sensors ----------

def compare(sensors, car, cell, effect, corrector=True, rule="every part", **options):
    """One row per sensor, with having no sensor first.

    lost_km    km behind the reserve, with each cause taken from the test drive where it is worst
    km_gained  km saved compared with no sensor, on the middle test drive (low and high: range)
    corrector  True, False or "best" (whichever keeps the smaller reserve for that sensor)
    """
    p = pack(car, cell)
    worst = worst_drive(effect)

    def lost_km(parts):
        return p["km"] * energy_below(reserve_percent(parts, rule), cell) / 100

    def parts_of(sensor, drive_effect, use_corrector):
        if use_corrector:
            return parts_with_corrector(sensor, car, drive_effect, **options)
        return parts_counter_alone(sensor, car, cell, **options)

    none = parts_without_sensor(car, worst)
    rows = [dict(name=NO_SENSOR, price_usd=0.0, corrector=True, too_small=False, in_stock=True,
                 low_side_only=False, reserve_percent=reserve_percent(none, rule),
                 lost_km=lost_km(none), km_gained=0.0, gained_low=0.0, gained_high=0.0,
                 km_per_dollar=None, parts=none)]
    for s in sensors:
        choices = [True, False] if corrector == "best" else [corrector]
        used = min(choices, key=lambda c: reserve_percent(parts_of(s, worst, c), rule))
        parts = parts_of(s, worst, used)
        gains = [lost_km(parts_without_sensor(car, e)) - lost_km(parts_of(s, e, used))
                 for e in effect.values()]
        gained = median(gains)
        rows.append(dict(name=s["name"], price_usd=s["price_usd"], corrector=used,
                         # Above its range a sensor stops counting. The km can't show that.
                         too_small=s["range_a"] < car["peak_pack_amps"],
                         # Above its voltage limit it must sit on the battery's negative side.
                         low_side_only=(s["max_volts"] is not None
                                        and s["max_volts"] < p["full_volts"]),
                         in_stock=s["in_stock"] > 0,
                         reserve_percent=reserve_percent(parts, rule), lost_km=lost_km(parts),
                         km_gained=gained, gained_low=min(gains), gained_high=max(gains),
                         # Dividing a loss by a price would make the dearest sensor look best.
                         km_per_dollar=gained / s["price_usd"] if gained > 0 else None,
                         parts=parts))
    return rows


def ranking(rows):
    """Sensor names, best km per dollar first. Sensors that gain nothing go last."""
    return [r["name"] for r in sorted(rows, key=lambda r: (-(r["km_per_dollar"] or 0), r["lost_km"]))
            if r["name"] != NO_SENSOR]


def best_to_buy_today(rows):
    """Best km per dollar among sensors that help, are in stock and fit the car. None if none do."""
    good = [r for r in rows if r["km_per_dollar"] and r["in_stock"] and not r["too_small"]]
    return max(good, key=lambda r: r["km_per_dollar"])["name"] if good else None
