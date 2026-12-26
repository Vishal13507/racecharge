"""Does the main result hold at other temperatures and on a second battery?

The rules were saved first, in WIDER_TEST_PLAN.md. Results go to results/wider_test.csv.
Uses the C core, which gives the same answers as core.py and is much faster.
"""
import csv
import functools
from multiprocessing import Pool

import numpy as np

from battery_data import HERE, SETUP, TEST, load, load_cell, load_cycle, read_file
from c_core import build, run_cycle_c
from corrector_effect import average_amps_of, measure_drive
from range_model import compare, load_car, load_sensors, pack
from setup_cell import (CORRECTOR_SECONDS, measure_average_volts, measure_capacity,
                        measure_rest_table, score)

# Name in the table, ending of its file names, how its files spell minus
BATTERIES = {"LG HG2": ("LGHG2", "n"), "Samsung 30T": ("IN21700_30T", "-")}
CELSIUS = [25, 40, 10, 0, -10, -20]
CASES = [(battery, c) for battery in BATTERIES for c in CELSIUS]
RESISTANCES = [0.005, 0.010, 0.015, 0.020, 0.025, 0.030, 0.035, 0.040, 0.045, 0.050, 0.055, 0.060,
               0.070, 0.080, 0.100, 0.120, 0.150, 0.200, 0.250, 0.300, 0.350,
               0.400, 0.500]  # ohm
SAME = 0.01        # pass mark: sensors less than 1% of the range apart
TESTER_AMPS = 0.075  # the lab tester's rated limit
FILE = HERE / "results" / "wider_test.csv"


@functools.cache
def library():
    return build()


def run_in_c(times, amps, volts, start, cell, use_corrector=True):
    return run_cycle_c(library(), times, amps, volts, start, cell, use_corrector)


# ---------- Which files to use ----------

def where(case):
    """The temperature and battery as the file names spell them."""
    battery, celsius = case
    ending, minus = BATTERIES[battery]
    return f"{minus if celsius < 0 else ''}{abs(celsius)}degC", ending


def why_left_out(case, name):
    """The reason this drive can't be used, or None if it is fine."""
    try:
        m = read_file(name, *where(case))
    except FileNotFoundError:
        return "no such file"
    steps = np.diff(m.Time[np.isfinite(m.Time)])
    if steps.min() < 0:
        return "rows run backward in time"
    if steps.max() > 10:
        return "has a hole"
    if abs(m.Battery_Temp_degC[0] - case[1]) > 5:
        return "wrong temperature"
    return None


def drives_of(case, names, capacity):
    """{name: (times, amps, volts, true charge)} for the drives that can be used."""
    return {n: load_cycle(n, capacity, *where(case)) for n in names if not why_left_out(case, n)}


def slow_day(case, capacity):
    """The slow C/20 discharge, about 19 hours long, without the recharge after it."""
    times, amps, volts, used = load("C20DisCh", *where(case))
    end = np.flatnonzero(amps > 0.005)[-1] + 1
    return times[:end], amps[:end], volts[:end], 1 - (used[:end] - used[0]) / capacity


# ---------- Settings, from the setup files only ----------

def find_settings(case):
    if case == ("LG HG2", 25):
        return load_cell()  # the published settings
    files = where(case)
    capacity = round(float(measure_capacity(*files)), 4)
    table = measure_rest_table(capacity, *files)
    drives = [tuple(column[::10] for column in d)  # 1 reading per second, as in setup_cell.py
              for d in drives_of(case, SETUP, capacity).values()]
    choices = [dict(capacity_ah=capacity, resistance_ohm=r, corrector_seconds=s, rest_table=table)
               for r in RESISTANCES for s in CORRECTOR_SECONDS]
    best = min(choices, key=lambda cell: score((cell, drives), run_in_c))
    return {**best, "average_volts": round(float(measure_average_volts(*files)), 4)}


# ---------- One row of results ----------

