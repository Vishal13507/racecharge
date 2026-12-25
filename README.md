# RaceCharge

How much range does a solar car lose because its battery current sensor is slightly wrong, and which
sensor is worth buying?

## The answer

**If you add a simple voltage corrector, the sensor barely matters.** Five sensors from $7 to $376
end up within 0.4 km of each other, on a car with 220 km of battery range. Without the corrector the
sensor matters a lot: the same five are 29 km apart.

| Sensor | Price | Lost km, counter alone | Lost km, with corrector | Km gained (range) | Km per $ |
|---|---|---|---|---|---|
| No current sensor | $0 | | 15.1 | | |
| TI INA228 + 0.5 mOhm shunt | $7.24 | 9.4 | 4.8 | 3.3 (3.0 to 11.5) | 0.46 |
| Allegro ACS772LCB-050B | $9.64 | 25.6 | 5.0 | 3.2 (2.8 to 11.4) | 0.33 |
| LEM CASR 50-NP | $14.08 | 24.7 | 4.9 | 3.2 (2.9 to 11.4) | 0.23 |
| LEM LA 55-P | $26.08 | 36.7 | 5.1 | 3.1 (2.7 to 11.3) | 0.12 |
| Isabellenhuette IVT-S-100 | $376.04 | 8.0 | 4.7 | 3.5 (3.1 to 11.6) | 0.01 |

- **Best km per dollar:** the INA228. It was out of stock until May 2027, and on this 118 V battery it
  must go on the negative side, because its inputs only allow 85 V.
- **Best to buy on 25 Dec 2026:** the LEM CASR 50-NP. The cheaper ACS772 stops at 50 A, below the
  assumed 56 A peak.
- All five gain about the same, so the ranking is mostly a price list.

**Lost km** is the range behind the reserve you must keep, sized for the hardest test drive.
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
fell to third. The IVT-S was always last. Every version is in `results/step4_ranking.txt`.

## How it works

1. **Charge counter:** add up amps x time. Simple and smooth, but a steady sensor error grows every hour.
2. **Voltage corrector:** guess the rested voltage (`volts + amps x resistance`), look up the charge, and
   nudge the counter toward it. It stops the drift, but has an error of its own.
3. **Reserve:** add up every error that could happen at once. The driver must keep that much charge back.
4. **Lost km:** the energy in that reserve, divided by the energy the car uses per km.

The counter and corrector are three short functions in `core.py`. `core.c` is the same thing in C.

## Run it from nothing

You need Python (tested with 3.13), and `gcc` for the C tests.

```
git clone https://github.com/Vishal13507/racecharge
cd racecharge
pip install -r requirements.txt
python get_data.py          # downloads the battery data and checks every file
python -m pytest            # all tests, about 1 minute
streamlit run app.py        # the app
```

To use your own car or sensor, edit `car.csv` or `sensors.csv`, or change the boxes in the app.

| File | What it does |
|---|---|
| `core.py`, `core.c` | charge counter and corrector |
| `setup_cell.py` | finds the cell's settings from the setup drives, saves `cell.json` |
| `check_errors.py` | errors on the test drives, against the rules in `TEST_PLAN.md` |
| `corrector_effect.py` | how much each kind of sensor error moves the corrected charge |
| `range_model.py`, `rank_sensors.py` | reserve, lost km and the ranking |
| `try_corrector_speeds.py` | what happens if each sensor gets its own corrector speed |
| `car.csv`, `sensors.csv` | every car and sensor number, with its source |

## How well the core works

Settings were chosen on four drives (UDDS, LA92, Mixed1, Mixed2). The errors below are from seven other
drives (US06, Mixed3 to Mixed8). The pass rules were written first, and all six passed.

| Added on purpose | Counter alone | With corrector |
|---|---|---|
| Nothing | 0.07% | 1.34% |
| Current reads 50 mA per cell low | 3.54% | 1.15% |
| Current reads 50 mA per cell high | 3.66% | 1.53% |
| Starts 10% too low | 7.75% | 1.34% |
| Starts 10% too high | 9.95% | 1.33% |

Average size of the error at the end of a drive, in % of a full cell. **The corrector makes a perfect
sensor worse.** C and Python give the same answer on all 504,272 test samples.

**Missing readings:** with no amps, both versions keep the last estimate. With no volts, they count the
amps and skip the corrector.

## Limitations

- **The "true" charge isn't perfect.** The lab tester's rated limit could shift it by 3.0 to 6.4% over a
  drive, more than the corrector's own error. The tests show how added error spreads, not that the charge
  is right to 1%.
- **One cell, 25 C.** No aging study and no hot data, though the battery box is assumed to be at 45 C.
- **The drives are electric-car drives.** Every one is harder than a steady solar car, and the Mixed
  test drives reuse the same road types as the setup drives.
- **A slow day is a little worse.** On a 19 hour discharge a steady sensor error hurt 5.4% per amp instead
  of 4.0, and the voltmeter 0.24% per mV instead of 0.16.
- **One corrector speed for all.** If each sensor gets its own best speed, the IVT-S improves to 3.6 lost
  km and the spread grows from 0.4 to 1.4 km. That is still under 1% of the range.
- **The no-sensor case could be tuned better,** which would shrink every km gained.
- **The reserve counts errors both ways.** The biggest one (2.07%) is reading too low, which is the safe
  side. The biggest reading too high is 1.50%.
- **Sensor range isn't simulated.** The app only flags a sensor that is smaller than the car's peak.
- **Assumed numbers:** cells in series and parallel, box temperature, peak current, converter error
  (2.4 mV), morning reset error (1.9%), and one full battery used between resets. Each reason is in `car.csv`.
- **Price is for the sensor only.** Boards, wiring, isolation and converter chips cost extra.
- **The LA 55-P** needs a resistor at its output. I assumed 50 ohm.
- **The app** was checked with Streamlit's test tool, not by eye in a real browser.
- **The C code** was tested with 64-bit numbers. Chips where `double` is 32 bits will drift slightly.

## Sources and licence

**Battery data:** Kollmeyer, P., Naguib, M., Skells, M. (2020), "LG 18650HG2 Li-ion Battery Data",
McMaster University, Mendeley Data, V2, https://doi.org/10.17632/b5mj79w5w9.2, licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data is downloaded, not stored here.
`cell.json` and `results/` are worked out from it.

**Sensors:** datasheet, page, price link and date for each one are in `sensors.csv`. Prices are DigiKey's
for one piece on 25 December 2026.

**Car:** links are in `car.csv`. The main ones are the
[2025 World Solar Challenge regulations](https://worldsolarchallenge.org/files/3297_2025_bwsc_regulations_release_v20_published_28_october_2024.pdf)
(11 MJ battery limit) and [Doig and Beves on Sunswift IV](https://core.ac.uk/download/32425613.pdf)
(1050 Wh in an hour at 80 km/h).

## AI helped

An AI assistant (Claude) wrote most of this code, the tests and this README, from a plan by Sai Vishal
Bejjanki. A second AI session reviewed it and found 16 problems. They were fixed, or are listed above.
