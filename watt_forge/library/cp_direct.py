"""Direct-charging control for phone-charge-pump-2to1.

A 2:1 charge pump has no duty cycle to regulate: it runs at a fixed 50 % and its output is half its
input, less R_out times the current. So the battery current is set upstream, by asking the USB PD
programmable power supply (PPS) for a slightly higher or lower bus voltage, in its 20 mV steps. This
module is that loop, integer only (millivolts, milliamps, ticks), run at 10 Hz:

  - start: request just above twice the battery voltage, so the current starts near zero;
  - constant current: integrate the current error into the request (the remainder below one
    20 mV step is kept), at most `max_step` steps a tick;
  - constant voltage on the battery terminal: above v_cv the current target backs off each tick;
  - hand-off: once the target falls below i_handoff the charge pump stops and the phone's main
    switching charger finishes the charge (the usual split in direct-charging phones);
  - latch-off on battery over-voltage, over-current, or a request outside the PPS range.

What is NOT here: the USB PD protocol stack (source capabilities, PPS request messages, the 10 s
keep-alive), temperature limits, and the charge pump's own start-up (flying-capacitor pre-balance).
The plant below uses ILLUSTRATIVE battery and cable numbers, not a product's. REFERENCE ONLY.
Port: library/phone-charge-pump-2to1/firmware/core/cp_direct.c (bit-for-bit parity test).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import wave1

START, CC, CV, DONE, FAULT = 0, 1, 2, 3, 4
NAMES = ("start", "cc", "cv", "done", "fault")
PPS_STEP_MV = 20


def _tdiv(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


@dataclass(frozen=True)
class Cfg:
    i_set_ma: int = 5000          # constant-current target, battery side
    v_cv_mv: int = 4200           # battery terminal limit (TYPICAL Li-ion; use the cell maker's value)
    i_handoff_ma: int = 1000      # stop direct charging below this target
    cv_backoff_ma: int = 50       # target cut per tick per 10 mV above v_cv
    k_i: int = 5                  # PPS steps per tick per 1024 mA of current error
    max_step: int = 4             # PPS steps per tick, either way
    start_margin_mv: int = 100    # first request: 2 * v_bat + this
    v_req_min_mv: int = 5000      # PPS range used (a 3.3-11 V PPS profile)
    v_req_max_mv: int = 11000
    ovp_mv: int = 4350
    ocp_ma: int = 6500


@dataclass
class State:
    mode: int = START
    req_mv: int = 0
    i_tgt_ma: int = 0
    acc: int = 0                  # integrator remainder, (PPS steps * 1024)


def step(c: Cfg, st: State, v_bat_mv: int, i_bat_ma: int) -> int:
    """One 10 Hz tick with the averaged battery voltage and current; returns the PPS request in mV
    (0 = charge pump off: done or fault)."""
    if st.mode in (DONE, FAULT):
        return 0
    if v_bat_mv > c.ovp_mv or i_bat_ma > c.ocp_ma:
        st.mode = FAULT
        return 0
    if st.mode == START:
        st.req_mv = _tdiv(2 * v_bat_mv + c.start_margin_mv + PPS_STEP_MV - 1, PPS_STEP_MV) * PPS_STEP_MV
        st.i_tgt_ma = c.i_set_ma
        st.mode = CC
    else:
        if v_bat_mv > c.v_cv_mv:
            st.mode = CV
            st.i_tgt_ma -= c.cv_backoff_ma * _tdiv(v_bat_mv - c.v_cv_mv + 9, 10)
            if st.i_tgt_ma < c.i_handoff_ma:
                st.mode = DONE
                return 0
        st.acc += c.k_i * (st.i_tgt_ma - i_bat_ma)
        n = _tdiv(st.acc, 1024)
        if n > c.max_step or n < -c.max_step:     # rate limit; drop the remainder (no windup)
            n = c.max_step if n > 0 else -c.max_step
            st.acc = 0
        else:
            st.acc -= n * 1024
        st.req_mv += n * PPS_STEP_MV
    if not c.v_req_min_mv <= st.req_mv <= c.v_req_max_mv:
        st.mode = FAULT
        return 0
    return st.req_mv


# ---------------------------------------------------------------- illustrative plant
BATTERY = dict(capacity_ah=4.0, r_int=0.060, ocv_empty=3.50, ocv_full=4.20)   # ILLUSTRATIVE
R_CABLE = 0.100                     # USB-C cable and connector, both conductors (ILLUSTRATIVE)
TAU_ADAPTER = 0.02                  # PPS output settling time constant, s (ILLUSTRATIVE)
F_TICK = 10.0


def r_out() -> float:
    return wave1.charge_pump()["r_out"]


def battery_current(v_bus: float, ocv: float) -> float:
    """Ideal 2:1 with R_out, the cable on the input side (it carries half the battery current)."""
    r = r_out() + BATTERY["r_int"] + R_CABLE / 4
    return max(0.0, (v_bus / 2 - ocv) / r)


def ocv(soc: float) -> float:
    return BATTERY["ocv_empty"] + (BATTERY["ocv_full"] - BATTERY["ocv_empty"]) * soc


def simulate(c: Cfg = Cfg(), soc0: float = 0.2, t_max: float = 7200.0) -> dict:
    st = State()
    soc, v_bus, i = soc0, 0.0, 0.0
    req = 0
    trace = []
    h = 1 / F_TICK
    for n in range(int(t_max * F_TICK)):
        v_term = ocv(soc) + i * BATTERY["r_int"]
        mv, ma = int(round(v_term * 1000)), int(round(i * 1000))
        req = step(c, st, mv, ma)
        trace.append((n * h, mv, ma, req, st.mode))
        if req == 0:
            break
        a = math.exp(-h / TAU_ADAPTER)                  # adapter settles toward the new request
        v_bus = req / 1000 + (v_bus - req / 1000) * a if v_bus else req / 1000
        i = battery_current(v_bus, ocv(soc))
        soc += i * h / 3600 / BATTERY["capacity_ah"]
    return {"trace": trace, "mode": st.mode, "soc": soc}


def c_header(c: Cfg = Cfg()) -> str:
    f = ", ".join(f".{k} = {getattr(c, k)}" for k in c.__dataclass_fields__)
    return f"""/* phone-charge-pump-2to1: direct-charging constants. AUTO-GENERATED by scripts/make_library.py
 * from watt_forge/library/cp_direct.py. TYPICAL Li-ion limits: take the real ones from the cell
 * maker's datasheet. REFERENCE ONLY, unbuilt. */
#ifndef CP_CONFIG_H
#define CP_CONFIG_H
#include "cp_direct.h"

#define CP_F_TICK_HZ 10u
static const cp_cfg CP_CFG = {{ {f} }};

#endif
"""
