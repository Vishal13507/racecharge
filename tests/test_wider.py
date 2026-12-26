"""Checks of the tests on three batteries. Their rules are in WIDER_TEST_PLAN.md and TEMPERATURE_PLAN.md."""
import csv
from multiprocessing import Pool

import numpy as np
import pytest

import setup_cell
import wider_test as w
from battery_data import BATTERIES, HERE, drives_of, load, load_cell, load_cycle, why_left_out
from c_core import build, run_in_c
from range_model import compare, load_car, load_corrector_effect, load_sensors, sensor_limits
from scenarios import SCENARIOS, errors_percent, run_in_python

NEW = w.NEW_BATTERY
# The drives the plans leave out. (LG has no Mixed3 at 10 and 0 C.)
LEFT_OUT = {
    ("LG HG2", 40): {"Mixed4", "Mixed5", "Mixed6", "Mixed7", "Mixed8"},
    ("LG HG2", 10): {"LA92", "Mixed3"},
    ("LG HG2", 0): {"Mixed3"},
    ("LG HG2", -10): {"Mixed4"},
    ("Samsung 30T", 40): {"Mixed3", "Mixed4", "Mixed5"},
    # The Panasonic's highway drive has two files at 25 C and one elsewhere. Nothing is damaged.
    (NEW, 25): {"HWFET"}, **{(NEW, c): {"HWFTa", "HWFTb"} for c in (10, 0, -10, -20)},
}


@pytest.fixture(scope="module")
def readme():
    """The README on one line, without bold marks."""
    return " ".join((HERE / "README.md").read_text(encoding="utf-8").replace("**", "").split())


@pytest.fixture(scope="module")
def settings():
    """{case: (with one fixed resistance, with the lookup)}, found again from the setup files."""
    build()
    return w.find_settings(w.CASES)


@pytest.fixture(scope="module")
def fresh(settings):
    return w.run_all(settings=settings)


@pytest.fixture(scope="module")
def now(fresh):
    """{case: row} with the lookup and each case's own settings."""
    return w.pick(fresh)


@pytest.fixture(scope="module")
def cold(settings):
    """Hard cases with their settings: (case, cell, test drives)."""
    cases = [("LG HG2", -20), ("Samsung 30T", 0), (NEW, -20)]
    return [(c, settings[c][1], drives_of(c, "test", settings[c][1]["capacity_ah"])) for c in cases]


def test_only_the_drives_named_in_the_plans_are_left_out():
    for case in w.CASES:
        b = BATTERIES[case[0]]
        found = {n for n in b["setup"] + b["test"] if why_left_out(case, n)}
        assert found == LEFT_OUT.get(case, set()), case


def test_panasonic_drives_start_after_the_cooling_rest_and_lose_nothing():
    whole = load("UDDS", (NEW, -20))
    drive = load_cycle("UDDS", 1.0, (NEW, -20))
    cut = len(whole[0]) - len(drive[0])
    assert cut > 100 and np.abs(whole[1][:cut]).max() < 0.01  # rows were cut, and none had current
    assert drive[4][0] == pytest.approx(1, abs=1e-3)          # so the cell is still full
    assert whole[3][0] > 10 and abs(drive[3][0] + 20) < 1     # 16 C before the rest, -20 C after


def counted_against_tester(case):
    """Biggest gap between our amps x time and the tester's own amp-hours, % of a full cell."""
    capacity = round(float(setup_cell.measure_capacity(case)), 4)
    cell = {**load_cell(), "capacity_ah": capacity}
    return max(np.abs(errors_percent(d, cell, SCENARIOS[0], False, run_in_c)).max()
               for job in ("setup", "test") for d in drives_of(case, job, capacity).values())


def test_counted_amps_match_the_tester_on_every_drive_used():
    build()
    with Pool() as pool:
        assert max(pool.map(counted_against_tester, w.CASES)) <= 0.5


def test_saved_results_are_what_the_data_gives(fresh):
    with open(w.FILE) as f:
        saved = list(csv.DictReader(f))
    assert len(saved) == len(fresh) == 2 * (17 + 14)  # before and after, own and 25 C settings
    for a, b in zip(saved, fresh):
        assert a.keys() == b.keys()
        for key, value in b.items():
            if isinstance(value, float):
                assert float(a[key]) == pytest.approx(value, abs=2e-4), (b["battery"], b["celsius"], key)
            else:
                assert a[key] == ("" if value is None else str(value)), (b["battery"], b["celsius"], key)


