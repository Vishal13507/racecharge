"""Is the $7 INA228 always close to the $376 IVT-S when the car only counts charge?

The rules were saved first, in INA228_PLAN.md. core.py and range_model.py are used as they are, corrector off.
Prints everything, and saves results/ina228_cases.csv and results/ina228_varied.csv.
"""
import csv
import functools
import itertools
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

from battery_data import BATTERIES, HERE, load, load_cycle, why_left_out
from get_data import get_one
from range_model import (RULES, energy_below, load_car, load_sensors, pack, parts_counter_alone,
                         reserve_percent, sensor_limits)
from scenarios import run_in_python
from setup_cell import measure_average_volts, measure_capacity, measure_rest_table, slow_case
from wider_test import CASES

CLOSE = 1.0  # % of the range, from the plan
# Each list has the car.csv value in it. "degrees_above_25c" is how far the SENSOR is from 25 C, hot or cold.
VARIED = {
    "reset_error_percent": [0, 1, 1.4, 1.9, 3, 5],
    "hours_between_resets": [1, 3, 9, 18, 36, 54],
    "degrees_above_25c": [0, 20, 40, 45, 60],     # 25, 45, 65, -20 and 85 C
    "battery_used_between_resets": [0.5, 1],
}
# Gain error (%) that the datasheets give and sensors.csv does not have. See the plan.
VERSIONS = {"as listed": 0.0,
            "soldered and aged": 0.50 + 1.00 + 0.08,  # soldering, 2000 h at full load, chip at 0 V
            "aged, chip's own clock": 0.50 + 1.00 + 0.08 + 1.00}
SHUNT_OHM = 0.0005
SHUNT_HEATING = (170 - 70) / 6  # C per watt, from the shunt's power curve: 6 W at 70 C, 0 W at 170 C


@functools.cache  # read the file once
def two_sensors():
    """The INA228 and the IVT-S, from sensors.csv."""
    sensors = load_sensors()
    return [next(s for s in sensors if word in s["name"]) for word in ("INA228", "IVT-S")]


def cell_of(case):
    """The battery at this temperature, from its slow and pulse tests. Same as in setup_cell.py."""
    capacity = round(float(measure_capacity(case)), 4)
    return dict(capacity_ah=capacity, rest_table=measure_rest_table(capacity, case),
                average_volts=round(float(measure_average_volts(case)), 4))


# ---------- Test 1: a whole day, by arithmetic ----------

def day_lost_km(sensor, car, cell, extra_gain=0.0, rule="every part"):
    """Lost km with the counter alone, exactly as range_model.py works it out."""
    sensor = {**sensor, "gain_percent": sensor["gain_percent"] + extra_gain}
    reserve = reserve_percent(parts_counter_alone(sensor, car, cell), rule)
    return pack(car, cell)["km"] * energy_below(reserve, cell) / 100


def day_gap(car, cell, extra_gain=0.0, rule="every part"):
    """How much more the INA228 loses than the IVT-S: (km, % of the range). Minus = it loses less."""
    ina, ivt = two_sensors()
    km = day_lost_km(ina, car, cell, extra_gain, rule) - day_lost_km(ivt, car, cell, rule=rule)
    return km, 100 * km / pack(car, cell)["km"]


def spare_gain(car, cell):
    """How much more gain error (%) the INA228 could have and still be close."""
    low, high = 0.0, 50.0
    if day_gap(car, cell)[1] >= CLOSE:
        return 0.0
    for _ in range(40):  # halve the interval each time
        middle = (low + high) / 2
        low, high = (middle, high) if day_gap(car, cell, middle)[1] < CLOSE else (low, middle)
    return low


# ---------- Test 2: the real lab drives, through core.py ----------

def drive_names(case):
    b = BATTERIES[case[0]]
    names = dict.fromkeys(b["setup"] + b["test"] + ["HWFET"])  # no name twice
    return [n for n in names if not why_left_out(case, n)
            and np.abs(load(n, case)[1]).max() > 0.1]  # the LG's 25 C highway file is empty


