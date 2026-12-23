"""GIC equivalent DC network: one line between two grounded-wye transformers.

V_geo = integral E . ds. For a uniform field and straight segments:
    V_geo = sum_k (Ex*L_k*cos(az_k) + Ey*L_k*sin(az_k))
Three phases carry GIC in parallel and return through the neutrals/ground:
    R_eq = R_line/3 + R_wA/3 + R_wB/3 + R_gA + R_gB      (per-phase R inputs)
    I_neutral = V_geo / R_eq,   I_phase = I_neutral / 3
This is the quasi-DC resistive model. Dynamics (L, C) live in rlc_model.py.
"""
from dataclasses import dataclass, field, asdict
import numpy as np


@dataclass
class GICNetworkConfig:
    # Line route as (length_km, azimuth_deg from north) segments, A -> B
    segments: list = field(default_factory=lambda: [(200.0, 90.0)])  # east-west
    R_line_ohm_per_km: float = 0.02   # per phase (illustrative, ~400 kV class)
    R_winding_A_ohm: float = 0.5      # per phase, grounded winding at A
    R_winding_B_ohm: float = 0.5
    R_ground_A_ohm: float = 0.2       # substation grounding
    R_ground_B_ohm: float = 0.2
    R_neutral_extra_ohm: float = 0.0  # added by mitigation (neutral resistor)

    def validate(self):
        for L, _ in self.segments:
            if L <= 0:
                raise ValueError("segment length must be > 0")
        for k, v in asdict(self).items():
            if k.startswith("R_") and v < 0:
                raise ValueError(f"{k} must be >= 0")
        if self.R_eq() <= 0:
            raise ValueError("R_eq must be > 0")

    def length_km(self):
        return sum(L for L, _ in self.segments)

    def R_eq(self):
        return (self.R_line_ohm_per_km * self.length_km() / 3
                + (self.R_winding_A_ohm + self.R_winding_B_ohm) / 3
                + self.R_ground_A_ohm + self.R_ground_B_ohm + self.R_neutral_extra_ohm)

    def to_dict(self):
        d = asdict(self)
        d["R_eq_ohm"] = self.R_eq()
        return d


def line_voltage(ex_V_km, ey_V_km, cfg: GICNetworkConfig):
    """Driving voltage V_geo(t) in volts (uniform field assumption)."""
    ln = sum(L * np.cos(np.deg2rad(az)) for L, az in cfg.segments)
    le = sum(L * np.sin(np.deg2rad(az)) for L, az in cfg.segments)
    return np.asarray(ex_V_km) * ln + np.asarray(ey_V_km) * le


def gic_dc(v_geo, cfg: GICNetworkConfig):
    """Quasi-static GIC (A): returns (I_neutral, I_per_phase)."""
    cfg.validate()
    i = np.asarray(v_geo) / cfg.R_eq()
    return i, i / 3
