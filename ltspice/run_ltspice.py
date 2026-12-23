"""Run the generated netlists in LTspice (batch), read the .raw output and export results.

For each results/matlab/<case>.csv + <case>_meta.json:
  1. write ltspice/netlists/<case>.cir and the V_geo PWL file (netlist_generator),
  2. run  LTspice -b <case>.cir   (skipped with --no-run if a .raw already exists),
  3. read <case>.raw, resample onto the MATLAB time grid,
  4. write results/ltspice/<case>.csv and <case>_meta.json in the MATLAB export format,
so that
    python -m validation.compare_environments --test results/ltspice --label LTspice
works unchanged.

Usage (project root):
    python -m ltspice.run_ltspice
    python -m ltspice.run_ltspice --cases "1h_.*" --ltspice-exe "C:/path/LTspice.exe"
    python -m ltspice.run_ltspice --no-run          # re-process existing .raw files
LTspice location: --ltspice-exe, else $LTSPICE_EXE, else common install paths.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ltspice import netlist_generator as ng
from ltspice.raw_reader import read_raw, resample


# ----------------------------------------------------------------------- LTspice
def find_ltspice(explicit: str | None = None) -> str | None:
    cands = [explicit, os.environ.get("LTSPICE_EXE")]
    local = os.environ.get("LOCALAPPDATA", "")
    cands += [
        os.path.join(local, "Programs", "ADI", "LTspice", "LTspice.exe"),
        r"C:\Program Files\ADI\LTspice\LTspice.exe",
        r"C:\Program Files\LTC\LTspiceXVII\XVIIx64.exe",
        shutil.which("LTspice"), shutil.which("LTspice.exe"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def _read_log(path: Path) -> str:
    if not path.exists():
        return ""
    b = path.read_bytes()
    for enc in ("utf-16", "utf-8", "latin-1"):
        try:
            txt = b.decode(enc)
            if enc == "utf-16" and "\x00" in txt:
                continue
            return txt
        except UnicodeError:
            continue
    return ""


def run_ltspice(exe: str, cir: Path, timeout: float) -> Path:
    raw = cir.with_suffix(".raw")
    if raw.exists():
        raw.unlink()
    p = subprocess.run([exe, "-b", cir.name], cwd=cir.parent, capture_output=True,
                       text=True, timeout=timeout)
    log = _read_log(cir.with_suffix(".log"))
    bad = [ln for ln in log.splitlines()
           if re.search(r"fatal error|singular matrix|time step too small|"
                        r"could not open|unknown (subcircuit|parameter)|syntax error", ln, re.I)]
    if bad or not raw.exists():
        raise RuntimeError(f"LTspice failed for {cir.name} (exit {p.returncode}):\n"
                           + "\n".join(bad[:5] or [(log or p.stdout or p.stderr)[-500:]]))
    return raw


# ----------------------------------------------------------------------- metrics
def compute_metrics(t, i, vdev, t_end) -> tuple[dict, str]:
    """Use the project's own metric definition (models.pipeline) when it can be found."""
    try:
        from models import pipeline as pl
        for fname in ("compute_metrics", "metrics"):
            f = getattr(pl, fname, None)
            if f is None:
                continue
            res = f(np.asarray(t), np.asarray(i), np.asarray(vdev), t_end)
            if hasattr(res, "__dataclass_fields__"):
                from dataclasses import asdict
                res = asdict(res)
            elif not isinstance(res, dict) and hasattr(res, "__dict__"):
                res = dict(vars(res))
            if isinstance(res, dict) and "peak_current_A" in res:
                return {k: (None if (isinstance(v, float) and np.isnan(v)) else v)
                        for k, v in res.items()}, f"models.pipeline.{fname}"
    except Exception as exc:           # noqa: BLE001 - fall through to the honest fallback
        print(f"  [warn] models.pipeline metrics unavailable ({exc!r})")
    i = np.asarray(i); vdev = np.asarray(vdev)
    return ({"peak_current_A": float(np.max(np.abs(i))),
             "rms_current_A": float(np.sqrt(np.mean(i ** 2))),
             "peak_voltage_deviation_V": float(np.max(np.abs(vdev))),
             "settling_time_after_disturbance_s": None},
            "fallback (peak/RMS only; settling time not computed)")


