"""Flagship: bidirectional 3:1 hybrid Dickson converter, 48 V <-> 12 V, 300 W, one inductor.

Seven GaN switches, two flying capacitors (C1 at Vh/3, C2 at 2 Vh/3), one inductor from node X to
the 12 V side. Node X only ever sees 0 or Vh/3 (16 V instead of 48 V).

    S3: Vh - C2t     S2: C2t - C1t     S1: C1t - X          (the ladder)
    S4: X - C2b      S5: C2b - gnd     S6: X - C1b    S7: C1b - gnd

Three states:
    A  S1 S3 S4 S7 on   Vh - C2 - X and gnd - C1 - X in parallel, each carrying half the current
    B  S2 S5 S6 on      gnd - C2 - (C1 reversed) - X in series, all of the current
    F  S4 S5 S6 S7 on   X shorted to ground through two parallel paths (freewheel)

So one control signal gA drives S1 and S3 with S5 and S6 as its complement, and gB drives S2 with
S4 and S7 as its complement. One cycle is three equal slots: A F, A F, B F. A runs twice because it
moves half the current through each capacitor; B once, with all of it. That is the charge balance.

Why 3:1. In A the two paths are C2 alone and C1 alone: with C1 = C2 their voltages move together, so
nothing is dumped when they are next connected in parallel (soft charging). At 4:1 no choice of
capacitors does this (see sc_models.py). The regulated output is D * Vh / 3, so 12 V needs
D = 0.6 to 0.9 over 40 to 60 V.

The same bridge runs both ways: positive inductor current steps down, negative steps up, and the
transfer function from duty to inductor current is the same in both directions.

Every loss is an ESTIMATE. REFERENCE ONLY: unbuilt, nothing here has been measured.
"""
from __future__ import annotations

import math

from .. import devices, losses, magnetics, switched_cap

SPEC = dict(vh=48.0, vh_min=40.0, vh_max=60.0, vl=12.0, pout=300.0, device="EPC2302", tj=80.0,
            f_cycle=150e3, l=0.47e-6, c_fly=20e-6, esr=0.5e-3, c_l=1000e-6, c_h=200e-6,
            core_volume=1.0e-6, turns=3)
# c_fly: effective capacitance of each flying capacitor AT ITS BIAS (16 V and 32 V), so C2 needs more
# parts than C1; esr and the ports' capacitance: ILLUSTRATIVE. l, turns and f_cycle: optimise("H", 1 cm^3)
# lands on a flat optimum, within 0.1 W of 0.68 uH; 0.47 uH keeps enough ripple for soft edges at light load.

# One gapped-ferrite inductor shape for the magnetic and the hybrid converter alike, scaled by core volume
# (ILLUSTRATIVE, RM10-like proportions): area ~ volume^(2/3), resistance per turn^2 ~ volume^(-1/3).
CORE = dict(ae=1.0e-4, ve=4.0e-6, r_turn2=0.05e-3, rac=6.0, b_max=0.30, material="ferrite_generic")
CAP_VOLUME = 0.4e-6     # m^3 of flying capacitors (about twenty 1210 ceramics), counted for C, R and H
T_HARD = 10e-9          # dead time before a hard edge
T_SOFT = (5e-9, 60e-9)  # adaptive dead-time range before a soft edge
LOADS = (0.10, 0.25, 0.50, 0.75, 1.0)
GROUPS = ("Switch conduction", "Switching", "Gate drive", "Dead time", "Inductor", "Capacitors")


# ---------------------------------------------------------------- shared inductor model
def core_at(volume: float) -> dict:
    k = volume / CORE["ve"]
    return dict(CORE, ae=CORE["ae"] * k ** (2 / 3), ve=volume, r_turn2=CORE["r_turn2"] * k ** (-1 / 3))


def peak_flux(l, i_pk, turns, core) -> float:
    return l * i_pk / (turns * core["ae"])


