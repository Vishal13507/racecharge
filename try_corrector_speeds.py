"""Does the sensor matter more if each one gets its own best corrector speed?

One speed (600 s) was chosen for all sensors. Here each sensor picks its best speed on the SETUP
drives, and the lost km are then measured on the TEST drives. Takes about a minute.
The table is saved in results/corrector_speeds.txt.
"""
from battery_data import HERE, SETUP, load_cell
from corrector_effect import measure_all
from range_model import compare, load_car, load_sensors

SPEEDS = [600, 900, 1800, 3600, 7200, 14400]  # seconds


def main():
    car, cell, sensors = load_car(), load_cell(), load_sensors()
    setup, test = {}, {}
    for s in SPEEDS:
        changed = {**cell, "corrector_seconds": s}
        setup[s] = compare(sensors, car, cell, measure_all(SETUP, changed))[1:]
        test[s] = compare(sensors, car, cell, measure_all(cell=changed))[1:]
    lost = []
    lines = [f"{'':30}{'best speed':>12}{'lost km at 600 s':>18}{'lost km then':>14}"]
    for k, sensor in enumerate(sensors):
        best = min(SPEEDS, key=lambda s: setup[s][k]["lost_km"])
        lost.append(test[best][k]["lost_km"])
        lines.append(f"{sensor['name']:30}{best:>10} s{test[600][k]['lost_km']:18.1f}{lost[-1]:14.1f}")
    return lines + [f"Best to worst sensor: {max(lost) - min(lost):.1f} km apart"]


if __name__ == "__main__":
    text = "\n".join(main())
    print(text)
    (HERE / "results" / "corrector_speeds.txt").write_text(text + "\n")
