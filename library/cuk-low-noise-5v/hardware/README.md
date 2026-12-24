# cuk-low-noise-5v hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe.

**What it is.** 12 V to -5 V, Cuk. Low-side BSC028N06LS3 with a UCC27511 driver, Schottky rectifier (the model's is synchronous). The -5 V output is measured by an MCP6001 inverting amplifier (52.3k/100k): full scale 6.31 V, 1 % above the loop's 6.25 V, so trim the firmware target or use 52.8k. Every pinout comes from the KiCad 9 symbol
libraries. The output damper (bulk capacitor plus resistor) comes from `watt_forge/library/loop.py`.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `cuk-low-noise-5v.kicad_sch`, `cuk-low-noise-5v-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `cuk-low-noise-5v.kicad_pcb`, `.dsn` | `library/common/hardware/pcb.py place` |
| `cuk-low-noise-5v.ses` | Freerouting 2.1.0 (committed so the board rebuilds without re-routing) |
| final `cuk-low-noise-5v.kicad_pcb` | `pcb.py finish` (routes, ground pours, stitching vias) |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` pin for pin (`common/hardware/check_netlist.py`). Board design rule check:
0 violations, 0 unconnected pads. Four layers, In1 a solid ground plane.

**Known weaknesses.**
- Placement is an automatic shelf packing, not an engineered layout. The switching loop, the gate
  loop and the sense routing have not been laid out for low inductance or low noise. An engineer
  must re-place the power stage before anyone orders this board.
- No hardware over-current trip and no input protection.

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py cuk-low-noise-5v/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place cuk-low-noise-5v/hardware
    java -jar freerouting-2.1.0.jar -de cuk-low-noise-5v/hardware/cuk-low-noise-5v.dsn -do cuk-low-noise-5v/hardware/cuk-low-noise-5v.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish cuk-low-noise-5v/hardware
