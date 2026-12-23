"""Stage 1 verification: every module is checked against an analytic or
limiting-case solution. Run from the project root:
    python -m validation.verify_stage1
"""
import numpy as np
from models import geomagnetic as gm, geoelectric as ge, gic_network as gn, rlc_model as rm
from models.geoelectric import EarthLayer, MU0

results = []
def check(name, err, tol):
    ok = err <= tol
    results.append((name, err, tol, ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name:58s} err={err:.3e} tol={tol:.0e}")

# 1. Half-space impedance: |Z| = sqrt(w mu0 rho), phase 45 deg
rho, f = 100.0, np.array([1e-4, 1e-3, 1e-2])
Z = ge.surface_impedance(f, [EarthLayer(rho)])
w = 2 * np.pi * f
check("Half-space |Z| analytic", np.max(np.abs(np.abs(Z) / np.sqrt(w * MU0 * rho) - 1)), 1e-12)
check("Half-space phase = +45 deg", np.max(np.abs(np.angle(Z, deg=True) - 45)), 1e-9)

# 2. Identical layers collapse to a half-space
Zl = ge.surface_impedance(f, [EarthLayer(rho, 5e3), EarthLayer(rho, 30e3), EarthLayer(rho)])
check("Identical layers == half-space", np.max(np.abs(Zl / Z - 1)), 1e-12)

# 3. Thin conductive top layer -> high-frequency limit equals top layer
Zh = ge.surface_impedance([1.0], [EarthLayer(10.0, 50e3), EarthLayer(1000.0)])
Zt = ge.surface_impedance([1.0], [EarthLayer(10.0)])
check("Skin-depth limit (top layer dominates at 1 Hz)", abs(Zh[0] / Zt[0] - 1), 1e-9)

# 4. Time-domain E from sinusoidal B over a half-space (FFT method)
dt, T, B0 = 1.0, 600.0, 100.0
t = np.arange(0, 20 * T, dt)
by = B0 * np.sin(2 * np.pi * t / T)
ex, ey = ge.geoelectric_field(t, np.zeros_like(t), by, [EarthLayer(rho)], pad="mirror")
wv = 2 * np.pi / T
ex_true = B0 * 1e-9 / MU0 * np.sqrt(wv * MU0 * rho) * np.sin(wv * t + np.pi / 4) * 1e3
mid = slice(len(t) // 4, 3 * len(t) // 4)
check("FFT plane-wave E vs analytic (central half)",
      np.max(np.abs(ex[mid] - ex_true[mid])) / np.max(np.abs(ex_true)), 2e-2)
check("Ey = 0 when Bx is constant", np.max(np.abs(ey)), 1e-12)

# 4b. Padding artifact: same storm with 6 h of genuine quiet lead-in
dq = gm.DisturbanceConfig()
tq, bxq, byq = gm.generate(dq)
_, eyq = ge.geoelectric_field(tq, bxq, byq)
dl = gm.DisturbanceConfig(onset_s=dq.onset_s + 21600, t_end_s=dq.end_time() + 21600)
tl, bxl, byl = gm.generate(dl)
_, eyl = ge.geoelectric_field(tl, bxl, byl)
check("Quiet padding vs long real lead-in (max diff / peak)",
      np.max(np.abs(eyq - eyl[21600:])) / np.max(np.abs(eyq)), 5e-3)

# 5. Line voltage geometry
net = gn.GICNetworkConfig(segments=[(150.0, 0.0)])
check("Parallel uniform field: V = E L", abs(gn.line_voltage(2.0, 0.0, net) - 300.0), 1e-9)
net90 = gn.GICNetworkConfig(segments=[(150.0, 90.0)])
check("Perpendicular field: V = 0", abs(gn.line_voltage(2.0, 0.0, net90)), 1e-9)
netpoly = gn.GICNetworkConfig(segments=[(100.0, 0.0), (100.0, 90.0), (100.0, 180.0)])
check("Closed-ish path: only net displacement counts",
      abs(gn.line_voltage(1.0, 1.0, netpoly) - 100.0), 1e-9)

# 6. Equivalent resistance bookkeeping
n0 = gn.GICNetworkConfig()
Req = 0.02 * 200 / 3 + 1.0 / 3 + 0.4
check("R_eq = R_line/3 + R_w/3 + R_g", abs(n0.R_eq() - Req), 1e-12)

# 7. Series RL step response: i = V/R (1 - exp(-Rt/L))
t = np.arange(0, 30, 0.01)
V0 = 200.0
cfg = rm.RLCConfig(R_ohm=2.0, L_H=5.0)
s = rm.simulate(t, np.full_like(t, V0), cfg)
ia = V0 / 2.0 * (1 - np.exp(-2.0 * t / 5.0))
check("Series RL step vs analytic", np.max(np.abs(s["i"] - ia)) / (V0 / 2), 1e-6)
check("RL steady state = V/R_eq (quasi-DC GIC)", abs(s["i"][-1] - V0 / 2) / (V0 / 2), 1e-4)

# 8. Series RLC step (underdamped): i = V/(L wd) e^{-a t} sin(wd t); DC blocked
R, L, C = 2.0, 5.0, 2.5e-3
cfg = rm.RLCConfig(R_ohm=R, L_H=L, C_F=C)
t = np.arange(0, 40, 1e-3)
s = rm.simulate(t, np.full_like(t, V0), cfg)
a, wd = R / (2 * L), np.sqrt(1 / (L * C) - (R / (2 * L)) ** 2)
ia = V0 / (L * wd) * np.exp(-a * t) * np.sin(wd * t)
check("Series RLC step vs analytic", np.max(np.abs(s["i"] - ia)) / np.max(np.abs(ia)), 1e-5)
check("Capacitor blocks DC: final i ~ 0", abs(s["i"][-1]) / np.max(np.abs(ia)), 1e-3)
check("Capacitor charges to V_geo", abs(s["v_C"][-1] - V0) / V0, 1e-3)

# 9. Energy balance: int V i dt = int R i^2 dt + 1/2 L i^2 + 1/2 C v^2
E_in = np.trapezoid(V0 * s["i"], t)
E_R = np.trapezoid(R * s["i"] ** 2, t)
E_st = 0.5 * L * s["i"][-1] ** 2 + 0.5 * C * s["v_C"][-1] ** 2
check("Energy balance (series RLC)", abs(E_in - E_R - E_st) / E_in, 1e-4)

# 10. Parallel topology DC steady state (shunt C carries no DC)
cfg = rm.RLCConfig(topology="parallel", R_source_ohm=1.5, R_L_ohm=0.5, R_shunt_ohm=10.0,
                   C_shunt_F=1e-2, L_H=1.0)
t = np.arange(0, 60, 0.01)
s = rm.simulate(t, np.full_like(t, V0), cfg)
Rpar = 1 / (1 / 0.5 + 1 / 10.0)
v_ss = V0 * Rpar / (1.5 + Rpar)
check("Parallel: DC node voltage divider", abs(s["v_node"][-1] - v_ss) / v_ss, 1e-4)
check("Parallel: KCL i_s = i_L + v/R_p (C current -> 0)",
      abs(s["i_source"][-1] - s["i_L"][-1] - s["v_node"][-1] / 10.0) / s["i_source"][-1], 1e-4)

# 11. Nonlinear model reduces to linear when lambda_sat is never reached
t = np.arange(0, 30, 0.01)
lin = rm.simulate(t, np.full_like(t, V0), rm.RLCConfig(R_ohm=2.0, L_H=5.0))
nl = rm.simulate(t, np.full_like(t, V0), rm.RLCConfig(R_ohm=2.0, L_H=5.0, nonlinear=True,
                                                      lambda_sat_Wb=1e6, L_sat_H=0.5))
check("Nonlinear == linear below saturation", np.max(np.abs(nl["i"] - lin["i"])) / 100, 1e-6)
nls = rm.simulate(t, np.full_like(t, V0), rm.RLCConfig(R_ohm=2.0, L_H=5.0, nonlinear=True,
                                                       lambda_sat_Wb=50.0, L_sat_H=0.5))
check("Saturation speeds rise, same DC final value",
      abs(nls["i"][-1] - 100) / 100 + float(nls["i"][200] <= lin["i"][200]), 1e-4)

# 12. Time-step convergence of the full chain (storm profile)
peaks = []
for d in (2.0, 1.0, 0.5):
    dc = gm.DisturbanceConfig(dt_s=d, duration_s=1800, t_end_s=6000)
    tt, bx, by = gm.generate(dc)
    exx, eyy = ge.geoelectric_field(tt, bx, by)
    vv = gn.line_voltage(exx, eyy, n0)
    peaks.append(np.max(np.abs(rm.simulate(tt, vv, rm.RLCConfig(), R_eq=n0.R_eq())["i"])))
check("Time-step convergence: peak GIC (dt=1 vs 0.5 s)", abs(peaks[1] - peaks[2]) / peaks[2], 1e-2)

# 13. Parameter validation rejects unphysical input
bad = 0
for fn in (lambda: rm.RLCConfig(L_H=-1).validate(),
           lambda: gm.DisturbanceConfig(duration_s=0).validate(),
           lambda: ge.surface_impedance([1e-3], [EarthLayer(-5.0)]),
           lambda: gn.GICNetworkConfig(R_ground_A_ohm=-1).validate()):
    try:
        fn()
    except ValueError:
        bad += 1
check("Parameter validation rejects invalid inputs", 4 - bad, 0)

n_fail = sum(not r[3] for r in results)
print(f"\n{len(results) - n_fail}/{len(results)} checks passed")
raise SystemExit(1 if n_fail else 0)
