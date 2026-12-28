"""Piezoelectric conversion stage, studied next to the hybrid Dickson flagship.

A piezoelectric resonator (PR) is a vibrating ceramic or crystal disc. Near resonance it behaves like
an inductor, so it can replace the magnetic one. Its equivalent circuit (Butterworth-Van Dyke) is a
plate capacitance Cp in parallel with a series L-C-R branch, where the branch current iL stands for
the vibration and R for the mechanical loss.

Studied sequence, one of those enumerated by Boles et al. 2021: "Vin - Vout, Zero, Vout". The resonator
is connected in turn between input and output, shorted, and across the output. Between connections all
its switches are off and iL moves the plate voltage to the next level by itself, so every switch can
turn on at zero voltage. There is no flying capacitor and no magnetic part.

Amplitude of the vibration current, by charge balance over half a cycle (the form of Boles et al. 2021,
eqs. 18 to 20):
    I_L = pi (P / (2 K Vout) + f Cp Vpp),  K = Vin / (2 max(Vout, Vin - Vout))
Vpp is the plate voltage's total swing. Here it is derived from the sequence, max(Vout, Vin - Vout);
`simulate` checks both against a time-stepped equivalent circuit. Loss counted: I_L^2 R / 2 only.

That is a CEILING, not a prediction: the one measured point compared here (93.3 %) lies well below it,
because switches, gate drive, mounting and other vibration modes are not in the formula.
REFERENCE ONLY: nothing here has been built.
"""
from __future__ import annotations

import math

# Resonator with measured equivalent circuit: Boles et al. 2023 (boles2023 in data/references.json),
# APC 841 disc, 4.75 mm diameter, 0.67 mm thick. The paper's operating point: 275 V to 150 V, 12 W.
PR = dict(cp=457e-12, l=1.51e-3, c=75.2e-12, r=4.45, diameter=4.75e-3, thickness=0.67e-3)
PAPER = dict(vin=275.0, vout=150.0, pout=12.0, f=493e3, eta_measured=0.933)
AT_48V = dict(vin=48.0, vout=12.0, pout=300.0, f=493e3)


def f_series(pr=PR) -> float:
    return 1 / (2 * math.pi * math.sqrt(pr["l"] * pr["c"]))


def f_parallel(pr=PR) -> float:
    return f_series(pr) * math.sqrt(1 + pr["c"] / pr["cp"])


def quality(pr=PR) -> float:
    return math.sqrt(pr["l"] / pr["c"]) / pr["r"]


def volume(pr=PR) -> float:
    return math.pi / 4 * pr["diameter"] ** 2 * pr["thickness"]


def levels(vin, vout):
    """(charge factor K, plate swing Vpp) of the sequence, step-down from vin to vout."""
    big = max(vout, vin - vout)
    return vin / (2 * big), big


def point(vin, vout, pout, f, pr=PR) -> dict:
    k, vpp = levels(vin, vout)
    i = math.pi * (pout / (2 * k * vout) + f * pr["cp"] * vpp)
    loss = 0.5 * i * i * pr["r"]
    return {"i_l": i, "loss": loss, "eta": pout / (pout + loss)}


def best_power(vin, vout, f, pr=PR) -> float:
    """Output power at which the resonator's own efficiency peaks (useful charge = plate charge)."""
    k, vpp = levels(vin, vout)
    return f * pr["cp"] * vpp * 2 * k * vout


def power_at_eta(vin, vout, f, eta, pr=PR) -> float:
    """Largest output power at which the resonator's own efficiency is still `eta` (0 if never)."""
    k, vpp = levels(vin, vout)
    a, b = 1 / (2 * k * vout), f * pr["cp"] * vpp
    m = (1 / eta - 1) / (0.5 * math.pi ** 2 * pr["r"])       # (a P + b)^2 = m P
    disc = (m - 2 * a * b) ** 2 - 4 * a * a * b * b
    return 0.0 if disc < 0 or m < 2 * a * b else (m - 2 * a * b + math.sqrt(disc)) / (2 * a * a)


# ---------------------------------------------------------------- time-stepped equivalent circuit
class _Lost(Exception):
    """A plate swing never reached its level: zero-voltage switching is lost."""


