"""End-to-end chain: B(t) -> E(t) -> V_geo(t) -> GIC loop dynamics -> metrics."""
import json, datetime, platform
import numpy as np
import pandas as pd
import scipy

from . import geomagnetic as gm, geoelectric as ge, gic_network as gn, rlc_model as rm, mitigation as mt


def metrics(t, i, v_dev, t_dist_end=None, band=0.02):
    """Only metrics computable from this model. Settling time is NaN when the
    response has not settled inside the simulated window."""
    i = np.asarray(i); v_dev = np.asarray(v_dev)
    out = {"peak_current_A": float(np.max(np.abs(i))),
           "rms_current_A": float(np.sqrt(np.trapezoid(i**2, t) / (t[-1] - t[0]))),
           "peak_voltage_deviation_V": float(np.max(np.abs(v_dev)))}
    ts = np.nan
    if t_dist_end is not None:
        final = i[-1]
        tol = band * max(out["peak_current_A"], 1e-12)
        tail = i[int(0.95 * len(i)):]
        if np.ptp(tail) < tol:
            idx = np.where((np.abs(i - final) > tol) & (t >= t_dist_end))[0]
            ts = float(t[idx[-1]] - t_dist_end) if idx.size else 0.0
    out["settling_time_after_disturbance_s"] = ts
    return out


def run(dist_cfg, earth, net_cfg, rlc_cfg, mitigation="none", t=None, bx=None, by=None, **mit_kw):
    if t is None:
        t, bx, by = gm.generate(dist_cfg)
    ex, ey = ge.geoelectric_field(t, bx, by, earth)
    net, rlc = mt.apply(mitigation, net_cfg, rlc_cfg, **mit_kw)
    net.validate()
    v = gn.line_voltage(ex, ey, net)
    i_dc, _ = gn.gic_dc(v, net)
    sim = rm.simulate(t, v, rlc, R_eq=net.R_eq())
    # voltage deviation: blocking-capacitor voltage if present, else neutral
    # voltage rise across grounding + added neutral resistance
    if rlc.topology == "series" and rlc.C_F is not None:
        v_dev = sim["v_C"]
    else:
        v_dev = sim["i"] * (net.R_ground_A_ohm + net.R_neutral_extra_ohm)
    t_end = dist_cfg.onset_s + dist_cfg.duration_s if dist_cfg else None
    res = {"t": t, "Bx_nT": bx, "By_nT": by, "Ex_V_km": ex, "Ey_V_km": ey,
           "V_geo_V": v, "I_gic_quasistatic_A": i_dc, "I_A": sim["i"], "V_dev_V": v_dev}
    return res, metrics(t, sim["i"], v_dev, t_end), net, rlc


def export(path_stem, res, met, configs: dict):
    pd.DataFrame(res).to_csv(f"{path_stem}.csv", index=False)
    meta = {"created_utc": datetime.datetime.now(datetime.UTC).isoformat(),
            "python": platform.python_version(), "numpy": np.__version__,
            "scipy": scipy.__version__, "metrics": met, "configs": configs,
            "units": {"t": "s", "B": "nT", "E": "V/km", "V": "V", "I": "A (neutral, = 3 x per-phase)"}}
    with open(f"{path_stem}_meta.json", "w") as f:
        json.dump(meta, f, indent=2, default=str)
