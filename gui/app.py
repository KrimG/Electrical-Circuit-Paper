"""Stage 5, part 1: dashboard, plots, comparison, mitigation, runner and export."""
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
import pandas as pd
from matplotlib import style
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from gui.configuration import SetupPage
from gui.proteus_page import ProteusPage
from gui.schematic import draw
from gui import theme as th
from gui.space import SidebarSky, StormBanner

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
NAVY, PANEL, CYAN, MUTED = th.BG, th.PANEL, th.CYAN, th.MUTED
HINTS = {"Dashboard": "Key results for the selected case",
         "Scenario setup": "Define a storm, network and circuit, then run it",
         "Results and comparison": "The same case across simulation environments",
         "Mitigation analysis": "Peak current reduction against the unmitigated case",
         "LTspice circuit": "Circuit and netlist used for the selected case",
         "Run simulations": "Run MATLAB, Simulink and LTspice and compare them",
         "Proteus simulation": "Proteus measurements against the Python reference"}
SIGNALS = {"V_geo_V": "Geoelectric voltage (V)", "I_A": "Current (A)",
           "V_dev_V": "Voltage deviation (V)"}
METRICS = {"peak_current_A": "Peak current (A)", "rms_current_A": "RMS current (A)",
           "peak_voltage_deviation_V": "Peak voltage deviation (V)",
           "settling_time_after_disturbance_s": "Settling time (s)"}
COMMANDS = {"Run Simulink (all cases)": ["matlab", "-batch",
                                         "addpath('simulink'); model_creation; run_simulink_scenarios"],
            "Compare Simulink with Python": ["validation.compare_environments", "--test",
                                             "results/simulink", "--label", "Simulink"],
            "Run MATLAB (all cases)": ["matlab", "-batch", "run('matlab/main_simulation.m')"],
            "Run LTspice (all cases)": ["ltspice.run_ltspice"],
            "Compare LTspice with Python": ["validation.compare_environments", "--test",
                                            "results/ltspice", "--label", "LTspice"],
            "Check netlists (no LTspice)": ["validation.verify_ltspice"]}


def fmt(x):
    return "n/a" if x is None else f"{x:.4g}"


def load_results():
    """{environment: {case: meta}} for every folder under results/."""
    found = {}
    for m in sorted(RESULTS.glob("*/*_meta.json")):
        case = m.name[:-len("_meta.json")]
        if m.with_name(case + ".csv").exists():
            found.setdefault(m.parent.name, {})[case] = json.loads(m.read_text())
    return found


def reduction(cases, case):
    """Peak-current reduction against the unmitigated case of the same duration."""
    base = cases.get(case.split("_")[0] + "_none", {}).get("metrics", {})
    a, b = base.get("peak_current_A"), cases[case].get("metrics", {}).get("peak_current_A")
    return None if not a or b is None else 100 * (1 - b / a)