def inductor_loss(s, i_avg, ripple, volt_seconds, f, duty) -> float:
    core = core_at(s["core_volume"])
    r = core["r_turn2"] * s["turns"] ** 2
    mat = magnetics.MATERIALS[core["material"]]
    pv = magnetics.igse_triangular(magnetics.steinmetz_k(mat), mat["alpha"], mat["beta"], f,
                                   volt_seconds / (s["turns"] * core["ae"]), duty)
    return r * (i_avg ** 2 + core["rac"] * ripple ** 2 / 12) + pv * core["ve"]


def _soft(i_help: float, q: float) -> tuple:
    """(fraction of the node swing left when the next switch turns on, dead time) for charge q moved
    by current i_help; negative current pushes the wrong way."""
    if i_help <= 0:
        return 1.0, T_HARD
    t = min(max(q / i_help, T_SOFT[0]), T_SOFT[1])
    return losses.zvs_residual_fraction(i_help, t, q / 2), t


# ---------------------------------------------------------------- H: the hybrid Dickson
def _h_losses(s, i, vh):
    """Losses at signed low-side current i (positive = step down)."""
    dev = devices.get(s["device"])
    r, esr, v = dev.rds(s["tj"]), s["esr"], vh / 3
    fc, ts = s["f_cycle"], 1 / s["f_cycle"] / 3
    d = s["vl"] / v
    for _ in range(20):                                      # duty including the resistive drop
        req = d * ((2 / 3) * (r + esr / 2) + (1 / 3) * (3 * r + 2 * esr)) + (1 - d) * r
        d = (s["vl"] + i * req) / v
    ripple = v * d * (1 - d) * ts / s["l"]
    i2 = i * i + ripple ** 2 / 12
    out = {"Switch conduction": i2 * (d * (2 / 3 * r + 1 / 3 * 3 * r) + (1 - d) * r),
           "Capacitors": i2 * d * (2 / 3 * esr / 2 + 1 / 3 * 2 * esr) + esr * ripple ** 2 / 12}   # + 12 V side
    q, e = dev.qoss(v), dev.eoss(v)
    dq2, de2 = dev.qoss(2 * v) - q, dev.eoss(2 * v) - e      # S2 also swings between v and 2 v around state A
    i_rise, i_fall = i - ripple / 2, i + ripple / 2          # inductor current when X rises / falls
    # rising edge is soft only if the inductor pushes X up (current into X); falling only if it pulls down
    x_up_a, t_up_a = _soft(-i_rise, 4 * q)
    x_up_b, t_up_b = _soft(-i_rise, 3 * q)
    x_dn_a, t_dn_a = _soft(i_fall, 4 * q)
    x_dn_b, t_dn_b = _soft(i_fall, 3 * q)
    coss = (2 * (x_up_a * (2 * q * v + 2 * v * dq2 - de2) + x_dn_a * (2 * q * v + de2 - v * dq2))
            + x_up_b * (2 * q * v - e) + x_dn_b * (q * v + e)) * fc
    ton, toff = dev.t_overlap(True), dev.t_overlap(False)
    ov = 0.5 * v * 3 * fc * (abs(i_rise) * (ton if x_up_a > 0.5 else toff)
                             + abs(i_fall) * (ton if x_dn_a > 0.5 else toff))
    out["Switching"] = coss + ov
    # one switch in each current path conducts in reverse during a dead time; a soft edge first uses
    # its dead time for the voltage swing
    def rev(x, t, cur):
        return dev.vsd * abs(cur) * (t if x > 0.5 else 3e-9)
    out["Dead time"] = fc * (2 * (rev(x_up_a, t_up_a, i_rise) + rev(x_dn_a, t_dn_a, i_fall))
                             + rev(x_up_b, t_up_b, i_rise) + rev(x_dn_b, t_dn_b, i_fall))
    # 11 gate charges a cycle at 5 V, except that S2 (once) and S3 (twice) draw theirs through floating
    # linear regulators from the voltage across the switch (Vh/3)
    out["Gate drive"] = dev.qg() * fc * (8 * dev.vdrv + 3 * v)
    out["Inductor"] = inductor_loss(s, i, ripple, v * d * (1 - d) * ts, 3 * fc, d)
    return out, {"d": d, "ripple": ripple, "i_rise": i_rise, "i_fall": i_fall,
                 "zvs_rise": x_up_a == 0.0, "zvs_fall": x_dn_a == 0.0, "t_dead_soft": t_dn_a if i > 0 else t_up_a}


