"""Scenario setup page. All physics comes from models/; this file only collects inputs."""
import re
import threading

import customtkinter as ctk
import numpy as np

from models import geoelectric as ge, geomagnetic as gm, gic_network as gn
from models import mitigation as mt, pipeline as pl, rlc_model as rm

# key: (label, default). Blank means "not used / automatic".
FIELDS = {
    "name": ("Scenario name", "trial"), "profile": ("Waveform", "storm"),
    "amplitude_nT": ("Amplitude (nT)", "-500"), "duration_s": ("Duration (s)", "3600"),
    "onset_s": ("Onset (s)", "600"), "rise_time_s": ("Rise time constant (s)", "120"),
    "recovery_time_s": ("Recovery time constant (s)", "1800"), "period_s": ("Sinusoid period (s)", "300"),
    "azimuth_deg": ("Disturbance azimuth (deg)", "0"), "bx": ("Background Bx (nT)", "20000"),
    "by": ("Background By (nT)", "0"), "dt_s": ("Sampling interval (s)", "1"),
    "t_end_s": ("Simulation time (s, blank = auto)", ""), "import": ("Imported CSV (blank = synthetic)", ""),
    "earth": ("Earth: ohm·m:km, ..., half-space", "1000:20, 100:80, 10"),
    "length": ("Line length (km)", "200"), "line_az": ("Line azimuth (deg)", "90"),
    "R_line_ohm_per_km": ("Line R per phase (ohm/km)", "0.02"),
    "R_winding_A_ohm": ("Winding R at A (ohm)", "0.5"), "R_winding_B_ohm": ("Winding R at B (ohm)", "0.5"),
    "R_ground_A_ohm": ("Grounding R at A (ohm)", "0.2"), "R_ground_B_ohm": ("Grounding R at B (ohm)", "0.2"),
    "topology": ("Circuit topology", "series"), "mitigation": ("Mitigation", "none"),
    "R_ohm": ("Series R (ohm, blank = network)", ""), "L_H": ("L (H)", "5"),
    "C_F": ("Series C (F, blank = none)", ""), "R_source_ohm": ("Parallel: source R (ohm)", "1.5"),
    "R_L_ohm": ("Parallel: inductor R (ohm)", "0.5"), "R_shunt_ohm": ("Parallel: shunt R (ohm)", "1e6"),
    "C_shunt_F": ("Parallel: shunt C (F)", "0.001"), "i0_A": ("Initial current (A)", "0"),
    "v0_V": ("Initial capacitor voltage (V)", "0"),
}
CHOICES = {"profile": list(gm.PROFILES), "topology": ["series", "parallel"],
           "mitigation": list(mt.MITIGATIONS)}
EQUATIONS = {"series": "L di/dt + R i + vC = V_geo\nC dvC/dt = i   (if C present)",
             "parallel": "is = (V_geo - v)/Rs\nC dv/dt = is - iL - v/Rp\nL diL/dt = v - RL iL"}


def build(v):
    """Text values -> (disturbance, earth, network, rlc) model objects."""
    num = lambda k: float(v[k])
    opt = lambda k: float(v[k]) if v[k].strip() else None
    dist = gm.DisturbanceConfig(
        profile=v["profile"], background_nT=(num("bx"), num("by")), t_end_s=opt("t_end_s"),
        **{k: num(k) for k in ("amplitude_nT", "duration_s", "onset_s", "rise_time_s",
                               "recovery_time_s", "period_s", "azimuth_deg", "dt_s")})
    earth = []
    for part in v["earth"].split(","):
        rho, _, km = part.partition(":")
        earth.append(ge.EarthLayer(float(rho), float(km) * 1e3 if km.strip() else None))
    net = gn.GICNetworkConfig(
        segments=[(num("length"), num("line_az"))],
        **{k: num(k) for k in ("R_line_ohm_per_km", "R_winding_A_ohm", "R_winding_B_ohm",
                               "R_ground_A_ohm", "R_ground_B_ohm")})
    rlc = rm.RLCConfig(
        topology=v["topology"], R_ohm=opt("R_ohm"), C_F=opt("C_F"),
        **{k: num(k) for k in ("L_H", "R_source_ohm", "R_L_ohm", "R_shunt_ohm",
                               "C_shunt_F", "i0_A", "v0_V")})
    dist.validate(); net.validate(); rlc.validate()
    return dist, earth, net, rlc


def inputs(v):
    dist, earth, net, rlc = build(v)
    if v["import"]:
        return None, earth, net, rlc, gm.load_csv(v["import"])
    return dist, earth, net, rlc, gm.generate(dist)


def response(f, net, rlc):
    """|I / V_geo| of the linear circuit (S)."""
    s = 2j * np.pi * f
    if rlc.topology == "series":
        R = rlc.R_ohm if rlc.R_ohm is not None else net.R_eq()
        return np.abs(1 / (R + s * rlc.L_H + (1 / (s * rlc.C_F) if rlc.C_F else 0)))
    z = 1 / (s * rlc.C_shunt_F + 1 / rlc.R_shunt_ohm + 1 / (rlc.R_L_ohm + s * rlc.L_H))
    return np.abs(1 / (rlc.R_source_ohm + z))


