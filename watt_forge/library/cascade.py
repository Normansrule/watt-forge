"""Cascaded control for the converter library: an outer voltage loop sets the reference of an inner
average-current loop, which sets the duty. Used where a single voltage loop is too slow (the
high-power boost, whose right-half-plane zero and LC resonance cap a voltage-mode crossover near
100 Hz). The current loop rejects input steps directly.

Both loops are the shared integer PID (loop.step for the outer, with its soft start and over-voltage
latch; current_step for the inner, which follows a moving reference). The outer output is a current
reference in Q15 of the current full scale; >> 3 turns it into 12-bit counts. The inner loop sees
the total inductor current (the sum of the phase shunts); sharing between phases is not modelled.
Over-current latch on the measured current. Port: library/common/firmware/wf_cascade.c.
REFERENCE ONLY.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from . import catalog, loop, wave1, wave2

Q15, KI = loop.Q15, loop.KI_SHIFT
REF_SHIFT = 3                                  # Q15 -> 12-bit counts


@dataclass
class CurCfg:
    k0: int
    k1: int
    k2: int
    duty_min: int
    duty_max: int
    ocp: int                                   # over-current latch, ADC counts


@dataclass
class CascadeCfg:
    outer: loop.LoopCfg
    inner: CurCfg


@dataclass
class CurState:
    u: int = 0
    e1: int = 0
    e2: int = 0
    started: int = 0


@dataclass
class CascadeState:
    outer: loop.LoopState = field(default_factory=loop.LoopState)
    inner: CurState = field(default_factory=CurState)
    fault: int = 0


def current_step(cfg: CurCfg, st: CurState, ref: int, meas: int) -> int:
    if not st.started:
        st.started = 1
        st.u = cfg.duty_min << KI
    e = ref - meas
    st.u += cfg.k0 * e + cfg.k1 * st.e1 + cfg.k2 * st.e2
    st.e2, st.e1 = st.e1, e
    st.u = max(cfg.duty_min << KI, min(cfg.duty_max << KI, st.u))
    return st.u >> KI


def step(cfg: CascadeCfg, st: CascadeState, meas_v: int, meas_i: int) -> int:
    """One tick: output voltage and total inductor current in ADC counts, duty out in Q15."""
    if st.fault or meas_i > cfg.inner.ocp:
        st.fault = 1
        return 0
    iq = loop.step(cfg.outer, st.outer, meas_v)
    if st.outer.fault:
        st.fault = 1
        return 0
    return current_step(cfg.inner, st.inner, iq >> REF_SHIFT, meas_i)


# ---------------------------------------------------------------- scaling, tuning
def i_max(cid: str) -> float:
    """Largest average inductor current the outer loop may ask for: full load at the lowest input,
    at the designer's efficiency, plus 20 %."""
    d, e = wave1.design(cid), catalog.by_id(cid)
    vmin = min(e["vin_v"]) if isinstance(e["vin_v"], list) else e["vin_v"]
    return 1.2 * d["pout"] / d["eta"] / vmin


def current_plant(cid: str) -> loop.Plant:
    pl = loop.plant(cid)
    fs = 1.5 * i_max(cid)
    return dataclasses.replace(pl, output=lambda x: x[0], fs_y=fs, y_nom=fs / 2, unit="A")


def responses(cid: str):
    """Per corner, at loop.freqs: duty -> current counts and duty -> voltage counts."""
    pv, pi, fc = loop.plant(cid), current_plant(cid), loop.f_ctrl(cid)
    fr = loop.freqs(fc)
    out = []
    for v, rl in loop.corners(cid):
        A, B, Cv, du = loop.linearize(pv, v, rl)
        Ci = [1.0] + [0.0] * (len(B) - 1)
        out.append(([loop.plant_counts(pv, (A, B, Cv, du), fc, f) for f in fr],
                    [loop.plant_counts(pi, (A, B, Ci, du), fc, f) for f in fr]))
    return out


def _best(Ps, fc):
    """PI or PID, whichever gives the higher worst-case crossover with the margins met."""
    found = [t for t in (loop.search(Ps, fc, zeros=1), loop.search(Ps, fc, zeros=2)) if t]
    return max(found, key=lambda t: t["f_cross"]) if found else None


def tune(cid: str) -> dict:
    fc = loop.f_ctrl(cid)
    fr = loop.freqs(fc)
    R = responses(cid)
    inner = _best([Pi for _, Pi in R], fc)
    ki = loop._rounded(loop._pid(inner["K"], inner["fz"], fc, inner["zeros"]))
    outer_P = []
    for Pv, Pi in R:
        row = []
        for f, a, b in zip(fr, Pv, Pi):
            c = loop.controller(ki, fc, f)
            row.append(c * a / (1 + c * b) / (1 << REF_SHIFT))
        outer_P.append(row)
    outer = _best(outer_P, fc)
    if inner is None or outer is None:
        raise RuntimeError(f"{cid}: no stable cascade found")
    for t in (inner, outer):
        t["k"] = tuple(round(v * (1 << KI)) for v in loop._pid(t["K"], t["fz"], fc, t["zeros"]))
    return {"inner": inner, "outer": outer}


