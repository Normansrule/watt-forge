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

from dataclasses import dataclass, field
from typing import List, Sequence

from .. import pv
from ..control.rng import XorShift32

Q15 = 1 << 15                       # duty 1.0 == 32768

# ---------------------------------------------------------------- measurement scaling (ADC)
ADC_BITS = 12
ADC_MAX = (1 << ADC_BITS) - 1
V_FULL_SCALE = 33.0                 # V at ADC_MAX (panel-voltage divider)
I_FULL_SCALE = 10.0                 # A at ADC_MAX (current-sense amplifier)


def panel() -> pv.Panel:
    """Generic 36-cell, 2-substring, ~100 W-class panel: Vmpp ~17.9 V, Impp ~5.6 A at STC."""
    return pv.Panel(isc_stc=6.0, voc_stc=22.0, n_cells=36, n_sub=2, rs_total=0.15, rsh_total=300.0)


def to_adc(x: float, full_scale: float) -> int:
    n = int(round(x / full_scale * ADC_MAX))
    return 0 if n < 0 else ADC_MAX if n > ADC_MAX else n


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
