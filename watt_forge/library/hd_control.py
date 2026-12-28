"""Control of the bidirectional hybrid Dickson flagship, integer only.

This is the CANONICAL model of the firmware: library/hybrid-dickson-48v-12v-bidir/firmware/core/hd.c is
a line-for-line port and tests/test_hybrid_dickson.py compares the two bit for bit. It runs once per
150 kHz cycle on raw analog-to-digital converter (ADC) counts and returns pulse widths and dead times.

    outer loop   PI on the 12 V side (stepping down) or the 48 V side (stepping up) -> current reference
    slew limit   the reference may cross zero, so a change of direction is just a ramp
    inner loop   PI on the signed inductor current, on top of the feed-forward duty 3 Vl / Vh.
                 The bridge's response from duty to current is the same in both directions.
    dead time    each edge gets the time its own current needs to swing the switch node (zero-voltage
                 switching), or a short fixed one when the current pushes the wrong way
    balance      `balance_step`, LEFT FOR ALEK: how much time to move from the second A pulse to the
                 first, to hold V(C2) at 2/3 of Vh

Why the trim moves time between the two A pulses. The obvious trim (longer A pulses, shorter B) changes
the charge into C2 in two ways: directly, in proportion to the current, and through the inductor ripple
it reshapes, which does not depend on the current. The two cancel at 14 to 20 A of step-down current, so that
loop would change sign inside the normal range (tests/test_hybrid_dickson.py shows it). Moving time from one A
pulse to the other leaves only the ripple term: the second A pulse sees more current, the B pulse does
not, and the effect is the same at every current and in both directions.

REFERENCE ONLY: compile-checked and simulated, never run on hardware.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import hybrid_dickson as hd

Q15 = 1 << 15
OFF, PRECHARGE, RUN, FAULT = 0, 1, 2, 3
STOP, STEP_DOWN, STEP_UP = 0, 1, 2                           # requests
F_NONE, F_CURRENT, F_FLYCAP, F_VL_HIGH, F_VH_HIGH, F_VH_LOW = range(6)      # the C port adds HD_F_TODO

# ADC full scales: 12 bit; the current amplifier sits at mid-scale for zero current
VH_FS_MV, VL_FS_MV, V2_FS_MV, IL_FS_MA = 66000, 16500, 49500, 66000


def tdiv(a: int, b: int) -> int:
    """Division truncating toward zero, as in C (b > 0)."""
    return a // b if a >= 0 else -((-a) // b)


def clamp(x: int, lo: int, hi: int) -> int:
    return lo if x < lo else hi if x > hi else x


@dataclass
class Cfg:
    vl_set_mv: int = 12000          # step-down target
    vh_set_mv: int = 48000          # step-up target
    i_max_ma: int = 32000           # reference limit in the wanted direction
    i_back_ma: int = 8000           # and against it: pulls down an overshoot, absorbs sampling offset
    slew_ma: int = 2000             # reference change per cycle: 30 A in 0.1 ms
    # inner loop, gains x 2^16: crossover about 8 kHz with 0.47 uH at Vh/3 = 16 V
    kp_i: int = 3180
    ki_i: int = 133
    # outer loops, gains x 2^8 (kp) and 2^16 (ki): about 1.5 kHz on 1000 uF, 0.8 kHz on 200 uF
    kp_vl: int = 2413
    ki_vl: int = 3880
    kp_vh: int = 1030
    ki_vh: int = 900
    d_min_q15: int = 9830           # 0.30
    d_max_q15: int = 31130          # 0.95: the floating supplies and bootstraps need the freewheel time
    # dead time in timer ticks of 0.735 ns
    dt_charge: int = 228571         # 4 Qoss(16 V) = 168 nC, in mA x ticks
    dt_min: int = 7
    dt_max: int = 82
    dt_hard: int = 14
    ripple_k: int = 2421            # Ts / (2 L) x 2^10, in mA per mV
    # balance hook
    bal_div: int = 16               # cycles averaged per balance step
    trim_max_q15: int = 655         # +-0.02 of a slot: about 1 V on C2 per balance step
    # protection (latched)
    i_trip_ma: int = 45000
    v2_win_mv: int = 4000
    vl_ov_mv: int = 14000
    vh_ov_mv: int = 62000
    vh_uv_mv: int = 38000
    pre_cycles: int = 1500          # 10 ms with every voltage in its window before switching starts


@dataclass
class BalanceState:
    integ: int = 0                  # free for balance_step to use
    trim_q15: int = 0               # last returned trim


def balance_step(st: BalanceState, v2_mv: int, vh_mv: int, cfg: Cfg) -> int:
    """Flying-capacitor balance: return the trim (Q15 fraction of a slot) for the next 16 cycles.

    Inputs are averages over the last cfg.bal_div cycles: v2_mv across C2, whose target is two thirds
    of vh_mv. (C1 needs no loop of its own: state A forces V1 + V2 = Vh.)

    The caller adds the trim to the first A pulse and takes it off the second, so the output does not
    move. A positive trim RAISES V(C2), by the same amount at any current and in either direction:
        dV2 = t * Vl * Ts^2 / (2 L C)  per cycle, with Ts one slot
            = 3.15 V * t per cycle here, so a trim of 0.005 (164 in Q15) gives 0.25 V per call.

    Things to decide:
      * proportional only, or with an integrator (st.integ)? Unequal gate delays act like a constant
        push on V(C2); proportional control alone settles where the trim cancels it, off target.
      * with an integrator: how do you stop it winding up while the trim sits at its limit?
      * the gain. V(C2) is itself an integrator, so a proportional step that removes the whole error
        in one call is the edge of ringing; a quarter to a third of that is a calm start.
      * a deadband: one ADC count is 12 mV of V2, and chasing it moves the pulses every call.
      * the limit: +-cfg.trim_max_q15 (the caller clamps too, but your integrator needs to know).
    Integers only, division truncating toward zero (tdiv), so the C port can match exactly.
    """
    # TODO(Alek): write the flying-capacitor balance step (about 5-10 lines).
    raise NotImplementedError("balance_step: Alek's flying-capacitor balance step goes here")


@dataclass
class Ctrl:
    mode: int = OFF
    fault: int = F_NONE
    direction: int = STOP           # what the outer loop is regulating now
    count: int = 0
    i_ref: int = 0
    integ_v: int = 0                # mA x 2^8
    integ_i: int = 0                # Q15 x 2^8
    d_q15: int = 0
    w1_q15: int = 0                 # first A pulse, fraction of a slot
    w2_q15: int = 0                 # second A pulse
    dt_rise: int = 82               # dead time before the pulse and after it, timer ticks
    dt_fall: int = 82
    acc_v2: int = 0
    acc_vh: int = 0
    acc_n: int = 0
    bal: BalanceState = field(default_factory=BalanceState)


def measure(vh: int, vl: int, v2: int, il: int):
    """ADC codes (0..4095) to mV and signed mA."""
    return (vh * VH_FS_MV // 4095, vl * VL_FS_MV // 4095, v2 * V2_FS_MV // 4095,
            tdiv((il - 2048) * IL_FS_MA, 2048))


def _trip(vh, vl, v2, i, direction, cfg) -> int:
    if i > cfg.i_trip_ma or i < -cfg.i_trip_ma:
        return F_CURRENT
    e2 = v2 - 2 * vh // 3
    if e2 > cfg.v2_win_mv or e2 < -cfg.v2_win_mv:
        return F_FLYCAP
    if vl > cfg.vl_ov_mv:
        return F_VL_HIGH
    if vh > cfg.vh_ov_mv:
        return F_VH_HIGH
    if direction == STEP_DOWN and vh < cfg.vh_uv_mv:
        return F_VH_LOW
    return F_NONE


def _dead(help_ma: int, cfg: Cfg) -> int:
    """Dead time for an edge whose current pushes the node the right way with help_ma."""
    if help_ma <= 0:
        return cfg.dt_hard
    return clamp(cfg.dt_charge // help_ma, cfg.dt_min, cfg.dt_max)


def tick(c: Ctrl, vh_adc: int, vl_adc: int, v2_adc: int, il_adc: int, request: int, cfg: Cfg,
         balance=balance_step) -> int:
    """One 150 kHz control cycle. Returns the mode; switching is allowed only in RUN."""
    vh, vl, v2, i = measure(vh_adc, vl_adc, v2_adc, il_adc)
    if c.mode == FAULT:
        return FAULT                                         # latched until a reset
    if request == STOP:
        c.mode, c.count = OFF, 0
        return OFF
    if c.mode != RUN:
        # All gates are off: three equal resistors from Vh to ground put the capacitors at 1/3 and 2/3 of
        # Vh. (Turning the freewheel switches on instead would short the 12 V side through the inductor.)
        c.mode = PRECHARGE
        ok = _trip(vh, vl, v2, i, request, cfg) == F_NONE and vh >= cfg.vh_uv_mv and vh > 3 * vl
        c.count = c.count + 1 if ok else 0
        if c.count < cfg.pre_cycles:
            return PRECHARGE
        c.mode, c.direction = RUN, request
        c.i_ref = c.integ_v = c.integ_i = 0
        c.acc_v2 = c.acc_vh = c.acc_n = 0
        c.bal = BalanceState()
        c.bal.trim_q15 = clamp(balance(c.bal, v2, vh, cfg), -cfg.trim_max_q15, cfg.trim_max_q15)

    f = _trip(vh, vl, v2, i, c.direction, cfg)
    if f != F_NONE:
        c.mode, c.fault = FAULT, f
        return FAULT

    # ---- outer loop: voltage error to signed current reference
    if request != c.direction:
        c.direction = request
        c.integ_v = c.i_ref * 256                             # start from the present current
    if c.direction == STEP_DOWN:
        e, kp, ki, lo, hi = cfg.vl_set_mv - vl, cfg.kp_vl, cfg.ki_vl, -cfg.i_back_ma, cfg.i_max_ma
    else:
        e, kp, ki, lo, hi = vh - cfg.vh_set_mv, cfg.kp_vh, cfg.ki_vh, -cfg.i_max_ma, cfg.i_back_ma
    e = clamp(e, -4000, 4000)
    c.integ_v = clamp(c.integ_v + tdiv(ki * e, 256), lo * 256, hi * 256)
    ref = clamp(tdiv(kp * e + c.integ_v, 256), lo, hi)
    c.i_ref = clamp(ref, c.i_ref - cfg.slew_ma, c.i_ref + cfg.slew_ma)

    # ---- inner loop: current error to duty
    e = clamp(c.i_ref - i, -20000, 20000)
    ff = 3 * vl * Q15 // vh
    c.integ_i = clamp(c.integ_i + tdiv(cfg.ki_i * e, 256), -838912, 838912)   # +-0.1
    c.d_q15 = clamp(ff + tdiv(tdiv(cfg.kp_i * e, 256) + c.integ_i, 256), cfg.d_min_q15, cfg.d_max_q15)

    # ---- flying-capacitor balance, every bal_div cycles on averaged measurements
    c.acc_v2 += v2
    c.acc_vh += vh
    c.acc_n += 1
    if c.acc_n == cfg.bal_div:
        c.bal.trim_q15 = clamp(balance(c.bal, c.acc_v2 // c.acc_n, c.acc_vh // c.acc_n, cfg),
                               -cfg.trim_max_q15, cfg.trim_max_q15)
        c.acc_v2 = c.acc_vh = c.acc_n = 0
    c.w1_q15 = clamp(c.d_q15 + c.bal.trim_q15, cfg.d_min_q15, cfg.d_max_q15)
    c.w2_q15 = clamp(c.d_q15 - c.bal.trim_q15, cfg.d_min_q15, cfg.d_max_q15)   # the B pulse stays d_q15

    # ---- dead time per edge from the predicted edge currents
    half = vl * (Q15 - c.d_q15) // Q15 * cfg.ripple_k // 1024
    c.dt_rise = _dead(half - i, cfg)                         # rising edge: helped by current INTO node X
    c.dt_fall = _dead(i + half, cfg)                         # falling edge: helped by current out of it
    return RUN


# ---------------------------------------------------------------- closed-loop bench
def adc(x: float, fs: float) -> int:
    return clamp(int(round(x / fs * 4095)), 0, 4095)


def bench(profile, cfg: Cfg = None, balance=balance_step, cycles=6000, c2_scale=1.0, skew=0.0, v2=None,
          vh=48.0, vl=12.0, sub=60) -> dict:
    """Controller and switching power stage together, one control step per 150 kHz cycle.

    profile(k) returns (request, load in amperes on the regulated side) for cycle k after the
    pre-charge. skew: how much longer than commanded both A pulses are (fraction of a slot), the effect of
    unequal gate delays. The side that is not regulated is a stiff source.
    """
    cfg = cfg or Cfg()
    b = hd.Bridge(vh=vh, vl=vl, c2=c2_scale * hd.SPEC["c_fly"], v2=v2)
    c = Ctrl(count=cfg.pre_cycles)                           # skip the 10 ms wait
    rows, codes = [], []
    for k in range(cycles):
        req, load = profile(k)
        b.source, b.load = ("h", load) if req != STEP_UP else ("l", load)
        a = (adc(b.vh, 66.0), adc(b.vl, 16.5), adc(b.v2_sample, 49.5),
             clamp(int(round(2048 + b.i_sample / 66.0 * 2048)), 0, 4095))
        tick(c, *a, req, cfg, balance)
        codes.append((*a, req))
        rows.append((k / hd.SPEC["f_cycle"], b.vh, b.vl, b.v2_sample, b.i_sample, c.i_ref / 1000, c.d_q15 / Q15, c.mode))
        if c.mode != RUN:
            break
        b.cycle(c.w1_q15 / Q15 + skew, c.d_q15 / Q15, sub, c.w2_q15 / Q15 + skew)
    return {"rows": rows, "codes": codes, "ctrl": c}


def no_trim(st, v2_mv, vh_mv, cfg) -> int:
    """Stand-in used to test everything except the balance step: never trims."""
    return 0


def c_header(cfg: Cfg = None) -> str:
    """firmware/core/hd_config.h: the same constants for the C port."""
    cfg = cfg or Cfg()
    rows = [f"#define HD_{k.upper():<14} {v}" for k, v in cfg.__dict__.items()]
    rows += [f"#define HD_{k:<14} {globals()[k]}" for k in ("VH_FS_MV", "VL_FS_MV", "V2_FS_MV", "IL_FS_MA")]
    return ("/* Generated by scripts/make_library.py from watt_forge/library/hd_control.py: edit there.\n"
            " * Units: mV, mA, Q15 fractions of a slot, timer ticks of 0.735 ns. REFERENCE ONLY. */\n"
            "#ifndef HD_CONFIG_H\n#define HD_CONFIG_H\n" + "\n".join(rows) + "\n#endif\n")
