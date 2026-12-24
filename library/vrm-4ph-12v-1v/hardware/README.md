# vrm-4ph-12v-1v hardware

REFERENCE ONLY. Unbuilt and unmeasured: a design and simulation aid, not a build-and-energize guide
(see SAFETY.md). A clean design rule check says the copper meets its own rules, not that the board
works, survives a fault or is safe.

**What it is.** Four interleaved synchronous buck phases, 12 V to 1 V at 120 A. Each phase: two
30 V CSD17573Q5B MOSFETs, a HIP2101 half-bridge driver (its 9-14 V supply comes straight from the
10.8-13.2 V input through a 10 Ohm / 10 uF filter), a 250 nH inductor on an IHLP-5050 footprint and
three 100 uF ceramics. The output damper from `watt_forge/library/loop.py` (38 mF with 1.3 mOhm) is
eight 4.7 mF polymer capacitors whose ESR must come to about 10 mOhm each; no specific part is
chosen. The output is read by an MCP6001 non-inverting amplifier (gain 2.65, 1.245 V full scale,
0.4 % below the loop's 1.25 V: trim the firmware target) through a 100 Ohm / 1 nF tap. Every pinout
comes from the KiCad 9 symbol libraries; inductor and polymer capacitor part numbers are not chosen.

| File | Made by |
|---|---|
| `circuit.py` | hand-written: every part, footprint and net (the single source) |
| `vrm-4ph-12v-1v.kicad_sch`, `vrm-4ph-12v-1v-schematic.pdf`, `BOM.csv` | `library/common/hardware/schematic.py` |
| `vrm-4ph-12v-1v.kicad_pcb`, `.dsn` | `library/common/hardware/pcb.py place` |
| `vrm-4ph-12v-1v.ses` | Freerouting 2.1.0 (committed so the board rebuilds without re-routing) |
| final `vrm-4ph-12v-1v.kicad_pcb` | `pcb.py finish` (routes, ground pours, stitching vias) |

**Checked (KiCad 9.0.9).** Electrical rules check: 0 errors, 0 warnings. The netlist KiCad exports
matches `circuit.py` pin for pin (`common/hardware/check_netlist.py`). Board design rule check:
0 violations, 0 unconnected pads. Four layers, In1 a solid ground plane.

**Known weaknesses.**
- Placement is an automatic shelf packing, not an engineered layout. At 30 A per phase this matters
  more than anywhere else in the library: the power stages, the input capacitors and the copper
  widths must be laid out by an engineer before anyone orders this board.
- No per-phase current sensing, so no current sharing control and no current limit; a real
  multiphase controller has both.
- A digital loop at 200 kHz is far slower than a production processor regulator; the 38 mF damper is
  the price (see ../README.md).

**Rebuild** (KiCad 9 Python and Java 21, from `library/`):

    python3 common/hardware/schematic.py vrm-4ph-12v-1v/hardware /usr/share/kicad/symbols
    python3 common/hardware/pcb.py place vrm-4ph-12v-1v/hardware
    java -jar freerouting-2.1.0.jar -de vrm-4ph-12v-1v/hardware/vrm-4ph-12v-1v.dsn -do vrm-4ph-12v-1v/hardware/vrm-4ph-12v-1v.ses -mp 100   # optional
    python3 common/hardware/pcb.py finish vrm-4ph-12v-1v/hardware
