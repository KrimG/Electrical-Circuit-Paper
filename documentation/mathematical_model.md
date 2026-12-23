# Mathematical Model — Stage 1 (Reference Implementation)

The Python package `models/` is the **reference model**. MATLAB, Simulink and LTspice (Stages 2–4) must reproduce it with identical parameters and inputs; `validation/` defines the pass criteria.

Causal chain: B(t) → E(t) → V_geo(t) → GIC loop dynamics → metrics → mitigation comparison.

## 1. Geomagnetic disturbance (`geomagnetic.py`)

Horizontal components Bx (north) and By (east) in nT:

B(t) = B_background + A · s(t) · [cos α, sin α]

where A is the signed amplitude, α the disturbance azimuth, and s(t) a dimensionless profile:

| Profile | s(t) |
|---|---|
| storm | ½[1+tanh((t−t₀−2τᵣ)/τᵣ)] · {1 for t<t₀+D; exp(−(t−t₀−D)/τ_rec) after} |
| step | ½[1+tanh((t−t₀−2τᵣ)/τᵣ)] |
| gaussian | exp(−½((t−t₀−D/2)/(D/6))²) |
| sinusoid | sin²(π(t−t₀)/D) · sin(2π(t−t₀)/P), inside [t₀, t₀+D] |

The 10 min, 1 h and 6 h durations are hypothetical test cases. Imported data (CSV: `time_s, Bx_nT, By_nT`) are resampled to a uniform grid.

## 2. Geoelectric field (`geoelectric.py`)

Faraday's law alone does not determine E at the surface: ∇×E = −∂B/∂t fixes only the curl, and the surface field depends on how currents distribute in the conducting earth. We use the **plane-wave method** over a **1-D layered earth** (standard in GIC hazard studies):

Ex(ω) = Z(ω)·By(ω)/μ₀,  Ey(ω) = −Z(ω)·Bx(ω)/μ₀

Surface impedance by recursion from the bottom half-space (convention e^{jωt}):

k_n = √(jωμ₀/ρ_n),  η_n = jωμ₀/k_n,  Z_N = η_N

r_n = (η_n − Z_{n+1})/(η_n + Z_{n+1}),  Z_n = η_n (1 − r_n e^{−2k_n h_n})/(1 + r_n e^{−2k_n h_n})

Uniform half-space check: |Z| = √(ωμ₀ρ), arg Z = +45°. So E behaves like a *half-derivative* of B, not −dB/dt, and scales with √ρ: resistive ground produces larger fields.

Numerics: FFT convolution. Synthetic records start quiet, so the record is padded with quiet baseline before and a slow taper after to stop the earth's long memory wrapping around (`pad="quiet"`). Imported records use even extension (`pad="mirror"`); discard the first and last ~10 %.

Consequence for line orientation: a north–south disturbance (Bx) drives an **east–west** field (Ey). A north–south line sees almost no voltage from it.

**Limits:** 1-D earth only. Coastal, 3-D or strongly anisotropic geology needs measured MT impedance tensors. The default 3-layer earth (1000 Ω·m / 20 km, 100 Ω·m / 80 km, 10 Ω·m half-space) is illustrative and does not represent any region.

## 3. GIC equivalent network (`gic_network.py`), the quasi-DC resistive model

V_geo(t) = ∫ E·ds = Σ_k [Ex L_k cos θ_k + Ey L_k sin θ_k]  (uniform field, straight segments)

The three phases carry GIC in parallel and return through the transformer neutrals and ground:

R_eq = R_line/3 + (R_w,A + R_w,B)/3 + R_g,A + R_g,B + R_n,extra

I_neutral = V_geo/R_eq,  I_phase = I_neutral/3

All reported currents are **neutral currents**.

## 4. Dynamic RLC model of the GIC loop (`rlc_model.py`)

### 4.1 Why this model differs from a "power-system RLC"

GIC frequencies are about 10⁻⁵ to 10⁻¹ Hz. Line-to-ground capacitance (nF–µF) and 50/60 Hz-scale resonances respond on millisecond timescales, roughly 10⁴–10⁷ times faster than the driver. Coupling a quasi-DC source into those elements gives a response that is the quasi-static solution to many digits. Line-to-ground capacitance also lies outside the DC GIC path: capacitors carry no steady DC.

The physically meaningful RLC elements for GIC are therefore:

