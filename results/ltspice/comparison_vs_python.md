# LTspice vs Python reference

Pass criterion: normalised max error of I_A and V_dev_V <= 0.001.
Errors are normalised by the reference signal's peak |value|.

| case | V_geo_V_max_err_norm | I_A_max_err_norm | I_A_nrmse | V_dev_V_max_err_norm | peak_current_A_rel_diff | pass |
|---|---|---|---|---|---|---|
| 10min_grounding_resistance_change | 4.23e-13 | 6.13e-06 | 1.14e-07 | 6.13e-06 | 3.14e-07 | PASS |
| 10min_neutral_blocking_capacitor | 4.23e-13 | 1.48e-04 | 3.72e-06 | 5.86e-07 | 3.94e-05 | PASS |
| 10min_neutral_resistor | 4.23e-13 | 7.94e-06 | 1.72e-07 | 7.94e-06 | 5.47e-07 | PASS |
| 10min_none | 4.23e-13 | 6.06e-06 | 1.03e-07 | 6.06e-06 | 2.10e-07 | PASS |
| 10min_series_line_capacitor | 4.23e-13 | 6.17e-05 | 3.11e-06 | 8.59e-08 | 1.03e-05 | PASS |
| 1h_grounding_resistance_change | 4.09e-13 | 2.91e-06 | 6.09e-08 | 2.91e-06 | 5.77e-07 | PASS |
| 1h_neutral_blocking_capacitor | 4.09e-13 | 1.50e-04 | 3.33e-06 | 5.87e-07 | 3.98e-05 | PASS |
| 1h_neutral_resistor | 4.09e-13 | 3.09e-06 | 9.52e-08 | 3.09e-06 | 8.74e-07 | PASS |
| 1h_none | 4.09e-13 | 2.54e-06 | 5.18e-08 | 2.54e-06 | 3.65e-07 | PASS |
| 1h_series_line_capacitor | 4.09e-13 | 9.70e-05 | 3.62e-06 | 8.59e-08 | 1.20e-05 | PASS |
| 6h_grounding_resistance_change | 4.06e-13 | 1.35e-06 | 3.34e-08 | 1.35e-06 | 5.77e-07 | PASS |
| 6h_neutral_blocking_capacitor | 4.06e-13 | 1.50e-04 | 2.14e-06 | 5.85e-07 | 3.94e-05 | PASS |
| 6h_neutral_resistor | 4.06e-13 | 1.47e-06 | 5.55e-08 | 1.47e-06 | 7.60e-07 | PASS |
| 6h_none | 4.06e-13 | 1.27e-06 | 2.91e-08 | 1.27e-06 | 6.66e-07 | PASS |
| 6h_series_line_capacitor | 4.06e-13 | 1.05e-04 | 2.50e-06 | 8.63e-08 | 1.10e-05 | PASS |
