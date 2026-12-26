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

# The table's causes have plainer names now.
NEW_NAMES = {"Method %": "Own error %", "Offset %": "Steady error %", "Gain %": "Scale error %",
             "Capacity %": "Worn battery %", "Voltmeter %": "Voltage reading %"}


def test_the_lookup_barely_moved_the_apps_figures(app):
    """old_app_figures.json was saved from the first app, before the redesign and the temperature lookup.

    The lookup changes only the corrector, so the counter alone must not move at all.
    """
    old = json.loads((HERE / "tests" / "old_app_figures.json").read_text())
    for method, on in (("counter alone", False), ("with corrector", True)):
        labelled(app.toggle, "Smart correction").set_value(on).run()
        now = table(app).to_dict(orient="index")
        assert set(now) == set(old[method])
        for sensor, figures in old[method].items():
            uses_corrector = on or sensor == "No current sensor"
            for name, value in figures.items():
                shown = now[sensor][NEW_NAMES.get(name, name)]
                if value is None:
                    assert shown is None or shown != shown
                    continue
                if name == "Highest":            # km gained on US06, the hardest drive
                    limit = 0.5
                elif name in ("Km gained", "Lowest") or sensor == "No current sensor":
                    limit = 0.2                  # both compare with having no sensor, which uses the corrector
                else:
                    limit = 0.02 if uses_corrector else 1e-6
                assert shown == pytest.approx(value, abs=limit), (method, sensor, name)


def test_says_where_the_result_fails(app):
    with open(HERE / "results" / "temperature_test.csv", encoding="utf-8") as f:
        saved = [r for r in csv.DictReader(f) if (r["settings"], r["resistance"]) == ("own", "looked up")]
    shown = part(app, "proof")
    for key, is_new in (("seen", False), ("new", True)):  # never added together
        rows = [r for r in saved if (r["battery"] == "Panasonic 18650PF") == is_new]
        group = shown[key]
        assert (group["passed"], group["tests"]) == (sum(r["result"] == "passed" for r in rows), len(rows))
        assert group["same"] == sum(r["rule_1_same"] == "True" and r["rule_2_long_day"] != "False" for r in rows)
        assert group["no_long_day"] == sum(r["rule_2_long_day"] == "" for r in rows)
        assert group["beats"] == sum(float(r["lost_high"]) < float(r["lost_alone_low"]) for r in rows)
        for battery in group["batteries"]:
            for celsius, result in zip(shown["celsius"], battery["results"]):
                found = [r["result"] for r in rows if r["battery"] == battery["name"] and int(r["celsius"]) == celsius]
                assert [result] == (found or ["no test"])
        table = next(d.value for d in app.dataframe if "Before" in d.value and len(d.value) == len(rows))
        assert list(table["Result"]) == [r["result"] for r in rows]
    words = " ".join(str(e.proto.body) for e in app.main if e.type == "html")
    assert (f"passed {shown['seen']['passed']} of 12 lab tests on two batteries we had seen before. "
            f"On a new battery it passed {shown['new']['passed']} of 5, mostly because steady highway driving fooled it.") in words


# ---------- Found by the final review ----------

def test_every_car_number_has_a_plain_name(app):
    boxes = [*app.number_input, *app.select_slider, *app.slider]
    assert not any("_" in b.label or " mv " in b.label or "25c" in b.label for b in boxes)
    assert not any("reset error percent" in m.value or "25c" in m.value for m in app.markdown)


def test_the_table_explains_how_no_sensor_can_beat_one(app):
    labelled(app.toggle, "Smart correction").set_value(False).run()
    lost = table(app)["Lost km"]
    assert lost["No current sensor"] < lost["LEM CASR 50-NP"]  # so the page must say why
    assert any("can beat a sensor that only counts" in c.value for c in app.caption)