class App(ProteusPage, SetupPage, ctk.CTk):
    results_dir = RESULTS

    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=NAVY)
        style.use("dark_background")
        th.apply_plot_style()
        self.title("Solar storm GIC simulator")
        self.geometry("1280x780")
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.data, self.proc, self.log = load_results(), None, queue.Queue()
        self.env = ctk.StringVar(value="matlab" if "matlab" in self.data
                                 else next(iter(self.data), ""))
        self.case = ctk.StringVar()
        self.init_setup()

        side = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        side.grid(row=0, column=0, rowspan=3, sticky="ns")
        ctk.CTkLabel(side, text="Solar storm GIC", font=(th.FONT, 22, "bold"),
                     text_color=th.TEXT).pack(anchor="w", padx=18, pady=(20, 0))
        ctk.CTkLabel(side, text="RLC response and mitigation", font=(th.FONT, 12),
                     text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 22))
        self.nav = {}
        for name, page in [("Dashboard", self.dashboard), ("Scenario setup", self.setup),
                           ("Results and comparison", self.compare),
                           ("Mitigation analysis", self.mitigation), ("LTspice circuit", self.circuit),
                           ("Run simulations", self.runner), ("Proteus simulation", self.proteus)]:
            button = ctk.CTkButton(side, text=name, width=220, height=40, anchor="w",
                                   font=(th.FONT, 14), fg_color="transparent", hover_color=th.EDGE,
                                   command=lambda p=page: self.show(p))
            button.pack(padx=10, pady=3)
            self.nav[name] = (page, button)
        SidebarSky(side).pack(fill="both", expand=True, pady=(16, 0))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=1, sticky="ew", padx=16, pady=10)
        heading = ctk.CTkFrame(bar, fg_color="transparent")
        heading.pack(side="top", fill="x", pady=(0, 10))
        self.title_label = ctk.CTkLabel(heading, font=(th.FONT, 24, "bold"), text_color=th.TEXT)
        self.title_label.pack(side="left")
        self.hint = ctk.CTkLabel(heading, font=(th.FONT, 13), text_color=MUTED)
        self.hint.pack(side="left", padx=14)
        self.env_menu = ctk.CTkOptionMenu(bar, variable=self.env, command=self.refresh)
        self.case_menu = ctk.CTkOptionMenu(bar, variable=self.case, width=300,
                                           command=lambda _: self.show(self.page))
        self.env_menu.pack(side="left")
        self.case_menu.pack(side="left", padx=10)
        ctk.CTkButton(bar, text="Reload results", command=self.reload).pack(side="right")
        ctk.CTkButton(bar, text="Export summary CSV",
                      command=self.export).pack(side="right", padx=10)
        self.status = ctk.CTkLabel(self, text="Ready", text_color=MUTED, anchor="w")
        self.status.grid(row=2, column=1, sticky="ew", padx=16)
        self.progress = ctk.CTkProgressBar(self, mode="indeterminate", height=5,
                                           progress_color=CYAN, fg_color=th.EDGE)
        self.progress.grid(row=3, column=1, sticky="ew", padx=16, pady=(0, 8))
        self.progress.grid_remove()
        self.busy = False
        self.body, self.page = None, self.dashboard
        self.refresh()
        self.after(100, self.poll)

    # ---------------------------------------------------------------- state
    def refresh(self, _=None):
        cases = list(self.data.get(self.env.get(), {}))
        self.env_menu.configure(values=list(self.data) or [""])
        self.case_menu.configure(values=cases or [""])
        if self.case.get() not in cases:
            self.case.set(cases[0] if cases else "")
        self.show(self.page)

    def reload(self):
        try:
            self.data = load_results()
        except (OSError, ValueError) as exc:
            self.status.configure(text=f"Could not load results: {exc}")
            return
        if self.env.get() not in self.data:
            self.env.set(next(iter(self.data), ""))
        self.refresh()

    def show(self, page):
        self.page = page
        for name, (target, button) in self.nav.items():
            active = target == page
            button.configure(fg_color=th.EDGE if active else "transparent",
                             text_color=CYAN if active else th.TEXT)
            if active:
                self.title_label.configure(text=name)
                self.hint.configure(text=HINTS[name])
        if self.body:
            self.body.destroy()
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=1, sticky="nsew", padx=16)
        if page not in (self.runner, self.setup, self.proteus) and not self.case.get():
            ctk.CTkLabel(self.body, text="No results found. Run a simulation, then reload.").pack(pady=60)
        else:
            page()

    def frame(self, env=None):
        return pd.read_csv(RESULTS / (env or self.env.get()) / f"{self.case.get()}.csv")

    def figure(self, rows, parent=None):
        parent = parent or self.body
        fig = Figure(facecolor=NAVY, layout="constrained")
        axes = fig.subplots(rows, 1, sharex=rows > 1, squeeze=False)[:, 0]
        for ax in axes:
            ax.set_facecolor(PANEL)
            ax.grid(alpha=0.2)
        canvas = FigureCanvasTkAgg(fig, parent)
        tools = NavigationToolbar2Tk(canvas, parent, pack_toolbar=False)
        for widget in (tools, *tools.winfo_children()):
            widget.configure(background="#a9b1da")
        tools.pack(side="bottom", fill="x")
        canvas.get_tk_widget().pack(fill="both", expand=True)
        return axes

    # ---------------------------------------------------------------- pages
    def dashboard(self):
        cases = self.data[self.env.get()]
        met = cases[self.case.get()].get("metrics", {})
        StormBanner(self.body).pack(fill="x", padx=3, pady=(0, 8))
        cfg = cases[self.case.get()].get("configs", {})
        d, rlc = cfg.get("disturbance", {}), cfg.get("rlc", {})
        info = [("Environment", self.env.get()), ("Mitigation", str(cfg.get("mitigation", "n/a")).replace("_", " ")),
                ("Storm (nT)", d.get("amplitude_nT", "n/a")), ("Duration (s)", d.get("duration_s", "n/a")),
                ("R_eq (Ω)", fmt(cfg.get("R_eq_ohm"))), ("L (H)", rlc.get("L_H", "n/a")),
                ("C (F)", rlc.get("C_F") or "none")]
        ctk.CTkLabel(self.body, text="     ".join(f"{k}: {v}" for k, v in info), anchor="w",
                     fg_color=PANEL, corner_radius=8, height=34, font=(th.FONT, 12),
                     text_color=th.TEXT).pack(fill="x", padx=3, pady=(0, 8))
        cards = ctk.CTkFrame(self.body, fg_color="transparent")
        cards.pack(fill="x", pady=(0, 8))
        red = reduction(cases, self.case.get())
        items = [(label, fmt(met.get(k))) for k, label in METRICS.items()]
        items.append(("Peak current reduction (%)", fmt(red)))
        colors = [CYAN, CYAN, th.VIOLET, th.AMBER, th.GREEN]
        for n, ((label, value), color) in enumerate(zip(items, colors)):
            cards.grid_columnconfigure(n, weight=1, uniform="card")
            card = ctk.CTkFrame(cards, fg_color=PANEL, border_width=1, border_color=th.EDGE)
            card.grid(row=0, column=n, sticky="nsew", padx=3)
            ctk.CTkFrame(card, height=4, fg_color=color).pack(fill="x", padx=12, pady=(8, 0))
            ctk.CTkLabel(card, text=value, text_color=color,
                         font=(th.FONT, 28, "bold")).pack(anchor="w", padx=14, pady=(6, 0))
            ctk.CTkLabel(card, text=label, text_color=MUTED,
                         font=(th.FONT, 11)).pack(anchor="w", padx=14, pady=(0, 10))
        df = self.frame()
        for ax, (col, label) in zip(self.figure(3), SIGNALS.items()):
            ax.plot(df["t"], df[col], color=th.SIGNAL_COLORS[col])
            ax.fill_between(df["t"], df[col], color=th.SIGNAL_COLORS[col], alpha=0.12)
            ax.set_title(label, loc="left", fontsize=10)
        ax.set_xlabel("Time (s)")

    def compare(self):
        axes = self.figure(2)
        for env, cases in self.data.items():
            if self.case.get() in cases:
                df = self.frame(env)
                for ax, col in zip(axes, ("I_A", "V_dev_V")):
                    ax.plot(df["t"], df[col], label=env, lw=1)
        for ax, col in zip(axes, ("I_A", "V_dev_V")):
            ax.set_ylabel(SIGNALS[col])
            ax.legend()
        axes[-1].set_xlabel("Time (s)")

    def mitigation(self):
        cases = self.data[self.env.get()]
        prefix = self.case.get().split("_")[0] + "_"
        names = [c for c in cases if c.startswith(prefix)]
        values = [reduction(cases, c) for c in names]
        ax = self.figure(1)[0]
        pairs = [(c[len(prefix):].replace("_", " "), v) for c, v in zip(names, values) if v is not None]
        if pairs:
            bars = ax.barh(*zip(*pairs), color=CYAN)
            ax.bar_label(bars, fmt="%.2f%%", padding=3)
        ax.set_xlabel(f"Peak current reduction vs. no mitigation, {prefix[:-1]} cases (%)")
        ax.margins(x=0.15)

    def circuit(self):
        path = ROOT / "ltspice" / "netlists" / f"{self.case.get()}.cir"
        if not path.exists():
            ctk.CTkLabel(self.body, text=f"No netlist for {self.case.get()}. "
                         "Netlists exist for cases processed by Run LTspice.").pack(pady=60)
            return
        text = path.read_text()
        box = ctk.CTkTextbox(self.body, height=210, font=("Consolas", 12), wrap="none")
        box.insert("end", text)
        box.pack(side="bottom", fill="x", pady=6)
        draw(self.figure(1)[0], text)

    def runner(self):
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x")
        for n, (label, args) in enumerate(COMMANDS.items()):
            ctk.CTkButton(row, text=label, width=230,
                          command=lambda a=args: self.run(a)).grid(row=n // 3, column=n % 3, padx=4, pady=4)
        ctk.CTkButton(row, text="Stop", fg_color="#8b2e3c", command=self.stop).grid(row=0, column=3, padx=12)
        self.console = ctk.CTkTextbox(self.body, font=("Consolas", 12), wrap="none")
        self.console.pack(fill="both", expand=True, pady=8)

    # ---------------------------------------------------------------- actions
    def run(self, args):
        if self.proc and self.proc.poll() is None:
            self.status.configure(text="A run is already active.")
            return
        cmd = args if args[0] == "matlab" else [sys.executable, "-u", "-m", *args]
        try:
            self.proc = subprocess.Popen(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT)
        except FileNotFoundError:
            self.status.configure(text="MATLAB was not found on PATH.")
            return
        self.status.configure(text=f"Running {args[0]}")

        def reader(p=self.proc):
            for line in p.stdout:
                self.log.put(line)
            self.log.put(("done", p.wait()))
        threading.Thread(target=reader, daemon=True).start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.status.configure(text="Stopped. Check Task Manager if LTspice is still running.")

    def poll(self):
        busy = bool((self.proc and self.proc.poll() is None)
                    or (self.worker and self.worker.is_alive()))
        if busy != self.busy:
            self.busy = busy
            if busy:
                self.progress.grid()
                self.progress.start()
            else:
                self.progress.stop()
                self.progress.grid_remove()
        while not self.log.empty():
            item = self.log.get()
            if isinstance(item, tuple):
                self.status.configure(text=f"Finished with exit code {item[1]}")
                self.data = load_results()
            elif self.page == self.runner:
                self.console.insert("end", item)
                self.console.see("end")
        self.after(100, self.poll)

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="summary.csv")
        if path:
            rows = [{"environment": e, "case": c, **m.get("metrics", {}),
                     "peak_current_reduction_pct": reduction(cs, c)}
                    for e, cs in self.data.items() for c, m in cs.items()]
            pd.DataFrame(rows).to_csv(path, index=False)
            self.status.configure(text=f"Saved {path}")
