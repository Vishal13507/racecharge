// Shows safe and held-back road for the car set in the sliders.
export default function ({ parentElement: root, data }) {
  [data.held_off, data.held_on].forEach((held, k) => {
    const row = root.querySelectorAll(".row")[k];
    const km = wholeKm(data.total_km, held);
    const [safe, back] = row.querySelectorAll("i");
    safe.style.width = (100 * (data.total_km - held)) / data.total_km + "%";
    back.style.width = (100 * held) / data.total_km + "%";
    row.querySelector(".says").innerHTML = `<b>${km.safe} km</b> safe, <em>${km.held} km held back</em>`;
  });
  root.querySelector(".best").innerHTML = `<strong>Estimate</strong> with the ${data.sensor}. ` +
    (data.best ? `Best sensor to buy for this car: <strong>${data.best}</strong>.`
      : "None of the five sensors helps, was in stock and is big enough for this car.");
}