# ------------------------------------------------------------------- one case
def process_case(info: dict, src: Path, out: Path, exe: str | None, run: bool,
                 timeout: float, interp: str) -> dict:
    name, c = info["name"], info["circuit"]
    meta = json.loads((src / f"{name}_meta.json").read_text())
    df = pd.read_csv(src / f"{name}.csv")
    t = df["t"].to_numpy(float)

    t0 = time.time()
    raw_path = info["cir"].with_suffix(".raw")
    if run:
        raw_path = run_ltspice(exe, info["cir"], timeout)
    elif not raw_path.exists():
        raise FileNotFoundError(f"{raw_path} missing (run without --no-run)")
    raw = read_raw(raw_path)
    elapsed = time.time() - t0

    if c["topology"] == "series":
        i = resample(raw, "I(L1)", t, interp)
        vC = resample(raw, "V(n2)", t, interp) if c["C"] is not None else None
    else:
        i = resample(raw, "I(Rs)", t, interp)
        vC = None
    vdev = vC if vC is not None else i * (c["R_ground_A"] + c["R_neutral_extra"])

    res = df.copy()
    res["I_A"] = i
    res["V_dev_V"] = vdev
    out.mkdir(parents=True, exist_ok=True)
    res.to_csv(out / f"{name}.csv", index=False)

    d = meta["configs"]["disturbance"]
    t_end = d["onset_s"] + d["duration_s"]
    met, src_note = compute_metrics(t, i, vdev, t_end)
    m = dict(meta)
    m["environment"] = "LTspice (batch, .tran uic)" if run else "LTspice (processed from existing .raw)"
    m["created_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    m["metrics"] = met
    m["metrics_source"] = src_note
    (out / f"{name}_meta.json").write_text(json.dumps(m, indent=2))

    def nd(a, b):
        den = float(np.max(np.abs(b))) or 1.0
        return float(np.max(np.abs(np.asarray(a) - np.asarray(b)))) / den
    return {"name": name, "dI": nd(i, df["I_A"]), "dV": nd(vdev, df["V_dev_V"]),
            "points": int(raw["time"].size), "sec": elapsed, "metrics_source": src_note}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--src", default="results/matlab")
    ap.add_argument("--out", default="results/ltspice")
    ap.add_argument("--netlists", default="ltspice/netlists")
    ap.add_argument("--cases", default=".*", help="regex on case name")
    ap.add_argument("--ltspice-exe", default=None)
    ap.add_argument("--no-run", action="store_true")
    ap.add_argument("--timeout", type=float, default=1800.0, help="per-case seconds")
    ap.add_argument("--max-step", type=float, default=None, help=".tran Tmax [s]")
    ap.add_argument("--interp", choices=["cubic", "linear"], default="cubic")
    a = ap.parse_args(argv)

    src, out, nets = Path(a.src), Path(a.out), Path(a.netlists)
    cases = [c for c in ng.generate_all(src, nets, a.max_step) if re.fullmatch(a.cases, c["name"])]
    if not cases:
        print("no cases match", a.cases)
        return 1
    exe = None
    if not a.no_run:
        exe = find_ltspice(a.ltspice_exe)
        if exe is None:
            print("LTspice executable not found. Netlists were written to", nets,
                  "\nSet --ltspice-exe or $LTSPICE_EXE, or run them manually (see ltspice_guide.md)"
                  " and rerun with --no-run.")
            return 2
        print("LTspice:", exe)
    print(f"{'case':<38}{'dI/Ipk':>10}{'dVdev/Vpk':>11}{'points':>10}{'time[s]':>9}")
    fails = 0
    for info in cases:
        try:
            r = process_case(info, src, out, exe, not a.no_run, a.timeout, a.interp)
            print(f"{r['name']:<38}{r['dI']:>10.2e}{r['dV']:>11.2e}{r['points']:>10d}{r['sec']:>9.1f}")
        except Exception as exc:       # noqa: BLE001 - keep going, report at the end
            fails += 1
            print(f"{info['name']:<38} FAILED: {exc}")
    print("Done." if not fails else f"Done with {fails} failure(s).", "Results in", out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