def largest_moves(times, amps, sensor, car, cell):
    """Largest and last move of the count, in % of charge, over the four worst mixes of offset and gain."""
    offset, gain, _ = sensor_limits(sensor, car)
    offset /= car["cells_in_parallel"]  # the pack sensor's error is shared by the parallel cells

    def count(measured):
        return np.array(run_in_python(times, measured, times, times, 1.0, cell, use_corrector=False))
    clean = count(amps)
    moves = [100 * np.abs(count(amps * (1 + a * gain / 100) + b * offset) - clean)
             for a in (1, -1) for b in (1, -1)]
    return max(m.max() for m in moves), max(m[-1] for m in moves)


def run_drive(case, name, cell):
    """One drive: hours, how far each sensor's worst error moves the count, and what the shunt would see."""
    car = load_car()
    times, amps, *_ = load_cycle(name, cell["capacity_ah"], case)
    ina, ivt = (largest_moves(times, amps, s, car, cell)[0] for s in two_sensors())
    pack_amps = np.abs(amps) * car["cells_in_parallel"]
    warmer = pack_amps ** 2 * SHUNT_OHM * SHUNT_HEATING  # C, if it warmed up at once
    drift = 100 * 1e-4 * np.average(warmer, weights=pack_amps)  # 100 ppm per C, weighted by charge
    return dict(case=case, name=name, hours=(times[-1] - times[0]) / 3600, ina=ina, ivt=ivt,
                peak_pack_amps=pack_amps.max(), shunt_heat_percent=drift)


def solar_check(case=("LG HG2", 25)):
    """A real slow discharge and the recharge after it, with the INA228's gain error reading low.

    Returns the move (% of charge) when empty and after the recharge, and the charge put back.
    """
    times, amps, _, _, used = load("C20DisCh", case)
    cell, car = cell_of(case), load_car()
    gain = sensor_limits(two_sensors()[0], car)[1] / 100

    def count(measured):
        return np.array(run_in_python(times, measured, times, times, 1.0, cell, use_corrector=False))
    move = 100 * (count(amps * (1 - gain)) - count(amps))
    empty = int(np.argmax(used))
    return move[empty], move[-1], (used[empty] - used[-1]) / cell["capacity_ah"]


# ---------- Everything together ----------

def case_rows(cells, drives):
    """One row per battery and temperature."""
    car = load_car()
    ina, ivt = two_sensors()
    for case, cell in cells.items():
        km = pack(car, cell)["km"]
        gap, percent = day_gap(car, cell)
        mine = [d for d in drives if d["case"] == case]
        highway = [d for d in mine if d["name"].startswith("HWF")]
        worst = max(mine, key=lambda d: d["ina"] - d["ivt"])
        row = dict(battery=case[0], battery_celsius=case[1], range_km=km,
                   day_ina228_km=day_lost_km(ina, car, cell), day_ivts_km=day_lost_km(ivt, car, cell),
                   day_gap_km=gap, day_gap_percent=percent)
        # Two highway drives at one temperature (Panasonic 25 C): show the one with the larger gap.
        h = max(highway, key=lambda d: d["ina"] - d["ivt"]) if highway else None
        for key, value in (("hours", 1), ("ina", km / 100), ("ivt", km / 100)):
            row[f"highway_{key}" + ("" if key == "hours" else "_km")] = h[key] * value if h else None
        row["highway_gap_km"] = (h["ina"] - h["ivt"]) * km / 100 if h else None
        row.update(drives=len(mine), worst_drive=worst["name"],
                   worst_drive_gap_km=(worst["ina"] - worst["ivt"]) * km / 100,
                   worst_drive_gap_percent=worst["ina"] - worst["ivt"],
                   close=bool(percent < CLOSE and worst["ina"] - worst["ivt"] < CLOSE),
                   spare_gain_percent=spare_gain(car, cell))
        for name, extra in VERSIONS.items():
            row[f"gap_km {name}"], row[f"gap_percent {name}"] = day_gap(car, cell, extra)
        yield row


