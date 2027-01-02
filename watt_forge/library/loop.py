"""Closed-loop control for the wave 1 converters: one integer controller, checked on averaged models.

The controller (canonical here; library/common/firmware/wf_loop.c is the line-for-line C port):
  - runs at F_CTRL_BY_MCU, once per control period, on the output measurement averaged over that period
    (12-bit ADC counts);
  - integral action on the error, duty cycle out in Q15, clamped, with the integrator clamped too
    (anti-windup);
  - a soft-start ramp on the reference, and an over-voltage latch that turns the duty to zero.
It is integral-only on purpose: with crossover kept well below the power stage's LC resonance and
right-half-plane zero, an integrator alone has the phase margin the loop needs, and it has one gain
to get right. The gain comes from `tune()`, which lowers the crossover until the linearised loop
has at least 45 degrees of phase margin and 6 dB of gain margin at every corner of the entry's
input range and from 10 % to 100 % load.

The plants are state-space averaged models (continuous conduction, conduction loss only). They are
good for loop gain and for slow transients; they say nothing about switching ripple, light-load
discontinuous conduction or current limits. Over-current protection must be in hardware (a
comparator into the timer's fault input), not in this loop. REFERENCE ONLY.
"""
from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List

from .. import devices
from . import catalog, wave1

F_CTRL_BY_MCU = {"stm32g474": 200e3, "rp2040": 100e3, "c2000-f280049c": 100e3}   # control rate, Hz: one tick per ADC average
ADC_MAX = 4095
Q15 = 32768
KI_SHIFT = 12                  # integrator holds duty_q15 << KI_SHIFT


def tdiv(a: int, b: int) -> int:
    """C-style integer division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


# ---------------------------------------------------------------- the controller (integer only)
@dataclass
class LoopCfg:
    k0: int                    # PID in velocity form: u += k0*e[n] + k1*e[n-1] + k2*e[n-2]
    k1: int                    # gains in (duty_q15 << KI_SHIFT) per count of error
    k2: int
    ref: int                   # target, ADC counts
    ref_step: int              # soft-start: counts added to the reference per tick
    duty_min: int              # Q15
    duty_max: int              # Q15
    ovp: int                   # over-voltage (or over-current, for the LED driver) latch, ADC counts


@dataclass
class LoopState:
    u: int = 0                 # duty_q15 << KI_SHIFT
    e1: int = 0
    e2: int = 0
    ref: int = -1              # soft-start reference; -1 until the first tick
    fault: int = 0


def step(cfg: LoopCfg, st: LoopState, meas: int) -> int:
    """One control tick: measurement in ADC counts, duty out in Q15."""
    if st.fault or meas > cfg.ovp:
        st.fault = 1
        st.u = 0
        return 0
    if st.ref < 0:                                   # first tick: ramp from where the output is now
        st.ref = meas
        st.u = cfg.duty_min << KI_SHIFT
    st.ref = min(st.ref + cfg.ref_step, cfg.ref)
    e = st.ref - meas
    st.u += cfg.k0 * e + cfg.k1 * st.e1 + cfg.k2 * st.e2
    st.e2, st.e1 = st.e1, e
    lo, hi = cfg.duty_min << KI_SHIFT, cfg.duty_max << KI_SHIFT
    st.u = max(lo, min(hi, st.u))                    # clamping the state is the anti-windup
    return st.u >> KI_SHIFT


# ---------------------------------------------------------------- averaged plants
@dataclass
class Plant:
    """x' = f(x, d, vin, r_load); y = output(x) in volts (or the LED sense signal)."""
    cid: str
    topology: str
    f: Callable
    output: Callable
    x0: Callable                       # steady state at (d, vin, r_load), a starting guess
    y_nom: float                       # regulated quantity at the nominal point
    fs_y: float                        # ADC full scale in the same unit (1.25 x nominal)
    duty_max: float
    unit: str = "V"
    params: Dict = field(default_factory=dict)


LED = dict(vf0=13.8, rd=1.0)           # LED string model for led-buck-24v: 15 V at 1.2 A (illustrative)


