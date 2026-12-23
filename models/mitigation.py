"""Mitigation configurations as explicit, documented model modifications.

These are CONCEPTUAL circuit modifications to the single-loop equivalent. Real
devices (e.g. capacitive neutral blocking with surge bypass and protection
coordination) involve equipment not represented here. In a meshed grid,
blocking GIC at one neutral redistributes it to neighbouring substations;
a single-loop model cannot show that and its effectiveness figures are upper
bounds for the protected transformer only.
"""
from copy import deepcopy

MITIGATIONS = {
    "none": {
        "params": {},
        "principle": "Unmitigated reference case.",
    },
    "neutral_blocking_capacitor": {
        "params": {"C_block_F": 2.5e-3},
        "principle": "Series capacitor in the transformer neutral: zero DC "
                     "admittance, so steady GIC is blocked. Raises neutral "
                     "voltage (v_C ~ V_geo), needs bypass/surge protection; "
                     "may interact with ground-fault protection.",
    },
    "neutral_resistor": {
        "params": {"R_add_ohm": 3.0},
        "principle": "Series resistor in the neutral: reduces GIC by "
                     "R_eq/(R_eq+R_add). Partial reduction; affects grounding "
                     "effectiveness and fault currents.",
    },
    "grounding_resistance_change": {
        "params": {"ground_factor": 2.0},
        "principle": "Scales substation grounding resistance. Illustrates "
                     "sensitivity; deliberately degrading grounding is not a "
                     "recommended practice (safety, fault clearing).",
    },
    "series_line_capacitor": {
        "params": {"C_line_F": 5e-3},
        "principle": "Series compensation capacitor on the line blocks DC on "
                     "that line. In this single-loop model it is mathematically "
                     "equivalent to a series C; in a grid it reroutes GIC.",
    },
}


def apply(name, net_cfg, rlc_cfg, **overrides):
    """Return modified copies (net_cfg, rlc_cfg) for mitigation `name`."""
    if name not in MITIGATIONS:
        raise ValueError(f"unknown mitigation {name}")
    p = {**MITIGATIONS[name]["params"], **overrides}
    net, rlc = deepcopy(net_cfg), deepcopy(rlc_cfg)
    if rlc.topology != "series" and name != "none":
        raise ValueError("mitigations are defined for the series GIC loop")
    def add_series_c(c):
        rlc.C_F = c if rlc.C_F is None else 1 / (1 / rlc.C_F + 1 / c)
    if name == "neutral_blocking_capacitor":
        add_series_c(p["C_block_F"])
    elif name == "series_line_capacitor":
        add_series_c(p["C_line_F"])
    elif name == "neutral_resistor":
        net.R_neutral_extra_ohm += p["R_add_ohm"]
    elif name == "grounding_resistance_change":
        net.R_ground_A_ohm *= p["ground_factor"]
        net.R_ground_B_ohm *= p["ground_factor"]
    if rlc.R_ohm is not None and name in ("neutral_resistor", "grounding_resistance_change"):
        raise ValueError("set rlc.R_ohm=None so R follows the network model")
    return net, rlc
