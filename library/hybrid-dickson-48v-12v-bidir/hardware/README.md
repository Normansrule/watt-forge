# hybrid-dickson-48v-12v-bidir hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide (see
SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board works, survives
a fault or is safe. Batteries on either side can deliver very large fault currents.

## What it is

Seven EPC2302 GaN transistors, two flying-capacitor banks, one 0.47 uH inductor and a 0.5 mOhm shunt, on a
124 x 108 mm four-layer board. Header J6 goes to a NUCLEO-G474RE. J5 takes a separate 12 V supply for the
gate drives.

**Gate drive without isolators.** Each transistor has its own 1EDN7550B driver, whose ground is the
transistor's source through a Kelvin connection (the net ties NT1 to NT7). The driver reads its input as a
difference through two 33 kOhm resistors. Its datasheet (Rev. 2.5, table 16) allows a static ground shift of
-72 to +84 V with 0.1 % resistors at 3.3 V logic. The largest shift here is 60 V, at S3. With 1 % resistors
the limit is only 40 V, so the 0.1 % parts are not optional.

| Transistor | 5 V gate supply |
|---|---|
| S5, S7 | shared 5 V rail, through 22 Ohm |
| S1, S4, S6 | diode from the 12 V auxiliary supply, then an NCP718 regulator |
| S2, S3 | diode from their own drain, then an 80 V LT3014 set to 4.99 V, because their sources never reach ground |

The regulators keep the gates near 5 V (EPC2302 limit: 6 V). A plain bootstrap diode could overcharge them,
because a GaN source swings well below ground during dead time.

**Over-current.** An INA240A2 gives 25 mV/A around 1.65 V, and its output is linear to about +58 A. Two
MCP6561 comparators pull FLT_N low outside +-45 A. The signal is active low, and the controller pulls it down
as well, so an unplugged cable also stops the converter.

**Voltage sense.** 48 V side: 66.1 V full scale. 12 V side: 16.5 V. Top of C2: 49.5 V. That last divider must
follow a node that switches, so it is about 1 kOhm and has no filter capacitor. Do not add one: the
balance loop would then read an average instead of the capacitor voltage.

**Pre-charge.** Three 10 kOhm resistors put C1 and C2 at one third and two thirds of the 48 V side while every
gate is off. With 20 uF per capacitor this takes a good part of a second; the firmware waits for the voltages.

## Losses this board adds to the model

The efficiency figures in RESULTS.md leave these out (ESTIMATE, full load):

| Item | Loss |
|---|---|
| Current shunt, 0.5 mOhm at 25 A | 0.31 W |
| Linear gate supplies fed from 12 to 24 V instead of 5 V, plus driver supply current | about 0.5 W |

Together that is about a quarter of a point of efficiency at 300 W. Copper loss in the pours is not estimated.

## Files

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, net, position and copper pour (the single source) |
| `*.kicad_sch`, `*-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `*.dsn`, first `*.kicad_pcb` | `library/common/hardware/pcb.py place` |
| `*.ses` | Freerouting 2.1.0 (committed, so the board rebuilds without routing again) |
| final `*.kicad_pcb` | `pcb.py finish` |
| `../../common/hardware/lib/` | EPC2302 symbol and footprint, from its datasheet, page 11 (revised April 29, 2026) |

**Checked (KiCad 9.0.7).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports matches
`circuit.py` on all 437 pins. Design rule check: 0 violations, 0 unconnected pads. Every power pour is in one
piece: areas in the middle of the pours are closed to signal tracks (`NO_TRACKS`).

## Known weaknesses

- **Placement is hand-planned, routing is automatic.** Switching-loop inductance, gate-loop inductance and
  copper heating have not been extracted or simulated. Someone who lays out GaN converters should review it.
- **The board is large.** The power densities in RESULTS.md count core and capacitor volume only, and say
  nothing about this board.
- **Placeholders.** No inductor, bulk capacitor, Schottky or ceramic part number is chosen. L1's footprint
  only holds its place. The model assumes a custom three-turn inductor.
- **The flying-capacitor banks assume a DC-bias derating** (C1 six 4.7 uF 50 V parts at 16 V, C2 eight 4.7 uF
  100 V parts at 32 V, both meant to give 20 uF). Check against the chosen parts' bias curves: soft charging
  needs the two to match. The banks carry about 15 A rms each at full load.
- **No battery disconnect, reverse-polarity protection, fuse or input clamp.** Any real use needs them.
- **No heatsink is drawn.** The EPC2302's exposed top is connected to its source, so seven transistors need
  an insulating thermal interface: their sources sit at five different voltages.
- **Controller inputs are not clamped.** A divider fault can put more than 3.3 V on the NUCLEO board.
- **The auxiliary 12 V supply is external.** The converter does not power its own gate drives.

## Rebuild

KiCad 9 Python and Java 21, from `library/`:

    python3 common/hardware/schematic.py hybrid-dickson-48v-12v-bidir/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place hybrid-dickson-48v-12v-bidir/hardware
    java -jar freerouting-2.1.0.jar -de hybrid-dickson-48v-12v-bidir/hardware/hybrid-dickson-48v-12v-bidir.dsn -do hybrid-dickson-48v-12v-bidir/hardware/hybrid-dickson-48v-12v-bidir.ses   # optional
    python3 common/hardware/pcb.py finish hybrid-dickson-48v-12v-bidir/hardware
