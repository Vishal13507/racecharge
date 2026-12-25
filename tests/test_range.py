"""Checks of the range model, the source labels, and the model against full simulation."""
import csv
from multiprocessing import Pool

import numpy as np
import pytest

from battery_data import HERE, TEST, load_cell, load_cycle
from core import run_cycle
from range_model import (NO_SENSOR, best_to_buy_today, compare, error_parts, load_car, load_corrector_effect,
                         load_sensors, pack, ranking, reserve_percent, sensor_limits)

CAR, CELL, SENSORS, EFFECT = load_car(), load_cell(), load_sensors(), load_corrector_effect()


def make_sensor(**kw):
    s = dict(name="made up for this test", price_usd=10.0, offset_a=0.0,
             offset_drift_a_per_c=0.0, gain_percent=0.0, gain_drift_percent_per_c=0.0,
             noise_a=0.0, overload_offset_a=0.0, range_a=100.0, in_stock=1)
    return {**s, **kw}


def test_one_amp_of_offset_for_nine_hours_by_hand():
    # 1 A x 9 h = 9 Ah, out of 10 x 2.7782 = 27.782 Ah.
    parts = error_parts(make_sensor(offset_a=1.0), CAR, CELL, EFFECT, corrector=False)
    assert parts["offset"] == pytest.approx(100 * 9 / 27.782)


def test_lost_km_by_hand():
    # Reserve 10% of a 2882 Wh battery is 288.2 Wh, and at 13.1 Wh/km that is 22 km.
    p = pack(CAR, CELL)
    assert p["wh"] == pytest.approx(10 * 2.7782 * 28 * 3.7046)
    rows = compare([make_sensor(offset_a=0.0)], CAR, CELL, EFFECT, corrector=False)
    assert rows[1]["lost_km"] == pytest.approx(p["wh"] * rows[1]["reserve_percent"] / 100 / 13.1)


def test_zeroing_removes_offset_but_not_drift_and_needs_a_drift_figure():
    s = make_sensor(offset_a=0.2, offset_drift_a_per_c=0.01)
    assert sensor_limits(s, CAR, zeroed=True)[0] == pytest.approx(0.01 * CAR["degrees_above_25c"])
    unknown = make_sensor(offset_a=0.2, offset_drift_a_per_c=None)
    assert sensor_limits(unknown, CAR, zeroed=True)[0] == pytest.approx(0.2)


def test_worse_sensor_never_loses_fewer_km():
    for corrector in (True, False):
        for rule in ("every part", "95 in 100"):
            good, bad = [reserve_percent(error_parts(make_sensor(offset_a=o, gain_percent=o), CAR,
                         CELL, EFFECT, corrector), rule) for o in (0.01, 0.5)]
            assert good < bad


def test_km_per_dollar_is_measured_from_having_no_sensor():
    rows = compare(SENSORS, CAR, CELL, EFFECT)
    none = rows[0]
    assert none["name"] == NO_SENSOR and none["km_gained"] == 0
    for r in rows[1:]:
        assert r["km_gained"] == pytest.approx(none["lost_km"] - r["lost_km"])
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
    times, amps, volts, true = load_cycle(name, CELL["capacity_ah"])
    n = CAR["cells_in_parallel"]
    # What the pack sensor reads, shared back down to one cell.
    pack_amps = amps * n * (1 + sign * gain / 100) + sign * offset
    pack_amps = pack_amps + np.random.default_rng(2).normal(0, noise, len(amps))
    volts = volts - sign * CAR["voltmeter_error_mv"] / 1000 * corrector
    cell = {**CELL, "capacity_ah": CELL["capacity_ah"] / (1 + sign * CAR["capacity_error_percent"] / 100)}
    e = 100 * (np.array(run_cycle(times.tolist(), (pack_amps / n).tolist(), volts.tolist(),
                                  1.0, cell, corrector)) - true)
    if corrector:
        return float(np.abs(e).max())
    end = np.flatnonzero(np.abs(amps) > 0.01)[-1]
    return float(abs(e[end])), float(times[end] / 3600), float(1 - true[end])


def test_model_covers_a_full_simulation_with_the_corrector():
    jobs = [(d, s, sign, True) for s in SENSORS for d in TEST for sign in (1, -1)]
    with Pool() as pool:
        worst = np.array(pool.map(simulate, jobs)).reshape(len(SENSORS), -1).max(axis=1)
    for sensor, simulated in zip(SENSORS, worst):
        promised = sum(error_parts(sensor, CAR, CELL, EFFECT, True).values())
        print(f"{sensor['name']:30} simulated {simulated:.2f}%  model {promised:.2f}%")
        assert simulated <= promised + 0.01          # the reserve is never too small
        assert promised - simulated < 1.0            # and not wildly too large


def test_model_matches_a_full_simulation_of_the_counter_alone():
    with Pool() as pool:
        results = pool.map(simulate, [("Mixed4", s, 1, False) for s in SENSORS])
    for sensor, (simulated, hours, used) in zip(SENSORS, results):
        car = {**CAR, "hours_between_resets": hours, "battery_used_between_resets": used,
               "voltmeter_error_mv": 0}
        model = sum(error_parts(sensor, car, CELL, EFFECT, False).values())
        print(f"{sensor['name']:30} simulated {simulated:.2f}%  model {model:.2f}%")
        assert simulated == pytest.approx(model, abs=0.15)
