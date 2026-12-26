"""RaceCharge app. Start it with:  streamlit run app.py

Five sections, one idea each: road, drift, sensors, your car, proof.
"""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from battery_data import TEST, load_cell, load_cycle
from core import run_cycle
from range_model import (NO_SENSOR, RULES, compare, load_car, load_corrector_effect, load_sensors,
                         pack, ranking, read_rows, sensor_limits)
from sections import (SENSOR, card_numbers, draw, drift_numbers, proof_numbers, road_numbers,
                      your_car_numbers)

METHODS = ["Counting alone", "With Smart correction"]
COLORS = alt.Scale(domain=METHODS, range=["#D9573F", "#0F7C75"])

STYLE = """<style>
.stMainBlockContainer {max-width: 1180px; padding: 1.5rem 1rem 4rem}
.stMainBlockContainer h2 {font-size: 2.3rem; font-weight: 800; letter-spacing: -.02em; padding: 3.5rem 0 0}
.lead {font-size: 1.2rem; margin: 0 0 .5rem}
[data-testid="stExpander"] details {background: #fff; border-radius: 16px; border-color: #E5D9BF}
[data-testid="stExpander"] summary p {font-size: 1.1rem; font-weight: 700}
[data-testid="stCheckbox"]:not([data-selected="true"]) label > div:nth-of-type(1) {background: #6E7F82 !important}
[data-testid="stCaptionContainer"] {opacity: 1; font-size: .95rem}
[data-testid="stCaptionContainer"] p {font-size: .95rem}
.stSlider [data-testid="stWidgetLabel"] p {font-size: 1.05rem; font-weight: 700}
@media (max-width: 700px) {.stMainBlockContainer {padding-top: 1rem} .stMainBlockContainer h2 {font-size: 1.7rem; padding-top: 2.2rem}}
</style>"""


LIMITS = """
- **The road, cards and sliders** all use the LG battery at 25 °C.
- **Steady highway driving** wasn't tested on this battery. A solar car drives that way, and it is what fooled
  Smart correction on the new battery, at four of its five temperatures.
- **Unused drives:** the lab also has highway drives for the Samsung and for the LG at other temperatures. We
  didn't use them, so those passes don't cover highway driving either.
- **Cold:** at −10 and −20 °C no battery passed. The passes at 0 °C are close calls: a battery thermometer
  that is 2 °C off could undo them.
- **The first 12 tests aren't a fair test any more.** We had seen their results before we picked this method. The
  new battery is the fair test.
- **The car needs a thermometer on the battery.** Without a reading, the gauge only counts.
- **The lab's own meter** isn't perfect. If it were off by its full limit, some passes and fails could flip.
- **No road test.** The drives are electric-car and truck drives, and only one cell of each battery was tested.
- **Too much current:** above its range a sensor stops counting. The km here don't show that.

Every result is in the [README](https://github.com/Vishal13507/racecharge#where-it-holds-and-where-it-fails).
"""

# Plain names for the lines of car.csv.
LABELS = {
    "cells_in_series": "Battery cells in a row", "cells_in_parallel": "Battery cells side by side",
    "wh_per_km": "Energy used per km", "hours_between_resets": "Hours driven per day",
    "battery_used_between_resets": "Battery used each day",
    "degrees_above_25c": "Sensor box: degrees above 25 °C", "voltmeter_error_mv": "Voltage reading is off by",
    "seconds_per_reading": "Time between readings", "capacity_error_percent": "Battery size is off by",
    "peak_pack_amps": "Peak current", "reset_error_percent": "Morning reset is off by",
    "converter_error_mv": "Converter chip is off by",
}

# What each cause of the reserve is called in the full table.
CAUSES = {"method": "Own error %", "offset": "Steady error %", "gain": "Scale error %", "noise": "Noise %",
          "capacity": "Worn battery %", "voltmeter": "Voltage reading %"}


# Space above a table or chart, so its pop-up buttons don't cover the words there.
GAP = "<div style='height: .5rem'></div>"


@st.cache_data
def read_drive(name, capacity_ah):
    return load_cycle(name, capacity_ah)


def heading(title, text, anchor=False):
    st.header(title, anchor=anchor)
    st.html(f"<p class='lead'>{text}</p>")


# ---------- 4. Try your car ----------

