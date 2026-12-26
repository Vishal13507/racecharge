"""Does the main result hold at other temperatures and on other batteries?

The rules were saved first, in WIDER_TEST_PLAN.md and TEMPERATURE_PLAN.md. Every case runs twice: with
one fixed resistance (before) and with the resistance looked up from the cell's temperature (now).
Results go to results/temperature_test.csv. Uses the C core, which gives the same answers as core.py.
"""
import csv
from multiprocessing import Pool

import numpy as np

from battery_data import BATTERIES, HERE, drives_of, load
from c_core import run_in_c
from corrector_effect import average_amps_of, measure_drive
from range_model import compare, load_car, load_sensors, pack
from setup_cell import make_table, one_resistance, slow_case, with_table

CASES = [(battery, c) for battery, b in BATTERIES.items() for c in b["celsius"]]
NEW_BATTERY = "Panasonic 18650PF"  # never seen before the lookup was planned
SAME = 0.01                        # rule 1 and 2: sensors less than 1% of the range apart
# The lab testers' rated limit, 0.1% of their range. ASSUMED for the Panasonic: its Readme gives none.
TESTER_AMPS = {"LG HG2": 0.075, "Samsung 30T": 0.075, NEW_BATTERY: 0.025}
THERMOMETER_OFF = 2  # C, for an extra check
FILE = HERE / "results" / "temperature_test.csv"


def slow_day(case, capacity):
    """The slow C/20 discharge, about 19 hours long, without the recharge after it."""
    times, amps, volts, celsius, used = load("C20DisCh", case)
    end = np.flatnonzero(amps > 0.005)[-1] + 1
    return (times[:end], amps[:end], volts[:end], celsius[:end],
            1 - (used[:end] - used[0]) / capacity)


def find_settings(cases):
    """{case: (with one fixed resistance, with the table)}, from the setup files only."""
    needed = sorted({(battery, c) for battery, _ in cases for c in BATTERIES[battery]["celsius"]})
    with Pool() as pool:
        fixed = dict(zip(needed, pool.map(one_resistance, needed, chunksize=1)))
        tables = {b: make_table(cell for case, cell in fixed.items() if case[0] == b)
                  for b in {battery for battery, _ in needed}}
        jobs = [(case, fixed[case], tables[case[0]]) for case in needed]
        looked_up = pool.starmap(with_table, jobs, chunksize=1)
    return {case: (fixed[case], cell) for case, cell in zip(needed, looked_up)}


# ---------- One row of results ----------

