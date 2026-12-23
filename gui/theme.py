"""Colours, fonts and plot styling shared by all pages."""
from matplotlib import rcParams

BG, PANEL, EDGE = "#070a18", "#10142b", "#2b2f5c"
CYAN, AMBER, VIOLET, GREEN, MUTED, TEXT = "#4cc9f0", "#ffb703", "#b794f6", "#5ee6a8", "#8fa3bf", "#e6edf7"
SIGNAL_COLORS = {"V_geo_V": AMBER, "I_A": CYAN, "V_dev_V": VIOLET}
FONT = "Segoe UI"


def apply_plot_style():
    rcParams.update({
        "figure.facecolor": BG, "savefig.facecolor": BG, "axes.facecolor": PANEL,
        "axes.edgecolor": EDGE, "axes.labelcolor": TEXT, "text.color": TEXT,
        "xtick.color": MUTED, "ytick.color": MUTED, "grid.color": EDGE, "axes.grid": True,
        "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.6,
        "legend.facecolor": PANEL, "legend.edgecolor": EDGE, "font.size": 9,
        "font.family": [FONT, "DejaVu Sans"],
        "axes.prop_cycle": __import__("cycler").cycler(color=[CYAN, AMBER, VIOLET, GREEN]),
    })
