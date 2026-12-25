"""Run the real app without a browser (Streamlit's own test tool) and press its controls."""
import pytest
from streamlit.testing.v1 import AppTest

from battery_data import HERE


@pytest.fixture
def app():
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    assert not app.exception
    return app


def table(app):
    return app.dataframe[0].value.set_index("Sensor")


def test_opens_with_the_step_4_answer(app):
    t = table(app)
    assert len(t) == 6
    assert t.index[0] == "TI INA228 + 0.5 mOhm shunt"
    assert t.loc["TI INA228 + 0.5 mOhm shunt", "Lost km"] == pytest.approx(4.8, abs=0.05)
    assert "barely matters" in app.success[0].value
    assert any("Best you can buy today:** LEM CASR 50-NP" in m.value for m in app.markdown)
    assert "Too small" in app.warning[0].value and "ACS772" in app.warning[0].value
    assert "negative side only" in app.warning[1].value and "INA228" in app.warning[1].value


def test_turning_the_corrector_off_makes_the_sensor_matter(app):
    app.toggle[0].set_value(False).run()
    assert not app.exception and not app.success
    assert table(app).loc["LEM LA 55-P", "Lost km"] == pytest.approx(36.7, abs=0.05)


def test_changing_a_car_number_changes_the_km(app):
    box = next(n for n in app.number_input if n.label.startswith("Wh per km"))
    before = table(app)["Lost km"].copy()
    box.set_value(26.2).run()  # twice the energy per km means half the km
    assert not app.exception
    after = table(app)["Lost km"]
    assert after["LEM LA 55-P"] == pytest.approx(before["LEM LA 55-P"] / 2)


def test_every_number_box_survives_its_smallest_value(app):
    for k in range(len(app.number_input)):
        fresh = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
        box = fresh.number_input[k]
        box.set_value(box.min).run()
        assert not fresh.exception, box.label


def test_every_box_says_sourced_or_assumed(app):
    assert len(app.number_input) >= 9
    assert all(n.label.endswith(("sourced", "assumed")) for n in app.number_input)


# ---------- Found by the step 7 review ----------

def words(app):
    return " ".join(x.value for x in [*app.markdown, *app.warning, *app.success, *app.info])


def test_says_none_when_no_sensor_helps_or_fits(app):
    app.toggle[0].set_value(False).run()
    assert not app.exception
    assert "no sensor beats having no sensor" in words(app)
    assert "Best you can buy today:** none. No sensor" in words(app)


def test_says_none_when_every_sensor_is_too_small(app):
    next(n for n in app.number_input if n.label.startswith("Peak")).set_value(500.0).run()
    assert not app.exception
    assert "Best you can buy today:** none. No sensor" in words(app)
    assert "none. It was in stock" not in words(app)


def test_a_broken_file_shows_a_message_and_not_a_crash(monkeypatch):
    def broken():
        raise ValueError("sensors.csv, LEM LA 55-P: price_usd must be a plain number.")
    monkeypatch.setattr("range_model.load_sensors", broken)
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    assert not app.exception
    assert "LEM LA 55-P: price_usd" in app.error[0].value
