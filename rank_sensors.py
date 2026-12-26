"""Step 4: compare the sensors and check whether the ranking survives other choices.

Prints everything and saves it in results/step4_ranking.txt and step4_ranking.csv.
"""
import contextlib
import csv
import io

from battery_data import HERE, load_cell
from range_model import (RULES, best_to_buy_today, compare, load_car, load_corrector_effect,
                         load_sensors, pack, ranking)

MODES = [("Corrector ON", True), ("Corrector OFF (counter alone)", False),
         ("Whichever is better for each sensor", "best")]


def show(title, rows):
    print(f"\n{title}")
    print(f"{'':30}{'price':>8}{'reserve':>9}{'lost':>7}{'gained':>8}{'(range)':>14}{'km per':>8}"
          "   biggest causes")
    print(f"{'':30}{'$':>8}{'%':>9}{'km':>7}{'km':>8}{'km':>14}{'dollar':>8}"
          "   (% of a full battery)")
    for r in rows:
        causes = sorted(r["parts"].items(), key=lambda kv: -kv[1])[:3]
        span = f"({r['gained_low']:.1f} to {r['gained_high']:.1f})"
        value = f"{r['km_per_dollar']:.3f}" if r["km_per_dollar"] else "-"
        print(f"{r['name']:30}{r['price_usd']:8.2f}{r['reserve_percent']:9.2f}{r['lost_km']:7.1f}"
              f"{r['km_gained']:8.1f}{span:>14}{value:>8}   "
              + ", ".join(f"{k} {v:.2f}" for k, v in causes)
              + ("" if r["corrector"] else "  [counter alone]")
              + ("" if r["in_stock"] else "  [out of stock]")
              + ("  [range below the car's peak]" if r["too_small"] else "")
              + ("  [negative side of the pack only]" if r["low_side_only"] else ""))
    print(f"Best km per dollar: {ranking(rows)[0]}. "
          f"Best that is in stock and big enough: {best_to_buy_today(rows)}.")


def converter_table(sensors, car, cell, effect):
    """Lost km with the counter alone: as assumed, with a perfect converter, and zeroed at rest.

    Zeroed is None where the datasheet gives no drift figure: what is left can't be worked out.
    """
    def lost(car_used, **options):
        return [r["lost_km"] for r in compare(sensors, car_used, cell, effect, False, **options)[1:]]
    perfect = {**car, "converter_error_mv": 0}
    return [(s["name"], a, b, c if s["offset_drift_a_per_c"] is not None else None)
            for s, a, b, c in zip(sensors, lost(car), lost(perfect), lost(car, zeroed=True))]


def what_ifs(car, cell, effect):
    """(name, car, effect, options) for each changed assumption."""
    def changed(**kw):
        return {**car, **kw}
    yield "as in car.csv", car, effect, {}
    yield "5 cells in parallel", changed(cells_in_parallel=5), effect, {}
    yield "20 cells in parallel", changed(cells_in_parallel=20), effect, {}
    yield "3 hours between resets", changed(hours_between_resets=3), effect, {}
    yield "36 hours (4 days, no reset)", changed(hours_between_resets=36), effect, {}
    yield "half the battery used", changed(battery_used_between_resets=0.5), effect, {}
    yield "battery box at 25 C", changed(degrees_above_25c=0), effect, {}
    yield "20 Wh per km", changed(wh_per_km=20), effect, {}
    yield "voltmeter 10 mV off", changed(voltmeter_error_mv=10), effect, {}
    yield "battery capacity known", changed(capacity_error_percent=0), effect, {}
    half = {name: {**e, "own": 2 * e["own"]} for name, e in effect.items()}
    yield "corrector half as good", car, half, {}
    yield "perfect converters", changed(converter_error_mv=0), effect, {}
    yield "zeroed at rest", car, effect, dict(zeroed=True)
    yield "after a current spike", car, effect, dict(after_overload=True)


def main():
    car, cell, sensors, effect = load_car(), load_cell(), load_sensors(), load_corrector_effect()
    p = pack(car, cell)
    print(f"Battery {p['amp_hours']:.1f} Ah, {p['wh']:.0f} Wh, {p['km']:.0f} km on battery alone")
    print("Lost km: the reserve, with each cause taken from its worst test drive. Gained km: the middle of the 7 test "
          "drives, against no sensor on the same drive.\nThe top of each range is US06, which draws "
          "2.7 A per cell on average. This car needs about 1.0 A at 80 km/h.")
    out = []
    for rule, meaning in RULES.items():
        print(f"\n=== Reserve rule: {rule}. {meaning}")
        for title, mode in MODES:
            rows = compare(sensors, car, cell, effect, mode, rule)
            show(title, rows)
            out += [dict(rule=rule, mode=title, sensor=r["name"], price_usd=r["price_usd"],
                         reserve_percent=round(r["reserve_percent"], 3),
                         lost_km=round(r["lost_km"], 2), km_gained=round(r["km_gained"], 2),
                         gained_low=round(r["gained_low"], 2), gained_high=round(r["gained_high"], 2),
                         km_per_dollar=round(r["km_per_dollar"] or 0, 4),
                         in_stock=r["in_stock"], too_small=r["too_small"],
                         low_side_only=r["low_side_only"]) for r in rows]
    with open(HERE / "results" / "step4_ranking.csv", "w", newline="") as f:
        w = csv.DictWriter(f, out[0].keys())
        w.writeheader()
        w.writerows(out)

    print("\n=== Counter alone: how much is the assumed converter error? Lost km, every part")
    print(f"{'':30}{'as assumed':>12}{'perfect converter':>19}{'zeroed at rest':>16}")
    for name, now, perfect, zeroed in converter_table(sensors, car, cell, effect):
        print(f"{name:30}{now:12.1f}{perfect:19.1f}"
              + (f"{zeroed:16.1f}" if zeroed is not None else f"{'-':>16}"))

    print("\n=== Does the km per dollar order survive? (best first, whichever method is better)")
    for name, c, e, options in what_ifs(car, cell, effect):
        for rule in RULES:
            rows = compare(sensors, c, cell, e, "best", rule, **options)
            on = compare(sensors, c, cell, e, True, rule, **options)[1:]
            km = [r["lost_km"] for r in on]
            print(f"{name:28}{rule:11}" + " > ".join(n.split()[1] for n in ranking(rows))
                  + f"   | corrector on, spread {max(km) - min(km):.1f} km")


if __name__ == "__main__":
    page = io.StringIO()
    with contextlib.redirect_stdout(page):
        main()
    print(page.getvalue(), end="")
    (HERE / "results" / "step4_ranking.txt").write_text(page.getvalue())
