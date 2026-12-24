# neg-rail-12v hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe.

**What it is.** 12 V to -12 V, inverting buck-boost. P-channel SUD08P06-155L high-side switch driven by a ground-referenced UCC27511 that swings between the input and ground: IN+ tied to the input, PWM into IN- with a pull-down, so with no microcontroller the switch stays off. Schottky rectifier (the model's is synchronous). The -12 V output is measured by an MCP6001 inverting amplifier, 15.0 V full scale. Every pinout comes from the KiCad 9 symbol
libraries. The output damper (bulk capacitor plus resistor) comes from `watt_forge/library/loop.py`.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `neg-rail-12v.kicad_sch`, `neg-rail-12v-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `neg-rail-12v.kicad_pcb`, `.dsn` | `library/common/hardware/pcb.py place` |
| `neg-rail-12v.ses` | Freerouting 2.1.0 (committed so the board rebuilds without re-routing) |
| final `neg-rail-12v.kicad_pcb` | `pcb.py finish` (routes, ground pours, stitching vias) |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` pin for pin (`common/hardware/check_netlist.py`). Board design rule check:
0 violations, 0 unconnected pads. Four layers, In1 a solid ground plane.

**Known weaknesses.**
- Placement is an automatic shelf packing, not an engineered layout. The switching loop, the gate
  loop and the sense routing have not been laid out for low inductance or low noise. An engineer
  must re-place the power stage before anyone orders this board.
- No hardware over-current trip and no input protection.

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py neg-rail-12v/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place neg-rail-12v/hardware
    java -jar freerouting-2.1.0.jar -de neg-rail-12v/hardware/neg-rail-12v.dsn -do neg-rail-12v/hardware/neg-rail-12v.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish neg-rail-12v/hardware
