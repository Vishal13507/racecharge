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
  const matters = data.apart_km < 0.01 * data.total_km ? "barely matters" : "still matters";
  root.querySelector(".best").innerHTML = `<strong>Estimate</strong> with the ${data.sensor}. ` +
    (data.best ? `Best sensor to buy, with the switch on: <strong>${data.best}</strong>, the best value in stock that is big enough. `
      : "None of the five sensors is worth buying, in stock and big enough for this car. ") +
    (data.held_on >= data.total_km ? "With errors this big, no distance is safe."
      : `On the LG battery at 25 °C, the choice ${matters} with the switch on: the best and worst of the five are ${data.apart_km.toFixed(1)} km apart.`);
}
