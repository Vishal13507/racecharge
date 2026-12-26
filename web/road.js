// Draws the road and slides it between two results from range_model.py.
// Nothing is worked out here except: safe distance = total - held back.
const SLIDE_MS = 1100;
const ROADS = {  // path of the road, its width, and the car's size, in drawing units
  wide: { path: "M34 246C170 198 300 206 430 242S690 294 820 248 1000 222 1090 240", width: 46, car: 1.15 },
  tall: { path: "M34 40H290A46 46 0 0 1 290 132H92A66 66 0 0 0 92 264H336", width: 32, car: 0.74 },
};
const EXPLAIN = {
  false: "The gauge only counts electricity in and out, so small errors add up.",
  true: "The gauge also checks voltage, the battery's electrical pressure, so errors stay small.",
};

export default function ({ parentElement: root, data }) {
  const $ = (q) => root.querySelector(q);
  const button = $(".switch");
  const total = data.total_km;
  const km = (x) => x.toFixed(1);
  const heldFor = (on) => (on ? data.held_on : data.held_off);

  // Build each road once. pathLength makes 1 unit along the road equal 1 km.
  const roads = Object.entries(ROADS).map(([name, { path, width, car }]) => {
    const svg = $("svg." + name);
    const line = (cls, color, w, extra = "") => `<path class="${cls}" d="${path}" fill="none" ` +
      `pathLength="${total}" stroke="${color}" stroke-width="${w}" ${extra}/>`;
    svg.querySelector(".lines").innerHTML =
      line("edge", "#21363A", width + 6) +
      line("coral", "#E8705A", width) +
      line("stripes", "#FFF1E4", width, 'stroke-dasharray="1.1 1.4"') +
      line("teal", "#0F7C75", width) +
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
    return { svg, at, teal, copy, car, width };
  });

  function draw(held) {
    const safe = total - held;
    for (const r of roads) {
      r.teal.setAttribute("stroke-dasharray", `${safe} ${total}`);
      let dashes = "";
      for (let k = 0; k + 4 < safe; k += 4) dashes += "2 2 ";
      r.svg.querySelector(".lane").setAttribute("stroke-dasharray", dashes + `0 ${total}`);
      // The car's nose sits exactly where the safe distance ends.
      const nose = r.at(safe), tail = r.at(safe - 20);
      const angle = (Math.atan2(nose.y - tail.y, nose.x - tail.x) * 180) / Math.PI;
      r.copy.setAttribute("transform", `translate(${nose.x} ${nose.y + 4}) rotate(${angle}) scale(${r.car})`);
      for (const wheel of r.copy.querySelectorAll(".wheel"))
        wheel.setAttribute("transform", wheel.getAttribute("transform").replace(/\).*/, `) rotate(${safe * 25})`));
      const mid = r.at(safe + held / 2), top = mid.y - r.width / 2;
      r.svg.querySelector(".callout").innerHTML =
        `<path d="M${mid.x} ${top - 3}V${top - 70 * r.car}" stroke="#A83A26" stroke-width="2.5"/>` +
        `<text x="${Math.min(mid.x, r.at(total).x - 24)}" y="${top - 70 * r.car - 7}" text-anchor="middle">Held back</text>`;
    }
    $(".safe-km").textContent = km(safe);
    $(".held-km").textContent = km(held);
    root.held = held;
  }

  function settle(on) {  // the ends of the slide are the model's exact figures
    draw(heldFor(on));
    $(".spoken").textContent = `Safe distance ${km(total - heldFor(on))} km. Held back ${km(heldFor(on))} km.`;
  }

  function flip(on) {
    button.setAttribute("aria-checked", on);
    $(".word").textContent = on ? "ON" : "OFF";
    $(".explain").textContent = EXPLAIN[on];
    cancelAnimationFrame(root.frame);
    if (root.held === undefined || matchMedia("(prefers-reduced-motion: reduce)").matches) return settle(on);
    const from = root.held, start = performance.now();
    const step = (now) => {
      const t = Math.min(1, Math.max(0, now - start) / SLIDE_MS);
      if (t === 1) return settle(on);
      const eased = t * t * (3 - 2 * t);  // slow, fast, slow
      draw(from + (heldFor(on) - from) * eased);
      root.frame = requestAnimationFrame(step);
    };
    root.frame = requestAnimationFrame(step);
  }

  $(".note-sensor").textContent = `${data.sensor}, $${data.price.toFixed(2)}. It measures the electricity ` +
    "going in and out of the battery.";
  $(".note-chip").textContent = `With the switch off, we assume the chip that turns the ` +
    `sensor's signal into a number is ${data.converter_mv} mV wrong. A perfect chip would hold back ${km(data.held_off_perfect_chip)} km, not ${km(data.held_off)}.`;

  button.onclick = () => flip(button.getAttribute("aria-checked") !== "true");
  flip(button.getAttribute("aria-checked") === "true");
  return () => cancelAnimationFrame(root.frame);
}
