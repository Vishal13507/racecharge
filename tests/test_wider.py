"""Checks of the wider test. Its rules are in WIDER_TEST_PLAN.md."""
import csv
from multiprocessing import Pool

import numpy as np
import pytest

import wider_test as w
from battery_data import HERE, SETUP, TEST, load_cell
from range_model import compare, load_car, load_corrector_effect, load_sensors, sensor_limits
from scenarios import SCENARIOS, errors_percent, run_in_python

# The drives the plan leaves out. (LG has no Mixed3 at 10 and 0 C.)
LEFT_OUT = {
    ("LG HG2", 40): {"Mixed4", "Mixed5", "Mixed6", "Mixed7", "Mixed8"},
    ("LG HG2", 10): {"LA92", "Mixed3"},
    ("LG HG2", 0): {"Mixed3"},
    ("LG HG2", -10): {"Mixed4"},
    ("Samsung 30T", 40): {"Mixed3", "Mixed4", "Mixed5"},
}


@pytest.fixture(scope="module")
def fresh():
    return w.run_all()


@pytest.fixture(scope="module")
def cold(fresh):
    """Two hard cases with their settings: (case, cell, test drives)."""
    out = []
    for case in (("LG HG2", -20), ("Samsung 30T", 0)):
        row = next(r for r in fresh if (r["battery"], r["celsius"], r["settings"]) == (*case, "own"))
        cell = {k: row[k] for k in ("capacity_ah", "resistance_ohm", "corrector_seconds")}
        cell["rest_table"] = w.measure_rest_table(cell["capacity_ah"], *w.where(case))
        cell["average_volts"] = w.measure_average_volts(*w.where(case))
        out.append((case, cell, w.drives_of(case, TEST, cell["capacity_ah"])))
    return out


def test_only_the_drives_named_in_the_plan_are_left_out():
    for case in w.CASES:
        found = {n for n in SETUP + TEST if w.why_left_out(case, n)}
        assert found == LEFT_OUT.get(case, set()), case


def counted_against_tester(case):
    """Biggest gap between our amps x time and the tester's own amp-hours, % of a full cell."""
    capacity = round(float(w.measure_capacity(*w.where(case))), 4)
    cell = {**load_cell(), "capacity_ah": capacity}
    return max(np.abs(errors_percent(d, cell, SCENARIOS[0], False, w.run_in_c)).max()
               for d in w.drives_of(case, SETUP + TEST, capacity).values())


def test_counted_amps_match_the_tester_on_every_drive_used():
    w.library()
    with Pool() as pool:
        assert max(pool.map(counted_against_tester, w.CASES)) <= 0.5


def test_saved_results_are_what_the_data_gives(fresh):
    with open(w.FILE) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == len(fresh) == 22  # 12 with own settings, 10 with 25 C settings
    for a, b in zip(saved, fresh):
        assert a.keys() == b.keys()
        for key, value in b.items():
            if isinstance(value, float):
                assert float(a[key]) == pytest.approx(value, abs=2e-4), (b["battery"], b["celsius"], key)
            else:
                assert a[key] == str(value), (b["battery"], b["celsius"], key)


def test_first_row_is_the_published_result(fresh):
    on, off = ([r["lost_km"] for r in compare(load_sensors(), load_car(), load_cell(),
                                              load_corrector_effect(), c)[1:]] for c in (True, False))
    row = fresh[0]
    assert (row["battery"], row["celsius"], row["settings"]) == ("LG HG2", 25, "own")
    assert (row["lost_low"], row["lost_high"]) == pytest.approx((min(on), max(on)), abs=1e-3)
    assert (row["lost_alone_low"], row["lost_alone_high"]) == pytest.approx((min(off), max(off)), abs=1e-3)


