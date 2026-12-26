# RaceCharge

How much range does a solar car lose because its battery current sensor is slightly wrong, and which
sensor is worth buying?

## The answer

**On an LG HG2 battery at 25 C, a simple corrector makes the sensor barely matter.** Five sensors from $7 to
$376 end up within 0.4 km of each other, on a car with 220 km of battery range. Without the corrector the
same five are 29 km apart.

**On a new battery it did not hold up.** The corrector now looks up the battery's resistance from its temperature.
That took the two batteries I had already seen from 4 to 7 passes out of 12. Then I tried it on a third battery,
whose results nobody had seen, and it passed **0 of 5**. The sensors still came out about the same. But the corrector was often
worse than simply buying the best sensor, mostly because a steady highway drive fooled it. A solar car drives that way too,
and the LG result below was not tested on it. See [where it holds and where it fails](#where-it-holds-and-where-it-fails).

The LG cell at 25 C:

| Sensor | Price | Lost km, counter alone | Lost km, with corrector | Km gained (range) | Km per $ |
|---|---|---|---|---|---|
| No current sensor | $0 | | 15.0 | | |
| TI INA228 + 0.5 mOhm shunt | $7.24 | 9.4 | 4.8 | 3.3 (3.0 to 11.1) | 0.46 |
| Allegro ACS772LCB-050B | $9.64 | 25.6 | 5.0 | 3.2 (2.8 to 10.9) | 0.33 |
| LEM CASR 50-NP | $14.08 | 24.7 | 4.9 | 3.2 (2.9 to 11.0) | 0.23 |
| LEM LA 55-P | $26.08 | 36.7 | 5.0 | 3.1 (2.8 to 10.9) | 0.12 |
| Isabellenhuette IVT-S-100 | $376.04 | 8.0 | 4.7 | 3.5 (3.1 to 11.2) | 0.01 |

- **Best km per dollar:** the INA228. It was out of stock until May 2027, and on this 118 V battery it
  must go on the negative side, because its inputs only allow 85 V.
- **Best to buy on 25 Dec 2026:** the LEM CASR 50-NP. The cheaper ACS772 stops at 50 A, below the
  assumed 56 A peak.
- All five gain about the same, so the ranking is mostly a price list.

**Lost km** is the range behind the reserve you must keep, with each cause of error taken from the test drive
where it was worst.
**Km gained** is measured against having no current sensor (always assuming the same average current)
on the same drive. The number is the middle of seven test drives, with the lowest and highest beside it.
The highest is US06, which draws 2.7 A per cell on average. This car needs about 1.0 A at 80 km/h, so
don't count on it.

![Lost km for each sensor](results/step4_lost_km.png)

**How much of the "counter alone" loss is the converter chip?** Three of the sensors need a separate
chip that turns their output into a number. I assumed it reads 2.4 mV wrong. Lost km, counter alone:

| Sensor | As assumed | Perfect converter | Zeroed at rest each morning |
|---|---|---|---|
| TI INA228 + 0.5 mOhm shunt | 9.4 | 9.4 | 9.2 |
| Allegro ACS772LCB-050B | 25.6 | 21.7 | |
| LEM CASR 50-NP | 24.7 | 12.6 | 9.0 |
| LEM LA 55-P | 36.7 | 33.5 | 20.5 |
| Isabellenhuette IVT-S-100 | 8.0 | 8.0 | |

- **The 2.4 mV is assumed**, not from a datasheet: 2 steps of a common 12-bit, 5 V chip. It causes about
  half of the CASR's 24.7 km. The CASR's datasheet only supports the sensor's own error (0.070 A), and
  not the converter's (0.192 A).
- **Zeroing** means reading the sensor with no current flowing and subtracting that. It only works if the
  current really is zero at that moment.
- **Blank:** the ACS772 and IVT-S datasheets give no separate drift figure, so what is left after zeroing
  can't be worked out.
- The converter's own drift as it warms up isn't modelled, so the zeroed figures are a little hopeful.

**Does the order survive other choices?** I changed 13 assumptions one at a time, under two reserve
rules. The INA228 stayed first except once: with the corrector half as good and the "95 in 100" rule it
fell to third. The IVT-S was always last. Every version is in `results/step4_ranking.txt`. This checks the order of the
sensors, not the passes and fails below.

## Where it holds, and where it fails

**The change.** To guess the rested voltage, the corrector adds back `amps x resistance`. A cold battery has far more
resistance than a warm one, and hard driving warms it up. So the corrector now looks up the resistance for the
cell's temperature at that moment, in a small table made from the setup drives.

I tested it on three batteries. The rules were saved first, in [WIDER_TEST_PLAN.md](WIDER_TEST_PLAN.md) and
[TEMPERATURE_PLAN.md](TEMPERATURE_PLAN.md). A case passes only if all three hold:

1. **Same:** with the corrector, the sensors are less than 1% of the range apart (about 2 km).
2. **Same on a long day:** still true when a steady sensor error has 19 hours to build up.
3. **Worth using:** every one of the five sensors loses fewer km with the corrector than without it.

The numbers after "failed" are the rules it missed. The two questions have their own columns:

1. **Are all sensors about the same with the corrector?** Rules 1 and 2.
2. **Does the corrector beat the best sensor without it?** Yes only if the *worst* sensor with it loses fewer km than the
   *best* one without it. This is a little stricter than rule 3, so a case can pass and still say no here.

### The new battery: Panasonic 18650PF

**This is the fair test, and it passed 0 of 5.** Four cases failed and one couldn't be fully tested. The plan was saved
before any estimate was run on this battery.

| Battery | Km apart, with corrector | 1. Sensors about the same? | Most lost km, with corrector | Fewest lost km, counter alone | 2. Beats the best sensor? | Before the lookup | Now |
|---|---|---|---|---|---|---|---|
| Panasonic 18650PF, 25 C | 0.6 | yes | 8.9 | 8.1 | no | failed (3) | **failed (3)** |
| Panasonic 18650PF, 10 C | 0.6 | yes, long day not tested | 11.0 | 8.0 | no | failed (3) | **failed (3)** |
| Panasonic 18650PF, 0 C | 1.6 | yes, long day not tested | 6.8 | 7.9 | yes | failed (3) | **not fully tested** |
| Panasonic 18650PF, -10 C | 0.9 | yes, long day not tested | 9.9 | 7.9 | no | failed (3) | **failed (3)** |
| Panasonic 18650PF, -20 C | 1.6 | yes, long day not tested | 17.9 | 8.0 | no | failed (3) | **failed (3)** |

- **Question 1:** yes in 5 of 5, but only 25 C had a long-day test.
- **Question 2:** yes in 1 of 5, at 0 C.
- **Did the lookup help?** At 0 and -10 C it did. At 10 and -20 C it made things a little worse. At 25 C it changed nothing.
- **"Long day not tested":** this battery has a slow 19 hour test at 25 C only. Without one, a case can't pass.

### The two batteries I had already seen

**7 of 12 pass now, and 4 did before.** This is **not a fair test**, because I picked the lookup after seeing how it did on
these same drives.

| Battery | Km apart, with corrector | 1. Sensors about the same? | Most lost km, with corrector | Fewest lost km, counter alone | 2. Beats the best sensor? | Before the lookup | Now |
|---|---|---|---|---|---|---|---|
| LG HG2, 25 C | 0.4 | yes | 5.0 | 8.0 | yes | passed | **passed** |
| LG HG2, 40 C | 0.4 | yes | 3.7 | 7.9 | yes | passed | **passed** |
| LG HG2, 10 C | 0.5 | yes | 6.3 | 7.7 | yes | passed | **passed** |
| LG HG2, 0 C | 0.9 | yes | 7.8 | 7.7 | no | failed (3) | **passed** |
| LG HG2, -10 C | 1.7 | no | 8.9 | 7.7 | no | failed (2, 3) | **failed (2)** |
| LG HG2, -20 C | 2.0 | no | 7.3 | 7.7 | yes | failed (1, 2) | **failed (1, 2)** |
| Samsung 30T, 25 C | 0.2 | yes | 5.4 | 8.6 | yes | failed (3) | **passed** |
| Samsung 30T, 40 C | 0.7 | yes | 6.9 | 8.7 | yes | passed | **passed** |
| Samsung 30T, 10 C | 0.2 | yes | 10.7 | 8.5 | no | failed (3) | **failed (3)** |
| Samsung 30T, 0 C | 0.9 | yes | 9.2 | 9.1 | no | failed (3) | **passed** |
| Samsung 30T, -10 C | 2.1 | no | 8.4 | 9.3 | yes | failed (1, 2) | **failed (2)** |
| Samsung 30T, -20 C | 2.4 | no | 7.8 | 9.4 | yes | failed (1, 2) | **failed (1, 2)** |

- **Question 1:** yes in 8 of 12, the same as before the lookup.
- **Question 2:** yes in 8 of 12. It was 6 before.

### Why it still fails

- **A steady highway drive fools it (Panasonic, rule 3).** At 25, 10, -10 and -20 C the worst drive was the highway one.
  It almost never stops. The resistances were fitted on stop-and-go drives, and they don't suit a steady one: the
  corrector read too low near the end at 25 and 10 C, and too high at -10 and -20 C, by 3.8 to 7.8%. Without the
  highway drive all four would pass rule 3. I checked that after seeing the results, so they still count as failures.
- **That matters here, because a solar car also drives steadily.** The LG and Samsung passes don't cover it. The lab
  does have highway drives for the Samsung, and for the LG at every temperature but 25 C, where the file is empty. They
  were never downloaded or used here, and an earlier version of this page wrongly said they didn't exist.
- **Very hard driving still fools it on the Samsung at 10 C (rule 3).** On US06 it reads 4.9% wrong, and
  it would still fail without US06.
- **In deep cold the corrector has to be slow (LG and Samsung at -10 and -20 C, rules 1 and 2).** The voltage is a poor guide
  there, so the best setting takes 1 to 2 hours. A steady sensor error gets time to grow, and a better sensor helps again.

### What this means for a solar car

- **I can't say it works above some temperature.** The Panasonic fails at 25 and 10 C, and the Samsung at 10 C.
- **The car needs a thermometer on the battery,** touching a cell, and one more input to read it. If the reading is
  missing or impossible, the corrector is skipped and only the counter runs.
- **The thermometer must be good.** If it is 2 C off, the passes at 0 C on both batteries can turn into failures.
- **The lookup isn't enough by itself.** Voltage table and corrector speed were also set for each temperature, and so was the
  capacity of the LG and Samsung. The Panasonic keeps its 25 C capacity, and a range of 236 km, at every temperature,
  because its only slow test is at 25 C. A car that keeps its 25 C values for all of these passes 6 of 12, and 0 of 5 on the Panasonic. In the cold it is then up to 19% wrong.
- **A dear sensor still isn't needed.** The $7 INA228 is never more than 1.5 km behind the $376 IVT-S, if each uses
  whichever method suits it better. The other three need the corrector: alone, they lose 24 to 39 km.
  (Checked after the results.)

### How sure is this?

"Km apart" compares runs on the same drive, so it hardly depends on the lab's true charge. Rule 3 does. If the
lab tester were off by its full rated limit (1.2 to 6.4% of charge by the end of the longest drive), rule 3 could
change in every row except the Panasonic at -20 C. The Panasonic's Readme gives no tester accuracy, so I assumed the same 0.1% as
the others. The passes at 0 C are thin: a looser reserve rule also turns both into failures.
The Panasonic's failure at 25 C is close too: only the IVT-S does better alone, by 0.2 km.

**The two passes at 0 C also hang on one assumed number,** the 1.9% morning reset error in `car.csv`. It only makes the
counter alone look worse. A whole night's rest could bring it down to 1.4%, and then both turn into failures: 5 of 12
instead of 7. Question 2 would then be yes in 6 of 12 instead of 8, because LG at -20 C and Samsung at -10 C flip too. Both that 1.9% and the 1.2% capacity error were worked out with the help of the LG's test drives. No setting of the
corrector was.

LG at 40 C has only two usable test drives and Samsung at 40 C has four, so those passes are weaker. An almost empty cold cell
wasn't tested on any battery: at -20 C the drives stop at 36 to 38% charge on the LG, 14% on the Samsung and 42% on the Panasonic.
The Panasonic data also has drives where the cell warms up on purpose ("Trise"), the most direct test of a temperature lookup.
They weren't used. All numbers:
`results/temperature_test.csv`. The results from before the lookup are in `results/wider_test.csv`.

## How it works

1. **Charge counter:** add up amps x time. Simple and smooth, but a steady sensor error grows every hour.
2. **Voltage corrector:** look up the resistance for the cell's temperature, guess the rested voltage
   (`volts + amps x resistance`), look up the charge, and nudge the counter toward it. It stops the drift, but has an
   error of its own.
3. **Reserve:** add up every error that could happen at once. The driver must keep that much charge back.
4. **Lost km:** the energy in that reserve, divided by the energy the car uses per km.

The counter and corrector are three short functions in `core.py`. `core.c` is the same thing in C.

## Run it from nothing

You need Python (tested with 3.13), and `gcc` for the C tests, `setup_cell.py` and `wider_test.py`.

```
git clone https://github.com/Vishal13507/racecharge
cd racecharge
pip install -r requirements.txt
python get_data.py          # downloads the battery data (250 MB) and checks every file
python -m pytest            # all tests, 5 to 8 minutes
streamlit run app.py        # the app
```

The app has five sections: the 220 km road with its Smart correction switch, how small errors add up, the
five sensors, your own car, and the proof. "Smart correction" is the voltage corrector, and "held back" is lost
km. The road, cards and bars show whole km. The road's two numbers are rounded so that they add up to 220.

The app's own tests can also press its buttons in a real browser. They are skipped without one. To run them:
`pip install playwright` and then `playwright install chromium`.

To use your own car or sensor, edit `car.csv` or `sensors.csv`, or change the boxes in the app.

| File | What it does |
|---|---|
| `core.py`, `core.c` | charge counter, corrector and the table lookup |
| `setup_cell.py` | finds the cell's settings and its resistance table from the setup drives, saves `cell.json` |
| `check_errors.py` | errors on the test drives, against the rules in `TEST_PLAN.md` |
| `corrector_effect.py` | how much each kind of sensor error moves the corrected charge |
| `range_model.py`, `rank_sensors.py` | reserve, lost km and the ranking |
| `try_corrector_speeds.py` | what happens if each sensor gets its own corrector speed, saved in `results/corrector_speeds.txt` |
| `app.py`, `sections.py`, `web/` | the app: the page, the numbers for each section, and the drawings |
| `wider_test.py` | all three batteries at every temperature, before and after the lookup |
| `car.csv`, `sensors.csv` | every car and sensor number, with its source |

## How well the core works

This is the LG cell at 25 C. Settings were chosen on four drives (UDDS, LA92, Mixed1, Mixed2). The errors
below are from seven other drives (US06, Mixed3 to Mixed8). The pass rules were written first, and all six
passed.

| Added on purpose | Counter alone | With corrector |
|---|---|---|
| Nothing | 0.07% | 1.37% |
| Current reads 50 mA per cell low | 3.54% | 1.18% |
| Current reads 50 mA per cell high | 3.66% | 1.56% |
| Starts 10% too low | 7.75% | 1.37% |
| Starts 10% too high | 9.95% | 1.36% |

Average size of the error at the end of a drive, in % of a full cell. **The corrector makes a perfect
sensor worse.** C and Python give the same answer on all 504,272 test samples,
and on a cold drive from each battery.

**Missing readings:** with no amps or no time, both versions keep the last estimate. With no volts, or with a missing or
impossible temperature, they count the amps and skip the corrector.

## Limitations

- **The "true" charge isn't perfect.** The lab tester's rated limit could shift it by 3.0 to 6.4% over a
  drive, more than the corrector's own error. The tests show how added error spreads, not that the charge
  is right to 1%.
- **Three cells, one of each kind.** No aging study, and nothing hotter than 40 C, though the sensor box is assumed
  to be at 45 C. Every section except "Where it holds, and where it fails" is the LG cell at 25 C.
- **The drives are electric-car and electric-truck drives.** None is a solar car's. The app's LG
  result was never tested on a steady highway drive, and that is where the Panasonic failed. The Mixed
  test drives reuse the same road types as the setup drives.
- **A slow day is a little worse.** On a 19 hour discharge a steady sensor error hurt 5.5% per amp instead
  of 4.0, and the voltmeter 0.24% per mV instead of 0.16.
- **One corrector speed for all.** If each sensor gets its own best speed, the IVT-S improves to 3.7 lost
  km and the spread grows from 0.4 to 1.4 km. That is still under 1% of the range.
- **The no-sensor case could be tuned better,** which would shrink every km gained.
- **The reserve is an estimate.** It adds up each cause's worst moment. Pushing all the errors at once in a full simulation of
  all 17 cases gave between 0.1% of charge more and 0.8% less, and 1.4% less for the Panasonic at -20 C. So it is mostly
  cautious, and a hair too small in two cases (LG at 0 C, Samsung at 10 C).
- **The reserve counts errors both ways.** The biggest one (2.06%) is reading too low, which is the safe
  side. The biggest reading too high is 1.50%.
- **The thermometer isn't in the km.** Its error is only checked as an extra (2 C off), and the lab's sat on the cell's
  case, not inside.
- **Sensor range isn't simulated.** The app only flags a sensor that is smaller than the car's peak.
- **Assumed numbers:** cells in series and parallel, box temperature, peak current, converter error
  (2.4 mV), morning reset error (1.9%), 0.1 s between readings, and one full battery used between resets. Each reason is in `car.csv`.
- **Price is for the sensor only.** Boards, wiring, isolation and converter chips cost extra.
- **The LA 55-P** needs a resistor at its output. I assumed 50 ohm.
- **The app** was tested at desktop, tablet and phone sizes in Chromium 158, Firefox 136 and WebKitGTK 2.52. WebKit is Safari's
  engine, but Safari itself, a real phone and the newest Firefox weren't tried.
- **The C code** was tested with 64-bit numbers. Chips where `double` is 32 bits will drift slightly.

## Sources and licence

**Battery data:** Kollmeyer, P., Naguib, M., Skells, M. (2020), "LG 18650HG2 Li-ion Battery Data",
McMaster University, Mendeley Data, V2, https://doi.org/10.17632/b5mj79w5w9.2, licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Second battery:** Kollmeyer, P., Skells, M. (2023), "Samsung INR21700 30T 3Ah Li-ion Battery Data", McMaster
University, Mendeley Data, V2, https://doi.org/10.17632/9xyvy2njj3.2, licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**New battery:** Kollmeyer, P. (2018), "Panasonic 18650PF Li-ion Battery Data", tested at the University of
Wisconsin-Madison, Mendeley Data, V1, https://doi.org/10.17632/wykht8y7tg.1, licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The data is downloaded, not stored here.
`cell.json` and `results/` are worked out from it.

**Sensors:** datasheet, page, price link and date for each one are in `sensors.csv`. Prices are DigiKey's
for one piece on 25 December 2026.

**Car:** links are in `car.csv`. The main ones are the
[2025 World Solar Challenge regulations](https://worldsolarchallenge.org/files/3297_2025_bwsc_regulations_release_v20_published_28_october_2024.pdf)
(11 MJ battery limit) and [Doig and Beves on Sunswift IV](https://core.ac.uk/download/32425613.pdf)
(1050 Wh in an hour at 80 km/h).

## AI helped

An AI assistant (Claude) wrote most of this code, the tests and this README, from a plan by Sai Vishal
Bejjanki. A second AI session reviewed it and found 16 problems. In a last check, new AI sessions read the code
and used the app as a first-time visitor would. The worst thing they found was a false sentence on this page, about the unused
highway drives. Everything they found was fixed, or is listed above.
