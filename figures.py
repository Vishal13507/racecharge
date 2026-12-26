"""Draw the pictures in results/: charge error over one drive, and lost km for each sensor."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from battery_data import HERE, load_cell, load_cycle
from range_model import compare, load_car, load_corrector_effect, load_sensors, pack
from scenarios import SCENARIOS, errors_percent

BLUE, ORANGE, INK, GRAY = "#257de0", "#f47230", "#191919", "#666666"
DRIVE = "Mixed8"  # the test drive where the corrector does worst, so nothing is flattered
PANELS = ["nothing added", "current reads 50 mA high", "starts 10% too high"]


def draw_errors():
    cell = load_cell()
    drive = load_cycle(DRIVE, cell["capacity_ah"])
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True, layout="constrained")
    for ax, name in zip(axes, PANELS):
        s = next(x for x in SCENARIOS if x["name"] == name)
        for use, color, label in ((False, BLUE, "Counter alone"),
                                  (True, ORANGE, "Counter + corrector")):
            e = errors_percent(drive, cell, s, use)
            hours = drive[0][-len(e):] / 3600
            ax.plot(hours[::50], e[::50], color=color, linewidth=2, label=label)
        ax.axhline(0, color=GRAY, linewidth=1)
        ax.set_title(name[0].upper() + name[1:], color=INK, fontsize=11, loc="left")
        ax.set_xlabel("Hours into the drive", color=GRAY)
        ax.tick_params(colors=GRAY)
        ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
        ax.spines[:].set_visible(False)
    axes[0].set_ylabel("Error, % of a full cell\n(above 0 = reads too full)", color=GRAY)
    axes[0].legend(frameon=False, labelcolor=INK, loc="upper left")
    fig.suptitle(f"Charge error on real test drive {DRIVE}", color=INK, x=0.01, ha="left")
    fig.savefig(HERE / "results" / "step2_errors.png", dpi=130)


def draw_lost_km():
    args = (load_sensors(), load_car(), load_cell(), load_corrector_effect())
    off, on = compare(*args, corrector=False), compare(*args, corrector=True)
    fig, ax = plt.subplots(figsize=(9, 4.6), layout="constrained")
    # "No sensor" always uses the corrector, so it has one bar only.
    for k, (a, b) in enumerate(zip(off, on)):
        bars = [(0, b, ORANGE)] if k == 0 else [(-0.19, a, BLUE), (0.19, b, ORANGE)]
        for shift, row, color in bars:
            ax.barh(k + shift, row["lost_km"], height=0.34, color=color)
            ax.text(row["lost_km"] + 0.4, k + shift, f"{row['lost_km']:.1f}", va="center",
                    color=INK, fontsize=9)
    ax.set_yticks(range(len(on)), [f"{r['name']}\n${r['price_usd']:.2f}" for r in on], color=INK)
    ax.invert_yaxis()
    ax.barh(0, 0, color=BLUE, label="Counter alone")
    ax.barh(0, 0, color=ORANGE, label="With corrector")
    ax.legend(frameon=False, labelcolor=INK, loc="upper right")
    ax.set_xlim(0, 1.12 * max(r["lost_km"] for r in off))
    ax.set_xlabel(f"km lost to the reserve, sized for the worst test drives, of one full battery ({pack(args[1], args[2])['km']:.0f} km)", color=GRAY)
    ax.tick_params(colors=GRAY, length=0)
    ax.grid(axis="x", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.set_title("With the corrector on, the sensor barely matters (LG HG2 at 25 C)", color=INK, loc="left")
    fig.savefig(HERE / "results" / "step4_lost_km.png", dpi=130)


def main():
    draw_errors()
    draw_lost_km()


if __name__ == "__main__":
    main()
