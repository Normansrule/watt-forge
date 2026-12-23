"""Library entry solar-12v-mppt: solar panel to 12 V battery, synchronous buck, perturb and observe.

This is the CANONICAL model of the entry's firmware control loop. It works the way the
microcontroller does: integer analog-to-digital converter (ADC) counts in, an integer duty cycle
in Q15 out, no floating point inside the controller. Because the controller is integer-only, the
C port (library/solar-12v-mppt/firmware/core/po.c) can match it bit for bit with no rounding
argument at all; tests/test_library.py checks the Python side, the C parity test follows the port.

Plant: a GENERIC 36-cell, ~100 W-class panel (not a specific product) feeding an ideal
synchronous buck in continuous conduction, so the panel sits at V_panel = V_bat / D. That is
quasi-static (one tick = one settled control period), which is all a perturb-and-observe tracker
sees. REFERENCE ONLY: a design and simulation aid, not a build-and-energize guide.
"""
from __future__ import annotations

import math

from dataclasses import dataclass, field
from typing import List, Sequence

from .. import pv
from ..control.rng import XorShift32
from . import charge

Q15 = 1 << 15                       # duty 1.0 == 32768

# ---------------------------------------------------------------- measurement scaling (ADC)
ADC_BITS = 12
ADC_MAX = (1 << ADC_BITS) - 1
V_FULL_SCALE = 33.0                 # V at ADC_MAX (panel-voltage divider)
I_FULL_SCALE = 10.0                 # A at ADC_MAX (current-sense amplifier)
VB_FULL_SCALE = 20.0                # V at ADC_MAX (battery-voltage divider)
IB_FULL_SCALE = 10.0                # A at ADC_MAX (battery current-sense amplifier)
V_FS_MV, I_FS_MA = 33000, 10000     # the same full scales as integers for the firmware
VB_FS_MV, IB_FS_MA = 20000, 10000


def panel() -> pv.Panel:
    """Generic 36-cell, 2-substring, ~100 W-class panel: Vmpp ~17.9 V, Impp ~5.6 A at STC."""
    return pv.Panel(isc_stc=6.0, voc_stc=22.0, n_cells=36, n_sub=2, rs_total=0.15, rsh_total=300.0)


def to_adc(x: float, full_scale: float) -> int:
    n = int(round(x / full_scale * ADC_MAX))
    return 0 if n < 0 else ADC_MAX if n > ADC_MAX else n


# ---------------------------------------------------------------- battery temperature (NTC)
NTC_R25, NTC_B, NTC_PULLUP = 10e3, 3950.0, 10e3     # generic 10 kOhm B3950 thermistor to ground


def ntc_celsius(code: float) -> float:
    """B-equation temperature for an ADC code (float reference for the table)."""
    code = min(max(code, 1.0), ADC_MAX - 1.0)
    r = NTC_PULLUP * code / (ADC_MAX - code)
    return 1.0 / (1.0 / 298.15 + math.log(r / NTC_R25) / NTC_B) - 273.15


def _ntc_table():
    t = []
    for k in range(33):
        dc = int(round(10.0 * ntc_celsius(min(128 * k, ADC_MAX - 1))))
        t.append(-400 if dc < -400 else 1250 if dc > 1250 else dc)
    return tuple(t)


NTC_TABLE = _ntc_table()   # deci-degrees C at codes 0, 128, ..., 4096; copied into s12_ntc.c


def ntc_dc(adc: int) -> int:
    """ADC code to deci-degrees C by linear interpolation in NTC_TABLE (integer, C-identical)."""
    k, f = adc >> 7, adc & 127
    a, b = NTC_TABLE[k], NTC_TABLE[k + 1]
    return a + charge._tdiv((b - a) * f, 128)


