"""Checks of the core with answers you can work out by hand."""
import pytest

from core import rest_voltage_to_charge, run_cycle, update_charge

TABLE = [(0.0, 3.0), (0.5, 3.6), (1.0, 4.2)]
CELL = dict(capacity_ah=2.0, resistance_ohm=0.1, rest_table=TABLE, corrector_seconds=1000)


def test_counter_one_amp_for_one_hour_uses_half_of_two_amp_hours():
    assert update_charge(1.0, 1.0, 0, 3600, CELL, use_corrector=False) == pytest.approx(0.5)


def test_charging_raises_the_estimate():
    assert update_charge(0.5, -1.0, 0, 360, CELL, use_corrector=False) == pytest.approx(0.55)


def test_estimate_stays_between_empty_and_full():
    assert update_charge(0.01, 100, 0, 3600, CELL, use_corrector=False) == 0.0
    assert update_charge(0.99, -100, 0, 3600, CELL, use_corrector=False) == 1.0


@pytest.mark.parametrize("volts, charge", [(2.0, 0), (3.0, 0), (3.3, 0.25), (3.6, 0.5),
                                           (3.9, 0.75), (4.2, 1), (5.0, 1)])
def test_lookup(volts, charge):
    assert rest_voltage_to_charge(volts, TABLE) == pytest.approx(charge)


def test_corrector_adds_back_the_voltage_lost_in_resistance():
    # 3.5 V at 1 A through 0.1 ohm means 3.6 V at rest, so 50%. The estimate is already 50%.
    charge = update_charge(0.5, 1.0, 3.5, 1.0, CELL)
    assert charge == pytest.approx(0.5 - 1 / 3600 / 2.0, abs=1e-6)


def test_corrector_pulls_a_wrong_start_to_the_right_answer():
    # A resting cell at 3.6 V is at 50%. Start at 90% and wait 5 corrector times.
    times = list(range(0, 5001))
    n = len(times)
    end = run_cycle(times, [0.0] * n, [3.6] * n, 0.9, CELL)[-1]
    assert end == pytest.approx(0.5 + 0.4 * 2.71828 ** -5, abs=1e-3)


def test_steady_sensor_error_grows_without_corrector_but_levels_off_with_it():
    # The cell really rests at 50%, but the sensor claims 0.1 A is flowing out.
    times = list(range(0, 10001))
    amps, volts = [0.1] * len(times), [3.6] * len(times)
    alone = run_cycle(times, amps, volts, 0.5, CELL, use_corrector=False)
    both = run_cycle(times, amps, volts, 0.5, CELL)
    assert alone[-1] == pytest.approx(0.5 - 0.1 * 10000 / 3600 / 2)
    assert abs(both[-1] - 0.5) < 0.02 < abs(alone[-1] - 0.5)
