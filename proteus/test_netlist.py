"""Netlist check in ngspice (NOT Proteus) against the Python reference."""
import subprocess, tempfile, pathlib, numpy as np
from models import geomagnetic as gm, geoelectric as ge, gic_network as gn, rlc_model as rm, mitigation as mt
from proteus import bridge

data = gm.generate(gm.DisturbanceConfig(amplitude_nT=-500))
for mit in mt.MITIGATIONS:
    p = bridge.prepare(ge.DEFAULT_EARTH, gn.GICNetworkConfig(), rm.RLCConfig(), *data, mit)
    d = pathlib.Path(tempfile.mkdtemp())
    deck = bridge.netlist(p).replace(".end\n", f".control\nrun\nwrdata o v(out) i(vl)\n.endc\n.end\n")
    (d / "c.cir").write_text(deck)
    r = subprocess.run(["ngspice", "-b", d / "c.cir"], capture_output=True, text=True, cwd=d)
    assert (d / "o").exists(), r.stdout[-800:] + r.stderr[-800:]
    o, ref = np.loadtxt(d / "o"), bridge.reference(p)
    il = np.interp(ref.t, o[:, 2], o[:, 3])
    print(mit, f"R={p['R']:.4f} C={p['C']} peak ref={ref.I_L_A.abs().max():.4f} ng={abs(il).max():.4f} maxerr={abs(il-ref.I_L_A).max():.2e}")
