"""Every number in the README and in the app's own words must match the final result files.

Each sentence with a result in it is written here again, with its numbers worked out from the
files. Whatever number is left over must be on the list of fixed facts (dates, sources, units).
So a result that is changed, or a new number that nobody checked, fails. Temperatures and rule numbers count too.
The two tables of the 17 tests are compared in test_wider.py, and the two sensor tables in test_range.py.
"""
import ast
import csv
import re

import numpy as np
import pytest

from battery_data import HERE, load_cell
from check_errors import check_rules
from range_model import (compare, load_car, load_corrector_effect, load_sensors, pack, sensor_limits,
                         worst_drive)
from sections import NEW_BATTERY
import rank_sensors

CAR, CELL, SENSORS, EFFECT = load_car(), load_cell(), load_sensors(), load_corrector_effect()
RESULTS = HERE / "results"


def read(name):
    with open(RESULTS / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def results(**want):
    """Rows of the final results, by default with the lookup and each case's own settings."""
    want = {"settings": "own", "resistance": "looked up", **want}
    return [r for r in read("temperature_test.csv") if all(r[k] == v for k, v in want.items())]


def low_high(values, digits=1):
    values = [float(v) for v in values]
    return f"{min(values):.{digits}f} to {max(values):.{digits}f}"


def size_at_end(scenario, method):
    """Average size of the error at the end of a test drive, as saved by check_errors.py."""
    return np.mean([abs(float(r["end"])) for r in read("step2_errors.csv")
                    if (r["scenario"], r["method"]) == (scenario, method)])


def count(rows, column, value):
    return sum(r[column] == value for r in rows)


def readme_sentences():
    """(sentence, with numbers from the files). Bold marks and line breaks are ignored."""
    on, off = ({r["name"]: r for r in compare(SENSORS, CAR, CELL, EFFECT, c)[1:]} for c in (True, False))
    lost_on, lost_off = ([r["lost_km"] for r in x.values()] for x in (on, off))
    km = round(pack(CAR, CELL)["km"])
    prices = sorted(s["price_usd"] for s in SENSORS)
    casr = next(s for s in SENSORS if s["name"] == "LEM CASR 50-NP")
    chip = CAR["converter_error_mv"] / casr["mv_per_amp"]
    own_part = sensor_limits(casr, {**CAR, "converter_error_mv": 0})[0]
    old = [r for r in results() if r["battery"] != NEW_BATTERY]
    new = results(battery=NEW_BATTERY)
    before = [r for r in results(resistance="fixed") if r["battery"] != NEW_BATTERY]
    kept = results(settings="kept 25 C")
    failed = [r for r in new if r["result"].startswith("failed")]
    row = {(r["battery"], int(r["celsius"])): r for r in old + new}
    speeds = (RESULTS / "corrector_speeds.txt").read_text()
    ivt_own_speed = re.search(r"IVT-S-100 .* ([\d.]+)\n", speeds)[1]
    apart_own_speed = re.search(r"Best to worst sensor: ([\d.]+) km", speeds)[1]
    worst = worst_drive(EFFECT)
    signed = [r for r in read("step2_errors.csv") if (r["scenario"], r["method"]) == ("nothing added", "both")]
    spread = max(lost_on) - min(lost_on)
    full = pack(CAR, CELL)["full_volts"]

    yield f"Five sensors from ${prices[0]:.0f} to ${prices[-1]:.0f} end up within {spread:.1f} km of each other"
    yield f"on a car with {km} km of battery range"
    yield f"the same five are {max(lost_off) - min(lost_off):.0f} km apart"
    passed = [count(x, "result", "passed") for x in (before, old, new)]
    yield f"from {passed[0]} to {passed[1]} passes out of {len(old)}"
    yield f"and it passed {passed[2]} of {len(new)}. The sensors"
    yield f"on this {full:.0f} V battery it must go"
    yield f"the assumed {CAR['peak_pack_amps']:.0f} A peak"
    yield f"I assumed it reads {CAR['converter_error_mv']} mV wrong"
    yield f"The {CAR['converter_error_mv']} mV is assumed"
    yield f"half of the CASR's {off[casr['name']]['lost_km']:.1f} km"
    yield f"the sensor's own error ({own_part:.3f} A), and not the converter's ({chip:.3f} A)"
    yield f"I changed {len(list(rank_sensors.what_ifs(CAR, CELL, EFFECT))) - 1} assumptions one at a time"

    yield f"and it passed {passed[2]} of {len(new)}. Four cases failed"
    yield f"Question 1: yes in {sum(r['sensors_about_the_same'] != 'no' for r in new)} of {len(new)}, but only 25 C"
    yield f"Question 2: yes in {count(new, 'beats_best_sensor_alone', 'yes')} of {len(new)}, at 0 C"
    yield f"{passed[1]} of {len(old)} pass now, and {passed[0]} did before"
    yield f"Question 1: yes in {count(old, 'sensors_about_the_same', 'yes')} of {len(old)}, the same as before"
    yield (f"Question 2: yes in {count(old, 'beats_best_sensor_alone', 'yes')} of {len(old)}. "
           f"It was {count(before, 'beats_best_sensor_alone', 'yes')} before")
    yield f"by {low_high(r['corrector_own_error'] for r in failed)}%"
    yield f"On US06 it reads {float(row['Samsung 30T', 10]['corrector_own_error']):.1f}% wrong"
    kept_old = [r for r in kept if r["battery"] != NEW_BATTERY]
    warm = [r for r in old if int(r["celsius"]) == 25]
    yield (f"passes {count(kept_old + warm, 'result', 'passed')} of {len(old)}, and "
           f"{count([r for r in kept if r not in kept_old], 'result', 'passed')} of {len(new)} on the Panasonic. "
           f"In the cold it is then up to {max(float(r['corrector_own_error']) for r in kept):.0f}% wrong")
    yield (f"The ${prices[0]:.0f} INA228 is never more than "
           f"{max(float(r['cheapest_behind_dearest_km']) for r in old + new + kept):.1f} km behind the "
           f"${prices[-1]:.0f} IVT-S")
    # Alone, the three sensors with a converter chip lose this much: the third lowest is their best.
    others = [r["lost_km"] for n, r in off.items() if "INA228" not in n and "IVT-S" not in n]
    ratio = [float(r["lost_alone_high"]) / max(others) for r in old + new]
    assert min(others) * min(ratio) > 23.5
    yield f"alone, they lose 24 to {max(float(r['lost_alone_high']) for r in old + new):.0f} km"
    yield f"rated limit ({low_high(r['tester_limit_percent'] for r in old + new)}% of charge"
    p25 = row[NEW_BATTERY, 25]
    # Only the IVT-S does better alone, by the gap between its two figures.
    assert int(p25["sensors_helped"]) == 4
    yield f"does better alone, by {float(p25['lost_low']) - float(p25['lost_alone_low']):.1f} km."
    yield f"the {CAR['reset_error_percent']}% morning reset error in car.csv"
    yield f"{passed[1] - 2} of {len(old)} instead of {passed[1]}"
    yield f"Both that {CAR['reset_error_percent']}% and the {CAR['capacity_error_percent']}% capacity error"

    # Which temperatures and rules did what.
    fixed = {(r["battery"], int(r["celsius"])): r for r in results(resistance="fixed")}

    def cold(cases):
        """[(battery, 0), (battery, -10)] in words: "0 and -10 C"."""
        degrees = sorted({c for _, c in cases}, reverse=True)
        return ", ".join(map(str, degrees[:-1])) + f" and {degrees[-1]} C" if len(degrees) > 1 else f"{degrees[0]} C"

    def of(group, test):
        return [c for c, r in row.items() if c[0] in group and test(c, r)]
    lg, samsung, panasonic = "LG HG2", "Samsung 30T", NEW_BATTERY
    change = {c: float(r["corrector_own_error"]) - float(fixed[c]["corrector_own_error"]) for c, r in row.items()}
    better, worse, same = (of([panasonic], lambda c, r: test(change[c])) for test in
                           (lambda x: x < -0.05, lambda x: x > 0.05, lambda x: abs(x) <= 0.05))
    yield (f"At {cold(better)} it did. At {cold(worse)} it made things a little worse. At {cold(same)} it changed nothing")
    yield f"yes in {count(new, 'beats_best_sensor_alone', 'yes')} of 5, at {cold(of([panasonic], lambda c, r: r['beats_best_sensor_alone'] == 'yes'))}."
    yield f"but only {cold(of([panasonic], lambda c, r: r['rule_2_long_day'] != ''))} had a long-day test"
    yield "this battery has a slow 19 hour test at 25 C only"
    highway = of([panasonic], lambda c, r: r["worst_drive"].startswith("HWF") and "failed" in r["result"])
    assert highway == [(panasonic, c) for c in (25, 10, -10, -20)] and all(row[c]["result"] == "failed (3)" for c in highway)
    yield "A steady highway drive fools it (Panasonic, rule 3). At 25, 10, -10 and -20 C the worst drive was the highway one"
    yield "all four would pass rule 3."
    hard = of([samsung], lambda c, r: r["worst_drive"] == "US06" and "3" in r["result"])
    yield f"still fools it on the Samsung at {cold(hard)} (rule 3)."
    slow = of([lg, samsung], lambda c, r: "2" in r["result"].partition("failed")[2])
    assert {float(row[c]["corrector_seconds"]) for c in slow} == {3600, 7200}
    yield f"(LG and Samsung at {cold(slow)}, rules 1 and 2). The voltage is a poor guide there, so the best setting takes 1 to 2 hours"
    warm_failures = [cold(of([b], lambda c, r: c[1] >= 0 and "failed" in r["result"])) for b in (panasonic, samsung)]
    yield f"The Panasonic fails at {warm_failures[0]}, and the Samsung at {warm_failures[1]}."
    thin = of([lg, samsung], lambda c, r: r["result"] == "passed"
              and "failed" in r["result_thermometer_low"] + r["result_thermometer_high"])
    assert {b for b, _ in thin} == {lg, samsung}
    yield f"If it is 2 C off, the passes at {cold(thin)} on both batteries can turn into failures"
    assert thin == of([lg, samsung], lambda c, r: r["result"] == "passed" and "failed" in r["result_95_in_100"])
    yield f"The passes at {cold(thin)} are thin: a looser reserve rule also turns both into failures"
    yield f"The two passes at {cold(thin)} also hang on one assumed number"
    yield f"A car that keeps its 25 C values"
    ranges = {round(float(r["range_km"])) for r in new}
    assert len(ranges) == len({r["capacity_ah"] for r in new}) == 1
    yield f"The Panasonic keeps its 25 C capacity, and a range of {ranges.pop()} km, at every temperature, because its only slow test is at 25 C"
    yield f"{CAR['seconds_per_reading']} s between readings"
    sure = [c for c, r in row.items() if r["helped_if_truth_off_low"] == r["helped_if_truth_off_high"]]
    yield f"rule 3 could change in every row except the Panasonic at {cold(sure)}."
    gap = {c: float(row[c]["lost_low"]) - float(row[c]["lost_alone_low"]) for c in highway}
    yield f"The Panasonic's failure at {cold([min(gap, key=gap.get)])} is close too: only the IVT-S"
    few = {c: int(row[c]["test_drives"]) for c in ((lg, 40), (samsung, 40))}
    assert sorted(int(r["test_drives"]) for r in old)[:2] == sorted(few.values()) == [2, 4]
    yield "LG at 40 C has only two usable test drives and Samsung at 40 C has four, so those passes"
    ranked = {}  # the what-ifs: which sensor came where, with the best method for each
    for line in (RESULTS / "step4_ranking.txt").read_text().split("order survive?")[1].splitlines():
        if " > " in line:
            ranked[line[:39].strip()] = re.findall(r"[\w-]+(?= >)|(?<=> )[\w-]+(?= +\|)", line)
    odd = {k: v for k, v in ranked.items() if v[0] != "INA228"}
    assert len(ranked) == 28 and list(odd) == ["corrector half as good      95 in 100"]
    assert list(odd.values())[0].index("INA228") == 2 and all(v[-1] == "IVT-S-100" for v in ranked.values())
    yield 'with the corrector half as good and the "95 in 100" rule it fell to third. The IVT-S was always last'

    rules = check_rules([{**r, **{k: float(r[k]) for k in ("rms", "worst", "end")}}
                         for r in read("step2_errors.csv")])
    assert len(rules) == 6 and all(ok for _, ok, _ in rules)
    yield "and all six passed"
    for words, scenario in (("Nothing", "nothing added"),
                            ("Current reads 50 mA per cell low", "current reads 50 mA low"),
                            ("Current reads 50 mA per cell high", "current reads 50 mA high"),
                            ("Starts 10% too low", "starts 10% too low"),
                            ("Starts 10% too high", "starts 10% too high")):
        yield (f"| {words} | {size_at_end(scenario, 'counter'):.2f}% | "
               f"{size_at_end(scenario, 'both'):.2f}% |")

    yield f"the IVT-S improves to {ivt_own_speed} lost km"
    yield f"the spread grows from {spread:.1f} to {apart_own_speed} km"
    yield f"instead of {worst['per_amp_offset']:.1f}, and the"
    yield f"instead of {worst['per_millivolt']:.2f}."
    assert worst["own"] == pytest.approx(max(float(r["worst"]) for r in signed), abs=1e-3)
    yield f"The biggest one ({worst['own']:.2f}%) is reading too low"
    yield f"({CAR['converter_error_mv']} mV), morning reset error ({CAR['reset_error_percent']}%)"


# Numbers that need the battery drives themselves are worked out and compared with these same words in
# test_drives.py and test_wider.py.
FROM_THE_DRIVES = [
    "504,272 test samples", "could shift it by 3.0 to 6.4% over a drive",
    "On a 19 hour discharge a steady sensor error hurt 5.5% per amp", "voltmeter 0.24% per mV",
    "The biggest reading too high is 1.50%", "draws 2.7 A per cell on average",
    "all 17 cases gave between 0.1% of charge more and 0.8% less, and 1.4% less for the Panasonic at -20 C",
    "could bring it down to 1.4%, and then both turn into failures",
    "would then be yes in 6 of 12 instead of 8, because LG at -20 C and Samsung at -10 C flip too",
    "the corrector read too low near the end at 25 and 10 C, and too high at -10 and -20 C",
    "a hair too small in two cases (LG at 0 C, Samsung at 10 C)",
    "at -20 C the drives stop at 36 to 38% charge on the LG, 14% on the Samsung and 42% on the Panasonic",
]

# Numbers that are not results: names, dates, sources, rules, units and how things were done.
FIXED = r"""
INA228|ACS772LCB-050B|ACS772|CASR 50-NP|LA 55-P|IVT-S-100|0\.5 mOhm|HG2|18650HG2|18650PF|INR21700|30T|US06|LA92|C/20
|Mixed\d( to Mixed\d)?|Sunswift IV|May 2027|25 Dec(ember)? 2026|step\d_\w+|inputs only allow 85 V|stops at 50 A
|2 steps of a common 12-bit, 5 V chip|"95 in 100"|https?://\S+|CC BY 4\.0|LG( HG2)? (battery|cell) at 25 C|LG at every temperature but 25 C|\(LG HG2 at 25 C\)|nothing hotter than 40 C|sensor box is assumed to be at 45 C
|only checked as an extra \(2 C off\)
|less than 1% of the range|under 1% of the range
|\(about 2 km\)|has 19 hours to build up|[:?] Rules 1 and 2\.|stricter than rule 3|Rule 3 does\. If|Question \d
|1 to 2 hours|same 0\.1% as the others|not that the charge is right to 1%
|tested with 3\.13|250 MB|5 to 8 minutes|cards and bars show whole km\. The road's two numbers are rounded so that they add up to 220
|This car needs about 1\.0 A at 80 km/h|the 220 km road with its Smart correction
|assumed 50 ohm|64-bit|32 bits|Chromium 158, Firefox 136 and WebKitGTK 2\.52|\(20\d\d\)|3Ah|V[12],|10\.17632/\S+
|2025 World Solar|11 MJ|1050 Wh in an hour at 80 km/h|found 16 problems|\d+%? too (low|high)|^\s*\d\.
"""


def plain(text):
    """The README without bold marks, code marks, line breaks and links' addresses."""
    return " ".join(re.sub(r"\]\([^)]*\)", "]", text).replace("**", "").replace("`", "").replace("*", "").split())


def leftover_numbers(text, sentences):
    """Every number in the text that is in no checked sentence and is not a fixed fact."""
    for sentence in sentences:
        text = re.sub(re.escape(sentence), " # ", text, flags=re.I)
    text = re.sub(FIXED.strip().replace("\n", ""), " # ", text)
    return [text[max(0, m.start() - 40):m.end() + 25] for m in re.finditer(r"\d[\d.,]*", text)]


def test_every_number_in_the_readme_matches_the_results():
    text = (HERE / "README.md").read_text(encoding="utf-8")
    # The four big tables have tests of their own.
    lines, skipping = [], False
    for line in text.splitlines():
        if line.startswith("|") and any(w in line for w in ("Km per $", "Perfect converter", "Km apart, with corrector")):
            skipping = True
        skipping = skipping and line.startswith("|")
        if not skipping:
            lines.append(re.sub(r"^\d\. ", "", line))  # a list's own numbers
    left = plain("\n".join(lines))
    sentences = [plain(x) for x in [*readme_sentences(), *FROM_THE_DRIVES]]
    for sentence in sentences:
        assert sentence.lower() in left.lower(), f"The README should say: {sentence}"
    unchecked = leftover_numbers(left, sentences)
    assert not unchecked, "Numbers nobody checked:\n" + "\n".join(unchecked)


# ---------- The app ----------

def app_words():
    """The words written into the app itself. Numbers that Python sends to the drawings have tests of their own."""
    pages = [(HERE / "web" / f"{n}.html").read_text(encoding="utf-8") for n in ("road", "drift", "cards", "yourcar", "proof")]
    pages = [re.sub(r"<!--.*?-->|<svg.*?</svg>|<[^>]+>", " ", p, flags=re.S) for p in pages]
    source = (HERE / "app.py").read_text(encoding="utf-8")
    limits = re.search(r'LIMITS = """(.*?)"""', source, re.S)[1]
    captions = " ".join(re.findall(r'"([^"\n]*)"', source[source.index("def heading"):]))
    # Sentences inside the drawings' code: quoted text with spaces, without its ${...} parts and drawing commands.
    scripts = "\n".join((HERE / "web" / f"{n}.js").read_text(encoding="utf-8") for n in ("road", "drift", "cards", "yourcar", "proof"))
    scripts = re.sub(r"^\s*//.*$|<svg.*?</svg>|<[^<>]*>|path: \"[^\"]*\"", " ", scripts, flags=re.M)
    quoted = re.findall(r"`([^`]*)`|\"([^\"\n]*)\"", scripts)
    quoted = [re.sub(r"\$\{[^}]*\}", " # ", a or b) for a, b in quoted]
    quoted = [q for q in quoted if re.search(r"[A-Za-z]{2,} \S| [a-z]{2,}", q) and "translate(" not in q]
    # The words on the road's picture, and the notes that sections.py writes.
    on_the_road = re.findall(r'class="battery"[^>]*>([^<]*)<', (HERE / "web" / "road.html").read_text(encoding="utf-8"))
    assert on_the_road == ["For the LG battery at 25 °C"] * 2
    # Every text in sections.py, except the notes to programmers under each def.
    code = list(ast.walk(ast.parse((HERE / "sections.py").read_text(encoding="utf-8"))))
    docs = {ast.get_docstring(n, clean=False) for n in code if isinstance(n, (ast.Module, ast.FunctionDef))}
    notes = [n.value for n in code if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value not in docs]
    return plain(" ".join(pages + [limits, captions] + quoted + notes).replace("&nbsp;", " ").replace("−", "-"))


def test_every_number_in_the_apps_own_words_matches_the_results():
    rows, new = results(battery="LG HG2"), results(battery=NEW_BATTERY)
    passed, failed = (sorted(int(r["celsius"]) for r in rows if r["result"].startswith(x)) for x in ("passed", "failed"))
    assert passed == [0, 10, 25, 40] and failed == [-20, -10]
    assert not any(r["result"] == "passed" for r in results() if int(r["celsius"]) in (-10, -20))
    assert count(new, "result", "passed") == 0
    # At four of the new battery's five temperatures it fails, and without the highway drive it would not.
    fooled = [r for r in new if r["result"].startswith("failed") and r["rule_3_without_highway"] == "True"]
    assert (len(fooled), len(new)) == (4, 5)
    lost = [r["lost_km"] for r in compare(SENSORS, CAR, CELL, EFFECT)[1:]]
    assert max(lost) - min(lost) < 1
    sentences = ["this battery passed at 0, 10, 25 and 40 °C, and failed at -10 and -20 °C. A new battery passed no test.",
                 "at -10 and -20 °C no battery passed. The passes at 0 °C are close calls",
                 "a battery thermometer that is 2 °C off", "at four of its five temperatures",
                 "all five end up less than 1 km apart", "The first 12 tests",
                 "For the LG battery at 25 °C", "for the LG battery at 25 °C", "on the LG battery at 25 °C",
                 "use the LG battery at 25 °C", "one LG HG2 battery cell at 25 °C", "the middle of the 7 drives"]
    words = app_words()
    for sentence in sentences[:6] + sentences[-3:]:
        assert sentence in words, f"The app should say: {sentence}"
    extra = (r"height: \.5rem|utf-8|McMaster University, 20\d\d|Wisconsin-Madison, 2018|u00a0|/ 1000:\.1f|2 2 0 # 0|100% # %|"
             r"%?\.\d+f|height: 1\.5rem|k \+ 1|The app uses the 25 °C tests|degrees above 25|Below 0|Above 0|Failed \(1\), \(2\), \(3\)|19-hour|Question 2|\d\. (Beats|Sensors)|95 (in|of) 100")
    left = leftover_numbers(re.sub(extra, " ", words), sentences)
    assert not left, "Numbers nobody checked:\n" + "\n".join(left)
