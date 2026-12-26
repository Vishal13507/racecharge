# Temperature lookup plan (saved before any Panasonic result)

**The change.** The corrector adds back `amps x resistance` to guess the rested voltage. Until now it used one
fixed resistance per case. Now it looks up the resistance for the cell's temperature right now, in a small table.

**What was already known when this was saved**

- **The 12 old cases (LG and Samsung) have been seen.** A quick trial of this idea on their test drives went from
  4 to 7 passes, and that is why the idea was picked. So their new result is **not a fair test**. It only shows
  what the change does.
- **The Panasonic has not been seen.** Only the shape of its files was looked at (length, amps, volts,
  temperature, gaps, amp-hours), and its slow and pulse tests were read to write the rules below. No charge
  estimate had been run on any of its drives. **It is the fair test.**

## The method

1. For each battery and temperature, find the one resistance that suits its **setup** drives best, exactly as in
   [WIDER_TEST_PLAN.md](WIDER_TEST_PLAN.md) (same lists to pick from, same score).
2. Write it next to the cell's average temperature in those setup drives. That gives a table with one row per
   temperature, and one table per battery.
3. The corrector reads the cell's temperature at every step and takes the resistance from that table, with straight
   lines between rows. Colder or hotter than the table: use the row at that end.
4. With the table in place, choose the corrector speed again on the setup drives (same six speeds).

If the best resistance lands on an end of the list, the list is extended, on setup drives only, and that is noted
below. Averaging the temperature in other ways, and curved lines between rows, were tried on the LG and Samsung
**setup** drives. The error changed by less than 0.01%, so the simplest version was kept.

**Missing or bad temperature.** With no reading, or one outside -40 to 80 C, the corrector is skipped for that step
and only the counter runs. This is the same rule as for a missing voltage. A thermometer that is a few
degrees wrong can't be noticed this way.

## The new battery

Panasonic NCR18650PF, 2.9 Ah, [10.17632/wykht8y7tg.1](https://doi.org/10.17632/wykht8y7tg.1), CC BY 4.0, at 25, 10,
0, -10 and -20 C. There is no 40 C.

| Job | Files |
|---|---|
| Setup | pulse test (HPPC), slow C/20 test, UDDS, LA92, Cycle 1, Cycle 2 |
| **Test** | US06, HWFET (run twice at 25 C), NN, Cycle 3, Cycle 4 |

The split copies the old one: the same two city drives and the first two mixes are for setup. Test
drives are used for results only.

- **Capacity and average volts:** from the slow C/20 test. It exists at **25 C only**, so all five temperatures use
  its 2.9949 Ah and 3.6828 V, and get the same range. The pulse tests can't replace it: at 0 C two drives use
  2.61 Ah, more than the 2.48 Ah of the pulse test there.
- **Voltage table:** from each temperature's own pulse test. Those files leave out the rests, which show up as
  jumps in time of more than 600 s. The last reading before the next pulse is the rested voltage. The empty point comes
  from the 25 C slow test. Between the last pulse and empty the table is a straight line. In the cold that part is
  long (below 27% charge at -20 C), but the drives there stop at 42%.
- **Drives that begin with a cooling rest** (1 to 2 hours, one row a minute) start after the last of those slow
  rows. No current has flowed by then.
- **Damaged files:** the old rule. A drive is left out, not repaired, if its rows run backward in time, if it has a
  hole longer than 10 s, or if the cell starts more than 5 C from its label. By file shape, no drive is left out.

**What this battery can't show**

- Below 10 C the drives stop on purpose at 13 to 42% charge, so an almost empty cold cell isn't tested.
- The drives are shorter in the cold (0.7 to 2.5 h), which gives a steady sensor error less time to grow.
- The cell aged during the tests. The slow test was run after the 25 and 10 C drives and before the others.
- It is one cell. The drives are a truck's, and harder than a solar car's.

## Pass rules: the same three, unchanged

1. **Same:** with the corrector on, the best and worst of the five sensors are less than 1% of the range apart.
2. **Same on a long day:** still true when a steady sensor error has the 19 hour slow discharge to build up.
3. **Worth using:** with the corrector on, every one of the five sensors loses fewer km than without it.

A case **passes** only if all three are tested and pass. It **fails** if any one fails.

**Rule 2 needs a slow test, and the Panasonic has none at 10, 0, -10 and -20 C.** There it reads **"not tested"**. If rules 1
and 3 pass there, the case reads "not fully tested". It is never counted as a pass.

## The two questions, answered separately

1. **Are all sensors about the same with the corrector?** Yes if rules 1 and 2 pass. No if either fails. If rule 1
   passes and rule 2 couldn't be tested: "yes, long day not tested".
2. **Does the corrector beat the best sensor without it?** Yes only if the **worst** of the five sensors with the
   corrector loses fewer km than the **best** of the five without it. This is a little stricter than rule 3, which
   compares each sensor with itself. So a case can pass rule 3 and still answer no here.

## How it is reported

- The 12 old cases and the 5 Panasonic cases go in **separate tables** and are never added together.
- Every case is also run with the old fixed resistance, so before and after can be compared. For the 12 old cases that
  must first give the published numbers again.
- **No claim like "works above 0 C"** unless every case in that range passes, on every battery.
- The app's own numbers (LG at 25 C) are worked out again with the lookup, whichever way they move. The six rules in
  [TEST_PLAN.md](TEST_PLAN.md) are run again too, and any that fails is reported.
- C and Python must still agree within 1e-9 of a full cell, now with temperature.

**Extra checks, reported but not scored:** those of the wider test, plus a cell thermometer that reads 2 C too high or too low.
The Panasonic's Readme gives no accuracy for its lab tester. For the "how far off could the truth be" check I
assume the same 0.1% as the others, on its 25 A channel.

## If something goes wrong

The method, drives, settings and rules don't change because of a result. A real bug is fixed and written down
below, with its reason and what it changed.

---

# Notes added after the plan was saved (nothing above was changed)

- **26 Dec 2026, after the results were in.** No best resistance landed on an end of the list, and no method, drive,
  setting or rule was changed. One extra check was added to explain the failures: rule 3 without the highway drive. It
  isn't scored. The saved file now also spells out each verdict in words. Every number stayed the same.
- **26 Dec 2026, final review.** Two things the plan should have said. The Panasonic data also has "Trise" drives, in which the
  cell warms up on purpose, and they were not used. And the LG and Samsung data do have highway drives, see the last note in
  [WIDER_TEST_PLAN.md](WIDER_TEST_PLAN.md). No result changed.
