"""Switched-capacitor entries (library wave 2): Dickson step-up, ladder cell balancer, and the 4:1
resonant switched-capacitor bus converter.

Every model is the charge-multiplier method of Seeman and Sanders (IEEE TPEL 23(2), 2008,
DOI 10.1109/TPEL.2007.915182), already in watt_forge/switched_cap.py: per switching period, the
charge through each capacitor (a_c) and each switch (a_r) as a fraction of the output charge gives
the slow-switching limit R_SSL = sum a_c^2 / (C f) and the fast-switching limit
R_FSL = 2 sum R a_r^2 (50 % phases). For the resonant converter the switch currents are half-sine
pulses instead of flat ones; at the same charge their mean square is pi^2/8 times larger, so its
output resistance is (pi^2 / 8) (R_FSL + R_L) and the capacitors add no slow-switching term.

Each model has a switching netlist for ngspice, and tests/test_library.py checks the model's output
voltage drop against it. Component values marked ILLUSTRATIVE are not from any datasheet; every
efficiency is an ESTIMATE that counts conduction and charge-redistribution loss only (no gate,
output-capacitance or controller loss). REFERENCE ONLY.
"""
from __future__ import annotations

import math

from .. import devices, switched_cap

PI2_8 = math.pi ** 2 / 8


# ---------------------------------------------------------------- Dickson 1:N step-up (dickson-bias-15v)
DICKSON = dict(vin=3.3, vout=15.0, pout=0.2, n=6, c_fly=1e-6, r_stage=0.5, r_drv=0.5, c_out=10e-6)
# r_stage, r_drv: ILLUSTRATIVE small-signal MOSFET on-resistances; c_fly: 1 uF X7R at up to 13.2 V


