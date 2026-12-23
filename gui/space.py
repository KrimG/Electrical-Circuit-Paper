"""Decorative space artwork (illustrative only, not simulation data)."""
import math
import random
import tkinter as tk

from gui import theme as th


def stars(c, w, h, n, seed=7):
    rnd = random.Random(seed)
    for _ in range(n):
        x, y, r = rnd.random() * w, rnd.random() * h, rnd.choice((0.5, 0.5, 0.8, 1.4))
        c.create_oval(x - r, y - r, x + r, y + r, width=0,
                      fill=rnd.choice(("#ffffff", "#9fb4ff", "#6f78b8", "#ffd9a0")), tags="bg")


def disc(c, x, y, r, fill, outline="", width=0, tags="bg"):
    c.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=outline, width=width, tags=tags)


class StormBanner(tk.Canvas):
    """Sun, coronal mass ejection, magnetosphere and Earth."""

    def __init__(self, parent, height=130):
        super().__init__(parent, height=height, width=1, bg="#05071a", highlightthickness=0)
        self.phase, self.h = 0.0, height
        self.bind("<Configure>", lambda _: self.scene())
        self.job = self.after(100, self.tick)

    def destroy(self):
        self.after_cancel(self.job)
        super().destroy()

    def scene(self):
        self.delete("all")
        w, h = self.winfo_width(), self.h
        stars(self, w, h, 160)
        for r, color in ((118, "#1d0f22"), (100, "#3a1726"), (84, "#7a2d1d"),
                         (70, "#d9621a"), (58, "#ffb703"), (42, "#ffe08a")):
            disc(self, -10, h / 2, r, color)
        ex, ey = w - 110, h / 2
        for k, color in enumerate(("#4cc9f0", "#3a6fb0", "#2a3f78")):
            r = 50 + 14 * k
            self.create_arc(ex - r, ey - r, ex + r + 30 * k, ey + r, start=95, extent=170,
                            style="arc", outline=color, width=2, tags="bg")
        disc(self, ex, ey, 34, "#1b5fb5", "#7fd4ff", 2)
        for dx, dy, r in ((-10, -8, 11), (9, 7, 13), (12, -15, 6)):
            disc(self, ex + dx, ey + dy, r, "#2e9e6b")
        for x, label in ((130, "Coronal mass ejection"), (ex - 190, "Magnetosphere")):
            self.create_text(x, h - 14, text=label, fill=th.MUTED, anchor="w",
                             font=(th.FONT, 9), tags="bg")

    def tick(self):
        self.delete("cme")
        w, h = self.winfo_width(), self.h
        span = max(w - 260, 100)
        for k in range(4):
            f = (self.phase + k / 4) % 1.0
            x, r = 70 + f * span, 22 + 40 * f
            color = ("#ffd166", "#ff9f45", "#ef6f6c", "#b794f6")[min(int(f * 4), 3)]
            self.create_arc(x - r, h / 2 - r, x + r, h / 2 + r, start=-55, extent=110,
                            style="arc", outline=color, width=3 if f < 0.6 else 2, tags="cme")
        self.phase = (self.phase + 0.004) % 1.0
        self.job = self.after(40, self.tick)


class SidebarSky(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=1, height=1, bg=th.PANEL, highlightthickness=0)
        self.bind("<Configure>", lambda _: self.scene())

    def scene(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        stars(self, w, h, 90, seed=3)
        x, y = w / 2, h - 60
        self.create_oval(x - 95, y - 32, x + 95, y + 32, outline=th.EDGE, width=1)
        disc(self, x, y, 28, "#d9764a", "#ffb38a", 1)
        disc(self, x - 8, y - 6, 7, "#b9573a")
        disc(self, x + 84, y - 15, 5, th.CYAN)
