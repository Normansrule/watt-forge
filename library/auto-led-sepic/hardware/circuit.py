"""auto-led-sepic power board: SEPIC from a 12 V car supply. REFERENCE ONLY, unbuilt.
Values from watt_forge/library/wave1.py (design) and loop.py (control); see ../README.md.
The model's synchronous rectifier is built here as a Schottky diode (a SEPIC's rectifier floats,
and a diode needs no high-side drive); expect a little lower efficiency than the model.
No automotive front end (load-dump clamp, reverse-battery protection): add one before any car use."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C1210, CP8, DSMB, L12, R1206, divider, header, low_side_driver, nfet, terminal, two  # noqa: E402

NAME = "auto-led-sepic"
TITLE = "auto-led-sepic: 6-18 V car supply to 12 V, SEPIC"
W = 60.0
PARTS = [
    terminal("J1", "12V IN", "VIN", "GND"),
    terminal("J2", "12V OUT", "VOUT", "GND"),
    header("J3", ["+3V3", "GND", "PWM", "VOUT_SENSE", "VIN_SENSE", "GND"]),
    ("C1", "Device:C", "10u 50V X7R", C1210, two("VIN", "GND"), None),
    ("C2", "Device:C", "10u 50V X7R", C1210, two("VIN", "GND"), None),
    ("C3", "Device:C_Polarized", "100u 35V", CP8, two("VIN", "GND"), None),
    ("L1", "Device:L", "33u 3A", L12, two("VIN", "SWA"), None),
    nfet("Q1", "SWA", "GATE", "GND"),
    *low_side_driver("U1", "C9", "R3", "R4", "R11", "VIN", "GATE", "PWM", "GND", "PWM"),
    ("C4", "Device:C", "2u2 50V X7R", C1210, two("SWA", "SWB"), None),         # coupling, 4.4 uF total
    ("C5", "Device:C", "2u2 50V X7R", C1210, two("SWA", "SWB"), None),
    ("L2", "Device:L", "33u 3A", L12, two("SWB", "GND"), None),
    ("D1", "Device:D_Schottky", "5A 60V Schottky", DSMB, {"1": "VOUT", "2": "SWB"}, None),
    ("C6", "Device:C", "10u 25V X7R", C1210, two("VOUT", "GND"), None),
    ("C7", "Device:C", "10u 25V X7R", C1210, two("VOUT", "GND"), None),
    # RC damper from loop.bulk_cap: 33 uF in series with about 1.75 Ohm
    ("C8", "Device:C_Polarized", "33u 25V", CP8, two("VOUT", "VDMP"), None),
    ("R13", "Device:R", "1R8", R1206, two("VDMP", "GND"), None),
    *divider("R5", "R6", "C15", "VOUT", "VOUT_SENSE", "35k7 1%", "10k 1%"),   # 15.1 V full scale
    *divider("R7", "R8", "C16", "VIN", "VIN_SENSE", "91k 1%", "10k 1%"),      # 33.3 V
]
POWER_FLAGS = ["GND", "+3V3", "VIN"]
POWER_NETS = ["VIN", "SWA", "SWB", "VOUT", "GND"]
