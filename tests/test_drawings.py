"""Every drawing must show the model's own numbers."""
import csv
import json
import os

import pytest
from streamlit.testing.v1 import AppTest

from battery_data import HERE, load_cell
from range_model import (best_to_buy_today, compare, load_car, load_corrector_effect, load_sensors, pack)
from sections import SENSOR

APP = str(HERE / "app.py")


@pytest.fixture(scope="module")
def model():
    """The same figures, worked out here from range_model.py without using sections.py."""
    car, cell, sensors, effect = load_car(), load_cell(), load_sensors(), load_corrector_effect()

    def rows(on, **changes):
        return {r["name"]: r for r in compare(sensors, {**car, **changes}, cell, effect, on)}
    off, on = rows(False), rows(True)
    perfect = [rows(x, converter_error_mv=0.0)[SENSOR]["lost_km"] for x in (False, True)]
    zeroed = [compare(sensors, car, cell, effect, x, zeroed=True) for x in (False, True)]
    zeroed = [next(r["lost_km"] for r in one if r["name"] == SENSOR) for one in zeroed]
    return dict(zeroed=zeroed, total=pack(car, cell)["km"], off=off[SENSOR]["lost_km"], on=on[SENSOR]["lost_km"],
                perfect=perfect, all_off=off, all_on=on, best=best_to_buy_today(list(on.values())),
                car=car, hours=car["hours_between_resets"],
                counted=off[SENSOR]["parts"]["offset"],
                checked=on[SENSOR]["parts"]["offset"] + on[SENSOR]["parts"]["method"])


@pytest.fixture(scope="module")
def sent():
    """The numbers the real app hands to each drawing."""
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    return {e.proto.component_name: json.loads(e.proto.json) for e in app.main
            if e.type == "bidi_component"}


def test_the_road_gets_the_models_numbers(sent, model):
    road = sent["road"]
    assert road["total_km"] == model["total"]
    assert (road["held_off"], road["held_on"]) == (model["off"], model["on"])
    assert [road["held_off_perfect_chip"], road["held_on_perfect_chip"]] == model["perfect"]
    assert [road["held_off_zeroed"], road["held_on_zeroed"]] == model["zeroed"]
    assert road["converter_mv"] == model["car"]["converter_error_mv"]


def test_the_gain_we_promise_is_the_models(model):
    assert round(model["off"] - model["on"]) == 20
    assert round(model["perfect"][0] - model["perfect"][1]) == 8
    assert round(model["zeroed"][0] - model["zeroed"][1]) == 4  # the smallest gain, so the promise starts here


def test_the_drift_gets_the_models_numbers(sent, model):
    drift = sent["drift"]
    assert drift["counted_percent"] == pytest.approx(model["counted"])
    assert drift["checked_percent"] == pytest.approx(model["checked"])
    assert drift["percent_per_hour"] * drift["hours"] == pytest.approx(model["counted"])


def test_counting_alone_is_never_the_better_one(model):
    """The first bars of the chart are lower than Smart correction's line, but only because the smaller
    errors, like the morning reset's, aren't drawn. With all of them it is worse from the first hour."""
    cell, sensors = load_cell(), load_sensors()
    for hour in (1, 2, 3):
        car = {**model["car"], "hours_between_resets": hour, "battery_used_between_resets": hour / 9}
        off = next(r for r in compare(sensors, car, cell, load_corrector_effect(), False) if r["name"] == SENSOR)
        assert off["reserve_percent"] > model["all_on"][SENSOR]["reserve_percent"]


def test_the_cards_get_the_models_numbers(sent, model):
    cards = sent["cards"]["cards"]
    assert {c["name"] for c in cards} == {s["name"] for s in load_sensors()}
    for c in cards:
        assert c["held_off"] == model["all_off"][c["name"]]["lost_km"]
        assert c["held_on"] == model["all_on"][c["name"]]["lost_km"]
        assert c["gained"][1] == model["all_on"][c["name"]]["km_gained"]


