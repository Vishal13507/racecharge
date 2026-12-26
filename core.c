/* RaceCharge core in C, small enough for a microcontroller: no memory allocation.
 *
 * current  amps, POSITIVE = charge leaving the cell (discharge)
 * charge   a fraction of a full cell: 1.0 = full, 0.0 = empty
 * celsius  the temperature of the cell itself, not of the air
 *
 * Missing readings (nan), same rule as core.py:
 *   no amps or no time        keep the last estimate for this step
 *   no volts or temperature   count the amps, but skip the corrector
 */
#include <math.h>  /* only for isfinite */
#include "core.h"

/* Find the answer for a reading in a small table (straight lines between points).
 * The lowest reading comes first. Past either end, use the answer at that end. */
double look_up(double reading, const double *answers, const double *readings, int size)
{
    if (reading <= readings[0])
        return answers[0];
    for (int k = 0; k < size - 1; k++) {
        if (reading <= readings[k + 1])
            return answers[k] + (answers[k + 1] - answers[k]) * (reading - readings[k])
                                / (readings[k + 1] - readings[k]);
    }
    return answers[size - 1];
}

/* Move the charge estimate forward by one time step of dt seconds. */
double update_charge(double charge, double amps, double volts, double celsius, double dt,
                     const Cell *cell, int use_corrector)
{
    if (!isfinite(amps) || !isfinite(dt))
        return charge;

    /* 1. Charge counter: amps x hours = the amp-hours that just left the cell. */
    charge = charge - amps * dt / 3600.0 / cell->capacity_ah;

    /* A missing temperature (nan) fails both comparisons, so it is skipped too. */
    if (use_corrector && isfinite(volts) && celsius >= COLDEST && celsius <= HOTTEST) {
        /* 2. A cold cell has more resistance, so look it up for the temperature right now. */
        double resistance = look_up(celsius, cell->resistance_ohm, cell->resistance_celsius,
                                    cell->resistance_size);

        /* 3. Add back the voltage lost in that resistance, then look up the charge. */
        double rest_volts = volts + amps * resistance;
        double voltage_charge = look_up(rest_volts, cell->rest_charge, cell->rest_volts,
                                        cell->rest_size);

        /* 4. Nudge the counter a tiny bit toward the voltage's answer.
         *    After a long gap, never move more than all the way there. */
        double step = dt / cell->corrector_seconds;
        if (step > 1.0)
            step = 1.0;
        charge = charge + (voltage_charge - charge) * step;
    }

    /* A cell can't be under empty or over full. */
    if (charge < 0.0)
        return 0.0;
    if (charge > 1.0)
        return 1.0;
    return charge;
}

/* Estimate charge at every sample of a drive. history must have room for n numbers.
 * A missing start charge (nan) stays missing. */
void run_cycle(int n, const double *times, const double *amps, const double *volts,
               const double *celsius, double start_charge, const Cell *cell, int use_corrector,
               double *history)
{
    if (n <= 0)
        return;
    double charge = start_charge;
    history[0] = charge;
    for (int k = 1; k < n; k++) {
        double dt = times[k] - times[k - 1];
        charge = update_charge(charge, amps[k], volts[k], celsius[k], dt, cell, use_corrector);
        history[k] = charge;
    }
}
