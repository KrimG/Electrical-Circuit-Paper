"""Find why PROSPICE returns no probes: run one small circuit with a growing input size."""
import subprocess
from pathlib import Path
from proteus2py import circuit, spice, pdf, prospice, workspace as ws

log = []


def say(text):
    print(text)
    log.append(text)


say(f"Proteus folder: {ws.proteus_dir()}")
for n in (3, 100, 1000, 11401):
    pwl = "\n".join(f"+ {k} {k % 2}" for k in range(n))
    deck = (f"diag\nIGIC 0 out PWL(\n{pwl})\nR1 out 0 2\nC1 out 0 0.001 IC=0\n"
            f".print tran v(out)\n.tran 1 {n - 1} uic\n.end\n")
    say(f"\n=== {n} input points ===")
    try:
        built = circuit.build(circuit.validate(spice.parse(deck)))
        name = f"diag{n}.SDF"
        (ws.exchange() / name).write_text(built.sdf.text())
        res = ws.exchange() / "res"
        res.mkdir(exist_ok=True)
        out = res / f"{built.sdf.partition}.PDF"
        out.unlink(missing_ok=True)
        cmd, env = prospice._command(name, str(res))
        r = subprocess.run(cmd, env=env, cwd=ws.exchange(), capture_output=True, text=True,
                           errors="replace", timeout=300)
        say(f"exit code: {r.returncode}")
        say((r.stdout + r.stderr)[-2000:] or "(no console output)")
        if out.exists():
            probes = pdf.load(out).probes
            say(f"result file: {out.stat().st_size} bytes, points per probe: {[len(p.y) for p in probes]}")
        else:
            say("no result file")
    except Exception as exc:
        say(f"{type(exc).__name__}: {exc}")

report = Path(__file__).parent / "diagnose_log.txt"
report.write_text("\n".join(log), encoding="utf-8")
print(f"\nSaved {report}")