# ---------------------------------------------------------------- controller (integer only)
@dataclass
class PoConfig:
    step_q15: int = 98              # duty perturbation per tick (~0.3 %, ~0.1 V at the panel)
    deadband: int = 2000            # |dP| below this (in v_adc*i_adc units) counts as "no change"
    duty_min_q15: int = 19661       # 0.60: keeps V_panel below ~21.7 V at V_bat = 13 V
    duty_max_q15: int = 31130       # 0.95: bootstrap gate driver needs some off time


@dataclass
class PoState:
    duty_q15: int = 23831           # start at 0.727 (V_panel ~17.9 V at V_bat = 13 V)
    p_prev: int = -1                # previous power in ADC units; -1 = no sample yet
    direction: int = 1              # +1 raises duty (LOWERS panel voltage in a buck), -1 lowers it


def po_step(st: PoState, v_adc: int, i_adc: int, cfg: PoConfig) -> None:
    """One perturb-and-observe step. Update st.duty_q15, st.p_prev and st.direction in place.

    Inputs are the panel voltage and current as raw ADC counts (0..ADC_MAX), already averaged
    over the control period. Integer arithmetic only (no floats, no division needed), so the C
    port is a line-for-line copy.

    Things to decide:
      * what to do on the very first call, when st.p_prev is still -1;
      * when |p - p_prev| <= cfg.deadband (noise, or sitting on the flat top of the P-V curve):
        keep the direction, reverse it, or hold the duty still;
      * the clamp to [cfg.duty_min_q15, cfg.duty_max_q15], and whether hitting a limit should
        also flip the direction.
    Remember: in a buck fed from the panel, MORE duty means LOWER panel voltage. Hill climbing on
    power versus duty does not care about that sign, but your comments and the C port will.
    """
    # TODO(Alek): write the perturb-and-observe step (about 8-10 lines).
    raise NotImplementedError("po_step: Alek's perturb-and-observe step goes here")


# ---------------------------------------------------------------- control tick (integer only)
OFF, SLEEP, RUN = 0, 1, 2           # converter outputs: off (fault/inhibit), asleep (no sun), running


@dataclass
class CtrlConfig:
    po: PoConfig = field(default_factory=PoConfig)
    profile: charge.Profile = charge.DEFAULT
    wake_mv: int = 1500             # run only while V_panel > V_bat + wake_mv ...
    sleep_mv: int = 500             # ... and go to sleep below V_bat + sleep_mv (synchronous buck
                                    #     would otherwise pull current back out of the battery)


@dataclass
class Ctrl:
    po: PoState = field(default_factory=PoState)
    ch: charge.ChargeState = field(default_factory=charge.ChargeState)
    mode: int = SLEEP
    limiting: int = 0               # 1 while the charge stage, not the tracker, sets the duty


def adc_to(n: int, fs: int) -> int:
    """ADC counts to mV or mA, truncated (C: n * fs / ADC_MAX with 32-bit unsigned maths)."""
    return n * fs // ADC_MAX


def tick(c: Ctrl, v_adc: int, i_adc: int, vb_adc: int, ib_adc: int, t_dc: int, cfg: CtrlConfig) -> int:
    """One control tick: charge stage first, then either back off (battery at its voltage limit)
    or hand the tick to perturb and observe. Returns c.mode (OFF, SLEEP or RUN).

    Constant-voltage limiting LOWERS the duty, which raises the panel voltage toward open circuit.
    That cuts power only on the right-hand side of the maximum power point, which is where perturb
    and observe starts and stays; the limiter never pushes the operating point left of it.
    """
    vpv, vb, ib = adc_to(v_adc, V_FS_MV), adc_to(vb_adc, VB_FS_MV), adc_to(ib_adc, IB_FS_MA)
    tgt = charge.charge_step(c.ch, cfg.profile, vb, ib, t_dc)
    if tgt == 0:
        c.mode, c.limiting = OFF, 0
        c.po = PoState()
        return c.mode
    if c.mode != RUN:
        if vpv > vb + cfg.wake_mv:
            c.mode, c.po = RUN, PoState(duty_q15=cfg.po.duty_min_q15)   # start near open circuit
        else:
            c.mode = SLEEP
            return c.mode
    elif vpv < vb + cfg.sleep_mv:
        c.mode, c.limiting = SLEEP, 0
        return c.mode
    if vb > tgt:
        d = c.po.duty_q15 - cfg.po.step_q15
        c.po.duty_q15 = d if d > cfg.po.duty_min_q15 else cfg.po.duty_min_q15
        c.po.p_prev = -1            # the tracker restarts from a fresh sample when it gets control back
        c.limiting = 1
    else:
        c.limiting = 0
        po_step(c.po, v_adc, i_adc, cfg.po)
    return c.mode


