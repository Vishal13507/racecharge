"""Read the McMaster files and say which are for setup and which are for testing."""
import json
from pathlib import Path

import numpy as np
from scipy.io import loadmat

HERE = Path(__file__).parent

# The two lists never overlap. All tuning uses SETUP only. See TEST_PLAN.md.
SETUP = ["UDDS", "LA92", "Mixed1", "Mixed2"]
TEST = ["US06", "Mixed3", "Mixed4", "Mixed5", "Mixed6", "Mixed7", "Mixed8"]
# HWFET is not listed: its 25 C record is 600 s at zero amps, so there is no drive in it.


def load(name):
    """Return times (s), amps (+ = discharge), volts and amp-hours used, as arrays."""
    found = list((HERE / "data").glob(f"*_{name}_25degC_LGHG2.mat"))
    if len(found) != 1:
        raise FileNotFoundError(f"Need one file for {name} in data/. Run: python get_data.py")
    m = loadmat(found[0], squeeze_me=True, struct_as_record=False)["meas"]
    # The file counts discharge as negative. We flip it so that discharge is positive.
    return (m.Time.astype(float), -m.Current.astype(float),
            m.Voltage.astype(float), -m.Ah.astype(float))


def load_cycle(name, capacity_ah):
    """Return times, amps, volts and TRUE charge for one drive cycle.

    "True" means the lab tester's own amp-hour counter. Each drive starts from a full cell.
    """
    times, amps, volts, used_ah = load(name)
    return times, amps, volts, 1.0 - used_ah / capacity_ah


def load_cell():
    """The cell's settings, found by setup_cell.py from the setup files."""
    file = HERE / "cell.json"
    if not file.exists():
        raise FileNotFoundError("cell.json is missing. Run: python setup_cell.py")
    return json.loads(file.read_text())
