"""The numbers behind each section of the app, and the call that draws it.

Python works out every number with range_model.py. The files in web/ only draw them.
"""
import csv

import streamlit as st

from battery_data import HERE
from range_model import (best_to_buy_today, compare, pack, parts_counter_alone,
                         parts_with_corrector, ranking, sensor_limits, worst_drive)

SENSOR = "LEM CASR 50-NP"  # best km per dollar among sensors in stock that fit the car

# What each kind of sensor in sensors.csv is, in one short line.
KINDS = {
    "Hall chip": "A chip that feels the magnetic field around the wire.",
    "Fluxgate module": "A ring that balances the wire's magnetic field very precisely.",
    "Closed-loop Hall module": "A ring that cancels the wire's magnetic field and measures the effort.",
    "Shunt + chip": "A tiny resistor in the wire. The chip reads the small voltage across it.",
    "Shunt module, CAN": "A tiny resistor in a finished box that reports over the car's data cable.",
}


def draw(name, numbers):
    """Show web/<name>.html with its style and code, and hand it the numbers."""
    def read(filename):
        return (HERE / "web" / filename).read_text(encoding="utf-8")

    part = st.components.v2.component(name, html=read(name + ".html"),
                                      css=read("base.css") + read(name + ".css"),
                                      js=read("base.js") + read(name + ".js"))
    part(data=numbers, key=name)


def held_back(sensor, car, cell, effect, corrector, **options):
    """Km this sensor makes the driver keep back."""
    return compare([sensor], car, cell, effect, corrector, **options)[-1]["lost_km"]  # row 0: no sensor


# ---------- 1. The road ----------

def road_numbers(sensors, car, cell, effect, name=SENSOR):
    sensor = next(s for s in sensors if s["name"] == name)
    perfect = {**car, "converter_error_mv": 0.0}
    return dict(sensor=name, price=sensor["price_usd"], total_km=pack(car, cell)["km"],
                held_off=held_back(sensor, car, cell, effect, False),  # charge counter alone
                held_on=held_back(sensor, car, cell, effect, True),    # plus the voltage corrector
                converter_mv=car["converter_error_mv"],
                held_off_perfect_chip=held_back(sensor, perfect, cell, effect, False),
                held_on_perfect_chip=held_back(sensor, perfect, cell, effect, True))


# ---------- 2. Small errors add up ----------

def drift_numbers(sensors, car, cell, effect, name=SENSOR):
    """How wrong a steady sensor error makes the gauge, in % of a full battery."""
    sensor = next(s for s in sensors if s["name"] == name)
    offset = sensor_limits(sensor, car)[0]
    counted = parts_counter_alone(sensor, car, cell)["offset"]      # after the whole day
    checked = parts_with_corrector(sensor, car, worst_drive(effect))
    return dict(sensor=name, hours=round(car["hours_between_resets"]), offset_a=offset,
                chip_a=car["converter_error_mv"] / sensor["mv_per_amp"],
                percent_per_hour=counted / car["hours_between_resets"], counted_percent=counted,
                # The voltage check stops the growth, but has an error of its own ("method").
                checked_percent=checked["offset"] + checked["method"],
                check_own_percent=checked["method"])


# ---------- 3. The sensor cards ----------

def card_numbers(sensors, car, cell, effect):
    """One card per sensor, cheapest first."""
    off = {r["name"]: r for r in compare(sensors, car, cell, effect, False)}
    on = {r["name"]: r for r in compare(sensors, car, cell, effect, True)}
    rows = list(on.values())
    today, first = best_to_buy_today(rows), ranking(rows)[0]
    cards = []
    for s in sorted(sensors, key=lambda s: s["price_usd"]):
        row = on[s["name"]]
        notes = []
        if not row["in_stock"]:
            notes.append(f"Out of stock: {s['stock_note']}.")
        if row["too_small"]:
            notes.append(f"Too small: it stops at {s['range_a']:.0f} A, and this car can pull "
                         f"{car['peak_pack_amps']:.0f} A.")
        if row["low_side_only"]:
            notes.append(f"Must sit on the battery's negative side: its limit is {s['max_volts']:.0f} V.")
        if s["mv_per_amp"]:
            notes.append(f"Needs a converter chip. We assumed that chip reads "
                         f"{car['converter_error_mv']:g} mV wrong.")
        badge = ("Our pick" if s["name"] == today else "Best value, sold out"
                 if s["name"] == first and not row["in_stock"] else "")
        cards.append(dict(name=s["name"], kind=s["kind"], what=KINDS.get(s["kind"], ""),
                          price=s["price_usd"], badge=badge, notes=notes,
                          held_off=off[s["name"]]["lost_km"], held_on=row["lost_km"],
                          gained=[row["gained_low"], row["km_gained"], row["gained_high"]],
                          date=s["price_date"], prices=s["price_link"].split(),
                          datasheets=s["datasheet"].split()))
    return dict(cards=cards)


# ---------- 4. Your car ----------

def your_car_numbers(sensor, rows, car, cell, effect, **options):
    """rows come from compare() with the corrector on, for the same car and options."""
    lost = [r["lost_km"] for r in rows[1:]]  # row 0 is having no sensor
    return dict(sensor=sensor["name"], total_km=pack(car, cell)["km"],
                held_off=held_back(sensor, car, cell, effect, False, **options),
                held_on=held_back(sensor, car, cell, effect, True, **options),
                apart_km=max(lost) - min(lost), best=best_to_buy_today(rows))


# ---------- 5. Proof ----------

def proof_numbers():
    """Pass or fail for each battery and temperature, as saved by wider_test.py."""
    with open(HERE / "results" / "wider_test.csv", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["settings"] == "own"]
    celsius = sorted({int(r["celsius"]) for r in rows}, reverse=True)
    held = {(r["battery"], int(r["celsius"])): r["holds"] == "True" for r in rows}
    notes = {"LG HG2": "the battery in this app", "Samsung 30T": "a second battery"}
    return dict(celsius=celsius, passed=sum(held.values()), tests=len(held),
                table=[{"Battery": r["battery"], "°C": int(r["celsius"]), "Km apart": float(r["spread_km"]),
                        "Held back, on": f"{float(r['lost_low']):.1f} to {float(r['lost_high']):.1f} km",
                        "Held back, off": f"{float(r['lost_alone_low']):.1f} to "
                                          f"{float(r['lost_alone_high']):.1f} km",
                        "Result": "passed" if r["holds"] == "True" else "failed"} for r in rows],
                batteries=[dict(name=b, note=note, holds=[held[b, c] for c in celsius])
                           for b, note in notes.items()])