- **R**: the DC path resistance R_eq above.
- **L**: the inductance seen by a *slowly varying DC* in the winding path, dominated by transformer magnetization. It is large while unsaturated and collapses on saturation, which is why a nonlinear option is provided.
- **C**: a capacitance *in series with the DC path*. This is a neutral blocking capacitor or line series compensation, and these are exactly the mitigation devices. A shunt C appears only in the parallel topology, where it is shown to carry no DC.

### 4.2 Series topology

dλ/dt = V_geo − R·i − v_C,  C dv_C/dt = i,  i = f(λ)

The linear case λ = L·i gives L di/dt + R i + v_C = V_geo.

- Without C: the steady state is i = V_geo/R. Because L/R (seconds) is much less than the storm timescales, i(t) ≈ V_geo/R_eq.
- With C: the transfer function is I/V = sC/(LCs² + RCs + 1), whose DC gain is 0. GIC is blocked, and v_C → V_geo: **the blocking device must withstand the full geoelectric voltage.**

### 4.3 Parallel topology

i_s = (V_geo − v)/R_s,  C dv/dt = i_s − i_L − v/R_p,  dλ/dt = v − R_L i_L

DC steady state: v = V_geo·(R_L‖R_p)/(R_s + R_L‖R_p), and i_C = 0.

### 4.4 Optional nonlinear magnetization

The λ–i curve is piecewise linear: slope L below λ_sat and slope L_sat above it. This is a **DC-bias saturation proxy only**. It does not reproduce half-cycle AC saturation, harmonic currents, reactive-power absorption or hot-spot heating, all of which need a full AC transformer model with GIC-biased magnetization. A linear RLC circuit cannot reproduce saturation, and none is claimed here.

### 4.5 Solver

`scipy.integrate.solve_ivp` (LSODA, which switches between stiff and non-stiff methods), rtol 1e-8, max_step = Δt of the input. V_geo is linearly interpolated between samples.

## 5. Mitigation (`mitigation.py`)

| Technique | Representation | Effect on GIC | Voltage effect | Limitations |
|---|---|---|---|---|
| Neutral blocking capacitor | series C in loop | DC blocked; only C·dV/dt-scale transient | v_C ≈ V_geo (tens to hundreds of V) | Needs bypass/surge protection and protection coordination; in a grid, GIC is **redistributed** to other substations |
| Neutral resistor | R_eq + R_add | reduced by R_eq/(R_eq+R_add) | neutral voltage rise i·R_add | Partial only; changes grounding and fault current; thermal rating |
| Grounding resistance change | R_g × factor | small reduction | higher neutral voltage | Sensitivity study only; degrading grounding is not a recommended practice |
| Series line capacitor | series C in loop | DC blocked on that line | as for blocking capacitor | Designed for reactive compensation; in a single loop it is mathematically the same as a series C; in a grid it reroutes GIC |

These are conceptual circuit modifications, not high-voltage equipment designs. Effectiveness = 1 − peak|I_mit|/peak|I_none|. In a single-loop model this is an **upper bound** for the protected transformer only.

## 6. Metrics (`pipeline.py`)

- Peak current, and RMS current over the simulated window.
- Peak voltage deviation: v_C if a series capacitor is present, otherwise the neutral voltage rise i·(R_g,A + R_n,extra).
- Settling time after the disturbance ends, within a 2 % band of the final value. It is reported as NaN if the response has not settled in the window.

Because L/R is much less than the storm timescales, settling time in the unmitigated case measures the **decay of the driver** (recovery phase), not circuit dynamics. Frequency-response plots use the transfer functions in §4.2–4.3.

## 7. Verification (`validation/verify_stage1.py`): 23 checks, all passing

- Half-space |Z| and phase.
- Identical-layer collapse.
- Skin-depth limit.
- FFT E against the analytic sinusoidal solution.
- Padding artifact against a real quiet lead-in.
- Line-voltage geometry: parallel, perpendicular, and polyline.
- R_eq bookkeeping.
- RL and RLC step responses against closed form.
- DC blocking.
- Energy balance: ∫V i dt = ∫R i² dt + ½Li² + ½Cv².
- Parallel-topology KCL and DC divider.
- Nonlinear-to-linear limit.
- Time-step convergence.
- Parameter validation.

No experimental validation is claimed; none has been performed.

## 8. Notable Stage 1 finding

Peak GIC is nearly identical for the 10 min, 1 h and 6 h cases (≈ 22.6 A) because E depends on the **rate of change** of B (the onset), not on how long the field stays depressed. Duration affects RMS current and cumulative exposure, which matters for transformer heating. Comparisons of "disturbance duration" should therefore report RMS and time-above-threshold, not only peaks.