def bulk_cap(cid: str) -> dict:
    """Bulk output capacitor (with its ESR as the damping resistor) added for the control loop.

    The designer sizes the ceramic output capacitor for switching ripple only; that leaves an
    undamped LC resonance that caps a voltage-mode loop at a few hundred hertz, and far too little
    charge for a load step. Size: a 50 % load step with the loop crossing near F_CTRL/40 should move
    the output about 5 %: C = dI / (2 pi f_c dV). ESR: the characteristic impedance sqrt(L_eff / C),
    which damps the resonance (L_eff = L / (1 - D)^2 for the boost-derived stages)."""
    s, d = wave1.SPECS[cid], wave1.design(cid)
    if cid == "led-buck-24v":
        return {"c": 0.0, "esr": 0.0}           # current-regulated LED string: the LED's own slope damps it
    di = 0.5 * d["pout"] / d["vout"]
    c = di / (2 * math.pi * F_CTRL_BY_MCU[catalog.by_id(cid)["mcu"]] / 40 * 0.05 * d["vout"])   # nominal rate
    n = d.get("phases", 1)
    l_eff = d["l"] / n if s["topology"] in ("buck", "series_cap_buck") else d["l"] / n / (1 - d["d"]) ** 2
    return {"c": c, "esr": math.sqrt(l_eff / (c + d["c_out"]))}


def plant(cid: str) -> Plant:
    pl = _plant(cid)
    b = bulk_cap(cid)
    if not b["c"]:
        return pl
    f0, C, cb, rb = pl.f, pl.params["C"], b["c"], b["esr"]

    def f(x, du, vin, rl):                        # extra state: the bulk capacitor's own voltage
        dx = f0(x[:-1], du, vin, rl)
        ib = (x[-2] - x[-1]) / rb
        dx[-1] -= ib / C
        return dx + [ib / cb]
    x0 = pl.x0
    pl.f, pl.x0 = f, (lambda du, vin, rl: x0(du, vin, rl) + [x0(du, vin, rl)[-1]])
    out = pl.output
    pl.output = lambda x: out(x[:-1])
    pl.params.update(c_bulk=cb, esr_bulk=rb)
    return pl


def _plant(cid: str) -> Plant:
    s, d = wave1.SPECS[cid], wave1.design(cid)
    top = s["topology"]
    n = d.get("phases", 1)                          # interleaved phases act as one: L / n, r / n
    r = (devices.get(s["device"]).rds(80.0) + 4e-3) / (1 if top == "series_cap_buck" else n)
    L, C = d["l"] / (1 if top == "series_cap_buck" else n), d["c_out"]
    L2 = d.get("l2") or L
    cc = (wave1._coupling_cap(top, d) if top in ("sepic", "cuk", "zeta")
          else wave1.series_cap(d) if top == "series_cap_buck" else 0.0)
    p = dict(L=L, C=C, L2=L2, Cc=cc, r=r)

    if cid == "led-buck-24v":
        i_nom = d["pout"] / d["vout"]

        def f(x, du, vin, _r):
            i, v = x
            iled = max(0.0, (v - LED["vf0"]) / LED["rd"])
            return [(du * vin - v - i * r) / L, (i - iled) / C]
        return Plant(cid, top, f, lambda x: max(0.0, (x[1] - LED["vf0"]) / LED["rd"]),
                     lambda du, vin, _r: [i_nom, LED["vf0"] + i_nom * LED["rd"]],
                     i_nom, 1.25 * i_nom, 0.95, "A", p)
    if top == "buck":
        def f(x, du, vin, rl):
            i, v = x
            return [(du * vin - v - i * r) / L, (i - v / rl) / C]
        x0 = lambda du, vin, rl: [du * vin / rl, du * vin]
        dmax = 0.95
    elif top in ("boost", "four_switch"):            # four-switch held in boost mode at 12 V -> 20 V
        def f(x, du, vin, rl):
            i, v = x
            return [(vin - (1 - du) * v - i * r) / L, ((1 - du) * i - v / rl) / C]
        x0 = lambda du, vin, rl: [vin / (1 - du) ** 2 / rl, vin / (1 - du)]
        dmax = 0.85
    elif top == "buck_boost":                        # inverting; v is the output magnitude
        def f(x, du, vin, rl):
            i, v = x
            return [(du * vin - (1 - du) * v - i * r) / L, ((1 - du) * i - v / rl) / C]
        x0 = lambda du, vin, rl: [du * vin / (1 - du) ** 2 / rl, du * vin / (1 - du)]
        dmax = 0.85
    elif top == "sepic":
        def f(x, du, vin, rl):
            i1, i2, vc, v = x
            return [(vin - (1 - du) * (vc + v) - i1 * r) / L, (du * vc - (1 - du) * v - i2 * r) / L2,
                    ((1 - du) * i1 - du * i2) / cc, ((1 - du) * (i1 + i2) - v / rl) / C]

        def x0(du, vin, rl):
            v = du * vin / (1 - du)
            return [du / (1 - du) * v / rl, v / rl, vin, v]
        dmax = 0.85
    elif top == "cuk":                               # v is the output magnitude
        def f(x, du, vin, rl):
            i1, i2, vc, v = x
            return [(vin - (1 - du) * vc - i1 * r) / L, (du * vc - v - i2 * r) / L2,
                    ((1 - du) * i1 - du * i2) / cc, (i2 - v / rl) / C]

        def x0(du, vin, rl):
            v = du * vin / (1 - du)
            return [du / (1 - du) * v / rl, v / rl, vin + v, v]
        dmax = 0.85
    elif top == "zeta":                              # vc: coupling capacitor, output side minus switch side
        def f(x, du, vin, rl):
            i1, i2, vc, v = x
            return [(du * vin - (1 - du) * vc - i1 * r) / L, (du * (vin + vc) - v - i2 * r) / L2,
                    ((1 - du) * i1 - du * i2) / cc, (i2 - v / rl) / C]

        def x0(du, vin, rl):
            v = du * vin / (1 - du)
            return [du / (1 - du) * v / rl, v / rl, v, v]
        dmax = 0.85
    elif top == "series_cap_buck":                   # per-phase L and r; vc: series capacitor;
        # in phase 2's on-time the low-side switch of phase 1 carries both phase currents
        def f(x, du, vin, rl):
            i1, i2, vc, v = x
            return [(du * (vin - vc) - v - i1 * r) / L, (du * (vc - i1 * r) - v - i2 * r) / L,
                    du * (i1 - i2) / cc, (i1 + i2 - v / rl) / C]

        def x0(du, vin, rl):
            v = du * vin / 2
            return [v / rl / 2, v / rl / 2, vin / 2, v]
        dmax = 0.48
    else:
        raise ValueError(top)
    return Plant(cid, top, f, lambda x: x[-1], x0, d["vout"], 1.25 * d["vout"], dmax, "V", p)


