"""Compare a KiCad-exported netlist (kicadsexpr) with circuit.py: every pin on the net it should be.
Usage: python check_netlist.py <hardware dir> <netlist file>"""
import sys
from pathlib import Path

from schematic import load
from sexpr import find, first, parse


def main(hw, net_file):
    circuit = load(Path(hw).resolve())
    want = {(ref, pin): net for ref, _s, _v, _f, m, _p in circuit.PARTS for pin, net in m.items() if net}
    got = {}
    for n in find(first(parse(Path(net_file).read_text()), "nets"), "net"):
        name = str(first(n, "name")[1]).lstrip("/")
        for node in find(n, "node"):
            got[(str(first(node, "ref")[1]), str(first(node, "pin")[1]))] = name
    got = {k: v for k, v in got.items() if not k[0].startswith("#") and not v.startswith("unconnected-")}
    bad = [(k, want.get(k), got.get(k)) for k in sorted(set(want) | set(got)) if want.get(k) != got.get(k)]
    for b in bad:
        print("mismatch", b)
    print(f"{len(want)} pins checked, {len(bad)} mismatches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
