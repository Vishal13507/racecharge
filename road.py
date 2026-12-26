"""Section 1 of the new app: the 220 km road and the Smart correction switch.

Python works out the km with range_model.py. The files in web/ only draw them.
"""
import streamlit as st

from battery_data import HERE
from range_model import compare, pack

SENSOR = "LEM CASR 50-NP"  # best km per dollar among sensors in stock that fit the car


def road_numbers(sensors, car, cell, effect, name=SENSOR):
    """Every number the road shows, straight from the model."""
    sensor = next(s for s in sensors if s["name"] == name)

    def held_back(corrector, **changes):
        rows = compare([sensor], {**car, **changes}, cell, effect, corrector)
        return rows[-1]["lost_km"]  # row 0 is "no sensor"

    return dict(sensor=name, price=sensor["price_usd"],
                total_km=pack(car, cell)["km"],
                held_off=held_back(False),  # charge counter alone
                held_on=held_back(True),    # counter plus the voltage corrector
                converter_mv=car["converter_error_mv"],
                held_off_perfect_chip=held_back(False, converter_error_mv=0.0))


def show_road(numbers):
    def read(filename):
        return (HERE / "web" / filename).read_text(encoding="utf-8")

    road = st.components.v2.component("road", html=read("road.html"), css=read("road.css"),
                                      js=read("road.js"))
    road(data=numbers, key="road")
