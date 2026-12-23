# solar-12v-mppt hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A design rule check passing says the copper meets its own rules, not that the
board works, survives a fault or is safe.

**What it is.** A 4-layer, 112 x 82 mm power board: panel terminal, reverse-blocking Schottky (D1),
input capacitors, synchronous buck (two 60 V MOSFETs, HIP2101 half-bridge driver, 15 uH inductor),
output capacitors, 15 A blade fuse, battery terminal, two current-sense amplifiers (INA181A3 on
3.3 mOhm shunts), voltage dividers, NTC input and a 2x5 header to a NUCLEO-G474RE. J4 carries the
signals `firmware/hal/stm32g474/board.h` expects, at its full-scale values: panel divider 91k/10k
(33.3 V at 3.3 V), battery divider 51k/10k (20.1 V), shunt amplifiers 3.3 mOhm x gain 100
(10 A at 3.3 V).

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `solar-12v-mppt.kicad_sch`, `solar-12v-mppt-schematic.pdf` | `gen_schematic.py` |
| `solar-12v-mppt.kicad_pcb`, `.dsn` | `gen_pcb.py place` (placement, net classes, pours) |
| `solar-12v-mppt.ses` | Freerouting 2.1.0 from the `.dsn` (committed so the board rebuilds without re-routing) |
| final `solar-12v-mppt.kicad_pcb` | `gen_pcb.py finish` (imports the routes, power pours, ground pours and stitching vias) |

**Checked (KiCad 9.0.9).** Schematic electrical rules check: 0 errors, 0 warnings. The netlist that
KiCad exports from the schematic matches `circuit.py` on all 113 pins. Board design rule check:
0 violations, 0 unconnected pads.

**Layers.** F.Cu: power pours and signals. In1: unbroken ground plane. In2 and B.Cu: signals with
ground pour. Power nets 1.0 mm minimum, signals 0.3 mm.

**Known weaknesses, in order of importance.**
- The switching loop (Q1, Q2, C1-C3) is laid out by script, not by an engineer looking at loop
  area. Check it before anything else.
- Use 2 oz outer copper: at 7 A the 1 oz pours run warm.
- D1 drops about 0.4 V at full panel current (roughly 2-3 W, ESTIMATE); it is not in the
  efficiency model. An ideal-diode controller would remove most of that.
- No battery reverse-polarity protection, no hardware over-current trip (see ../README.md).

**Rebuild.** Needs KiCad 9 (its Python `pcbnew` module) and Java 21 for Freerouting:

    python3 gen_schematic.py /usr/share/kicad/symbols
    python3 gen_pcb.py place
    java -jar freerouting-2.1.0.jar -de solar-12v-mppt.dsn -do solar-12v-mppt.ses -mp 100   # optional
    python3 gen_pcb.py finish
    kicad-cli sch erc solar-12v-mppt.kicad_sch
    kicad-cli pcb drc solar-12v-mppt.kicad_pcb