def number_box(row, value):
    """One box for one line of car.csv, marked sourced or assumed."""
    name, whole = row["name"], row["unit"] == "cells"
    return st.number_input(
        LABELS[name] + ("" if whole else f" ({row['unit']})") + f" · {row['status']}",
        min_value=1 if whole else (0.1 if name == "seconds_per_reading" else 0.0),
        max_value=200 if whole else 1.0 if name == "battery_used_between_resets" else None,
        value=int(value) if whole else value, step=1 if whole else None,
        help=f"{row['reason']} {row['source']}")


def try_your_car(sensors, saved, cell, effect):
    """Three sliders, the drawing, and everything else under Advanced. Returns what was chosen."""
    heading("Try your car", "Move a slider and watch the km change. Each bar is one full battery.")
    about = {row["name"]: row for row in read_rows("car.csv")}
    note = lambda name: f"{about[name]['reason']} {about[name]['source']}"
    car = dict(saved)
    size, energy, hours = st.columns(3, gap="medium")
    st.caption("Sourced: from a document, linked in the ? next to it. Assumed: our guess.")
    result = st.container()  # drawn above Advanced, but it needs Advanced's numbers first

    with st.expander("Advanced"):
        a, b, c = st.columns(3)
        sensor = a.selectbox("Sensor", sensors, format_func=lambda s: s["name"],
                             index=[s["name"] for s in sensors].index(SENSOR))
        rule = b.selectbox("Held-back distance covers", list(RULES), help=" ".join(RULES.values()),
                           format_func={"every part": "Every sensor that meets its datasheet",
                                        "95 in 100": "95 of 100 sensors"}.get)
        zeroed = c.toggle("Zero the sensor at rest each morning",
                          help="Only helps sensors whose datasheet gives a drift figure.")
        spike = c.toggle("After a big current spike",
                         help="Adds the magnetic offset that Hall and fluxgate sensors can keep.")
        boxes = [r for n, r in about.items()
                 if n not in ("cells_in_parallel", "wh_per_km", "hours_between_resets")]
        columns = st.columns(3)
        for k, row in enumerate(boxes):
            with columns[k % 3]:
                car[row["name"]] = number_box(row, saved[row["name"]])

    def kwh(parallel):
        return f"{pack({**car, 'cells_in_parallel': parallel}, cell)['wh'] / 1000:.1f} kWh"

    car["cells_in_parallel"] = size.select_slider(
        "Battery size · assumed", range(2, 31), value=int(saved["cells_in_parallel"]),
        format_func=kwh, help=note("cells_in_parallel"))
    car["wh_per_km"] = energy.slider("Energy used per km (Wh) · sourced", 5.0, 40.0,
                                     saved["wh_per_km"], 0.1, format="%.1f", help=note("wh_per_km"))
    car["hours_between_resets"] = hours.slider(
        "Hours per day (switch off only) · sourced", 1.0, 12.0, saved["hours_between_resets"], 0.5,
        format="%.1f", help=note("hours_between_resets"))

    options = dict(rule=rule, zeroed=zeroed, after_overload=spike)
    rows = compare(sensors, car, cell, effect, True, **options)
    with result:
        draw("yourcar", your_car_numbers(sensor, rows, car, cell, effect, **options))
        small = [r["name"] for r in rows if r["too_small"]]
        if sensor["name"] in small:
            st.warning(f"The {sensor['name']} is too small for your {car['peak_pack_amps']:.0f} A peak. "
                       "Above its range a sensor stops counting, and the km here don't show that.")
    return car, options


# ---------- 5. Proof ----------

