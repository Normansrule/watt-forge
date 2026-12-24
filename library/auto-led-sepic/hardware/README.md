# auto-led-sepic hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe.

**What it is.** 6-18 V car supply to 12 V, SEPIC. Low-side BSC028N06LS3 with a UCC27511 driver fed straight from the input (6-18 V; its absolute maximum is 20 V). The rectifier is a Schottky diode, not the model's synchronous one. There is no automotive front end: a car needs a load-dump clamp and reverse-battery protection before anything else. Every pinout comes from the KiCad 9 symbol
libraries. The output damper (bulk capacitor plus resistor) comes from `watt_forge/library/loop.py`.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `auto-led-sepic.kicad_sch`, `auto-led-sepic-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `auto-led-sepic.kicad_pcb`, `.dsn` | `library/common/hardware/pcb.py place` |
| `auto-led-sepic.ses` | Freerouting 2.1.0 (committed so the board rebuilds without re-routing) |
| final `auto-led-sepic.kicad_pcb` | `pcb.py finish` (routes, ground pours, stitching vias) |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` pin for pin (`common/hardware/check_netlist.py`). Board design rule check:
0 violations, 0 unconnected pads. Four layers, In1 a solid ground plane.

**Known weaknesses.**
- Placement is an automatic shelf packing, not an engineered layout. The switching loop, the gate
  loop and the sense routing have not been laid out for low inductance or low noise. An engineer
  must re-place the power stage before anyone orders this board.
- No hardware over-current trip and no input protection.

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py auto-led-sepic/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place auto-led-sepic/hardware
    java -jar freerouting-2.1.0.jar -de auto-led-sepic/hardware/auto-led-sepic.dsn -do auto-led-sepic/hardware/auto-led-sepic.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish auto-led-sepic/hardware
