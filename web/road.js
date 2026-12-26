// Draws the road and slides it between two results from range_model.py.
// Nothing is worked out here except: safe distance = total - held back, and rounding.
const SLIDE_MS = 1600;
const ROADS = {  // the road's path and width, the car's size, and the height of the "Held back" post
  wide: { path: "M34 246C170 198 300 206 430 242S690 294 820 248 1000 222 1090 240", width: 46, car: 1.15, post: 80 },
  tall: { path: "M34 34H290A43 43 0 0 1 290 120H92A59 59 0 0 0 92 238H336", width: 32, car: 0.74, post: 43 },
};
const EXPLAIN = {
  false: "The gauge only counts electricity in and out, so small errors add up.",
  true: "The gauge also checks battery temperature and voltage, its electrical pressure.",
};

export default function ({ parentElement: root, data }) {
  const $ = (q) => root.querySelector(q);
  const button = $(".switch");
  const total = data.total_km;
  const heldFor = (on) => (on ? data.held_on : data.held_off);

  // Build each road once. pathLength makes 1 unit along the road equal 1 km.
  const roads = Object.entries(ROADS).map(([name, { path, width, car, post }]) => {
    const svg = $("svg." + name);
    const line = (cls, color, w, extra = "") => `<path class="${cls}" d="${path}" fill="none" ` +
      `pathLength="${total}" stroke="${color}" stroke-width="${w}" ${extra}/>`;
    svg.querySelector(".lines").innerHTML =
      line("edge", "#21363A", width + 6) +
      line("coral", "#E8705A", width) +
      line("stripes", "#FFF1E4", width, 'stroke-dasharray="1.1 1.4"') +
      line("teal", "#0F7C75", width) +
      line("shine", "#FFC94D", width) +
      line("lane", "#FFFFFF", 3) +
      `<g class="marks"></g><g class="callout"></g>`;
    const copy = $("#car").cloneNode(true);
    copy.removeAttribute("id");
    svg.querySelector(".lines").append(copy);

    const teal = svg.querySelector(".teal");
    const at = (k) => teal.getPointAtLength((teal.getTotalLength() * k) / total);
    // Distance marks: under the road, or to its right where the road runs up and down.
    svg.querySelector(".marks").innerHTML = [0, 50, 100, 150, 200].map((k) => {
      const p = at(k), q = at(k + 1), steep = Math.abs(q.y - p.y) > Math.abs(q.x - p.x);
      const x = p.x + (steep ? width / 2 + 24 : 0), y = p.y + (steep ? 5 : width / 2 + 22);
      return `<text x="${x}" y="${y}" text-anchor="middle">${k}</text>`;
    }).join("") + `<text x="${at(total).x}" y="${at(total).y + width / 2 + 22}" text-anchor="end">` +
      `${Math.round(total)} km<tspan x="${at(total).x}" dy="17" class="small">empty</tspan></text>`;
    return { svg, at, teal, copy, car, width, post };
  });

  // speed: 0 when the car stands still, 1 at its fastest.
  function draw(held, speed = 0) {
    const safe = total - held;
    const start = total - data.held_off;
    for (const r of roads) {
      const part = (cls) => r.svg.querySelector("." + cls);
      part("teal").setAttribute("stroke-dasharray", `${safe} ${total}`);
      let dashes = "";
      for (let k = 0; k + 4 < safe; k += 4) dashes += "2 2 ";
      part("lane").setAttribute("stroke-dasharray", dashes + `0 ${total}`);
      // Newly gained road glows yellow while the car moves over it.
      part("shine").setAttribute("stroke-dasharray", `0 ${start} ${Math.max(0, safe - start)} ${total}`);
      part("shine").setAttribute("opacity", Math.min(1, 3 * speed));
      // The car's nose sits exactly where the safe distance ends. It bounces a little on the way.
      const nose = r.at(safe), tail = r.at(safe - 20);
      const angle = (Math.atan2(nose.y - tail.y, nose.x - tail.x) * 180) / Math.PI;
      const bounce = 4 * speed * Math.abs(Math.sin(safe * 1.2));
      r.copy.setAttribute("transform",
        `translate(${nose.x} ${nose.y + 4 - bounce}) rotate(${angle}) scale(${r.car})`);
      r.copy.querySelector(".rush").setAttribute("opacity", speed);
      for (const wheel of r.copy.querySelectorAll(".wheel"))
        wheel.setAttribute("transform", wheel.getAttribute("transform").replace(/\).*/, `) rotate(${safe * 60})`));
      const mid = r.at(safe + held / 2), top = mid.y - r.width / 2;
      part("callout").innerHTML =
        `<path d="M${mid.x} ${top - 3}V${top - r.post}" stroke="#A83A26" stroke-width="2.5"/>` +
        `<text x="${Math.min(mid.x, r.at(total).x - 24)}" y="${top - r.post - 7}" text-anchor="middle">Held back</text>`;
    }
    const km = wholeKm(total, held);
    $(".safe-km").textContent = km.safe;
    $(".held-km").textContent = km.held;
    root.held = held;
  }

  function settle(on) {  // the ends of the slide are the model's exact figures
    draw(heldFor(on));
    const km = wholeKm(total, heldFor(on));
    $(".spoken").textContent = `Safe distance ${km.safe} km. Held back ${km.held} km. For the LG battery at 25 °C.`;
    $(".gain").hidden = !on;
  }

  function flip(on) {
    button.setAttribute("aria-checked", on);
    $(".word").textContent = on ? "ON" : "OFF";
    $(".explain").textContent = EXPLAIN[on];
    cancelAnimationFrame(root.frame);
    if (root.held === undefined || calm()) return settle(on);
    if (!on) $(".gain").hidden = true;
    const from = root.held, start = performance.now();
    const step = (now) => {
      const t = Math.min(1, Math.max(0, now - start) / SLIDE_MS);
      if (t === 1) return settle(on);
      const eased = t * t * (3 - 2 * t);  // slow, fast, slow
      draw(from + (heldFor(on) - from) * eased, on ? 4 * t * (1 - t) : 0);
      root.frame = requestAnimationFrame(step);
    };
    root.frame = requestAnimationFrame(step);
  }

  // The gain, and how much of it leans on the assumed converter chip.
  const gain = Math.round(data.held_off - data.held_on);
  const gainPerfect = Math.round(data.held_off_perfect_chip - data.held_on_perfect_chip);
  const gainZeroed = Math.round(data.held_off_zeroed - data.held_on_zeroed);
  const why = $("#gain-why"), more = $(".gain button");
  $(".gain-text").textContent = `About ${gainZeroed} to ${gain} km more, with the same current sensor`;
  why.textContent = `This is an estimate, for the LG battery at 25 °C. The ${gain} km assumes that the converter chip, which turns the sensor's ` +
    `signal into a number, reads a little wrong. With a perfect chip the gain is about ${gainPerfect} km. If the driver zeroes the sensor ` +
    `every morning, it is about ${gainZeroed} km. The car also needs a thermometer on the battery.`;
  more.onclick = () => {
    why.hidden = !why.hidden;
    more.setAttribute("aria-expanded", !why.hidden);
  };

  $(".passed").textContent = `Passed ${data.seen.passed} of ${data.seen.tests} lab tests on two batteries, ` +
    `and ${data.new.passed}\u00a0of\u00a0${data.new.tests} on a new one.`;
  $(".note-sensor").textContent = `the ${data.sensor}, a $${data.price.toFixed(2)} current sensor. ` +
    "It measures the electricity going in and out of the battery.";
  $(".note-chip").textContent = `some car numbers, and a converter chip that reads ${data.converter_mv} mV wrong. ` +
    `A perfect chip would hold back ${Math.round(data.held_off_perfect_chip)} km, not ${Math.round(data.held_off)}, with the switch off.`;

  button.onclick = () => {
    $(".try").hidden = true;  // the hint has done its job
    flip(button.getAttribute("aria-checked") !== "true");
  };
  flip(button.getAttribute("aria-checked") === "true");
  return () => cancelAnimationFrame(root.frame);
}
