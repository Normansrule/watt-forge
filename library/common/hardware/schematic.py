"""Schematic generator shared by the library's boards: one KiCad 9 schematic from a circuit module.

A circuit module defines NAME, TITLE, PARTS [(ref, symbol, value, footprint, {pin: net}, mpn)] and
POWER_FLAGS. Every pin gets a short wire and a net label, so the drawing is a labelled block diagram
of the netlist rather than a hand-drawn schematic; KiCad's electrical rules check runs on it.
Usage: python -m schematic <hardware dir> [/usr/share/kicad/symbols]   (see each board's README)
"""
from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

from sexpr import Q, dump, find, first, parse

NS = uuid.UUID("6b1f3a52-8f2e-4c55-9d7b-3c1d2a0e5f11")
GRID = 2.54
NO_CONNECT = ""          # circuit.py gives this "net" to pins the maker leaves unconnected
OWN_LIBS = Path(__file__).resolve().parent / "lib"


def root_uuid(name: str) -> str:
    return str(uuid.uuid5(NS, f"{name}/root"))


def uid(*k) -> str:
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


class Libs:
    def __init__(self, path: Path):
        self.path, self.cache = path, {}

    def _lib(self, lib):
        if lib not in self.cache:
            own = OWN_LIBS / f"{lib}.kicad_sym"               # parts KiCad does not ship (EPC2302)
            self.cache[lib] = parse((own if own.exists() else self.path / f"{lib}.kicad_sym").read_text())
        return self.cache[lib]

    def raw(self, lib, name):
        for s in find(self._lib(lib), "symbol"):
            if s[1] == name:
                return s
        raise KeyError(f"{lib}:{name}")

    def flat(self, lib_id: str):
        """Symbol flattened (extends resolved) and renamed to lib_id, as a schematic embeds it."""
        lib, name = lib_id.split(":")
        s = self.raw(lib, name)
        ext = first(s, "extends")
        if ext:
            parent = self.flat(f"{lib}:{ext[1]}")
            pname = ext[1]
            props = {p[1]: p for p in find(s, "property")}
            body = []
            for e in parent[2:]:
                if isinstance(e, list) and e[0] == "property" and e[1] in props:
                    body.append(props.pop(e[1]))
                elif isinstance(e, list) and e[0] == "symbol":
                    body.append([e[0], Q(str(e[1]).replace(pname, name, 1))] + e[2:])
                else:
                    body.append(e)
            body += list(props.values())
            s = ["symbol", Q(name)] + body
        out = ["symbol", Q(lib_id)] + [e for e in s[2:]]
        return out

    def pins(self, lib_id):
        pins = []

        def walk(x):
            for e in x:
                if isinstance(e, list):
                    if e and e[0] == "pin":
                        at = first(e, "at")
                        pins.append((str(first(e, "number")[1]), float(at[1]), float(at[2]), float(at[3])))
                    else:
                        walk(e)
        walk(self.flat(lib_id))
        return pins


def prop(name, value, x, y, hide=False):
    eff = ["effects", ["font", ["size", 1.27, 1.27]]]
    if hide:
        eff.append("hide")
    return ["property", Q(name), Q(value), ["at", x, y, 0], eff]


OUT = {0: (-1, 0), 90: (0, 1), 180: (1, 0), 270: (0, -1)}   # outward step in schematic coordinates


def bom_csv(parts) -> str:
    """Bill of materials grouped by value, footprint and part number. No prices: add them as a
    dated snapshot when a build is costed."""
    groups: dict = {}
    for ref, _sym, value, fp, _pins, mpn in parts:
        groups.setdefault((value, fp, mpn or ""), []).append(ref)
    lines = ["references,quantity,value,footprint,manufacturer_part"]
    for (value, fp, mpn), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
        lines.append(f'"{" ".join(refs)}",{len(refs)},"{value}","{fp}","{mpn}"')
    return "\n".join(lines) + "\n"