def judge(case, true_cell, used_cell, labels):
    """Test one case. The car uses used_cell. true_cell is what the battery really is."""
    capacity = true_cell["capacity_ah"]
    average = average_amps_of(drives_of(case, "setup", capacity).values(), capacity)
    tests = drives_of(case, "test", capacity)
    effect = {n: measure_drive(d, used_cell, average, run_in_c) for n, d in tests.items()}
    slow = None  # rule 2 can't be tested without a slow test at this temperature
    if slow_case(case) == case:
        slow = measure_drive(slow_day(case, capacity), used_cell, average, run_in_c)["per_amp_offset"]

    car, sensors = load_car(), load_sensors()
    # With the counter alone, a wrong capacity makes the whole count wrong by the same %.
    wrong_capacity = 100 * abs(used_cell["capacity_ah"] / capacity - 1)

    def lost_km(use_corrector, effect, car=car, sensors=sensors, rule="every part"):
        if not use_corrector:
            car = {**car, "capacity_error_percent": car["capacity_error_percent"] + wrong_capacity}
        rows = compare(sensors, car, true_cell, effect, use_corrector, rule)[1:]
        return np.array([r["lost_km"] for r in rows])

    def rules(effect=effect, **changes):
        """Lost km without and with the corrector, and the three pass rules. None = not tested."""
        alone, both = lost_km(False, effect, **changes), lost_km(True, effect, **changes)
        limit = SAME * pack(car, true_cell)["km"]
        long_apart = None
        if slow is not None:
            long_day = {n: {**e, "per_amp_offset": max(e["per_amp_offset"], slow)}
                        for n, e in effect.items()}
            long_apart = np.ptp(lost_km(True, long_day, **changes))
        return alone, both, long_apart, [bool(np.ptp(both) < limit),
                                         None if slow is None else bool(long_apart < limit),
                                         bool((both < alone).all())]

    alone, both, long_apart, passed = rules()
    # Extra checks, not scored: a looser reserve rule, and sensors as cold as the battery.
    cold_car = {**car, "degrees_above_25c": abs(case[1] - 25)}
    cold_sensors = [{**s, "offset_a": 0.5} if "ACS772" in s["name"] and case[1] < 25 else s
                    for s in sensors]  # its offset limit below 25 C is 20 mV / 40 mV per A
    no_us06 = {n: e for n, e in effect.items() if n != "US06"}
    price = [s["price_usd"] for s in sensors]
    better = np.minimum(alone, both)  # each sensor with whichever method suits it
    # How many sensors the corrector would help if the lab's "truth" were off by its rated limit.
    tester_limit = (100 * TESTER_AMPS[case[0]] * max(t[-1] - t[0] for t, *_ in tests.values())
                    / 3600 / capacity)

    def helped_if_own_error_moves(by):
        moved = {n: {**e, "own": max(0, e["own"] + by)} for n, e in effect.items()}
        return int((lost_km(True, moved) < alone).sum())

    def with_thermometer_off(by):
        """The same test drives, with the cell's thermometer reading too high or too low."""
        return {n: measure_drive((t, a, v, celsius + by, true), used_cell, average, run_in_c)
                for n, (t, a, v, celsius, true) in tests.items()}

    thermometer = [with_thermometer_off(by) for by in (-THERMOMETER_OFF, THERMOMETER_OFF)]
    return dict(
        battery=case[0], celsius=case[1], **labels,
        range_km=pack(car, true_cell)["km"],
        spread_alone_km=np.ptp(alone), spread_km=np.ptp(both), spread_long_day_km=long_apart,
        lost_alone_low=alone.min(), lost_alone_high=alone.max(),
        lost_low=both.min(), lost_high=both.max(),
        sensors_helped=int((both < alone).sum()),
        rule_1_same=passed[0], rule_2_long_day=passed[1], rule_3_worth_using=passed[2],
        passes=all(passed),
        beats_best_alone=bool(both.max() < alone.min()),  # Sai's second question
        test_drives=len(tests), corrector_own_error=max(e["own"] for e in effect.values()),
        worst_drive=max(effect, key=lambda n: effect[n]["own"]),
        per_amp_offset=max(e["per_amp_offset"] for e in effect.values()), per_amp_offset_long_day=slow,
        capacity_ah=capacity, corrector_seconds=used_cell["corrector_seconds"],
        tester_limit_percent=tester_limit,
        helped_if_truth_off_low=helped_if_own_error_moves(+tester_limit),
        helped_if_truth_off_high=helped_if_own_error_moves(-tester_limit),
        same_rules_95_in_100=rules(rule="95 in 100")[3] == passed,
        same_rules_cold_sensors=rules(car=cold_car, sensors=cold_sensors)[3] == passed,
        same_rules_thermometer_off=all(rules(e)[3] == passed for e in thermometer),
        own_error_thermometer_off=max(d["own"] for e in thermometer for d in e.values()),
        rule_3_without_us06=rules(no_us06)[3][2],
        cheapest_behind_dearest_km=better[np.argmin(price)] - better[np.argmax(price)])


