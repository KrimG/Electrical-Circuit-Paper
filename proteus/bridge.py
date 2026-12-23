"""Existing GIC model -> SPICE netlist -> Proteus PROSPICE.EXE -> CSV + metrics.
Parallel (paper Fig. 1): I=V_geo/R_eq into R||L||C. Capacitor mitigations use
the project's series loop V_geo-R-L-C, which Fig. 1 cannot represent."""
import json
from dataclasses import replace
from pathlib import Path
import numpy as np
import pandas as pd
from models import geoelectric as ge, gic_network as gn, mitigation as mt, pipeline as pl, rlc_model as rm

OUT = Path(__file__).parent / "results"


MAX_POINTS = 800  # PROSPICE returned data with 1000 input points, none with 11401


def knots(y, limit=MAX_POINTS):
    """Indices for a piecewise-linear copy of y (Douglas-Peucker). Starts at a
    0.01 % of peak tolerance, loosened only if needed to stay within limit."""
    tol = 1e-4 * np.max(np.abs(y))
    while True:
        keep, stack = {0, len(y) - 1}, [(0, len(y) - 1)]
        while stack and len(keep) <= limit:
            a, b = stack.pop()
            if b - a < 2:
                continue
            err = np.abs(y[a:b + 1] - np.linspace(y[a], y[b], b - a + 1))
            k = int(err.argmax())
            if err[k] > tol:
                keep.add(a + k)
                stack += [(a, a + k), (a + k, b)]
        if len(keep) <= limit:
            return np.array(sorted(keep))
        tol *= 2


def prepare(earth, net, rlc, t, bx, by, mitigation):
    ex, ey = ge.geoelectric_field(t, bx, by, earth)
    n, s = mt.apply(mitigation, net, replace(rlc, topology="series", R_ohm=None, C_F=None))
    v = gn.line_voltage(ex, ey, n)
    k = knots(v)
    full, v = v, np.interp(t, t[k], v[k])  # both solvers get this same input
    error = 100 * np.max(np.abs(v - full)) / max(np.max(np.abs(full)), 1e-30)
    if error > 1:
        raise ValueError(f"input cannot be reduced to {MAX_POINTS} points (error {error:.2g} %)")
    return {"knots": k, "input_error_pct": float(error), "t": t, "v_geo": v, "R": n.R_eq(), "L": rlc.L_H, "C": s.C_F or rlc.C_shunt_F,
            "series": s.C_F is not None, "rlc": rlc}


def netlist(p):
    src = p["v_geo"] if p["series"] else p["v_geo"] / p["R"]
    pwl = "\n".join(f"+ {a:.6g} {b:.9g}" for a, b in zip(p["t"][p["knots"]], src[p["knots"]]))
    R, L, C = p["R"], p["L"], p["C"]
    if p["series"]:
        body = (f"VS in 0 PWL(\n{pwl})\nVR in a 0\nR1 a b {R}\nVL b c 0\nL1 c d {L} IC=0\n"
                f"VC d out 0\nC1 out 0 {C} IC=0\n.print tran v(out) i(VR) i(VL) i(VC)")
    else:
        body = (f"IGIC 0 out PWL(\n{pwl})\nVR out a 0\nR1 a 0 {R}\nVL out b 0\nL1 b 0 {L} IC=0\n"
                f"VC out c 0\nC1 c 0 {C} IC=0\n.print tran v(out) i(VR) i(VL) i(VC)")
    return f"GIC equivalent circuit\n{body}\n.tran {p['t'][1]-p['t'][0]} {p['t'][-1]} uic\n.end\n"


def reference(p):
    """The project's own ODE solver on the identical circuit."""
    t, R, L, C = p["t"], p["R"], p["L"], p["C"]
    if p["series"]:
        cfg = rm.RLCConfig(L_H=L, C_F=C)
        s = rm.simulate(t, p["v_geo"], cfg, R_eq=R)
        v, ir, il, ic = s["v_C"], s["i"], s["i"], s["i"]
    else:  # source resistance = R gives the Norton form of Fig. 1
        cfg = rm.RLCConfig(topology="parallel", L_H=L, C_shunt_F=C, R_source_ohm=R,
                           R_L_ohm=1e-6, R_shunt_ohm=1e12)
        s = rm.simulate(t, p["v_geo"], cfg)
        v, il = s["v_node"], s["i_L"]
        ir = v / R
        ic = p["v_geo"] / R - ir - il
    return pd.DataFrame({"t": t, "I_GIC_A": p["v_geo"] / R, "V_V": v, "I_R_A": ir, "I_L_A": il, "I_C_A": ic})


def run_proteus(p, name):
    """Real PROSPICE.EXE only. Raises on any failure; no fallback."""
    try:
        from proteus2py import sim, spice, workspace
    except ImportError as exc:
        raise RuntimeError(f"proteus2py not available: {exc}") from exc
    exe = workspace.proteus_dir() / "BIN" / "PROSPICE.EXE"
    if not exe.exists():
        raise RuntimeError(f"Proteus not found ({exe}). Set PROTEUS_DIR.")
    sim.simulate(spice.parse(netlist(p)), name, timeout=900)
    probes = sim.RUNS[name]["result"].probes
    if len(probes) != 4 or any(not q.y or q.x[-1] < 0.99 * p["t"][-1] for q in probes):
        raise RuntimeError(f"Incomplete Proteus output: {[q.name for q in probes]}")
    d = {"t": p["t"], "I_GIC_A": p["v_geo"] / p["R"]}  # input column is Python's
    for col, q in zip(("V_V", "I_R_A", "I_L_A", "I_C_A"), probes):
        d[col] = np.interp(p["t"], q.x, q.y)
    return pd.DataFrame(d)


def metrics(df, end):
    return pl.metrics(df.t.to_numpy(), df.I_L_A.to_numpy(), df.V_V.to_numpy(), end)


def run(dist, earth, net, rlc, data, mitigation):
    """Run selected case + unmitigated baseline of the same topology."""
    p = prepare(earth, net, rlc, *data, mitigation)
    base = prepare(earth, net, rlc, *data, "none")
    base["series"] = p["series"]
    if p["series"]:
        base["C"] = 1e9  # practically a short: unmitigated series loop
    end = dist.onset_s + dist.duration_s if dist else None
    name = f"{int(dist.duration_s) if dist else 'imported'}_{mitigation}"
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.cir").write_text(netlist(p))
    got, ref = run_proteus(p, name), reference(p)
    m, mr = metrics(got, end), metrics(ref, end)
    b = metrics(run_proteus(base, name + "_base"), end)
    m["peak_current_reduction_pct"] = 100 * (1 - m["peak_current_A"] / b["peak_current_A"])
    got.to_csv(OUT / f"{name}_proteus.csv", index=False)
    ref.to_csv(OUT / f"{name}_python.csv", index=False)
    err = {c: float(np.max(np.abs(got[c] - ref[c]))) for c in got.columns[2:]}
    (OUT / f"{name}_verification.json").write_text(json.dumps(
        {"proteus": m, "python": mr, "max_abs_error": err,
         "input_points": len(p["knots"]), "input_error_pct": p["input_error_pct"], "R": p["R"], "L": p["L"], "C": p["C"],
         "topology": "series" if p["series"] else "parallel"}, indent=2))
    return name, got, ref, m
