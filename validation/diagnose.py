"""Where and what is the LTspice error? Run: py -m validation.diagnose [case]"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ltspice import netlist_generator as ng
from ltspice.raw_reader import read_raw
from validation.exact_check import exact_current


def main(name="10min_series_line_capacitor"):
    c = ng.circuit_from_meta(json.loads(Path(f"results/matlab/{name}_meta.json").read_text()))
    ref = pd.read_csv(f"results/matlab/{name}.csv")
    t, v = ref["t"].to_numpy(float), ref["V_geo_V"].to_numpy(float)
    lt = pd.read_csv(f"results/ltspice/{name}.csv")["I_A"].to_numpy(float)
    p = {k: c[k] for k in ("R", "L", "C", "i0", "v0")}
    ex = exact_current(t, v, **p)
    e = lt - ex
    k = int(np.argmax(np.abs(e)))
    pk = np.max(np.abs(ex))
    print(f"{name}: R={p['R']:.6g} L={p['L']:.6g} C={p['C']:.6g}  V_geo(0)={v[0]:.3e}")
    print(f"peak |I|={pk:.4e}  max err={abs(e[k]):.3e} at t={t[k]:g} s "
          f"(exact {ex[k]:.5e}, LTspice {lt[k]:.5e})")
    for lo, hi in ((0, 30), (30, np.inf)):
        s = (t >= lo) & (t < hi)
        print(f"  t in [{lo}, {hi}): max err/peak = {np.max(np.abs(e[s])) / pk:.2e}")

    print("Which single change to the exact model explains the error?")
    trials = {f"{q} (relative)": exact_current(t, v, **{**p, q: p[q] * 1.001}) for q in "RLC"}
    trials["time delay (s)"] = exact_current(t, np.interp(t - 0.001, t, v), **p)
    trials["current gain"] = ex * 1.001
    for label, y in trials.items():
        d = (y - ex) / 0.001
        a = float(d @ e / (d @ d))
        left = np.linalg.norm(e - a * d) / np.linalg.norm(e)
        print(f"  {label:<18} fitted = {a:+.3e}   explains {100 * (1 - left ** 2):5.1f}%")

    raw = read_raw(f"ltspice/netlists/{name}.raw")
    tr = np.abs(raw["time"])
    dv = raw["v(vg)"] - np.interp(tr, t, v)
    j = int(np.argmax(np.abs(dv)))
    print(f"LTspice V(vg) vs PWL data: max diff {abs(dv[j]):.3e} V at t={tr[j]:.6g} s")


if __name__ == "__main__":
    main(*sys.argv[1:])
