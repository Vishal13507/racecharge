"""The C core must give the same answers as the Python core. The limit was set in TEST_PLAN.md."""
import numpy as np
import pytest

from battery_data import TEST, load_cell, load_cycle
from c_core import build, run_cycle_c
from core import run_cycle

LIMIT = 1e-9
NAN = float("nan")
CELL = load_cell()
LIB = build()


def biggest_difference(times, amps, volts, start, corrector):
    c = run_cycle_c(LIB, times, amps, volts, start, CELL, corrector)
    python = np.array(run_cycle(list(times), list(amps), list(volts), start, CELL, corrector))
    assert np.isfinite(c).all() and len(c) == len(python)
    return float(np.abs(c - python).max())


@pytest.mark.parametrize("name", TEST)
def test_same_answer_on_every_sample_of_a_real_drive(name):
    times, amps, volts, _ = (x.tolist() for x in load_cycle(name, CELL["capacity_ah"]))
    worst = max(biggest_difference(times, amps, volts, start, corrector)
                for corrector in (True, False) for start in (1.0, 0.9))
    print(f"\n{name}: {len(times)} samples, biggest difference {worst:.1e}, limit {LIMIT:.0e}")
    assert worst <= LIMIT


EDGE_CASES = {
    "one sample only": ([0.0], [1.0], [3.7], 0.5),
    "drains past empty": ([0, 3600, 7200], [3, 3, 3], [3.0, 2.5, 2.0], 0.5),
    "charges past full": ([0, 3600, 7200], [-3, -3, -3], [4.1, 4.2, 4.3], 0.5),
    "voltage below the table": ([0, 1, 2], [0, 0, 0], [0.0, -1.0, 1.0], 0.5),
    "voltage above the table": ([0, 1, 2], [0, 0, 0], [5.0, 9.0, 100.0], 0.5),
    "exactly on table points": (list(range(len(CELL["rest_table"]))),
                                [0] * len(CELL["rest_table"]),
                                [v for c, v in CELL["rest_table"]], 0.5),
    "no time between samples": ([0, 0, 0], [5, 5, 5], [3.7, 3.7, 3.7], 0.5),
    "missing current": ([0, 1, 2, 3], [1, NAN, 1, 1], [3.8] * 4, 0.5),
    "missing voltage": ([0, 1, 2, 3], [1, 1, 1, 1], [3.8, NAN, NAN, 3.8], 0.2),
    "broken current": ([0, 1, 2], [1, float("inf"), 1], [3.8] * 3, 0.5),
    "one very long step": ([0, 100000], [0.001, 0.001], [3.7, 3.7], 0.5),
}


@pytest.mark.parametrize("name", EDGE_CASES)
def test_same_answer_on_edge_cases(name):
    times, amps, volts, start = EDGE_CASES[name]
    for corrector in (True, False):
        assert biggest_difference(times, amps, volts, start, corrector) <= LIMIT
