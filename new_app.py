"""The redesigned RaceCharge app, being built one section at a time.

Start it with:  streamlit run new_app.py      (app.py is still the finished old app)
"""
import streamlit as st

from battery_data import load_cell
from range_model import load_car, load_corrector_effect, load_sensors
from road import road_numbers, show_road

st.set_page_config(page_title="RaceCharge", layout="wide")
# Less empty space around the page than Streamlit's default.
st.html("<style>.stMainBlockContainer {max-width: 1180px; padding: 1.5rem 1rem 3rem}</style>")

show_road(road_numbers(load_sensors(), load_car(), load_cell(), load_corrector_effect()))