def test_verdicts_follow_the_three_marks_of_the_plan(fresh):
    for r in fresh:
        limit = 0.01 * r["range_km"]
        assert r["mark_1_same"] == (r["spread_km"] < limit)
        assert r["mark_2_long_day"] == (r["spread_long_day_km"] < limit)
        assert r["mark_3_worth_using"] == (r["sensors_helped"] == 5)
        assert r["holds"] == (r["mark_1_same"] and r["mark_2_long_day"] and r["mark_3_worth_using"])
        assert r["spread_long_day_km"] >= r["spread_km"] - 1e-3
        assert r["spread_km"] == pytest.approx(r["lost_high"] - r["lost_low"], abs=1e-3)


def test_verdict_text():
    row = dict(mark_1_same=True, mark_2_long_day=False, mark_3_worth_using=False)
    assert w.verdict(row) == "**fails** (2, 3)"
    assert w.verdict(dict.fromkeys(row, True)) == "holds"


def test_every_voltage_table_climbs_from_empty_to_full(fresh):
    for case in w.CASES:
        files = w.where(case)
        table = w.measure_rest_table(w.measure_capacity(*files), *files)
        charge, volts = zip(*table)
        assert charge[0] == 0 and charge[-1] == 1 and len(table) >= 10, case
        assert (np.diff(charge) > 0).all() and (np.diff(volts) > 0).all(), case


def test_best_resistance_is_never_at_the_end_of_the_list(fresh):
    for r in fresh:
        assert min(w.RESISTANCES) < r["resistance_ohm"] < max(w.RESISTANCES)


def test_c_and_python_agree_on_cold_and_samsung_drives(cold):
    for case, cell, drives in cold:
        times, amps, volts, _ = drives["US06"]
        c, python = (run(times, amps, volts, 1.0, cell) for run in (w.run_in_c, run_in_python))
        assert np.abs(c - np.array(python)).max() <= 1e-9, case


def test_model_matches_a_full_simulation_in_the_cold(cold):
    """Push all of a sensor's limits the same bad way at once, on the real drives."""
    car = load_car()
    n = car["cells_in_parallel"]
    for case, cell, drives in cold:
        effect = {k: w.measure_drive(d, cell, 1.0, w.run_in_c) for k, d in drives.items()}
        for sensor, row in zip(load_sensors(), compare(load_sensors(), car, cell, effect)[1:]):
            offset, gain, _ = sensor_limits(sensor, car)
            worst = 0
            for times, amps, volts, true in drives.values():
                for sign in (1, -1):
                    read = amps * (1 + sign * gain / 100) + sign * offset / n
                    faded = {**cell, "capacity_ah": cell["capacity_ah"]
                             / (1 + sign * car["capacity_error_percent"] / 100)}
                    e = w.run_in_c(times, read, volts - sign * car["voltmeter_error_mv"] / 1000,
                                   1.0, faded) - true
                    worst = max(worst, 100 * np.abs(e).max())
            assert -0.2 < row["reserve_percent"] - worst < 1.0, (case, sensor["name"])


def test_readme_table_matches_the_results(fresh):
    lines = (HERE / "README.md").read_text(encoding="utf-8").splitlines()
    start = next(k for k, line in enumerate(lines) if line.startswith("| Battery |"))
    shown = [[c.strip() for c in line.strip("|").split("|")] for line in lines[start + 2:start + 14]]
    assert shown == list(w.readme_rows(fresh))
    assert not lines[start + 14].startswith("|")


def test_what_the_readme_says_about_the_failures(fresh):
    own = [r for r in fresh if r["settings"] == "own"]
    assert sum(r["holds"] for r in own) == 4
    assert {(r["battery"], r["celsius"]) for r in own if r["holds_without_us06"] and not r["holds"]} \
        == {("Samsung 30T", c) for c in (25, 10, 0)}
    assert max(r["corrector_own_error"] for r in own) < 6.5
    assert max(r["corrector_own_error"] for r in fresh) == pytest.approx(38, abs=0.5)
    assert max(r["cheapest_behind_dearest_km"] for r in fresh) < 1.55
    assert all(r["helped_if_truth_off_low"] < 5 == r["helped_if_truth_off_high"] for r in own)
    assert all(r["holds"] == r["holds_95_in_100"] == r["holds_cold_sensors"] for r in fresh)
