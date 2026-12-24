# bidir-48v-12v-auto hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe. A 48 V vehicle battery can deliver very large fault currents.

**What it is.** Four interleaved half-bridge phases between the 48 V and 12 V batteries, 3 kW: a
buck from the 48 V side, a boost from the 12 V side. Each phase: two 100 V BSC040N10NS5 MOSFETs,
a HIP2101 half-bridge driver, a 3.8 uH inductor and a 0.5 mOhm shunt on the 12 V side read by an
INA181A1 (gain 20) through 10 Ohm / 100 nF Kelvin filters, referenced to mid-supply so current
reads in both directions (about +/-165 A full scale). The drivers' 9-14 V supply is an L78L10 fed
from the 11-15 V side. Sense dividers: 39.2k/10k on the 12 V side (16.24 V full scale, the loop's
16.25 V) and 180k/10k on the 48 V side (62.7 V). The 12 V side damper from
`watt_forge/library/loop.py` (11.3 mF with 9 mOhm) is eight 1.5 mF polymer capacitors of about
70 mOhm ESR each. Every pinout comes from the KiCad 9 symbol libraries.

**Placeholders.** No inductor is chosen: 3.8 uH at about 60 A per phase is a larger part than the
IHLP-6767 footprint used to hold its place. The polymer capacitors' 10 x 10 mm footprint is also a
placeholder. Both must be chosen from datasheets before layout means anything.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `bidir-48v-12v-auto.kicad_sch`, `bidir-48v-12v-auto-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `bidir-48v-12v-auto.kicad_pcb`, `.dsn` | `library/common/hardware/pcb.py place` |
| `bidir-48v-12v-auto.ses` | Freerouting 2.1.0 (committed so the board rebuilds without re-routing) |
| final `bidir-48v-12v-auto.kicad_pcb` | `pcb.py finish` (routes, ground pours, stitching vias) |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` pin for pin (`common/hardware/check_netlist.py`). Board design rule check:
0 violations, 0 unconnected pads. Four layers, In1 a solid ground plane.

**Known weaknesses.**
- Placement is an automatic shelf packing and the autorouter's copper cannot carry 60 A per phase.
  An engineer must lay out the power stages, bus bars or heavy copper, and thermal paths.
- No battery-side disconnects, reverse-polarity protection or pre-charge; a vehicle needs all three.
- The firmware closes the loop in the buck direction only; the current sense is in place for the
  per-phase current loops the boost direction and current sharing need (not written yet).

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py bidir-48v-12v-auto/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place bidir-48v-12v-auto/hardware
    java -jar freerouting-2.1.0.jar -de bidir-48v-12v-auto/hardware/bidir-48v-12v-auto.dsn -do bidir-48v-12v-auto/hardware/bidir-48v-12v-auto.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish bidir-48v-12v-auto/hardware
