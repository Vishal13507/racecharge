"""Run the real app without a browser (Streamlit's own test tool) and press its controls."""
import csv
import json

import pytest
from streamlit.testing.v1 import AppTest

from battery_data import HERE
from range_model import read_rows


@pytest.fixture
def app():
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    assert not app.exception
    return app


def table(app):
    """The full table, in the last section."""
    return next(d.value for d in app.dataframe if "Lost km" in d.value).set_index("Sensor")


def part(app, name):
    """The numbers sent to one of the drawings in web/."""
    return next(json.loads(e.proto.json) for e in app.main
                if e.type == "bidi_component" and e.proto.component_name == name)


def labelled(widgets, start):
    return next(w for w in widgets if w.label.startswith(start))


def test_opens_with_the_step_4_answer(app):
    t = table(app)
    assert len(t) == 6
    assert t.index[0] == "TI INA228 + 0.5 mOhm shunt"
    assert t.loc["TI INA228 + 0.5 mOhm shunt", "Lost km"] == pytest.approx(4.8, abs=0.05)
    car = part(app, "yourcar")
    assert car["best"] == "LEM CASR 50-NP"
    assert car["apart_km"] < 0.01 * car["total_km"]  # shown as "barely matters"
    assert "too small" in t.loc["Allegro ACS772LCB-050B", "Note"]
    assert "negative side only" in t.loc["TI INA228 + 0.5 mOhm shunt", "Note"]


def test_turning_the_corrector_off_makes_the_sensor_matter(app):
    labelled(app.toggle, "Smart correction").set_value(False).run()
    assert not app.exception
    assert table(app).loc["LEM LA 55-P", "Lost km"] == pytest.approx(36.7, abs=0.05)
    assert table(app)["Km per $"].isna().all()  # alone, no sensor beats having no sensor


def test_changing_a_car_number_changes_the_km(app):
    before, road = table(app)["Lost km"].copy(), part(app, "road")
    labelled(app.slider, "Energy").set_value(26.2).run()  # twice the energy per km means half the km
    assert not app.exception
    after = table(app)["Lost km"]
    assert after["LEM LA 55-P"] == pytest.approx(before["LEM LA 55-P"] / 2)
    assert part(app, "yourcar")["total_km"] == pytest.approx(road["total_km"] / 2)
    assert part(app, "road") == road  # the first section keeps showing the standard car


def test_every_number_survives_its_smallest_and_largest_value(app):
    def fresh():
        return AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    for k in range(len(app.number_input)):
        new = fresh()
        box = new.number_input[k]
        box.set_value(box.min).run()
        assert not new.exception, box.label
    for name in ("Energy", "Hours"):
        for end in ("min", "max"):
            new = fresh()
            slider = labelled(new.slider, name)
            slider.set_value(getattr(slider, end)).run()
            assert not new.exception, name
    for parallel in (2, 30):
        new = fresh()
        new.select_slider[0].set_value(parallel).run()
        assert not new.exception


def test_every_car_number_can_be_changed_and_says_sourced_or_assumed(app):
    boxes = [*app.number_input, *app.select_slider, labelled(app.slider, "Energy"),
             labelled(app.slider, "Hours")]
    assert len(boxes) == len(read_rows("car.csv"))
    assert all(n.label.endswith(("sourced", "assumed")) for n in boxes)


# ---------- Found by the step 7 review ----------

def test_says_none_when_every_sensor_is_too_small(app):
    labelled(app.number_input, "Peak").set_value(500.0).run()
    assert not app.exception
    assert part(app, "yourcar")["best"] is None
    assert "too small" in app.warning[0].value


def test_a_broken_file_shows_a_message_and_not_a_crash(monkeypatch):
    def broken():
        raise ValueError("sensors.csv, LEM LA 55-P: price_usd must be a plain number.")
    monkeypatch.setattr("range_model.load_sensors", broken)
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    assert not app.exception
    assert "LEM LA 55-P: price_usd" in app.error[0].value


# ---------- The redesign ----------

def test_the_old_apps_figures_have_not_changed(app):
    """old_app_figures.json was saved from the old app before the redesign began."""
    old = json.loads((HERE / "tests" / "old_app_figures.json").read_text())
    for method, on in (("counter alone", False), ("with corrector", True)):
        labelled(app.toggle, "Smart correction").set_value(on).run()
        now = table(app).to_dict(orient="index")
        assert set(now) == set(old[method])
        for sensor, figures in old[method].items():
            for name, value in figures.items():
                shown = now[sensor][name]
                assert (shown is None or shown != shown) if value is None else \
                    shown == pytest.approx(value, abs=1e-6), (method, sensor, name)


def test_says_where_the_result_fails(app):
    with open(HERE / "results" / "wider_test.csv", encoding="utf-8") as f:
        saved = [r for r in csv.DictReader(f) if r["settings"] == "own"]
    shown = part(app, "proof")
    assert (shown["passed"], shown["tests"]) == (sum(r["holds"] == "True" for r in saved), len(saved))
    for battery in shown["batteries"]:
        for celsius, holds in zip(shown["celsius"], battery["holds"]):
            row = next(r for r in saved if r["battery"] == battery["name"] and int(r["celsius"]) == celsius)
            assert holds == (row["holds"] == "True")
    assert any(f"passed {shown['passed']} of {shown['tests']} lab tests" in str(e.proto.body) for e in app.main
               if e.type == "html")
