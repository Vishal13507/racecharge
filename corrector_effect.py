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


def error(drive, cell, amps, volts):
    times, _, _, true = drive
    return 100 * (np.array(run_cycle(times.tolist(), amps.tolist(), volts.tolist(), 1.0, cell))
                  - true)


def measure(job):
    """Largest change, in % of a full cell, on one drive."""
    name, average_amps, cell = job
    drive = load_cycle(name, cell["capacity_ah"])
    _, amps, volts, _ = drive
    base = error(drive, cell, amps, volts)
    noise = np.random.default_rng(1).normal(0, NOISE, len(amps))  # fixed seed: repeatable

    def change(new_amps, new_volts):
        return np.abs(error(drive, cell, new_amps, new_volts) - base).max()

    result = dict(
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
    return {k: round(float(v), 4) for k, v in result.items()}


def setup_average_amps(cell):
    """Average amps of the setup drives, without the 10 minute rest that ends every file."""
    drives = [load_cycle(n, cell["capacity_ah"]) for n in SETUP]
    return float(np.mean([(1 - true[-1]) * cell["capacity_ah"] / ((times[-1] - 600) / 3600)
                          for times, _, _, true in drives]))


def measure_all(names=TEST, cell=None):
    cell = cell or load_cell()
    average = setup_average_amps(cell)
    with Pool() as pool:
        return dict(zip(names, pool.map(measure, [(n, average, cell) for n in names])))


if __name__ == "__main__":
    effect = measure_all()
    FILE.write_text(json.dumps(effect, indent=1) + "\n")
    print(json.dumps(effect, indent=1))
