# INA228 against IVT-S, counting only (plan saved before any result)

**Question.** Without the corrector, is the $7 INA228 always close to the $376 IVT-S?

Nothing in `core.py`, the app, `car.csv` or `sensors.csv` changes. This only adds a check, `ina228_check.py`.

## What was already known

- LG at 25 C: 9.4 km lost with the INA228, 8.0 with the IVT-S. So that one gap (1.4 km) was known, and the formula is simple
  enough to guess that other batteries land near it. **This is a check of a formula, not a blind test.**
- Not known: the other gaps, and anything on the 11 new highway drives. Only their shape was looked at (length, holes, amps, temperature).

## What "close" means

**The INA228 loses less than 1% of that battery's range more than the IVT-S** (about 2 km). This is the line the
project has used for "barely matters" since step 6. If the INA228 loses less than the IVT-S, that is also close.

**"Always" means every scored point below.** One miss, and the answer is no.

## Two tests, because they show different things

**1. A whole day, by arithmetic.** `parts_counter_alone()` in `range_model.py`, unchanged. The battery only comes in through its
capacity, volts and voltage table, so the 17 rows can't differ much. They are not 17 separate proofs.

**2. The real lab drives.** `core.py` with the corrector off runs every usable drive, once clean and once with each
sensor's worst offset and gain error added to the real amps (all four sign combinations). The pack sensor's offset is
shared by the 10 parallel cells. The result is the largest move away from the clean run, as % of charge x range. It leaves out the reset,
capacity and voltmeter errors, which are the same for both sensors. **Drives last 0.4 to 9 hours, most under 3, so an offset has far less
time to grow than in a day.** Noise is left out here and counted in test 1.

Drives: setup and test drives, plus the highway drives. Nothing is tuned here, so the split doesn't matter. The rules for leaving a
damaged drive out stay the same as in [WIDER_TEST_PLAN.md](WIDER_TEST_PLAN.md).

## The 17 cases

LG and Samsung at 40, 25, 10, 0, -10, -20 C, and Panasonic at 25, 10, 0, -10, -20 C. That is the **battery's** temperature.

The highway drives (HWFET) of the Samsung (6) and the LG (5) were downloaded for this. All 11 match Mendeley's SHA-256, and none has a hole, a
jump back in time or a wrong temperature. **The LG at 25 C has none**: its file is empty (600 s at 0 A). It stays blank.

## What is varied (scored)

One at a time first, then every combination together. The middle value is the one in `car.csv`.

| Assumption | Values | Where from |
|---|---|---|
| Morning reset error, % | 0, 1, 1.4, **1.9**, 3, 5 | 1.9 measured after 10 minutes of rest, 1.4 is a guess for a whole night. 0 = perfect. 3 and 5 are assumed, for a poor reset |
| Hours between resets | 1, 3, **9**, 18, 36, 54 | 9 h is one World Solar Challenge day. 54 h is six days with no reset |
| **Sensor's** temperature, C | 25, **45**, 65, -20, 85 | 45 C is the hot box in `car.csv`. The chip is rated from -40 to 125 C and the IVT-S from -40 to 105 C. A sensor far below 25 C drifts as much as one far above |
| Battery used between resets | 0.5, **1** | 1 is the most that can be missing from one battery |

The sensor's temperature is never the battery's temperature, though both may be cold on a cold day.

**Solar charging (not scored).** One battery can go in and out more than once between resets. If the gain error is the same both ways, it cancels
on the way back, so only the net charge counts. I check that on a real discharge and recharge. Then I also show 2 and 3 batteries
with no cancelling, which is an upper limit.

## The shunt's own error

Read from the datasheets before writing this (INA228 rev. A, CSS2H-2512 rev. 01/26, IVT-S Feb 2026 and its 2018 manual).

- **Already in `sensors.csv`:** 1% shunt tolerance, 0.05% chip gain, 100 + 20 ppm per C drift, 1 uV chip offset and its drift.
- **In the datasheets, but missed:** soldering moves the shunt up to 0.50%. 2000 hours at full load and 130 C moves it up to 1.00%. The chip's 0.05% is given at 24 V, and
  the typical graph (Figure 6-9) shows about 0.08% more at 0 V, where it sits on the negative side. Together **1.58%**.
- **If the chip's own charge counter is used:** its clock can be 1% off, which adds straight to the count.
- **No number in any of them:** voltage made by heat at the shunt's joints ("low"), and the chip's ageing. For the IVT-S, the
  0.4% covers temperature. Neither document says that it covers ageing.

So test 1 runs three versions of the INA228: **as listed** (this decides the answer), **soldered and aged** (+1.58%, its own yes or no) and **soldered, aged and using the
chip's clock** (+2.58%). There is nothing to add to the IVT-S, because its maker gives no ageing number. That is a gap in what I can know, not proof that it doesn't age.

I also report how much more gain error the INA228 could have before it stops being close, how much the shunt heats itself on the real currents, and which
drives go over a sensor's range when scaled to the pack.

## If something goes wrong

The limit, the cases and the ranges don't change after this is saved. A bug is fixed and noted below with its date and effect.

---

# Notes added after the plan was saved (nothing above was changed)

- **26 Dec 2026, after the results were in.** The plan says that the drives last 0.4 to 9 hours. The longest is 6.2. The "all together" results are now
  saved separately for each sensor temperature, to show where the misses are. No limit, case or range was changed.
