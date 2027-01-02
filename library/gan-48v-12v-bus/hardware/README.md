# gan-48v-12v-bus hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe. A 48 V bus can deliver very large fault currents.

**What it is.** A synchronous buck from 48 V (36-60 V) to 12 V at 250 W and 500 kHz, on a 92 x 76 mm
four-layer board. Two EPC2302 gallium nitride (GaN) transistors, each with its own 1EDN7550B driver
whose ground is the transistor's source through a Kelvin net tie. Header J7 goes to a NUCLEO-G474RE;
J6 takes a separate 12 V supply for the gate drives.

**Gate drive without an isolator.** The 1EDN7550B reads its input as a difference through two
33 kOhm resistors. Its datasheet (Rev. 2.5, table 16) allows a static ground shift of -72 to +84 V with
0.1 % resistors at 3.3 V logic; the high side here shifts up to 60 V. With 1 % resistors the limit is
only +/-40 V, so the 0.1 % parts are not optional. The low-side driver runs from a 5 V rail (NCP718
from the auxiliary 12 V) through 22 Ohm. The high-side driver has a Schottky bootstrap from the
auxiliary 12 V and its own NCP718, which holds the gate near 5 V (EPC2302 limit: 6 V); a plain
bootstrap diode could overcharge the gate, because the switch node rings below ground in dead time.
The driver's undervoltage lockout is 4.2 V typical, 4.5 V maximum.

**Power parts.**

| Part | Choice | Source |
|---|---|---|
| Q1, Q2 | EPC2302, 100 V, 1.8 mOhm max | EPC datasheet, revised April 29, 2026 |
| L1 | Vishay IHLP6767GZER2R2M11, 2.2 uH, 1.98 mOhm max, saturation 28 A typ. (about 20 % drop), heat rating 43.5 A | Vishay IHLP-6767GZ-11, revision 07-Oct-2026 |
| R1 | 0.5 mOhm 2512 shunt | placeholder part |
| C60-C67 | 8 x 4.7 uF 100 V X7R | placeholder part, check DC bias |
| C50-C55 | 6 x 47 uF 25 V X5R (design: 17.4 uF effective) | placeholder part, check DC bias |
| C40, C41 | 270 uF polymer, ESR about 124 mOhm each: the damper `loop.py` asks for (553 uF with 62 mOhm) | placeholder part |

**Why 250 W, not 300 W.** The largest verified inductor that fits is the 2.2 uH IHLP-6767, rated
28 A typical for saturation (the current at which inductance has dropped about 20 %). At 300 W its
peak current would be about 29 A, past that rating. The entry is therefore rated 250 W, designed with
40 % ripple so that the designer itself picks 2.2 uH: peak 25.0 A at 48 V in and 25.2 A at 60 V,
10 % under the rating. Getting back to 300 W needs a larger core (an IHLP-8787, whose datasheet and
land pattern this build could not verify) or two interleaved phases.

**Sense.** INA240A4 (gain 200) on the 0.5 mOhm shunt: 100 mV/A from 0 V, so 33 A reads 3.3 V and
negative current at light load reads 0. Over-current must be caught by the controller's comparator on
ISNS (not drawn on this board). Output divider 35.7k/10k gives 15.08 V full scale (the loop's 15 V);
input divider 215k/11.3k gives 66.1 V.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, net, position and copper pour (the single source) |
| `gan-48v-12v-bus.kicad_sch`, `gan-48v-12v-bus-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `gan-48v-12v-bus.dsn`, first `.kicad_pcb` | `library/common/hardware/pcb.py place` |
| `gan-48v-12v-bus.ses` | Freerouting 2.1.0 (committed, so the board rebuilds without routing again) |
| final `gan-48v-12v-bus.kicad_pcb` | `pcb.py finish` |
| `../../common/hardware/lib/` | EPC2302 symbol and footprint, shared with the hybrid flagship |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` on all 162 pins. Design rule check: 0 violations, 0 unconnected pads. Four
layers, In1 a solid ground plane; 50 ground vias under Q2's source.

**Known weaknesses.**
- Placement is hand-planned, routing is automatic. The input capacitors sit about 9 mm from the
  switch cell: a GaN layout would put them right against Q1 and Q2 with the loop closed through the
  ground plane underneath. The power loop (Q1, Q2, C60-C67) is about 0.85 nH (0.84-0.91 nH with
  0.2-0.5 mm tiles), an ESTIMATE from the hybrid flagship's `watt_forge/library/board.py` (not yet on
  this branch): fast-edge value, top copper over the In1 plane only, an assumed 0.2 mm from top copper
  to the plane (0.1 mm would nearly halve it), package inductance and plane holes left out, and no
  measurement or second field solver to compare against. Gate-loop inductance and copper heating have
  not been estimated. Someone who lays out GaN converters should review it.
- No heatsink is drawn. The EPC2302's exposed top is connected to its source, so the two transistors
  need an insulating thermal interface (their sources sit at 0 V and at the switch node).
- No input fuse, reverse-polarity protection, inrush limit or input clamp.
- Controller inputs are not clamped. A divider fault can put more than 3.3 V on the NUCLEO board.
- The auxiliary 12 V supply is external: the converter does not power its own gate drives.

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py gan-48v-12v-bus/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place gan-48v-12v-bus/hardware
    java -jar freerouting-2.1.0.jar -de gan-48v-12v-bus/hardware/gan-48v-12v-bus.dsn -do gan-48v-12v-bus/hardware/gan-48v-12v-bus.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish gan-48v-12v-bus/hardware
