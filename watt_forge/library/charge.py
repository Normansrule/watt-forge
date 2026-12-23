"""Three-stage battery charge controller (bulk, absorption, float) for the converter library.

Integer only, like the firmware: millivolts, milliamps, deci-degrees Celsius and tick counts. Every
division goes through _tdiv (truncate toward zero) because C's `/` truncates while Python's `//`
floors; with that one rule the C port (library/solar-12v-mppt/firmware/core/s12_charge.c) is a
line-for-line copy and matches bit for bit.

The charge stage never moves the duty cycle itself. It returns the voltage the battery must not
exceed (target_mv) and whether charging is allowed at all; the converter's control tick decides how
to obey (solar_12v.tick: maximum power point tracking below the target, back off above it).

Profiles are TYPICAL values for the chemistry, not for a product. A real build must take its
voltages, temperature limits and tail current from the battery maker's datasheet.
REFERENCE ONLY: a design and simulation aid, not a build-and-energize guide.
"""
from __future__ import annotations

from dataclasses import dataclass

BULK, ABSORB, FLOAT, INHIBIT = 0, 1, 2, 3
STATE_NAMES = ("bulk", "absorb", "float", "inhibit")


def _tdiv(a: int, b: int) -> int:
    """Integer division truncating toward zero (C semantics)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


@dataclass(frozen=True)
class Profile:
    key: str
    absorb_mv: int          # absorption (constant-voltage) target at 25 C
    float_mv: int           # float target at 25 C (== absorb_mv disables a separate float)
    rebulk_mv: int          # in float, falling below this for rebulk_ticks restarts bulk
    ovp_mv: int             # battery over-voltage: stop charging
    tc_mv_per_c: int        # temperature compensation of the targets (negative for lead-acid)
    t_min_dc: int           # charge allowed only inside [t_min_dc, t_max_dc] (deci-degrees C)
    t_max_dc: int
    tail_ma: int            # absorption ends when the current stays below this ...
    tail_ticks: int         # ... for this many consecutive ticks
    absorb_max_ticks: int   # or when absorption has lasted this long
    rebulk_ticks: int
    t_hyst_dc: int = 20     # temperature hysteresis on leaving INHIBIT


# Typical 6-cell lead-acid AGM: about 2.40 V/cell absorption, 2.27 V/cell float, -3 mV/cell/C.
LEAD_ACID_AGM = Profile("lead_acid_agm", absorb_mv=14400, float_mv=13600, rebulk_mv=12700,
                        ovp_mv=15500, tc_mv_per_c=-18, t_min_dc=-200, t_max_dc=500,
                        tail_ma=1000, tail_ticks=600, absorb_max_ticks=720000, rebulk_ticks=3000)
# Typical 4-cell LiFePO4: about 3.55 V/cell absorption, 3.375 V/cell hold, no charging below 0 C.
LIFEPO4_4S = Profile("lifepo4_4s", absorb_mv=14200, float_mv=13500, rebulk_mv=13200,
                     ovp_mv=14800, tc_mv_per_c=0, t_min_dc=0, t_max_dc=450,
                     tail_ma=2500, tail_ticks=600, absorb_max_ticks=180000, rebulk_ticks=3000)
PROFILES = {p.key: p for p in (LEAD_ACID_AGM, LIFEPO4_4S)}
DEFAULT = LEAD_ACID_AGM


@dataclass
class ChargeState:
    state: int = BULK
    ticks: int = 0          # ticks spent in ABSORB
    count: int = 0          # consecutive-tick counter for tail current / re-bulk
    prev: int = BULK        # state to resume after INHIBIT


def target_mv(p: Profile, state: int, t_dc: int) -> int:
    base = p.float_mv if state == FLOAT else p.absorb_mv
    t = 0 if t_dc < 0 else 500 if t_dc > 500 else t_dc   # compensate only over 0..50 C
    return base + _tdiv(p.tc_mv_per_c * (t - 250), 10)


def charge_step(cs: ChargeState, p: Profile, vbat_mv: int, ibat_ma: int, t_dc: int) -> int:
    """Advance the charge state one control tick. Returns the battery voltage limit in mV,
    or 0 when charging must stop (cs.state == INHIBIT)."""
    if cs.state == INHIBIT:
        ok = (p.t_min_dc + p.t_hyst_dc <= t_dc <= p.t_max_dc - p.t_hyst_dc) and vbat_mv < p.absorb_mv
        if not ok:
            return 0
        cs.state, cs.count, cs.ticks = cs.prev, 0, 0
    elif t_dc < p.t_min_dc or t_dc > p.t_max_dc or vbat_mv >= p.ovp_mv:
        cs.prev, cs.state, cs.count = cs.state, INHIBIT, 0
        return 0

    tgt = target_mv(p, cs.state, t_dc)
    if cs.state == BULK:
        if vbat_mv >= tgt:
            cs.state, cs.ticks, cs.count = ABSORB, 0, 0
    elif cs.state == ABSORB:
        cs.ticks += 1
        cs.count = cs.count + 1 if ibat_ma < p.tail_ma else 0
        if cs.count >= p.tail_ticks or cs.ticks >= p.absorb_max_ticks:
            cs.state, cs.count = FLOAT, 0
    elif cs.state == FLOAT:
        cs.count = cs.count + 1 if vbat_mv < p.rebulk_mv else 0
        if cs.count >= p.rebulk_ticks:
            cs.state, cs.count = BULK, 0
    return target_mv(p, cs.state, t_dc)
