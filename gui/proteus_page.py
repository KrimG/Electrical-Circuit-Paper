import json
import shutil
import threading
from tkinter import filedialog
import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from gui import proteus_circuit
from gui.configuration import inputs
from proteus import bridge


class ProteusPage:
    """Mixin for App. Disturbance and network come from Scenario setup."""
    pt_thread = pt_result = None
    pt_status = "Not run yet."

    def proteus(self):
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x")
        for label, key, vals in (("Duration (s)", "duration_s", ["600", "3600", "21600"]),
                                 ("Mitigation", "mitigation", list(bridge.mt.MITIGATIONS))):
            ctk.CTkLabel(row, text=label).pack(side="left", padx=6)
            ctk.CTkOptionMenu(row, variable=self.vars[key], values=vals).pack(side="left")
        ctk.CTkButton(row, text="Run Proteus Simulation", command=self.pt_run).pack(side="left", padx=10)
        ctk.CTkButton(row, text="Export results", command=self.pt_export).pack(side="left")
        ctk.CTkButton(row, text="Show circuit", command=self.pt_circuit).pack(side="left", padx=10)
        ctk.CTkLabel(self.body, text=self.pt_status, wraplength=900, justify="left").pack(anchor="w", pady=4)
        if not self.pt_result:
            return
        name, got, ref, m = self.pt_result
        text = "   ".join(f"{k}: {v:.4g}" for k, v in m.items())
        ctk.CTkLabel(self.body, text=f"PROTEUS {name}\n{text}", wraplength=900).pack()
        v, i, c = self.figure(3)
        v.plot(got.t, got.V_V)
        v.set_title("Proteus voltage (V)")
        for col in ("I_R_A", "I_L_A", "I_C_A"):
            i.plot(got.t, got[col], label=col)
        i.plot(got.t, got.I_GIC_A, ":", label="input (Python model)")
        i.set_title("Proteus currents (A)")
        i.legend()
        c.plot(got.t, got.I_L_A, label="Proteus I_L")
        c.plot(ref.t, ref.I_L_A, "--", label="Python reference I_L")
        c.set_title("Proteus vs Python (A)")
        c.legend()

    def pt_circuit(self):
        if not self.pt_result:
            self.pt_status = "Run a simulation first, then show its circuit."
            return self.show(self.page)
        name = self.pt_result[0]
        p = json.loads((bridge.OUT / f"{name}_verification.json").read_text())
        window = ctk.CTkToplevel(self)
        window.title(f"Circuit used for {name}")
        window.geometry("900x520")
        fig = Figure(facecolor="white", layout="constrained")
        proteus_circuit.draw(fig.subplots(), p["topology"] == "series", p["R"], p["L"], p["C"])
        canvas = FigureCanvasTkAgg(fig, window)
        NavigationToolbar2Tk(canvas, window, pack_toolbar=False).pack(side="bottom", fill="x")
        canvas.get_tk_widget().pack(fill="both", expand=True)
        window.after(200, window.lift)

    def pt_run(self):
        if self.pt_thread and self.pt_thread.is_alive():
            return
        try:
            dist, earth, net, rlc, data = inputs(self.values())
        except (ValueError, OSError, KeyError) as exc:
            self.pt_status = f"Invalid input: {exc}"
            return self.show(self.page)
        mitigation, done = self.values()["mitigation"], {}
        self.pt_result, self.pt_status = None, "Running Proteus..."

        def work():
            try:
                done["ok"] = bridge.run(dist, earth, net, rlc, data, mitigation)
            except Exception as exc:  # show every failure in the GUI
                done["err"] = f"FAILED: {type(exc).__name__}: {exc}"

        def check():
            if self.pt_thread.is_alive():
                return self.after(200, check)
            self.pt_result = done.get("ok")
            self.pt_status = done.get("err", "Proteus run completed.")
            if self.page == self.proteus:
                self.show(self.page)

        self.pt_thread = threading.Thread(target=work, daemon=True)
        self.pt_thread.start()
        self.show(self.page)
        self.after(200, check)

    def pt_export(self):
        folder = self.pt_result and filedialog.askdirectory()
        if folder:
            for f in bridge.OUT.glob(f"{self.pt_result[0]}*"):
                shutil.copy(f, folder)
