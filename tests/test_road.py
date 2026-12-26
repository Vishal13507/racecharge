"""The road must show the model's own numbers, in both switch positions."""
import json
import os

import pytest
from streamlit.testing.v1 import AppTest

from battery_data import HERE, load_cell
from range_model import (best_to_buy_today, compare, load_car, load_corrector_effect, load_sensors, pack)
from road import SENSOR

NEW_APP = str(HERE / "new_app.py")


@pytest.fixture(scope="module")
def model():
    """The same figures, worked out here from range_model.py without using road.py."""
    car, cell, sensors, effect = load_car(), load_cell(), load_sensors(), load_corrector_effect()
    rows = {on: {r["name"]: r for r in compare(sensors, car, cell, effect, on)} for on in (False, True)}
    perfect = {**car, "converter_error_mv": 0.0}
    chip = {r["name"]: r for r in compare(sensors, perfect, cell, effect, False)}
    return dict(total=pack(car, cell)["km"], off=rows[False][SENSOR]["lost_km"],
                on=rows[True][SENSOR]["lost_km"], chip=chip[SENSOR]["lost_km"],
                best=best_to_buy_today(list(rows[True].values())), car=car)


def test_app_sends_the_models_numbers_to_the_road(model):
    app = AppTest.from_file(NEW_APP, default_timeout=60).run()
    assert not app.exception
    sent = json.loads(app.main[0].proto.json)
    assert sent["total_km"] == model["total"]
    assert sent["held_off"] == model["off"]
    assert sent["held_on"] == model["on"]
    assert sent["held_off_perfect_chip"] == model["chip"]
    assert sent["converter_mv"] == model["car"]["converter_error_mv"]


def test_the_road_uses_the_sensor_we_recommend(model):
    assert SENSOR == model["best"]


def test_the_road_loads_nothing_from_other_sites():
    for file in (HERE / "web").iterdir():
        assert "http" not in file.read_text(encoding="utf-8"), file.name


def test_the_old_apps_figures_have_not_changed():
    """old_app_figures.json was saved from app.py before the redesign began."""
    old = json.loads((HERE / "tests" / "old_app_figures.json").read_text())
    app = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    for method, on in (("counter alone", False), ("with corrector", True)):
        app.toggle[0].set_value(on).run()
        now = app.dataframe[0].value.set_index("Sensor").to_dict(orient="index")
        assert set(now) == set(old[method])
        for sensor, figures in old[method].items():
            for name, value in figures.items():
                shown = now[sensor][name]
                assert (shown != shown or shown is None) if value is None else \
                    shown == pytest.approx(value, abs=1e-6), (method, sensor, name)


# ---------- In a real browser. Skipped when there isn't one. ----------
# Needs:  pip install playwright && playwright install chromium
# or set RACECHARGE_CHROME to the path of a Chrome you already have.

@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            chrome = p.chromium.launch(executable_path=os.environ.get("RACECHARGE_CHROME"),
                                       args=["--no-sandbox", "--no-zygote", "--headless=shell"])
        except sync.Error as problem:
            pytest.skip(f"No browser to test with: {problem.message.splitlines()[0]}")
        yield chrome
        chrome.close()


@pytest.fixture(scope="module")
def address():
    """Start the new app on a free port and stop it afterwards."""
    import socket
    import subprocess
    import sys
    import time
    import urllib.request
    with socket.socket() as s:
        s.bind(("localhost", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", NEW_APP, "--server.headless",
                               "true", "--server.port", str(port)], cwd=HERE,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://localhost:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(url + "/_stcore/health", timeout=1)
            break
        except OSError:
            time.sleep(0.5)
    yield url
    server.terminate()
    server.wait()


def open_road(browser, address, width=1400, **options):
    page = browser.new_context(viewport=dict(width=width, height=900), **options).new_page()
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.goto(address)
    page.wait_for_selector(".switch")
    return page


def road(page):
    """What the page shows now: both numbers, and where the teal ends (km along the road)."""
    return (page.locator(".safe-km").inner_text(), page.locator(".held-km").inner_text(),
            float(page.locator("svg.road:visible .teal").get_attribute("stroke-dasharray").split()[0]))


def expected(model, held):
    return f"{model['total'] - held:.1f}", f"{held:.1f}", pytest.approx(model["total"] - held)


@pytest.mark.parametrize("width", [1400, 390])
def test_numbers_and_road_match_the_model_and_slide_between(browser, address, model, width):
    page = open_road(browser, address, width)
    assert road(page) == expected(model, model["off"])
    page.locator(".switch").click()
    page.wait_for_timeout(500)
    assert model["total"] - model["off"] < road(page)[2] < model["total"] - model["on"]  # part way
    page.wait_for_timeout(1200)
    assert road(page) == expected(model, model["on"])
    page.locator(".switch").click()
    page.wait_for_timeout(1700)
    assert road(page) == expected(model, model["off"])
    assert page.evaluate("document.documentElement.scrollWidth") <= width  # nothing scrolls sideways
    assert not page.problems


def test_keyboard_and_reduced_motion(browser, address, model):
    page = open_road(browser, address, reduced_motion="reduce")
    switch = page.get_by_role("switch", name="Smart correction")
    switch.focus()
    page.keyboard.press("Space")
    assert road(page) == expected(model, model["on"])  # no slide: it is there at once
    assert switch.get_attribute("aria-checked") == "true"
    assert f"{model['on']:.1f} km" in page.locator(".spoken").inner_text()
    page.keyboard.press("Enter")
    assert road(page) == expected(model, model["off"])


def test_flipping_twice_quickly_ends_at_the_right_place(browser, address, model):
    page = open_road(browser, address)
    page.locator(".switch").click()
    page.wait_for_timeout(300)
    page.locator(".switch").click()
    page.wait_for_timeout(1700)
    assert road(page) == expected(model, model["off"])
