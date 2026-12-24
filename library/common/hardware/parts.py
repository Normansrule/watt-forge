"""Footprints and part blocks shared by the library's circuit.py files (pinouts from the KiCad 9
symbol libraries, which is where every pin number here was checked)."""
R0805 = "Resistor_SMD:R_0805_2012Metric"
R1206 = "Resistor_SMD:R_1206_3216Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
CP63 = "Capacitor_SMD:CP_Elec_6.3x7.7"
CP8 = "Capacitor_SMD:CP_Elec_8x10"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"
L12 = "Inductor_SMD:L_Bourns_SRP1245A"
L12R = "Inductor_SMD:L_Bourns_SRR1260"
DSMB = "Diode_SMD:D_SMB"
NFET = ("Transistor_FET:BSC028N06LS3", "Package_TO_SOT_SMD:TDSON-8-1", "BSC028N06LS3G")   # 1-3 S, 4 G, 5 D


def two(a, b):
    return {"1": a, "2": b}


def nfet(ref, d, g, s):
    return (ref, NFET[0], "BSC028N06LS3", NFET[1], {"1": s, "2": s, "3": s, "4": g, "5": d}, NFET[2])


def header(ref, nets):
    """2 x n pin header to the microcontroller board; nets in pin order."""
    n = len(nets) // 2
    return (ref, f"Connector_Generic:Conn_02x{n:02d}_Odd_Even", "TO MCU",
            f"Connector_PinHeader_2.54mm:PinHeader_2x{n:02d}_P2.54mm_Vertical",
            {str(k + 1): v for k, v in enumerate(nets)}, None)


def terminal(ref, value, a, b):
    return (ref, "Connector:Screw_Terminal_01x02", value, TB2, two(a, b), None)


def divider(r_top, r_bot, c, top, mid, vt, vb):
    """Voltage divider into an ADC pin with a 10 nF filter."""
    return [(r_top, "Device:R", vt, R0805, two(top, mid), None),
            (r_bot, "Device:R", vb, R0805, two(mid, "GND"), None),
            (c, "Device:C", "10n", C0805, two(mid, "GND"), None)]


def low_side_driver(ref, c_ref, r_ref, r_off_ref, rpd_ref, vdd, gate, in_pos, in_neg, pwm_pulldown):
    """UCC27511 (1 VDD, 2 OUTH, 3 OUTL, 4 GND, 5 IN-, 6 IN+): its split outputs set the turn-on
    (4.7 Ohm) and turn-off (2.2 Ohm) gate resistance separately."""
    return [(ref, "Driver_FET:UCC27511ADBV", "UCC27511A", "Package_TO_SOT_SMD:SOT-23-6",
             {"1": vdd, "2": gate + "_ON", "3": gate + "_OFF", "4": "GND", "5": in_neg, "6": in_pos}, "UCC27511ADBVR"),
            (c_ref, "Device:C", "1u 25V", C0805, two(vdd, "GND"), None),
            (r_ref, "Device:R", "4R7", R0805, two(gate + "_ON", gate), None),
            (r_off_ref, "Device:R", "2R2", R0805, two(gate + "_OFF", gate), None),
            (rpd_ref, "Device:R", "10k", R0805, two(pwm_pulldown, "GND"), None)]


def inverting_sense(u, rin, rf, c, cdec, vneg, out, vin_val, vf_val):
    """MCP6001 inverting amplifier: a negative rail in, 0..3.3 V out (gain -rf/rin)."""
    return [(u, "Amplifier_Operational:MCP6001-OT", "MCP6001", "Package_TO_SOT_SMD:SOT-23-5",
             {"1": out, "2": "GND", "3": "GND", "4": "INV", "5": "+3V3"}, "MCP6001T-I/OT"),
            (rin, "Device:R", vin_val, R0805, two(vneg, "INV"), None),
            (rf, "Device:R", vf_val, R0805, two("INV", out), None),
            (c, "Device:C", "10n", C0805, two(out, "GND"), None),
            (cdec, "Device:C", "100n", C0805, two("+3V3", "GND"), None)]
