"""bidir-48v-12v-auto power board: four interleaved half-bridge phases between the 48 V and 12 V
batteries (buck from 48 V, boost from 12 V), 3 kW. REFERENCE ONLY, unbuilt. Values from
watt_forge/library/wave2.py (design, per phase) and loop.py (control, bulk damper); see ../README.md.
Pinouts from the KiCad 9 symbol libraries.
Each part: (reference, KiCad symbol, value, footprint, {pin number: net}, manufacturer part or None)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C0805, C1210, R0805, divider, header, terminal, two  # noqa: E402

NAME = "bidir-48v-12v-auto"
TITLE = "bidir-48v-12v-auto: 48 V / 12 V bidirectional, four interleaved phases, 3 kW"
W = 170.0
FET = ("Transistor_FET:BSC040N10NS5", "Package_TO_SOT_SMD:TDSON-8-1")       # 100 V; 1-3 S, 4 G, 5 D
L6767 = "Inductor_SMD:L_Vishay_IHLP-6767"
CP10 = "Capacitor_SMD:CP_Elec_10x10"
R2512 = "Resistor_SMD:R_2512_6332Metric"


def fet(ref, d, g, s):
    return (ref, FET[0], "BSC040N10NS5", FET[1], {"1": s, "2": s, "3": s, "4": g, "5": d}, "BSC040N10NS5ATMA1")


def phase(k):
    """One phase: HIP2101, two 100 V FETs, 3.8 uH inductor, 0.5 mOhm shunt on the 12 V side read by
    an INA181A1 (gain 20) referenced to mid-supply, so current in either direction reads."""
    n = str(k + 1)
    r = 10 * (k + 1)
    return [
        fet(f"Q{2 * k + 1}", "V48", "GH" + n, "SW" + n),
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
        (f"C{r + 3}", "Device:C", "4u7 100V X7R", C1210, two("V48", "GND"), None),
        (f"C{r + 4}", "Device:C", "4u7 100V X7R", C1210, two("V48", "GND"), None),
        ("L" + n, "Device:L", "3u8 70A", L6767, two("SW" + n, "LX" + n), None),
        (f"R{r + 5}", "Device:R", "0R0005 3W", R2512, two("LX" + n, "V12"), None),
        ("U" + str(4 + k + 1), "Amplifier_Current:INA181", "INA181A1", "Package_TO_SOT_SMD:SOT-23-6",
         {"1": "ISNS" + n, "2": "GND", "3": "ISP" + n, "4": "ISN" + n, "5": "VREF_I", "6": "+3V3"}, "INA181A1IDBVR"),
        # Kelvin taps with the usual input filter: 10 Ohm each side, 100 nF across
        (f"R{r + 6}", "Device:R", "10R", R0805, two("LX" + n, "ISP" + n), None),
        (f"R{r + 7}", "Device:R", "10R", R0805, two("V12", "ISN" + n), None),
        (f"C{r + 9}", "Device:C", "100n", C0805, two("ISP" + n, "ISN" + n), None),
        (f"C{r + 5}", "Device:C", "100n", C0805, two("+3V3", "GND"), None),
        (f"C{r + 6}", "Device:C", "10n", C0805, two("ISNS" + n, "GND"), None),
        (f"C{r + 7}", "Device:C", "47u 25V X5R", C1210, two("V12", "GND"), None),
        (f"C{r + 8}", "Device:C", "47u 25V X5R", C1210, two("V12", "GND"), None),
    ]


PARTS = [
    terminal("J1", "48V BATTERY", "V48", "GND"),
    terminal("J2", "12V BATTERY", "V12", "GND"),
    header("J3", ["+3V3", "GND", "PWMH1", "PWML1", "PWMH2", "PWML2", "PWMH3", "PWML3", "PWMH4", "PWML4",
                  "V12_SENSE", "V48_SENSE", "ISNS1", "ISNS2", "ISNS3", "ISNS4"]),
    ("C1", "Device:C_Polarized", "100u 63V", CP10, two("V48", "GND"), None),
    # driver supply: L78L10 from the 12 V side (11-15 V; HIP2101 VDD is 9-14 V)
    ("U9", "Regulator_Linear:L78L10_SOT89", "L78L10", "Package_TO_SOT_SMD:SOT-89-3",
     {"1": "VDRV", "2": "GND", "3": "VREG_IN"}, None),
    ("R3", "Device:R", "10R", R0805, two("V12", "VREG_IN"), None),      # input filter with C2
    ("C2", "Device:C", "1u 25V", C0805, two("VREG_IN", "GND"), None),
    ("C3", "Device:C", "10u 25V X7R", C1210, two("VDRV", "GND"), None),
    # current-sense reference: mid-supply, so both directions of current read
    ("R1", "Device:R", "10k 0.1%", R0805, two("+3V3", "VREF_I"), None),
    ("R2", "Device:R", "10k 0.1%", R0805, two("VREF_I", "GND"), None),
    ("C4", "Device:C", "100n", C0805, two("VREF_I", "GND"), None),
    *[p for k in range(4) for p in phase(k)],
    # 12 V side damper from loop.bulk_cap: 11.3 mF with 9 mOhm in total -> eight 1.5 mF polymer
    # capacitors whose ESR must come to about 70 mOhm each (placeholder 10 x 10 mm footprint)
    *[(f"C{60 + j}", "Device:C_Polarized", "1m5 16V polymer", CP10, two("V12", "GND"), None) for j in range(8)],
    *divider("R5", "R6", "C5", "V12", "V12_SENSE", "39k2 1%", "10k 1%"),    # 16.24 V full scale
    *divider("R7", "R8", "C6", "V48", "V48_SENSE", "180k 1%", "10k 1%"),    # 62.7 V full scale
]
POWER_FLAGS = ["GND", "+3V3", "V12", "V48", "VREG_IN", "BOOT1", "BOOT2", "BOOT3", "BOOT4"]
POWER_NETS = ["V48", "V12", "SW1", "SW2", "SW3", "SW4", "LX1", "LX2", "LX3", "LX4", "GND"]
