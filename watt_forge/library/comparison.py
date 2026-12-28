"""Results of the magnetic / capacitive / hybrid / piezoelectric comparison
(library/hybrid-dickson-48v-12v-bidir/COMPARISON.md holds the rules). Everything returned here is
ESTIMATE class; the MEASURED rows live in that folder's measured.json and are never mixed in."""
from __future__ import annotations

import math

from .. import devices
from . import hybrid_dickson as hd, piezo

NAMES = {"M": "Magnetic: two-level buck", "C": "Capacitive: 4:1, hard-charged",
         "R": "Capacitive: 4:1, resonant", "H": "Hybrid: 3:1 Dickson (flagship)"}
CORE_VOLUME = 1.0e-6                                         # m^3, the same for M and H
VOLUMES = (0.1e-6, 0.25e-6, 0.5e-6, 1e-6, 2.5e-6, 4e-6, 8e-6)
# switches, gate signals, gate supplies that float (every switch whose source is not at ground)
PARTS = {"M": dict(switches=2, floating=1), "C": dict(switches=8, floating=6), "R": dict(switches=8, floating=6),
         "H": dict(switches=7, floating=5)}


def specs() -> dict:
    """The design each topology is compared at; H is the board's design, the others are optimised."""
    return {"M": hd.optimise("M", CORE_VOLUME), "C": hd.optimise("C"), "R": hd.optimise("R"), "H": hd.SPEC}


def _same_loss_volume(loss_h: float, pareto: list) -> float:
    """Core volume at which the magnetic converter's full-load loss falls to loss_h (log interpolation)."""
    for a, b in zip(pareto, pareto[1:]):
        if a["M"]["loss"] >= loss_h >= b["M"]["loss"]:
            t = (a["M"]["loss"] - loss_h) / (a["M"]["loss"] - b["M"]["loss"])
            return math.exp(math.log(a["volume"]) * (1 - t) + math.log(b["volume"]) * t)
    return float("nan")


def piezo_study() -> dict:
    p, q = piezo.PAPER, piezo.AT_48V
    m = piezo.point(p["vin"], p["vout"], p["pout"], p["f"])
    best = piezo.best_power(q["vin"], q["vout"], q["f"])
    b = piezo.point(q["vin"], q["vout"], best, q["f"])
    s = piezo.simulate(p["vin"], p["vout"], 0.25)
    chk = piezo.point(p["vin"], p["vout"], s["pout"], s["f"])
    return {"paper_model_eta": m["eta"], "paper_model_loss": m["loss"],
            "paper_measured_loss": p["pout"] * (1 / p["eta_measured"] - 1),
            "sim": {k: s[k] for k in ("f", "pout", "loss", "eta")}, "sim_model_loss": chk["loss"],
            "best_power_48v": best, "best_eta_48v": b["eta"], "resonators_for_rated": math.ceil(q["pout"] / best),
            "resonator_volume_for_rated": math.ceil(q["pout"] / best) * piezo.volume(),
            "loss_for_rated": q["pout"] * (1 / b["eta"] - 1), "quality": piezo.quality()}


def results() -> dict:
    sp = specs()
    points = {}
    for k, s in sp.items():
        points[k] = {"name": NAMES[k], "f_cycle": s["f_cycle"], **PARTS[k]}
        if k in "MH":
            points[k].update(l=s["l"], turns=s["turns"], core_volume=s["core_volume"])
        for d, tag in ((1, "down"), (-1, "up")):
            full = hd.point(k, 1.0, d, spec=s)
            points[k][tag] = {"losses": full["losses"], "loss": full["loss"], "eta_full": full["eta"],
                              "eta": [hd.point(k, x, d, spec=s)["eta"] for x in hd.LOADS],
                              "eta_weighted": hd.weighted_eta(k, d, s)}
    pareto = []
    for v in VOLUMES:
        row = {"volume": v}
        for k in "HM":
            o = hd.optimise(k, v)
            p = hd.point(k, 1.0, 1, spec=o)
            row[k] = {"loss": p["loss"], "eta": p["eta"], "f_cycle": o["f_cycle"], "l": o["l"], "turns": o["turns"]}
        pareto.append(row)
    corners = {f"{vh:g}": {t: hd.point("H", 1.0, d, vh)["eta"] for d, t in ((1, "down"), (-1, "up"))}
               for vh in (hd.SPEC["vh_min"], hd.SPEC["vh"], hd.SPEC["vh_max"])}
    return {"loads": list(hd.LOADS), "points": points, "pareto": pareto, "corners_h": corners,
            "m_volume_for_h_loss": _same_loss_volume(points["H"]["down"]["loss"], pareto),
            "mismatch": {f"{x:g}": hd.run_open(25.0, c2=x * hd.SPEC["c_fly"])["p_res"]
                         for x in (1.0, 0.9, 0.8, 0.6)},
            "trim": {name: {f"{i:g}": hd.trim_effect(i, w) for i in (28.0, 14.0, 0.0, -14.0, -28.0)}
                     for name, w in (("a_vs_b", (0.01, 0.01, -0.02)), ("a_vs_a", (0.01, -0.01, 0.0)))},
            "piezo": piezo_study(), "rds_on": devices.get(hd.SPEC["device"]).rds(hd.SPEC["tj"])}
