"""cuk-low-noise-5v power board: Cuk converter, 12 V to -5 V. REFERENCE ONLY, unbuilt.
Values from watt_forge/library/wave1.py (design) and loop.py (control); see ../README.md.
Rectifier built as a Schottky diode (the model's is synchronous). The output sense is an inverting
amplifier with gain 52.3k/100k: full scale 6.31 V, 1 % above the loop's assumed 6.25 V, so the
firmware target needs the same 1 % trim (or a 52.8k resistor)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import (C1206, C1210, CP63, DSMB, L12R, R1206, divider, header, inverting_sense,  # noqa: E402
                   low_side_driver, nfet, terminal, two)

NAME = "cuk-low-noise-5v"
TITLE = "cuk-low-noise-5v: 12 V to -5 V, Cuk"
W = 55.0
PARTS = [
    terminal("J1", "12V IN", "VIN", "GND"),
    terminal("J2", "-5V OUT", "VOUT_N", "GND"),
    header("J3", ["+3V3", "GND", "PWM", "VOUT_SENSE", "VIN_SENSE", "GND"]),
    ("C1", "Device:C", "10u 25V X7R", C1210, two("VIN", "GND"), None),
    ("C2", "Device:C_Polarized", "47u 25V", CP63, two("VIN", "GND"), None),
    ("L1", "Device:L", "150u 0.5A", L12R, two("VIN", "SWA"), None),
    nfet("Q1", "SWA", "GATE", "GND"),
    *low_side_driver("U1", "C9", "R3", "R4", "R11", "VIN", "GATE", "PWM", "GND", "PWM"),
    ("C4", "Device:C", "470n 50V X7R", C1206, two("SWA", "SWB"), None),       # coupling
    ("D1", "Device:D_Schottky", "3A 40V Schottky", DSMB, {"1": "GND", "2": "SWB"}, None),
    ("L2", "Device:L", "100u 0.6A", L12R, two("SWB", "VOUT_N"), None),
    ("C6", "Device:C", "4u7 25V X7R", C1210, two("GND", "VOUT_N"), None),
    ("C7", "Device:C", "4u7 25V X7R", C1210, two("GND", "VOUT_N"), None),
    # RC damper from loop.bulk_cap: 51 uF in series with about 2.3 Ohm (positive side at ground)
    ("C8", "Device:C_Polarized", "47u 16V", CP63, two("GND", "VDMP"), None),
    ("R13", "Device:R", "2R2", R1206, two("VDMP", "VOUT_N"), None),
    *inverting_sense("U2", "R5", "R6", "C15", "C13", "VOUT_N", "VOUT_SENSE", "100k 1%", "52k3 1%"),
    *divider("R7", "R8", "C16", "VIN", "VIN_SENSE", "91k 1%", "10k 1%"),
]
POWER_FLAGS = ["GND", "+3V3", "VIN"]
POWER_NETS = ["VIN", "SWA", "SWB", "VOUT_N", "GND"]
