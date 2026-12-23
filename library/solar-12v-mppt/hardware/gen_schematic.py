"""Generate solar-12v-mppt.kicad_sch from circuit.py (needs the KiCad symbol libraries installed).

Every pin gets a short wire and a net label, so the drawing is a labelled block diagram of the
netlist rather than a hand-drawn schematic; ERC is run on it with kicad-cli (see README.md).
Usage: python gen_schematic.py [/usr/share/kicad/symbols]
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

from sexpr import Q, dump, find, first, parse

import circuit

HERE = Path(__file__).resolve().parent
NS = uuid.UUID("6b1f3a52-8f2e-4c55-9d7b-3c1d2a0e5f11")
ROOT_UUID = str(uuid.uuid5(NS, "root"))
GRID = 2.54


def uid(*k) -> str:
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


class Libs:
    def __init__(self, path: Path):
        self.path, self.cache = path, {}

    def _lib(self, lib):
        if lib not in self.cache:
            self.cache[lib] = parse((self.path / f"{lib}.kicad_sym").read_text())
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


def main(symdir: str = "/usr/share/kicad/symbols"):
    libs = Libs(Path(symdir))
    items, used = [], {}
    flags = [(f"#FLG{n + 1:02d}", "power:PWR_FLAG", "PWR_FLAG", "", {"1": net}, None)
             for n, net in enumerate(circuit.POWER_FLAGS)]
    cols = 10
    for k, (ref, lib_id, value, fp, nets, mpn) in enumerate(circuit.PARTS + flags):
        used[lib_id] = libs.flat(lib_id)
        sx = 25.4 + (k % cols) * 38.1
        sy = 35.56 + (k // cols) * 40.64
        inst = ["symbol", ["lib_id", Q(lib_id)], ["at", sx, sy, 0], ["unit", 1],
                ["in_bom", "no" if ref.startswith("#") else "yes"], ["on_board", "no" if ref.startswith("#") else "yes"],
                ["dnp", "no"], ["uuid", Q(uid(ref))],
                prop("Reference", ref, sx + 2.54, sy - 10.16, hide=ref.startswith("#")),
                prop("Value", value, sx + 2.54, sy - 12.7),
                prop("Footprint", fp, sx, sy, hide=True),
                prop("Datasheet", "", sx, sy, hide=True)]
        if mpn:
            inst.append(prop("MPN", mpn, sx, sy, hide=True))
        seen = set()
        for num, px, py, ang in libs.pins(lib_id):
            inst.append(["pin", Q(num), ["uuid", Q(uid(ref, "pin", num))]])
            net = nets.get(num)
            if net is None:
                raise ValueError(f"{ref} pin {num} has no net")
            x, y = round(sx + px, 2), round(sy - py, 2)
            if (x, y) in seen:                       # stacked pins (MOSFET sources) share one stub
                continue
            seen.add((x, y))
            dx, dy = OUT[int(ang) % 360]
            x2, y2 = round(x + dx * GRID, 2), round(y + dy * GRID, 2)
            items.append(["wire", ["pts", ["xy", x, y], ["xy", x2, y2]],
                          ["stroke", ["width", 0], ["type", "default"]], ["uuid", Q(uid(ref, "w", num))]])
            just = {(-1, 0): "right", (1, 0): "left", (0, 1): "left", (0, -1): "left"}[(dx, dy)]
            rot = 90 if dx == 0 else 0
            items.append(["label", Q(net), ["at", x2, y2, rot],
                          ["effects", ["font", ["size", 1.0, 1.0]], ["justify", just, "bottom"]],
                          ["uuid", Q(uid(ref, "l", num))]])
        inst.append(["instances", ["project", Q("solar-12v-mppt"),
                                   ["path", Q("/" + ROOT_UUID), ["reference", Q(ref)], ["unit", 1]]]])
        items.append(inst)

    note = ("solar-12v-mppt power board. REFERENCE ONLY, unbuilt: a design and simulation aid, not a "
            "build-and-energize guide. Generated from circuit.py; every pin carries its net label.")
    sch = ["kicad_sch", ["version", 20230121], ["generator", "eeschema"], ["uuid", Q(ROOT_UUID)],
           ["paper", "A3"],
           ["title_block", ["title", Q("solar-12v-mppt: solar panel to 12 V battery, synchronous buck")],
            ["rev", Q("0.1 (unbuilt)")], ["comment", 1, Q("Power Efficiency Studio converter library")]],
           ["lib_symbols"] + list(used.values()),
           ["text", Q(note), ["at", 30.48, 15.24, 0], ["effects", ["font", ["size", 1.5, 1.5]], ["justify", "left"]],
            ["uuid", Q(uid("note"))]]]
    sch += items
    sch.append(["sheet_instances", ["path", Q("/"), ["page", Q("1")]]])
    (HERE / "solar-12v-mppt.kicad_sch").write_text(dump(sch) + "\n")
    (HERE / "BOM.csv").write_text(circuit.bom_csv())


if __name__ == "__main__":
    main(*sys.argv[1:])
