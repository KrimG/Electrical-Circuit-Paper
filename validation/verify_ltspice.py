"""Checks for the LTspice stage that do not need LTspice.

1. The generated netlists are solved by an independent mini circuit simulator
   (trapezoidal MNA, written here from the netlist text only) and compared with closed
   forms. This tests connectivity, polarity, units and parameter substitution.
2. The .raw reader and resampler are tested on synthetic files in both LTspice payload
   layouts, UTF-16 and ASCII headers, negative time stamps and duplicate times.

This does NOT test LTspice's own solver. The acceptance test for that is
python -m ltspice.run_ltspice followed by validation.compare_environments.

Run from the project root:  python -m validation.verify_ltspice
"""
from __future__ import annotations

import re
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.linalg import lu_factor, lu_solve

from ltspice import netlist_generator as ng
from ltspice.raw_reader import read_raw, resample

FAILS = 0


def chk(name: str, err: float, tol: float) -> None:
    global FAILS
    bad = not (err <= tol)
    FAILS += bad
    print(f"{'FAIL' if bad else 'PASS':<6}{name:<58} err = {err:.3e} (tol {tol:.0e})")


# ----------------------------------------------------------------- mini simulator
def _val(tok: str, params: dict) -> float:
    tok = tok.strip()
    if tok.startswith("{") and tok.endswith("}"):
        return params[tok[1:-1]]
    return float(tok)


def parse_netlist(text: str, folder: Path) -> dict:
    params, elems, tran = {}, [], None
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("*"):
            continue
        if s.lower().startswith(".param"):
            k, v = s.split(None, 1)[1].split("=")
            params[k.strip()] = float(v)
        elif s.lower().startswith(".tran"):
            tran = s.split()
        elif s.startswith("."):
            continue
        else:
            elems.append(s.split())
    return {"params": params, "elems": elems, "tran": tran, "folder": folder}


