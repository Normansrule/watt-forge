"""Converter library, wave 1: entries whose models already exist in the project.

Each entry's design point goes through the existing first-order designer (topologies.design) or the
switched-capacitor model, and every two-level entry gets an open-loop ngspice netlist at the
designer's duty cycle, so the designer and a switching simulation can be checked against each other.

Device choice: the designer only knows the parts in data/devices.json. Silicon entries use the
100 V ISC030N10NM6 because it is the only silicon MOSFET there; a 30-40 V part would lose less at
these voltages, so their loss estimates are pessimistic. Every efficiency here is an ESTIMATE from a
first-order model, not a measured result. REFERENCE ONLY.
"""
from __future__ import annotations

from typing import Dict, Optional

from .. import devices, switched_cap, topologies
from . import wave2

SI, GAN = "ISC030N10NM6", "EPC2302"

# id -> designer spec at the nominal operating point (the catalog holds the full ranges)
SPECS: Dict[str, dict] = {
    "gan-48v-12v-bus":    dict(topology="buck", vin=48.0, vout=12.0, pout=250.0, fs=500e3, device=GAN,
                              ripple_frac=0.40),   # 40 % ripple: L comes to the 2.2 uH part on the board
    "led-buck-24v":       dict(topology="buck", vin=24.0, vout=15.0, pout=18.0, fs=300e3, device=SI),
    "powerbank-boost-5v": dict(topology="boost", vin=3.7, vout=5.0, pout=10.0, fs=500e3, device=SI),
    "neg-rail-12v":       dict(topology="buck_boost", vin=12.0, vout=12.0, pout=6.0, fs=400e3, device=SI),
    "usbpd-4sw-port":     dict(topology="four_switch", vin=12.0, vout=20.0, pout=60.0, fs=400e3, device=SI),
    "auto-led-sepic":     dict(topology="sepic", vin=12.0, vout=12.0, pout=15.0, fs=400e3, device=SI),
    "cuk-low-noise-5v":   dict(topology="cuk", vin=12.0, vout=5.0, pout=2.0, fs=300e3, device=SI),
}
# one line per entry: why this topology for this application
WHY = {
    "gan-48v-12v-bus": "A 4:1 step-down at 250 W: a synchronous buck is the simplest stage, and GaN keeps "
                       "switching loss low enough to run at 500 kHz with a small inductor.",
    "led-buck-24v": "LED strings want a controlled current, not a voltage; a buck from a 24 V bus regulates the "
                    "string current directly through its inductor.",
    "powerbank-boost-5v": "One Li-ion cell (3.0-4.2 V) always sits below 5 V, so a boost is enough.",
    "neg-rail-12v": "The inverting buck-boost makes a negative rail from a positive supply with one inductor and "
                    "two switches.",
    "usbpd-4sw-port": "USB Power Delivery outputs 3.3-21 V from a 6-16.8 V pack, above and below the input: the "
                      "four-switch buck-boost covers both with a non-inverted output and one inductor.",
    "auto-led-sepic": "The 12 V car battery swings from about 6 V (cold crank) to 18 V; a SEPIC steps up or down "
                      "with a non-inverted, ground-referenced output.",
    "cuk-low-noise-5v": "The Cuk has an inductor in both the input and the output path, so both currents are "
                        "continuous: lowest ripple for a noise-sensitive negative rail.",
}
# boards that wait on a datasheet: the part change Claude recommends, why, and what it needs
HARDWARE_BLOCKED = {
    "powerbank-boost-5v": (
        "A 3.0-4.2 V cell is below the minimum supply of every MOSFET gate driver in the KiCad 9 "
        "libraries (the lowest start at 4.5 V), and the 5 V output cannot feed one at start-up. "
        "Recommended change: TI TPS61089, an integrated synchronous boost made for power banks "
        "(input from 2.7 V), with the RP2040 as supervisor (enable, measurement, protection) instead of "
        "closing the loop itself. Its pinout is in the KiCad library, but its frequency, current-limit, "
        "compensation and reference values need the TPS61089 datasheet, which this build environment "
        "cannot reach. The loop above stays as the model of the discrete design."),
    "usbpd-4sw-port": (
        "Two HIP2101 half-bridge drivers need a 9-14 V supply that a 6-16.8 V pack cannot give without "
        "another converter, and USB Power Delivery needs a protocol controller on the CC lines. "
        "Recommended change: TI LM5176 four-switch buck-boost controller (4.2-55 V input, its own gate "
        "drive) with the STM32G474 setting its reference, plus an onsemi FUSB302B PD PHY driven by the "
        "STM32G474 over I2C. Both pinouts are in the KiCad library; component values need the LM5176 and "
        "FUSB302B datasheets, which this build environment cannot reach. The PD software stack is not "
        "written."),
}
INVERTING = {"buck_boost", "cuk"}          # output polarity is negative for these
WAVE = {cid: 1 for cid in SPECS}
SPECS.update(wave2.SPECS)
WHY.update(wave2.WHY)
WAVE.update({cid: 2 for cid in wave2.SPECS})
HARDWARE_BLOCKED.update(wave2.HARDWARE_BLOCKED)
SC_SPEC = {"phone-charge-pump-2to1": dict(vin=9.0, pout=25.0, fs=500e3, c_fly=20e-6, r_sw=5e-3)}
EXISTING = {"solar-12v-mppt": "watt_forge/library/solar_12v.py",
            "flagship-3lfc-48v": "watt_forge/flagship/ (the v0.2 flagship)"}