# ---------------------------------------------------------------- M: two-level GaN half-bridge
BUCK = dict(SPEC, f_cycle=200e3, l=2.2e-6)


def _m_losses(s, i, vh):
    dev = devices.get(s["device"])
    r, f = dev.rds(s["tj"]), s["f_cycle"]
    d = (s["vl"] + i * r) / vh
    ripple = vh * d * (1 - d) / f / s["l"]
    i_rise, i_fall = i - ripple / 2, i + ripple / 2
    q = dev.qoss(vh)
    x_up, t_up = _soft(-i_rise, 2 * q)
    x_dn, t_dn = _soft(i_fall, 2 * q)
    ton, toff = dev.t_overlap(True), dev.t_overlap(False)

    def rev(x, t, cur):
        return dev.vsd * abs(cur) * (t if x > 0.5 else 3e-9)
    out = {"Switch conduction": (i * i + ripple ** 2 / 12) * r,
           "Capacitors": s["esr"] * (i * i * d * (1 - d) + ripple ** 2 / 12),      # 48 V and 12 V side
           "Switching": (x_up + x_dn) * q * vh * f + 0.5 * vh * f * (
               abs(i_rise) * (ton if x_up > 0.5 else toff) + abs(i_fall) * (ton if x_dn > 0.5 else toff)),
           "Gate drive": 2 * dev.qg() * dev.vdrv * f,
           "Dead time": f * (rev(x_up, t_up, i_rise) + rev(x_dn, t_dn, i_fall)), "Inductor": inductor_loss(s, i, ripple, vh * d * (1 - d) / f, f, d)}
    return out, {"d": d, "ripple": ripple, "zvs_rise": x_up == 0.0, "zvs_fall": x_dn == 0.0}


# ---------------------------------------------------------------- C: two cascaded 2:1 series-parallel stages
def fly_energy(s=SPEC) -> float:
    """Energy held by the hybrid's flying capacitors at nominal: the budget C must share."""
    v = s["vh"] / 3
    return 0.5 * s["c_fly"] * (v ** 2 + (2 * v) ** 2)


SC = dict(SPEC, f_cycle=250e3)


def _c_losses(s, i, vh):
    """Fixed 4:1, hard-charged (no inductor). i: low-side current; the first stage carries i / 2."""
    dev = devices.get(s["device"])
    r, f = dev.rds(s["tj"]), s["f_cycle"]
    v1, v2 = vh / 2, vh / 4
    e = fly_energy(s) / 2
    sp = switched_cap.SERIES_PARALLEL_2TO1
    out = dict.fromkeys(GROUPS, 0.0)
    for v, cur in ((v1, abs(i) / 2), (v2, abs(i))):
        c = 2 * e / v ** 2
        fsl = switched_cap.r_fsl(sp["a_r"], [r] * 4)
        tot = switched_cap.r_out(sp["a_c"], [c], f, sp["a_r"], [r] * 4)
        out["Switch conduction"] += fsl * cur ** 2
        out["Capacitors"] += (tot - fsl) * cur ** 2 + s["esr"] * cur ** 2 / 4 * 2   # charge sharing + ESR
        out["Switching"] += 4 * dev.qoss(v) * v * f                                 # two swinging nodes, hard both ways
        out["Gate drive"] += 4 * dev.qg() * dev.vdrv * f
    return out, {"d": 0.5}