def dickson_multipliers(n: int) -> dict:
    """1:n Dickson step-up with two shared clock drivers: n-1 flying capacitors each charge and
    discharge one output charge per period; n series switches carry one output charge each; each
    clock driver (high and low switch) carries the charge of the capacitors it drives."""
    caps = n - 1
    per_drv = [math.ceil(caps / 2), caps // 2]          # phase B drives C1, C3, ...; phase A C2, C4, ...
    return {"ratio": float(n), "a_c": [1.0] * caps, "a_r_stage": [1.0] * n,
            "a_r_drv": [float(k) for k in per_drv for _ in (0, 1)]}


def dickson_r_out(f: float, s: dict = DICKSON) -> float:
    m = dickson_multipliers(s["n"])
    rssl = switched_cap.r_ssl(m["a_c"], [s["c_fly"]] * len(m["a_c"]), f)
    rfsl = switched_cap.r_fsl(m["a_r_stage"] + m["a_r_drv"],
                              [s["r_stage"]] * len(m["a_r_stage"]) + [s["r_drv"]] * len(m["a_r_drv"]))
    return math.hypot(rssl, rfsl)


def dickson_regulating_f(s: dict = DICKSON, vin: float = None, iout: float = None) -> float:
    """Switching frequency at which the output resistance drops the ideal n * vin to the target:
    the converter regulates by frequency (an RP2040 PIO clock). None if out of reach."""
    vin = s["vin"] if vin is None else vin
    iout = s["pout"] / s["vout"] if iout is None else iout
    r_need = (s["n"] * vin - s["vout"]) / iout
    lo, hi = 1e3, 10e6
    if dickson_r_out(hi, s) > r_need:
        return None
    for _ in range(100):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if dickson_r_out(mid, s) > r_need else (lo, mid)
    return hi


def dickson_point(s: dict = DICKSON) -> dict:
    f = dickson_regulating_f(s)
    iout = s["pout"] / s["vout"]
    return {"f": f, "r_out": dickson_r_out(f, s), "iout": iout, "iin": s["n"] * iout,
            "eta_intrinsic": s["vout"] / (s["n"] * s["vin"]),
            "f_range": (dickson_regulating_f(s, vin=3.6), dickson_regulating_f(s, vin=3.0))}


def dickson_netlist(s: dict = DICKSON, periods: int = 300, meas: int = 50) -> str:
    p = dickson_point(s)
    f, T = p["f"], 1 / p["f"]
    n, vin = s["n"], s["vin"]
    out = [f"* dickson-bias-15v: 1:{n} Dickson step-up at {f:.6g} Hz, current-sink load (REFERENCE ONLY)",
           f".model SWS SW(VT=0.5 VH=0 RON={s['r_stage']:g} ROFF=1e8)",
           f".model SWD SW(VT=0.5 VH=0 RON={s['r_drv']:g} ROFF=1e8)",
           f"VIN vin 0 DC {vin:g}",
           f"VGA ga 0 PULSE(0 1 0 1e-9 1e-9 {T / 2 - 2e-9:.6e} {T:.6e})",
           f"VGB gb 0 PULSE(1 0 0 1e-9 1e-9 {T / 2 - 2e-9:.6e} {T:.6e})",
           # clock drivers: pa is high in phase A, pb in phase B
           "SAH vin pa ga 0 SWD", "SAL pa 0 gb 0 SWD", "SBH vin pb gb 0 SWD", "SBL pb 0 ga 0 SWD"]
    prev = "vin"
    for k in range(1, n):
        bottom, gate = ("pb", "ga") if k % 2 else ("pa", "gb")
        out += [f"S{k} {prev} n{k} {gate} 0 SWS", f"C{k} n{k} {bottom} {s['c_fly']:g} IC={k * vin:.4f}"]
        prev = f"n{k}"
    last_gate = "ga" if n % 2 else "gb"
    out += [f"S{n} {prev} out {last_gate} 0 SWS", f"COUT out 0 {s['c_out']:g} IC={s['vout']:.4f}",
            f"ILOAD out 0 DC {p['iout']:.6e}",
            f".tran {T / 400:.6e} {periods * T:.6e} 0 {T / 200:.6e} uic",
            f".meas tran vout AVG v(out) FROM={(periods - meas) * T:.6e} TO={periods * T:.6e}", ".end"]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- ladder balancer (ladder-cell-balancer)
LADDER = dict(cells=4, c_fly=47e-6, r_sw=0.02, f=100e3, cell_ah=3.0, ocv_slope=0.7 / 3.0)
# r_sw ILLUSTRATIVE; ocv_slope: about 0.7 V over 3 Ah in the middle of a Li-ion cell's range (TYPICAL)


def ladder_r_eq(s: dict = LADDER) -> float:
    """Each flying capacitor swaps between two neighbouring cells: one output charge through the
    capacitor and through each of its four switches per period."""
    return switched_cap.r_out([1.0], [s["c_fly"]], s["f"], [1.0] * 4, [s["r_sw"]] * 4)


def ladder_balance(v0, s: dict = LADDER, hours: float = 24.0, dt: float = 10.0) -> dict:
    """Cell voltages over time with the balancer running (cells as linear capacitances)."""
    v = list(v0)
    r = ladder_r_eq(s)
    c_cell = s["cell_ah"] * 3600 / s["ocv_slope"]
    t, trace = 0.0, [(0.0, max(v) - min(v))]
    while t < hours * 3600:
        i = [(v[k] - v[k + 1]) / r for k in range(len(v) - 1)]        # cell k -> cell k+1
        for k in range(len(v)):
            v[k] += dt / c_cell * ((i[k - 1] if k else 0.0) - (i[k] if k < len(i) else 0.0))
        t += dt
        trace.append((t, max(v) - min(v)))
    return {"v": v, "trace": trace, "r_eq": r, "i_max0": max(abs(a - b) for a, b in zip(v0, v0[1:])) / r}


def ladder_netlist(v_cells, s: dict = LADDER, periods: int = 200, meas: int = 50) -> str:
    T = 1 / s["f"]
    out = [f"* ladder-cell-balancer: {len(v_cells)}S stack, flying capacitors between neighbours (REFERENCE ONLY)",
           f".model SWM SW(VT=0.5 VH=0 RON={s['r_sw']:g} ROFF=1e8)",
           f"VGA ga 0 PULSE(0 1 0 1e-9 1e-9 {T / 2 - 2e-9:.6e} {T:.6e})",
           f"VGB gb 0 PULSE(1 0 0 1e-9 1e-9 {T / 2 - 2e-9:.6e} {T:.6e})"]
    for k, v in enumerate(v_cells, 1):
        out.append(f"VC{k} c{k} c{k - 1} DC {v:g}")
    out.append("RGND c0 0 1e-3")
    for k in range(1, len(v_cells)):
        # phase A: across cell k (c{k-1}..c{k}); phase B: across cell k+1 (c{k}..c{k+1})
        out += [f"CF{k} t{k} b{k} {s['c_fly']:g} IC={(v_cells[k - 1] + v_cells[k]) / 2:.4f}",
                f"SA{k}T t{k} m{k} ga 0 SWM", f"VM{k} m{k} c{k} DC 0", f"SA{k}B b{k} c{k - 1} ga 0 SWM",
                f"SB{k}T t{k} c{k + 1} gb 0 SWM", f"SB{k}B b{k} c{k} gb 0 SWM"]
    out += [f".tran {T / 400:.6e} {periods * T:.6e} 0 {T / 200:.6e} uic"]
    out += [f".meas tran i{k} AVG i(VM{k}) FROM={(periods - meas) * T:.6e} TO={periods * T:.6e}"
            for k in range(1, len(v_cells))]
    return "\n".join(out + [".end"]) + "\n"


# ---------------------------------------------------------------- 4:1 resonant SC (resc-54v-13v5-dcx)
RESC = dict(vin=54.0, pout=500.0, f=500e3, c_fly=10e-6, device="EPC2302", r_l=0.2e-3, c_mid=200e-6,
            c_out=100e-6)
# c_fly: effective (derated) ceramic capacitance per flying capacitor; r_l: inductor resistance,
# ILLUSTRATIVE; c_mid: the 27 V capacitor between the stages, ILLUSTRATIVE. It must be much larger
# than c_fly: it sits in series with the second stage's resonant loop, and at 20 uF (2 x c_fly) the
# shifted resonance cost 0.7 V of output in ngspice; at 200 uF the netlist agrees with this model.
#
# Topology: two cascaded 2:1 resonant series-parallel stages (54 V -> 27 V -> 13.5 V), each with one
# flying capacitor and one inductor in series with its output. Why not the 4:1 resonant Dickson with
# a single output inductor: in each phase two capacitor paths meet at the inductor, and steady state
# makes them carry equal charge (a quarter of the output charge each), so both phases would need
# equal path capacitance: C1 = C2 C3 / (C2 + C3) and C3 = C1 C2 / (C1 + C2), which give
# C2 / (2 + C2) = 1 with C1 = 1: no solution. The mismatch is hard charge sharing, and an ngspice
# run of that circuit (equal capacitors, at resonance) lost 70 % more voltage than its
# conduction-only model. A 2:1 series-parallel stage has one capacitor, so it charges softly.
SP_A_R = [0.5, 0.5, 0.5, 0.5]       # per 2:1 stage: S1 vin-t and S2 b-x (phase A), S3 t-x and S4 b-gnd (B)


def resc_l(s: dict = RESC) -> float:
    """Each stage's inductor resonates with its flying capacitor (the only capacitance in series
    with the output in either phase)."""
    return 1 / ((2 * math.pi * s["f"]) ** 2 * s["c_fly"])


def resc_point(s: dict = RESC) -> dict:
    r_sw = devices.get(s["device"]).rds(80.0)
    r_stage = PI2_8 * (switched_cap.r_fsl(SP_A_R, [r_sw] * 4) + s["r_l"])
    hard = math.hypot(switched_cap.r_ssl([0.5], [s["c_fly"]], s["f"]), switched_cap.r_fsl(SP_A_R, [r_sw] * 4)) + s["r_l"]
    r_out = r_stage + r_stage / 4                   # second stage + first stage seen through 2:1
    iout = s["pout"] / (s["vin"] / 4)
    vout = s["vin"] / 4 - iout * r_out
    return {"r_sw": r_sw, "r_out": r_out, "r_out_hard_switched": hard * 1.25, "iout": iout, "vout": vout,
            "l": resc_l(s), "eta_intrinsic": vout / (s["vin"] / 4)}


def resc_netlist(s: dict = RESC, periods: int = 400, meas: int = 50) -> str:
    p = resc_point(s)
    T, v = 1 / s["f"], s["vin"] / 4
    rl = p["vout"] / p["iout"]
    out = [f"* resc-54v-13v5-dcx: two cascaded 2:1 resonant series-parallel stages at {s['f']:g} Hz (REFERENCE ONLY)",
           f".model SWM SW(VT=0.5 VH=0 RON={p['r_sw']:.6e} ROFF=1e8)",
           f"VIN vin 0 DC {s['vin']:g}",
           f"VGA ga 0 PULSE(0 1 0 1e-10 1e-10 {T / 2 - 2e-10:.6e} {T:.6e})",
           f"VGB gb 0 PULSE(1 0 0 1e-10 1e-10 {T / 2 - 2e-10:.6e} {T:.6e})"]
    for k, (src, dst, vc) in enumerate((("vin", "mid", 2 * v), ("mid", "out", v)), 1):
        out += [f"S{k}1 {src} t{k} ga 0 SWM", f"S{k}2 b{k} x{k} ga 0 SWM",
                f"S{k}3 t{k} x{k} gb 0 SWM", f"S{k}4 b{k} 0 gb 0 SWM",
                f"C{k} t{k} b{k} {s['c_fly']:g} IC={vc:.4f}",
                f"L{k} x{k} lx{k} {p['l']:.6e} IC=0", f"RL{k} lx{k} {dst} {s['r_l']:g}"]
    out += [f"CMID mid 0 {s['c_mid']:g} IC={2 * v:.4f}",
            f"COUT out 0 {s['c_out']:g} IC={p['vout']:.4f}", f"RLOAD out 0 {rl:.6e}",
            f".tran {T / 400:.6e} {periods * T:.6e} 0 {T / 400:.6e} uic",
            f".meas tran vout AVG v(out) FROM={(periods - meas) * T:.6e} TO={periods * T:.6e}",
            f".meas tran pin AVG par('-v(vin)*i(VIN)') FROM={(periods - meas) * T:.6e} TO={periods * T:.6e}",
            ".end"]
    return "\n".join(out) + "\n"
