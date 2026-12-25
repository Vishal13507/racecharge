"""Draw the step 2 picture: error over one test drive, counter alone against counter + corrector."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from battery_data import HERE, load_cell, load_cycle
from scenarios import SCENARIOS, errors_percent

BLUE, ORANGE, INK, GRAY = "#257de0", "#f47230", "#191919", "#666666"
DRIVE = "Mixed8"  # the test drive where the corrector does worst, so nothing is flattered
PANELS = ["nothing added", "current reads 50 mA high", "starts 10% too high"]


def main():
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
    (HERE / "results").mkdir(exist_ok=True)
    fig.savefig(HERE / "results" / "step2_errors.png", dpi=130)


if __name__ == "__main__":
    main()