def mini_spice(nl: dict, h: float):
    """Trapezoidal transient from zero/ic state. Supports V(PWL file), R, C, linear L."""
    params, folder = nl["params"], nl["folder"]
    nodes = {"0": -1}
    for e in nl["elems"]:
        for n in e[1:3]:
            nodes.setdefault(n, None)
    names = [n for n in nodes if n != "0"]
    for k, n in enumerate(names):
        nodes[n] = k
    nN = len(names)
    branches = [e for e in nl["elems"] if e[0][0] in "VL"]
    nB = len(branches)
    bidx = {e[0]: nN + k for k, e in enumerate(branches)}
    size = nN + nB
    A = np.zeros((size, size))

    def add(i, j, v):
        if i >= 0 and j >= 0:
            A[i, j] += v

    caps, inds, vsrc = [], [], None
    for e in nl["elems"]:
        nm, a, b = e[0], nodes[e[1]], nodes[e[2]]
        kind = nm[0].upper()
        if kind == "R":
            g = 1.0 / _val(e[3], params)
            add(a, a, g); add(b, b, g); add(a, b, -g); add(b, a, -g)
        elif kind == "C":
            C = _val(e[3], params)
            ic = [x for x in e[4:] if x.lower().startswith("ic=")]
            v0 = _val(ic[0][3:], params) if ic else 0.0
            g = 2 * C / h
            add(a, a, g); add(b, b, g); add(a, b, -g); add(b, a, -g)
            caps.append({"a": a, "b": b, "C": C, "g": g, "v": v0, "i": 0.0})
        elif kind == "L":
            if any(x.lower().startswith("flux=") for x in e[3:]):
                raise NotImplementedError("nonlinear inductor")
            L = _val(e[3], params)
            ic = [x for x in e[4:] if x.lower().startswith("ic=")]
            i0 = _val(ic[0][3:], params) if ic else 0.0
            k = bidx[nm]
            add(a, k, 1); add(b, k, -1); add(k, a, 1); add(k, b, -1)
            A[k, k] += -2 * L / h
            inds.append({"k": k, "a": a, "b": b, "L": L, "i": i0, "v": 0.0, "name": nm})
        elif kind == "V":
            m = re.search(r"file=(\S+)", " ".join(e))
            pw = np.loadtxt(folder / m.group(1))
            k = bidx[nm]
            add(a, k, 1); add(b, k, -1); add(k, a, 1); add(k, b, -1)
            vsrc = {"k": k, "t": pw[:, 0], "v": pw[:, 1]}
        else:
            raise NotImplementedError(nm)
    lu = lu_factor(A)
    # consistent state at t = 0+: same circuit with a vanishing step, so that the first
    # trapezoidal step starts from the true inductor voltages and capacitor currents
    # (a source that steps at t = 0 would otherwise be mis-initialised).
    h0 = 1e-9
    A0 = A.copy()
    for c in caps:
        d = 2 * c["C"] / h0 - c["g"]
        if c["a"] >= 0: A0[c["a"], c["a"]] += d
        if c["b"] >= 0: A0[c["b"], c["b"]] += d
        if c["a"] >= 0 and c["b"] >= 0:
            A0[c["a"], c["b"]] -= d; A0[c["b"], c["a"]] -= d
    for L in inds:
        A0[L["k"], L["k"]] += -2 * L["L"] / h0 + 2 * L["L"] / h
    t_stop = float(nl["tran"][2])
    n = int(round(t_stop / h))
    T = np.arange(n + 1) * h
    out = {"t": T}
    for L in inds:
        out[f"i({L['name'].lower()})"] = np.zeros(n + 1)
        out[f"i({L['name'].lower()})"][0] = L["i"]
    for nm_, idx in nodes.items():
        if idx is not None and idx >= 0:
            out[f"v({nm_})"] = np.zeros(n + 1)
    # initial node voltages: only capacitor ic known
    def v_of(x, idx):
        return 0.0 if idx < 0 else x[idx]
    x = np.zeros(size)
    for c in caps:
        if c["b"] < 0 and c["a"] >= 0:
            x[c["a"]] = c["v"]
    for k in range(len(inds)):
        x[inds[k]["k"]] = inds[k]["i"]
    for nm_, idx in nodes.items():
        if idx is not None and idx >= 0:
            out[f"v({nm_})"][0] = x[idx]
    rhs0 = np.zeros(size)
    for c in caps:
        g0 = 2 * c["C"] / h0
        ieq = g0 * c["v"] + c["i"]
        if c["a"] >= 0: rhs0[c["a"]] += ieq
        if c["b"] >= 0: rhs0[c["b"]] -= ieq
    for L in inds:
        rhs0[L["k"]] = -(L["v"] + 2 * L["L"] / h0 * L["i"])
    rhs0[vsrc["k"]] = np.interp(0.0, vsrc["t"], vsrc["v"])
    x0 = np.linalg.solve(A0, rhs0)
    for L in inds:
        L["v"] = v_of(x0, L["a"]) - v_of(x0, L["b"])
    for c in caps:
        c["i"] = x0[c["k"]] if "k" in c else (
            c["g"] * 0 + (2 * c["C"] / h0) * ((v_of(x0, c["a"]) - v_of(x0, c["b"])) - c["v"]))
    for step in range(1, n + 1):
        rhs = np.zeros(size)
        for c in caps:
            ieq = c["g"] * c["v"] + c["i"]          # i1 = g v1 - (g v0 + i0)
            if c["a"] >= 0: rhs[c["a"]] += ieq
            if c["b"] >= 0: rhs[c["b"]] -= ieq
        for L in inds:
            rhs[L["k"]] = -(L["v"] + 2 * L["L"] / h * L["i"])
        rhs[vsrc["k"]] = np.interp(T[step], vsrc["t"], vsrc["v"])
        x = lu_solve(lu, rhs)
        for c in caps:
            v1 = v_of(x, c["a"]) - v_of(x, c["b"])
            c["i"] = c["g"] * (v1 - c["v"]) - c["i"]
            c["v"] = v1
        for L in inds:
            L["v"] = v_of(x, L["a"]) - v_of(x, L["b"])
            L["i"] = x[L["k"]]
            out[f"i({L['name'].lower()})"][step] = L["i"]
        for nm_, idx in nodes.items():
            if idx is not None and idx >= 0:
                out[f"v({nm_})"][step] = x[idx]
    # current through resistors for I(Rs)
    for e in nl["elems"]:
        if e[0][0].upper() == "R":
            R = _val(e[3], params)
            va = out[f"v({e[1]})"] if e[1] != "0" else 0.0
            vb = out[f"v({e[2]})"] if e[2] != "0" else 0.0
            out[f"i({e[0].lower()})"] = (va - vb) / R
    return out


def meta_for(topology, **kw) -> dict:
    rlc = {"topology": topology, "R_ohm": [], "L_H": 5, "C_F": [], "R_source_ohm": 1.5,
           "R_L_ohm": 0.5, "R_shunt_ohm": 1.0e6, "C_shunt_F": 1e-3, "i0_A": 0, "v0_V": 0,
           "nonlinear": False, "lambda_sat_Wb": 50, "L_sat_H": 0.5}
    rlc.update(kw)
    return {"configs": {"mitigation": "test", "R_eq_ohm": 2.0,
                        "network": {"R_ground_A_ohm": 0.2, "R_neutral_extra_ohm": 0.0},
                        "rlc": rlc}}