RES = dict(SPEC, f_cycle=100e3, r_l=0.2e-3)         # r_l: each stage's resonant inductor, ILLUSTRATIVE


def _r_losses(s, i, vh):
    """C with a small resonant inductor in each stage: the current becomes half-sine pulses, charge
    sharing disappears and the switches turn off at zero current (sc_models.resc_point)."""
    dev = devices.get(s["device"])
    r, f = dev.rds(s["tj"]), s["f_cycle"]
    k = math.pi ** 2 / 8
    out = dict.fromkeys(GROUPS, 0.0)
    for v, cur in ((vh / 2, abs(i) / 2), (vh / 4, abs(i))):
        out["Switch conduction"] += k * switched_cap.r_fsl([0.5] * 4, [r] * 4) * cur ** 2
        out["Inductor"] += k * s["r_l"] * cur ** 2
        out["Capacitors"] += k * s["esr"] * cur ** 2 / 4 * 2
        out["Switching"] += 4 * dev.qoss(v) * v * f
        out["Gate drive"] += 4 * dev.qg() * dev.vdrv * f
    return out, {"d": 0.5}


MODELS = {"H": (_h_losses, SPEC), "M": (_m_losses, BUCK), "C": (_c_losses, SC), "R": (_r_losses, RES)}


def point(kind: str, load: float, direction: int = 1, vh: float = None, spec: dict = None) -> dict:
    """Operating point at `load` (fraction of rated OUTPUT power); direction +1 steps down, -1 up."""
    fn, s = MODELS[kind]
    s = spec or s
    vh = vh or s["vh"]
    pout = load * s["pout"]
    i = direction * pout / s["vl"]
    for _ in range(30):
        loss, info = fn(s, i, vh)
        tot = sum(loss.values())
        if tot > pout:                                       # not a design worth solving for
            return {"losses": loss, "loss": tot, "eta": 0.0, "i": i, "vh": vh, **info}
        i = pout / s["vl"] if direction > 0 else -(pout + tot) / s["vl"]
    return {"losses": {g: loss.get(g, 0.0) for g in GROUPS}, "loss": tot, "eta": pout / (pout + tot),
            "i": i, "vh": vh, **info}


def weighted_eta(kind, direction=1, spec=None, vh=None) -> float:
    return sum(point(kind, k, direction, vh, spec)["eta"] for k in LOADS) / len(LOADS)


RIPPLE_MAX = 2.5        # V peak to peak on any flying capacitor at full load; the loss model ignores the ripple


def fly_ripple(kind: str, s: dict) -> float:
    """Largest flying-capacitor voltage swing at full load."""
    i, f = s["pout"] / s["vl"], s["f_cycle"]
    if kind == "H":
        return i * (3 * s["vl"] / s["vh_min"]) / (3 * f * s["c_fly"])        # B slot: all of the current
    e = fly_energy(s) / 2
    return max(0.5 * cur / (f * 2 * e / v ** 2) for v, cur in ((s["vh"] / 2, i / 2), (s["vh"] / 4, i)))


def feasible(kind: str, s: dict) -> bool:
    """Flying-capacitor swing within limits and, with an inductor, peak flux at full load, highest
    input and in step-up below the core's limit."""
    if kind != "M" and fly_ripple(kind, s) > RIPPLE_MAX:
        return False
    if kind not in "HM":
        return True
    p = point(kind, 1.0, -1, s["vh_max"], s)
    return peak_flux(s["l"], abs(p["i"]) + p["ripple"] / 2, s["turns"], core_at(s["core_volume"])) <= CORE["b_max"]


F_GRID = (50e3, 75e3, 100e3, 150e3, 200e3, 250e3, 300e3, 400e3, 500e3)
L_GRID = (0.1e-6, 0.15e-6, 0.22e-6, 0.33e-6, 0.47e-6, 0.68e-6, 1e-6, 1.5e-6, 2.2e-6, 3.3e-6, 4.7e-6)


