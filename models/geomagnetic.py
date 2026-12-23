"""Geomagnetic disturbance model.

Produces horizontal geomagnetic field components Bx (geographic north) and
By (geographic east) in nT on a uniform time grid (s). Synthetic profiles are
hypothetical test inputs, not reproductions of specific historical storms.
"""
from dataclasses import dataclass, field, asdict
import numpy as np
import pandas as pd

PROFILES = ("storm", "gaussian", "sinusoid", "step")


@dataclass
class DisturbanceConfig:
    profile: str = "storm"          # one of PROFILES
    amplitude_nT: float = 500.0     # peak horizontal disturbance (signed)
    duration_s: float = 3600.0      # main-phase duration (storm) / window (others)
    onset_s: float = 600.0          # disturbance onset time
    rise_time_s: float = 120.0      # onset time constant (storm, step)
    recovery_time_s: float = 1800.0 # exponential recovery time constant (storm)
    period_s: float = 300.0         # pulsation period (sinusoid)
    azimuth_deg: float = 0.0        # direction of dB, clockwise from north
    background_nT: tuple = (20000.0, 0.0)  # quiet-time (Bx, By)
    dt_s: float = 1.0
    t_end_s: float | None = None    # None -> chosen automatically

    def validate(self):
        if self.profile not in PROFILES:
            raise ValueError(f"profile must be one of {PROFILES}")
        for name in ("duration_s", "rise_time_s", "recovery_time_s", "period_s", "dt_s"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be > 0")
        if self.onset_s < 0:
            raise ValueError("onset_s must be >= 0")

    def end_time(self):
        if self.t_end_s is not None:
            return self.t_end_s
        tail = 4 * self.recovery_time_s if self.profile == "storm" else 0.25 * self.duration_s
        return self.onset_s + self.duration_s + tail

    def to_dict(self):
        return asdict(self)


def envelope(t, cfg: DisturbanceConfig):
    """Dimensionless signed time profile s(t)."""
    t0, D = cfg.onset_s, cfg.duration_s
    if cfg.profile in ("storm", "step"):
        rise = 0.5 * (1 + np.tanh((t - t0 - 2 * cfg.rise_time_s) / cfg.rise_time_s))
        if cfg.profile == "step":
            return rise
        t1 = t0 + D
        rec = np.where(t < t1, 1.0, np.exp(-np.clip(t - t1, 0, None) / cfg.recovery_time_s))
        return rise * rec
    if cfg.profile == "gaussian":
        return np.exp(-0.5 * ((t - (t0 + D / 2)) / (D / 6)) ** 2)
    # sinusoid inside a Hann-tapered window [t0, t0+D]
    inside = (t >= t0) & (t <= t0 + D)
    w = np.where(inside, np.sin(np.pi * (t - t0) / D) ** 2, 0.0)
    return w * np.sin(2 * np.pi * (t - t0) / cfg.period_s)


def generate(cfg: DisturbanceConfig):
    """Return (t, Bx_nT, By_nT) including the background field."""
    cfg.validate()
    t = np.arange(0.0, cfg.end_time() + cfg.dt_s / 2, cfg.dt_s)
    s = cfg.amplitude_nT * envelope(t, cfg)
    az = np.deg2rad(cfg.azimuth_deg)
    bx = cfg.background_nT[0] + s * np.cos(az)
    by = cfg.background_nT[1] + s * np.sin(az)
    return t, bx, by


def load_csv(path, dt_s=None):
    """Import measured data. Required columns: time_s, Bx_nT, By_nT.
    Data are linearly resampled to a uniform grid (needed by the FFT method);
    gaps are interpolated, which the user must judge acceptable."""
    df = pd.read_csv(path).dropna(subset=["time_s", "Bx_nT", "By_nT"]).sort_values("time_s")
    ts = df["time_s"].to_numpy(float)
    dt = dt_s or float(np.median(np.diff(ts)))
    t = np.arange(ts[0], ts[-1] + dt / 2, dt) - ts[0]
    return t, np.interp(t + ts[0], ts, df["Bx_nT"]), np.interp(t + ts[0], ts, df["By_nT"])