def simulate(v, folder):
    """Run the chosen mitigation plus the unmitigated baseline and export both."""
    dist, earth, net, rlc, (t, bx, by) = inputs(v)
    name = re.sub(r"[^A-Za-z0-9-]", "-", v["name"]) or "trial"
    folder.mkdir(parents=True, exist_ok=True)
    for mit in dict.fromkeys(["none", v["mitigation"]]):
        res, met, n2, r2 = pl.run(dist, earth, net, rlc, mit, t, bx, by)
        met = {k: (None if np.isnan(x) else x) for k, x in met.items()}
        pl.export(folder / f"{name}_{mit}", res, met, {
            "disturbance": dist.to_dict() if dist else {"profile": "imported", "file": v["import"]},
            "earth": ge.layers_to_dict(earth), "network": n2.to_dict(), "R_eq_ohm": n2.R_eq(),
            "rlc": r2.to_dict(), "mitigation": mit})
    return f"{name}_{v['mitigation']}"


class SetupPage:
    """Mixin for App."""

    def init_setup(self):
        self.vars = {k: ctk.StringVar(value=d) for k, (_, d) in FIELDS.items()}
        self.view = ctk.StringVar(value="Waveforms")
        self.job, self.worker, self.outcome = None, None, None

    def values(self):
        return {k: x.get() for k, x in self.vars.items()}

    def setup(self):
        form = ctk.CTkScrollableFrame(self.body, width=300, fg_color="#15233a")
        form.pack(side="left", fill="y", padx=(0, 10))
        for key, (label, _) in FIELDS.items():
            ctk.CTkLabel(form, text=label, anchor="w", height=18).pack(fill="x")
            if key in CHOICES:
                w = ctk.CTkOptionMenu(form, variable=self.vars[key], values=CHOICES[key],
                                      command=lambda _: self.schedule())
            else:
                w = ctk.CTkEntry(form, textvariable=self.vars[key])
                w.bind("<KeyRelease>", lambda _: self.schedule())
            w.pack(fill="x", pady=(0, 6))
        right = ctk.CTkFrame(self.body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)
        row = ctk.CTkFrame(right, fg_color="transparent")
        row.pack(fill="x")
        for text, cmd in (("Run simulation", self.start), ("Reset parameters", self.reset),
                          ("Import CSV", self.pick)):
            ctk.CTkButton(row, text=text, width=130, command=cmd).pack(side="left", padx=3)
        ctk.CTkSegmentedButton(row, values=["Waveforms", "Frequency response"], variable=self.view,
                               command=lambda _: self.preview()).pack(side="right")
        self.eq = ctk.CTkLabel(right, font=("Consolas", 13), justify="left")
        self.eq.pack(anchor="w", pady=4)
        self.plot_area = ctk.CTkFrame(right, fg_color="transparent")
        self.plot_area.pack(fill="both", expand=True)
        self.preview()

    def schedule(self):
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(600, self.preview)

    def preview(self):
        self.job = None
        if self.page != self.setup:
            return
        for w in self.plot_area.winfo_children():
            w.destroy()
        try:
            v = self.values()
            _, earth, net, rlc, (t, bx, by) = inputs(v)
            net, rlc = mt.apply(v["mitigation"], net, rlc)
            self.eq.configure(text=EQUATIONS[rlc.topology] + f"\nNetwork R_eq = {net.R_eq():.4g} ohm")
            if self.view.get() == "Waveforms":
                ex, ey = ge.geoelectric_field(t, bx, by, earth)
                vg = gn.line_voltage(ex, ey, net)
                axes = self.figure(4, self.plot_area)
                curves = [(np.hypot(bx - bx[0], by - by[0]), "|ΔB| (nT)"),
                          (np.hypot(ex, ey), "|E| (V/km)"), (vg, "V_geo (V)"),
                          (gn.gic_dc(vg, net)[0], "Quasi-static GIC (A)")]
                for ax, (y, label) in zip(axes, curves):
                    ax.plot(t, y, color="#4cc9f0")
                    ax.set_ylabel(label, fontsize=8)
                axes[-1].set_xlabel("Time (s)")
            else:
                f = np.logspace(-5, 1, 2000)
                ax = self.figure(1, self.plot_area)[0]
                ax.loglog(f, response(f, net, rlc), color="#4cc9f0")
                ax.set_xlabel("Frequency (Hz)")
                ax.set_ylabel("|I / V_geo| (S)")
            self.status.configure(text="Preview updated")
        except (ValueError, OSError, KeyError) as exc:
            self.status.configure(text=f"Check inputs: {exc}")

    def reset(self):
        for k, (_, d) in FIELDS.items():
            self.vars[k].set(d)
        self.preview()

    def pick(self):
        path = ctk.filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if path:
            self.vars["import"].set(path)
            self.preview()

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        v, folder = self.values(), self.results_dir / "custom"

        def work():
            try:
                self.outcome = (True, simulate(v, folder))
            except Exception as exc:  # noqa: BLE001 - shown to the user
                self.outcome = (False, str(exc))
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.status.configure(text="Simulating... (capacitor cases take longer)")
        self.after(200, self.wait)

    def wait(self):
        if self.worker.is_alive():
            self.after(200, self.wait)
            return
        ok, message = self.outcome
        if ok:
            self.env.set("custom")
            self.case.set(message)
            self.page = self.dashboard
            self.reload()
            self.status.configure(text=f"Saved results/custom/{message}")
        else:
            self.status.configure(text=f"Simulation failed: {message}")
