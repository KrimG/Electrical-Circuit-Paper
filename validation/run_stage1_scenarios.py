"""Hypothetical scenarios (10 min, 1 h, 6 h main phase) x mitigations.
Run from project root:  python -m validation.run_stage1_scenarios
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from models import geomagnetic as gm, geoelectric as ge, gic_network as gn, rlc_model as rm, pipeline as pl
from models.mitigation import MITIGATIONS

OUT = "results/python"
os.makedirs(OUT, exist_ok=True)
earth, net, rlc = ge.DEFAULT_EARTH, gn.GICNetworkConfig(), rm.RLCConfig()
rows, store = [], {}
for label, dur in (("10min", 600), ("1h", 3600), ("6h", 21600)):
    dist = gm.DisturbanceConfig(duration_s=dur, amplitude_nT=-500.0)
    for mit in MITIGATIONS:
        res, met, n2, r2 = pl.run(dist, earth, net, rlc, mitigation=mit)
        store[(label, mit)] = res
        pl.export(f"{OUT}/{label}_{mit}", res, met,
                  {"disturbance": dist.to_dict(), "earth": ge.layers_to_dict(earth),
                   "network": n2.to_dict(), "rlc": r2.to_dict(), "mitigation": mit})
        rows.append({"scenario": label, "mitigation": mit, **met})

df = pd.DataFrame(rows)
base = df[df.mitigation == "none"].set_index("scenario")["peak_current_A"]
df["mitigation_effectiveness_%"] = 100 * (1 - df.peak_current_A / df.scenario.map(base))
df.to_csv(f"{OUT}/summary.csv", index=False)
pd.set_option("display.width", 200)
print(df.round(4).to_string(index=False))

# Figure: full chain for 1 h scenario
r0 = store[("1h", "none")]
t = r0["t"] / 3600
fig, ax = plt.subplots(4, 1, figsize=(9, 10), sharex=True)
ax[0].plot(t, r0["Bx_nT"] - r0["Bx_nT"][0]); ax[0].set_ylabel("ΔBx (nT)")
ax[1].plot(t, r0["Ey_V_km"], label="Ey"); ax[1].plot(t, r0["Ex_V_km"], label="Ex")
ax[1].set_ylabel("E (V/km)"); ax[1].legend()
ax[2].plot(t, r0["I_gic_quasistatic_A"], "k--", lw=1, label="quasi-static V/R_eq")
for m in MITIGATIONS:
    ax[2].plot(t, store[("1h", m)]["I_A"], label=m)
ax[2].set_ylabel("Neutral GIC (A)"); ax[2].legend(fontsize=7)
ax[3].plot(t, store[("1h", "neutral_blocking_capacitor")]["V_dev_V"], label="blocking-cap voltage")
ax[3].plot(t, r0["V_dev_V"], label="neutral voltage rise (unmitigated)")
ax[3].set_ylabel("V (V)"); ax[3].set_xlabel("Time (h)"); ax[3].legend(fontsize=7)
for a in ax: a.grid(alpha=0.3)
fig.suptitle("Stage 1 reference model – hypothetical 1 h, 500 nT disturbance")
fig.tight_layout(); fig.savefig(f"{OUT}/chain_1h.png", dpi=150)
print(f"\nSaved to {OUT}/")
