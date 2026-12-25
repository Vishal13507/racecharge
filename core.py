"""RaceCharge core: how full is the battery? Three short functions.

Signs and units, used everywhere:
  current  amps, POSITIVE = charge leaving the cell (discharge), negative = charging
  charge   a fraction of a full cell: 1.0 = full, 0.0 = empty

Missing readings (nan), same rule in core.c:
  no amps   keep the last estimate for this step
  no volts  count the amps, but skip the corrector
"""
from math import isfinite


def rest_voltage_to_charge(volts, table):
    """Look up charge from the voltage of a rested cell (straight lines between points).

    table is a list of (charge, volts) pairs, from empty to full.
    """
    if volts <= table[0][1]:
        return table[0][0]
    for (c0, v0), (c1, v1) in zip(table, table[1:]):
        if volts <= v1:
            return c0 + (c1 - c0) * (volts - v0) / (v1 - v0)
    return table[-1][0]


def update_charge(charge, amps, volts, dt, cell, use_corrector=True):
    """Move the charge estimate forward by one time step of dt seconds."""
    if not isfinite(amps):
        return charge

    # 1. Charge counter: amps x hours = the amp-hours that just left the cell.
    #    A steady sensor error is added up here on every step, so it keeps growing.
    charge = charge - amps * dt / 3600 / cell["capacity_ah"]

    if use_corrector and isfinite(volts):
        # 2. Under load the terminals read low by about amps x resistance.
        #    Add that back to guess the voltage the cell would show at rest.
        rest_volts = volts + amps * cell["resistance_ohm"]
        voltage_charge = rest_voltage_to_charge(rest_volts, cell["rest_table"])

        # 3. Nudge the counter a tiny bit toward the voltage's answer.
        #    Small steps average out the voltage's jumps, but still stop slow drift.
        #    After a long gap, never move more than all the way there.
        step = min(1.0, dt / cell["corrector_seconds"])
        charge = charge + (voltage_charge - charge) * step

    return min(1.0, max(0.0, charge))  # a cell can't be under empty or over full


def run_cycle(times, amps, volts, start_charge, cell, use_corrector=True):
    """Estimate charge at every sample of a drive. Returns a list as long as times."""
    charge = start_charge
    history = [charge]
    for k in range(1, len(times)):
        dt = times[k] - times[k - 1]
        charge = update_charge(charge, amps[k], volts[k], dt, cell, use_corrector)
        history.append(charge)
    return history