def optimise(kind: str, core_volume: float = 1.0e-6) -> dict:
    """The framework's rule: lowest loss at half load (both directions) over frequency and, for M and
    H, inductance and turns, for a given core volume."""
    _, s = MODELS[kind]
    best = None
    for f in F_GRID:
        if kind != "M" and fly_ripple(kind, dict(s, f_cycle=f)) > RIPPLE_MAX:
            continue
        for l in (L_GRID if kind in "HM" else (s["l"],)):
            for turns in (range(1, 13) if kind in "HM" else (1,)):
                t = dict(s, f_cycle=f, l=l, turns=turns, core_volume=core_volume)
                p = sum(point(kind, 0.5, k, spec=t)["loss"] for k in (1, -1))
                if (best is None or p < best[0]) and feasible(kind, t):
                    best = (p, t)
    return best[1]


# ---------------------------------------------------------------- switching simulation (conduction only)
class Bridge:
    """Time-stepped power stage with ideal switches of resistance r, both flying capacitors, the
    inductor and both ports. `source` is the side held by a stiff supply ("h" or "l"); the other side
    is a capacitor feeding a current load. Used to test control; `run_open` checks the loss model."""

    def __init__(self, s=SPEC, source="h", vh=None, vl=None, c1=None, c2=None, v2=None, i=0.0):
        self.s, self.source = s, source
        self.r = devices.get(s["device"]).rds(s["tj"])
        self.vh, self.vl = vh or s["vh"], vl or s["vl"]
        self.c1, self.c2 = c1 or s["c_fly"], c2 or s["c_fly"]
        self.v2 = 2 * self.vh / 3 if v2 is None else v2
        self.v1 = self.vh - self.v2
        self.i, self.load = i, 0.0
        self.i_sample, self.v2_sample = self.i, self.v2
        self.droop = None        # (resistance, current): both ports stiff, 12 V side with a series resistance
        self.clear()

    def clear(self):
        self.t = self.e_h = self.e_l = self.e_r = self.q = 0.0

    def _rates(self, state, i, v1, v2):
        """d/dt of (i L, v2 c2, v1 c1) as currents and voltages, plus port current and dissipation."""
        r, esr, vh = self.r, self.s["esr"], self.vh
        if state == "A":
            rb = 2 * r + esr
            ia = (vh - v2 - v1 + i * rb) / (2 * rb)           # through C2, from Vh
            ib = i - ia                                        # through C1, from ground
            return vh - v2 - ia * rb, ia, -ib, ia, rb * (ia * ia + ib * ib)
        if state == "B":
            rb = 3 * r + 2 * esr
            return v2 - v1 - i * rb, -i, i, 0.0, rb * i * i
        return -i * r, 0.0, 0.0, 0.0, r * i * i

    def _step(self, state, dt):
        vl = self.vl if self.droop is None else self.vl + self.droop[0] * (self.i - self.droop[1])
        vx, q2, q1, _, _ = self._rates(state, self.i, self.v1, self.v2)
        im = self.i + (vx - vl) / self.s["l"] * dt / 2         # midpoint method
        vx, q2, q1, ih, loss = self._rates(state, im, self.v1 + q1 / self.c1 * dt / 2, self.v2 + q2 / self.c2 * dt / 2)
        self.v2 += q2 * dt / self.c2
        self.v1 += q1 * dt / self.c1
        self.i += (vx - vl) / self.s["l"] * dt
        self.e_h += self.vh * ih * dt
        self.e_l += vl * im * dt
        self.e_r += loss * dt
        self.q += im * dt
        self.t += dt
        if self.droop is None:
            if self.source == "h":
                self.vl += (im - self.load) * dt / self.s["c_l"]
            else:
                self.vh += (-ih - self.load) * dt / self.s["c_h"]

    def cycle(self, wa, wb, sub=16, wa2=None):
        """One A F A F B F cycle; wa, wa2, wb: on-time of each pulse as a fraction of its slot.
        Keeps what the converters sample: iL in the middle of the first pulse, V2 after it."""
        ts = 1 / self.s["f_cycle"] / 3
        for slot, (state, w) in enumerate((("A", wa), ("A", wa if wa2 is None else wa2), ("B", wb))):
            for st, dur in ((state, w * ts), ("F", (1 - w) * ts)):
                n = max(2, int(sub * dur / ts))
                n += n % 2
                for k in range(n):
                    if slot == 0 and k == n // 2 and st != "F":
                        self.i_sample = self.i
                    self._step(st, dur / n)
            if slot == 0:
                self.v2_sample = self.v2