def full_table(sensors, car, cell, effect, options, changed):
    st.write("Using your numbers from Try your car." if changed else "Using the standard car.")
    corrector = st.toggle("Smart correction", value=True)
    rows = compare(sensors, car, cell, effect, corrector, **options)
    order = ranking(rows) + [NO_SENSOR]
    table = pd.DataFrame([{"Sensor": r["name"], "Price $": r["price_usd"],
                           "Reserve %": r["reserve_percent"], "Lost km": r["lost_km"],
                           "Km gained": r["km_gained"], "Lowest": r["gained_low"],
                           "Highest": r["gained_high"], "Km per $": r["km_per_dollar"],
                           "Note": ", ".join(["out of stock"] * (not r["in_stock"])
                                             + ["too small for peak"] * r["too_small"]
                                             + ["negative side only"] * r["low_side_only"]),
                           **{CAUSES[k]: v for k, v in r["parts"].items()}}
                          for r in sorted(rows, key=lambda r: order.index(r["name"]))])
    st.caption("Swipe or scroll the table sideways for every column.")
    st.html(GAP)
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"Sensor": st.column_config.TextColumn(pinned=True, width=185),
                                "Note": st.column_config.TextColumn(width=230),
                                **{c: st.column_config.NumberColumn(format="%.2f")
                                   for c in table.columns if c not in ("Sensor", "Note")}})
    st.caption("**Lost km** is the held-back distance. It takes each "
               "cause from the test drive where it was worst. **Km gained** compares with no sensor on one drive at a "
               "time: the middle of the 7 drives, with the lowest and highest beside it. So it isn't one Lost km minus "
               "another. The highest is US06, which is harder than this car can drive.")
    st.caption("**Reserve** is in % of a full battery. Its last few % hold less energy, so they are worth fewer km. The "
               "last columns split it by cause. Own error is the voltage guess with Smart correction on, and the "
               "morning reset with it off. **No current sensor** means guessing from voltage and temperature, and "
               "assuming an average current. That can beat a sensor that only counts, because no error adds up.")


def real_drive(sensors, car, cell):
    st.write("A real lab drive that was never used for tuning, with one sensor's worst errors added. US06 is the "
             "hardest, much harder than this car drives. The Mixed drives are random city and highway mixes.")
    left, middle, right = st.columns(3)
    name = left.selectbox("Test drive", TEST)
    sensor = middle.selectbox("Sensor on this drive", sensors, format_func=lambda s: s["name"],
                              index=[s["name"] for s in sensors].index(SENSOR))
    start = right.slider("Starting charge guess is off by (%)", -20, 0, 0)
    try:
        times, amps, volts, celsius, true = read_drive(name, cell["capacity_ah"])
    except FileNotFoundError:
        st.warning("The battery data isn't here yet. Run `python get_data.py`, then reload.")
        return
    hours = times[-1] / 3600
    st.write(f"This drive lasts {hours:.1f} hours. Over a whole day, counting alone drifts much further.")
    st.html(GAP)
    offset, gain, noise = sensor_limits(sensor, car)
    # The sensor sees pack amps; each cell's share of its error is that over the parallel cells.
    seen = (amps * (1 + gain / 100) + offset / car["cells_in_parallel"]
            + np.random.default_rng(0).normal(0, noise / car["cells_in_parallel"], len(amps)))
    lines = []
    for method, on in zip(METHODS, (False, True)):
        guess = run_cycle(times.tolist(), seen.tolist(), volts.tolist(), celsius.tolist(),
                          1 + start / 100, cell, on)
        error = 100 * (np.array(guess) - true)
        lines.append(pd.DataFrame({"Hours": times[::100] / 3600, "Error": error[::100],
                                   "Method": method}))
    st.altair_chart(alt.Chart(pd.concat(lines)).mark_line(strokeWidth=2.5).encode(
        x=alt.X("Hours:Q", title="Hours into the drive", axis=alt.Axis(labelFlush=True)),
        y=alt.Y("Error:Q", title="Charge error, % of a full cell"),
        color=alt.Color("Method:N", scale=COLORS, legend=alt.Legend(orient="top", title=None, columns=1)),
        strokeDash=alt.StrokeDash("Method:N", legend=None,
                                  scale=alt.Scale(domain=METHODS, range=[[6, 3], [1, 0]])),
        tooltip=[alt.Tooltip("Hours:Q", format=".2f"), alt.Tooltip("Error:Q", format=".2f"),
                 "Method"]).properties(height=340, padding={"right": 16}), width="stretch")
    st.caption("Below 0, the car thinks it has less charge than it really has, and stops early. Above 0, it thinks it "
               "has more, and could run out on the road. A gauge that already shows empty can't fall further, so "
               "its line climbs.")


