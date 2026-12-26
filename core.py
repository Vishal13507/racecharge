"""RaceCharge core: how full is the battery? Three short functions.

Signs and units, used everywhere:
  current  amps, POSITIVE = charge leaving the cell (discharge), negative = charging
  charge   a fraction of a full cell: 1.0 = full, 0.0 = empty
  celsius  the temperature of the cell itself, not of the air

Missing readings (nan), same rule in core.c:
  no amps or no time        keep the last estimate for this step
  no volts or temperature   count the amps, but skip the corrector
"""
from math import isfinite

COLDEST, HOTTEST = -40, 80  # a cell can't be outside this, so the thermometer must be broken


def look_up(reading, table):
    """Find the answer for a reading in a small table (straight lines between points).

    table is a list of (answer, reading) pairs, lowest reading first.
    Past either end, use the answer at that end.
    """
    if reading <= table[0][1]:
        return table[0][0]
    for (a0, r0), (a1, r1) in zip(table, table[1:]):
        if reading <= r1:
            return a0 + (a1 - a0) * (reading - r0) / (r1 - r0)
    return table[-1][0]


def update_charge(charge, amps, volts, celsius, dt, cell, use_corrector=True):
    """Move the charge estimate forward by one time step of dt seconds."""
    if not (isfinite(amps) and isfinite(dt)):
        return charge

    # 1. Charge counter: amps x hours = the amp-hours that just left the cell.
    #    A steady sensor error is added up here on every step, so it keeps growing.
    charge = charge - amps * dt / 3600 / cell["capacity_ah"]

    if use_corrector and isfinite(volts) and COLDEST <= celsius <= HOTTEST:
        # 2. A cold cell has more resistance, so look it up for the temperature right now.
        resistance = look_up(celsius, cell["resistance_table"])  # (ohm, celsius) pairs

        # 3. Under load the terminals read low by about amps x resistance.
        #    Add that back to guess the voltage the cell would show at rest.
        rest_volts = volts + amps * resistance
        voltage_charge = look_up(rest_volts, cell["rest_table"])  # (charge, volts) pairs

        # 4. Nudge the counter a tiny bit toward the voltage's answer.
        #    Small steps average out the voltage's jumps, but still stop slow drift.
        #    After a long gap, never move more than all the way there.
        step = min(1.0, dt / cell["corrector_seconds"])
        charge = charge + (voltage_charge - charge) * step

    return min(max(charge, 0.0), 1.0)  # a cell can't be under empty or over full


def run_cycle(times, amps, volts, celsius, start_charge, cell, use_corrector=True):
    """Estimate charge at every sample of a drive. Returns a list as long as times.

    Needs at least one sample. A missing start charge (nan) stays missing."""
    charge = start_charge
    history = [charge]
    for k in range(1, len(times)):
        dt = times[k] - times[k - 1]
        charge = update_charge(charge, amps[k], volts[k], celsius[k], dt, cell, use_corrector)
        history.append(charge)
    return history
