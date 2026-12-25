"""Measure, on the TEST drives, how much each kind of sensor error moves the corrected estimate.

Saves results/corrector_effect.json: the worst error over all test drives, per unit of each cause.
range_model.py multiplies these by a real sensor's numbers.
"""
import json
from multiprocessing import Pool

import numpy as np

from battery_data import HERE, SETUP, TEST, load_cell, load_cycle
from core import run_cycle

OFFSET, GAIN, NOISE, VOLTS = 0.05, 0.01, 0.01, 0.005  # the size of each added error


def error(drive, cell, amps, volts):
    times, _, _, true = drive
    return 100 * (np.array(run_cycle(times.tolist(), amps.tolist(), volts.tolist(), 1.0, cell))
                  - true)


def measure(job):
    """Worst change in % of a full cell, for one test drive."""
    name, average_amps = job
    cell = load_cell()
    drive = load_cycle(name, cell["capacity_ah"])
    _, amps, volts, _ = drive
    base = error(drive, cell, amps, volts)
    noise = np.random.default_rng(1).normal(0, NOISE, len(amps))  # fixed seed: repeatable

    def change(new_amps, new_volts):
        return np.abs(error(drive, cell, new_amps, new_volts) - base).max()

    return dict(
        own=np.abs(base).max(),
        per_amp_offset=max(change(amps + OFFSET, volts), change(amps - OFFSET, volts)) / OFFSET,
        per_percent_gain=max(change(amps * (1 + GAIN), volts),
                             change(amps * (1 - GAIN), volts)) / (100 * GAIN),
        per_amp_noise=change(amps + noise, volts) / NOISE,
        per_millivolt=max(change(amps, volts + VOLTS), change(amps, volts - VOLTS)) / (1000 * VOLTS),
        # No sensor at all: always assume the average current of the setup drives.
        own_without_sensor=np.abs(error(drive, cell, np.full_like(amps, average_amps),
                                        volts)).max(),
    )


def main():
    capacity = load_cell()["capacity_ah"]
    drives = [load_cycle(n, capacity) for n in SETUP]
    # Only the driving part: the last 10 minutes of every file are a rest at zero amps.
    average = float(np.mean([(1 - d[3][-1]) * capacity / ((d[0][-1] - 600) / 3600)
                             for d in drives]))
    with Pool() as pool:
        rows = pool.map(measure, [(name, average) for name in TEST])
    worst = {k: round(float(max(r[k] for r in rows)), 4) for k in rows[0]}
    worst["average_amps_assumed_without_sensor"] = round(average, 4)
    (HERE / "results" / "corrector_effect.json").write_text(json.dumps(worst, indent=1) + "\n")
    print(json.dumps(worst, indent=1))


if __name__ == "__main__":
    main()