def show_sources(sensors):
    st.markdown("**Battery data:** LG 18650HG2 Li-ion Battery Data, P. Kollmeyer, M. Naguib, M. Skells, McMaster "
                "University, 2020, [Mendeley Data](https://doi.org/10.17632/b5mj79w5w9.2), CC BY 4.0. "
                "One cell. The app uses the 25 °C tests.")
    st.markdown("**Second battery:** Samsung INR21700 30T 3Ah Li-ion Battery Data, P. Kollmeyer, M. Skells, McMaster "
                "University, 2023, [Mendeley Data](https://doi.org/10.17632/9xyvy2njj3.2), CC BY 4.0.")
    st.markdown("**New battery:** Panasonic 18650PF Li-ion Battery Data, P. Kollmeyer, tested at the University of "
                "Wisconsin-Madison, 2018, [Mendeley Data](https://doi.org/10.17632/wykht8y7tg.1), CC BY 4.0.")
    for s in sensors:
        links = " ".join(f"[price {k + 1}]({u})" for k, u in enumerate(s["price_link"].split()))
        sheets = " ".join(f"[datasheet {k + 1}]({u})" for k, u in enumerate(s["datasheet"].split()))
        st.markdown(f"**{s['name']}**, \\${s['price_usd']:.2f} for {s['quantity']}, read "
                    f"{s['price_date']} ({s['stock_note']}). {links} {sheets}  \n"
                    f"{s['where']}. {s['how']} Voltage: {s['max_volts_note']}.")


def show_assumptions():
    for row in read_rows("car.csv"):
        source = f" [Source]({row['source']})" if row["source"] else ""
        st.markdown(f"**{LABELS[row['name']]}: {row['value']} {row['unit']}** "
                    f"({row['status']}). {row['reason']}{source}")


def main():
    st.set_page_config(page_title="RaceCharge", layout="wide")
    st.html(STYLE)
    try:
        saved, cell, sensors, effect = load_car(), load_cell(), load_sensors(), load_corrector_effect()
    except (ValueError, KeyError, FileNotFoundError) as problem:
        st.error(f"A file needs fixing. {problem}")
        st.stop()

    proof = proof_numbers()
    draw("road", {**road_numbers(sensors, saved, cell, effect),
                  **{group: {k: proof[group][k] for k in ("passed", "tests")} for group in ("seen", "new")}})

    heading("Small errors add up", "The sensor is only a tiny bit wrong. But the gauge adds that error every hour.")
    draw("drift", drift_numbers(sensors, saved, cell, effect))

    cards = card_numbers(sensors, saved, cell, effect)
    on = [c["held_on"] for c in cards["cards"]]
    heading("Does a better sensor help?",
            "Without Smart correction, a lot. With it, all five end up less than 1 km apart, "
            "on the LG battery at 25 °C."
            if max(on) - min(on) < 1 else "Compare the two bars on each card.")
    draw("cards", cards)

    car, options = try_your_car(sensors, saved, cell, effect)

    seen, new = proof["seen"], proof["new"]
    heading("Can you trust this?",
            f"It passed {seen['passed']} of {seen['tests']} lab tests on two batteries we had seen before. "
            f"On a new battery it passed {new['passed']} of {new['tests']}, mostly because steady highway driving fooled it.",
            anchor="proof")  # the line under the road leads here
    draw("proof", proof)
    with st.expander("Data"):
        real_drive(sensors, car, cell)
    with st.expander("Assumptions"):
        show_assumptions()
    with st.expander("Limits"):
        st.markdown(LIMITS)
        st.caption("How to read the tables: Km apart is best against worst of the five sensors, with Smart correction on. "
                   "Question 2 puts the worst sensor with it on against the best one with it off. Failed (1), (2), (3): "
                   "sensors too different, too different after a 19-hour day, or some sensor does better without "
                   "it. Before: one fixed resistance for each test temperature, with no lookup during the drive. Swipe or scroll a table sideways for every column.")
        for title, group in (("Two batteries we had seen before", seen),
                             ("The new battery, the fair test", new)):
            st.markdown(f"**{title}:** passed {group['passed']} of {group['tests']}")
            table = pd.DataFrame(group["table"])
            st.html(GAP)
            st.dataframe(table, hide_index=True, width="stretch",
                         height=35 * (len(table) + 1) + 3,  # every row, no scrolling
                         column_config={"Battery": st.column_config.TextColumn(pinned=True, width=135),
                                        "°C": st.column_config.NumberColumn(pinned=True, width=45),
                                        **{c: st.column_config.NumberColumn(format="%.1f")
                                           for c in table.columns if "km" in c.lower()}})
    with st.expander("Sources"):
        show_sources(sensors)
    with st.expander("Full table"):
        full_table(sensors, car, cell, effect, options, changed=car != saved)


main()