def varied_rows(cells, name, rule):
    """The smallest and largest gap over all 17 cases, for each changed assumption and for all together."""
    base = load_car()
    points = [(key, value, {key: value}) for key, values in VARIED.items() for value in values]
    # Not scored: more than one battery through the counter, if none of the gain error cancelled.
    points += [("battery_used_between_resets", n, {"battery_used_between_resets": n}) for n in (2, 3)]
    # Every combination together, one row for each sensor temperature.
    for values in itertools.product(*VARIED.values()):
        changes = dict(zip(VARIED, values))
        points.append(("all together, degrees_above_25c", changes["degrees_above_25c"], changes))
    groups = defaultdict(list)
    for key, value, changes in points:
        for case, cell in cells.items():
            km, percent = day_gap({**base, **changes}, cell, VERSIONS[name], rule)
            groups[key, value].append((percent, km, case, changes))
    rows = []
    for (key, value), found in groups.items():
        largest = max(found, key=lambda f: f[0])
        rows.append(dict(ina228=name, rule=rule, changed=key, value=value, points=len(found),
                         not_close=sum(f[0] >= CLOSE for f in found),
                         smallest_gap_km=min(f[1] for f in found), largest_gap_km=max(f[1] for f in found),
                         largest_gap_percent=largest[0], worst_case=f"{largest[2][0]} {largest[2][1]} C",
                         worst_settings="; ".join(f"{k}={v}" for k, v in largest[3].items())))
    return rows


def save(name, rows):
    rows = [{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in r.items()}
            for r in rows]
    with open(HERE / "results" / name, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return rows


def get_highway_files():
    """Download the 11 highway drives that get_data.py doesn't list. Good copies are kept."""
    with open(HERE / "highway_manifest.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not get_one(row):
                raise SystemExit(f"Could not get {row['filename']}. Run this again.")


def main():
    get_highway_files()
    with Pool() as pool:
        cells = dict(zip(CASES, pool.map(cell_of, CASES)))
        jobs = [(c, n, cells[c]) for c, names in zip(CASES, pool.map(drive_names, CASES)) for n in names]
        drives = pool.starmap(run_drive, jobs, chunksize=1)
        varied = pool.starmap(varied_rows, [(cells, name, rule) for name in VERSIONS for rule in RULES])
    rows = save("ina228_cases.csv", case_rows(cells, drives))
    varied = save("ina228_varied.csv", [row for part in varied for row in part])

    for r in rows:
        print("  ".join(f"{k}={v}" for k, v in r.items()))
    print(f"\nDrives run: {len(drives)}, {min(d['hours'] for d in drives):.1f} to "
          f"{max(d['hours'] for d in drives):.1f} hours")
    for r in varied:
        print("  ".join(f"{v}" for v in r.values()))
    ina, ivt = two_sensors()
    for s in (ina, ivt):
        over = [d for d in drives if d["peak_pack_amps"] > s["range_a"]]
        print(f"{s['name']}: {len(over)} of {len(drives)} lab drives go over its {s['range_a']:.0f} A")
    hot = max(drives, key=lambda d: d["shunt_heat_percent"])
    print(f"Shunt heating itself: up to {hot['shunt_heat_percent']:.2f}% ({hot['case']} {hot['name']}), "
          f"highway up to {max(d['shunt_heat_percent'] for d in drives if d['name'].startswith('HWF')):.2f}%")
    print("Discharge and recharge, INA228 reading low: move when empty %.2f%%, after recharge %.2f%%, "
          "charge put back %.3f of a battery" % solar_check())


if __name__ == "__main__":
    main()
