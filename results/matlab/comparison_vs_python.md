# MATLAB vs Python reference

Pass criterion: normalised max error of I_A and V_dev_V <= 0.001.
Errors are normalised by the reference signal's peak |value|.

| case | V_geo_V_max_err_norm | I_A_max_err_norm | I_A_nrmse | V_dev_V_max_err_norm | peak_current_A_rel_diff | pass |
|---|---|---|---|---|---|---|
| 10min_grounding_resistance_change | 4.23e-13 | 5.02e-07 | 3.98e-08 | 5.02e-07 | 1.87e-08 | PASS |
| 10min_neutral_blocking_capacitor | 4.23e-13 | 7.89e-06 | 7.68e-07 | 2.27e-08 | 8.80e-07 | PASS |
| 10min_neutral_resistor | 4.23e-13 | 5.61e-07 | 3.36e-08 | 5.61e-07 | 2.38e-07 | PASS |
| 10min_none | 4.23e-13 | 6.56e-07 | 4.36e-08 | 6.56e-07 | 6.56e-07 | PASS |
| 10min_series_line_capacitor | 4.23e-13 | 2.47e-05 | 3.97e-06 | 1.19e-08 | 2.18e-06 | PASS |
| 1h_grounding_resistance_change | 4.09e-13 | 9.23e-07 | 8.21e-08 | 9.23e-07 | 8.87e-07 | PASS |
| 1h_neutral_blocking_capacitor | 4.09e-13 | 5.61e-06 | 7.22e-07 | 1.53e-08 | 2.13e-06 | PASS |
| 1h_neutral_resistor | 4.09e-13 | 4.01e-07 | 2.41e-08 | 4.01e-07 | 2.10e-07 | PASS |
| 1h_none | 4.09e-13 | 2.87e-06 | 1.07e-07 | 2.87e-06 | 6.17e-07 | PASS |
| 1h_series_line_capacitor | 4.09e-13 | 2.65e-05 | 4.29e-06 | 1.24e-08 | 7.50e-07 | PASS |
| 6h_grounding_resistance_change | 4.06e-13 | 1.15e-06 | 6.66e-08 | 1.15e-06 | 1.11e-06 | PASS |
| 6h_neutral_blocking_capacitor | 4.06e-13 | 5.18e-06 | 6.93e-07 | 2.29e-08 | 2.22e-06 | PASS |
| 6h_neutral_resistor | 4.06e-13 | 3.95e-07 | 1.53e-08 | 3.95e-07 | 3.59e-07 | PASS |
| 6h_none | 4.06e-13 | 7.10e-07 | 3.48e-08 | 7.10e-07 | 6.41e-07 | PASS |
| 6h_series_line_capacitor | 4.06e-13 | 2.91e-05 | 3.22e-06 | 1.15e-08 | 2.85e-06 | PASS |
