# Proteus integration

## Status
- **Proteus has NOT been run.** No Proteus results or Proteus-vs-Python validation exist yet.
- No `.pdsprj` schematic is included.

## Setup (Windows, Proteus 8)
1. `pip install -r requirements.txt -r requirements_gui.txt`
2. If Proteus is not in the default folder, set `PROTEUS_DIR` to the folder containing `BIN\PROSPICE.EXE`.
3. `python main.py`, configure Scenario setup, open **Proteus simulation**, press **Run**.

Files per run are in `proteus/results/`: `.cir`, `_proteus.csv`, `_python.csv`, `_verification.json` (metrics and maximum errors).

proteus2py is a third-party, reverse-engineered driver. Its author reports Linux/Wine with Proteus 8.11 as the tested path.

## Manual schematic (optional)
Parallel: current source GND to OUT (PWL = V_geo/R_eq); R, L and C each from OUT to GND, each with a series ammeter.
Capacitor mitigations: voltage source V_geo, then R, L, C in one series loop.

## Assumptions
- R = the project's R_eq (mitigation included); L = 5 H.
- Parallel C = 1 mF, the project's existing `C_shunt_F` default. The paper gives no value.
- Fig. 1 is parallel but the paper's text (IV-B) says series.
- Fig. 1 draws Rmit between open terminals, where it would carry no current. The neutral resistor is therefore added into R_eq.
- Current metrics use I_L. Voltage is the node voltage (parallel) or capacitor voltage (series).
- Capacitor-case baseline is the series loop with a near-short capacitor.
- Linear model only: no transformer saturation.

## Troubleshooting
- "Proteus not found": set `PROTEUS_DIR`.
- "proteus2py not available": install it in the same Python that runs the GUI.
- "Incomplete Proteus output" or a timeout: try the 600 s duration first and keep the `.cir` file.

## Netlist pre-check: ngspice, not Proteus (500 nT signed -500, 3600 s)
`python -m proteus.test_netlist`
```
none R=2.0667 C=0.001 peak ref=22.6008 ng=22.6009 maxerr=7.37e-04
neutral_blocking_capacitor R=2.0667 C=0.0025 peak ref=0.0046 ng=0.0050 maxerr=4.32e-03
neutral_resistor R=5.0667 C=0.001 peak ref=9.2210 ng=9.2210 maxerr=6.92e-04
grounding_resistance_change R=2.4667 C=0.001 peak ref=18.9374 ng=18.9374 maxerr=8.73e-04
series_line_capacitor R=2.0667 C=0.005 peak ref=0.0014 ng=0.0024 maxerr=2.05e-03
```