def judge(case, true_cell, used_cell):
    """Test one case. The car uses used_cell. true_cell is what the battery really is."""
    capacity = true_cell["capacity_ah"]
    average = average_amps_of(drives_of(case, SETUP, capacity).values(), capacity)
    tests = drives_of(case, TEST, capacity)
    effect = {n: measure_drive(d, used_cell, average, run_in_c) for n, d in tests.items()}
    slow = measure_drive(slow_day(case, capacity), used_cell, average, run_in_c)["per_amp_offset"]

    car, sensors = load_car(), load_sensors()
    # With the counter alone, a wrong capacity makes the whole count wrong by the same %.
    wrong_capacity = 100 * abs(used_cell["capacity_ah"] / capacity - 1)

    def lost_km(use_corrector, effect, car=car, sensors=sensors, rule="every part"):
        if not use_corrector:
            car = {**car, "capacity_error_percent": car["capacity_error_percent"] + wrong_capacity}
        rows = compare(sensors, car, true_cell, effect, use_corrector, rule)[1:]
        return np.array([r["lost_km"] for r in rows])

    def marks(effect=effect, **changes):
        """Lost km without and with the corrector, and the three pass marks of the plan."""
        alone, both = lost_km(False, effect, **changes), lost_km(True, effect, **changes)
        long_day = {n: {**e, "per_amp_offset": max(e["per_amp_offset"], slow)}
                    for n, e in effect.items()}
        long = lost_km(True, long_day, **changes)
        full = pack(car, true_cell)["km"]
        return alone, both, long, [bool(np.ptp(both) < SAME * full), bool(np.ptp(long) < SAME * full),
                                   bool((both < alone).all())]

    alone, both, long, passed = marks()
    # Extra checks, not scored: a looser reserve rule, and sensors as cold as the battery.
    cold_car = {**car, "degrees_above_25c": abs(case[1] - 25)}
    cold_sensors = [{**s, "offset_a": 0.5} if "ACS772" in s["name"] and case[1] < 25 else s
                    for s in sensors]  # its offset limit below 25 C is 20 mV / 40 mV per A
    # Added after the results, not scored: without the harshest drive, and the cheapest sensor
    # against the dearest when each uses whichever method is better for it.
    no_us06 = {n: e for n, e in effect.items() if n != "US06"}
    price = [s["price_usd"] for s in sensors]
    better = np.minimum(alone, both)
    # How many sensors the corrector would help if the lab's "truth" were off by its rated limit.
    tester_limit = 100 * TESTER_AMPS * max(t[-1] for t, *_ in tests.values()) / 3600 / capacity

    def helped_if_own_error_moves(by):
        moved = {n: {**e, "own": max(0, e["own"] + by)} for n, e in effect.items()}
        return int((lost_km(True, moved) < alone).sum())

    return dict(
        battery=case[0], celsius=case[1], settings="own" if used_cell == true_cell else "kept 25 C",
        range_km=pack(car, true_cell)["km"],
        spread_alone_km=np.ptp(alone), spread_km=np.ptp(both), spread_long_day_km=np.ptp(long),
        lost_alone_low=alone.min(), lost_alone_high=alone.max(),
        lost_low=both.min(), lost_high=both.max(),
        sensors_helped=int((both < alone).sum()),
        mark_1_same=passed[0], mark_2_long_day=passed[1], mark_3_worth_using=passed[2],
        holds=all(passed),
        test_drives=len(tests), corrector_own_error=max(e["own"] for e in effect.values()),
        worst_drive=max(effect, key=lambda n: effect[n]["own"]),
        per_amp_offset=max(e["per_amp_offset"] for e in effect.values()), per_amp_offset_long_day=slow,
        capacity_ah=capacity, resistance_ohm=used_cell["resistance_ohm"],
        corrector_seconds=used_cell["corrector_seconds"],
        tester_limit_percent=tester_limit,
        helped_if_truth_off_low=helped_if_own_error_moves(+tester_limit),
        helped_if_truth_off_high=helped_if_own_error_moves(-tester_limit),
        holds_95_in_100=all(marks(rule="95 in 100")[3]),
        holds_cold_sensors=all(marks(car=cold_car, sensors=cold_sensors)[3]),
        holds_without_us06=all(marks(no_us06)[3]),
        cheapest_behind_dearest_km=better[np.argmin(price)] - better[np.argmax(price)])


def run_all(cases=CASES):
    """Every case with its own settings, then with the settings its battery has at 25 C."""
    library()  # compile once, before the work is shared out
    needed = sorted({*cases, *((battery, 25) for battery, _ in cases)})
    with Pool() as pool:
        settings = dict(zip(needed, pool.map(find_settings, needed, chunksize=1)))
        jobs = [(c, settings[c], settings[c]) for c in cases]
        jobs += [(c, settings[c], settings[c[0], 25]) for c in cases if c[1] != 25]
        rows = pool.starmap(judge, jobs, chunksize=1)
    return [{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v
             for k, v in r.items()} for r in rows]


def verdict(row):
    """'holds', or 'fails' with the numbers of the marks it failed."""
    failed = [str(n) for n, key in enumerate(("mark_1_same", "mark_2_long_day",
                                              "mark_3_worth_using"), 1) if not row[key]]
    return f"**fails** ({', '.join(failed)})" if failed else "holds"


def readme_rows(rows):
    """The README table, one line per battery and temperature."""
    kept = {(r["battery"], r["celsius"]): r for r in rows if r["settings"] != "own"}
    for r in rows:
        if r["settings"] == "own":
            k = kept.get((r["battery"], r["celsius"]), r)
            yield [f"{r['battery']}, {r['celsius']} C",
                   f"{r['spread_alone_km']:.1f}", f"{r['spread_km']:.1f}",
                   f"{r['lost_alone_low']:.1f} to {r['lost_alone_high']:.1f}",
                   f"{r['lost_low']:.1f} to {r['lost_high']:.1f}",
                   verdict(r), verdict(k)]


def main(cases=CASES):
    rows = run_all(cases)
    for line in readme_rows(rows):
        print("| " + " | ".join(line) + " |")
    print("\nMarks: 1 = same, 2 = same on a long day, 3 = worth using (sensors helped, of 5)")
    for r in rows:
        print(f"{r['battery']:12}{r['celsius']:4} C {r['settings']:10} range {r['range_km']:.0f} km | "
              f"1 {r['mark_1_same']!s:5} ({r['spread_km']:.2f} km)  "
              f"2 {r['mark_2_long_day']!s:5} ({r['spread_long_day_km']:.2f} km)  "
              f"3 {r['mark_3_worth_using']!s:5} ({r['sensors_helped']} of 5) | "
              f"own error {r['corrector_own_error']:.1f}% on {r['worst_drive']}, "
              f"{r['resistance_ohm']:.3f} ohm, {r['corrector_seconds']} s, "
              f"{r['test_drives']} drives, tester limit {r['tester_limit_percent']:.1f}% "
              f"(then helps {r['helped_if_truth_off_low']} to {r['helped_if_truth_off_high']}) | "
              f"95 rule {r['holds_95_in_100']}, cold sensors {r['holds_cold_sensors']}, "
              f"without US06 {r['holds_without_us06']}, "
              f"cheapest {r['cheapest_behind_dearest_km']:.1f} km behind dearest")
    return rows


if __name__ == "__main__":
    results = main()
    with open(FILE, "w", newline="") as f:
        w = csv.DictWriter(f, results[0].keys())
        w.writeheader()
        w.writerows(results)
