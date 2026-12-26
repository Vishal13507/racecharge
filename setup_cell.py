"""Find the cell's settings using SETUP files only, and save them in cell.json."""
import json
from multiprocessing import Pool

import numpy as np

from battery_data import HERE, SETUP, load, load_cycle
from core import run_cycle
from scenarios import SCENARIOS, errors_percent

RESISTANCES = [0.030, 0.035, 0.040, 0.045, 0.050, 0.055, 0.060]  # ohm
CORRECTOR_SECONDS = [300, 600, 900, 1800, 3600, 7200]


def measure_capacity(*where):
    """Amp-hours from full to empty at a very slow C/20 discharge. where = temperature, battery."""
    times, amps, volts, used = load("C20DisCh", *where)
    draining = amps > 0.005
    return used[draining][-1] - used[draining][0]


def measure_average_volts(*where):
    """Average voltage over the slow discharge. Amp-hours x this = energy in one cell."""
    times, amps, volts, used = load("C20DisCh", *where)
    draining = amps > 0.005
    return np.trapezoid(volts[draining], used[draining]) / np.ptp(used[draining])


def measure_rest_table(capacity, *where):
    """(charge, rested volts) pairs: the last reading of each 1 hour rest in the pulse test."""
    times, amps, volts, used = load("HPPC", *where)
    # Some files recharge the cell part way and restart the amp-hour counter. Stop before that.
    restarts = np.flatnonzero(np.diff(used) < -0.1)
    if len(restarts):
        times, amps, volts, used = (x[:restarts[0] + 1] for x in (times, amps, volts, used))
    resting = np.abs(amps) < 0.005
    edges = np.flatnonzero(np.diff(resting.astype(int))) + 1
    starts, ends = np.r_[0, edges], np.r_[edges, len(times)]
    table = [(1.0, volts[0])]  # full cell, before the first pulse
    for a, b in zip(starts, ends):
        if resting[a] and times[b - 1] - times[a] > 3000:
            table.append((1 - used[b - 1] / capacity, volts[b - 1]))
    # Empty point: 1 hour of rest after the slow discharge, just before charging starts.
    times, amps, volts, used = load("C20DisCh", *where)
    emptied = np.flatnonzero(amps > 0.005)[-1]
    charging = emptied + np.argmax(amps[emptied:] < -0.005)
    table.append((0.0, volts[charging - 1]))
    return [(round(float(c), 4), round(float(v), 4)) for c, v in sorted(table)]


def score(job, run=run_cycle):
    """Average RMS error over every setup drive and every scenario, for one pair of settings."""
    cell, drives = job
    rms = [np.sqrt(np.mean(errors_percent(d, cell, s, True, run) ** 2))
           for d in drives for s in SCENARIOS]
    return float(np.mean(rms))


def main():
    capacity = round(float(measure_capacity()), 4)
    table = measure_rest_table(capacity)
    drives = [load_cycle(name, capacity) for name in SETUP]
    # 1 reading per second is plenty for choosing settings, and 10 times faster.
    drives = [tuple(column[::10] for column in d) for d in drives]
    choices = [dict(capacity_ah=capacity, resistance_ohm=r, corrector_seconds=s, rest_table=table)
               for r in RESISTANCES for s in CORRECTOR_SECONDS]
    with Pool() as pool:
        scores = pool.map(score, [(c, drives) for c in choices])
    print("Average RMS error on SETUP drives, % of full charge")
    print("ohm \\ s " + "".join(f"{s:>8}" for s in CORRECTOR_SECONDS))
    for k, r in enumerate(RESISTANCES):
        n = len(CORRECTOR_SECONDS)
        print(f"{r:7.3f} " + "".join(f"{x:8.2f}" for x in scores[k * n:(k + 1) * n]))
    best = choices[int(np.argmin(scores))]
    best["average_volts"] = round(float(measure_average_volts()), 4)
    (HERE / "cell.json").write_text(json.dumps(best, indent=1) + "\n")
    print("Chosen:", {k: v for k, v in best.items() if k != "rest_table"})


if __name__ == "__main__":
    main()
