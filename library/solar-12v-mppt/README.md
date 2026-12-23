# solar-12v-mppt: solar panel to 12 V battery, synchronous buck with MPPT

REFERENCE ONLY. A design and simulation aid, not a build-and-energize guide (see SAFETY.md).
Unbuilt: nothing here has run on hardware or been measured.

**Application.** Off-grid lighting, camper vans and boats: a generic 36-cell ~100 W panel
(Vmpp ~17.9 V, Impp ~5.55 A at the model's standard test conditions; not a specific product)
charging a 12 V battery.

**Why a synchronous buck.** A 36-cell panel always sits above a 12 V battery, so a step-down stage
is enough, and the synchronous rectifier avoids a diode drop at 7-8 A. The catch is that it can run
backwards: with the panel below the battery it would pull current out of the battery, so the
control tick sleeps whenever V_panel < V_bat + 0.5 V and wakes above V_bat + 1.5 V.

| Piece | Where | State |
|---|---|---|
| Panel, ideal buck, ADC, noise, battery bench | `watt_forge/library/solar_12v.py` | done |
| Perturb-and-observe step | `solar_12v.py::po_step` | **for Alek to write** |
| Charge stages | `watt_forge/library/charge.py` | done: lead-acid AGM (default), LiFePO4 4S |
| Control tick (sleep/wake, voltage limit, tracker) | `solar_12v.py::tick` | done |
| Firmware core (integer C) | `firmware/core/` | matches Python bit for bit; `s12_po.c` waits for `po_step` |
| STM32G474 layer (NUCLEO-G474RE) | `firmware/hal/stm32g474/` | compile-checked in CI only |
| ngspice power stage | `sim/solar_12v_buck.cir` | panel power within 0.5 % of the Python model (test) |
| KiCad schematic and layout | `hardware/` | drawn: ERC and DRC clean, unbuilt (see `hardware/README.md`) |

**Control.** 100 kHz high-resolution PWM (HRTIM timer A, 100 ns dead time), ADC triggered in the
middle of each on-time, five channels averaged over 1000 periods, control tick at 100 Hz. Each tick:
charge stage first (target voltage, or stop), then either back off one duty step (battery at its
limit: lower duty, panel voltage up, less power) or hand the tick to perturb and observe.

**Battery.** Lead-acid AGM is the default: absorption 14.4 V, float 13.6 V, -18 mV/C temperature
compensation. LiFePO4 4S is one line away (`S12_LIFEPO4_4S` / `charge.LIFEPO4_4S`): 14.2 V, no
charging below 0 C. Both are typical chemistry values; use the battery maker's datasheet.

**Missing before any real power-up.** Hardware over-current trip (comparator into an HRTIM fault
input), watchdog, battery reverse-polarity protection, and a low-voltage bench bring-up procedure.
The board's series Schottky (D1) blocks panel reverse polarity and night-time reverse current.

Build: `make firmware` (needs `gcc-arm-none-eabi`; headers are fetched pinned by tag and SHA-256).
Tests: `python -m pytest tests/test_library.py`.
