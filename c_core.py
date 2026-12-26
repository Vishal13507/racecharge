"""Compile core.c with gcc and call it from Python, so the two versions can be compared."""
import ctypes
import functools
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from battery_data import HERE

DOUBLES = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
COLUMN = ctypes.POINTER(ctypes.c_double)


class Cell(ctypes.Structure):
    """Must list the same things in the same order as Cell in core.h."""
    _fields_ = [("capacity_ah", ctypes.c_double), ("corrector_seconds", ctypes.c_double),
                ("rest_size", ctypes.c_int), ("rest_charge", COLUMN), ("rest_volts", COLUMN),
                ("resistance_size", ctypes.c_int), ("resistance_ohm", COLUMN),
                ("resistance_celsius", COLUMN)]


@functools.cache
def build():
    """Compile core.c into a temporary folder and load it, once. Warnings count as errors."""
    out = Path(tempfile.mkdtemp()) / "core.so"
    subprocess.run(["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-O2", "-ffp-contract=off",
                    "-shared", "-fPIC", str(HERE / "core.c"), "-o", str(out)], check=True)
    lib = ctypes.CDLL(str(out))
    lib.run_cycle.argtypes = [ctypes.c_int, DOUBLES, DOUBLES, DOUBLES, DOUBLES, ctypes.c_double,
                              ctypes.POINTER(Cell), ctypes.c_int, DOUBLES]
    lib.run_cycle.restype = None
    return lib


def columns(table):
    """(answer, reading) pairs as a size and two C columns."""
    n = len(table)
    return n, *((ctypes.c_double * n)(*[pair[k] for pair in table]) for k in (0, 1))


def run_in_c(times, amps, volts, celsius, start_charge, cell, use_corrector=True):
    """Same inputs and answer as run_cycle in core.py, and about 100 times faster."""
    readings = [np.ascontiguousarray(x, dtype=np.float64) for x in (times, amps, volts, celsius)]
    c_cell = Cell(cell["capacity_ah"], cell["corrector_seconds"],
                  *columns(cell["rest_table"]), *columns(cell["resistance_table"]))
    history = np.empty(len(times))
    build().run_cycle(len(times), *readings, start_charge, ctypes.byref(c_cell),
                      int(use_corrector), history)
    return history
