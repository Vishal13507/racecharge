// Plays a day of driving: the same small error joins the count every hour.
const HOUR_MS = 420;

export default function ({ parentElement: root, data }) {
  const $ = (q) => root.querySelector(q);
  const percent = (x) => x.toFixed(1) + "%";
  const top = data.counted_percent * 1.12;  // top of the chart, in % of a full battery
  const height = (x) => (100 * x) / top + "%";
  const last = data.hours;

  // One bar per hour. Its stripes are the hours stacked so far.
  $(".bars").innerHTML = Array(last).fill('<div class="bar"></div>').join("");
  const bars = [...root.querySelectorAll(".bar")];
  $(".flat").style.bottom = height(data.checked_percent);
  $(".checked").innerHTML = `${percent(data.checked_percent)} wrong<small>with Smart correction</small>`;
  bars.forEach((bar, k) => (bar.style.backgroundSize = `100% ${100 / (k + 1)}%`));

  function show(hour) {
    bars.forEach((bar, k) => (bar.style.height = k < hour ? height((k + 1) * data.percent_per_hour) : "0"));
    const wrong = hour === last ? data.counted_percent : hour * data.percent_per_hour;
    $(".hour").textContent = `Hour ${hour} of ${last}`;
    $(".wrong").innerHTML = `${percent(wrong)} wrong<small>counting alone</small>`;
    root.hour = hour;
  }

  function finish() {
    show(last);
    $(".label").textContent = "Play again";
    $(".spoken").textContent = `After ${last} hours, counting alone is ${percent(data.counted_percent)} wrong. ` +
      `With Smart correction it is about ${percent(data.checked_percent)}.`;
  }

  $(".play").onclick = () => {
    clearInterval(root.timer);
    if (calm()) return finish();
    let hour = 1;
    show(hour);
    root.timer = setInterval(() => {
      hour += 1;
      if (hour >= last) { clearInterval(root.timer); return finish(); }
      show(hour);
    }, HOUR_MS);
  };

  $(".chart").setAttribute("aria-label", `Gauge error by hour. Counting alone grows to ` +
    `${percent(data.counted_percent)} of a full battery. With Smart correction it stays near ${percent(data.checked_percent)}.`);
  $(".note").innerHTML = `<strong>Estimate</strong> for the ${data.sensor}, in % of a full battery. Its ` +
    `${data.offset_a.toFixed(2)} A error includes ${data.chip_a.toFixed(2)} A we assumed for the converter chip, which turns the sensor's signal into a number. ` +
    `Smart correction's ${percent(data.checked_percent)} is mostly its own error, and it doesn't grow. ` +
    `Smaller errors add to both and aren't drawn, so the first bars look better than they are. Together they hold back ${Math.round(data.held_off)} km with it off and ` +
    `${Math.round(data.held_on)} km with it on.`;
  show(root.hour || last);  // the whole day at first, so the error's growth is seen without pressing play
  return () => clearInterval(root.timer);
}
