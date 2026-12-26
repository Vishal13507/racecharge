"""The INA228 against IVT-S check. The slow part (177 drives) is checked on two of them."""
import csv
import hashlib

import numpy as np
import pytest

from battery_data import HERE, load, why_left_out
from ina228_check import (CLOSE, VARIED, VERSIONS, cell_of, day_gap, day_lost_km, drive_names, run_drive,
                          solar_check, two_sensors)
from range_model import load_car
from wider_test import CASES


def rows_of(name):
    with open(HERE / "results" / name) as f:
        return list(csv.DictReader(f))


SAVED = {(r["battery"], int(r["battery_celsius"])): r for r in rows_of("ina228_cases.csv")}
OLD = {(r["battery"], int(r["celsius"])): r for r in rows_of("temperature_test.csv")
       if (r["resistance"], r["settings"]) == ("looked up", "own")}


def test_all_17_cases_are_there():
    assert list(SAVED) == CASES and len(CASES) == 17


@pytest.mark.parametrize("case", CASES)
def test_the_day_matches_the_published_run_and_the_saved_file(case):
    """The best sensor alone in the published table is the IVT-S. It must give the same km here."""
    cell, car = cell_of(case), load_car()
    ina, ivt = two_sensors()
    assert day_lost_km(ivt, car, cell) == pytest.approx(float(OLD[case]["lost_alone_low"]), abs=1e-3)
    assert day_lost_km(ina, car, cell) == pytest.approx(float(SAVED[case]["day_ina228_km"]), abs=1e-3)
    assert day_gap(car, cell)[0] == pytest.approx(float(SAVED[case]["day_gap_km"]), abs=1e-3)


def test_the_gap_by_hand():
    """LG at 25 C: 1.29% against 0.4% gain, 2.4 against 8 mA for 9 hours, on 27.78 Ah."""
    by_hand = (1.29 - 0.4) - 100 * (0.008 - 0.0024) * 9 / 27.782  # % of charge
    # The lowest few % of charge hold less energy: about 3.15 V against 3.70 V on average.
    assert float(SAVED["LG HG2", 25]["day_gap_percent"]) == pytest.approx(by_hand * 3.15 / 3.70, abs=0.02)


@pytest.mark.parametrize("case, name", [(("LG HG2", -20), "HWFET"), (("Samsung 30T", 40), "HWFET")])
def test_a_real_highway_drive_by_hand(case, name):
    """With only a counter, the move is gain x charge used + offset x hours."""
    cell = cell_of(case)
    drive = run_drive(case, name, cell)
    times, amps, *_ = load(name, case)
    hours = np.cumsum(np.diff(times, prepend=times[0])) / 3600
    used = 100 * np.cumsum(amps * np.diff(times, prepend=times[0])) / 3600 / cell["capacity_ah"]
    for key, gain, offset in (("ina", 0.0129, 0.0024), ("ivt", 0.004, 0.008)):
        by_hand = (gain * used + 100 * offset / 10 * hours / cell["capacity_ah"]).max()
        assert drive[key] == pytest.approx(by_hand, abs=0.01)
    km = float(SAVED[case]["range_km"]) / 100
    assert drive["ina"] * km == pytest.approx(float(SAVED[case]["highway_ina_km"]), abs=1e-3)


def test_highway_files_are_the_published_ones_and_usable():
    rows = rows_of("../highway_manifest.csv")
    assert len(rows) == 11
    for r in rows:
        file = HERE / "data" / r["filename"]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == r["sha256_published_by_mendeley"]
    for case in CASES:
        if case[0] != "Panasonic 18650PF" and case != ("LG HG2", 25):
            assert why_left_out(case, "HWFET") is None and "HWFET" in drive_names(case)


def test_the_empty_highway_file_stays_blank():
    assert "HWFET" not in drive_names(("LG HG2", 25))
    assert SAVED["LG HG2", 25]["highway_gap_km"] == ""


def test_a_steady_gain_error_cancels_when_the_battery_is_recharged():
    when_empty, after, put_back = solar_check()
    assert when_empty > 1.2 and abs(after) < 0.01 and put_back > 1


def test_what_the_result_page_says():
    """Every row of the table, and the counts in the text."""
    page = (HERE / "INA228_RESULT.md").read_text()
    for (battery, celsius), r in SAVED.items():
        def km(key):
            return f"{float(r[key]):.1f}" if r[key] else "no data"
        aged = float(r["gap_km soldered and aged"])
        line = (f"| {battery}, {celsius} C | {float(r['range_km']):.0f} | {km('day_ina228_km')} | {km('day_ivts_km')} | "
                f"**{km('day_gap_km')}** | {km('highway_ina_km')} | {km('highway_ivt_km')} | {km('highway_gap_km')} | "
                f"{'yes' if r['close'] == 'True' else 'no'} | {aged:.1f}, "
                f"{'yes' if float(r['gap_percent soldered and aged']) < CLOSE else 'no'} |")
        assert line in page, line
    varied = {(r["ina228"], r["rule"], r["changed"], r["value"]): r for r in rows_of("ina228_varied.csv")}
    one = [varied["as listed", "every part", k, str(v)] for k, values in VARIED.items() for v in values]
    failing = [r for r in one if r["not_close"] != "0"]
    assert [(r["changed"], r["value"], r["not_close"]) for r in failing] == [("degrees_above_25c", "60", "17")]
    together = [r for k, r in varied.items() if k[:2] == ("as listed", "every part") and "together" in k[2]]
    assert (sum(int(r["not_close"]) for r in together), sum(int(r["points"]) for r in together)) == (370, 6120)
    assert "370 of 6,120" in page
    assert VERSIONS["soldered and aged"] == pytest.approx(1.58)
