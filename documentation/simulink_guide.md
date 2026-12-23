# Stage 3 - Simulink Implementation (standard blocks only)

No Simscape, no toolboxes. Files go in `SolarStorm_GIC_Simulator/simulink/`.

## Run

```matlab
cd simulink
model_creation            % builds gic_series.slx and gic_parallel.slx
verify_simulink           % 8 checks: analytic, energy balance, vs rlc_model.m
run_simulink_scenarios    % re-runs all results/matlab cases -> results/simulink/
```

Then, from the project root:

```
python -m validation.compare_environments --test results/simulink --label Simulink
```

## Model structure

| Subsystem | Role |
|---|---|
| From Workspace `Ex_in`, `Ey_in` | E(t) computed by `geoelectric_model.m` |
| `GIC_Network` | V_geo = Ex*Lx + Ey*Ly (Lx, Ly in km), quasi-static I_qs = V_geo/R_eq |
| `Mitigation` | loop resistance R_loop and 1/C of the (already mitigated) configuration |
| `RLC_Series` | dlam/dt = V - R i - vC, C dvC/dt = i, i = f(lam) |
| `RLC_Parallel` | is = (V-v)/Rs, Cs dv/dt = is - iL - v/Rp, dlam/dt = v - RL iL |
| To Workspace blocks | `log_i`, `log_vC`, `log_V`, `log_Iqs` (parallel: `log_iL`, `log_v`, `log_is`) |

The nonlinear lambda-i curve is built from Saturation + Gain blocks:
i = lam/L_sat + (1/L - 1/L_sat) * sat(lam, +-lam_sat). The linear case sets L_sat = L.

## Limits (be explicit in the paper)

- B(t) -> E(t) (layered-earth FFT convolution) is not realisable with standard blocks. E(t) comes
  from MATLAB. The Simulink comparison therefore tests the GIC network, the RLC dynamics and the
  mitigation settings, not the geoelectric step.
- Mitigations are applied by `apply_mitigation.m` before the run. Simulink receives their effect
  (R_loop, C) through the `Mitigation` subsystem; it does not re-derive them.
- The parallel model is verified against `rlc_model.m`, but none of the five scenarios uses it.
- Not executed during development (no Simulink available). The first run of `verify_simulink`
  is the acceptance test.

## Expected agreement

- V_geo: round-off (same linear map as `gic_model.m`).
- I_A, V_dev_V: about 1e-6 normalised (both at rtol 1e-8), gate 1e-3. Variable-step logs are
  linearly resampled onto the 1 s grid.
- Blocking-capacitor cases ring at about 1.4 Hz and run slowly over 6 h with ode45.