R_PORT = 0.1            # ohm: sets the open-loop current in the two checks below; its own loss is excluded


def run_open(i_target: float, s=SPEC, c1=None, c2=None, cycles=400, meas=100, sub=60) -> dict:
    """Open loop between two stiff ports at the model's duty for a signed current; average powers."""
    _, info = _h_losses(s, i_target, s["vh"])
    b = Bridge(s, "h", c1=c1, c2=c2, i=i_target - info["ripple"] / 2)
    b.droop = (R_PORT, i_target)
    for k in range(cycles):
        if k == cycles - meas:
            b.clear()
        b.cycle(info["d"], info["d"], sub)
    return {"i": b.q / b.t, "p_h": b.e_h / b.t, "p_l": b.e_l / b.t, "p_loss": (b.e_h - b.e_l) / b.t,
            "p_res": b.e_r / b.t, "v1": b.v1, "v2": b.v2, "info": info}


def trim_effect(i_target: float, trim, s=SPEC, settle=240, n=16) -> float:
    """Volts per cycle that a trim adds to C2: `trim` is what is added to the widths of the first A, the
    second A and the B pulse (fractions of a slot). Difference between trimmed and untrimmed runs."""
    _, info = _h_losses(s, i_target, s["vh"])
    ends = []
    for k in (0.0, 1.0):
        b = Bridge(s, "h", i=i_target - info["ripple"] / 2)
        b.droop = (R_PORT / 10, i_target)                    # small, or it damps the ripple the trim acts through
        d = info["d"]
        for c in range(settle + n):
            g = k if c >= settle else 0.0
            b.cycle(d + g * trim[0], d + g * trim[2], 60, d + g * trim[1])
        ends.append(b.v2)
    return (ends[1] - ends[0]) / n