def test_the_fixed_resistance_still_gives_the_results_published_before(fresh):
    """wider_test.csv was saved before the lookup existed."""
    with open(HERE / "results" / "wider_test.csv") as f:
        old = {(r["battery"], int(r["celsius"]), r["settings"]): r for r in csv.DictReader(f)}
    before = {(r["battery"], r["celsius"], r["settings"]): r for r in fresh
              if r["resistance"] == "fixed" and r["battery"] != NEW}
    assert len(old) == 22 and old.keys() == before.keys()
    for key, r in before.items():
        assert (r["result"] == "passed") == (old[key]["holds"] == "True"), key
        for column in set(old[key]) & set(r):  # every column both files have
            if isinstance(r[column], float):
                assert float(old[key][column]) == pytest.approx(r[column], abs=2e-4), (key, column)
            else:
                assert old[key][column] == str(r[column]), (key, column)
        for before_name, name in (("mark_1_same", "rule_1_same"), ("mark_2_long_day", "rule_2_long_day"),
                                  ("mark_3_worth_using", "rule_3_worth_using")):
            assert old[key][before_name] == str(r[name]), (key, name)
        for before_name, name in (("holds_95_in_100", "result_95_in_100"), ("holds_cold_sensors", "result_cold_sensors")):
            assert (old[key][before_name] == "True") == (r[name] == "passed"), (key, name)


def test_first_row_is_the_apps_result(now):
    on, off = ([r["lost_km"] for r in compare(load_sensors(), load_car(), load_cell(),
                                              load_corrector_effect(), c)[1:]] for c in (True, False))
    row = now["LG HG2", 25]
    assert (row["lost_low"], row["lost_high"]) == pytest.approx((min(on), max(on)), abs=1e-3)
    assert (row["lost_alone_low"], row["lost_alone_high"]) == pytest.approx((min(off), max(off)), abs=1e-3)


def test_results_follow_the_three_rules_and_two_questions(fresh):
    for r in fresh:
        limit = 0.01 * r["range_km"]
        # The Panasonic has a slow test at 25 C only, so elsewhere rule 2 is not tested, never passed.
        tested = r["battery"] != NEW or r["celsius"] == 25
        assert r["rule_1_same"] == (r["spread_km"] < limit)
        assert r["rule_2_long_day"] == (r["spread_long_day_km"] < limit if tested else None)
        assert r["rule_3_worth_using"] == (r["sensors_helped"] == 5)
        rules = [r["rule_1_same"], r["rule_2_long_day"], r["rule_3_worth_using"]]
        assert (r["result"] == "passed") == (rules == [True] * 3)
        assert r["result"].startswith("failed") == (False in rules)
        assert (r["sensors_about_the_same"] == "no") == (False in rules[:2])
        assert ("not tested" in r["sensors_about_the_same"]) == (rules[0] and not tested)
        assert (r["beats_best_sensor_alone"] == "yes") == (r["lost_high"] < r["lost_alone_low"])
        assert r["spread_km"] == pytest.approx(r["lost_high"] - r["lost_low"], abs=1e-3)


@pytest.mark.parametrize("rules, words", [
    ([True, True, True], "passed"), ([True, False, False], "failed (2, 3)"),
    ([True, None, True], "not fully tested"), ([True, None, False], "failed (3)")])
def test_result_in_words(rules, words):
    assert w.result_of(rules) == words


def test_every_voltage_table_climbs_from_empty_to_full():
    for case in w.CASES:
        table = setup_cell.measure_rest_table(setup_cell.measure_capacity(case), case)
        charge, volts = zip(*table)
        assert charge[0] == 0 and charge[-1] == 1 and len(table) >= 10, case
        assert (np.diff(charge) > 0).all() and (np.diff(volts) > 0).all(), case


def test_every_resistance_table_falls_as_the_cell_warms(cold):
    for case, cell, _ in cold:
        ohms, celsius = zip(*cell["resistance_table"])
        assert len(ohms) == len(BATTERIES[case[0]]["celsius"])
        assert (np.diff(celsius) > 0).all() and (np.diff(ohms) < 0).all(), case
        # The best one is never at the end of the list it was picked from.
        assert min(setup_cell.RESISTANCES) < min(ohms) and max(ohms) < max(setup_cell.RESISTANCES)