def _rk4(f, x, du, vin, rl, h):
    k1 = f(x, du, vin, rl)
    k2 = f([a + h / 2 * b for a, b in zip(x, k1)], du, vin, rl)
    k3 = f([a + h / 2 * b for a, b in zip(x, k2)], du, vin, rl)
    k4 = f([a + h * b for a, b in zip(x, k3)], du, vin, rl)
    return [a + h / 6 * (b + 2 * c + 2 * e + g) for a, b, c, e, g in zip(x, k1, k2, k3, k4)]


def _settle(pl: Plant, vin: float, rl: float) -> tuple:
    """Duty and state that hold y at its nominal value (bisection on the open-loop steady state)."""
    lo, hi = 0.01, pl.duty_max
    for _ in range(60):
        du = (lo + hi) / 2
        x = _steady(pl, du, vin, rl)
        if pl.output(x) < pl.y_nom:
            lo = du
        else:
            hi = du
    return du, _steady(pl, du, vin, rl)


def _steady(pl: Plant, du: float, vin: float, rl: float) -> List[float]:
    """Solve f(x) = 0 by Newton's method from the lossless guess."""
    x = pl.x0(du, vin, rl)
    n = len(x)
    for _ in range(40):
        fx = pl.f(x, du, vin, rl)
        J = _jac(lambda z: pl.f(z, du, vin, rl), x)
        dx = _solve(J, [-v for v in fx])
        x = [a + b for a, b in zip(x, dx)]
        if max(abs(v) for v in dx) < 1e-12 * (1 + max(abs(v) for v in x)):
            break
    return x


def _jac(g, x, rel=1e-7):
    n = len(x)
    g0 = g(x)
    cols = []
    for k in range(n):
        h = rel * max(1.0, abs(x[k]))
        xp = list(x)
        xp[k] += h
        gk = g(xp)
        cols.append([(a - b) / h for a, b in zip(gk, g0)])
    return [[cols[c][r] for c in range(n)] for r in range(len(g0))]


