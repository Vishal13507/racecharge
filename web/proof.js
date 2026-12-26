// A pass or fail square for each battery and temperature, read from results/wider_test.csv.
export default function ({ parentElement: root, data }) {
  const degrees = data.celsius.map((c) => `<span class="head" role="columnheader">${String(c).replace("-", "−")}&nbsp;°C</span>`);
  root.querySelector(".grid").innerHTML =
    `<div role="row"><span class="corner" role="columnheader"></span>${degrees.join("")}</div>` +
    data.batteries.map((b) => `<div role="row"><p class="name" role="rowheader">${b.name} <small>${b.note}</small></p>` +
      b.holds.map((ok) => ok ? '<span class="cell solid" role="cell" aria-label="Passed">✓</span>'
        : '<span class="cell striped" role="cell" aria-label="Failed"><b>✕</b></span>').join("") + "</div>").join("");
}
