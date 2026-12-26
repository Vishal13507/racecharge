"""Step 2 check: how wrong are the charge counter and the corrector on real drives?

python check_errors.py          the TEST drives, against the rules in TEST_PLAN.md
python check_errors.py --setup  the SETUP drives (used to choose the settings)
"""
import csv
import sys
from multiprocessing import Pool

import numpy as np

from battery_data import HERE, SETUP, TEST, load_cell, load_cycle
from core import look_up
from scenarios import SCENARIOS, errors_percent

METHODS = ["counter", "voltage", "both"]


def voltage_only_errors(drive, cell, s):
    """The voltage's answer with no counter behind it, one sample at a time."""
    times, amps, volts, celsius, true = drive
    k = int(np.argmax(true <= 0.80)) if s["start"] > 0 else 0
    resistance = np.array([look_up(c, cell["resistance_table"]) for c in celsius[k:].tolist()])
    rest = volts[k:] + s["volts"] + (amps[k:] + s["amps"]) * resistance
    guess = [look_up(v, cell["rest_table"]) for v in rest.tolist()]
    return 100 * (np.array(guess) - true[k:])


def measure(job):
    name, scenario, method = job
    cell = load_cell()
    drive = load_cycle(name, cell["capacity_ah"])
    if method == "voltage":
        e = voltage_only_errors(drive, cell, scenario)
    else:
        e = errors_percent(drive, cell, scenario, method == "both")
    return dict(drive=name, scenario=scenario["name"], method=method,
                rms=float(np.sqrt(np.mean(e ** 2))), worst=float(np.abs(e).max()),
                end=float(e[-1]))


def measure_all(names):
    jobs = [(n, s, m) for n in names for s in SCENARIOS for m in METHODS]
    with Pool() as pool:
        return pool.map(measure, jobs)


def pick(rows, column, **want):
    """All values of one column, for rows that match, e.g. pick(rows, 'end', method='both')."""
    return np.array([r[column] for r in rows if all(r[k] == v for k, v in want.items())])


def check_rules(rows):
    """The pass/fail rules of TEST_PLAN.md. Returns a list of (rule, passed, measured)."""
    out = []
    x = pick(rows, "worst", scenario="nothing added", method="counter").max()
    out.append(("1. Counter, nothing added: never more than 0.5% wrong", x <= 0.5, f"{x:.2f}%"))
    x = pick(rows, "worst", scenario="nothing added", method="both").max()
    out.append(("2. Both, nothing added: never more than 4% wrong", x <= 4, f"{x:.2f}%"))
    for number, name in ((3, "starts 10% too low"), (4, "starts 10% too high")):
        x = np.abs(pick(rows, "end", scenario=name, method="both")).max()
        out.append((f"{number}. Both, {name}: at most 3% wrong at the end", x <= 3, f"{x:.2f}%"))
    for number, name in ((5, "current reads 50 mA low"), (6, "current reads 50 mA high")):
        both = np.abs(pick(rows, "end", scenario=name, method="both"))
        alone = np.abs(pick(rows, "end", scenario=name, method="counter"))
        wins = int((both < alone).sum())
        out.append((f"{number}. {name}: both beats counter at the end of every drive",
                    wins == len(both), f"{wins} of {len(both)}"))
    return out


def print_table(rows):
    print(f"{'Error in % of a full cell':28}{'typical (RMS)':>24}{'worst moment':>24}"
          f"{'end of drive (avg size)':>27}")
    print(" " * 28 + (f"{'counter':>9}{'voltage':>8}{'both':>7}" * 3))
    for s in SCENARIOS:
        line = f"{s['name']:28}"
        for column, squash in (("rms", np.mean), ("worst", np.max), ("end", np.mean)):
            for method, width in zip(METHODS, (9, 8, 7)):
                x = np.abs(pick(rows, column, scenario=s["name"], method=method))
                line += f"{squash(x):{width}.2f}"
        print(line)


def tester_limit(names, cell):
    """The most the "truth" could be wrong if the tester sat at its stated limit all drive.

    The tester is rated 0.1% of its 75 A range, so up to 0.075 A steady error.
    """
    hours = [load_cycle(n, cell["capacity_ah"])[0][-1] / 3600 for n in names]
    return [100 * 0.075 * h / cell["capacity_ah"] for h in hours]


def main():
    setup = "--setup" in sys.argv
    names = SETUP if setup else TEST
    rows = measure_all(names)
    print(("SETUP" if setup else "TEST") + " drives:", ", ".join(names))
    print_table(rows)
    print()
    for rule, passed, measured in check_rules(rows):
        print("PASS" if passed else "FAIL", rule, "->", measured)
    limit = tester_limit(names, load_cell())
    print(f"\nThe tester's own rated limit could shift the truth by {min(limit):.1f} to "
          f"{max(limit):.1f}% over these drives.")
    if not setup:
        (HERE / "results").mkdir(exist_ok=True)
        with open(HERE / "results" / "step2_errors.csv", "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows({k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()}
                        for r in rows)


if __name__ == "__main__":
    main()
