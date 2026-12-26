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


def errors_percent(drive, cell, scenario, use_corrector, run=run_cycle):
    """Estimated minus true charge at every sample, in % of a full cell. + = reads too high.

    run is run_cycle from core.py, or the same thing in C when speed matters.
    """
    times, amps, volts, true = drive
    if scenario["start"] > 0:
        # A full cell can't start "too full", so join this drive when it is truly at 80%.
        k = int(np.argmax(true <= 0.80))
        times, amps, volts, true = times[k:], amps[k:], volts[k:], true[k:]
    estimate = run(times.tolist(), (amps + scenario["amps"]).tolist(),
                   (volts + scenario["volts"]).tolist(),
                   true[0] + scenario["start"], cell, use_corrector)
    return 100 * (np.array(estimate) - true)
