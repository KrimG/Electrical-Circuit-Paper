# Stage 2 — MATLAB Implementation (R2026b, core MATLAB only)

No toolboxes are required. The code uses `fft`, `ode45`/`ode15s`, `griddedInterpolant`, `readtable`/`writetable`, `jsonencode`, `tiledlayout` and `exportgraphics`.

## Run

```matlab
cd matlab
verify_matlab        % 23 checks; identical to validation/verify_stage1.py
main_simulation      % 3 scenarios x 5 mitigations -> results/matlab/
```

Then, from the project root, compare against the Python reference:

```
python -m validation.run_stage1_scenarios                      # writes results/python/
python -m validation.compare_environments --test results/matlab --label MATLAB
```

This writes `results/matlab/comparison_vs_python.md` and `.csv`.

## File map (MATLAB ↔ Python reference)

| MATLAB | Python | Role |
|---|---|---|
| default_params.m | dataclass defaults | identical illustrative parameters |
| geomagnetic_model.m, disturbance_end_time.m, load_geomag_csv.m | geomagnetic.py | B(t) profiles, CSV import |
| surface_impedance.m, geoelectric_model.m | geoelectric.py | layered-earth Z(f), plane-wave E(t) |
| gic_model.m, gic_Req.m | gic_network.py | V_geo, R_eq, quasi-static GIC |
| rlc_model.m | rlc_model.py | series/parallel loop ODEs, nonlinear option |
| mitigation_catalog.m, apply_mitigation.m | mitigation.py | mitigation configurations |
| compute_metrics.m, run_pipeline.m, export_results.m | pipeline.py | metrics, chain, CSV + JSON export |
| verify_matlab.m | validation/verify_stage1.py | verification suite |
| main_simulation.m | validation/run_stage1_scenarios.py | scenario matrix and figures |

## Expected agreement

- **Geoelectric field and V_geo:** same algorithm. MATLAB's full-spectrum FFT with Hermitian fill was checked against numpy's `irfft` and agrees to about 1e-14. Expect agreement to round-off.
- **GIC loop (I_A, V_dev_V):** the solvers differ. MATLAB uses `ode45` for the series topology and `ode15s` for the parallel one; Python uses LSODA. Both run at rtol 1e-8 with max step = Δt. Expect normalised differences of about 1e-6. The pass gate is 1e-3.
- **Settling time** is thresholded at a 2 % band, so solver noise can shift it by one sample (1 s).

## Notes

- **Runtime.** The blocking-capacitor cases ring at about 1.4 Hz (ω₀ = 1/√(LC)), which forces `ode45` to take small steps over 6 h. Expect these runs to take noticeably longer than the others. Set `P.rlc.solver = 'ode15s'` to trade some accuracy margin for speed.
- **Errors** use the identifier `gic:param` for invalid parameters and `gic:solver` for integration failure. The GUI (Stage 5) will catch these.
- **Status.** This code was written and reviewed against the Python reference but **not executed** during development, because no MATLAB was available. The first run of `verify_matlab` is the acceptance test. Report any failures with the printed line.
