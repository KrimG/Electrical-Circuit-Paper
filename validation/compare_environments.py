"""Compare a test environment (MATLAB, Simulink, LTspice) against the Python
reference, case by case. Both folders hold <scenario>_<mitigation>.csv with the
reference column names (t, V_geo_V, I_A, V_dev_V, ...). Different time grids are
handled by interpolating the test signal onto the reference grid.

    python -m validation.compare_environments --test results/matlab --label MATLAB

Writes <test>/comparison_vs_python.csv and .md. Exit code 1 if any case fails.
"""
import argparse, glob, json, os, sys
import numpy as np
import pandas as pd

SIGNALS = ["Ex_V_km", "Ey_V_km", "V_geo_V", "I_gic_quasistatic_A", "I_A", "V_dev_V"]
METRICS = ["peak_current_A", "rms_current_A", "peak_voltage_deviation_V",
           "settling_time_after_disturbance_s"]


def compare_signal(t_ref, y_ref, t_test, y_test):
    y = np.interp(t_ref, t_test, y_test)
    err = y - y_ref
    scale = np.max(np.abs(y_ref))
    if scale < 1e-12:
        scale = 1.0  # avoid dividing by ~0; error is then absolute
    return {"max_abs_err": float(np.max(np.abs(err))),
            "max_err_norm": float(np.max(np.abs(err)) / scale),
            "nrmse": float(np.sqrt(np.mean(err ** 2)) / scale)}


def md_table(df):
    """Markdown table without the optional 'tabulate' dependency."""
    def fmt(v):
        if isinstance(v, (bool, np.bool_)):
            return "PASS" if v else "FAIL"
        if isinstance(v, (float, np.floating)):
            return "n/a" if np.isnan(v) else f"{v:.2e}"
        return str(v)
    lines = ["| " + " | ".join(df.columns) + " |",
             "|" + "|".join("---" for _ in df.columns) + "|"]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def load_metrics(stem):
    p = f"{stem}_meta.json"
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return json.load(f).get("metrics", {}) or {}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="results/python")
    ap.add_argument("--test", required=True)
    ap.add_argument("--label", default="test")
    ap.add_argument("--tol", type=float, default=1e-3,
                    help="pass threshold on normalised max error of I_A and V_dev_V")
    a = ap.parse_args(argv)

    rows, missing = [], []
    for ref_csv in sorted(glob.glob(os.path.join(a.ref, "*.csv"))):
        name = os.path.basename(ref_csv)
        if name.startswith(("summary", "comparison")):
            continue
        test_csv = os.path.join(a.test, name)
        if not os.path.exists(test_csv):
            missing.append(name)
            continue
        r, s = pd.read_csv(ref_csv), pd.read_csv(test_csv)
        case = name[:-4]
        row = {"case": case}
        for sig in SIGNALS:
            if sig in r and sig in s:
                c = compare_signal(r.t.to_numpy(), r[sig].to_numpy(), s.t.to_numpy(), s[sig].to_numpy())
                row[f"{sig}_max_err_norm"] = c["max_err_norm"]
                row[f"{sig}_nrmse"] = c["nrmse"]
        mr, ms = load_metrics(ref_csv[:-4]), load_metrics(test_csv[:-4])
        for m in METRICS:
            vr, vs = mr.get(m), ms.get(m)
            if vr is None or vs is None or (isinstance(vr, float) and np.isnan(vr)):
                continue
            row[f"{m}_rel_diff"] = abs(vs - vr) / max(abs(vr), 1e-12)
        gate = [row.get(f"{k}_max_err_norm", np.inf) for k in ("I_A", "V_dev_V")]
        row["pass"] = bool(max(gate) <= a.tol)
        rows.append(row)

    if not rows:
        print(f"No matching cases between {a.ref} and {a.test}")
        return 1
    df = pd.DataFrame(rows)
    out = os.path.join(a.test, "comparison_vs_python")
    df.to_csv(out + ".csv", index=False)
    cols = ["case", "V_geo_V_max_err_norm", "I_A_max_err_norm", "I_A_nrmse",
            "V_dev_V_max_err_norm", "peak_current_A_rel_diff", "pass"]
    cols = [c for c in cols if c in df]
    with open(out + ".md", "w", encoding="utf-8") as f:
        f.write(f"# {a.label} vs Python reference\n\n")
        f.write(f"Pass criterion: normalised max error of I_A and V_dev_V <= {a.tol:g}.\n")
        f.write("Errors are normalised by the reference signal's peak |value|.\n\n")
        f.write(md_table(df[cols]) + "\n")
        if missing:
            f.write(f"\nMissing in {a.label}: {', '.join(missing)}\n")
    pd.set_option("display.width", 200)
    print(df[cols].to_string(index=False, float_format=lambda v: f"{v:.2e}"))
    print(f"\n{df['pass'].sum()}/{len(df)} cases pass; report: {out}.md")
    if missing:
        print(f"Missing in {a.label}: {missing}")
    return 0 if df["pass"].all() and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
