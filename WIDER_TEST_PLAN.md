# Wider test plan (saved before any result)

**Question.** With the corrector on, do cheap and expensive sensors still perform about the same at other
temperatures, and on a second battery?

**What was already known.** Before this was saved, only the shape of the new files had been looked at:
length, amp-hours, volts, amps, temperature, gaps, and the rest readings. No charge estimate had been run
on them, and no error or km had been worked out.

## Cases

| Battery | Temperatures (C) | Source, both CC BY 4.0 |
|---|---|---|
| LG 18650HG2 | 25 (the published result), 40, 10, 0, -10, -20 | [10.17632/b5mj79w5w9.2](https://doi.org/10.17632/b5mj79w5w9.2) |
| Samsung INR21700 30T | 25, 40, 10, 0, -10, -20 | [10.17632/9xyvy2njj3.2](https://doi.org/10.17632/9xyvy2njj3.2) |

## Drives

The same split as before, in every case. The two groups never overlap.

- **Setup:** HPPC and C20DisCh (capacity and voltage table), then UDDS, LA92, Mixed1, Mixed2 (resistance and
  corrector speed).
- **Test:** US06, Mixed3 to Mixed8. Used for results only.

A drive is **left out**, not repaired, if its rows run backward in time, if it has a hole longer than 10 s, or if
the cell starts more than 5 C away from the label. Repairing would mean guessing what happened in the hole.

| Left out | Job | Why |
|---|---|---|
| LG 40 C: Mixed4 to Mixed8 | test | the cell is at 23 to 25 C, and only 0.19 Ah is used |
| LG 10 C: LA92 | setup | rows out of order, and a 155 s hole |
| LG -10 C: Mixed4 | test | a 416 s hole |
| Samsung 40 C: Mixed3, Mixed4, Mixed5 | test | rows out of order, or holes of 323 to 3598 s |

LG has no Mixed3 at 10 and 0 C. So LG at 40 C has only **two** test drives, and Samsung at 40 C has four. The
result is sized for the worst drive, and fewer drives give fewer chances to find a bad one. Those rows are weaker.

**Kept:** in the cold, Mixed4 and Mixed8 start up to 0.15 V lower than the other drives. They use the same
amp-hours and end at the same rested voltage as the others (within 0.03 V), so they did start full. The voltage had
just settled for longer.

**HPPC in the cold:** the file recharges the cell part way. Only the rests before the amp-hour counter restarts
are used.

## Settings

For each case, found the same way as in `setup_cell.py`, from that case's own setup files:

- capacity (slow C/20 discharge), rested-voltage table, average volts
- resistance and corrector speed: the pair with the lowest average RMS error over its setup drives and the
  seven cases in `scenarios.py`

The speeds to pick from stay the same (300 to 7200 s). A cold cell has far more resistance and a Samsung has less, so
the resistances to pick from now run from 0.010 to 0.300 ohm. If the best one is at either end, that end is
extended, still on setup drives only, and it is noted here. LG at 25 C keeps the published `cell.json`.

**A car that never changes its settings.** Every case also runs with that battery's own 25 C settings, capacity
included. This shows what happens if the car doesn't adjust for temperature.

## Keeping the sensors equal

The five sensors, `sensors.csv` and `car.csv` stay exactly the same in every case: the same 28 x 10 cells, the same
9 hours, the same 45 C sensor box, the same voltmeter. Only the battery data and its settings change. The 1.9% morning
reset error was measured at 25 C. It is probably larger in the cold, so keeping it makes the counter alone look a
little too good there. That is a bias against our own claim, on purpose.

## Pass marks

The numbers come from the same `compare()` in `range_model.py` as the published result.

1. **Same:** with the corrector on, the best and worst of the five sensors are less than **1% of that case's range**
   apart in lost km (about 2 km).
2. **Same on a long day:** still under 1% when the effect of a steady sensor error is taken from the 19 hour slow
   discharge, if that is larger. The Samsung drives last only 0.4 to 1.2 hours, which may be too short for the
   error to build up fully.
3. **Worth using:** with the corrector on, **every one** of the five sensors loses fewer km than with the counter
   alone. Without this mark, a useless corrector would pass mark 1, because it would make all five equally bad.
   And if a good sensor does better without the corrector, then paying for a better sensor does help.

**A case holds only if it passes all three.** Otherwise it fails, and the README says which mark failed.

**Why 1%.** The app has said "barely matters" below 1% of range since step 6, before any of this data was
downloaded. The published result (0.4 km of 220 km, 0.2%) passes it with room to spare.

## Check of the check

- The new code must first give the published LG 25 C numbers.
- On every drive that is used, adding up the amps must match the tester's amp-hours within 0.5% of a full cell.

## Extra checks (reported, not scored)

- The looser "95 in 100" reserve rule.
- Sensors as cold as the battery instead of at 45 C. The ACS772's offset limit below 25 C is 20 mV, not 8 mV.
- How far the lab tester's own limit (0.075 A) could shift the truth.

## If something goes wrong

The pass marks, the drives and the split don't change after this is saved. A bug found later is fixed and
written down here with its date and what it changed.

---

# Notes added after the plan was saved (nothing above was changed)

- **26 Dec 2026, before any test drive was run.** The best resistance landed on an end of the list twice, on setup
  drives only: 0.300 ohm for LG at -20 C and 0.010 ohm for Samsung at 40 C. As planned, the list was extended to run
  from 0.005 to 0.500 ohm. Three cold cases picked 7200 s, the slowest corrector speed on offer. That list
  stays as it is.
- **26 Dec 2026, after the results were in.** Three extra checks were added to help explain them: the result without
  US06, the cheapest sensor against the dearest when each uses its better method, and how mark 3 would change if the
  lab's truth were off by the tester's rated limit. They aren't scored. No mark, drive or setting was
  changed after the results.
- **26 Dec 2026, final review.** The list of left-out files above is not complete. Both datasets also have a steady highway
  drive (HWFET): the Samsung at every temperature, and the LG at every one but 25 C, where the file is empty. The LG's
  empty file was the reason it was in neither list, and the others were not noticed. They have still not been downloaded or
  run, so no result changed.
