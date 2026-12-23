"""Drawing of the circuit in the netlist (an illustration, not a Proteus screenshot)."""
from matplotlib.patches import Arc, Circle, Rectangle


def draw(ax, series, R, L, C):
    ink = "black"

    def wire(*pts):
        ax.plot(*zip(*pts), color=ink, lw=1.5)

    def text(x, y, s):
        ax.text(x, y, s, color=ink, fontsize=11, va="center")

    def part(kind, x, y, vertical):
        """Component of length 1 centred on (x, y)."""
        def at(u, w=0.0):
            return (x + w, y + u) if vertical else (x + u, y + w)
        if kind == "C":
            for u in (-0.1, 0.1):
                wire(at(u, -0.3), at(u, 0.3))
            wire(at(-0.5), at(-0.1)); wire(at(0.1), at(0.5))
        elif kind == "R":
            w, h = (0.3, 1) if vertical else (1, 0.3)
            ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, fill=False, ec=ink, lw=1.5))
        elif kind == "L":
            for u in (-0.375, -0.125, 0.125, 0.375):
                t = (90, 270) if vertical else (0, 180)
                ax.add_patch(Arc(at(u), 0.25, 0.25, theta1=t[0], theta2=t[1], ec=ink, lw=1.5))
        else:  # source
            ax.add_patch(Circle((x, y), 0.5, fill=False, ec=ink, lw=1.5))
            if kind == "I":
                ax.annotate("", at(0.35), at(-0.35), arrowprops={"arrowstyle": "->", "color": ink})
            else:
                text(x - 0.08, y + 0.25, "+"); text(x - 0.08, y - 0.25, "−")

    def branch(kind, x, label):
        part(kind, x, 1.5, True)
        wire((x, 0), (x, 1)); wire((x, 2), (x, 3))
        text(x + (0.6 if kind in "IV" else 0.45), 1.5, label)

    if series:
        branch("V", 0, "V_geo(t)")
        for kind, x, label in (("R", 2, f"R = {R:.4g} Ω"), ("L", 4.5, f"L = {L:g} H")):
            part(kind, x, 3, False)
            text(x - 0.6, 3.55, label)
        wire((0, 3), (1.5, 3)); wire((2.5, 3), (4, 3)); wire((5, 3), (7, 3))
        branch("C", 7, f"C = {C:g} F")
        wire((0, 0), (7, 0))
    else:
        branch("I", 0, "I_GIC(t)")
        branch("R", 2.5, f"R = {R:.4g} Ω")
        branch("L", 5, f"L = {L:g} H")
        branch("C", 7.5, f"C = {C:g} F")
        wire((0, 3), (7.5, 3)); wire((0, 0), (7.5, 0))
    for d, y in ((0.35, -0.3), (0.22, -0.42), (0.09, -0.54)):
        wire((-d + 1.2, y), (d + 1.2, y))
    wire((1.2, 0), (1.2, -0.3))
    ax.set_xlim(-1, 9.5); ax.set_ylim(-0.8, 4)
    ax.set_aspect("equal"); ax.axis("off")
