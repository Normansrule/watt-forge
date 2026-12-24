# led-buck-24v hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe.

**What it is.** 24 V bus to an LED string at 1.2 A, synchronous buck. Synchronous buck (two BSC028N06LS3, HIP2101 half-bridge driver fed by an L78L10 from the input). The loop regulates string current through a 0.11 Ohm low-side shunt and an INA181A1 (gain 20): 1.5 A full scale, the loop's assumption. A second divider watches the string voltage for an open string. Every pinout comes from the KiCad 9 symbol
libraries. The output damper (bulk capacitor plus resistor) comes from `watt_forge/library/loop.py`.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `led-buck-24v.kicad_sch`, `led-buck-24v-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `led-buck-24v.kicad_pcb`, `.dsn` | `library/common/hardware/pcb.py place` |
| `led-buck-24v.ses` | Freerouting 2.1.0 (committed so the board rebuilds without re-routing) |
| final `led-buck-24v.kicad_pcb` | `pcb.py finish` (routes, ground pours, stitching vias) |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` pin for pin (`common/hardware/check_netlist.py`). Board design rule check:
0 violations, 0 unconnected pads. Four layers, In1 a solid ground plane.

**Known weaknesses.**
- Placement is an automatic shelf packing, not an engineered layout. The switching loop, the gate
  loop and the sense routing have not been laid out for low inductance or low noise. An engineer
  must re-place the power stage before anyone orders this board.
- No hardware over-current trip and no input protection.
- One pad the router left unjoined (U2 pin 3) is closed by a short track listed in `BRIDGES`.

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py led-buck-24v/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place led-buck-24v/hardware
    java -jar freerouting-2.1.0.jar -de led-buck-24v/hardware/led-buck-24v.dsn -do led-buck-24v/hardware/led-buck-24v.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish led-buck-24v/hardware
