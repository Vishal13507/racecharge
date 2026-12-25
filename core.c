/* RaceCharge core in C, small enough for a microcontroller: no memory allocation.
 *
 * current  amps, POSITIVE = charge leaving the cell (discharge)
 * charge   a fraction of a full cell: 1.0 = full, 0.0 = empty
 *
 * Missing readings (nan), same rule as core.py:
 *   no amps   keep the last estimate for this step
 *   no volts  count the amps, but skip the corrector
 */
#include <math.h>  /* only for isfinite */
#include "core.h"

/* Look up charge from the voltage of a rested cell (straight lines between points). */
double rest_voltage_to_charge(double volts, const Cell *cell)
{
    const double *c = cell->table_charge;
    const double *v = cell->table_volts;
    int last = cell->table_size - 1;

    if (volts <= v[0])
        return c[0];
    for (int k = 0; k < last; k++) {
        if (volts <= v[k + 1])
            return c[k] + (c[k + 1] - c[k]) * (volts - v[k]) / (v[k + 1] - v[k]);
    }
    return c[last];
}

/* Move the charge estimate forward by one time step of dt seconds. */
double update_charge(double charge, double amps, double volts, double dt,
                     const Cell *cell, int use_corrector)
{
    if (!isfinite(amps))
        return charge;

    /* 1. Charge counter: amps x hours = the amp-hours that just left the cell. */
    charge = charge - amps * dt / 3600.0 / cell->capacity_ah;

    if (use_corrector && isfinite(volts)) {
        /* 2. Add back the voltage lost in the cell's resistance. */
        double rest_volts = volts + amps * cell->resistance_ohm;
        double voltage_charge = rest_voltage_to_charge(rest_volts, cell);

        /* 3. Nudge the counter a tiny bit toward the voltage's answer.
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

/* Estimate charge at every sample of a drive. history must have room for n numbers. */
void run_cycle(int n, const double *times, const double *amps, const double *volts,
               double start_charge, const Cell *cell, int use_corrector, double *history)
{
    if (n <= 0)
        return;
    double charge = start_charge;
    history[0] = charge;
    for (int k = 1; k < n; k++) {
        double dt = times[k] - times[k - 1];
        charge = update_charge(charge, amps[k], volts[k], dt, cell, use_corrector);
        history[k] = charge;
    }
}