def run_all(cases=CASES):
    """Every case before and after the lookup, with its own settings, then with its battery's 25 C ones."""
    settings = find_settings(cases)
    jobs = []
    for now, method in ((0, "fixed"), (1, "looked up")):
        jobs += [(c, settings[c][now], settings[c][now], dict(resistance=method, settings="own"))
                 for c in cases]
        jobs += [(c, settings[c][now], settings[c[0], 25][now],
                  dict(resistance=method, settings="kept 25 C")) for c in cases if c[1] != 25]
    with Pool() as pool:
        rows = pool.starmap(judge, jobs, chunksize=1)
    return [{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v
             for k, v in r.items()} for r in rows]


# ---------- Words and tables ----------

def outcome(row):
    """'passes', 'fails' with the numbers of the rules it failed, or 'not fully tested'."""
    rules = [row["rule_1_same"], row["rule_2_long_day"], row["rule_3_worth_using"]]
    failed = [str(n) for n, passed in enumerate(rules, 1) if passed is False]
    if failed:
        return f"**fails** ({', '.join(failed)})"
    return "not fully tested" if None in rules else "passes"


def about_the_same(row):
    """Question 1: are all sensors about the same with the corrector? Rules 1 and 2."""
    if row["rule_1_same"] and row["rule_2_long_day"] is None:
        return "yes, long day not tested"
    return "yes" if row["rule_1_same"] and row["rule_2_long_day"] else "**no**"


def beats_the_best(row):
    """Question 2: does the worst sensor with the corrector beat the best one without it?"""
    return "yes" if row["beats_best_alone"] else "**no**"


def pick(rows, resistance="looked up", settings="own", new_battery=None):
    """{case: row} for one kind of row. new_battery: True, False, or None for all."""
    return {(r["battery"], r["celsius"]): r for r in rows
            if (r["resistance"], r["settings"]) == (resistance, settings)
            and new_battery in (None, r["battery"] == NEW_BATTERY)}


def readme_rows(rows, new_battery):
    """One README table: the 12 old cases, or the new battery."""
    before = pick(rows, "fixed", new_battery=new_battery)
    for case, r in pick(rows, new_battery=new_battery).items():
        yield [f"{case[0]}, {case[1]} C", f"{r['spread_km']:.1f}", about_the_same(r),
               f"{r['lost_high']:.1f}", f"{r['lost_alone_low']:.1f}", beats_the_best(r),
               outcome(before[case]), outcome(r)]


def main(cases=CASES):
    rows = run_all(cases)
    for new in (False, True):
        for line in readme_rows(rows, new):
            print("| " + " | ".join(line) + " |")
        print()
    for r in rows:
        long_day = r["spread_long_day_km"]
        print(f"{r['battery']:18}{r['celsius']:4} C {r['resistance']:10}{r['settings']:10} "
              f"range {r['range_km']:.0f} km | {outcome(r):18} apart {r['spread_km']:.2f}, long day "
              f"{'not tested' if long_day is None else f'{long_day:.2f}'}, lost {r['lost_low']:.1f} to "
              f"{r['lost_high']:.1f}, alone from {r['lost_alone_low']:.1f}, helps {r['sensors_helped']} | "
              f"own error {r['corrector_own_error']:.1f}% on {r['worst_drive']}, "
              f"{r['corrector_seconds']} s, {r['test_drives']} drives, tester limit "
              f"{r['tester_limit_percent']:.1f}% (then helps {r['helped_if_truth_off_low']} to "
              f"{r['helped_if_truth_off_high']}) | same rules with: 95 in 100 {r['same_rules_95_in_100']}, "
              f"cold sensors {r['same_rules_cold_sensors']}, thermometer off "
              f"{r['same_rules_thermometer_off']} ({r['own_error_thermometer_off']:.1f}%) | "
              f"rule 3 without US06 {r['rule_3_without_us06']}, "
              f"cheapest {r['cheapest_behind_dearest_km']:.1f} km behind dearest")
    return rows


if __name__ == "__main__":
    results = main()
    with open(FILE, "w", newline="") as f:
        w = csv.DictWriter(f, results[0].keys())
        w.writeheader()
        w.writerows(results)