# ---------------------------------------------------------------- plant + bench
@dataclass
class Bench:
    v_bat: float = 13.0                     # V, battery held stiff for the tracker tests
    t_c: float = 25.0
    noise_lsb: float = 0.0                  # ADC noise, 1 sigma in LSB (Irwin-Hall, bounded)
    seed: int = 2463534242
    pnl: pv.Panel = field(default_factory=panel)

    def __post_init__(self):
        self.rng = XorShift32(self.seed)

    def measure(self, duty_q15: int, irradiance: Sequence[float]):
        """Panel operating point for this duty, as (v_adc, i_adc, true power in W)."""
        d = duty_q15 / Q15
        v = self.v_bat / d
        i = pv.panel_current(v, irradiance, self.t_c, self.pnl)
        vn = v / V_FULL_SCALE * ADC_MAX + self.noise_lsb * self.rng.normal()
        inn = i / I_FULL_SCALE * ADC_MAX + self.noise_lsb * self.rng.normal()
        clamp = lambda n: 0 if n < 0 else ADC_MAX if n > ADC_MAX else n  # noqa: E731
        return clamp(int(round(vn))), clamp(int(round(inn))), v * i


def run(irradiance_per_tick: List[Sequence[float]], bench: Bench | None = None,
        cfg: PoConfig | None = None, st: PoState | None = None) -> List[dict]:
    """Close the loop for len(irradiance_per_tick) ticks; returns one record per tick."""
    bench = bench or Bench()
    cfg = cfg or PoConfig()
    st = st or PoState()
    out = []
    for g in irradiance_per_tick:
        v_adc, i_adc, p_true = bench.measure(st.duty_q15, g)
        po_step(st, v_adc, i_adc, cfg)
        out.append({"duty_q15": st.duty_q15, "p": p_true, "v_adc": v_adc, "i_adc": i_adc})
    return out


@dataclass
class Battery:
    """Crude 12 V battery for closed-loop tests: open-circuit voltage rising with state of charge
    and a steep end-of-charge rise, plus series resistance. NOT a validated battery model; it only
    has to make the charge stages happen. capacity_ah is tiny in tests to compress hours into ticks."""
    capacity_ah: float = 50.0
    soc: float = 0.5
    r_ohm: float = 0.03
    tick_s: float = 0.01

    def ocv(self) -> float:
        knee = (self.soc - 0.85) / 0.15 if self.soc > 0.85 else 0.0
        return 11.9 + 0.9 * self.soc + 1.6 * knee * knee

    def charge(self, i_a: float):
        self.soc = min(1.0, self.soc + i_a * self.tick_s / 3600.0 / self.capacity_ah)


