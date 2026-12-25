"""RaceCharge app. Start it with:  streamlit run app.py"""
import csv

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from battery_data import HERE, TEST, load_cell, load_cycle
from core import run_cycle
from range_model import (NO_SENSOR, RULES, best_to_buy_today, compare, load_corrector_effect,
                         load_sensors, pack, sensor_limits)

BLUE, ORANGE = "#257de0", "#f47230"  # counter alone, with corrector
METHODS = ["Counter alone", "With corrector"]
COLORS = alt.Scale(domain=METHODS, range=[BLUE, ORANGE])


@st.cache_data
def read_drive(name, capacity_ah):
    return load_cycle(name, capacity_ah)


def car_sidebar():
    """One box per number in car.csv, marked sourced or assumed. Returns the values in use."""
    st.sidebar.header("Your car")
    car = {}
    with open(HERE / "car.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            label = f"{row['name'].replace('_', ' ').capitalize()} ({row['unit']}) · {row['status']}"
            whole = row["unit"] == "cells"
            smallest = 1 if whole else (0.1 if row["name"] in ("wh_per_km", "hours_between_resets",
                                                               "seconds_per_reading") else 0.0)
            largest = 1.0 if row["name"] == "battery_used_between_resets" else None
            value = int(row["value"]) if whole else float(row["value"])
            car[row["name"]] = st.sidebar.number_input(
                label, min_value=smallest, max_value=largest, value=value,
                step=1 if whole else None, help=f"{row['reason']} {row['source']}")
    return car


def show_ranking(sensors, car, cell, effect):
    left, right = st.columns(2)
    corrector = left.toggle("Voltage corrector on", value=True)
    rule = right.selectbox("Reserve covers", list(RULES), help=" ".join(RULES.values()))
    zeroed = left.toggle("Zero the sensor at rest each morning", value=False,
                         help="Only helps sensors whose datasheet gives a drift figure.")
    spike = right.toggle("After a big current spike", value=False,
                         help="Adds the magnetic offset that Hall and fluxgate sensors can keep.")
    options = dict(zeroed=zeroed, after_overload=spike)

    chosen = compare(sensors, car, cell, effect, corrector, rule, **options)
    lost = [r["lost_km"] for r in chosen[1:]]
    spread = max(lost) - min(lost)
    full = pack(car, cell)["km"]
    best = max(chosen[1:], key=lambda r: r["km_per_dollar"])

    a, b, c = st.columns(3)
    a.metric("Range on one full battery", f"{full:.0f} km")
    b.metric("Best to worst sensor", f"{spread:.1f} km apart")
    c.metric("Reserve with the best value", f"{best['reserve_percent']:.1f}%")
    if best["km_gained"] <= 0:
        st.warning("With these settings no sensor beats having no sensor plus the corrector.")
    elif spread < 0.01 * full:
        st.success(f"The sensor choice barely matters here: under 1% of your range. "
                   f"Best km per dollar: {best['name']}.")
    else:
        st.info(f"The sensor choice matters here. Best km per dollar: {best['name']}.")

    today = best_to_buy_today(chosen)
    st.write(f"**Best you can buy today:** {today or 'none'}. It was in stock when the prices were "
             f"read, and it covers your car's {car['peak_pack_amps']:.0f} A peak.")
    small = [r["name"] for r in chosen if r["too_small"]]
    if small:
        st.warning(f"Too small for your {car['peak_pack_amps']:.0f} A peak: {', '.join(small)}. "
                   "Above its range a sensor stops counting, and the km here don't show that.")

    bars = [dict(Sensor=r["name"], Method=method, km=r["lost_km"])
            for method, on in zip(METHODS, (False, True))
            for r in compare(sensors, car, cell, effect, on, rule, **options)
            if on or r["name"] != NO_SENSOR]  # having no sensor always uses the corrector
    base = alt.Chart(pd.DataFrame(bars)).encode(
        y=alt.Y("Sensor:N", sort=None, title=None, axis=alt.Axis(labelLimit=220)),
        yOffset=alt.YOffset("Method:N", sort=METHODS),
        x=alt.X("km:Q", title="km lost to the reserve"),
        tooltip=["Sensor", "Method", alt.Tooltip("km:Q", format=".1f")])
    st.altair_chart(base.mark_bar(cornerRadiusEnd=4).encode(
        color=alt.Color("Method:N", scale=COLORS, legend=alt.Legend(orient="top", title=None)))
        .properties(height=340), width="stretch")

    table = pd.DataFrame([{"Sensor": r["name"], "Price $": r["price_usd"],
                           "Reserve %": r["reserve_percent"], "Lost km": r["lost_km"],
                           "Km gained": r["km_gained"], "Km per $": r["km_per_dollar"],
                           "Note": ", ".join(["out of stock"] * (not r["in_stock"])
                                             + ["too small for peak"] * r["too_small"]),
                           **{f"{k.capitalize()} %": v for k, v in r["parts"].items()}}
                          for r in sorted(chosen, key=lambda r: -r["km_per_dollar"])])
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.2f")
                                for c in table.columns if c not in ("Sensor", "Note")})
    st.caption("Km gained is compared with having no current sensor. The last columns split the "
               "reserve by cause, in % of a full battery.")


