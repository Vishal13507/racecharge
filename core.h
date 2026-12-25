/* RaceCharge core in C. Same steps as core.py. See that file for the full story. */
#ifndef RACECHARGE_CORE_H
#define RACECHARGE_CORE_H

/* One cell's settings. The rest table goes from empty to full. */
typedef struct {
    double capacity_ah;
    double resistance_ohm;
    double corrector_seconds;
    int table_size;
    const double *table_charge;  /* 0.0 = empty ... 1.0 = full */
    const double *table_volts;   /* rested volts at each of those charges */
} Cell;

double rest_voltage_to_charge(double volts, const Cell *cell);

double update_charge(double charge, double amps, double volts, double dt,
                     const Cell *cell, int use_corrector);

void run_cycle(int n, const double *times, const double *amps, const double *volts,
               double start_charge, const Cell *cell, int use_corrector, double *history);

#endif
