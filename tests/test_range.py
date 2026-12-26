"""Checks of the range model, the source labels, and the model against full simulation."""
import csv
from multiprocessing import Pool

import numpy as np
import pytest

from battery_data import HERE, TEST, load_cell, load_cycle
from core import run_cycle
import range_model
from rank_sensors import converter_table
from range_model import (NO_SENSOR, best_to_buy_today, compare, energy_below, load_car,
                         load_corrector_effect, load_sensors, pack, parts_counter_alone,
                         parts_with_corrector, parts_without_sensor, ranking, reserve_percent,
                         sensor_limits, worst_drive)

CAR, CELL, SENSORS, EFFECT = load_car(), load_cell(), load_sensors(), load_corrector_effect()
WORST = worst_drive(EFFECT)


def make_sensor(**kw):
    s = dict(name="made up for this test", price_usd=10.0, offset_a=0.0,
             offset_drift_a_per_c=0.0, gain_percent=0.0, gain_drift_percent_per_c=0.0,
             noise_a=0.0, overload_offset_a=0.0, range_a=100.0, in_stock=1,
             max_volts=None, mv_per_amp=None)
    return {**s, **kw}


def test_one_amp_of_offset_for_nine_hours_by_hand():
    # 1 A x 9 h = 9 Ah, out of 10 x 2.7782 = 27.782 Ah.
    parts = parts_counter_alone(make_sensor(offset_a=1.0), CAR, CELL)
    assert parts["offset"] == pytest.approx(100 * 9 / 27.782)


def test_lost_km_by_hand():
    # A straight-line cell from 3 V to 4 V. Its last 20% runs from 3.0 to 3.2 V, average 3.1,
    # and the whole cell averages 3.5. So that 20% of charge holds 20 x 3.1 / 3.5 = 17.71% of energy.
    cell = {**CELL, "rest_table": [(0.0, 3.0), (0.5, 3.5), (1.0, 4.0)]}
    assert energy_below(20, cell) == pytest.approx(20 * 3.1 / 3.5)
    assert energy_below(100, cell) == pytest.approx(100)
    assert energy_below(0, cell) == 0
    # Battery: 10 x 2.7782 Ah x 28 x 3.7046 V = 2882 Wh, and at 13.1 Wh/km that is 220 km.
    p = pack(CAR, CELL)
    assert p["km"] == pytest.approx(10 * 2.7782 * 28 * 3.7046 / 13.1)
    row = compare([make_sensor()], CAR, CELL, EFFECT)[1]
    assert row["lost_km"] == pytest.approx(p["km"] * energy_below(row["reserve_percent"], CELL) / 100)


def test_zeroing_removes_offset_but_not_drift_and_needs_a_drift_figure():
    s = make_sensor(offset_a=0.2, offset_drift_a_per_c=0.01)
    assert sensor_limits(s, CAR, zeroed=True)[0] == pytest.approx(0.01 * CAR["degrees_above_25c"])
    unknown = make_sensor(offset_a=0.2, offset_drift_a_per_c=None)
    assert sensor_limits(unknown, CAR, zeroed=True)[0] == pytest.approx(0.2)


def test_worse_sensor_never_loses_fewer_km():
    for corrector in (True, False):
        for rule in range_model.RULES:
            good, bad = [make_sensor(offset_a=x, gain_percent=x) for x in (0.01, 0.5)]
            rows = compare([good, bad], CAR, CELL, EFFECT, corrector, rule)
            assert rows[1]["lost_km"] < rows[2]["lost_km"]


def test_km_gained_is_the_middle_drive_against_no_sensor():
    rows = compare(SENSORS, CAR, CELL, EFFECT)
    assert rows[0]["name"] == NO_SENSOR and rows[0]["km_gained"] == 0
    by_drive = [compare(SENSORS, CAR, CELL, {name: e}) for name, e in EFFECT.items()]
    for k, r in enumerate(rows[1:], start=1):
        gains = sorted(one[0]["lost_km"] - one[k]["lost_km"] for one in by_drive)
        assert (r["gained_low"], r["km_gained"], r["gained_high"]) == pytest.approx(
            (gains[0], gains[3], gains[6]))
        assert r["km_per_dollar"] == pytest.approx(r["km_gained"] / r["price_usd"])
    assert len(ranking(rows)) == 5


