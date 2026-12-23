# Stage 4 - LTspice Implementation

Tested here without LTspice: the netlist generator, the .raw reader and the runner logic (20 checks, see below). **Not tested: LTspice itself** (the batch command line, its solver, its .raw output). The first run of `python -m ltspice.run_ltspice` on your machine is the acceptance test.

## Files (project root = SolarStorm_GIC_Simulator)

| File | Role |
|---|---|
| `ltspice/netlist_generator.py` | meta JSON + MATLAB CSV -> `.cir` + PWL file per case |
| `ltspice/raw_reader.py` | reads LTspice binary `.raw`, resamples onto the MATLAB time grid |
| `ltspice/run_ltspice.py` | generate -> run LTspice in batch -> export CSV + meta JSON |
| `ltspice/rlc_gic.cir`, `rlc_gic_vgeo.pwl` | stand-alone example (hypothetical V_geo pulse, no mitigation) |
| `validation/verify_ltspice.py` | checks that need no LTspice |

## Run

```
python -m validation.verify_ltspice                 # 20 checks, no LTspice needed
python -m ltspice.run_ltspice                       # all 15 cases -> results/ltspice/
python -m validation.compare_environments --test results/ltspice --label LTspice
```

Options: `--cases "1h_.*"` (regex), `--ltspice-exe "C:/.../LTspice.exe"`, `--no-run` (reprocess existing `.raw`), `--max-step 0.5` (`.tran` Tmax, default = input dt), `--interp linear`.
LTspice is looked up in `--ltspice-exe`, then `$LTSPICE_EXE`, then the usual install folders (`%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe`, `C:\Program Files\ADI\LTspice\`, `C:\Program Files\LTC\LTspiceXVII\`). If it is not found, the netlists are still written to `ltspice/netlists/` and the script says so.

## Circuit (same equations as MATLAB and Simulink)

```
SERIES    Vgeo -- Rloop -- L1 -- [C1] -- gnd      i = I(L1),  vC = V(n2)
PARALLEL  Vgeo -- Rs -- nv ; nv--Cs--gnd ; nv--Rp--gnd ; nv--L1--RL--gnd      is = I(Rs)
```

- The source is a **voltage source driven by the V_geo(t) exported by MATLAB** (quasi-DC, never an AC source). Its PWL interpolation is linear, like `griddedInterpolant` in MATLAB.
- Element values come from the (already mitigated) config in each `_meta.json`: R = R_eq (or `R_ohm`), L, C, initial conditions.
- Mitigations therefore appear as different element values: neutral resistor and grounding change as a different `Rloop`, blocking and line capacitor as `C1` in the loop. The generator does not re-derive them.
- `.tran ... uic` starts from i0, v0 (default 0), as the other environments do, not from a DC operating point.
- Nonlinear option: behavioural inductor `Flux=L*x-(L-Lsat)*(x-limit(x,-isat,isat))`. It matches the MATLAB lam(i) curve exactly (checked) but is not used by any of the 15 scenarios and has not been run in LTspice.
- Options: `reltol=1e-6 abstol=1e-12 vntol=1e-9 trtol=1 numdgt=15 plotwinsize=0`. `numdgt=15` makes LTspice store double precision; `plotwinsize=0` turns off raw-file compression, so the stored points are the solver's own steps.

## Run and export by hand (without Python)

1. LTspice: **File -> Open** `ltspice/netlists/<case>.cir` (the `.pwl` file must stay in the same folder).
2. **Simulate -> Run**. In the plot, add `I(L1)` (and `V(n2)` for capacitor cases).
3. **File -> Export data as text** to get a CSV, or keep `<case>.raw`.
4. Back in Python: `python -m ltspice.run_ltspice --cases "<case>" --no-run` reads the `.raw` and writes the project CSV and meta.

## Result files

`results/ltspice/<case>.csv` and `<case>_meta.json` keep the MATLAB column names (`I_A`, `V_dev_V`, ...) and the meta layout. `V_dev_V` is `V(n2)` for series-capacitor cases, otherwise `I * (R_ground_A + R_neutral_extra)`, as in `run_pipeline.m`. The meta records `metrics_source`.

**Metrics:** the runner tries the metric function in `models/pipeline.py`. If it cannot be called, it reports only peak current, RMS current and peak voltage deviation and leaves settling time `null` (it will not invent a definition). The runner prints which one it used.

## Expected agreement (estimate, not yet measured)

LTspice uses trapezoidal integration with `reltol 1e-6`, not the ode45/LSODA of the other environments, so expect roughly 1e-5 to 1e-4 normalised difference, larger for the blocking-capacitor cases (1.4 Hz ringing). The pass gate is 1e-3. V_geo is identical by construction. Settling time can move by a sample or two at its 2 % threshold.

## Verified here (no LTspice)

An independent trapezoidal circuit solver, written from the netlist text only, runs the generated netlists and is compared with closed forms:

- RL and underdamped RLC step responses (polarity, units, parameter substitution).
- DC blocking, vC -> V_geo.
- Initial conditions i0 and v0, including energy dissipation.
- Parallel DC divider and KCL.

The raw reader is tested on float32/float64 payloads, UTF-16/ASCII headers, negative and duplicate time stamps, and truncated or short files. Cubic resampling error is bounded by (wh)^4/384, about 2e-5 at 0.02 s spacing and far less at the 1 s spacing used here.

## Limits

- Same quasi-DC, single-loop, neutral-referred model as the other stages. LTspice does not add physics; it is a second solver for the same equations.
- B(t) -> E(t) is computed in MATLAB, so MATLAB vs LTspice tests the circuit stage only.
- The parallel topology and the nonlinear inductor are generated and checked against closed forms, but none of the five scenarios uses them.
- `LTspice -b` is the batch flag documented for recent versions. If your build rejects it, run the netlist from the GUI (above) and use `--no-run`.
