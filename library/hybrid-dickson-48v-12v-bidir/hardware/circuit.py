"""hybrid-dickson-48v-12v-bidir power board: seven EPC2302 GaN switches, two flying capacitors, one
inductor, 300 W in either direction. REFERENCE ONLY, unbuilt. Values from
watt_forge/library/hybrid_dickson.py and hd_control.py; see README.md here.

Pinouts: EPC2302 from its datasheet (page 11), everything else from the KiCad 9 symbol libraries and
checked against the makers' datasheets (1EDN7550B, LT3014, NCP718, INA240).
Each part: (reference, KiCad symbol, value, footprint, {pin number: net}, manufacturer part or None)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "hardware"))
from parts import C0805, C1210, R0805, R1206, TB2, header, two  # noqa: E402

NAME = "hybrid-dickson-48v-12v-bidir"
TITLE = "hybrid-dickson-48v-12v-bidir: 48 V / 12 V bidirectional 3:1 hybrid Dickson, GaN, 300 W"
W, H = 124.0, 108.0
PAPER, COLS = "A1", 20
ZONES_FIRST = True
POWER_CLEARANCE = 0.2
POWER_TRACK, POWER_VIA = 0.4, (0.6, 0.3)    # tracks only tap the power nets: the current runs in the pours
R0603, C0603 = "Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0603_1608Metric"
SOD, NT = "Diode_SMD:D_SOD-123F", "NetTie:NetTie-2_SMD_Pad0.5mm"
LUG = "MountingHole:MountingHole_4.3mm_M4_Pad_Via"
SCHOTTKY = "100V 1A Schottky"
PARTS, PLACE = [], {}


def add(ref, sym, value, fp, pins, x, y, rot=0, mpn=None):
    PARTS.append((ref, sym, value, fp, pins, mpn))
    PLACE[ref] = (round(x, 3), round(y, 3), rot % 360)


def lug(ref, value, net, x, y):
    add(ref, "Connector_Generic:Conn_01x01", value, LUG, {"1": net}, x, y)


# ------------------------------------------------------------------ one switch with its gate drive
def switch(n, d, s, pwm, x, y, rot, feed, up=False):
    """Switch n between nets d and s, with a 1EDN7550B whose ground is the switch's own source. The
    driver reads its input as a difference through 33 k resistors, which its datasheet allows for up to
    72 V between logic ground and driver ground (0.1 % resistors), so no isolator is needed.

    feed: None     driver on the shared +5V rail (source at ground)
          "VAUX"   bootstrap from the 12 V auxiliary supply, then a 5 V regulator
          a net    the switch's own drain, then an 80 V regulator (S2, S3: their sources never reach ground)
    up: put the supply parts on the gate side of the driver instead of below it."""
    k, g, vg = f"K{n}", f"G{n}", f"VG{n}" if feed else "+5V"
    r, c = 10 * n, 10 * n

    def at(dx, dy, a=0):
        sign = -1 if rot == 180 else 1
        return x + sign * dx, y + sign * dy, a + rot
    add(f"Q{n}", "WattForge:EPC2302", "EPC2302", "WattForge:EPC2302_QFN-7_3x5mm",
        {"1": g, "2": s, "4": s, "6": s, "3": d, "5": d, "7": d}, x, y, rot, "EPC2302")
    add(f"NT{n}", "Device:NetTie_2", "Kelvin source", NT, two(s, k), *at(-3.5, 0.55, 180))
    add(f"U{n}", "Driver_FET:1EDN7550B", "1EDN7550B", "Package_TO_SOT_SMD:SOT-23-6",
        {"1": f"INN{n}", "2": k, "3": f"INP{n}", "4": f"VD{n}", "5": f"GP{n}", "6": f"GM{n}"}, *at(-8.6, -0.9),
        "1EDN7550BXTSA1")
    add(f"R{r + 1}", "Device:R", "2R2", R0603, two(f"GP{n}", g), *at(-4.9, -0.7))
    add(f"R{r + 2}", "Device:R", "1R0", R0603, two(f"GM{n}", g), *at(-4.9, -2.2))
    add(f"R{r + 3}", "Device:R", "33k 0.1%", R0603, two(k, f"INN{n}"), *at(-12.2, -2.1))
    add(f"R{r + 4}", "Device:R", "33k 0.1%", R0603, two(pwm, f"INP{n}"), *at(-12.2, 0.1))
    add(f"C{c + 1}", "Device:C", "1u 16V", C0603, two(f"VD{n}", k), *at(-5.2, 1.9))
    # 22 Ohm between supply and driver, as the driver's datasheet asks when its ground is a Kelvin source
    add(f"R{r + 5}", "Device:R", "2R2" if feed else "22R", R0603, two(vg, f"VD{n}"), *at(-8.6, 1.9))
    if feed is None:
        return
    y0 = -5.6 if up else 5.0
    row = -1 if up else 1
    fixed = feed == "VAUX"
    pins = {"1": f"BS{n}", "2": k, "3": f"BS{n}", "4": "" if fixed else f"ADJ{n}", "5": vg}
    add(f"U{10 + n}", "Regulator_Linear:NCP718xSN500" if fixed else "Regulator_Linear:LT3014xS5",
        "NCP718 5V" if fixed else "LT3014", "Package_TO_SOT_SMD:SOT-23-5", pins, *at(-8.6, y0),
        "NCP718ASN500T1G" if fixed else "LT3014ES5")
    add(f"C{c + 2}", "Device:C", "1u 16V", C0603, two(vg, k), *at(-4.9, y0 - (0.95 if not up else -0.95)))
    add(f"C{c + 3}", "Device:C", "1u 50V" if fixed else "1u 100V", C0805, two(f"BS{n}", k), *at(-12.0, y0, 270))
    add(f"R{r + 6}", "Device:R", "2R2" if fixed else "10R", R0603, two(f"BF{n}", f"BS{n}"), *at(-14.2, y0, 270))
    add(f"D{n}", "Device:D_Schottky", SCHOTTKY, SOD, two(f"BF{n}", feed), *at(-16.4, y0, 90))
    if not fixed:                                             # 1.22 V x (1 + 309k/100k) = 4.99 V
        add(f"R{r + 7}", "Device:R", "309k 1%", R0603, two(vg, f"ADJ{n}"), *at(-4.9, y0 + 0.56 * row))
        add(f"R{r + 8}", "Device:R", "100k 1%", R0603, two(f"ADJ{n}", k), *at(-4.9, y0 + 2.04 * row))


X0 = 66.0
switch(3, "VH", "C2T", "GA", X0, 18, 0, "VH")
switch(2, "C2T", "C1T", "GB", X0, 28.8, 0, "C2T")
switch(1, "C1T", "X", "GA", X0, 45, 0, "VAUX")
switch(4, "X", "C2B", "GB_N", 76, 36, 180, "VAUX", up=True)
switch(5, "C2B", "GND", "GA_N", 112, 36, 0, None)
switch(6, "X", "C1B", "GA_N", 47, 58, 0, "VAUX", up=True)
switch(7, "C1B", "GND", "GB_N", 12.5, 58, 180, None)

# ------------------------------------------------------------------ power path
for j in range(8):                                            # C2, at 32 V: 20 uF effective at bias
    add(f"C{100 + j}", "Device:C", "4u7 100V X7R", C1210, two("C2T", "C2B"), 73.6 + 3.3 * j, 27.0, 270)
for j in range(6):                                            # C1, at 16 V: the same 20 uF at its own bias
    add(f"C{110 + j}", "Device:C", "4u7 50V X7R", C1210, two("C1T", "C1B"), 22.0 - 3.3 * j, 43.2, 270)
for j in range(8):
    add(f"C{120 + j}", "Device:C", "4u7 100V X7R", C1210, two("VH", "GND"), 63.5 + 3.3 * j, 8.0, 90)
for j in range(2):
    add(f"C{130 + j}", "Device:C_Polarized", "100u 80V", "Capacitor_SMD:CP_Elec_10x10", two("VH", "GND"),
        96.0 + 13.5 * j, 9.8, 0)
lug("J1", "48V SIDE +", "VH", 118.2, 18.8)
lug("J2", "48V SIDE -", "GND", 118.2, 28.4)
add("L1", "Device:L", "0u47 60A", "Inductor_SMD:L_Vishay_IHLP-6767", two("X", "LX"), 68, 64, 270)
add("R1", "Device:R", "0R0005 3W", "Resistor_SMD:R_2512_6332Metric", two("LX", "V12"), 68, 78.5, 270)
for j in range(6):
    add(f"C{140 + j}", "Device:C", "47u 25V X5R", C1210, two("V12", "GND"), 45.5 + 3.3 * j, 88.5, 270)
for j in range(2):
    add(f"C{150 + j}", "Device:C_Polarized", "470u 16V polymer", "Capacitor_SMD:CP_Elec_10x10",
        two("V12", "GND"), 88.0 + 13.5 * j, 91.5, 0)
lug("J3", "12V SIDE +", "V12", 68, 95.5)
lug("J4", "12V SIDE -", "GND", 78.5, 99.5)

# ------------------------------------------------------------------ pre-charge: every gate off, 1/3 and 2/3 of VH
add("R2", "Device:R", "10k 1%", R1206, two("VH", "C2T"), 90, 17.6, 270)
add("R3", "Device:R", "10k 1%", R1206, two("C2T", "C1T"), 70.8, 28.9, 270)
add("R4", "Device:R", "10k 1%", R1206, two("C1T", "GND"), 27.5, 43.0, 270)
add("R5", "Device:R", "4k7", R1206, two("C1B", "GND"), 51.6, 62.6, 0)
add("R6", "Device:R", "4k7", R1206, two("C2B", "GND"), 119.5, 36.0, 270)

# ------------------------------------------------------------------ current sense and over-current trip
add("R7", "Device:R", "10R", R0603, two("LX", "ISP"), 73.6, 76.0, 0)
add("R8", "Device:R", "10R", R0603, two("V12", "ISN"), 73.6, 81.0, 0)
add("C1", "Device:C", "10n", C0603, two("ISP", "ISN"), 76.8, 78.5, 270)
add("U8", "Amplifier_Current:INA240A2D", "INA240A2", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    {"1": "ISN", "2": "GND", "3": "GND", "4": "GND", "5": "ISNS", "6": "+3V3", "7": "+3V3", "8": "ISP"},
    82.0, 78.5, 0, "INA240A2D")
add("C2", "Device:C", "100n", C0603, two("+3V3", "GND"), 82.0, 74.4, 0)
# two comparators, each high while the current is inside its limit (+45 A, -45 A)
for ref, plus, minus, out, dec, y in (("U9", "I_HI", "ISNS", "OK_HI", "C3", 73.0), ("U18", "ISNS", "I_LO", "OK_LO", "C9", 78.6)):
    add(ref, "Comparator:MCP6561-OT", "MCP6561", "Package_TO_SOT_SMD:SOT-23-5",
        {"1": out, "2": "GND", "3": plus, "4": minus, "5": "+3V3"}, 99.0, y, 0, "MCP6561T-E/OT")
    add(dec, "Device:C", "100n", C0603, two("+3V3", "GND"), 99.0, y - 2.6, 0)
add("R9", "Device:R", "1k58 1%", R0603, two("+3V3", "I_HI"), 90.0, 78.5, 90)
add("R91", "Device:R", "6k81 1%", R0603, two("I_HI", "I_LO"), 91.8, 78.5, 90)
add("R92", "Device:R", "1k58 1%", R0603, two("I_LO", "GND"), 93.6, 78.5, 90)
add("D8", "Device:D_Schottky", "BAT54-class", SOD, two("OK_HI", "FLT_N"), 104.0, 73.0, 0)
add("D9", "Device:D_Schottky", "BAT54-class", SOD, two("OK_LO", "FLT_N"), 104.0, 78.6, 0)
add("R93", "Device:R", "4k7", R0603, two("+3V3", "FLT_N"), 107.6, 75.8, 90)

# ------------------------------------------------------------------ voltage sense
add("R94", "Device:R", "215k 0.1%", R0805, two("VH", "VH_SENSE"), 57.5, 9.0, 180)       # 66.1 V full scale
add("R95", "Device:R", "11k3 0.1%", R0805, two("VH_SENSE", "GND"), 53.0, 9.0, 180)
add("C4", "Device:C", "10n", C0603, two("VH_SENSE", "GND"), 53.0, 6.5, 180)
add("R96", "Device:R", "20k 0.1%", R0805, two("V12", "V12_SENSE"), 57.0, 81.5, 180)     # 16.5 V full scale
add("R97", "Device:R", "4k99 0.1%", R0805, two("V12_SENSE", "GND"), 52.5, 81.5, 180)
add("C5", "Device:C", "10n", C0603, two("V12_SENSE", "GND"), 52.5, 79.0, 180)
# C2T moves between 2/3 and all of VH, so this divider is fast (about 1 kOhm) and has NO filter capacitor
add("R98", "Device:R", "14k 0.1%", R1206, two("C2T", "V2_SENSE"), 100.4, 26.4, 270)      # 49.5 V full scale
add("R99", "Device:R", "1k 0.1%", R0805, two("V2_SENSE", "GND"), 103.8, 27.0, 270)

# ------------------------------------------------------------------ auxiliary supplies and the controller board
add("J5", "Connector:Screw_Terminal_01x02", "12V AUX IN", TB2, two("VAUX", "GND"), 10, 84, 270)
add("C6", "Device:C", "10u 25V X7R", C1210, two("VAUX", "GND"), 20.0, 83.0, 270)
add("U10", "Regulator_Linear:NCP718xSN500", "NCP718 5V", "Package_TO_SOT_SMD:SOT-23-5",
    {"1": "VAUX", "2": "GND", "3": "VAUX", "4": "", "5": "+5V"}, 26.0, 83.0, 0, "NCP718ASN500T1G")
add("C7", "Device:C", "10u 25V X7R", C1210, two("+5V", "GND"), 32.0, 83.5, 270)
add("J6", *header("J6", ["+3V3", "GND", "GA", "GND", "GA_N", "GND", "GB", "GND", "GB_N", "GND", "FLT_N", "GND",
                         "ISNS", "GND", "V12_SENSE", "VH_SENSE", "V2_SENSE", "GND"])[1:5], 18.0, 99.0, 90)
for j, net in enumerate(("GA", "GA_N", "GB", "GB_N")):
    add(f"R{101 + j}", "Device:R", "10k", R0603, two(net, "GND"), 42.0, 91.5 + 2.4 * j, 0)
add("C8", "Device:C", "100n", C0603, two("+3V3", "GND"), 13.0, 101.0, 90)

# ------------------------------------------------------------------ copper pours on the top layer
POWER_NETS = ["VH", "C2T", "C1T", "X", "C2B", "C1B", "LX", "V12", "GND"]
POWER_FLAGS = ["GND", "+3V3", "VAUX", "VH", "V12"] + [f"VD{n}" for n in range(1, 8)] \
    + [f"BS{n}" for n in (1, 2, 3, 4, 6)] + [f"K{n}" for n in range(1, 8)]
POWER_ZONES = [
    ("VH", 3, [(60.5, 8.9), (89.7, 8.9), (89.7, 7.4), (94.4, 7.4), (94.4, 13.3), (103.2, 13.3), (103.2, 7.4), (107.8, 7.4),
               (107.8, 12.4), (122.4, 12.4), (122.4, 23), (112.6, 23), (112.6, 16.7), (62.4, 16.7), (62.4, 13), (60.5, 13)]),
    ("C2T", 3, [(63.2, 19.8), (71.5, 19.8), (71.5, 18.6), (102, 18.6), (102, 25.5), (72.6, 25.5), (72.6, 28.1), (69.4, 28.1),
                (69.4, 27.5), (63.2, 27.5)]),
    ("C1T", 3, [(63.2, 30.6), (69.0, 30.6), (69.0, 29.7), (72.4, 29.7), (72.4, 34), (69.2, 34), (69.2, 43.7), (62.6, 43.7), (62.6, 40.6),
                (29.2, 40.6), (29.2, 42.2), (3.6, 42.2), (3.6, 37), (63.2, 37)]),
    ("C2B", 3, [(72.6, 27.9), (98.6, 27.9), (98.6, 30.4), (121.3, 30.4), (121.3, 35.1), (109.3, 35.1), (109.3, 32.6), (79.2, 32.6),
                (79.2, 34.2), (72.8, 34.2)]),
    ("C1B", 3, [(3.2, 44), (24.2, 44), (24.2, 47.5), (8.4, 47.5), (8.4, 59.8), (15.8, 59.8), (15.8, 62.4), (43.8, 62.4), (43.8, 59.9),
                (50.4, 59.9), (50.4, 67), (3.2, 67)]),
    ("X", 3, [(63.2, 46.8), (69.6, 46.8), (69.6, 41.5), (72.8, 41.5), (72.8, 37.8), (79.2, 37.8), (79.2, 59.5), (57, 59.5), (57, 56.2),
              (44, 56.2), (44, 52.6), (63.2, 52.6)]),
    ("LX", 3, [(60, 68.5), (76, 68.5), (76, 74.5), (73.8, 74.5), (73.8, 76.6), (62, 76.6)]),
    ("V12", 3, [(62, 80.3), (73.8, 80.3), (73.8, 84.2), (99.8, 84.2), (99.8, 93.4), (95.3, 93.4), (95.3, 86.6), (86, 86.6), (86, 93.4),
                (73.2, 93.4), (73.2, 100.6), (62.6, 100.6), (62.6, 88), (43.8, 88), (43.8, 84.2), (62, 84.2)]),
    ("GND", 4, [(108.4, 36.2), (109.3, 36.2), (109.3, 37.9), (115.3, 37.9), (115.3, 42.3), (108.4, 42.3)]),     # S5 source
    ("GND", 4, [(16.1, 57.8), (15.2, 57.8), (15.2, 56.1), (9.2, 56.1), (9.2, 51.7), (16.1, 51.7)]),             # S7 source
]
# ground vias under the sources of S5 and S7, where the freewheel current enters the ground plane
VIAS = [("GND", 109.8 + 0.9 * i, 39.6 + 0.9 * j) for i in range(6) for j in range(3)] \
    + [("GND", 10.0 + 0.9 * i, 52.6 + 0.9 * j) for i in range(6) for j in range(3)]
NO_FANOUT = ["Q5", "Q7", "NT5", "NT7"]     # no vias in the transistors' pads
# top-layer areas (x0, y0, x1, y1) closed to tracks while routing, so that no signal cuts a power pour in two
NO_TRACKS = [
    (62.5, 10.5, 88.5, 15.7), (88.5, 14.2, 112, 15.7),                                           # VH
    (64.2, 20.8, 101, 24.5), (64.2, 24.5, 68.5, 26.5),                                           # C2T
    (64.2, 31.6, 68.2, 42.7), (4.6, 38.0, 64.2, 39.6),                                           # C1T
    (74, 29.5, 97.6, 31.6), (73.8, 31.6, 78.2, 33.2), (97.6, 31.2, 120.3, 31.8),                 # C2B
    (4.2, 45, 23.2, 46.5), (4.2, 46.5, 7.4, 66), (7.4, 63.4, 49.4, 66),                          # C1B
    (64.2, 47.8, 78.2, 58.5), (73.8, 38.8, 78.2, 47.8), (45, 53.6, 64.2, 55.2),                  # X
    (61.5, 69.5, 75, 73.5), (63, 81.3, 72.8, 92), (44.8, 85.1, 98.8, 85.7), (63.6, 92, 72.2, 99.6),   # LX, V12
]
PLANE_ONLY = ["GND"]
REFS_ON_FAB = True              # parts are too close for silkscreen names: see the assembly drawing layer