def show_drive(sensors, car, cell):
    st.write("A real lab drive that was never used for tuning, with one sensor's worst errors added.")
    left, middle, right = st.columns(3)
    name = left.selectbox("Test drive", TEST)
    sensor = middle.selectbox("Sensor", sensors, format_func=lambda s: s["name"])
    start = right.slider("Starting charge guess is off by (%)", -20, 0, 0)
    try:
        times, amps, volts, true = read_drive(name, cell["capacity_ah"])
    except FileNotFoundError:
        st.warning("The battery data isn't here yet. Run `python get_data.py`, then reload.")
        return
    offset, gain, noise = sensor_limits(sensor, car)
    # The sensor sees pack amps; each cell's share of its error is that over the parallel cells.
    seen = (amps * (1 + gain / 100) + offset / car["cells_in_parallel"]
            + np.random.default_rng(0).normal(0, noise / car["cells_in_parallel"], len(amps)))
    lines = []
    for method, on in zip(METHODS, (False, True)):
        guess = run_cycle(times.tolist(), seen.tolist(), volts.tolist(), 1 + start / 100, cell, on)
        error = 100 * (np.array(guess) - true)
        lines.append(pd.DataFrame({"Hours": times[::100] / 3600, "Error": error[::100],
                                   "Method": method}))
    st.altair_chart(alt.Chart(pd.concat(lines)).mark_line(strokeWidth=2).encode(
        x=alt.X("Hours:Q", title="Hours into the drive"),
        y=alt.Y("Error:Q", title="Charge error, % of a full cell"),
        color=alt.Color("Method:N", scale=COLORS, legend=alt.Legend(orient="top", title=None)),
        tooltip=[alt.Tooltip("Hours:Q", format=".2f"), alt.Tooltip("Error:Q", format=".2f"),
                 "Method"]).properties(height=360), width="stretch")
    st.caption("Below 0 means the car thinks it has less charge than it really has.")


def show_sources(sensors):
    st.subheader("Sensors")
    for s in sensors:
        links = " ".join(f"[price {k + 1}]({u})" for k, u in enumerate(s["price_link"].split()))
        sheets = " ".join(f"[datasheet {k + 1}]({u})" for k, u in enumerate(s["datasheet"].split()))
        st.markdown(f"**{s['name']}**, \\${s['price_usd']:.2f} for {s['quantity']}, read "
                    f"{s['price_date']} ({s['stock_note']}). {links} {sheets}  \n"
                    f"{s['where']}. {s['how']}")
    st.subheader("Battery data")
    st.markdown("LG 18650HG2 Li-ion Battery Data, P. Kollmeyer, M. Naguib, M. Skells, McMaster "
                "University, 2020, [Mendeley Data](https://doi.org/10.17632/b5mj79w5w9.2), CC BY 4.0. "
                "One cell, tested at 25 °C.")


def main():
    st.set_page_config(page_title="RaceCharge", layout="wide")
    st.title("RaceCharge")
    st.write("How much range does a current sensor's error cost a solar car, and which one is worth buying?")
    car, cell, sensors = car_sidebar(), load_cell(), load_sensors()
    ranking, drive, sources = st.tabs(["Which sensor?", "Watch the error grow", "Sources"])
    with ranking:
        show_ranking(sensors, car, cell, load_corrector_effect())
    with drive:
        show_drive(sensors, car, cell)
    with sources:
        show_sources(sensors)


main()
