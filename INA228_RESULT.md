# INA228 against IVT-S, counting only

**Is the $7 INA228 always close to the $376 IVT-S? No.**

- **With the numbers in `sensors.csv`, yes:** 17 of 17 batteries, highway drives included. It is at most 1.5 km behind over a day.
- **With the worst soldering and ageing in the shunt's datasheet, no:** it is 3.8 to 4.8 km behind, and close in **0 of 17**.

"Close" is less than 1% of the range behind (about 2 km). It was set in [INA228_PLAN.md](INA228_PLAN.md) before any result. Nothing here
uses the corrector, and `core.py` and the app are unchanged. Run it with `python ina228_check.py`.

## All 17 cases

Lost km, worst case. The sensor is at 45 C, whatever the battery's temperature.

| Battery and its temperature | Range | Day: INA228 | Day: IVT-S | Day: gap | Highway drive: INA228 | IVT-S | Gap | Close? | Gap if soldered and aged, close? |
|---|---|---|---|---|---|---|---|---|---|
| LG HG2, 25 C | 220 | 9.4 | 8.0 | **1.3** | no data | no data | no data | yes | 4.3, no |
| LG HG2, 40 C | 214 | 9.2 | 7.9 | **1.3** | 2.6 | 0.9 | 1.7 | yes | 4.2, no |
| LG HG2, 10 C | 211 | 8.9 | 7.7 | **1.2** | 2.5 | 0.9 | 1.7 | yes | 4.1, no |
| LG HG2, 0 C | 207 | 8.9 | 7.7 | **1.2** | 2.4 | 0.8 | 1.6 | yes | 4.1, no |
| LG HG2, -10 C | 203 | 8.9 | 7.7 | **1.2** | 2.2 | 0.8 | 1.5 | yes | 4.0, no |
| LG HG2, -20 C | 196 | 8.8 | 7.7 | **1.2** | 1.6 | 0.6 | 1.1 | yes | 3.8, no |
| Samsung 30T, 25 C | 241 | 10.1 | 8.6 | **1.5** | 2.9 | 0.9 | 1.9 | yes | 4.8, no |
| Samsung 30T, 40 C | 242 | 10.2 | 8.7 | **1.5** | 3.0 | 1.0 | 2.0 | yes | 4.8, no |
| Samsung 30T, 10 C | 237 | 10.0 | 8.5 | **1.4** | 2.7 | 0.9 | 1.8 | yes | 4.6, no |
| Samsung 30T, 0 C | 233 | 10.5 | 9.1 | **1.5** | 2.6 | 0.9 | 1.8 | yes | 4.7, no |
| Samsung 30T, -10 C | 222 | 10.7 | 9.3 | **1.4** | 2.5 | 0.8 | 1.7 | yes | 4.6, no |
| Samsung 30T, -20 C | 216 | 10.8 | 9.4 | **1.4** | 2.4 | 0.8 | 1.6 | yes | 4.5, no |
| Panasonic 18650PF, 25 C | 236 | 9.5 | 8.1 | **1.4** | 2.8 | 1.0 | 1.8 | yes | 4.6, no |
| Panasonic 18650PF, 10 C | 236 | 9.4 | 8.0 | **1.4** | 2.6 | 0.9 | 1.7 | yes | 4.5, no |
| Panasonic 18650PF, 0 C | 236 | 9.4 | 7.9 | **1.4** | 2.4 | 0.8 | 1.6 | yes | 4.5, no |
| Panasonic 18650PF, -10 C | 236 | 9.3 | 7.9 | **1.4** | 2.1 | 0.7 | 1.4 | yes | 4.5, no |
| Panasonic 18650PF, -20 C | 236 | 9.4 | 8.0 | **1.4** | 1.8 | 0.6 | 1.2 | yes | 4.5, no |

- **Day** is arithmetic: 9 hours, one full battery used, all errors. The battery changes little in it, so these are not 17 separate proofs.
- **Highway drive** is `core.py` on the lab's real amps, with only the sensor's error. The drives last 0.6 to 2.1 hours, so don't read them as a
  full day. They add nothing for the reset, capacity or voltmeter.
- **All 177 usable drives** were run, not only the highway ones. The largest gap was 2.0 km (0.82% of the range), on Samsung at 40 C, US06.
- **LG at 25 C has no highway drive.** The lab's file is empty.

## What changing the assumptions does

Largest gap over the 17 cases, one change at a time. The INA228 is as listed, and each cell is km.

| Changed | Values and largest gap | Still close? |
|---|---|---|
| Morning reset error | 0%: 1.4, 1.4%: 1.5, **1.9%: 1.5**, 5%: 1.6 | yes |
| Hours between resets | 1 h: 1.8, **9 h: 1.5**, 18 h: 1.2, 36 h: 0.5, 54 h: the INA228 is better by at least 0.2 | yes |
| Sensor's temperature | 25 C: 1.0, **45 C: 1.5**, 65 C: 2.0, -20 C: 2.1, 85 C: 2.5 | **no at 85 C, in 17 of 17** |
| Battery used | half: 0.6, **all: 1.5** | yes |

- **The reset error hardly moves the gap,** because both sensors have it. It bends the gap a little: the deeper the reserve, the more energy each % holds.
- **More hours help the INA228.** Its steady error is smaller (2.4 mA at 45 C against 8 mA).
- **All changes together:** 370 of 6,120 combinations are not close. None is at 25 or 45 C. They are at 65 C (7), -20 C (62) and 85 C (301).
- **With the looser "95 in 100" rule** the listed INA228 is close at every point.
- **Solar charging:** hours alone don't cover it. But a steady gain error cancels when the battery is recharged. On a real discharge and
  recharge it was 1.27% when empty and 0.00% after. So only the net charge counts. If none of it cancelled, two batteries through the counter
  would make the gap up to 3.5 km and three up to 5.4 km. A sensor that is hotter while charging than while driving lands in between.

