"""vrm-4ph-12v-1v power board: four interleaved synchronous buck phases, 12 V to 1 V at 120 A.
REFERENCE ONLY, unbuilt. Values from watt_forge/library/wave2.py (design, per phase) and loop.py
(control, bulk damper); see ../README.md. Pinouts from the KiCad 9 symbol libraries.
Each part: (reference, KiCad symbol, value, footprint, {pin number: net}, manufacturer part or None)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C0805, C1210, R0805, header, terminal, two  # noqa: E402

NAME = "vrm-4ph-12v-1v"
TITLE = "vrm-4ph-12v-1v: 12 V to 1 V at 120 A, four interleaved synchronous buck phases"
W = 130.0
FET = ("Transistor_FET:CSD17573Q5B", "Package_TO_SOT_SMD:TDSON-8-1")       # 30 V; 1-3 S, 4 G, 5 D
L5050 = "Inductor_SMD:L_Vishay_IHLP-5050"
CP10 = "Capacitor_SMD:CP_Elec_10x10"


def fet(ref, d, g, s):
    return (ref, FET[0], "CSD17573Q5B", FET[1], {"1": s, "2": s, "3": s, "4": g, "5": d}, "CSD17573Q5B")


def phase(k):
    """One phase: HIP2101 half-bridge driver (powered from VDRV), two 30 V FETs, 250 nH inductor."""
    n = str(k + 1)
    r = 10 * (k + 1)
    return [
        fet(f"Q{2 * k + 1}", "VIN", "GH" + n, "SW" + n),
        fet(f"Q{2 * k + 2}", "SW" + n, "GL" + n, "GND"),
        ("U" + n, "Driver_FET:HIP2101_SOIC", "HIP2101", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
         {"1": "VDRV", "2": "BOOT" + n, "3": "HO" + n, "4": "SW" + n, "5": "PWMH" + n, "6": "PWML" + n,
          "7": "GND", "8": "LO" + n}, "HIP2101IBZ"),
        (f"R{r + 1}", "Device:R", "2R2", R0805, two("HO" + n, "GH" + n), None),
        (f"R{r + 2}", "Device:R", "2R2", R0805, two("LO" + n, "GL" + n), None),
        (f"R{r + 3}", "Device:R", "10k", R0805, two("PWMH" + n, "GND"), None),
        (f"R{r + 4}", "Device:R", "10k", R0805, two("PWML" + n, "GND"), None),
        (f"C{r + 1}", "Device:C", "220n 25V", C0805, two("BOOT" + n, "SW" + n), None),
        (f"C{r + 2}", "Device:C", "1u 25V", C0805, two("VDRV", "GND"), None),
        (f"C{r + 3}", "Device:C", "10u 25V X7R", C1210, two("VIN", "GND"), None),
        (f"C{r + 4}", "Device:C", "10u 25V X7R", C1210, two("VIN", "GND"), None),
        ("L" + n, "Device:L", "250n 40A", L5050, two("SW" + n, "VOUT"), None),
        (f"C{r + 5}", "Device:C", "100u 6V3 X5R", C1210, two("VOUT", "GND"), None),
        (f"C{r + 6}", "Device:C", "100u 6V3 X5R", C1210, two("VOUT", "GND"), None),
        (f"C{r + 7}", "Device:C", "100u 6V3 X5R", C1210, two("VOUT", "GND"), None),
    ]


PARTS = [
    terminal("J1", "12V IN", "VIN", "GND"),
    terminal("J2", "1V OUT", "VOUT", "GND"),
    terminal("J4", "1V OUT", "VOUT", "GND"),
    header("J3", ["+3V3", "GND", "PWMH1", "PWML1", "PWMH2", "PWML2", "PWMH3", "PWML3", "PWMH4", "PWML4",
                  "VOUT_SENSE", "GND"]),
    ("C1", "Device:C_Polarized", "100u 16V polymer", CP10, two("VIN", "GND"), None),
    # driver supply: HIP2101 VDD 9-14 V straight from the 10.8-13.2 V input, through an RC filter
    ("R1", "Device:R", "10R", R0805, two("VIN", "VDRV"), None),
    ("C2", "Device:C", "10u 25V X7R", C1210, two("VDRV", "GND"), None),
    *[p for k in range(4) for p in phase(k)],
    # output damper from loop.bulk_cap: 38 mF with 1.3 mOhm in total -> eight 4.7 mF polymer
    # capacitors whose parallel ESR must come to about 1.3 mOhm (about 10 mOhm each)
    *[(f"C{60 + j}", "Device:C_Polarized", "4m7 2V5 polymer", CP10, two("VOUT", "GND"), None) for j in range(8)],
    # output sense: MCP6001 non-inverting, gain 1 + 16.5k / 10k = 2.65 -> 1.245 V full scale
    # (the loop assumes 1.25 V: 0.4 % low; trim the firmware target)
    ("U5", "Amplifier_Operational:MCP6001-OT", "MCP6001", "Package_TO_SOT_SMD:SOT-23-5",
     {"1": "VOUT_SENSE", "2": "GND", "3": "VSNS", "4": "FB", "5": "+3V3"}, "MCP6001T-I/OT"),
    ("R7", "Device:R", "100R", R0805, two("VOUT", "VSNS"), None),     # sense tap: 100 Ohm and 1 nF filter
    ("C7", "Device:C", "1n", C0805, two("VSNS", "GND"), None),
    ("R5", "Device:R", "16k5 0.1%", R0805, two("FB", "VOUT_SENSE"), None),
    ("R6", "Device:R", "10k 0.1%", R0805, two("FB", "GND"), None),
    ("C5", "Device:C", "10n", C0805, two("VOUT_SENSE", "GND"), None),
    ("C6", "Device:C", "100n", C0805, two("+3V3", "GND"), None),
]
POWER_FLAGS = ["GND", "+3V3", "VIN", "VDRV", "BOOT1", "BOOT2", "BOOT3", "BOOT4"]
POWER_NETS = ["VIN", "VOUT", "SW1", "SW2", "SW3", "SW4", "GND"]