def netlist_for(tmp: Path, meta: dict, V: float, t_stop: float, name="case"):
    t = np.array([0.0, t_stop])
    ng.write_pwl(tmp / "v.pwl", t, np.array([V, V]))
    c = ng.circuit_from_meta(meta)
    text = ng.build_netlist(name, c, "v.pwl", t_stop, 1.0)
    return text, parse_netlist(text, tmp), c


# --------------------------------------------------------------------------- tests
def test_netlists_vs_closed_form():
    V = 1.4
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # RL step (R from R_eq_ohm = 2, L = 5)
        _, nl, _ = netlist_for(tmp, meta_for("series"), V, 50.0)
        o = mini_spice(nl, 0.002)
        iex = V / 2 * (1 - np.exp(-2 * o["t"] / 5))
        chk("series RL step: I(L1) vs closed form (sign and units)",
            np.max(np.abs(o["i(l1)"] - iex)), 1e-5)
        # underdamped series RLC
        C = 2.6e-3
        _, nl, _ = netlist_for(tmp, meta_for("series", C_F=C), V, 30.0)
        o = mini_spice(nl, 0.0005)
        al = 2 / 10; wd = np.sqrt(1 / (5 * C) - al ** 2)
        iex = V / (5 * wd) * np.exp(-al * o["t"]) * np.sin(wd * o["t"])
        chk("series RLC step: I(L1) vs closed form (rel. to peak)",
            np.max(np.abs(o["i(l1)"] - iex)) / np.max(np.abs(iex)), 1e-4)
        # DC blocking and vC -> V
        _, nl, _ = netlist_for(tmp, meta_for("series", C_F=C), V, 100.0)
        o = mini_spice(nl, 0.005)
        chk("series C: DC blocked, |I(L1)| at end", abs(o["i(l1)"][-1]), 1e-6)
        chk("series C: V(n2) -> V_geo at end", abs(o["v(n2)"][-1] - V), 1e-6)
        # initial conditions i0 and v0
        _, nl, _ = netlist_for(tmp, meta_for("series", i0_A=3), 0.0, 20.0)
        o = mini_spice(nl, 0.002)
        chk("i0 = 3 A free decay vs closed form",
            np.max(np.abs(o["i(l1)"] - 3 * np.exp(-2 * o["t"] / 5))), 1e-5)
        _, nl, _ = netlist_for(tmp, meta_for("series", C_F=C, v0_V=5), 0.0, 100.0)
        o = mini_spice(nl, 0.005)
        W0 = 0.5 * C * 25
        Wd = 2 * np.trapezoid(o["i(l1)"] ** 2, o["t"]) + 0.5 * 5 * o["i(l1)"][-1] ** 2 \
            + 0.5 * C * o["v(n2)"][-1] ** 2
        chk("v0 = 5 V: stored energy fully dissipated (rel.)", abs(Wd - W0) / W0, 1e-3)
        # parallel topology: DC divider and KCL
        _, nl, _ = netlist_for(tmp, meta_for("parallel"), V, 300.0)
        o = mini_spice(nl, 0.05)
        Rpar = 1 / (1 / 0.5 + 1 / 1e6)
        vexp = V * Rpar / (1.5 + Rpar)
        chk("parallel: DC divider V(nv)", abs(o["v(nv)"][-1] - vexp), 1e-6)
        chk("parallel: KCL, I(Rs) = I(L1) + V(nv)/Rp at DC",
            abs(o["i(rs)"][-1] - o["i(l1)"][-1] - o["v(nv)"][-1] / 1e6), 1e-6)


def test_netlist_text():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        text, _, _ = netlist_for(tmp, meta_for("series", C_F=2.6e-3), 1.0, 10.0)
        chk("netlist has uic transient and .save", float(
            not (".tran 0 10 0 1 uic" in text and ".save V(vg) I(L1) V(n2)" in text)), 0)
        text, _, _ = netlist_for(tmp, meta_for("series"), 1.0, 10.0)
        chk("no-capacitor netlist has no C element and no n2 node", float(
            bool(re.search(r"^C\d", text, re.M)) or " n2" in text), 0)
        m = meta_for("series", nonlinear=True, lambda_sat_Wb=5, L_sat_H=0.5)
        text, _, _ = netlist_for(tmp, m, 1.0, 10.0)
        line = [ln for ln in text.splitlines() if ln.startswith("L1")][0]
        x = np.array([-4.0, -1.0, 0.5, 1.0, 3.0])
        # evaluate the emitted Flux expression and compare with the MATLAB lam(i)
        expr = line.split("Flux=")[1].replace("limit", "np.clip")
        lam = eval(expr, {"np": np, "x": x})                   # noqa: S307 - own generated text
        isat = 5 / 5
        ref = np.sign(x) * np.where(np.abs(x) <= isat, 5 * np.abs(x),
                                    5 + (np.abs(x) - isat) * 0.5)
        chk("nonlinear Flux expression equals lam(i) of rlc_model.m",
            float(np.max(np.abs(lam - ref))), 1e-12)
        try:
            ng.circuit_from_meta(meta_for("delta"))
            ok = False
        except ValueError:
            ok = True
        chk("invalid topology rejected", float(not ok), 0)
        try:
            ng.write_pwl(tmp / "bad.pwl", [0, 1, 1], [0, 0, 0])
            ok = False
        except ValueError:
            ok = True
        chk("PWL rejects non-increasing time", float(not ok), 0)
        t = np.arange(0, 5.0, 0.5); v = np.sin(t)
        ng.write_pwl(tmp / "r.pwl", t, v)
        pw = np.loadtxt(tmp / "r.pwl")
        chk("PWL round trip", float(np.max(np.abs(pw[:, 1] - v)) + np.max(np.abs(pw[:, 0] - t))), 1e-15)