## Where it fails

1. **After soldering.** The INA228 has room for only 0.40 to 0.49% more gain error. Its shunt may move up to 0.50% from soldering alone.
2. **With age.** The shunt may move up to 1.00% more in 2000 hours at full load and 130 C. A solar car is far gentler, so this is a worst case.
3. **When the sensor is very hot or very cold.** Over a 9 hour day the first battery stops being close at about 77 C, or -27 C.
4. **If the chip's own charge counter is used.** Its clock may be 1% off. All 17 fail, by up to 7.0 km with the two above. Use the microcontroller's
   clock instead.

**The fix for 1:** measure the finished board once against a good meter and correct the number. That takes out the 1% tolerance and the soldering, but not
the ageing.

## Is the shunt's own error included?

**Mostly.** Its two largest parts are in, and `sensors.csv` is right about them.

| Cause | INA228 + shunt | In our numbers? |
|---|---|---|
| Shunt tolerance | 1% | yes |
| Shunt drift with heat | 100 ppm per C | yes |
| Chip gain, its drift, and offset | 0.05%, 20 ppm per C, 1 uV | yes |
| Soldering | up to 0.50% | **no** |
| Load life | up to 1.00% | **no** |
| Chip on the negative side (0 V, not 24 V) | about 0.08%, typical, read off a graph | **no** |
| Chip's own clock | up to 1% | **no**, avoidable |
| Shunt heating itself | 0.01% at 10 A, 0.26% at a steady 56 A (worked out from its power curve) | no, small at cruise |
| Sense wires | 5 millionths of an ohm in the wrong place is 1% | no, depends on the board |
| Voltage from heat at the joints | "low", no number. Each 1 uV is 2 mA | can't know |
| Chip ageing | no number | can't know |

**The IVT-S** is 0.4% from -40 to 105 C, plus 8 mA. Its shunt is inside that. Its maker doesn't say that the 0.4% covers ageing, so it gets none here. That
favours it.

## Practical limits (checked 26 December 2026)

**Stock**
- **INA228AIDGSR:** 0 at [DigiKey](https://www.digikey.com/en/products/detail/texas-instruments/INA228AIDGSR/13691042), $5.46. 142 are due 20 May 2027 and 2,358 on
  15 June. [TI's own shop](https://www.ti.com/product/INA228/part-details/INA228AIDGSR) and
  [Arrow](https://www.arrow.com/en/products/ina228aidgsr/texas-instruments.html) are out too. Mouser's page couldn't be opened.
- **Shunt CSS2H-2512R-L500F:** 1,272 at [DigiKey](https://www.digikey.com/en/products/detail/bourns-inc/CSS2H-2512R-L500F/6023753), $1.78.
- **IVT-S-100-U3-I-CAN2-12/24:** 318 at [DigiKey](https://www.digikey.com/en/products/detail/isabellenhuette-usa/IVT-S-100-U3-I-CAN2-12-24/16836692), $376.04. Its connector
  set is $49.77 extra.
- **A ready board with the INA228** is in stock at [Adafruit](https://www.adafruit.com/product/5832) for $14.95, but its shunt is for 10 A, so it doesn't fit this car as sold.

**85 V limit.** This pack is 118 V when full. On the positive side the chip would be past its absolute maximum and could be destroyed.

**Negative side.** The shunt goes in the one wire between the battery's negative end and everything else, and the chip's ground joins the battery's negative.
- **It misses** any current that doesn't come back through that wire: something wired straight to the battery's negative, or a leak through the frame.
- **It can't read the pack's voltage.** That input also stops at 85 V. It needs a divider, or the battery monitor's reading.
- **If the wire breaks on the car's side of the shunt, fine. If the shunt itself breaks under load,** the car's side can rise toward 118 V, and the chip only takes 40 V across its inputs.
- **It has no isolation.** Its data wires sit at the battery's voltage level. It needs an isolator chip (an ISO1640 is about $6) and an isolated supply.
- **It stops at 82 A** on the range we use. A wider range exists, but the shunt's 6 W limit is about 109 A. The car's
  assumed peak is 56 A. The IVT-S is rated for 100 A.

**What $7 leaves out:** circuit board, microcontroller, isolator, isolated supply, connectors, and calibration. The IVT-S has isolation (1,000 V), heat correction, a charge
counter, three voltage inputs and a CAN connection built in.

**Datasheets read:** [INA228 rev. A](https://www.ti.com/lit/gpn/ina228) (section 6, Figure 6-9, section 10.1),
[CSS2H-2512](https://www.bourns.com/docs/product-datasheets/css2h-2512.pdf) (pages 1 and 3),
[IVT-S, February 2026](https://www.isabellenhuette.com/hubfs/Files/Data-sheets/IVT-S.pdf) and its
[2018 manual](https://www.evwest.com/support/IVT-S%20Manual.pdf) (sections 3.6, 4.2 and 5).

## What this can't show

- **The gap is a worst case from datasheets.** No real INA228 or IVT-S was measured.
- **The lab amps are a truck's.** Scaled to 10 cells side by side, 150 of the 177 drives go over 82 A and 144 over 100 A. Both sensors would need a larger range there. I let
  them read past it, so those rows show only gain and offset.
- **`README.md` and a comment in `battery_data.py` still say that the LG and Samsung highway drives were never downloaded.** They have been now, for this check only. The corrector has not been run on them.
