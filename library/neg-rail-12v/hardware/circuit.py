"""neg-rail-12v power board: inverting buck-boost, 12 V to -12 V. REFERENCE ONLY, unbuilt.
Values from watt_forge/library/wave1.py (design) and loop.py (control); see ../README.md.
The high-side switch is a P-channel MOSFET (source at the input), driven by a ground-referenced
UCC27511 whose output swings between the input and ground: IN+ is tied to the input and PWM goes
to the inverting input IN- with a pull-down, so with no microcontroller the driver output sits
high and the switch stays off. PWM high turns the switch on. Rectifier: Schottky (the model's is
synchronous). Output sense: inverting amplifier, gain 22k/100k, 15.0 V full scale."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C1210, CP63, DSMB, L12, R0805, R1206, divider, header, inverting_sense, low_side_driver, terminal, two  # noqa: E402,E501

NAME = "neg-rail-12v"
TITLE = "neg-rail-12v: 12 V to -12 V, inverting buck-boost"
W = 55.0
PARTS = [
    terminal("J1", "12V IN", "VIN", "GND"),
    terminal("J2", "-12V OUT", "VOUT_N", "GND"),
    header("J3", ["+3V3", "GND", "PWM", "VOUT_SENSE", "VIN_SENSE", "GND"]),
    ("C1", "Device:C", "10u 25V X7R", C1210, two("VIN", "GND"), None),
    ("C2", "Device:C", "10u 25V X7R", C1210, two("VIN", "GND"), None),
    ("C3", "Device:C_Polarized", "47u 25V", CP63, two("VIN", "GND"), None),
    ("Q1", "Transistor_FET:SUD08P06-155L", "SUD08P06-155L", "Package_TO_SOT_SMD:TO-252-2",
     {"1": "GATE", "2": "SW", "3": "VIN"}, "SUD08P06-155L-E3"),
    ("R12", "Device:R", "10k", R0805, two("GATE", "VIN"), None),             # off while the driver is unpowered
    *low_side_driver("U1", "C9", "R3", "R4", "R11", "VIN", "GATE", "VIN", "PWM", "PWM"),
    ("L1", "Device:L", "47u 2A", L12, two("SW", "GND"), None),
    ("D1", "Device:D_Schottky", "3A 40V Schottky", DSMB, {"1": "SW", "2": "VOUT_N"}, None),
    ("C6", "Device:C", "4u7 25V X7R", C1210, two("GND", "VOUT_N"), None),
    ("C7", "Device:C", "4u7 25V X7R", C1210, two("GND", "VOUT_N"), None),
    # RC damper from loop.bulk_cap: 27 uF in series with about 2.5 Ohm (positive side at ground)
    ("C8", "Device:C_Polarized", "33u 25V", CP63, two("GND", "VDMP"), None),
    ("R13", "Device:R", "2R4", R1206, two("VDMP", "VOUT_N"), None),
    *inverting_sense("U2", "R5", "R6", "C15", "C13", "VOUT_N", "VOUT_SENSE", "100k 1%", "22k 1%"),
    *divider("R7", "R8", "C16", "VIN", "VIN_SENSE", "91k 1%", "10k 1%"),
]
POWER_FLAGS = ["GND", "+3V3", "VIN"]
POWER_NETS = ["VIN", "SW", "VOUT_N", "GND"]