def design(cid: str) -> dict:
    """Designer output at the nominal point. Interleaved entries are designed per phase; the result
    keeps per-phase L and inductor current, and totals for pout, iin, iout and c_out."""
    s = dict(SPECS[cid])
    n = s.pop("phases", 1)
    top = s["topology"]
    if top == "zeta":
        s["topology"] = "sepic"
    elif top == "series_cap_buck":
        s.update(topology="buck", vin=s["vin"] / 2)
    s["pout"] = s["pout"] / n
    d = topologies.design(**s)
    if n == 1 and top == s["topology"]:
        return d
    d = dict(d, topology=top, phases=n, vin=SPECS[cid]["vin"], pout=d["pout"] * n, iin=d["iin"] * n,
             iout=d["iout"] * n, c_out=d["c_out"] * n, notes=list(d["notes"]))
    if n > 1:
        d["notes"].append(f"{n} interleaved phases, each designed at {SPECS[cid]['pout'] / n:g} W; "
                          f"L and inductor current are per phase, C out is the total (no credit taken "
                          f"for ripple cancellation).")
    if top == "zeta":
        d["notes"].append("Zeta sized with the SEPIC's stresses (identical switch voltage and currents).")
    if top == "series_cap_buck":
        d["notes"].append(f"Series capacitor {series_cap(d) * 1e6:.3g} uF at {d['vin'] / 2:g} V "
                          f"(5 % ripple); each switch blocks {d['vin'] / 2:g} V.")
    return d


def series_cap(d: dict, ripple: float = 0.05) -> float:
    """Series capacitor of the two-phase series-capacitor buck: one phase's current for D T."""
    return d["iout"] / 2 * d["d"] / (d["fs"] * ripple * d["vin"] / 2)


def charge_pump(cid: str = "phone-charge-pump-2to1") -> dict:
    """2:1 series-parallel point: output resistance (slow- and fast-switching limits combined),
    output voltage and intrinsic efficiency at the spec. Gate and Coss losses are not included."""
    s = SC_SPEC[cid]
    t = switched_cap.SERIES_PARALLEL_2TO1
    i_out = s["pout"] / (t["ratio"] * s["vin"])
    rout = switched_cap.r_out(t["a_c"], [s["c_fly"]], s["fs"], t["a_r"], [s["r_sw"]] * 4)
    return {"i_out": i_out, "r_out": rout, "vout": t["ratio"] * s["vin"] - i_out * rout,
            "eta_intrinsic": switched_cap.sc_efficiency(s["vin"], t["ratio"], i_out, rout)}


