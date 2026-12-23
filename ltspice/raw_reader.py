"""Minimal reader for LTspice binary .raw files (single transient plot).

Layout handled
  * header: UTF-16LE (LTspice) or ASCII/UTF-8 text, ending in ``Binary:\\n``
  * payload, chosen by size: time float64 + other variables float32 (default), or all
    variables float64 (``.options numdgt=15``).
Not handled: stepped (.step) runs, AC/complex data, ``Values:`` ASCII raw files,
fast-access files. These raise ValueError instead of returning wrong data.
Variable names are returned lower-cased, e.g. ``i(l1)``, ``v(n2)``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np


def read_raw(path) -> dict:
    data = Path(path).read_bytes()
    if data[:2] == b"\xff\xfe":
        data = data[2:]
    utf16 = len(data) > 1 and data[1:2] == b"\x00"
    marker = "Binary:\n".encode("utf-16-le" if utf16 else "ascii")
    idx = data.find(marker)
    if idx < 0:
        if (b"V\x00a\x00l\x00u\x00e\x00s\x00:" in data) or (b"Values:" in data):
            raise ValueError("ASCII 'Values:' raw files are not supported (use binary raw)")
        raise ValueError("no 'Binary:' marker found; not a binary LTspice raw file")
    header = data[:idx].decode("utf-16-le" if utf16 else "latin-1")
    payload = data[idx + len(marker):]

    lines = header.replace("\r\n", "\n").split("\n")
    info, names, in_vars = {}, [], False
    for ln in lines:
        if in_vars:
            parts = ln.strip().split("\t") if "\t" in ln else ln.split()
            if len(parts) >= 2 and parts[0].isdigit():
                names.append(parts[1].lower())
            continue
        if ":" in ln:
            k, _, v = ln.partition(":")
            info[k.strip().lower()] = v.strip()
            if k.strip().lower() == "variables":
                in_vars = True
    flags = info.get("flags", "").lower()
    if "complex" in flags or "fastaccess" in flags:
        raise ValueError(f"unsupported raw flags: {flags!r}")
    if "transient" not in info.get("plotname", "").lower():
        raise ValueError(f"expected a transient plot, got {info.get('plotname')!r}")
    nvar = int(info["no. variables"])
    npts = int(info["no. points"])
    if len(names) != nvar:
        raise ValueError(f"header lists {len(names)} variables, expected {nvar}")

    n = len(payload)
    row_mixed = 8 + 4 * (nvar - 1)
    row_double = 8 * nvar
    if n == npts * row_mixed:
        dt = np.dtype([("v0", "<f8")] + [(f"v{k}", "<f4") for k in range(1, nvar)])
    elif n == npts * row_double:
        dt = np.dtype([(f"v{k}", "<f8") for k in range(nvar)])
    else:
        raise ValueError(f"payload size {n} B matches neither float32 ({npts * row_mixed}) "
                         f"nor float64 ({npts * row_double}) layout for {npts} points; "
                         "stepped or truncated file?")
    arr = np.frombuffer(payload, dtype=dt, count=npts)
    out = {names[k]: np.asarray(arr[f"v{k}"], dtype=float) for k in range(nvar)}
    if "time" not in out:
        raise ValueError("no 'time' variable in raw file")
    return out


def resample(raw: dict, name: str, t_grid, kind: str = "cubic") -> np.ndarray:
    """Interpolate one raw variable onto ``t_grid``.

    LTspice can write negative time stamps for some points; the absolute value is the
    real time. Duplicate times (re-visited points) keep the last value.
    """
    from scipy.interpolate import CubicSpline

    key = name.lower()
    if key not in raw:
        raise KeyError(f"{name!r} not in raw file; available: {sorted(raw)}")
    t = np.abs(raw["time"])
    y = raw[key]
    order = np.argsort(t, kind="stable")
    t, y = t[order], y[order]
    keep = np.append(np.diff(t) > 0, True)               # drop earlier duplicates
    t, y = t[keep], y[keep]
    t_grid = np.asarray(t_grid, dtype=float)
    if t_grid[0] < t[0] - 1e-9 or t_grid[-1] > t[-1] + 1e-9:
        raise ValueError(f"raw covers [{t[0]:g}, {t[-1]:g}] s but grid needs "
                         f"[{t_grid[0]:g}, {t_grid[-1]:g}] s (simulation stopped early?)")
    if kind == "linear":
        return np.interp(t_grid, t, y)
    return CubicSpline(t, y)(t_grid)
