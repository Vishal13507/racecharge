// One square per battery and temperature, and two questions. Read from results/temperature_test.csv.
const SQUARES = {  // result: [class, what is drawn, what is read aloud]
  passed: ["solid", "✓", "Passed"],
  failed: ["striped", "<b>✕</b>", "Failed"],
  "not fully tested": ["partly", "?", "Not fully tested"],
  "no test": ["none", "no test", "No test"],
};

export default function ({ parentElement: root, data }) {
  const degrees = data.celsius.map((c) => `<span class="head" role="columnheader">${String(c).replace("-", "−")}&nbsp;°C</span>`);
  const square = (result) => {
    const [cls, mark, words] = SQUARES[result.startsWith("failed") ? "failed" : result];
    return `<span class="cell ${cls}" role="cell" aria-label="${words}">${mark}</span>`;
  };
  const rows = (group) => group.batteries.map((b) =>
    `<div role="row"><p class="name" role="rowheader">${b.name} <small>${b.note}</small></p>` +
    b.results.map(square).join("") + "</div>").join("");
  const title = (words, group) => `<div role="row"><p class="group" role="cell">${words}: passed ${group.passed}\u00a0of\u00a0${group.tests}</p></div>`;
  root.querySelector(".grid").innerHTML =
    `<div role="row"><span class="corner" role="columnheader"></span>${degrees.join("")}</div>` +
    title("Seen before we chose this method", data.seen) + rows(data.seen) + title("Never seen before: the fair test", data.new) + rows(data.new);

  const { seen, new: fresh } = data;
  const km = ([low, high]) => [...new Set([Math.round(low), Math.round(high)])].join(" to ");
  root.querySelector(".asks").innerHTML =
    `<div><dt>Are all five sensors about the same with it on?</dt>
      <dd>Seen before: yes in <b>${seen.same} of ${seen.tests}</b>.</dd>
      <dd>New battery: yes in <b>${fresh.same} of ${fresh.tests}</b>, but ${fresh.no_long_day} of them had no 19-hour test.</dd></div>
    <div><dt>Does even the worst sensor with it on beat the best one with it off?</dt>
      <dd>Seen before: yes in <b>${seen.beats} of ${seen.tests}</b>.</dd>
      <dd>New battery: yes in <b>${fresh.beats} of ${fresh.tests}</b>. With it on, ${km(fresh.worst_on)} km held back. The best sensor without it: ${km(fresh.best_off)} km.</dd></div>`;
}
