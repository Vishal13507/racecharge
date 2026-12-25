# Test plan (written before looking at any test-drive result)

**Truth.** "True charge" is the lab tester's own amp-hour counter, divided by the cell's
measured capacity (2.7782 Ah, slow C/20 discharge). Each drive starts from a full cell.

| Job | Files | Used for |
|---|---|---|
| Setup | HPPC, C20DisCh | capacity and the rested-voltage table |
| Setup | UDDS, LA92, Mixed1, Mixed2 | choosing resistance and corrector speed |
| **Test** | US06, Mixed3 to Mixed8 | results only, never tuning |
| Not used | HWFET | its 25 C record is 600 s at zero amps |
| Not used | Cap_1C | only read to check the capacity |

**How settings are chosen.** Every pair in `setup_cell.py` is scored by its average RMS error
over the setup drives and the seven cases in `scenarios.py`. The lowest score wins.

**Pass/fail rules on the test drives.** The limits in 2 to 4 are about twice what the
setup drives gave (1.9% and 1.6%).

1. Counter alone, nothing added: never more than 0.5% wrong. (Checks the arithmetic.)
2. Counter + corrector, nothing added: never more than 4% wrong.
3. Both, starting 10% too low: at most 3% wrong at the end of every drive.
4. Both, starting 10% too high (joined at 80% charge): at most 3% wrong at the end.
5. Current reads 50 mA low: both beats the counter alone at the end of every drive.
6. Current reads 50 mA high: same.

If a rule fails, the failure is reported. The rule and the settings stay as they are.

**What was already known.** Before this was written, only the length, amp-hours, and the
smallest and largest volts, amps and temperature of the test files had been printed.

**Why the test is not fully independent.** It is the same single cell at 25 C, and the
Mixed drives are random mixes of the same four road cycles that the setup drives use. US06 is
the harshest style and was kept fully out of setup as its own drive.

---

# Results (added after the test ran; the plan above was not changed)

All six rules passed: see `results/step2_errors.csv` and `python check_errors.py`.

**A limit that no rule covers.** The tester is rated to 0.1% of its 75 A range, which allows a
steady 0.075 A error. Over these drives that could move the "truth" itself by 3.0 to 6.4%, which
is more than the corrector's error. So these tests show how an ADDED sensor error spreads. They
can't prove the charge is right to 1% in absolute terms.

---

# Step 5 rule: C against Python (written before the first comparison)

The C core uses the same 64-bit numbers and the same steps as `core.py`. On every sample of all
seven test drives, with the corrector on and off, and on the edge cases in `tests/test_c.py`,
the two charge estimates may differ by at most **0.000000001 (1e-9) of a full cell**.
That is far smaller than anything that matters, and still leaves room for rounding.

---

# Step 7: changes after the review

The core gained three guards: skip a step with no amps, skip the corrector with no volts, and never
move past the voltage's answer after a long gap. The real drives have no missing readings or long gaps, so
every number in `results/step2_errors.csv` stayed the same. No setting was tuned again.
US06 stays in the test set, although it now looks harsher than a solar car.