def config(cid: str, t: dict = None) -> CascadeCfg:
    t = t or tune(cid)
    pv, pi = loop.plant(cid), current_plant(cid)
    kv, ki = loop.counts_per_unit(pv), loop.counts_per_unit(pi)
    ref = round(pv.y_nom * kv)
    ticks = round(5e-3 * loop.f_ctrl(cid))
    outer = loop.LoopCfg(*t["outer"]["k"], ref=ref, ref_step=max(1, -(-ref // ticks)), duty_min=0,
                         duty_max=round(i_max(cid) * ki) << REF_SHIFT, ovp=min(loop.ADC_MAX, round(ref * 1.15)))
    inner = CurCfg(*t["inner"]["k"], duty_min=round(0.02 * Q15), duty_max=round(pv.duty_max * Q15),
                   ocp=min(loop.ADC_MAX, round(1.25 * i_max(cid) * ki)))
    return CascadeCfg(outer, inner)


# ---------------------------------------------------------------- closed-loop simulation
def simulate(cid: str, cfg: CascadeCfg = None, t_end: float = 0.04, events=None) -> dict:
    pl, pi = loop.plant(cid), current_plant(cid)
    s, d = wave1.SPECS[cid], wave1.design(cid)
    cfg = cfg or config(cid)
    fc = loop.f_ctrl(cid)
    vin, rl = s["vin"], 2 * d["vout"] ** 2 / d["pout"]
    Ts, sub = 1 / fc, 20
    h = Ts / sub
    x = [0.0] * len(pl.x0(0.5, vin, rl))
    x[1:] = [vin] * (len(x) - 1)                     # a boost output rests at the input voltage
    st = CascadeState()
    kv, ki = loop.counts_per_unit(pl), loop.counts_per_unit(pi)
    av, ai, trace, meas_log = pl.output(x) * sub, x[0] * sub, [], []
    ev = sorted(events if events is not None else loop.scenario(cid))
    ramp = None
    for n in range(int(round(t_end * fc))):
        t = n * Ts
        while ev and ev[0][0] <= t:
            _, kind, val = ev.pop(0)
            if kind == "load":
                rl = val
            elif kind == "vin":
                vin = val
            else:
                ramp = (t, vin, val)
        if ramp:
            t0, v0, v1 = ramp
            vin = v0 + (v1 - v0) * min(1.0, (t - t0) / 1e-3)
        mv = min(loop.ADC_MAX, max(0, int(av / sub * kv + 0.5)))
        mi = min(loop.ADC_MAX, max(0, int(ai / sub * ki + 0.5)))
        meas_log.append((mv, mi))
        du = step(cfg, st, mv, mi) / Q15
        av = ai = 0.0
        for _ in range(sub):
            x = loop._rk4(pl.f, x, du, vin, rl, h)
            av += pl.output(x)
            ai += x[0]
        trace.append((t, av / sub, du))
    return {"trace": trace, "cfg": cfg, "fault": st.fault, "y_nom": pl.y_nom, "unit": pl.unit, "meas": meas_log}


def c_header(cid: str, cfg: CascadeCfg, t: dict) -> str:
    pv, pi = loop.plant(cid), current_plant(cid)
    o, i = cfg.outer, cfg.inner
    return f"""/* {cid}: cascaded control constants. AUTO-GENERATED by scripts/make_library.py from
 * watt_forge/library/cascade.py. REFERENCE ONLY, unbuilt. */
#ifndef WF_CONFIG_H
#define WF_CONFIG_H
#include "wf_cascade.h"

#define WF_F_CTRL_HZ   {int(loop.f_ctrl(cid))}u
#define WF_F_SW_HZ     {int(wave1.SPECS[cid]['fs'])}u
/* Voltage ADC full scale {pv.fs_y:.4g} V, current ADC full scale {pi.fs_y:.4g} A (total of the phases),
 * {loop.ADC_MAX + 1} counts each. Output target {pv.y_nom:.4g} V; current reference limit {i_max(cid):.3g} A.
 * Inner current loop: crossover {t['inner']['f_cross']:.0f} Hz, PM {t['inner']['pm']:.0f} deg, GM {t['inner']['gm_db']:.1f} dB.
 * Outer voltage loop: crossover {t['outer']['f_cross']:.0f} Hz, PM {t['outer']['pm']:.0f} deg, GM {t['outer']['gm_db']:.1f} dB.
 * Worst case over the input range and 10-100 % load (linearised averaged model). */
static const wf_cascade_cfg WF_CASCADE_CFG = {{
    .outer = {{ .k0 = {o.k0}, .k1 = {o.k1}, .k2 = {o.k2}, .ref = {o.ref}, .ref_step = {o.ref_step},
               .duty_min = {o.duty_min}, .duty_max = {o.duty_max}, .ovp = {o.ovp} }},
    .inner = {{ .k0 = {i.k0}, .k1 = {i.k1}, .k2 = {i.k2},
               .duty_min = {i.duty_min}, .duty_max = {i.duty_max}, .ocp = {i.ocp} }},
}};

#endif
"""