def test_sensor_smaller_than_the_cars_peak_current_is_flagged():
    car = {**CAR, "peak_pack_amps": 60}
    rows = compare([make_sensor(range_a=59.0), make_sensor(range_a=60.0)], car, CELL, EFFECT)
    assert [r["too_small"] for r in rows[1:]] == [True, False]


def test_best_to_buy_today_skips_out_of_stock_and_too_small():
    sensors = [make_sensor(name="sold out", price_usd=1.0, in_stock=0),
               make_sensor(name="too small", price_usd=2.0, range_a=1.0),
               make_sensor(name="buy this", price_usd=9.0)]
    rows = compare(sensors, CAR, CELL, EFFECT)
    assert ranking(rows)[0] == "sold out"
    assert best_to_buy_today(rows) == "buy this"
    assert best_to_buy_today(compare(sensors[:2], CAR, CELL, EFFECT)) is None


def test_every_car_number_is_sourced_with_a_link_or_assumed_with_a_reason():
    with open(HERE / "car.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            assert row["status"] in ("sourced", "assumed"), row["name"]
            assert row["reason"]
            if row["status"] == "sourced":
                assert row["source"].startswith("https://"), row["name"]


def test_five_sensors_each_with_datasheet_price_link_and_date():
    assert len(SENSORS) == 5
    for s in SENSORS:
        assert s["datasheet"].startswith("https://") and s["where"] and s["how"]
        assert s["price_link"].startswith("https://") and s["price_date"] and s["price_usd"] > 0
        # Every blank must be explained in words, never filled in.
        blanks = [k for k in ("offset_drift_a_per_c", "gain_drift_percent_per_c", "noise_a")
                  if s[k] is None]
        assert not blanks or " no " in s["how"].lower() or "no separate" in s["how"].lower()


def simulate(job):
    """Worst error with all of a sensor's limits pushed the same bad way on a real test drive."""
    name, sensor, sign, corrector = job
    offset, gain, noise = sensor_limits(sensor, CAR)
    times, amps, volts, celsius, true = load_cycle(name, CELL["capacity_ah"])
    n = CAR["cells_in_parallel"]
    # What the pack sensor reads, shared back down to one cell.
    pack_amps = amps * n * (1 + sign * gain / 100) + sign * offset
    pack_amps = pack_amps + np.random.default_rng(2).normal(0, noise, len(amps))
    volts = volts - sign * CAR["voltmeter_error_mv"] / 1000 * corrector
    cell = {**CELL, "capacity_ah": CELL["capacity_ah"] / (1 + sign * CAR["capacity_error_percent"] / 100)}
    e = 100 * (np.array(run_cycle(times.tolist(), (pack_amps / n).tolist(), volts.tolist(),
                                  celsius.tolist(), 1.0, cell, corrector)) - true)
    if corrector:
        return float(np.abs(e).max())
    end = np.flatnonzero(np.abs(amps) > 0.01)[-1]
    return float(abs(e[end])), float(times[end] / 3600), float(1 - true[end])


def test_model_covers_a_full_simulation_with_the_corrector():
    jobs = [(d, s, sign, True) for s in SENSORS for d in TEST for sign in (1, -1)]
    with Pool() as pool:
        worst = np.array(pool.map(simulate, jobs)).reshape(len(SENSORS), -1).max(axis=1)
    for sensor, simulated in zip(SENSORS, worst):
        promised = sum(parts_with_corrector(sensor, CAR, WORST).values())
        print(f"{sensor['name']:30} simulated {simulated:.2f}%  model {promised:.2f}%")
        assert simulated <= promised + 0.01          # the reserve is never too small
        assert promised - simulated < 1.0            # and not wildly too large


def test_model_matches_a_full_simulation_of_the_counter_alone():
    with Pool() as pool:
        results = pool.map(simulate, [("Mixed4", s, 1, False) for s in SENSORS])
    for sensor, (simulated, hours, used) in zip(SENSORS, results):
        car = {**CAR, "hours_between_resets": hours, "battery_used_between_resets": used,
               "voltmeter_error_mv": 0, "reset_error_percent": 0}
        model = sum(parts_counter_alone(sensor, car, CELL).values())
        print(f"{sensor['name']:30} simulated {simulated:.2f}%  model {model:.2f}%")
        assert simulated == pytest.approx(model, abs=0.15)


# ---------- Found by the step 7 review ----------

def test_sensor_numbers_follow_from_the_raw_datasheet_values():
    s = {x["name"].split()[1]: x for x in SENSORS}
    assert s["ACS772LCB-050B"]["offset_a"] == pytest.approx(8 / 40)         # 8 mV, 40 mV per A
    assert s["ACS772LCB-050B"]["noise_a"] == pytest.approx(3.4 / 40)
    assert s["ACS772LCB-050B"]["gain_percent"] == 1.25
    assert s["CASR"]["offset_a"] == 0.058
    assert s["CASR"]["offset_drift_a_per_c"] == pytest.approx(3e-6 * 2500 / 12.5)  # 3 ppm of 2.5 V
    assert s["CASR"]["gain_percent"] == 0.7
    assert s["LA"]["offset_a"] == pytest.approx(0.2e-3 * 1000)              # 0.2 mA, 1000 turns
    assert s["LA"]["offset_drift_a_per_c"] == pytest.approx(0.6 / 60)
    assert s["LA"]["gain_percent"] == 0.65
    assert s["INA228"]["offset_a"] == pytest.approx(1e-6 / 0.5e-3)          # 1 uV, 0.5 mOhm
    assert s["INA228"]["gain_percent"] == pytest.approx(0.05 + 1)
    assert s["IVT-S-100"]["offset_a"] == 0.008
    assert s["IVT-S-100"]["gain_percent"] == 0.4


def test_drift_spike_and_converter_all_add_up_by_hand():
    s = make_sensor(offset_a=0.1, offset_drift_a_per_c=0.01, gain_percent=1, noise_a=0.5,
                    gain_drift_percent_per_c=0.02, overload_offset_a=0.3, mv_per_amp=12)
    car = {**CAR, "degrees_above_25c": 20, "converter_error_mv": 2.4}
    assert sensor_limits(s, car) == pytest.approx((0.1 + 0.2 + 0.2, 1.4, 0.5))
    assert sensor_limits(s, car, after_overload=True)[0] == pytest.approx(0.8)
    assert sensor_limits(s, car, zeroed=True)[0] == pytest.approx(0.2)  # only drift is left


def test_parts_with_corrector_by_hand():
    effect = dict(own=2, per_amp_offset=4, per_percent_gain=0.1, per_amp_noise=0.5,
                  per_millivolt=0.2, own_without_sensor=7)
    car = {**CAR, "cells_in_parallel": 10, "capacity_error_percent": 3, "voltmeter_error_mv": 5}
    s = make_sensor(offset_a=1, gain_percent=2, noise_a=1)
    assert parts_with_corrector(s, car, effect) == pytest.approx(
        dict(method=2, offset=0.4, gain=0.2, noise=0.05, capacity=0.3, voltmeter=1))
    assert parts_without_sensor(car, effect) == pytest.approx(
        dict(method=7, offset=0, gain=0, noise=0, capacity=0.3, voltmeter=1))


def test_parts_counter_alone_by_hand():
    cell = {**CELL, "capacity_ah": 1.0, "rest_table": [(0.0, 3.0), (0.5, 3.5), (1.0, 3.6)]}
    car = {**CAR, "cells_in_parallel": 10, "hours_between_resets": 1, "seconds_per_reading": 1,
           "battery_used_between_resets": 0.5, "capacity_error_percent": 3,
           "voltmeter_error_mv": 2, "reset_error_percent": 1.5}
    s = make_sensor(offset_a=1, gain_percent=2, noise_a=1)
    assert parts_counter_alone(s, car, cell) == pytest.approx(dict(
        method=1.5, offset=10, gain=1, capacity=1.5,
        noise=100 * 3 * 60 / 3600 / 10,   # 3 sigma, square root of 3600 readings is 60
        voltmeter=2 * 0.5))               # flattest part: 50% over 100 mV


def test_both_reserve_rules_by_hand():
    parts = dict(method=2, capacity=1, offset=3, gain=0, noise=0, voltmeter=4)
    assert reserve_percent(parts) == 10
    # 3 and 4 are 3 sigma each, so together 5 / 3 is one sigma. 95 of 100 is 1.645 sigma.
    assert reserve_percent(parts, "95 in 100") == pytest.approx(2 + 1 + 1.645 * 5 / 3)
    assert reserve_percent({**parts, "offset": 500}) == 100


def test_best_method_keeps_the_smaller_reserve():
    noisy_start = {**CAR, "reset_error_percent": 0, "capacity_error_percent": 0}
    sensors = [make_sensor(offset_a=0.001), make_sensor(offset_a=1.0)]
    on, off, best = [compare(sensors, noisy_start, CELL, EFFECT, c)[1:] for c in (True, False, "best")]
    for a, b, c in zip(on, off, best):
        assert c["reserve_percent"] == min(a["reserve_percent"], b["reserve_percent"])
    assert [r["corrector"] for r in best] == [False, True]


def test_a_sensor_worse_than_none_is_never_recommended():
    car = {**CAR, "capacity_error_percent": 10}
    rows = compare(SENSORS, car, CELL, EFFECT, corrector=False)
    assert all(r["km_gained"] < 0 and r["km_per_dollar"] is None for r in rows[1:])
    assert best_to_buy_today(rows) is None


def test_voltage_limit_is_checked_against_the_full_battery():
    flags = {r["name"]: r["low_side_only"] for r in compare(SENSORS, CAR, CELL, EFFECT)}
    assert [n for n, low in flags.items() if low] == ["TI INA228 + 0.5 mOhm shunt"]  # 85 V < 118 V
    small_pack = {**CAR, "cells_in_series": 20}  # 84 V when full
    assert not any(r["low_side_only"] for r in compare(SENSORS, small_pack, CELL, EFFECT))


@pytest.fixture
def edit_sensors(monkeypatch, tmp_path):
    """Change one cell of a copy of sensors.csv and load it."""
    def edit(column=None, value=None, encoding="utf-8", rows=None):
        with open(HERE / "sensors.csv", encoding="utf-8") as f:
            table = list(csv.DictReader(f))
        if column:
            table[0][column] = value
        with open(tmp_path / "sensors.csv", "w", newline="", encoding=encoding) as f:
            w = csv.DictWriter(f, table[0].keys())
            w.writeheader()
            w.writerows(table[:rows])
        monkeypatch.setattr(range_model, "HERE", tmp_path)
        return load_sensors()
    return edit


@pytest.mark.parametrize("column, value", [
    ("price_usd", ""), ("price_usd", "0"), ("price_usd", "$26.08"), ("range_a", ""),
    ("gain_percent", ""), ("offset_a", "nan"), ("offset_a", "-1")])
def test_bad_number_in_sensors_csv_names_the_sensor_and_column(edit_sensors, column, value):
    with pytest.raises(ValueError, match=f"ACS772.*{column}"):
        edit_sensors(column, value)


def test_empty_sensor_list_blank_spike_and_excel_file(edit_sensors):
    with pytest.raises(ValueError, match="no rows"):
        edit_sensors(rows=0)
    assert len(edit_sensors(encoding="utf-8-sig")) == 5
    sensors = edit_sensors("overload_offset_a", "")
    assert compare(sensors, CAR, CELL, EFFECT, after_overload=True)[1]["lost_km"] > 0


# ---------- The README must show the numbers the code gives ----------

def readme_table(first_heading):
    """Rows of the README table that has this text in its heading line, as {sensor: cells}."""
    lines = (HERE / "README.md").read_text(encoding="utf-8").splitlines()
    start = next(k for k, line in enumerate(lines) if first_heading in line and line[0] == "|")
    rows = {}
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        name, *cells = [c.strip() for c in line.strip("|").split("|")]
        rows[name] = cells
    return rows


def test_readme_main_table_matches_the_model():
    shown = readme_table("Km per $")
    on, off = (compare(SENSORS, CAR, CELL, EFFECT, c) for c in (True, False))
    assert shown.pop(NO_SENSOR)[2] == f"{on[0]['lost_km']:.1f}"
    assert shown == {a["name"]: [
        f"${a['price_usd']:.2f}", f"{b['lost_km']:.1f}", f"{a['lost_km']:.1f}",
        f"{a['km_gained']:.1f} ({a['gained_low']:.1f} to {a['gained_high']:.1f})",
        f"{a['km_per_dollar']:.2f}"] for a, b in zip(on[1:], off[1:])}


def test_readme_converter_table_matches_the_model():
    table = converter_table(SENSORS, CAR, CELL, EFFECT)
    assert readme_table("Perfect converter") == {
        name: ["" if x is None else f"{x:.1f}" for x in values] for name, *values in table}
    # Sensors with a built-in converter must not change, and the two without a drift figure stay blank.
    values = {name.split()[1]: v for name, *v in table}
    assert values["INA228"][0] == values["INA228"][1]
    assert [n for n, v in values.items() if v[2] is None] == ["ACS772LCB-050B", "IVT-S-100"]
