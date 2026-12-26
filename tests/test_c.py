"""The C core must give the same answers as the Python core. The limit was set in TEST_PLAN.md."""
import numpy as np
import pytest

from battery_data import TEST, load_cell, load_cycle
from c_core import run_in_c
from core import run_cycle

LIMIT = 1e-9
NAN, INF = float("nan"), float("inf")
CELL = load_cell()


def biggest_difference(times, amps, volts, celsius, start, corrector, cell=CELL):
    c = run_in_c(times, amps, volts, celsius, start, cell, corrector)
    python = np.array(run_cycle(list(times), list(amps), list(volts), list(celsius), start, cell,
                                corrector))
    assert np.isfinite(c).all() and len(c) == len(python)
    return float(np.abs(c - python).max())


@pytest.mark.parametrize("name, case", [
    *((name, ("LG HG2", 25)) for name in TEST),
    # Cold drives that warm up a lot, one from each battery. They cross several rows of the table.
    ("US06", ("LG HG2", -20)), ("US06", ("Samsung 30T", 0)), ("US06", ("Panasonic 18650PF", -20))])
def test_same_answer_on_every_sample_of_a_real_drive(name, case):
    drive = (x.tolist() for x in load_cycle(name, CELL["capacity_ah"], case)[:4])
    times, amps, volts, celsius = drive
    worst = max(biggest_difference(times, amps, volts, celsius, start, corrector)
                for corrector in (True, False) for start in (1.0, 0.9))
    print(f"\n{name} {case}: {len(times)} samples, biggest difference {worst:.1e}, limit {LIMIT:.0e}")
    assert worst <= LIMIT


ON_TABLE = [v for c, v in CELL["rest_table"]]
ON_ROWS = [c for ohm, c in CELL["resistance_table"]]
EDGE_CASES = {  # times, amps, volts, celsius, start
    "one sample only": ([0.0], [1.0], [3.7], [25], 0.5),
    "drains past empty": ([0, 3600, 7200], [3, 3, 3], [3.0, 2.5, 2.0], [25] * 3, 0.5),
    "charges past full": ([0, 3600, 7200], [-3, -3, -3], [4.1, 4.2, 4.3], [25] * 3, 0.5),
    "voltage below the table": ([0, 1, 2], [0, 0, 0], [0.0, -1.0, 1.0], [25] * 3, 0.5),
    "voltage above the table": ([0, 1, 2], [0, 0, 0], [5.0, 9.0, 100.0], [25] * 3, 0.5),
    "exactly on table points": (list(range(len(ON_TABLE))), [0] * len(ON_TABLE), ON_TABLE,
                                [25] * len(ON_TABLE), 0.5),
    "no time between samples": ([0, 0, 0], [5, 5, 5], [3.7, 3.7, 3.7], [25] * 3, 0.5),
    "missing current": ([0, 1, 2, 3], [1, NAN, 1, 1], [3.8] * 4, [25] * 4, 0.5),
    "missing voltage": ([0, 1, 2, 3], [1, 1, 1, 1], [3.8, NAN, NAN, 3.8], [25] * 4, 0.2),
    "broken current": ([0, 1, 2], [1, INF, 1], [3.8] * 3, [25] * 3, 0.5),
    "one very long step": ([0, 100000], [0.001, 0.001], [3.7, 3.7], [25] * 2, 0.5),
    "exactly on temperature rows": (list(range(len(ON_ROWS))), [2] * len(ON_ROWS),
                                    [3.6] * len(ON_ROWS), ON_ROWS, 0.5),
    "between temperature rows": ([0, 60, 120, 180], [2] * 4, [3.6] * 4, [-15, -3.3, 7.7, 31], 0.5),
    "colder and hotter than the table": ([0, 60, 120, 180], [2] * 4, [3.6] * 4, [25, -40, 80, 60], 0.5),
    "missing or broken temperature": ([0, 60, 120, 180, 240, 300, 360], [2] * 7, [3.6] * 7,
                                      [25, NAN, INF, -INF, -40.01, 80.01, 25], 0.5),
}


@pytest.mark.parametrize("name", EDGE_CASES)
def test_same_answer_on_edge_cases(name):
    *readings, start = EDGE_CASES[name]
    for corrector in (True, False):
        for table in (CELL["resistance_table"], [(0.045, 25)]):  # a full table, and one row
            cell = {**CELL, "resistance_table": table}
            assert biggest_difference(*readings, start, corrector, cell) <= LIMIT


def test_both_skip_the_corrector_without_a_temperature():
    readings = [0, 600], [2, 2], [3.0, 3.0], [25, NAN]
    for run in (run_in_c, run_cycle):
        assert run(*readings, 0.5, CELL)[-1] == run(*readings, 0.5, CELL, False)[-1]


def test_both_treat_a_missing_time_or_start_the_same_way():
    """Found by the final review: Python turned a missing time into an EMPTY battery, and C into nan."""
    for run in (run_in_c, run_cycle):
        history = list(run([0, NAN, 2, 3], [1.0] * 4, [3.6] * 4, [25] * 4, 0.5, CELL, False))
        assert history[:3] == [0.5, 0.5, 0.5]                  # keep the last estimate
        assert history[3] == pytest.approx(0.5 - 1 / 3600 / CELL["capacity_ah"])  # then count again
        assert np.isnan(run([0, 1], [1.0] * 2, [3.6] * 2, [25] * 2, NAN, CELL)).all()  # never "empty"
    assert biggest_difference([0, INF, 2, NAN, 4, 5], [1.0] * 6, [3.6] * 6, [25] * 6, 0.5, True) <= LIMIT
