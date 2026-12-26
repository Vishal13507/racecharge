"""Find a cell's settings using SETUP files only, and save the app's cell in cell.json.

1. Capacity, rested voltages and average volts come from the slow and pulse tests.
2. At each temperature, find the one resistance that suits that temperature's setup drives best.
3. Put those side by side: that is the resistance table, one for each battery.
4. With the table in place, choose how fast the corrector works.
"""
import functools
import json
from multiprocessing import Pool

import numpy as np

from battery_data import APP_CASE, BATTERIES, HERE, drives_of, load
from c_core import run_in_c
from scenarios import SCENARIOS, errors_percent

RESISTANCES = [0.005, 0.010, 0.015, 0.020, 0.025, 0.030, 0.035, 0.040, 0.045, 0.050, 0.055, 0.060,
               0.070, 0.080, 0.100, 0.120, 0.150, 0.200, 0.250, 0.300, 0.350, 0.400, 0.500]  # ohm
CORRECTOR_SECONDS = [300, 600, 900, 1800, 3600, 7200]


# ---------- From the slow and pulse tests ----------

def slow_case(case):
    """Which slow test to use. The Panasonic has only one, at 25 C."""
    return ("Panasonic 18650PF", 25) if case[0] == "Panasonic 18650PF" else case


def measure_capacity(case=APP_CASE):
    """Amp-hours from full to empty at a very slow C/20 discharge."""
    _, amps, _, _, used = load("C20DisCh", slow_case(case))
    draining = amps > 0.005
    return used[draining][-1] - used[draining][0]


def measure_average_volts(case=APP_CASE):
    """Average voltage over the slow discharge. Amp-hours x this = energy in one cell."""
    _, amps, volts, _, used = load("C20DisCh", slow_case(case))
    draining = amps > 0.005
    return np.trapezoid(volts[draining], used[draining]) / np.ptp(used[draining])


def rested_readings(case):
    """(amp-hours used, volts) after each long rest in the pulse test."""
    times, amps, volts, _, used = load("HPPC", case)
    # Some files recharge the cell part way and restart the amp-hour counter. Stop before that.
    restarts = np.flatnonzero(np.diff(used) < -0.1)
    if len(restarts):
        times, amps, volts, used = (x[:restarts[0] + 1] for x in (times, amps, volts, used))
    resting = np.abs(amps) < 0.005
    if case[0] == "Panasonic 18650PF":
        # These files leave the rests out. Each shows up as a jump in time, so read the last
        # row before the next pulse.
        for after in np.flatnonzero(np.diff(times) > 600) + 1:
            pulse = after + np.argmax(~resting[after:])
            yield used[pulse - 1], volts[pulse - 1]
        return
    edges = np.flatnonzero(np.diff(resting.astype(int))) + 1
    starts, ends = np.r_[0, edges], np.r_[edges, len(times)]
    for a, b in zip(starts, ends):
        if resting[a] and times[b - 1] - times[a] > 3000:
            yield used[b - 1], volts[b - 1]


def measure_rest_table(capacity, case=APP_CASE):
    """(charge, rested volts) pairs, from empty to full."""
    table = [(1.0, load("HPPC", case)[2][0])]  # full cell, before the first pulse
    table += [(1 - used / capacity, volts) for used, volts in rested_readings(case)]
    # Empty point: 1 hour of rest after the slow discharge, just before charging starts.
    _, amps, volts, _, _ = load("C20DisCh", slow_case(case))
    emptied = np.flatnonzero(amps > 0.005)[-1]
    charging = emptied + np.argmax(amps[emptied:] < -0.005)
    table.append((0.0, volts[charging - 1]))
    return [(round(float(c), 4), round(float(v), 4)) for c, v in sorted(table)]


# ---------- From the setup drives ----------

def score(cell, drives):
    """Average RMS error over every setup drive and every scenario, for one set of settings."""
    rms = [np.sqrt(np.mean(errors_percent(d, cell, s, True, run_in_c) ** 2))
           for d in drives for s in SCENARIOS]
    return float(np.mean(rms))


def every_10th(drives):
    """1 reading per second is plenty for choosing settings, and 10 times faster."""
    return [tuple(column[::10] for column in d) for d in drives.values()]


def average_celsius(drives):
    """The cell's average temperature in the setup drives, each hour counting the same."""
    celsius = np.concatenate([d[3] for d in drives.values()])
    return round(float(celsius.mean()), 1)


@functools.cache
def one_resistance(case):
    """The best single resistance and speed for one temperature, and the setup drives' temperature."""
    capacity = round(float(measure_capacity(case)), 4)
    drives = drives_of(case, "setup", capacity)
    cell = dict(capacity_ah=capacity, rest_table=measure_rest_table(capacity, case),
                average_volts=round(float(measure_average_volts(case)), 4))
    celsius = average_celsius(drives)
    choices = [{**cell, "corrector_seconds": s, "resistance_table": [(r, celsius)]}
               for r in RESISTANCES for s in CORRECTOR_SECONDS]
    small = every_10th(drives)
    return min(choices, key=lambda c: score(c, small))


def make_table(cells):
    """The resistance table: one row per temperature, coldest first."""
    return sorted((c["resistance_table"][0] for c in cells), key=lambda row: row[1])


def with_table(case, cell, table):
    """The same cell with the resistance table, and the corrector speed that suits it best."""
    small = every_10th(drives_of(case, "setup", cell["capacity_ah"]))
    choices = [{**cell, "resistance_table": table, "corrector_seconds": s} for s in CORRECTOR_SECONDS]
    return min(choices, key=lambda c: score(c, small))


def main():
    battery, _ = APP_CASE
    cases = [(battery, c) for c in BATTERIES[battery]["celsius"]]
    with Pool() as pool:
        cells = dict(zip(cases, pool.map(one_resistance, cases, chunksize=1)))
    table = make_table(cells.values())
    print("Cell temperature, C    Resistance, ohm")
    for ohm, celsius in table:
        print(f"{celsius:19}{ohm:19.3f}")
    best = with_table(APP_CASE, cells[APP_CASE], table)
    (HERE / "cell.json").write_text(json.dumps(best, indent=1) + "\n")
    print(f"Chosen at 25 C: {best['capacity_ah']} Ah, corrector {best['corrector_seconds']} s")


if __name__ == "__main__":
    main()
