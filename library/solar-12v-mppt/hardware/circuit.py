"""solar-12v-mppt power board: the one circuit description both the schematic and the PCB are built from.

A power stage that plugs into a NUCLEO-G474RE through J4 (jumper wires to the Morpho pins listed in
../README.md). REFERENCE ONLY, unbuilt: part values are a starting design, not a qualified build.

Each part: (reference, KiCad symbol, value, footprint, {pin number: net}, manufacturer part or None).
"""

R0805 = "Resistor_SMD:R_0805_2012Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
R2512 = "Resistor_SMD:R_2512_6332Metric"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"


def two(a, b):
    return {"1": a, "2": b}


PARTS = [
    # connectors and protection
    ("J1", "Connector:Screw_Terminal_01x02", "PANEL", TB2, two("PV_IN", "GND"), None),
    ("J2", "Connector:Screw_Terminal_01x02", "BATTERY", TB2, two("BAT_T", "GND"), None),
    ("F1", "Device:Fuse", "15A", "Fuse:Fuseholder_Blade_Mini_Keystone_3568", two("BAT_T", "VBAT"), None),
    ("D1", "Device:D_Schottky", "10A 45V", "Diode_SMD:D_PowerDI-5", {"1": "VPV", "2": "PV_IN"}, None),
    ("J3", "Connector_Generic:Conn_01x02", "NTC 10k B3950", "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
     two("NTC_SENSE", "GND"), None),
    ("J4", "Connector_Generic:Conn_02x05_Odd_Even", "TO NUCLEO", "Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Vertical",
     {"1": "+3V3", "2": "GND", "3": "PWM_H", "4": "PWM_L", "5": "VPV_SENSE", "6": "IPV_SENSE",
      "7": "VBAT_SENSE", "8": "IBAT_SENSE", "9": "NTC_SENSE", "10": "GND"}, None),
    # panel current sense: high-side shunt, gain 100, 3.3 mOhm -> 10 A = 3.3 V
    ("R1", "Device:R", "3m3 1%", R2512, two("VPV", "VIN"), None),
    ("U2", "Amplifier_Current:INA181", "INA181A3", "Package_TO_SOT_SMD:SOT-23-6",
     {"1": "IPV_SENSE", "2": "GND", "3": "VPV", "4": "VIN", "5": "GND", "6": "+3V3"}, "INA181A3IDBVR"),
    ("C13", "Device:C", "100n", C0805, two("+3V3", "GND"), None),
    # input capacitors
    ("C1", "Device:C", "10u 50V X7R", C1210, two("VIN", "GND"), None),
    ("C2", "Device:C", "10u 50V X7R", C1210, two("VIN", "GND"), None),
    ("C3", "Device:C", "10u 50V X7R", C1210, two("VIN", "GND"), None),
    ("C4", "Device:C_Polarized", "100u 35V", "Capacitor_SMD:CP_Elec_8x10", two("VIN", "GND"), None),
    # half bridge
    ("Q1", "Transistor_FET:BSC028N06LS3", "BSC028N06LS3", "Package_TO_SOT_SMD:TDSON-8-1",
     {"1": "SW", "2": "SW", "3": "SW", "4": "GH", "5": "VIN"}, "BSC028N06LS3G"),
    ("Q2", "Transistor_FET:BSC028N06LS3", "BSC028N06LS3", "Package_TO_SOT_SMD:TDSON-8-1",
     {"1": "GND", "2": "GND", "3": "GND", "4": "GL", "5": "SW"}, "BSC028N06LS3G"),
    ("R3", "Device:R", "4R7", R0805, two("HO", "GH"), None),
    ("R4", "Device:R", "4R7", R0805, two("LO", "GL"), None),
    ("U1", "Driver_FET:HIP2101_SOIC", "HIP2101", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
     {"1": "VDRV", "2": "BOOT", "3": "HO", "4": "SW", "5": "PWM_H", "6": "PWM_L", "7": "GND", "8": "LO"}, "HIP2101IBZ"),
    ("C5", "Device:C", "220n 25V", C0805, two("BOOT", "SW"), None),
    ("C6", "Device:C", "1u 25V", C0805, two("VDRV", "GND"), None),
    ("R11", "Device:R", "10k", R0805, two("PWM_H", "GND"), None),   # gates held off without the MCU
    ("R12", "Device:R", "10k", R0805, two("PWM_L", "GND"), None),
    # gate-drive supply from the battery: 10 V linear regulator (driver VDD range 9-14 V)
    ("U3", "Regulator_Linear:L78L10_SOT89", "L78L10", "Package_TO_SOT_SMD:SOT-89-3",
     {"1": "VDRV", "2": "GND", "3": "VBAT"}, None),
    ("C8", "Device:C", "330n 25V", C0805, two("VBAT", "GND"), None),
    ("C9", "Device:C", "100n 25V", C0805, two("VDRV", "GND"), None),
    # output filter
    ("L1", "Device:L", "15u 10A", "Inductor_SMD:L_Bourns_SRP1245A", two("SW", "VOUT"), None),
    ("C10", "Device:C", "10u 25V X7R", C1210, two("VOUT", "GND"), None),
    ("C11", "Device:C", "10u 25V X7R", C1210, two("VOUT", "GND"), None),
    ("C12", "Device:C_Polarized", "220u 25V", "Capacitor_SMD:CP_Elec_8x10", two("VOUT", "GND"), None),
    # battery current sense
    ("R2", "Device:R", "3m3 1%", R2512, two("VOUT", "VBAT"), None),
    ("U4", "Amplifier_Current:INA181", "INA181A3", "Package_TO_SOT_SMD:SOT-23-6",
     {"1": "IBAT_SENSE", "2": "GND", "3": "VOUT", "4": "VBAT", "5": "GND", "6": "+3V3"}, "INA181A3IDBVR"),
    ("C14", "Device:C", "100n", C0805, two("+3V3", "GND"), None),
    # voltage dividers (33.3 V and 20.1 V full scale) and ADC input filters
    ("R5", "Device:R", "91k 1%", R0805, two("VIN", "VPV_SENSE"), None),
    ("R6", "Device:R", "10k 1%", R0805, two("VPV_SENSE", "GND"), None),
    ("R7", "Device:R", "51k 1%", R0805, two("VBAT", "VBAT_SENSE"), None),
    ("R8", "Device:R", "10k 1%", R0805, two("VBAT_SENSE", "GND"), None),
    ("C15", "Device:C", "10n", C0805, two("VPV_SENSE", "GND"), None),
    ("C16", "Device:C", "10n", C0805, two("VBAT_SENSE", "GND"), None),
    ("C18", "Device:C", "10n", C0805, two("IPV_SENSE", "GND"), None),
    ("C19", "Device:C", "10n", C0805, two("IBAT_SENSE", "GND"), None),
    ("R9", "Device:R", "10k 1%", R0805, two("+3V3", "NTC_SENSE"), None),
    ("C17", "Device:C", "100n", C0805, two("NTC_SENSE", "GND"), None),
]

# nets with no power_out pin on them get a PWR_FLAG in the schematic (they come in on connectors)
POWER_FLAGS = ["GND", "+3V3", "VBAT", "VIN", "BOOT"]


def bom_csv() -> str:
    """Bill of materials grouped by value, footprint and part number. No prices: add them as a
    dated snapshot when a build is costed."""
    groups: dict = {}
    for ref, _sym, value, fp, _pins, mpn in PARTS:
        groups.setdefault((value, fp, mpn or ""), []).append(ref)
    lines = ["references,quantity,value,footprint,manufacturer_part"]
    for (value, fp, mpn), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
        lines.append(f'"{" ".join(refs)}",{len(refs)},"{value}","{fp}","{mpn}"')
    return "\n".join(lines) + "\n"
