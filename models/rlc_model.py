"""Dynamic (RLC) model of the GIC loop driven by V_geo(t).

All quantities are referred to the neutral (total GIC = 3 x per-phase).
State uses flux linkage lambda so the linear and nonlinear cases share code.

SERIES topology (GIC loop with optional series capacitor, e.g. blocking device):
    d(lambda)/dt = V_geo - R i - v_C,      i = f(lambda)
    C dv_C/dt    = i                       (only if C is present)
  Linear: lambda = L i  ->  L di/dt + R i + v_C = V_geo.
  Without C the steady state is i = V_geo/R (pure resistive GIC).
  With C the DC gain is zero: steady GIC is blocked; v_C -> V_geo.

PARALLEL topology (source resistance feeding a node with shunt branches):
    i_s = (V_geo - v)/R_s
    C dv/dt = i_s - i_L - v/R_p
    d(lambda)/dt = v - R_L i_L,   i_L = f(lambda)
  C is a shunt capacitance: it carries no steady DC current.

NONLINEAR option: piecewise lambda-i curve (unsaturated L, then L_sat beyond
lambda_sat). This is a crude DC-bias saturation proxy only. It does NOT model
half-cycle AC saturation, harmonics or reactive-power demand.
"""
from dataclasses import dataclass, asdict
import numpy as np
from scipy.integrate import solve_ivp


@dataclass
class RLCConfig:
    topology: str = "series"         # "series" | "parallel"
    R_ohm: float | None = None       # series: None -> use network R_eq
    L_H: float = 5.0                 # equivalent DC-path inductance (illustrative)
    C_F: float | None = None         # series C (None = no capacitor in loop)
    # parallel-only
    R_source_ohm: float = 1.5
    R_L_ohm: float = 0.5
    R_shunt_ohm: float = 1e6
    C_shunt_F: float = 1e-3
    # initial conditions
    i0_A: float = 0.0
    v0_V: float = 0.0
    # optional nonlinear magnetization
    nonlinear: bool = False
    lambda_sat_Wb: float = 50.0
    L_sat_H: float = 0.5
    # solver
    method: str = "LSODA"
    rtol: float = 1e-8
    atol: float = 1e-9

    def validate(self):
        if self.topology not in ("series", "parallel"):
            raise ValueError("topology must be 'series' or 'parallel'")
        if self.L_H <= 0:
            raise ValueError("L_H must be > 0")
        if self.R_ohm is not None and self.R_ohm <= 0:
            raise ValueError("R_ohm must be > 0")
        if self.C_F is not None and self.C_F <= 0:
            raise ValueError("C_F must be > 0 or None")
        if self.topology == "parallel" and min(self.R_source_ohm, self.R_L_ohm,
                                               self.R_shunt_ohm, self.C_shunt_F) <= 0:
            raise ValueError("parallel parameters must be > 0")
        if self.nonlinear and (self.lambda_sat_Wb <= 0 or not 0 < self.L_sat_H <= self.L_H):
            raise ValueError("need lambda_sat > 0 and 0 < L_sat <= L")

    def to_dict(self):
        return asdict(self)


def flux_to_current(lam, cfg):
    if not cfg.nonlinear:
        return lam / cfg.L_H
    a = np.abs(lam)
    i_sat = cfg.lambda_sat_Wb / cfg.L_H
    return np.sign(lam) * np.where(a <= cfg.lambda_sat_Wb, a / cfg.L_H,
                                   i_sat + (a - cfg.lambda_sat_Wb) / cfg.L_sat_H)


def current_to_flux(i, cfg):
    if not cfg.nonlinear:
        return cfg.L_H * i
    i_sat = cfg.lambda_sat_Wb / cfg.L_H
    a = abs(i)
    return np.sign(i) * (cfg.L_H * a if a <= i_sat else cfg.lambda_sat_Wb + (a - i_sat) * cfg.L_sat_H)


def simulate(t, v_geo, cfg: RLCConfig, R_eq=None):
    """Integrate the selected topology. Returns dict of arrays (SI units)."""
    cfg.validate()
    t = np.asarray(t, float)
    v_geo = np.asarray(v_geo, float)
    R = cfg.R_ohm if cfg.R_ohm is not None else R_eq
    if cfg.topology == "series" and (R is None or R <= 0):
        raise ValueError("series topology needs R_ohm or a network R_eq")
    dt = float(np.min(np.diff(t)))

    if cfg.topology == "series":
        C = cfg.C_F
        def rhs(tt, y):
            V = np.interp(tt, t, v_geo)
            i = flux_to_current(y[0], cfg)
            return [V - R * i - y[1], i / C if C else 0.0]
        y0 = [current_to_flux(cfg.i0_A, cfg), cfg.v0_V if C else 0.0]
    else:
        Rs, RL, Rp, Cs = cfg.R_source_ohm, cfg.R_L_ohm, cfg.R_shunt_ohm, cfg.C_shunt_F
        def rhs(tt, y):
            V = np.interp(tt, t, v_geo)
            iL = flux_to_current(y[0], cfg)
            v = y[1]
            return [v - RL * iL, ((V - v) / Rs - iL - v / Rp) / Cs]
        y0 = [current_to_flux(cfg.i0_A, cfg), cfg.v0_V]

    sol = solve_ivp(rhs, (t[0], t[-1]), y0, method=cfg.method, t_eval=t,
                    rtol=cfg.rtol, atol=cfg.atol, max_step=dt)
    if not sol.success:
        raise RuntimeError(f"ODE solver failed: {sol.message}")
    lam, x = sol.y
    i = flux_to_current(lam, cfg)
    out = {"t": t, "v_geo": v_geo, "lambda": lam, "nfev": sol.nfev}
    if cfg.topology == "series":
        out.update(i=i, v_C=x, v_R=R * i, v_L=v_geo - R * i - x, R=R)
    else:
        out.update(i_L=i, v_node=x, i_source=(v_geo - x) / cfg.R_source_ohm,
                   i=(v_geo - x) / cfg.R_source_ohm)
    return out
