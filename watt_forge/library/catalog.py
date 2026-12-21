"""Load and validate library/catalog.json (the converter library's single source of truth)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

PATH = Path(__file__).resolve().parents[2] / "library" / "catalog.json"

FAMILIES = {"non_isolated", "isolated", "switched_capacitor", "hybrid_switched_capacitor", "resonant",
            "piezoelectric", "capacitive", "ac_front_end"}
SEMIS = {"Si", "GaN", "SiC"}
MCUS = {"stm32g474", "c2000-f280049c", "rp2040", "stm32u0", "controller-ic"}
HAZARDS = {"SELV", "high_voltage", "mains"}   # SELV: safety extra-low voltage, at most 60 V DC
REQUIRED = ("id", "name", "topology", "family", "application", "vin_v", "vout_v", "pout_w",
            "semiconductors", "mcu", "hazard", "wave", "model")


def load(path: Path = PATH) -> List[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["entries"]


def by_id(cid: str) -> dict:
    for e in load():
        if e["id"] == cid:
            return e
    raise KeyError(cid)


def _volts(x) -> bool:
    if isinstance(x, (int, float)):
        return True
    return isinstance(x, list) and len(x) == 2 and all(isinstance(v, (int, float)) for v in x) and x[0] <= x[1]


def validate(entries: List[dict]) -> List[str]:
    """Return a list of problems (empty when the catalog is consistent)."""
    errs, seen = [], set()
    for e in entries:
        cid = e.get("id", "?")
        for k in REQUIRED:
            if k not in e:
                errs.append(f"{cid}: missing {k}")
        if cid in seen:
            errs.append(f"{cid}: duplicate id")
        seen.add(cid)
        if e.get("family") not in FAMILIES:
            errs.append(f"{cid}: unknown family {e.get('family')!r}")
        if not set(e.get("semiconductors", [])) <= SEMIS or not e.get("semiconductors"):
            errs.append(f"{cid}: semiconductors must be a non-empty subset of {sorted(SEMIS)}")
        if e.get("mcu") not in MCUS:
            errs.append(f"{cid}: unknown mcu {e.get('mcu')!r}")
        if e.get("hazard") not in HAZARDS:
            errs.append(f"{cid}: unknown hazard {e.get('hazard')!r}")
        if not _volts(e.get("vin_v")) or not (e.get("vout_v") is None or _volts(e.get("vout_v"))):
            errs.append(f"{cid}: bad voltage spec")
        if not (isinstance(e.get("pout_w"), (int, float)) and e["pout_w"] > 0):
            errs.append(f"{cid}: pout_w must be > 0")
        if len(e.get("application", "")) < 20:
            errs.append(f"{cid}: application must name a real use")
        vmax = max(e["vin_v"]) if isinstance(e.get("vin_v"), list) else e.get("vin_v", 0)
        vo = e.get("vout_v") or 0
        vomax = max(abs(v) for v in vo) if isinstance(vo, list) else abs(vo)
        if e.get("hazard") == "SELV" and max(vmax, vomax) > 60:
            errs.append(f"{cid}: above 60 V cannot be SELV")
    return errs
