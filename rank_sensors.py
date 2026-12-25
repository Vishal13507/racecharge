"""Step 4: print the sensor comparison and check whether the ranking survives other choices."""
import csv

from battery_data import HERE, load_cell
from range_model import (RULES, best_to_buy_today, compare, load_car, load_corrector_effect,
                         load_sensors, pack, ranking)

MODES = [("Corrector ON", True), ("Corrector OFF (counter alone)", False),
         ("Whichever is better for each sensor", "best")]


def show(title, rows):
    print(f"\n{title}")
    print(f"{'':30}{'price':>8}{'reserve':>9}{'lost':>8}{'gained':>8}{'km per':>9}   biggest causes")
    print(f"{'':30}{'$':>8}{'%':>9}{'km':>8}{'km':>8}{'dollar':>9}   (% of a full battery)")
    for r in rows:
        causes = sorted(r["parts"].items(), key=lambda kv: -kv[1])[:3]
        print(f"{r['name']:30}{r['price_usd']:8.2f}{r['reserve_percent']:9.2f}{r['lost_km']:8.1f}"
              f"{r['km_gained']:8.1f}{r['km_per_dollar']:9.3f}   "
              + ", ".join(f"{k} {v:.2f}" for k, v in causes)
              + ("" if r["corrector"] else "  [counter alone]")
              + ("" if r["in_stock"] else "  [out of stock]")
              + ("  [range below the car's peak]" if r["too_small"] else ""))
    print(f"Best km per dollar: {ranking(rows)[0]}. "
          f"Best that is in stock and big enough: {best_to_buy_today(rows)}.")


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
    yield "corrector half as good", car, {**effect, "own": 2 * effect["own"]}, {}
    yield "zeroed at rest", car, effect, dict(zeroed=True)
    yield "after a current spike", car, effect, dict(after_overload=True)


def main():
    car, cell, sensors, effect = load_car(), load_cell(), load_sensors(), load_corrector_effect()
    p = pack(car, cell)
    print(f"Battery {p['amp_hours']:.1f} Ah, {p['wh']:.0f} Wh, {p['km']:.0f} km on battery alone")
    out = []
    for rule, meaning in RULES.items():
        print(f"\n=== Reserve rule: {rule}. {meaning}")
        for title, mode in MODES:
            rows = compare(sensors, car, cell, effect, mode, rule)
            show(title, rows)
            out += [dict(rule=rule, mode=title, sensor=r["name"], price_usd=r["price_usd"],
                         reserve_percent=round(r["reserve_percent"], 3),
                         lost_km=round(r["lost_km"], 2), km_gained=round(r["km_gained"], 2),
                         km_per_dollar=round(r["km_per_dollar"], 4),
                         in_stock=r["in_stock"], too_small=r["too_small"]) for r in rows]
    with open(HERE / "results" / "step4_ranking.csv", "w", newline="") as f:
        w = csv.DictWriter(f, out[0].keys())
        w.writeheader()
        w.writerows(out)

    print("\n=== Does the km per dollar order survive? (best first, whichever method is better)")
    for name, c, e, options in what_ifs(car, cell, effect):
        for rule in RULES:
            rows = compare(sensors, c, cell, e, "best", rule, **options)
            on = compare(sensors, c, cell, e, True, rule, **options)[1:]
            km = [r["lost_km"] for r in on]
            print(f"{name:28}{rule:11}" + " > ".join(n.split()[1] for n in ranking(rows))
                  + f"   | corrector on, spread {max(km) - min(km):.1f} km")


if __name__ == "__main__":
    main()
