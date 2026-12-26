/* RaceCharge core in C. Same steps as core.py. See that file for the full story. */
#ifndef RACECHARGE_CORE_H
#define RACECHARGE_CORE_H

/* A cell can't be outside this, so the thermometer must be broken. */
#define COLDEST -40.0
#define HOTTEST 80.0

/* One cell's settings. */
typedef struct {
    double capacity_ah;
    double corrector_seconds;
    int rest_size;                    /* rested volts -> charge, from empty to full */
    const double *rest_charge;        /* 0.0 = empty ... 1.0 = full */
    const double *rest_volts;
    int resistance_size;              /* cell temperature -> resistance, coldest first */
    const double *resistance_ohm;
    const double *resistance_celsius;
} Cell;

double look_up(double reading, const double *answers, const double *readings, int size);

double update_charge(double charge, double amps, double volts, double celsius, double dt,
                     const Cell *cell, int use_corrector);

void run_cycle(int n, const double *times, const double *amps, const double *volts,
               const double *celsius, double start_charge, const Cell *cell, int use_corrector,
               double *history);

#endif