def test_your_car_starts_as_the_road(sent):
    for name in ("total_km", "held_off", "held_on", "sensor"):
        assert sent["yourcar"][name] == sent["road"][name]


def test_the_road_uses_the_sensor_we_recommend(model):
    assert SENSOR == model["best"]


def test_the_drawings_load_nothing_from_other_sites():
    for file in (HERE / "web").iterdir():
        assert "http" not in file.read_text(encoding="utf-8"), file.name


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
    """Start the app on a free port and stop it afterwards."""
    import socket
    import subprocess
    import sys
    import time
    import urllib.request
    with socket.socket() as s:
        s.bind(("localhost", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", APP, "--server.headless",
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
    page.wait_for_selector(".strip")
    return page


def road(page):
    """What the page shows now: both numbers, and where the teal ends (km along the road).

    All three are read in one go, because they change many times a second during the slide."""
    root = page.locator(".wrap", has=page.locator(".switch"))
    safe, held, end = root.evaluate("""r => [r.querySelector(".safe-km").textContent,
        r.querySelector(".held-km").textContent, [...r.querySelectorAll("svg.road")]
        .find(e => e.getBoundingClientRect().width).querySelector(".teal").getAttribute("stroke-dasharray")]""")
    return safe, held, float(end.split()[0])


def expected(model, held):
    back = round(held)
    return str(220 - back), str(back), pytest.approx(model["total"] - held)


@pytest.mark.parametrize("width", [1400, 390])
def test_numbers_and_road_match_the_model_and_slide_between(browser, address, model, width):
    page = open_road(browser, address, width)
    assert road(page) == expected(model, model["off"])
    page.locator(".switch").click()
    page.wait_for_timeout(300)
    ends = []
    for _ in range(10):  # look ten times on the way
        safe, held, end = road(page)
        assert int(safe) + int(held) == 220
        ends.append(end)
        page.wait_for_timeout(50)
    assert ends == sorted(ends) and len(set(ends)) > 3  # it really slides
    assert model["total"] - model["off"] < ends[0] < model["total"] - model["on"]
    page.wait_for_timeout(2000)
    assert road(page) == expected(model, model["on"])
    page.locator(".switch").click()
    page.wait_for_timeout(2200)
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
    assert f"Held back {round(model['on'])} km" in page.locator(".spoken").first.inner_text()
    page.keyboard.press("Enter")
    assert road(page) == expected(model, model["off"])


def test_flipping_twice_quickly_ends_at_the_right_place(browser, address, model):
    page = open_road(browser, address)
    page.locator(".switch").click()
    page.wait_for_timeout(300)
    page.locator(".switch").click()
    page.wait_for_timeout(2200)
    assert road(page) == expected(model, model["off"])


def test_hint_gain_and_details(browser, address, model):
    page = open_road(browser, address)
    assert page.locator(".try").is_visible() and page.locator(".gain").is_hidden()
    page.locator(".switch").click()
    assert page.locator(".try").is_hidden()
    page.locator(".gain button").wait_for()
    assert page.locator(".gain-text").inner_text() == "About 4 to 20 km more, with the same current sensor"
    assert page.locator("#gain-why").is_hidden()
    page.locator(".gain button").click()
    assert "estimate" in page.locator("#gain-why").inner_text()
    assert "perfect chip the gain is about 8 km" in page.locator("#gain-why").inner_text()
    assert "every morning, it is about 4 km" in page.locator("#gain-why").inner_text()
    page.locator(".know summary").click()
    assert "2.4 mV" in page.locator(".note-chip").inner_text()
    page.locator(".switch").click()
    assert page.locator(".try").is_hidden() and page.locator(".gain").is_hidden()


def test_phone_shows_the_number_between_switch_and_road(browser, address):
    page = open_road(browser, address, 390)
    tops = [page.locator(q).bounding_box()["y"] for q in (".switch", ".safe-km", "svg.road:visible")]
    assert tops == sorted(tops)
    road_box = page.locator("svg.road:visible").bounding_box()
    assert road_box["y"] + road_box["height"] < 844  # all of it on one phone screen


@pytest.mark.parametrize("width", [1400, 390])
def test_names_the_battery_without_a_tap(browser, address, width):
    """The result fails on other batteries and in the cold, so say which one this is."""
    page = open_road(browser, address, width)
    note = page.locator("svg.road:visible .battery")
    assert note.text_content() == "For the LG battery at 25 °C"
    # It sits on the road's picture and covers none of its other words.
    box, picture = note.bounding_box(), page.locator("svg.road:visible").bounding_box()
    assert picture["x"] <= box["x"] and box["x"] + box["width"] <= picture["x"] + picture["width"]
    assert box["y"] + box["height"] <= picture["y"] + picture["height"]
    for other in page.locator("svg.road:visible .lines text").all():
        o = other.bounding_box()
        assert (box["x"] + box["width"] <= o["x"] or o["x"] + o["width"] <= box["x"]
                or box["y"] + box["height"] <= o["y"] or o["y"] + o["height"] <= box["y"]), other.text_content()

    best = page.locator(".best")
    assert "On the LG battery at 25 °C, the choice barely matters" in best.inner_text()
    energy = page.get_by_role("slider", name="Energy")
    before = page.locator(".says.on").inner_text()
    energy.focus()
    page.keyboard.press("End")  # another car, still the same battery data
    page.wait_for_function("old => ![...document.querySelectorAll('*')].some(e => e.shadowRoot && "
                           "e.shadowRoot.querySelector('.says.on')?.innerText === old)", arg=before)
    assert "On the LG battery at 25 °C, the choice" in best.inner_text()


@pytest.mark.parametrize("width", [1400, 390])
def test_top_of_the_app_says_how_little_was_proven(browser, address, width):
    """In both switch positions, on the first screen, without a tap."""
    with open(HERE / "results" / "temperature_test.csv", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if (r["settings"], r["resistance"]) == ("own", "looked up")]
    new, seen = ([r for r in rows if (r["battery"] == "Panasonic 18650PF") == is_new] for is_new in (True, False))
    passed = [sum(r["result"] == "passed" for r in group) for group in (seen, new)]
    # "How we know" names the temperatures at which this battery passed.
    assert sorted(int(r["celsius"]) for r in seen if (r["battery"], r["result"]) == ("LG HG2", "passed")) == [0, 10, 25, 40]
    assert passed[1] == 0  # "A new battery passed no test"

    page = open_road(browser, address, width)
    line = page.locator(".proof")
    for _ in ("off", "on"):
        assert line.inner_text().replace("\u00a0", " ") == (
            f"Passed {passed[0]} of 12 lab tests on two batteries, and {passed[1]} of 5 on a new one. "
            "Steady highway driving fooled it, and wasn't tested on this battery. See proof")
        box = line.bounding_box()
        assert box["y"] + box["height"] < 844
        page.locator(".switch").click()
        page.wait_for_timeout(2200)
    page.locator(".switch").click()
    page.locator(".gain button").wait_for()
    for part in (".gain button", ".explain"):  # still on the first phone screen
        words_end = page.locator(part).evaluate("""e => {
            const words = document.createRange(); words.selectNodeContents(e);
            return words.getBoundingClientRect().bottom; }""")
        assert words_end < 844, part
    page.locator(".proof a").click()
    page.wait_for_timeout(1200)
    assert 0 <= page.locator("h2#proof").bounding_box()["y"] < 300


def test_play_button_and_cards(browser, address, model):
    page = open_road(browser, address)
    # Before play it shows the whole day. At hour 1 counting alone looks better, which is the wrong message.
    assert page.locator(".hour").inner_text() == "Hour 9 of 9"
    assert page.locator(".wrong").inner_text().startswith(f"{model['counted']:.1f}% wrong")
    note = page.locator(".note").inner_text()
    assert f"hold back {round(model['off'])} km with it off and {round(model['on'])} km with it on" in note
    page.locator(".play").click()
    assert page.locator(".hour").inner_text() == "Hour 1 of 9"
    page.get_by_text("Hour 9 of 9").wait_for(timeout=8000)
    assert page.locator(".wrong").inner_text().startswith(f"{model['counted']:.1f}% wrong")
    assert page.locator(".checked").inner_text().startswith(f"{model['checked']:.1f}% wrong")
    assert page.locator(".axis").inner_text() == "Hours of driving, for the LG battery at 25 °C"
    cards = page.locator("details[name=sensor]")
    assert cards.count() == 5
    for k in range(5):
        text = cards.nth(k).locator("summary").inner_text()
        name = next(n for n in model["all_on"] if n in text)
        assert f"{round(model['all_off'][name]['lost_km'])} km" in text
        assert f"{round(model['all_on'][name]['lost_km'])} km" in text
    cards.nth(1).locator("summary").click()
    assert cards.nth(1).get_by_text("it stops at 50 A").is_visible()
    cards.nth(2).locator("summary").click()
    assert cards.nth(2).get_by_text("Our pick because it is the best value").is_visible()
    gained = model["all_on"][SENSOR]
    assert cards.nth(2).get_by_text(f"about {round(gained['km_gained'])} km on the middle lab drive, and "
                                    f"{round(gained['gained_high'])} km on US06, the hardest").is_visible()
    # Counting alone, our pick is worse than having no sensor. Its card must say so.
    none = model["all_on"]["No current sensor"]["lost_km"]
    assert cards.nth(2).get_by_text(f"{round(model['off'])} km held back, not {round(none)} km").is_visible()
    badges = [cards.nth(k).locator(".badge").inner_text() for k in range(5)]
    assert badges == ["Best value, sold out", "Too small for this car", "Our pick, switch on", "Sold out", ""]
    squares = page.locator(".grid .cell")
    assert [squares.filter(has_text=mark).count() for mark in ("✓", "✕", "?", "no test")] == [7, 9, 1, 1]
    assert page.locator(".asks").inner_text().count("New battery") == 2  # both questions, answered apart
    assert not page.problems


# ---------- Found by the final review ----------

@pytest.mark.parametrize("width", [1400, 1180, 820, 390, 360])
def test_nothing_is_cut_off_or_covered(browser, address, width):
    page = open_road(browser, address, width)
    page.locator("details").nth(10).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    intro, bubble = page.locator(".intro").bounding_box(), page.locator(".try").bounding_box()
    words_end = page.locator(".intro").evaluate("""e => {
        const words = document.createRange(); words.selectNodeContents(e); return words.getBoundingClientRect().bottom; }""")
    assert bubble["y"] >= words_end - 1, intro
    assert page.locator(".proof a").evaluate("e => e.getClientRects().length") == 1  # the link is on one line
    faded = page.locator("[data-testid=stCaptionContainer]").evaluate_all("l => l.map(e => getComputedStyle(e).opacity)")
    assert set(faded) == {"1"}  # small print is as dark as the rest


def test_says_so_when_no_distance_is_safe(browser, address):
    page = open_road(browser, address)
    page.locator("summary", has_text="Advanced").click()
    box = page.get_by_label("Voltage reading is off by (mV) · sourced", exact=True).first
    box.fill("999")
    box.press("Enter")
    page.get_by_text("With errors this big, no distance is safe.").wait_for(timeout=8000)
    assert "barely matters" not in page.locator(".best").inner_text()


def test_an_off_toggle_can_be_seen(browser, address):
    page = open_road(browser, address)
    page.locator("summary", has_text="Full table").click()
    toggle = page.locator("[data-testid=stCheckbox]").last
    toggle.locator("label").click()  # off, with the pointer still on it: it used to turn cream on white
    page.wait_for_timeout(1500)
    track = toggle.locator("label > div").first
    assert track.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(110, 127, 130)"