def test_c_and_python_agree_on_a_cold_drive_of_each_battery(cold):
    for case, cell, drives in cold:
        readings = drives["US06"][:4]
        c, python = (run(*readings, 1.0, cell) for run in (run_in_c, run_in_python))
        assert np.abs(c - np.array(python)).max() <= 1e-9, case


def reserve_against_simulation(job):
    """Reserve minus the worst error when all of a sensor's limits push the same bad way at once, on the real
    test drives. In % of charge: the smallest and largest over the five sensors. Also where the drives end."""
    case, cell = job
    car = load_car()
    n = car["cells_in_parallel"]
    drives = drives_of(case, "test", cell["capacity_ah"])
    effect = {k: w.measure_drive(d, cell, 1.0, run_in_c) for k, d in drives.items()}
    gaps = []
    for sensor, row in zip(load_sensors(), compare(load_sensors(), car, cell, effect)[1:]):
        offset, gain, _ = sensor_limits(sensor, car)
        worst = 0
        for times, amps, volts, celsius, true in drives.values():
            for sign in (1, -1):
                read = amps * (1 + sign * gain / 100) + sign * offset / n
                faded = {**cell, "capacity_ah": cell["capacity_ah"]
                         / (1 + sign * car["capacity_error_percent"] / 100)}
                e = run_in_c(times, read, volts - sign * car["voltmeter_error_mv"] / 1000,
                             celsius, 1.0, faded) - true
                worst = max(worst, 100 * np.abs(e).max())
        gaps.append(row["reserve_percent"] - worst)
    ends = [100 * d[4][-1] for d in drives.values()]
    return case, min(gaps), max(gaps), min(ends), max(ends)


def test_reserve_matches_a_full_simulation_in_every_case(settings, readme):
    """The model adds up each cause's worst moment, though they come at different times. So the reserve is
    mostly a little too big. The README gives the exact figures, and says where it is a hair too small."""
    with Pool() as pool:
        found = {c: x for c, *x in pool.map(reserve_against_simulation,
                                            [(c, settings[c][1]) for c in w.CASES], chunksize=1)}
    worst_case = found.pop((NEW, -20))
    low, high = min(x[0] for x in found.values()), max(x[1] for x in found.values())
    assert (f"gave between {-low:.1f}% of charge more and {high:.1f}% less, and {worst_case[1]:.1f}% less for "
            "the Panasonic at -20 C") in readme
    assert {c for c, x in found.items() if x[0] < -0.02} == {("LG HG2", 0), ("Samsung 30T", 10)}
    assert "a hair too small in two cases (LG at 0 C, Samsung at 10 C)" in readme
    lg, samsung = found["LG HG2", -20], found["Samsung 30T", -20]
    assert (f"at -20 C the drives stop at {lg[2]:.0f} to {lg[3]:.0f}% charge on the LG, {samsung[2]:.0f}% on the "
            f"Samsung and {worst_case[2]:.0f}% on the Panasonic") in readme


def test_which_way_the_highway_drive_fools_it(settings, readme):
    signs = {}
    for c in (25, 10, -10, -20):
        cell = settings[NEW, c][1]
        drives = drives_of((NEW, c), "test", cell["capacity_ah"])
        worst = max((run_in_c(*d[:4], 1.0, cell) - d[4] for n, d in drives.items() if n.startswith("HWF")),
                    key=lambda e: np.abs(e).max())
        k = np.abs(worst).argmax()
        assert k > 0.6 * len(worst), c  # near the end
        signs[c] = worst[k] > 0
    assert signs == {25: False, 10: False, -10: True, -20: True}
    assert "too low near the end at 25 and 10 C, and too high at -10 and -20 C" in readme