def run_charger(irradiance_per_tick: List[Sequence[float]], batt: Battery, t_dc: int = 250,
                cfg: CtrlConfig | None = None, c: Ctrl | None = None, t_c: float = 25.0) -> List[dict]:
    """Close the full loop (panel, ideal buck, battery, control tick); one record per tick.
    Battery voltage uses the previous tick's current (quasi-static, deterministic)."""
    cfg = cfg or CtrlConfig()
    c = c or Ctrl()
    pnl = panel()
    i_bat = 0.0
    out = []
    for g in irradiance_per_tick:
        vb = batt.ocv() + i_bat * batt.r_ohm
        if c.mode == RUN:
            v = vb / (c.po.duty_q15 / Q15)
            i = pv.panel_current(v, g, t_c, pnl)
            i_bat = v * i / vb
        else:
            v, i = pv.panel_voltage(0.0, g, t_c, pnl), 0.0
            i_bat = 0.0
        batt.charge(i_bat)
        tick(c, to_adc(v, V_FULL_SCALE), to_adc(i, I_FULL_SCALE), to_adc(vb, VB_FULL_SCALE),
             to_adc(i_bat, IB_FULL_SCALE), t_dc, cfg)
        out.append({"mode": c.mode, "state": c.ch.state, "duty_q15": c.po.duty_q15, "p": v * i,
                    "vbat": vb, "ibat": i_bat, "soc": batt.soc, "limiting": c.limiting})
    return out


# ---------------------------------------------------------------- ngspice cross-check
POWER_STAGE = dict(fs=100e3, l=15e-6, r_l=8e-3, c_in=60e-6, c_out=47e-6, r_on=6e-3, r_bat=0.03)


def spice_netlist(duty: float, v_bat: float = 13.0, g: float = 1000.0, t_c: float = 25.0,
                  periods: int = 300, meas_periods: int = 50) -> str:
    """Synchronous buck from the single-diode panel into a stiff battery at a FIXED duty.
    The panel is one lumped single-diode model (both substrings at the same irradiance), so it
    matches pv.panel_current only without shading. Passes the netlist guard."""
    p = panel()
    iph, i0, a, rs, rsh, _ = pv._sub_params(p, g, t_c)
    n_diode = a / (pv.K_B * (t_c + 273.15) / pv.Q_E)     # ideality x cells per substring
    k = p.n_sub
    ps = POWER_STAGE
    T = 1.0 / ps["fs"]
    ton = duty * T
    lines = [
        f"* solar-12v-mppt power stage, duty={duty:.6f} G={g:g} W/m2 Vbat={v_bat:g} V (REFERENCE ONLY)",
        f".options temp={t_c:g} tnom={t_c:g}",
        f".model SWM SW(VT=0.5 VH=0 RON={ps['r_on']:.6e} ROFF=1e8)",
        f".model DPV D(IS={i0:.6e} N={n_diode * k:.6f})",
        f"IPH 0 pvj DC {iph:.6e}",
        "DPV pvj 0 DPV",
        f"RSH pvj 0 {rsh * k:.6e}",
        f"RS pvj pvs {rs * k:.6e}",
        "VIPV pvs pv DC 0",
        f"CIN pv 0 {ps['c_in']:.3e} IC={v_bat / duty:.6f}",
        "S1 pv sw g1 0 SWM",
        "S2 sw 0 g2 0 SWM",
        f"VG1 g1 0 PULSE(0 1 0 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
        f"VG2 g2 0 PULSE(1 0 0 1e-10 1e-10 {ton - 2e-10:.6e} {T:.6e})",
        f"L1 sw lx {ps['l']:.3e}",
        f"RL lx out {ps['r_l']:.3e}",
        f"COUT out 0 {ps['c_out']:.3e} IC={v_bat:.6f}",
        f"RB out bt {ps['r_bat']:.3e}",
        f"VBAT bt 0 DC {v_bat:.6f}",
        f".tran {T / 200:.6e} {periods * T:.6e} 0 {T / 100:.6e} uic",
        f".meas tran ppv AVG par('v(pv)*i(VIPV)') FROM={(periods - meas_periods) * T:.6e} TO={periods * T:.6e}",
        f".meas tran vpv AVG v(pv) FROM={(periods - meas_periods) * T:.6e} TO={periods * T:.6e}",
        f".meas tran pbat AVG par('v(bt)*i(VBAT)') FROM={(periods - meas_periods) * T:.6e} TO={periods * T:.6e}",
        ".end",
    ]
    return "\n".join(lines) + "\n"