def _solve(A, b):
    """Gaussian elimination with partial pivoting; works for complex entries too."""
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(M[i][c]))
        M[c], M[p] = M[p], M[c]
        for i in range(c + 1, n):
            m = M[i][c] / M[c][c]
            for j in range(c, n + 1):
                M[i][j] -= m * M[c][j]
    x = [0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


# ---------------------------------------------------------------- loop gain and tuning
def tick_periods(cid: str) -> int:
    """PWM periods per control tick on the STM32G474, whose HRTIM triggers one ADC sample per PWM period
    and whose hardware layer runs the loop every tick_periods samples (their average): the tick must be
    a whole number of PWM periods, at or below the MCU's nominal rate. 1 for the other MCUs (no
    hardware layer yet: they tick at the nominal rate)."""
    mcu = catalog.by_id(cid)["mcu"]
    if mcu != "stm32g474" or cid not in wave1.SPECS:
        return 1
    return math.ceil(round(wave1.SPECS[cid]["fs"] / F_CTRL_BY_MCU[mcu], 9))


def f_ctrl(cid: str) -> float:
    mcu = catalog.by_id(cid)["mcu"]
    n = tick_periods(cid)
    return wave1.SPECS[cid]["fs"] / n if mcu == "stm32g474" and cid in wave1.SPECS else F_CTRL_BY_MCU[mcu]


def counts_per_unit(pl: Plant) -> float:
    return (ADC_MAX + 1) / pl.fs_y


def linearize(pl: Plant, vin: float, rl: float) -> tuple:
    du, x = _settle(pl, vin, rl)
    A = _jac(lambda z: pl.f(z, du, vin, rl), x)
    B = [(a - b) / 1e-7 for a, b in zip(pl.f(x, du + 1e-7, vin, rl), pl.f(x, du, vin, rl))]
    Cv = _jac(lambda z: [pl.output(z)], x)[0]
    return A, B, Cv, du


def plant_counts(pl: Plant, lin: tuple, fc: float, freq: float) -> complex:
    """Plant as the controller sees it, counts per Q15 duty lsb at `freq`: one tick of computation
    delay, the duty held for a tick, the averaged model, the measurement averaged over a tick."""
    A, B, Cv, _ = lin
    Ts = 1 / fc
    s = 2j * math.pi * freq
    n = len(B)
    M = [[(s if i == j else 0) - A[i][j] for j in range(n)] for i in range(n)]
    G = sum(c * v for c, v in zip(Cv, _solve(M, B)))
    hold = (1 - cmath.exp(-s * Ts)) / (s * Ts)
    return cmath.exp(-s * Ts) * hold * hold * G / Q15 * counts_per_unit(pl)


def controller(k: tuple, fc: float, freq: float) -> complex:
    """PID in velocity form, duty_q15 per count: (k0 + k1 z^-1 + k2 z^-2) / (1 - z^-1)."""
    zi = cmath.exp(-2j * math.pi * freq / fc)
    return (k[0] + k[1] * zi + k[2] * zi * zi) / (1 - zi)


def margins(Ls: List[complex]) -> dict:
    """Smallest phase margin over every unity-gain crossing and smallest gain margin over every
    -180 degree crossing, for an open-loop-stable plant with an integrating controller."""
    ph, prev = [], None
    for v in Ls:
        p = math.degrees(cmath.phase(v))
        if prev is not None:
            p += 360 * round((prev - p) / 360)
        ph.append(p)
        prev = p
    pm, gm, fcs = math.inf, math.inf, []
    for k in range(1, len(Ls)):
        a0, a1 = abs(Ls[k - 1]), abs(Ls[k])
        if (a0 - 1) * (a1 - 1) <= 0 and a0 != a1:
            pm = min(pm, (ph[k] % 360) - 180)   # 180 + phase, wrapped into (-180, 180]
            fcs.append(k)
        for m in range(-3, 2):
            line = -180 + 360 * m
            if (ph[k - 1] - line) * (ph[k] - line) <= 0 and ph[k - 1] != ph[k]:
                gm = min(gm, -20 * math.log10(max(a1, 1e-12)))
    return {"pm": pm, "gm_db": gm, "fc_idx": fcs[0] if fcs else None}


FREQS_N = 400


def freqs(fc: float) -> List[float]:
    lo, hi = 1.0, math.log10(fc / 2 * 0.999)
    return [10 ** (lo + k * (hi - lo) / FREQS_N) for k in range(FREQS_N + 1)]


def corners(cid: str) -> List[tuple]:
    e = catalog.by_id(cid)
    s, d = wave1.SPECS[cid], wave1.design(cid)
    vins = e["vin_v"] if isinstance(e["vin_v"], list) else [e["vin_v"]]
    if s["topology"] == "four_switch":           # boost-mode loop: only inputs below the output
        vins = [v for v in vins if v < d["vout"] * 0.9] or [s["vin"]]
    rl = d["vout"] ** 2 / d["pout"]
    return [(v, rl * k) for v in sorted(set(vins + [s["vin"]])) for k in (1.0, 10.0)]


def _pid(K: float, fz: float, fc: float, zeros: int = 2) -> tuple:
    """zeros=2: PID with a double real zero at fz; zeros=1: PI with its zero at fz."""
    a = math.exp(-2 * math.pi * fz / fc)
    return (K, -2 * a * K, a * a * K) if zeros == 2 else (K, -a * K, 0.0)


def _rounded(k: tuple) -> tuple:
    return tuple(round(v * (1 << KI_SHIFT)) / (1 << KI_SHIFT) for v in k)


def check(cid: str, k: tuple) -> List[dict]:
    pl, fc = plant(cid), f_ctrl(cid)
    fr = freqs(fc)
    out = []
    for v, rl in corners(cid):
        lin = linearize(pl, v, rl)
        Ls = [controller(k, fc, f) * plant_counts(pl, lin, fc, f) for f in fr]
        m = margins(Ls)
        out.append({"vin": v, "r_load": rl, "pm": m["pm"], "gm_db": m["gm_db"],
                    "f_cross": fr[m["fc_idx"]] if m["fc_idx"] is not None else None})
    return out


def search(Ps: List[List[complex]], fc: float, pm_min: float = 45.0, gm_min: float = 6.0, zeros: int = 2):
    """The PID search behind tune(), on plant responses Ps (one list per corner, at freqs(fc));
    zeros=1 searches a PI instead."""
    fr = freqs(fc)

    def worst(k):
        pm, gm, fx = math.inf, math.inf, math.inf
        for P in Ps:
            m = margins([controller(k, fc, f) * p for f, p in zip(fr, P)])
            f_x = fr[m["fc_idx"]] if m["fc_idx"] is not None else 0.0     # no crossing: gain below 1
            pm, gm, fx = min(pm, m["pm"]), min(gm, m["gm_db"]), min(fx, f_x)
        return pm, gm, fx

    best = None
    for j in range(16):
        fz = 100 * (fc / 4 / 100) ** (j / 15)
        lo, hi = -12.0, 4.0                                       # log10 of K
        ok = None
        for _ in range(28):
            mid = (lo + hi) / 2
            w = worst(_rounded(_pid(10 ** mid, fz, fc, zeros)))   # judged with the gains the firmware gets
            if w and w[0] >= pm_min and w[1] >= gm_min:
                lo, ok = mid, (10 ** mid, w)
            else:
                hi = mid
        if ok and (best is None or ok[1][2] > best["f_cross"]):
            best = {"K": ok[0], "fz": fz, "pm": ok[1][0], "gm_db": ok[1][1], "f_cross": ok[1][2], "zeros": zeros}
    return best


def tune(cid: str, pm_min: float = 45.0, gm_min: float = 6.0) -> dict:
    """Search a PID with a double real zero at fz: for each fz on a grid, the largest gain that keeps
    PM >= 45 deg and GM >= 6 dB at every corner (input range x 10 %..100 % load); keep the pair with
    the highest worst-case crossover."""
    pl, fc = plant(cid), f_ctrl(cid)
    fr = freqs(fc)
    lins = [linearize(pl, v, rl) for v, rl in corners(cid)]
    Ps = [[plant_counts(pl, lin, fc, f) for f in fr] for lin in lins]
    best = search(Ps, fc, pm_min, gm_min)
    if best is None:
        raise RuntimeError(f"{cid}: no stable PID found")
    kr = _pid(best["K"], best["fz"], fc)
    best["k"] = tuple(round(v * (1 << KI_SHIFT)) for v in kr)
    best["corners"] = check(cid, _rounded(kr))
    return best


def config(cid: str, t: dict = None) -> LoopCfg:
    pl = plant(cid)
    t = t or tune(cid)
    k = counts_per_unit(pl)
    ref = round(pl.y_nom * k)
    soft_start_ticks = round(5e-3 * f_ctrl(cid))                  # 5 ms ramp from zero
    k0, k1, k2 = t["k"]
    return LoopCfg(k0=k0, k1=k1, k2=k2, ref=ref, ref_step=max(1, -(-ref // soft_start_ticks)),
                   duty_min=round(0.02 * Q15), duty_max=round(pl.duty_max * Q15),
                   ovp=min(ADC_MAX, round(ref * 1.15)))


# ---------------------------------------------------------------- closed-loop simulation
def scenario(cid: str) -> List[tuple]:
    """Start at half load, step to full load at 20 ms, then ramp the input to the top of its range
    over 1 ms at 30 ms (a real source behind input capacitors does not jump in zero time)."""
    d = wave1.design(cid)
    rl = d["vout"] ** 2 / d["pout"]
    return [(0.020, "load", rl), (0.030, "vin_ramp", max(v for v, _ in corners(cid)))]


def simulate(cid: str, cfg: LoopCfg = None, t_end: float = 0.04, events=None) -> dict:
    pl = plant(cid)
    s, d = wave1.SPECS[cid], wave1.design(cid)
    cfg = cfg or config(cid)
    fc = f_ctrl(cid)
    vin, rl = s["vin"], 2 * d["vout"] ** 2 / d["pout"]
    Ts = 1 / fc
    sub = 20
    h = Ts / sub
    x = [0.0] * len(pl.x0(0.5, vin, rl))
    if pl.topology in ("boost", "four_switch"):        # a boost output rests at the input voltage
        x[1:] = [vin] * (len(x) - 1)
    if pl.topology in ("sepic", "cuk"):
        x[2] = vin                                      # the coupling capacitor charges to the input
    st = LoopState()
    k = counts_per_unit(pl)
    acc, trace = pl.output(x) * sub, []
    ev = sorted(events if events is not None else scenario(cid))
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
        meas = min(ADC_MAX, max(0, int(acc / sub * k + 0.5)))
        du = step(cfg, st, meas) / Q15
        acc = 0.0
        for _ in range(sub):
            x = _rk4(pl.f, x, du, vin, rl, h)
            acc += pl.output(x)
        trace.append((t, acc / sub, du))
    return {"trace": trace, "cfg": cfg, "fault": st.fault, "y_nom": pl.y_nom, "unit": pl.unit}


def metrics(res: dict) -> dict:
    tr, y = res["trace"], res["y_nom"]

    def window(a, b):
        return [v for t, v, _ in tr if a <= t < b]
    final = window(0.038, 0.040)
    return {"startup_overshoot_pct": 100 * (max(window(0, 0.020)) - y) / y,
            "final_err_pct": 100 * (sum(final) / len(final) - y) / y,
            "load_step_dip_pct": 100 * (min(window(0.020, 0.030)) - y) / y,
            "line_ramp_peak_pct": 100 * (max(window(0.030, 0.040)) - y) / y,
            "fault": res["fault"]}


def c_header(cid: str, cfg: LoopCfg, t: dict) -> str:
    pl = plant(cid)
    return f"""/* {cid}: control loop constants. AUTO-GENERATED by scripts/make_library.py from
 * watt_forge/library/loop.py. REFERENCE ONLY, unbuilt. */
#ifndef WF_CONFIG_H
#define WF_CONFIG_H
#include "wf_loop.h"

#define WF_F_CTRL_HZ   {round(f_ctrl(cid))}u
#define WF_TICK_PERIODS {tick_periods(cid)}u   /* PWM periods per control tick */
#define WF_F_SW_HZ     {int(wave1.SPECS[cid]['fs'])}u
/* ADC full scale {pl.fs_y:.4g} {pl.unit} = {ADC_MAX + 1} counts; target {pl.y_nom:.4g} {pl.unit}.
 * PID (double zero at {t['fz']:.0f} Hz) from tune(): worst-case crossover {t['f_cross']:.0f} Hz,
 * phase margin {t['pm']:.0f} deg, gain margin {t['gm_db']:.1f} dB over the input range and 10-100 % load
 * (linearised averaged model). */
static const wf_loop_cfg WF_LOOP_CFG = {{
    .k0 = {cfg.k0}, .k1 = {cfg.k1}, .k2 = {cfg.k2},
    .ref = {cfg.ref}, .ref_step = {cfg.ref_step},
    .duty_min = {cfg.duty_min}, .duty_max = {cfg.duty_max}, .ovp = {cfg.ovp},
}};
#endif
"""