def test_the_passes_at_0_c_hang_on_the_assumed_morning_reset_error(settings, readme, monkeypatch):
    better_night = {**load_car(), "reset_error_percent": 1.4}  # car.csv: a night may remove up to 0.5 of the 1.9
    monkeypatch.setattr(w, "load_car", lambda: better_night)
    old = [c for c in w.CASES if c[0] != NEW]
    with Pool() as pool:
        rows = dict(zip(old, pool.starmap(w.judge, [(c, settings[c][1], settings[c][1], {}) for c in old], chunksize=1)))
    assert rows["LG HG2", 0]["result"] == rows["Samsung 30T", 0]["result"] == "failed (3)"
    assert sum(r["result"] == "passed" for r in rows.values()) == 5
    assert "could bring it down to 1.4%, and then both turn into failures: 5 of 12" in readme
    assert sum(r["beats_best_sensor_alone"] == "yes" for r in rows.values()) == 6
    assert rows["LG HG2", -20]["beats_best_sensor_alone"] == rows["Samsung 30T", -10]["beats_best_sensor_alone"] == "no"
    assert "yes in 6 of 12 instead of 8, because LG at -20 C and Samsung at -10 C flip too" in readme


def test_readme_tables_match_the_results(fresh):
    lines = (HERE / "README.md").read_text(encoding="utf-8").splitlines()
    starts = [k for k, line in enumerate(lines) if line.startswith("| Battery |")]
    assert len(starts) == 2  # the new battery and the old ones are never in one table
    for start, new in zip(starts, (True, False)):
        rows = list(w.readme_rows(fresh, new))
        shown = [[c.strip() for c in line.strip("|").split("|")]
                 for line in lines[start + 2:start + 2 + len(rows)]]
        assert shown == rows
        assert not lines[start + 2 + len(rows)].startswith("|")


def test_what_the_readme_and_the_app_say_about_the_results(fresh, now):
    def count(rows, column, value):
        return sum(r[column] == value for r in rows)
    old, new = ([r for c, r in now.items() if (c[0] == NEW) == is_new] for is_new in (False, True))
    before = [r for r in w.pick(fresh, "fixed").values() if r["battery"] != NEW]
    kept = [r for r in w.pick(fresh, settings="kept 25 C").values()]
    assert [count(x, "result", "passed") for x in (old, before, new)] == [7, 4, 0]
    assert count(new, "result", "not fully tested") == 1
    assert [count(x, "sensors_about_the_same", "yes") for x in (old, before, new)] == [8, 8, 1]
    assert count(new, "sensors_about_the_same", "yes, long day not tested") == 4
    assert [count(x, "beats_best_sensor_alone", "yes") for x in (old, before, new)] == [8, 6, 1]
    # The highway drive is behind all four Panasonic failures.
    failed = [r for r in new if r["result"] != "not fully tested"]
    assert all(r["worst_drive"].startswith("HWF") and r["rule_3_without_highway"] for r in failed)
    assert [round(f([r["corrector_own_error"] for r in failed]), 1) for f in (min, max)] == [3.8, 7.8]
    # Samsung at 10 C fails with and without US06. No battery passes at -10 or -20 C.
    samsung = now["Samsung 30T", 10]
    assert samsung["worst_drive"] == "US06" and not samsung["rule_3_without_us06"]
    assert round(samsung["corrector_own_error"], 1) == 4.9
    assert all(r["celsius"] >= 0 for r in now.values() if r["result"] == "passed")
    # The two passes at 0 C are thin.
    for case in (("LG HG2", 0), ("Samsung 30T", 0)):
        r = now[case]
        assert r["result"] == "passed" and r["result_95_in_100"].startswith("failed")
        assert "failed (3)" in (r["result_thermometer_low"], r["result_thermometer_high"])
    # Keeping the 25 C capacity, voltage table and speed.
    assert count([r for r in kept if r["battery"] != NEW], "result", "passed") + 2 == 6
    assert count([r for r in kept if r["battery"] == NEW], "result", "passed") == 0
    assert round(max(r["corrector_own_error"] for r in kept)) == 19
    assert max(r["cheapest_behind_dearest_km"] for r in fresh) < 1.55
    # The lab's own limit could flip rule 3 in every row but one.
    sure = [c for c, r in now.items() if r["helped_if_truth_off_low"] == r["helped_if_truth_off_high"]]
    assert sure == [(NEW, -20)]
    limits = [r["tester_limit_percent"] for r in now.values()]
    assert (round(min(limits), 1), round(max(limits), 1)) == (1.2, 6.4)
