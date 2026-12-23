"""Referee for the series-capacitor cases: exact solution for piecewise-linear V_geo.

Compares I_A from results/matlab and results/ltspice with the exact answer.
Run from the project root:  python -m validation.exact_check
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import expm

from ltspice import netlist_generator as ng


def exact_current(t, v, R, L, C, i0=0.0, v0=0.0):
    A = np.array([[-R / L, -1 / L], [1 / C, 0.0]])
    x = np.array([i0, v0], float)
    out = np.empty(t.size)
    out[0] = i0
    cache = {}
    for k in range(t.size - 1):
        h = t[k + 1] - t[k]
        key = round(h, 9)
        if key not in cache:               # state + input + input slope
            M = np.zeros((4, 4))
            M[:2, :2] = A
            M[0, 2] = 1 / L
            M[2, 3] = 1.0
            cache[key] = expm(M * h)[:2]
        x = cache[key] @ [x[0], x[1], v[k], (v[k + 1] - v[k]) / h]
        out[k + 1] = x[0]
    return out


def main():
    print(f"{'case':<38}{'MATLAB err':>12}{'LTspice err':>13}")
    for m in sorted(Path("results/matlab").glob("*_meta.json")):
        name = m.name.replace("_meta.json", "")
        c = ng.circuit_from_meta(json.loads(m.read_text()))
        if c["topology"] != "series" or c["C"] is None or c["nonlinear"]:
            continue
        ref = pd.read_csv(f"results/matlab/{name}.csv")
        lt = pd.read_csv(f"results/ltspice/{name}.csv")
        ex = exact_current(ref["t"].to_numpy(float), ref["V_geo_V"].to_numpy(float),
                           c["R"], c["L"], c["C"], c["i0"], c["v0"])
        pk = np.max(np.abs(ex)) or 1.0
        err = [np.max(np.abs(d["I_A"].to_numpy(float) - ex)) / pk for d in (ref, lt)]
        print(f"{name:<38}{err[0]:>12.2e}{err[1]:>13.2e}")


if __name__ == "__main__":
    main()