def _cycle(plates, sign, vc0, times, pr, steps=400):
    """One cycle: connect at plates[0] for times[0], swing, connect at plates[1] until iL crosses zero,
    swing, connect at plates[2] for times[1], swing back to plates[0]. Starts at a zero crossing of iL
    going towards `sign`. Returns the state, the charge drawn at each level, and how far the last swing
    was from finishing exactly at the next zero crossing (volts)."""
    L, C, R, Cp = pr["l"], pr["c"], pr["r"], pr["cp"]
    period = 1 / f_series(pr)
    h = period / steps
    s = {"i": 0.0, "vc": vc0, "vp": plates[0], "t": 0.0, "loss": 0.0, "pk": 0.0}

    def run(connected, stop=None, t_max=period):
        """Integrate one interval (midpoint rule, last step cut at the event); returns its charge."""
        t = q = 0.0
        while t < t_max - 1e-15:
            i, vc, vp, dt, frac = s["i"], s["vc"], s["vp"], min(h, t_max - t), None
            for _ in range(3):
                im = i + (vp - vc - R * i) / L * dt / 2
                vcm = vc + i / C * dt / 2
                vpm = vp if connected else vp - i / Cp * dt / 2
                i1 = i + (vpm - vcm - R * im) / L * dt
                vp1 = vp if connected else vp - im / Cp * dt
                if stop is None or frac is not None:
                    break
                frac = stop(i, vp, i1, vp1)
                if frac is None:
                    break
                dt *= frac
            s.update(i=i1, vc=vc + im / C * dt, vp=vp1, t=s["t"] + dt, loss=s["loss"] + R * im * im * dt,
                     pk=max(s["pk"], abs(im)))
            t, q = t + dt, q + im * dt
            if frac is not None:
                return q
        if stop:
            raise _Lost
        return q

    def cross(to):                                           # iL crosses zero towards `to`
        return lambda i, vp, i1, vp1: i / (i - i1) if to * i1 >= 0 > to * i else None

    def swing(level, last_to=None):
        """All switches off: iL moves the plate to `level`. The last swing may also stop at iL = 0."""
        up = 1 if level > s["vp"] else -1

        def stop(i, vp, i1, vp1):
            if up * (vp1 - level) >= 0:
                return (level - vp) / (vp1 - vp)
            return cross(last_to)(i, vp, i1, vp1) if last_to else None
        run(False, stop)
        gap = abs(s["vp"] - level)
        miss = abs(s["i"]) * math.sqrt(L / Cp) if gap < 1e-6 * max(plates) else -gap
        s["vp"] = level
        return miss

    q0 = run(True, t_max=times[0])
    swing(plates[1])
    q1 = run(True, cross(-sign))
    swing(plates[2])
    q2 = run(True, t_max=times[1])
    miss = swing(plates[0], sign)
    return s, (q0, q1, q2), miss


def simulate(vin, vout, i_l, pr=PR) -> dict:
    """Periodic steady state with every switch turning on at zero voltage, for a vibration amplitude of
    about i_l. Newton's method on the two free connection times until the cycle closes on itself."""
    va, vb = vin - vout, vout
    # The shorted interval sits at the end of the half cycle that has charge to spare.
    plates, sign = ((0.0, vb, va), -1) if vb > va else ((va, 0.0, vb), 1)
    w = 2 * math.pi * 0.5 * (f_series(pr) + f_parallel(pr))
    wave, cp = i_l / w, pr["cp"]                             # half a cycle moves 2 I / w
    top = max(va, vb)
    useful = 2 * wave - cp * top                             # charge left for the longer connection
    if useful <= 0:
        raise ValueError("amplitude too small to swing the plates")

    def at(q):                                               # time since the zero crossing to move charge q
        return math.acos(max(-1.0, min(1.0, 1 - q / wave))) / w
    if vb > va:
        x = [at(2 * wave - cp * vb - useful * va / vb), at(cp * (vb - va) + useful) - at(cp * (vb - va))]
    else:
        x = [at(useful * vb / va), at(cp * vb + useful) - at(cp * vb)]
    vc0 = 0.4 * top - sign * i_l / (w * pr["c"])

    def miss(x):
        s, q, m = _cycle(plates, sign, vc0, x, pr)
        return [s["vc"] - vc0, m], s, q

    for _ in range(60):
        r, s, q = miss(x)
        if max(map(abs, r)) < 1e-5 * vin:
            break
        d = 1e-5 / w
        (a, c), (b, e) = [[(p - q0) / d for p, q0 in zip(miss([x[0] + d * (k == 0), x[1] + d * (k == 1)])[0], r)]
                          for k in (0, 1)]
        det = a * e - b * c
        lim = 0.05 / w
        x = [max(1e-3 / w, xi - max(-lim, min(lim, si)))
             for xi, si in zip(x, ((e * r[0] - b * r[1]) / det, (a * r[1] - c * r[0]) / det))]
    else:
        raise RuntimeError("no periodic solution found")
    qa, qb = (q[2], q[1]) if vb > va else (q[0], q[2])
    pin, pout = vin * qa / s["t"], vout * (qa - qb) / s["t"]
    return {"f": 1 / s["t"], "pin": pin, "pout": pout, "loss": s["loss"] / s["t"], "eta": pout / pin, "i_l": s["pk"]}
