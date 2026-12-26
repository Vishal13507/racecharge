// Draws one card per sensor. Tapping a card opens its details.
const PICTURES = { "Hall chip": "Hall", "Shunt + chip": "Shunt", "Shunt module, CAN": "box" };  // others: ring

export default function ({ parentElement: root, data }) {
  const longest = Math.max(...data.cards.map((c) => c.held_off));
  const bar = (word, km) => `<div class="km"><span>${word}</span><i class="striped" style="width:${(100 * km) / longest}%"></i>${Math.round(km)} km</div>`;
  const links = (word, urls) => urls.map((u, k) =>
    `<a href="${u}" target="_blank" rel="noopener">${word}${urls.length > 1 ? " " + (k + 1) : ""}</a>`).join(", ");

  root.querySelector(".cards").innerHTML = data.cards.map((c) => `
    <details name="sensor">
      <summary>
        <svg viewBox="0 0 96 64" aria-hidden="true">${root.getElementById(PICTURES[c.kind] || "ring").outerHTML.replace(/ id="\w+"/, "")}</svg>
        <p class="badge">${c.badge ? `<span>${c.badge}</span>` : ""}</p>
        <p class="title">${c.name}</p>
        <p class="price">$${c.price.toFixed(2)}</p>
        <div aria-label="Held back: ${Math.round(c.held_off)} km with the switch off, ${Math.round(c.held_on)} km with it on">
          ${bar("Off", c.held_off)}${bar("On", c.held_on)}</div>
        <span class="tap">Details</span>
      </summary>
      <div class="body">
        <p>${c.what}</p>
        <p>With Smart correction on, having this sensor instead of no sensor at all saves about ${Math.round(c.gained[1])} km on the middle lab drive, and ${Math.round(c.gained[2])} km on US06, the hardest.</p>
        ${c.notes.map((n) => `<p>${n}</p>`).join("")}
        <p>Price read ${c.date}. ${links("Price", c.prices)}, ${links("Datasheet", c.datasheets)}</p>
      </div>
    </details>`).join("");
}
