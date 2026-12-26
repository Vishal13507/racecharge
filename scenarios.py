"""The things that go wrong in a car, added on purpose to the real drive data."""
import numpy as np

from core import run_cycle

# name, steady current error (A per cell), voltmeter error (V), starting charge error
SCENARIOS = [
    dict(name="nothing added", amps=0.0, volts=0.0, start=0.0),
    dict(name="current reads 50 mA low", amps=-0.05, volts=0.0, start=0.0),
    dict(name="current reads 50 mA high", amps=+0.05, volts=0.0, start=0.0),
    dict(name="starts 10% too low", amps=0.0, volts=0.0, start=-0.10),
    dict(name="starts 10% too high", amps=0.0, volts=0.0, start=+0.10),
    dict(name="voltmeter reads 5 mV low", amps=0.0, volts=-0.005, start=0.0),
    dict(name="voltmeter reads 5 mV high", amps=0.0, volts=+0.005, start=0.0),
]


def run_in_python(times, amps, volts, celsius, start_charge, cell, use_corrector=True):
    """run_cycle from core.py. Plain lists are faster than arrays in a Python loop."""
    return run_cycle(times.tolist(), amps.tolist(), volts.tolist(), celsius.tolist(), start_charge,
                     cell, use_corrector)


def errors_percent(drive, cell, scenario, use_corrector, run=run_in_python):
    """Estimated minus true charge at every sample, in % of a full cell. + = reads too high.

    run is the Python core, or the same thing in C when speed matters.
    """
    times, amps, volts, celsius, true = drive
    if scenario["start"] > 0:
        # A full cell can't start "too full", so join this drive when it is truly at 80%.
        k = int(np.argmax(true <= 0.80))
        times, amps, volts, celsius, true = (column[k:] for column in drive)
    estimate = run(times, amps + scenario["amps"], volts + scenario["volts"], celsius,
                   true[0] + scenario["start"], cell, use_corrector)
    return 100 * (np.array(estimate) - true)
