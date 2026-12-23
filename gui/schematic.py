"""Draw the circuit described by a generated netlist (series or parallel layout)."""
import numpy as np

INK = "#e6edf7"


def parse(text):
    params, elems = {}, {}
    for line in text.splitlines():
        s = line.split()
        if not s or s[0].startswith("*"):
            continue
        if s[0].lower() == ".param":
            k, v = s[1].split("=")
            params[k] = f"{float(v):.4g}"
        elif not s[0].startswith("."):
            val = "nonlinear" if "Flux=" in line else s[3]
            elems[s[0]] = params.get(val.strip("{}"), val)
    return elems


def part(ax, kind, a, b, label):
    """Two-terminal symbol between points a and b (horizontal or vertical)."""
    a, b = np.array(a, float), np.array(b, float)
    u = (b - a) / np.linalg.norm(b - a)
    n = np.array([-u[1], u[0]])
    mid = (a + b) / 2

    def line(*pts):
        ax.plot(*np.array(pts).T, color=INK, lw=1.5)

    def at(x, y=0.0):
        return mid + u * x + n * y

    half = 0.12 if kind == "C" else 0.6
    line(a, at(-half))
    line(at(half), b)
    if kind == "R":
        line(*[at(x, y) for x, y in zip(np.linspace(-0.6, 0.6, 9), [0, .2, -.2, .2, -.2, .2, -.2, .2, 0])])
    elif kind == "L":
        for c in (-0.45, -0.15, 0.15, 0.45):
            th = np.linspace(np.pi, 0, 20)
            line(*[at(c + 0.15 * np.cos(q), 0.22 * np.sin(q)) for q in th])
    elif kind == "C":
        for x in (-half, half):
            line(at(x, -0.35), at(x, 0.35))
    else:  # voltage source
        th = np.linspace(0, 2 * np.pi, 60)
        line(*[at(0.6 * np.cos(q), 0.6 * np.sin(q)) for q in th])
        ax.text(*at(0.3), "+", color=INK, ha="center", va="center")
        ax.text(*at(-0.3), "−", color=INK, ha="center", va="center")
    offset = np.array([0, 0.55]) if abs(u[0]) > 0.5 else np.array([0.8, 0])
    ax.text(*(mid + offset), label, color="#4cc9f0", fontsize=9,
            ha="center" if abs(u[0]) > 0.5 else "left", va="center")


def draw(ax, text):
    e = parse(text)
    wire = lambda *p: ax.plot(*np.array(p).T, color=INK, lw=1.5)
    part(ax, "V", (0, 0), (0, 3), "Vgeo(t)\nPWL")
    if "Rloop" in e:
        part(ax, "R", (0, 3), (4, 3), f"Rloop {e['Rloop']} Ω")
        part(ax, "L", (4, 3), (8, 3), f"L1 {e['L1']} H")
        if "C1" in e:
            part(ax, "C", (8, 3), (8, 0), f"C1 {e['C1']} F")
        else:
            wire((8, 3), (8, 0))
        wire((8, 0), (0, 0))
    else:
        part(ax, "R", (0, 3), (4, 3), f"Rs {e['Rs']} Ω")
        part(ax, "C", (4, 3), (4, 0), f"Cs {e['Cs']} F")
        wire((4, 3), (10, 3))
        part(ax, "R", (7, 3), (7, 0), f"Rp {e['Rp']} Ω")
        part(ax, "L", (10, 3), (10, 1.5), f"L1 {e['L1']} H")
        part(ax, "R", (10, 1.5), (10, 0), f"RL {e['RL']} Ω")
        wire((10, 0), (0, 0))
    for dy, w in ((0, 0.35), (-0.15, 0.22), (-0.3, 0.1)):
        wire((2 - w, -0.4 + dy), (2 + w, -0.4 + dy))
    wire((2, 0), (2, -0.4))
    ax.set_aspect("equal")
    ax.margins(0.12)
    ax.axis("off")