# ---------------------------------------------------------------- ngspice
def netlist(i_target: float, s=SPEC, c1=None, c2=None, dead=0.0, coss=False, periods=150, meas=30) -> str:
    """Switching netlist between two stiff ports. dead: dead time [s]; coss=True adds each switch's
    charge-equivalent output capacitance and a 2 V reverse-conduction path, to look at the edges."""
    dev = devices.get(s["device"])
    r, v, vh = dev.rds(s["tj"]), s["vh"] / 3, s["vh"]
    _, info = _h_losses(s, i_target, vh)
    T, ts, d = 1 / s["f_cycle"], 1 / s["f_cycle"] / 3, info["d"]
    e = 1e-9 if not coss else 2e-10
    out = [f"* 3:1 hybrid Dickson, {vh:g} V to {s['vl']:g} V, {i_target:g} A into the 12 V side (REFERENCE ONLY)",
           f".model SWM SW(VT=0.5 VH=0 RON={r:.6e} ROFF={1e5 if coss else 1e7:g})",
           f"VH vh 0 DC {vh:g}", f"VL vlx 0 DC {s['vl'] - R_PORT * i_target:g}",
           f"RPORT vl vlx {R_PORT:g}"]

    def pwl(name, node, spans, invert):
        """Repeating piecewise-linear gate signal; the complement turns off `dead` before each pulse and
        back on `dead` after it."""
        lo, hi = (1, 0) if invert else (0, 1)
        pts = [(0.0, lo)]
        for on, off in spans:
            if invert:
                on, off = on - dead, off + dead        # dead = 0: both cross half-way at the same instant
            pts += [(on, lo), (on + e, hi), (off - e, hi), (off, lo)]
        pts.append((T, lo))
        out.append(f"V{name} {node} 0 PWL(" + " ".join(f"{t:.6e} {y}" for t, y in pts) + ") r=0")

    t0 = 0.1 * ts                                              # start in F so t = 0 is well defined
    a_spans = [(t0 + k * ts, t0 + (k + d) * ts) for k in (0, 1)]
    b_spans = [(t0 + 2 * ts, t0 + (2 + d) * ts)] if t0 + (2 + d) * ts < T else [(t0 + 2 * ts, T - 3 * e - dead)]
    pwl("GA", "ga", a_spans, False)
    pwl("GAN", "gan", a_spans, True)
    pwl("GB", "gb", b_spans, False)
    pwl("GBN", "gbn", b_spans, True)
    sw = [("S1", "c1t", "x", "ga"), ("S2", "c2t", "c1t", "gb"), ("S3", "vh", "c2t", "ga"),
          ("S4", "x", "c2b", "gbn"), ("S5", "c2b", "0", "gan"), ("S6", "x", "c1b", "gan"), ("S7", "c1b", "0", "gbn")]
    # S4 and S7 pair with S2 (gB); S5 and S6 pair with S1, S3 (gA)
    for n, a, b, g in sw:
        out.append(f"{n} {a} {b} {g} 0 SWM")
        if coss:
            vs = 2 * v if n == "S2" else v
            out += [f"RC{n} {a} {n}c 20m", f"C{n} {n}c {b} {dev.qoss(vs) / vs:.4e} IC={v if n != 'S4' and n not in ('S5', 'S6', 'S7') else 0:.3f}",
                    f"D{n} {b} {n}k DR", f"V{n}k {n}k {a} DC {dev.vsd - 0.6:g}"]
    if coss:
        out.append(".model DR D(IS=1e-9 N=1 RS=2m)")
        out.append(".options method=gear reltol=2e-3 abstol=1e-6 vntol=1e-4")
    out += [f"C1 c1t c1m {c1 or s['c_fly']:g} IC={v:.4f}", f"RC1 c1m c1b {s['esr']:g}",
            f"C2 c2t c2m {c2 or s['c_fly']:g} IC={2 * v:.4f}", f"RC2 c2m c2b {s['esr']:g}",
            f"L1 x vl {s['l']:g} IC={i_target - info['ripple'] / 2 * (0.8 if d < 0.95 else 1):.4f}",
            f".tran {ts / 400:.4e} {periods * T:.6e} {(periods - meas) * T:.6e} {ts / (150 if not coss else 800):.4e} uic"]
    w = f"FROM={(periods - meas) * T:.6e} TO={periods * T:.6e}"
    out += [f".meas tran ph AVG par('-v(vh)*i(VH)') {w}", f".meas tran pl AVG par('v(vl)*i(VL)') {w}",
            f".meas tran il AVG i(L1) {w}", f".meas tran v2 AVG par('v(c2t)-v(c2m)') {w}",
            f".meas tran v1 AVG par('v(c1t)-v(c1m)') {w}"]
    if coss:                                                   # node X just before each switch pair turns on
        t = (periods - 1) * T + a_spans[0][0]
        out += [f".meas tran vx_rise FIND v(x) AT={t - 3e-10:.9e}",
                f".meas tran vx_fall FIND v(x) AT={t + d * ts + dead - 3e-10:.9e}"]
    return "\n".join(out + [".end"]) + "\n"
