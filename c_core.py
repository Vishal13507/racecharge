"""Compile core.c with gcc and call it from Python, so the two versions can be compared."""
import ctypes
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from battery_data import HERE

DOUBLES = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")


class Cell(ctypes.Structure):
    """Must list the same things in the same order as Cell in core.h."""
    _fields_ = [("capacity_ah", ctypes.c_double), ("resistance_ohm", ctypes.c_double),
                ("corrector_seconds", ctypes.c_double), ("table_size", ctypes.c_int),
                ("table_charge", ctypes.POINTER(ctypes.c_double)),
                ("table_volts", ctypes.POINTER(ctypes.c_double))]


def build():
    """Compile core.c into a temporary folder and load it. Warnings count as errors."""
    out = Path(tempfile.mkdtemp()) / "core.so"
    subprocess.run(["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-O2", "-ffp-contract=off",
                    "-shared", "-fPIC", str(HERE / "core.c"), "-o", str(out)], check=True)
    lib = ctypes.CDLL(str(out))
    lib.run_cycle.argtypes = [ctypes.c_int, DOUBLES, DOUBLES, DOUBLES, ctypes.c_double,
                              ctypes.POINTER(Cell), ctypes.c_int, DOUBLES]
    lib.run_cycle.restype = None
    return lib


def run_cycle_c(lib, times, amps, volts, start_charge, cell, use_corrector=True):
    """Same inputs and answer as run_cycle in core.py."""
    times, amps, volts = (np.ascontiguousarray(x, dtype=np.float64) for x in (times, amps, volts))
    n = len(cell["rest_table"])
    column = ctypes.c_double * n
    c_cell = Cell(cell["capacity_ah"], cell["resistance_ohm"], cell["corrector_seconds"], n,
                  column(*[c for c, v in cell["rest_table"]]),
                  column(*[v for c, v in cell["rest_table"]]))
    history = np.empty(len(times))
    lib.run_cycle(len(times), times, amps, volts, start_charge, ctypes.byref(c_cell),
                  int(use_corrector), history)
    return history
