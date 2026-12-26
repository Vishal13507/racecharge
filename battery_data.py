"""Read the lab files of three batteries, and say which drives are for setup and which are for testing."""
import json
from pathlib import Path

import numpy as np
from scipy.io import loadmat

HERE = Path(__file__).parent

# The setup and test lists never overlap. All tuning uses setup only. See the three test plans.
SETUP = ["UDDS", "LA92", "Mixed1", "Mixed2"]
TEST = ["US06", "Mixed3", "Mixed4", "Mixed5", "Mixed6", "Mixed7", "Mixed8"]
# HWFET, a steady highway drive, is in neither list. The LG's 25 C record of it is empty (600 s at zero amps).
# The LG's other temperatures and the Samsung do have one. It was not downloaded or used. See the README.

# How each battery's files are named. "special" holds tests whose file is spelled another way.
BATTERIES = {
    "LG HG2": dict(files="*_{test}_{minus}{degrees}degC_LGHG2.mat", minus="n", special={},
                   celsius=[25, 40, 10, 0, -10, -20], setup=SETUP, test=TEST),
    "Samsung 30T": dict(files="*_{test}_{minus}{degrees}degC_IN21700_30T.mat", minus="-", special={},
                        celsius=[25, 40, 10, 0, -10, -20], setup=SETUP, test=TEST),
    "Panasonic 18650PF": dict(files="* {minus}{degrees}degC_{test}_Pan18650PF.mat", minus="n",
                              special={"HPPC": "5?ulse_HPPC"},
                              celsius=[25, 10, 0, -10, -20],
                              setup=["UDDS", "LA92", "Cycle_1", "Cycle_2"],
                              # The highway drive was run twice at 25 C (HWFTa and HWFTb).
                              test=["US06", "HWFET", "HWFTa", "HWFTb", "NN", "Cycle_3", "Cycle_4"]),
}
APP_CASE = ("LG HG2", 25)  # a case = battery and temperature. This one is used all through the app.


def read_file(name, case=APP_CASE):
    """The raw record of one test."""
    battery, celsius = case
    b = BATTERIES[battery]
    pattern = b["files"].format(test=b["special"].get(name, name), degrees=abs(celsius),
                                minus=b["minus"] if celsius < 0 else "")
    if (battery, name) == ("Panasonic 18650PF", "C20DisCh"):
        pattern = "* C20 OCV Test_C20_25dC.mat"  # its only slow test, at 25 C
    found = list((HERE / "data").glob(pattern))
    if len(found) != 1:
        raise FileNotFoundError(f"Need one file like {pattern} in data/. Run: python get_data.py")
    return loadmat(found[0], squeeze_me=True, struct_as_record=False)["meas"]


def load(name, case=APP_CASE):
    """Return times (s), amps (+ = discharge), volts, cell temperature (C) and amp-hours used."""
    m = read_file(name, case)
    # The file counts discharge as negative. We flip it so that discharge is positive.
    return (m.Time.astype(float), -m.Current.astype(float), m.Voltage.astype(float),
            m.Battery_Temp_degC.astype(float), -m.Ah.astype(float))


def without_cooling_rest(columns):
    """Some Panasonic files begin with 1 to 2 hours of rest while the cell cools, 1 row a minute.
    Start after the last of those rows. Nothing is lost: no current has flowed yet."""
    times, amps, *_ = columns
    first_current = int(np.argmax(np.abs(amps) > 0.01))
    slow_rows = np.flatnonzero(np.diff(times[:first_current + 1]) > 10)
    start = slow_rows[-1] + 1 if len(slow_rows) else 0
    return tuple(c[start:] for c in columns)


def load_cycle(name, capacity_ah, case=APP_CASE):
    """Return times, amps, volts, cell temperature and TRUE charge for one drive.

    "True" means the lab tester's own amp-hour counter. Each drive starts from a full cell.
    """
    columns = load(name, case)
    if case[0] == "Panasonic 18650PF":
        columns = without_cooling_rest(columns)
    times, amps, volts, celsius, used_ah = columns
    return times, amps, volts, celsius, 1.0 - used_ah / capacity_ah


def why_left_out(case, name):
    """The reason this drive can't be used, or None if it is fine."""
    try:
        times, _, _, celsius, _ = load_cycle(name, 1.0, case)
    except FileNotFoundError:
        return "no such file"
    steps = np.diff(times[np.isfinite(times)])
    if steps.min() < 0:
        return "rows run backward in time"
    if steps.max() > 10:
        return "has a hole"
    if abs(celsius[0] - case[1]) > 5:
        return "wrong temperature"
    return None


def drives_of(case, job, capacity):
    """{name: drive} for the drives that can be used. job is "setup" or "test"."""
    return {n: load_cycle(n, capacity, case) for n in BATTERIES[case[0]][job]
            if not why_left_out(case, n)}


def load_cell():
    """The settings of the app's cell, found by setup_cell.py from the setup files."""
    file = HERE / "cell.json"
    if not file.exists():
        raise FileNotFoundError("cell.json is missing. Run: python setup_cell.py")
    return json.loads(file.read_text())
