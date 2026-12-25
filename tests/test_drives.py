"""Checks on the real drives. They need data/, so run get_data.py first."""
import json

import pytest

from battery_data import HERE, SETUP, TEST, load_cell, load_cycle
from check_errors import check_rules, measure_all
from setup_cell import measure_capacity, measure_rest_table


def test_setup_and_test_drives_never_overlap():
    assert not set(SETUP) & set(TEST)


@pytest.mark.parametrize("name", SETUP + TEST)
def test_drive_files_are_real_drives(name):
    times, amps, volts, true = load_cycle(name, load_cell()["capacity_ah"])
    assert (times[1:] >= times[:-1]).all()          # time never runs backward
    assert amps.max() > 5 and volts.min() > 2.7     # a real drive, discharge is positive
    assert true[0] == pytest.approx(1, abs=1e-3) and 0.05 < true[-1] < 0.10


def test_cell_settings_come_from_the_setup_files():
    cell = json.loads((HERE / "cell.json").read_text())
    capacity = round(float(measure_capacity()), 4)
    assert cell["capacity_ah"] == capacity
    assert [tuple(p) for p in cell["rest_table"]] == measure_rest_table(capacity)


def test_every_rule_in_the_test_plan():
    failed = [r for r in check_rules(measure_all(TEST)) if not r[1]]
    assert not failed
