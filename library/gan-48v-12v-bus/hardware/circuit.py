"""gan-48v-12v-bus power board: synchronous buck, two EPC2302 GaN transistors, 48 V to 12 V at 250 W,
500 kHz. REFERENCE ONLY, unbuilt. Values from watt_forge/library/wave1.py (design) and loop.py (control,
bulk damper); see ../README.md and README.md here.

Pinouts: EPC2302 symbol and land pattern shared with the hybrid flagship (library/common/hardware/lib),
checked against EPC's datasheet page 11 (revised April 29, 2026). Everything else from the KiCad 9 symbol
libraries. Inductor: Vishay IHLP-6767GZ-11 datasheet (revision 07-Oct-2026).
Each part: (reference, KiCad symbol, value, footprint, {pin number: net}, manufacturer part or None)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C0805, C1210, R0805, R1206, TB2, header, two  # noqa: E402

NAME = "gan-48v-12v-bus"
TITLE = "gan-48v-12v-bus: 48 V to 12 V synchronous buck, GaN, 250 W"
W, H = 92.0, 76.0
PAPER, COLS = "A2", 12
ZONES_FIRST = True
POWER_CLEARANCE = 0.2
POWER_TRACK, POWER_VIA = 0.4, (0.6, 0.3)    # tracks only tap the power nets: the current runs in the pours
R0603, C0603 = "Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric"
SOD, NT = "Diode_SMD:D_SOD-123F", "NetTie:NetTie-2_SMD_Pad0.5mm"
LUG = "MountingHole:MountingHole_4.3mm_M4_Pad_Via"
CP10 = "Capacitor_SMD:CP_Elec_10x10"
PARTS, PLACE = [], {}


def add(ref, sym, value, fp, pins, x, y, rot=0, mpn=None):
    PARTS.append((ref, sym, value, fp, pins, mpn))
    PLACE[ref] = (round(x, 3), round(y, 3), rot % 360)


def lug(ref, value, net, x, y):
    add(ref, "Connector_Generic:Conn_01x01", value, LUG, {"1": net}, x, y)


# ------------------------------------------------------------------ one switch with its gate drive
def switch(n, d, s, pwm, x, y, high):
    """Switch n between nets d and s, with a 1EDN7550B whose ground is the switch's own source (Kelvin).
    The driver reads its input as a difference through 33 k resistors; its datasheet (Rev. 2.5, table 16)
    allows -72 to +84 V between logic ground and driver ground with 0.1 % resistors at 3.3 V logic, so the
    high side needs no isolator (largest shift here: 60 V, the top of the input range).
    high: bootstrap from the 12 V auxiliary supply, then a 5 V regulator (EPC2302 gate limit 6 V; a plain
    bootstrap diode could overcharge the gate, because the switch node rings below ground in dead time)."""
    k, g, vg = f"K{n}", f"G{n}", f"VG{n}" if high else "+5V"
    r, c = 10 * n, 10 * n
    add(f"Q{n}", "WattForge:EPC2302", "EPC2302", "WattForge:EPC2302_QFN-7_3x5mm",
        {"1": g, "2": s, "4": s, "6": s, "3": d, "5": d, "7": d}, x, y, 0, "EPC2302")
    add(f"NT{n}", "Device:NetTie_2", "Kelvin source", NT, two(s, k), x - 3.5, y + 0.55, 180)
    add(f"U{n}", "Driver_FET:1EDN7550B", "1EDN7550B", "Package_TO_SOT_SMD:SOT-23-6",
        {"1": f"INN{n}", "2": k, "3": f"INP{n}", "4": f"VD{n}", "5": f"GP{n}", "6": f"GM{n}"}, x - 8.6, y - 0.9,
        0, "1EDN7550BXTSA1")
    add(f"R{r + 1}", "Device:R", "2R2", R0603, two(f"GP{n}", g), x - 4.9, y - 0.7)
    add(f"R{r + 2}", "Device:R", "1R0", R0603, two(f"GM{n}", g), x - 4.9, y - 2.2)
    add(f"R{r + 3}", "Device:R", "33k 0.1%", R0603, two(k, f"INN{n}"), x - 12.2, y - 2.1)
    add(f"R{r + 4}", "Device:R", "33k 0.1%", R0603, two(pwm, f"INP{n}"), x - 12.2, y + 0.1)
    add(f"C{c + 1}", "Device:C", "1u 16V", C0603, two(f"VD{n}", k), x - 5.2, y + 1.9)
    # 22 Ohm between supply and driver, as the driver's datasheet asks when its ground is a Kelvin source
    add(f"R{r + 5}", "Device:R", "2R2" if high else "22R", R0603, two(vg, f"VD{n}"), x - 8.6, y + 1.9)
    if not high:
        return
    y0 = y + 5.0
    add(f"U{10 + n}", "Regulator_Linear:NCP718xSN500", "NCP718 5V", "Package_TO_SOT_SMD:SOT-23-5",
        {"1": f"BS{n}", "2": k, "3": f"BS{n}", "4": "", "5": vg}, x - 8.6, y0, 0, "NCP718ASN500T1G")
    add(f"C{c + 2}", "Device:C", "1u 16V", C0603, two(vg, k), x - 4.9, y0 - 0.95)
    add(f"C{c + 3}", "Device:C", "1u 50V", C0805, two(f"BS{n}", k), x - 12.0, y0, 270)
    add(f"R{r + 6}", "Device:R", "2R2", R0603, two(f"BF{n}", f"BS{n}"), x - 14.2, y0, 270)
    add(f"D{n}", "Device:D_Schottky", "100V 1A Schottky", SOD, two(f"BF{n}", "VAUX"), x - 16.4, y0, 90)


QX = 40.0
switch(1, "VIN", "SW", "PWM_H", QX, 16.0, True)
switch(2, "SW", "GND", "PWM_L", QX, 30.0, False)

# ------------------------------------------------------------------ power path
for j in range(8):                                  # input: 8 x 4.7 uF 100 V, about 12 uF left at 48 V bias
    add(f"C{60 + j}", "Device:C", "4u7 100V X7R", C1210, two("VIN", "GND"), 32.0 + 3.3 * j, 5.8, 90)
add("C30", "Device:C_Polarized", "100u 80V", CP10, two("VIN", "GND"), 60.0, 18.0, 270)   # input damping
lug("J1", "48V IN +", "VIN", 72.0, 7.0)
lug("J2", "48V IN -", "GND", 86.0, 22.0)
# 2.2 uH, Isat 28 A typ. (20 % drop), heat rating 43.5 A, DCR 1.98 mOhm max (Vishay datasheet).
# Peak current at 250 W is 25.0 A (25.2 A at 60 V in): 10 % under the saturation rating. The entry is rated
# 250 W for this reason: at 300 W the peak would reach 29 A, past saturation (see README.md here).
add("L1", "Device:L", "2u2 28A", "Inductor_SMD:L_Vishay_IHLP-6767", two("SW", "LX"), 60.0, 34.0, 0,
    "IHLP6767GZER2R2M11")
add("R1", "Device:R", "0R0005 3W", "Resistor_SMD:R_2512_6332Metric", two("LX", "VOUT"), 73.0, 45.5, 270)
for j in range(6):                                  # ripple capacitors (design: 17.4 uF effective)
    add(f"C{50 + j}", "Device:C", "47u 25V X5R", C1210, two("VOUT", "GND"), 38.0 + 3.3 * j, 59.5, 270)
# damper from loop.bulk_cap: 553 uF with 62 mOhm in total -> two 270 uF polymer capacitors whose ESR
# must come to about 124 mOhm each (or add a series resistor); placeholder 10 x 10 mm footprint
for j in range(2):
    add(f"C{40 + j}", "Device:C_Polarized", "270u 16V polymer", CP10, two("VOUT", "GND"), 62.0 + 12.0 * j, 66.0, 270)
lug("J3", "12V OUT +", "VOUT", 86.0, 52.3)
lug("J4", "12V OUT -", "GND", 86.0, 66.0)

# ------------------------------------------------------------------ current sense (over-current, telemetry)
# INA240A4 (gain 200) on 0.5 mOhm: 100 mV/A from 0 V, 33 A = 3.3 V. Negative current at light load reads 0.
add("R7", "Device:R", "10R", R0603, two("LX", "ISP"), 78.6, 42.0, 0)
add("R8", "Device:R", "10R", R0603, two("VOUT", "ISN"), 81.0, 46.8, 0)
add("C1", "Device:C", "10n", C0603, two("ISP", "ISN"), 83.5, 44.2, 90)
add("U8", "Amplifier_Current:INA240A4D", "INA240A4", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    {"1": "ISN", "2": "GND", "3": "GND", "4": "GND", "5": "ISNS", "6": "+3V3", "7": "GND", "8": "ISP"},
    85.5, 39.0, 0, "INA240A4D")
add("C2", "Device:C", "100n", C0603, two("+3V3", "GND"), 85.5, 34.6, 0)

# ------------------------------------------------------------------ voltage sense (full scales as loop.py assumes)
add("R94", "Device:R", "215k 0.1%", R0805, two("VIN", "VIN_SENSE"), 27.0, 3.5, 180)     # 66.1 V full scale
add("R95", "Device:R", "11k3 0.1%", R0805, two("VIN_SENSE", "GND"), 22.5, 3.5, 180)
add("C4", "Device:C", "10n", C0603, two("VIN_SENSE", "GND"), 22.5, 6.0, 180)
add("R5", "Device:R", "35k7 1%", R0805, two("VOUT", "VOUT_SENSE"), 31.0, 50.0, 180)   # 15.08 V full scale
add("R6", "Device:R", "10k 1%", R0805, two("VOUT_SENSE", "GND"), 26.5, 50.0, 180)
add("C5", "Device:C", "10n", C0603, two("VOUT_SENSE", "GND"), 26.5, 52.5, 180)

# ------------------------------------------------------------------ auxiliary supplies and the controller board
add("J6", "Connector:Screw_Terminal_01x02", "12V AUX IN", TB2, two("VAUX", "GND"), 6.0, 44.0, 270)
add("C6", "Device:C", "10u 25V X7R", C1210, two("VAUX", "GND"), 15.0, 44.0, 270)
add("U10", "Regulator_Linear:NCP718xSN500", "NCP718 5V", "Package_TO_SOT_SMD:SOT-23-5",
    {"1": "VAUX", "2": "GND", "3": "VAUX", "4": "", "5": "+5V"}, 20.5, 44.0, 0, "NCP718ASN500T1G")
add("C7", "Device:C", "10u 25V X7R", C1210, two("+5V", "GND"), 26.0, 44.5, 270)
add("J7", *header("J7", ["+3V3", "GND", "PWM_H", "GND", "PWM_L", "GND", "ISNS", "GND",
                         "VOUT_SENSE", "VIN_SENSE"])[1:5], 8.0, 60.0, 0)
add("R101", "Device:R", "10k", R0603, two("PWM_H", "GND"), 18.0, 62.0, 0)
add("R102", "Device:R", "10k", R0603, two("PWM_L", "GND"), 18.0, 67.0, 0)
add("C8", "Device:C", "100n", C0603, two("+3V3", "GND"), 5.0, 66.0, 90)

# ------------------------------------------------------------------ copper pours on the top layer
POWER_NETS = ["VIN", "SW", "LX", "VOUT", "GND"]
POWER_FLAGS = ["GND", "+3V3", "VAUX", "VIN", "VOUT", "VD1", "VD2", "BS1", "K1", "K2"]
POWER_ZONES = [
    ("VIN", 3, [(31, 6.9), (66, 6.9), (66, 2.2), (78, 2.2), (78, 14), (62, 14), (62, 16.4), (58, 16.4), (58, 14),
                (43.6, 14), (43.6, 14.7), (36.4, 14.7), (36.4, 12.4), (31, 12.4)]),
    ("SW", 3, [(37.2, 17.8), (42.8, 17.8), (42.8, 18.6), (54, 18.6), (54, 41), (50.6, 41), (50.6, 28.2),
               (37.2, 28.2)]),
    ("LX", 3, [(66.3, 27.5), (78, 27.5), (78, 42.7), (66.3, 42.7)]),
    ("VOUT", 3, [(36, 47.6), (91, 47.6), (91, 57), (79, 57), (79, 64.6), (59, 64.6), (59, 58.8), (36, 58.8)]),
    ("GND", 4, [(37.2, 31.8), (48, 31.8), (48, 40), (37.2, 40)]),     # Q2 source
]
# ground vias under Q2's source, where the freewheel current enters the ground plane
VIAS = [("GND", 38.4 + 0.9 * i, 34.0 + 0.9 * j) for i in range(10) for j in range(5)]
NO_FANOUT = ["Q2", "NT2"]
NO_TRACKS = [
    (32, 7.9, 57, 11.4), (67, 3.2, 77, 13),                            # VIN
    (43.6, 19.6, 53, 27.2), (51.6, 27.2, 53, 40),                      # SW
    (67.3, 28.5, 77, 41.7),                                            # LX
    (37, 48.6, 78, 56.2), (80, 48.6, 90, 56), (60, 59.6, 78, 63.6),      # VOUT
]
PLANE_ONLY = ["GND"]
REFS_ON_FAB = True