def _coupling_cap(top: str, d: dict, ripple: float = 0.05) -> float:
    """SEPIC/Cuk coupling capacitor for about 5 % peak-to-peak ripple on its DC voltage."""
    vc = {"sepic": d["vin"], "zeta": d["vout"]}.get(top, d["vin"] + d["vout"])
    return d["iout"] * d["d"] / (d["fs"] * ripple * vc)


def spice_netlist(cid: str, periods: int = 600, meas_periods: int = 100) -> str:
    """Open-loop switching netlist at the designer's duty: ideal switches with the device's
    on-resistance, inductor DCR, resistive load. Initial conditions start near steady state."""
    s = SPECS[cid]
    d = design(cid)
    top = s["topology"]
    dev = devices.get(s["device"])
    ron = dev.rds(80.0)
    dcr = 4e-3
    fs, duty = d["fs"], d["d"]
    T = 1.0 / fs
    ton = duty * T
    vo = -d["vout"] if top in INVERTING else d["vout"]
    rl = d["vout"] ** 2 / d["pout"]
    il = d["il"]
    lines = [f"* {cid}: {top} open loop, duty={duty:.6f}, fs={fs:g} Hz (REFERENCE ONLY)",
             f".model SWM SW(VT=0.5 VH=0 RON={ron:.6e} ROFF=1e8)",
             f"VIN in 0 DC {d['vin']:.6f}",
             f"VG1 g1 0 PULSE(0 1 0 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
             f"VG2 g2 0 PULSE(1 0 0 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
             f"COUT out 0 {max(d['c_out'], 1e-6):.6e} IC={vo:.6f}",
             f"RLOAD out 0 {rl:.6e}"]
    n = d.get("phases", 1)
    if n > 1 and top in ("buck", "boost"):
        lines = lines[:2] + [lines[2]] + lines[5:]
        for k in range(n):
            dl = k * T / n
            lines += [f"VG1_{k} g1_{k} 0 PULSE(0 1 {dl:.6e} 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
                      f"VG2_{k} g2_{k} 0 PULSE(1 0 {dl:.6e} 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})"]
            if top == "buck":
                lines += [f"S1_{k} in sw{k} g1_{k} 0 SWM", f"S2_{k} sw{k} 0 g2_{k} 0 SWM",
                          f"L{k} sw{k} lx{k} {d['l']:.6e} IC={il:.6f}", f"RL{k} lx{k} out {dcr}"]
            else:
                lines += [f"L{k} in lx{k} {d['l']:.6e} IC={il:.6f}", f"RL{k} lx{k} sw{k} {dcr}",
                          f"S1_{k} sw{k} 0 g1_{k} 0 SWM", f"S2_{k} sw{k} out g2_{k} 0 SWM"]
    elif top == "series_cap_buck":   # Q1 in->a, Ct a->sw1, Q2 a->sw2, Q3 sw1->0, Q4 sw2->0
        lines = lines[:3] + lines[5:]
        lines += [f"VG1 g1 0 PULSE(0 1 0 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
                  f"VG3 g3 0 PULSE(1 0 0 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
                  f"VG2 g2 0 PULSE(0 1 {T / 2:.6e} 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
                  f"VG4 g4 0 PULSE(1 0 {T / 2:.6e} 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
                  "S1 in a g1 0 SWM", f"CT a sw1 {series_cap(d):.6e} IC={d['vin'] / 2:.6f}",
                  "S2 a sw2 g2 0 SWM", "S3 sw1 0 g3 0 SWM", "S4 sw2 0 g4 0 SWM",
                  f"L1 sw1 lx1 {d['l']:.6e} IC={il:.6f}", f"RL1 lx1 out {dcr}",
                  f"L2 sw2 lx2 {d['l']:.6e} IC={il:.6f}", f"RL2 lx2 out {dcr}"]
    elif top == "zeta":              # S1 in->sw, L1 sw->0, Cc sw->n2, L2 n2->out, S2 n2->0
        cc = _coupling_cap(top, d)
        lines += ["S1 in sw g1 0 SWM", f"L1 sw l1x {d['l']:.6e} IC={d['iin']:.6f}", f"RL1 l1x 0 {dcr}",
                  f"CC sw n2 {cc:.6e} IC={-d['vout']:.6f}", f"L2 n2 l2x {d['l2']:.6e} IC={d['iout']:.6f}",
                  f"RL2 l2x out {dcr}", "S2 n2 0 g2 0 SWM"]
    elif top == "buck":
        lines += ["S1 in sw g1 0 SWM", "S2 sw 0 g2 0 SWM",
                  f"L1 sw lx {d['l']:.6e} IC={il:.6f}", f"RL lx out {dcr}"]
    elif top == "boost":
        lines += [f"L1 in lx {d['l']:.6e} IC={il:.6f}", f"RL lx sw {dcr}",
                  "S1 sw 0 g1 0 SWM", "S2 sw out g2 0 SWM"]
    elif top == "buck_boost":   # inverting: switch to the inductor, inductor to ground, rectifier to -Vout
        lines += ["S1 in sw g1 0 SWM", f"L1 sw lx {d['l']:.6e} IC={il:.6f}", f"RL lx 0 {dcr}",
                  "S2 sw out g2 0 SWM"]
    elif top == "sepic":
        cc = _coupling_cap(top, d)
        lines += [f"L1 in l1x {d['l']:.6e} IC={d['iin']:.6f}", f"RL1 l1x sw {dcr}", "S1 sw 0 g1 0 SWM",
                  f"CC sw n2 {cc:.6e} IC={d['vin']:.6f}", f"L2 n2 l2x {d['l2']:.6e} IC={-d['iout']:.6f}",
                  f"RL2 l2x 0 {dcr}", "S2 n2 out g2 0 SWM"]
    elif top == "cuk":
        cc = _coupling_cap(top, d)
        lines += [f"L1 in l1x {d['l']:.6e} IC={d['iin']:.6f}", f"RL1 l1x sw {dcr}", "S1 sw 0 g1 0 SWM",
                  f"CC sw n2 {cc:.6e} IC={d['vin'] + d['vout']:.6f}", "S2 n2 0 g2 0 SWM",
                  f"L2 n2 l2x {d['l2']:.6e} IC={-d['iout']:.6f}", f"RL2 l2x out {dcr}"]
    elif top == "four_switch":
        mode = d["notes"][-1].split(" in ")[1].split()[0]
        if mode == "boost":     # buck leg held on, boost leg switching
            lines += ["VON on 0 DC 1", "S1 in a on 0 SWM", f"L1 a lx {d['l']:.6e} IC={il:.6f}", f"RL lx b {dcr}",
                      "S3 b 0 g1 0 SWM", "S4 b out g2 0 SWM"]
        else:                   # buck mode: boost leg top switch held on
            lines += ["VON on 0 DC 1", "S1 in a g1 0 SWM", "S2 a 0 g2 0 SWM", f"L1 a lx {d['l']:.6e} IC={il:.6f}",
                      f"RL lx b {dcr}", "S4 b out on 0 SWM"]
    else:
        raise ValueError(top)
    t0, t1 = (periods - meas_periods) * T, periods * T
    lines += [f".tran {T / 200:.6e} {t1:.6e} 0 {T / 100:.6e} uic",
              f".meas tran vout AVG v(out) FROM={t0:.6e} TO={t1:.6e}",
              f".meas tran pin AVG par('-v(in)*i(VIN)') FROM={t0:.6e} TO={t1:.6e}",
              ".end"]
    return "\n".join(lines) + "\n"


def expected_vout(cid: str) -> float:
    d = design(cid)
    return -d["vout"] if SPECS[cid]["topology"] in INVERTING else d["vout"]


def summary(cid: str) -> Optional[dict]:
    if cid not in SPECS:
        return None
    d = design(cid)
    return {k: d[k] for k in ("topology", "device", "d", "fs", "l", "l2", "c_out", "il", "delta_i", "eta", "ccm")
            if k in d}