def write_raw(path, names, t, cols, double=False, utf16=True, plot="Transient Analysis"):
    nvar = 1 + len(cols)
    lines = ["Title: * test", "Date: Thu Dec 10 17:00:00 2026", f"Plotname: {plot}",
             "Flags: real forward", f"No. Variables: {nvar}", f"No. Points: {len(t)}",
             "Offset:   0.0000000000000000e+000", "Command: LTspice test", "Variables:",
             "\t0\ttime\ttime"] + [f"\t{k + 1}\t{n}\tvoltage" for k, n in enumerate(names)]
    head = "\n".join(lines) + "\nBinary:\n"
    hb = head.encode("utf-16-le" if utf16 else "ascii")
    if double:
        body = b"".join(struct.pack("<" + "d" * nvar, tt, *(c[k] for c in cols))
                        for k, tt in enumerate(t))
    else:
        body = b"".join(struct.pack("<d" + "f" * len(cols), tt, *(c[k] for c in cols))
                        for k, tt in enumerate(t))
    Path(path).write_bytes(hb + body)


def test_raw_reader():
    rng = np.random.default_rng(0)
    # irregular, adaptive-like time grid for the underdamped RLC solution
    C, V = 2.6e-3, 1.4
    al = 0.2; wd = np.sqrt(1 / (5 * C) - al ** 2)
    f = lambda t: V / (5 * wd) * np.exp(-al * t) * np.sin(wd * t)
    t = np.unique(np.concatenate([[0.0, 30.0], rng.uniform(0, 30, 2500)]))
    t = t[np.append(True, np.diff(t) < 0.03) | (np.arange(t.size) % 3 == 0)]
    t = np.union1d(t, np.arange(0, 30.0, 0.02))
    grid = np.arange(0.0137, 29.99, 0.1)      # deliberately off the sample grid
    with tempfile.TemporaryDirectory() as d:
        for double, utf16 in [(True, True), (False, True), (True, False)]:
            p = Path(d) / "x.raw"
            write_raw(p, ["I(L1)"], t, [f(t)], double=double, utf16=utf16)
            raw = read_raw(p)
            y = resample(raw, "i(l1)", grid)
            tag = f"{'float64' if double else 'float32'}/{'UTF-16' if utf16 else 'ASCII'}"
            chk(f"raw {tag}: cubic resample vs analytic (rel. to peak)",
                np.max(np.abs(y - f(grid))) / np.max(np.abs(f(grid))),
                1e-5)          # spline bound (w*h)^4/384 ~ 2e-5 at 0.02 s spacing
        # negative time stamps and duplicate times
        tt = t.copy(); tt[5:9] *= -1
        yy = f(t)
        tt = np.insert(tt, 20, tt[20]); yy = np.insert(yy, 20, yy[20])
        write_raw(p, ["I(L1)"], tt, [yy], double=True)
        y = resample(read_raw(p), "i(l1)", grid)
        chk("raw: negative and duplicate time stamps handled",
            np.max(np.abs(y - f(grid))) / np.max(np.abs(f(grid))), 1e-5)
        # failure modes
        for label, payload in [("truncated payload", None), ("short grid", "short")]:
            ok = False
            try:
                if payload is None:
                    write_raw(p, ["I(L1)"], t, [f(t)], double=True)
                    p.write_bytes(p.read_bytes()[:-5])
                    read_raw(p)
                else:
                    write_raw(p, ["I(L1)"], t[t < 10], [f(t[t < 10])], double=True)
                    resample(read_raw(p), "i(l1)", grid)
            except ValueError:
                ok = True
            chk(f"raw: {label} raises ValueError", float(not ok), 0)


def main() -> int:
    print("LTspice-stage checks (no LTspice needed)\n")
    test_netlists_vs_closed_form()
    test_netlist_text()
    test_raw_reader()
    print("\nAll LTspice-stage checks passed." if FAILS == 0 else f"\n{FAILS} check(s) FAILED.")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