def load(hw: Path):
    spec = importlib.util.spec_from_file_location(f"circuit_{hw.parent.name}", hw / "circuit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(hw: str, symdir: str = "/usr/share/kicad/symbols"):
    hw = Path(hw).resolve()
    circuit = load(hw)
    libs = Libs(Path(symdir))
    items, used = [], {}
    flags = [(f"#FLG{n + 1:02d}", "power:PWR_FLAG", "PWR_FLAG", "", {"1": net}, None)
             for n, net in enumerate(circuit.POWER_FLAGS)]
    cols = getattr(circuit, "COLS", 10)
    for k, (ref, lib_id, value, fp, nets, mpn) in enumerate(circuit.PARTS + flags):
        used[lib_id] = libs.flat(lib_id)
        sx = 25.4 + (k % cols) * 38.1
        sy = 35.56 + (k // cols) * 40.64
        inst = ["symbol", ["lib_id", Q(lib_id)], ["at", sx, sy, 0], ["unit", 1],
                ["in_bom", "no" if ref.startswith("#") else "yes"], ["on_board", "no" if ref.startswith("#") else "yes"],
                ["dnp", "no"], ["uuid", Q(uid(circuit.NAME, ref))],
                prop("Reference", ref, sx + 2.54, sy - 10.16, hide=ref.startswith("#")),
                prop("Value", value, sx + 2.54, sy - 12.7),
                prop("Footprint", fp, sx, sy, hide=True),
                prop("Datasheet", "", sx, sy, hide=True)]
        if mpn:
            inst.append(prop("MPN", mpn, sx, sy, hide=True))
        seen = set()
        for num, px, py, ang in libs.pins(lib_id):
            inst.append(["pin", Q(num), ["uuid", Q(uid(circuit.NAME, ref, "pin", num))]])
            net = nets.get(num)
            if net == NO_CONNECT:                    # the symbol already marks the pin as not connected
                continue
            if net is None:
                raise ValueError(f"{ref} pin {num} has no net")
            x, y = round(sx + px, 2), round(sy - py, 2)
            if (x, y) in seen:                       # stacked pins (MOSFET sources) share one stub
                continue
            seen.add((x, y))
            dx, dy = OUT[int(ang) % 360]
            x2, y2 = round(x + dx * GRID, 2), round(y + dy * GRID, 2)
            items.append(["wire", ["pts", ["xy", x, y], ["xy", x2, y2]],
                          ["stroke", ["width", 0], ["type", "default"]], ["uuid", Q(uid(circuit.NAME, ref, "w", num))]])
            just = {(-1, 0): "right", (1, 0): "left", (0, 1): "left", (0, -1): "left"}[(dx, dy)]
            rot = 90 if dx == 0 else 0
            items.append(["label", Q(net), ["at", x2, y2, rot],
                          ["effects", ["font", ["size", 1.0, 1.0]], ["justify", just, "bottom"]],
                          ["uuid", Q(uid(circuit.NAME, ref, "l", num))]])
        inst.append(["instances", ["project", Q(circuit.NAME),
                                   ["path", Q("/" + root_uuid(circuit.NAME)), ["reference", Q(ref)], ["unit", 1]]]])
        items.append(inst)

    note = (f"{circuit.NAME} power board. REFERENCE ONLY, unbuilt: a design and simulation aid, not a "
            "build-and-energize guide. Generated from circuit.py; every pin carries its net label.")
    sch = ["kicad_sch", ["version", 20230121], ["generator", "eeschema"], ["uuid", Q(root_uuid(circuit.NAME))],
           ["paper", getattr(circuit, "PAPER", "A3")],
           ["title_block", ["title", Q(circuit.TITLE)],
            ["rev", Q("0.1 (unbuilt)")], ["comment", 1, Q("Power Efficiency Studio converter library")]],
           ["lib_symbols"] + list(used.values()),
           ["text", Q(note), ["at", 30.48, 15.24, 0], ["effects", ["font", ["size", 1.5, 1.5]], ["justify", "left"]],
            ["uuid", Q(uid(circuit.NAME, "note"))]]]
    sch += items
    sch.append(["sheet_instances", ["path", Q("/"), ["page", Q("1")]]])
    (hw / f"{circuit.NAME}.kicad_sch").write_text(dump(sch) + "\n")
    (hw / "BOM.csv").write_text(bom_csv(circuit.PARTS))


if __name__ == "__main__":
    main(*sys.argv[1:])
