"""led-buck-24v power board: synchronous buck regulating LED string current. REFERENCE ONLY, unbuilt.
Values from watt_forge/library/wave1.py (design) and loop.py (control); see ../README.md.
Each part: (reference, KiCad symbol, value, footprint, {pin number: net}, manufacturer part or None)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C0805, C1210, CP8, L12, R0805, R1206, divider, header, nfet, terminal, two  # noqa: E402

NAME = "led-buck-24v"
TITLE = "led-buck-24v: 24 V bus to an LED string at 1.2 A, synchronous buck"
W = 70.0
PARTS = [
    terminal("J1", "24V IN", "VIN", "GND"),
    terminal("J2", "LED STRING", "LED_A", "LED_K"),
    header("J3", ["+3V3", "GND", "PWM_H", "PWM_L", "ISENSE", "VIN_SENSE", "VLED_SENSE", "GND"]),
    ("C1", "Device:C", "4u7 50V X7R", C1210, two("VIN", "GND"), None),
    ("C2", "Device:C", "4u7 50V X7R", C1210, two("VIN", "GND"), None),
    ("C3", "Device:C_Polarized", "47u 50V", CP8, two("VIN", "GND"), None),
    nfet("Q1", "VIN", "GH", "SW"),
    nfet("Q2", "SW", "GL", "GND"),
    ("R3", "Device:R", "4R7", R0805, two("HO", "GH"), None),
    ("R4", "Device:R", "4R7", R0805, two("LO", "GL"), None),
    ("U1", "Driver_FET:HIP2101_SOIC", "HIP2101", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
     {"1": "VDRV", "2": "BOOT", "3": "HO", "4": "SW", "5": "PWM_H", "6": "PWM_L", "7": "GND", "8": "LO"}, "HIP2101IBZ"),
    ("C5", "Device:C", "220n 25V", C0805, two("BOOT", "SW"), None),
    ("C6", "Device:C", "1u 25V", C0805, two("VDRV", "GND"), None),
    ("R11", "Device:R", "10k", R0805, two("PWM_H", "GND"), None),
    ("R12", "Device:R", "10k", R0805, two("PWM_L", "GND"), None),
    ("U2", "Regulator_Linear:L78L10_SOT89", "L78L10", "Package_TO_SOT_SMD:SOT-89-3",
     {"1": "VDRV", "2": "GND", "3": "VIN"}, None),
    ("C8", "Device:C", "330n 50V", C0805, two("VIN", "GND"), None),
    ("C9", "Device:C", "100n 25V", C0805, two("VDRV", "GND"), None),
    ("L1", "Device:L", "47u 2A", L12, two("SW", "LED_A"), None),
    ("C10", "Device:C", "1u 50V X7R", C1210, two("LED_A", "GND"), None),
    # string current: low-side shunt, INA181A1 gain 20, 0.11 Ohm -> 1.5 A = 3.3 V (the loop's full scale)
    ("R1", "Device:R", "0R11 1%", R1206, two("LED_K", "GND"), None),
    ("U3", "Amplifier_Current:INA181", "INA181A1", "Package_TO_SOT_SMD:SOT-23-6",
     {"1": "ISENSE", "2": "GND", "3": "LED_K", "4": "GND", "5": "GND", "6": "+3V3"}, "INA181A1IDBVR"),
    ("C13", "Device:C", "100n", C0805, two("+3V3", "GND"), None),
    ("C18", "Device:C", "10n", C0805, two("ISENSE", "GND"), None),
    *divider("R5", "R6", "C15", "VIN", "VIN_SENSE", "91k 1%", "10k 1%"),      # 33.3 V full scale
    *divider("R7", "R8", "C16", "LED_A", "VLED_SENSE", "51k 1%", "10k 1%"),   # 20.1 V: open-string detection
]
POWER_FLAGS = ["GND", "+3V3", "VIN", "BOOT"]
POWER_NETS = ["VIN", "SW", "LED_A", "LED_K", "GND"]
BRIDGES = [("U2", "3")]   # the router left the regulator input unjoined; a short F.Cu track closes it
