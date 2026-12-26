"""Checks on the real drives. They need data/, so run get_data.py first."""
import csv
import json

import numpy as np
import pytest

from battery_data import BATTERIES, HERE, SETUP, TEST, load_cell, load_cycle
from c_core import run_in_c
from check_errors import check_rules, measure_all
import check_errors
import corrector_effect
import rank_sensors
import setup_cell
import try_corrector_speeds
import wider_test
from range_model import load_corrector_effect
from setup_cell import measure_capacity, measure_rest_table


def test_setup_and_test_drives_never_overlap():
    for b in BATTERIES.values():
        assert not set(b["setup"]) & set(b["test"])


@pytest.mark.parametrize("name", SETUP + TEST)
def test_drive_files_are_real_drives(name):
    times, amps, volts, celsius, true = load_cycle(name, load_cell()["capacity_ah"])
    assert (times[1:] >= times[:-1]).all()          # time never runs backward
    assert 20 < celsius.min() and celsius.max() < 32
    assert amps.max() > 5 and volts.min() > 2.7     # a real drive, discharge is positive
    assert true[0] == pytest.approx(1, abs=1e-3) and 0.05 < true[-1] < 0.10


def test_cell_settings_come_from_the_setup_files():
    cell = json.loads((HERE / "cell.json").read_text())
    capacity = round(float(measure_capacity()), 4)
    assert cell["capacity_ah"] == capacity
    assert [tuple(p) for p in cell["rest_table"]] == measure_rest_table(capacity)


@pytest.fixture(scope="module")
def errors():
    return measure_all(TEST)


def test_every_rule_in_the_test_plan(errors):
    failed = [r for r in check_rules(errors) if not r[1]]
    assert not failed


# ---------- Found by the step 7 review: saved files must match a fresh rebuild ----------

def test_saved_corrector_effect_is_what_the_test_drives_give():
    saved, fresh = load_corrector_effect(), corrector_effect.measure_all()
    assert list(saved) == TEST == list(fresh)
    for drive in TEST:
        assert saved[drive] == pytest.approx(fresh[drive], abs=2e-4)


def test_saved_cell_settings_are_the_best_on_the_setup_drives(monkeypatch, tmp_path):
    saved = load_cell()
    monkeypatch.setattr(setup_cell, "HERE", tmp_path)  # write the new file somewhere else
    setup_cell.main()
    fresh = json.loads((tmp_path / "cell.json").read_text())
    assert fresh == saved
    # The winner really is the lowest score, checked against its neighbours.
    drives = [tuple(c[::10] for c in load_cycle(n, saved["capacity_ah"])) for n in SETUP]
    best = setup_cell.score(saved, drives)
    for seconds in (300, 1800):
        assert setup_cell.score({**saved, "corrector_seconds": seconds}, drives) > best
    # Before the table is made, 0.045 ohm beats its neighbours at 25 C.
    one = {ohm: setup_cell.score({**saved, "resistance_table": [(ohm, 25)]}, drives)
           for ohm in (0.040, 0.045, 0.050)}
    assert min(one, key=one.get) == 0.045


def test_the_resistance_table_falls_as_the_cell_warms():
    ohms, celsius = zip(*load_cell()["resistance_table"])
    assert list(celsius) == sorted(celsius) and len(celsius) == 6
    assert list(ohms) == sorted(ohms, reverse=True)


# ---------- Found by the final review ----------

def test_saved_step_2_errors_are_what_the_drives_give(errors):
    with open(HERE / "results" / "step2_errors.csv") as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == len(errors)
    for a, b in zip(saved, errors):
        assert (a["drive"], a["scenario"], a["method"]) == (b["drive"], b["scenario"], b["method"])
        assert [float(a[k]) for k in ("rms", "worst", "end")] == pytest.approx(
            [b[k] for k in ("rms", "worst", "end")], abs=6e-4)


def test_error_at_the_end_is_the_last_one_on_the_drive(errors):
    drive = load_cycle("US06", load_cell()["capacity_ah"])
    row = next(r for r in errors if (r["drive"], r["scenario"], r["method"])
               == ("US06", "current reads 50 mA high", "counter"))
    hours = (drive[0][-1] - drive[0][0]) / 3600  # 50 mA for this long, on top of what the plain count gives
    plain = next(r for r in errors if (r["drive"], r["scenario"], r["method"]) == ("US06", "nothing added", "counter"))
    assert row["end"] - plain["end"] == pytest.approx(-100 * 0.05 * hours / load_cell()["capacity_ah"], abs=1e-3)


def test_saved_ranking_is_what_the_model_gives(monkeypatch, tmp_path, capsys):
    (tmp_path / "results").mkdir()
    monkeypatch.setattr(rank_sensors, "HERE", tmp_path)
    rank_sensors.main()
    assert capsys.readouterr().out == (HERE / "results" / "step4_ranking.txt").read_text()
    assert (tmp_path / "results" / "step4_ranking.csv").read_text() == (HERE / "results" / "step4_ranking.csv").read_text()


def test_saved_corrector_speeds_are_what_the_drives_give():
    """This file was once emptied by accident, and nothing noticed."""
    assert (HERE / "results" / "corrector_speeds.txt").read_text() == "\n".join(try_corrector_speeds.main()) + "\n"


def test_readme_numbers_that_need_the_drives(errors):
    cell = load_cell()
    text = " ".join((HERE / "README.md").read_text(encoding="utf-8").replace("**", "").split())
    drives = {n: load_cycle(n, cell["capacity_ah"]) for n in TEST}
    assert f"all {sum(len(d[0]) for d in drives.values()):,} test samples" in text
    limit = check_errors.tester_limit(TEST, cell)
    assert f"could shift it by {min(limit):.1f} to {max(limit):.1f}% over a drive" in text
    slow = corrector_effect.measure_drive(wider_test.slow_day(("LG HG2", 25), cell["capacity_ah"]), cell, 1.0, run_in_c)
    assert f"a steady sensor error hurt {slow['per_amp_offset']:.1f}% per amp" in text
    assert f"the voltmeter {slow['per_millivolt']:.2f}% per mV" in text
    own = [100 * (run_in_c(*d[:4], 1.0, cell) - d[4]) for d in drives.values()]
    assert f"({-min(e.min() for e in own):.2f}%) is reading too low" in text
    assert f"The biggest reading too high is {max(e.max() for e in own):.2f}%" in text
    times, _, _, _, true = drives["US06"]
    average = (1 - true[-1]) * cell["capacity_ah"] / ((times[-1] - 600) / 3600)  # without the 10 minute rest at the end
    assert f"US06, which draws {average:.1f} A per cell on average" in text
