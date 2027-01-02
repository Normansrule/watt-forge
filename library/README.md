# Converter library (plan stage)

A plug-and-play library of DC-DC, AC-DC and DC-AC converters. Every entry is tied to one named
application and ships the same six artifacts, so a user can pick an entry, change the spec, and get
a consistent design package. REFERENCE ONLY: design and simulation aids, not build-and-energize
guides (see SAFETY.md). Nothing here has been built and measured unless its manifest says so.

`catalog.json` is the single source of truth (37 entries). `watt_forge/library/catalog.py` loads and
validates it; `tests/test_library.py` enforces the rules.

## One folder per entry

```
library/<id>/
  manifest.json        links the six artifacts below and gives each a status:
                       planned | in_progress | drawn | simulated | built | measured
  README.md            application, spec, why this topology, safety tier, known limits
  hardware/            KiCad 9: <id>.kicad_sch, <id>.kicad_pcb, BOM.csv (prices as dated snapshots)
  sim/                 ngspice netlist(s); run only through the existing netlist guard
  firmware/
    core/              portable integer C (no hardware calls): control law, MPPT, protection
    hal/<mcu>/         thin port per microcontroller: PWM, ADC, timers, interrupts
    host/              host harness for the C-versus-Python parity test
common/firmware/       the shared integer output loop (wf_loop.c, port of watt_forge/library/loop.py) and the
                       cascaded voltage/current loop (wf_cascade.c, port of watt_forge/library/cascade.py);
                       wave 1 entries carry only their generated constants, firmware/wf_config.h
```

The canonical model for each entry lives in Python under `watt_forge/library/` (Python stays
canonical, as for the rest of the project). JavaScript ports for the browser and C ports for the
firmware match it decision for decision, with parity tests.

## Microcontroller targets

| key | board | why |
|---|---|---|
| stm32g474 | NUCLEO-G474RE | high-resolution timer for GaN and multi-phase; GCC toolchain builds in CI; the existing flagship already targets it |
| c2000-f280049c | LAUNCHXL-F280049C | industry-standard digital power for mains and high-voltage entries |
| rp2040 | Raspberry Pi Pico | cheapest target for slow, low-power entries |
| stm32u0 | NUCLEO-U031R8 | ultra-low-power harvesting entries |
| controller-ic | none | entries where a dedicated controller chip is the honest choice |

**Hardware layers written so far.** STM32G474 only: `library/common/firmware/hal/stm32g474/wf_g474.c`
(HRTIM PWM for one to four interleaved phases, complementary with dead time where the board has a
half-bridge driver; one ADC sample of the output per PWM period; the shared loop every few periods on
their average), used by `gan-48v-12v-bus`, `auto-led-sepic` and `vrm-4ph-12v-1v` through a generated
`firmware/hal/stm32g474/board.h`. The control tick on this MCU is a whole number of PWM periods
(`loop.tick_periods`), so the loop is tuned at the rate the hardware runs. Compile-checked in
`make firmware`; never run. No hardware over-current trip yet. The RP2040 and C2000 entries have loop
constants and the shared integer loop, but no hardware layer.

## Hazard tiers

`SELV` (at most 60 V DC), `high_voltage` (above 60 V DC), `mains`. Higher tiers carry stronger
warnings on every page and never ship a "first power-up" procedure.

## Flagship worked example

`solar-12v-mppt`: generic 36-cell ~100 W panel to a 12 V battery through a synchronous buck,
integer perturb-and-observe on an STM32G474. Model and tests are in place; the perturb-and-observe
step (`watt_forge/library/solar_12v.py::po_step`) is deliberately left for the author to write.

## Wave 2 (started)

`watt_forge/library/wave2.py` adds six entries on the wave 1 machinery (designer, open-loop
ngspice netlist, averaged model, tuned shared loop): `vrm-4ph-12v-1v` and `bidir-48v-12v-auto`
(interleaved bucks), `zeta-3v3` and `series-cap-buck-12v-1v`. `fuelcell-boost-2ph` uses the
cascaded loop. `pv-string-boost-sic` (two-phase 1200 V SiC boost, Wolfspeed C3M0032120K) has its
design and switching simulation; its control is planned around the flagship's perturb-and-observe
step and is not generated. The switched-capacitor `dickson-bias-15v`,
`ladder-cell-balancer` and `resc-54v-13v5-dcx` have charge-multiplier models in
`watt_forge/library/sc_models.py`, each checked against an ngspice netlist; the Dickson's
frequency loop and the ladder's enable logic are in `watt_forge/library/sc_control.py` with C
ports and parity tests. Entries that need the transformer
model wait for it.
