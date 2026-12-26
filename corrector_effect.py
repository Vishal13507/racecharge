"""Measure, on each TEST drive, how much each kind of sensor error moves the corrected estimate.

Saves results/corrector_effect.json: the largest change on each drive, per unit of each cause.
range_model.py multiplies these by a real sensor's numbers.
"""
import json
from multiprocessing import Pool

import numpy as np

from battery_data import HERE, SETUP, TEST, load_cell, load_cycle
from core import run_cycle

FILE = HERE / "results" / "corrector_effect.json"
OFFSET, GAIN, NOISE, VOLTS = 0.05, 0.01, 0.01, 0.005  # the size of each added error


def error(drive, cell, amps, volts, run):
    times, _, _, true = drive
    return 100 * (np.array(run(times.tolist(), amps.tolist(), volts.tolist(), 1.0, cell))
                  - true)


def measure(job):
    name, average_amps, cell = job
    return measure_drive(load_cycle(name, cell["capacity_ah"]), cell, average_amps)


def measure_drive(drive, cell, average_amps, run=run_cycle):
    """Largest change, in % of a full cell, on one drive."""
    _, amps, volts, _ = drive
    base = error(drive, cell, amps, volts, run)
    noise = np.random.default_rng(1).normal(0, NOISE, len(amps))  # fixed seed: repeatable

    def change(new_amps, new_volts):
        return np.abs(error(drive, cell, new_amps, new_volts, run) - base).max()

    result = dict(
        own=np.abs(base).max(),
        per_amp_offset=max(change(amps + OFFSET, volts), change(amps - OFFSET, volts)) / OFFSET,
        per_percent_gain=max(change(amps * (1 + GAIN), volts),
                             change(amps * (1 - GAIN), volts)) / (100 * GAIN),
        per_amp_noise=change(amps + noise, volts) / NOISE,
        per_millivolt=max(change(amps, volts + VOLTS), change(amps, volts - VOLTS)) / (1000 * VOLTS),
        # No sensor at all: always assume the average current of the setup drives.
        own_without_sensor=np.abs(error(drive, cell, np.full_like(amps, average_amps),
                                        volts, run)).max(),
    )
    return {k: round(float(v), 4) for k, v in result.items()}


def average_amps_of(drives, capacity_ah):
    """Average amps of some drives, without the 10 minute rest that ends every file."""
    return float(np.mean([(1 - true[-1]) * capacity_ah / ((times[-1] - 600) / 3600)
                          for times, _, _, true in drives]))


def measure_all(names=TEST, cell=None):
    cell = cell or load_cell()
    capacity = cell["capacity_ah"]
    average = average_amps_of([load_cycle(n, capacity) for n in SETUP], capacity)
    with Pool() as pool:
        return dict(zip(names, pool.map(measure, [(n, average, cell) for n in names])))


if __name__ == "__main__":
    effect = measure_all()
    FILE.write_text(json.dumps(effect, indent=1) + "\n")
    print(json.dumps(effect, indent=1))
