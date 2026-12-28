"""Regenerate the converter library's generated files (run by `make data`).

- solar-12v-mppt: ngspice netlist at the model's maximum-power-point duty.
- wave 1 entries: design.json (designer output at the nominal point), README.md and an open-loop
  ngspice netlist for every two-level entry.
"""
import json
import sys
from pathlib import Path

from watt_forge import pv
from watt_forge.library import cascade, catalog, cp_direct, loop, sc_models as sc, solar_12v as s12, wave1, wave2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hybrid_flagship_docs  # noqa: E402
LIB = ROOT / "library"


def _r(x):
    if isinstance(x, float):
        return float(f"{x:.6g}")
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_r(v) for v in x]
    return x


def _v(x):
    if x is None:
        return "AC"
    return f"{x[0]:g} to {x[1]:g} V" if isinstance(x, list) else f"{x:g} V"


def _farad(c):
    return f"{c * 1e3:.3g} mF" if c >= 1e-3 else f"{c * 1e6:.3g} uF"


def _ohm(r):
    return f"{r:.3g} Ohm" if r >= 1 else f"{r * 1e3:.3g} mOhm"


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("wrote", path.relative_to(ROOT))


def solar():
    mpp = pv.global_mpp([1000.0, 1000.0], 25.0, s12.panel())
    duty = round(13.0 / mpp["v"], 4)
    write(LIB / "solar-12v-mppt/sim/solar_12v_buck.cir", s12.spice_netlist(duty))


def two_level(cid):
    e = catalog.by_id(cid)
    s = wave1.SPECS[cid]
    d = wave1.design(cid)
    folder = LIB / cid
    model = f"watt_forge/library/wave{wave1.WAVE[cid]}.py"
    write(folder / "design.json", json.dumps(_r({"spec": s, "design": {k: v for k, v in d.items() if k != "notes"},
                                                  "notes": d["notes"]}), indent=1) + "\n")
    write(folder / "sim" / f"{cid}.cir", wave1.spice_netlist(cid))
    pl = loop.plant(cid)
    if cid in wave2.CASCADE:
        t = cascade.tune(cid)
        cfg = cascade.config(cid, t)
        m = loop.metrics(cascade.simulate(cid, cfg))
    else:
        t = loop.tune(cid)
        cfg = loop.config(cid, t)
        m = loop.metrics(loop.simulate(cid, cfg))
    b = loop.bulk_cap(cid)
    write(folder / "firmware" / "wf_config.h",
          cascade.c_header(cid, cfg, t) if cid in wave2.CASCADE else loop.c_header(cid, cfg, t))
    damper = (f"An RC damper on the output, {_farad(b['c'])} in series with {_ohm(b['esr'])} "
              f"(a bulk capacitor whose ESR, or an added resistor, makes up that value), damps the LC "
              f"resonance and carries the load step; the ceramic output capacitor above is sized for "
              f"ripple only. " if b["c"] else
              "The LED string's own slope resistance damps the output filter, so no damper is added. ")
    sim_text = (f"""Closed-loop simulation
(averaged model, 12-bit measurement): start-up overshoot {m['startup_overshoot_pct']:.1f} %, 50 to 100 % load step
{m['load_step_dip_pct']:.1f} %, input ramped to {max(v for v, _ in loop.corners(cid)):g} V in 1 ms {m['line_ramp_peak_pct']:+.1f} %, settles within
{abs(m['final_err_pct']):.2f} % of target.""")
    if cid in wave2.CASCADE:
        ti, to = t["inner"], t["outer"]
        control = (f"""**Control** (`firmware/wf_config.h`, shared cascaded loop `library/common/firmware/wf_cascade.c`,
port of `watt_forge/library/cascade.py`). At {loop.f_ctrl(cid) / 1e3:g} kHz: an outer voltage loop (soft start over
5 ms, latch-off above 115 % of target) sets the reference of an inner loop on the total inductor current,
which sets the duty; latch-off above {1.25 * cascade.i_max(cid):.3g} A. {damper}Tuned on the averaged model across the
input range and 10-100 % load: inner loop crossover {ti['f_cross']:.0f} Hz, phase margin {ti['pm']:.0f} deg, gain margin
{ti['gm_db']:.1f} dB; outer loop crossover {to['f_cross']:.0f} Hz, phase margin {to['pm']:.0f} deg, gain margin {to['gm_db']:.1f} dB.
{sim_text} Current sharing between the phases is not modelled; each phase still needs its own
cycle-by-cycle current limit in hardware.
""")
    else:
        control = (f"""**Control** (`firmware/wf_config.h`, shared loop `library/common/firmware/wf_loop.c`). Integer PID
at {loop.f_ctrl(cid) / 1e3:g} kHz on the {'LED current' if pl.unit == 'A' else 'output voltage'}, soft start over 5 ms, latch-off above 115 %
of target. {damper}Tuned on the averaged model across the input range and 10-100 % load: worst-case
crossover {t['f_cross']:.0f} Hz, phase margin {t['pm']:.0f} deg, gain margin {t['gm_db']:.1f} dB. {sim_text} Peak current limit is not modelled and must be in hardware.
""")
    dev_note = (" The only silicon MOSFET in data/devices.json is a 100 V part; at this voltage and power its gate "
                "charge and output capacitance dominate, so this efficiency is pessimistic.") if s["device"] == wave1.SI else ""
    l2 = f"| L2 | {d['l2'] * 1e6:.3g} uH |\n" if d.get("l2") else ""
    has_hw = (folder / "hardware" / "circuit.py").exists()
    hw_text = (f"""**Hardware** (`hardware/`, see its README). KiCad 9 schematic and 4-layer board generated from
`hardware/circuit.py`; electrical and design rule checks clean. Unbuilt.

**Still to do.** The {e['mcu']} hardware layer (PWM, ADC, fault input), and an engineer's pass over
the auto-placed layout.""" if has_hw else (f"""**Hardware{'' if wave1.HARDWARE_BLOCKED[cid].startswith('Not drawn') else ': blocked'}.** {wave1.HARDWARE_BLOCKED[cid]}""" if cid in wave1.HARDWARE_BLOCKED
    else f"""**Still to do.** The {e['mcu']} hardware layer (PWM, ADC, fault input), schematic and layout,
following solar-12v-mppt."""))
    write(folder / "README.md", f"""# {cid}: {e['name']}

REFERENCE ONLY. A design and simulation aid, not a build-and-energize guide (see SAFETY.md).
Unbuilt. Generated by scripts/make_library.py from library/catalog.json and {model}.

**Application.** {e['application']}. Range: {_v(e['vin_v'])} in, {_v(e['vout_v'])} out, {e['pout_w']:g} W.

**Why this topology.** {wave1.WHY[cid]}

**Design point** ({s['vin']:g} V to {s['vout']:g} V, {s['pout']:g} W, {s['fs'] / 1e3:g} kHz, {s['device']}),
first-order designer (`watt_forge/topologies.py`):

| Quantity | Value |
|---|---|
| Duty cycle | {d['d']:.3f} |
| L | {d['l'] * 1e6:.3g} uH |
{l2}| C out | {_farad(d['c_out'])} |
| Inductor current{' (per phase)' if d.get('phases', 1) > 1 else ''} | {d['il']:.3g} A average, {d['delta_i']:.3g} A peak to peak |
| Efficiency | {d['eta'] * 100:.1f} % ESTIMATE (first-order model, unmeasured) |
| Continuous conduction | {'yes' if d['ccm'] else 'no'} |

{' '.join(d['notes'])}{dev_note}{(' ' + wave2.NOTES[cid]) if cid in wave2.NOTES else ''}

**Simulation.** `sim/{cid}.cir` runs the switching circuit open loop at this duty in ngspice;
`tests/test_library.py` checks its output voltage against the designer's within 1 %.

{control}
{hw_text}
""")
    write(folder / "manifest.json", json.dumps({
        "id": cid, "topology": e["topology"], "application": e["application"], "mcu": e["mcu"],
        "model": model,
        "artifacts": {"model": {"path": "design.json", "status": "simulated"},
                      "simulation": {"path": f"sim/{cid}.cir", "status": "simulated"},
                      "firmware": {"path": "firmware/wf_config.h", "status": "in_progress",
                                   "note": "loop constants + shared integer loop (library/common/firmware); "
                                           "no hardware layer yet"},
                      "schematic": ({"path": f"hardware/{cid}.kicad_sch", "status": "drawn",
                                     "note": "KiCad 9 ERC clean; generated from hardware/circuit.py"}
                                    if has_hw else {"status": "planned", "blocked": wave1.HARDWARE_BLOCKED[cid]}
                                    if cid in wave1.HARDWARE_BLOCKED else {"status": "planned"}),
                      "layout": ({"path": f"hardware/{cid}.kicad_pcb", "status": "drawn",
                                  "note": "4 layers, auto-placed, KiCad 9 DRC clean; unbuilt"}
                                 if has_hw else {"status": "planned"})},
        "verification": "unbuilt: first-order model and open-loop simulation only"}, indent=1) + "\n")


def pointer(cid, model, note):
    e = catalog.by_id(cid)
    write(LIB / cid / "manifest.json", json.dumps({
        "id": cid, "topology": e["topology"], "application": e["application"], "mcu": e["mcu"], "model": model,
        "artifacts": {"model": {"path": model, "status": "simulated", "note": note}},
        "verification": "unbuilt: model and simulation only"}, indent=1) + "\n")


def charge_pump_entry():
    cid = "phone-charge-pump-2to1"
    e = catalog.by_id(cid)
    cp = wave1.charge_pump()
    c = cp_direct.Cfg()
    r = cp_direct.simulate(c)
    tr = r["trace"]
    cc = [x for x in tr if x[4] == cp_direct.CC and x[0] > 5]
    folder = LIB / cid
    write(folder / "firmware" / "cp_config.h", cp_direct.c_header(c))
    write(folder / "README.md", f"""# {cid}: {e['name']}

REFERENCE ONLY. A design and simulation aid, not a build-and-energize guide (see SAFETY.md).
Unbuilt. Generated by scripts/make_library.py from library/catalog.json, watt_forge/library/wave1.py
(`charge_pump`) and watt_forge/library/cp_direct.py.

**Application.** {e['application']}. Range: {_v(e['vin_v'])} in, {_v(e['vout_v'])} out, {e['pout_w']:g} W.

**Why this topology.** A phone battery charged at 5 A through a USB-C cable would lose too much in the
cable; a 2:1 charge pump lets the cable carry half the current at twice the voltage, and with no
inductor it stays small and efficient. It cannot regulate, so the adapter does.

**Model** (`watt_forge/switched_cap.py`, Seeman and Sanders 2008): 2:1 series-parallel at 9 V, 25 W,
500 kHz, 20 uF flying capacitance, 5 mOhm per switch: R_out {cp['r_out'] * 1e3:.1f} mOhm, intrinsic efficiency
{cp['eta_intrinsic'] * 100:.1f} % ESTIMATE (charge redistribution and conduction only; no gate, output-capacitance
or controller loss).

**Control** (`firmware/core/cp_direct.c`, port of `watt_forge/library/cp_direct.py`; constants in
`firmware/cp_config.h`). The charge pump runs at a fixed 50 % duty. At 10 Hz the STM32G474 steps the
USB PD programmable supply (PPS) request in 20 mV steps to hold the battery current at {c.i_set_ma} mA, backs
the current off above {c.v_cv_mv} mV on the battery terminal, and hands off to the phone's main charger
below {c.i_handoff_ma} mA. It latches off above {c.ovp_mv} mV or {c.ocp_ma} mA, or if the request leaves
{c.v_req_min_mv}-{c.v_req_max_mv} mV. Simulated on an ILLUSTRATIVE plant (4 Ah cell, 60 mOhm internal
resistance, linear open-circuit voltage, 100 mOhm cable, 20 ms adapter settling): from 20 % charge,
constant current holds {min(x[2] for x in cc)}-{max(x[2] for x in cc)} mA (one PPS step is about 90 mA), the terminal
voltage peaks at {max(x[1] for x in tr)} mV, and the hand-off comes after {len(tr) / 600:.0f} minutes at {r['soc'] * 100:.0f} % charge.
The voltage limits are TYPICAL Li-ion values: take the real ones from the cell maker's datasheet.

**Still to do.** The USB PD protocol stack (PPS requests and keep-alive), temperature limits, the charge
pump's start-up (flying-capacitor pre-balance), a charge-pump IC choice, schematic and layout.
""")
    write(folder / "manifest.json", json.dumps({
        "id": cid, "topology": e["topology"], "application": e["application"], "mcu": e["mcu"],
        "model": "watt_forge/library/wave1.py::charge_pump",
        "artifacts": {"model": {"path": "watt_forge/library/wave1.py::charge_pump", "status": "simulated",
                                "note": f"R_out {cp['r_out'] * 1e3:.1f} mOhm, intrinsic efficiency "
                                        f"{cp['eta_intrinsic'] * 100:.1f} % ESTIMATE"},
                      "firmware": {"path": "firmware/core/cp_direct.c", "status": "in_progress",
                                   "note": "direct-charging current loop over USB PD PPS; no PD stack, no hardware layer"},
                      "schematic": {"status": "planned"}, "layout": {"status": "planned"}},
        "verification": "unbuilt: model and simulation only"}, indent=1) + "\n")


def sc_entry(cid, why, model_text, netlist, control, todo):
    e = catalog.by_id(cid)
    folder = LIB / cid
    write(folder / "sim" / f"{cid}.cir", netlist)
    write(folder / "README.md", f"""# {cid}: {e['name']}

REFERENCE ONLY. A design and simulation aid, not a build-and-energize guide (see SAFETY.md).
Unbuilt. Generated by scripts/make_library.py from library/catalog.json and watt_forge/library/sc_models.py.

**Application.** {e['application']}. Range: {_v(e['vin_v'])} in, {_v(e['vout_v'])} out, {e['pout_w']:g} W.

**Why this topology.** {why}

**Model** (charge multipliers, Seeman and Sanders 2008; `watt_forge/library/sc_models.py`). {model_text}
Efficiencies count conduction and charge-redistribution loss only (no gate, output-capacitance or
controller loss): ESTIMATE, unmeasured.

**Simulation.** `sim/{cid}.cir` runs the switching circuit in ngspice; `tests/test_library.py` checks
it against the model.

**Control.** {control}

**Still to do.** {todo}
""")
    write(folder / "manifest.json", json.dumps({
        "id": cid, "topology": e["topology"], "application": e["application"], "mcu": e["mcu"],
        "model": "watt_forge/library/sc_models.py",
        "artifacts": {"model": {"path": "watt_forge/library/sc_models.py", "status": "simulated"},
                      "simulation": {"path": f"sim/{cid}.cir", "status": "simulated"},
                      "firmware": {"status": "planned"}, "schematic": {"status": "planned"},
                      "layout": {"status": "planned"}},
        "verification": "unbuilt: model and switching simulation only"}, indent=1) + "\n")


def sc_entries():
    d, ds = sc.dickson_point(), sc.DICKSON
    sc_entry("dickson-bias-15v",
             "A gate-driver bias of 15 V at a few milliamps from a 3.3 V rail: a Dickson charge pump needs no "
             "inductor, and at this power its capacitors are tiny.",
             f"""1:{ds['n']} Dickson step-up ({ds['n'] - 1} flying capacitors of {ds['c_fly'] * 1e6:g} uF, {ds['n']} series switches,
two shared clock drivers; switch resistances {ds['r_stage']:g} Ohm, ILLUSTRATIVE). A Dickson has a fixed ratio, so it
regulates by moving its output resistance with frequency: at {ds['vin']:g} V in and {ds['pout']:g} W, {d['f'] / 1e3:.1f} kHz gives
R_out {d['r_out']:.0f} Ohm and 15 V out ({d['f_range'][0] / 1e3:.1f} kHz at 3.6 V in, {d['f_range'][1] / 1e3:.1f} kHz at 3.0 V). Ratio
1:{ds['n']} because 1:5 cannot reach 15 V from 3.0 V; the price is the intrinsic efficiency, {d['eta_intrinsic'] * 100:.0f} % at 3.3 V
(15 V out of an ideal {ds['n'] * ds['vin']:g} V).""",
             sc.dickson_netlist(),
             "Planned: an RP2040 PIO clock whose frequency an integer loop sets from the output voltage.",
             "The frequency loop, switch choice, schematic and layout.")
    v0 = [3.70, 3.75, 3.70, 3.70]
    lb, ls = sc.ladder_balance(v0), sc.LADDER
    t10 = next(t for t, dv in lb["trace"] if dv < 0.010) / 3600
    sc_entry("ladder-cell-balancer",
             "Passive balancers burn the extra charge of the highest cell in a resistor; a switched-capacitor "
             "ladder moves it to the neighbouring cell instead, with no inductor.",
             f"""Three flying capacitors of {ls['c_fly'] * 1e6:g} uF, each switched between two neighbouring cells at
{ls['f'] / 1e3:g} kHz (switch resistance {ls['r_sw'] * 1e3:g} mOhm, ILLUSTRATIVE): each acts as a resistance of
{lb['r_eq'] * 1e3:.0f} mOhm between its two cells, so 50 mV of imbalance drives about {0.05 / lb['r_eq'] * 1e3:.0f} mA. On 3 Ah cells
(about 0.23 V per Ah mid-range, TYPICAL), one cell 50 mV high falls below 10 mV of spread in {t10:.1f} hours.
The ladder's balancing current falls with the imbalance, so the last millivolts take longest.""",
             sc.ladder_netlist(v0),
             "Planned: the RP2040 enables the clock when the measured spread exceeds a threshold and stops it "
             "below another (the switching loss is wasted when the cells already agree).",
             "The enable logic, cell measurement, switch choice, schematic and layout.")
    r, rs = sc.resc_point(), sc.RESC
    sc_entry("resc-54v-13v5-dcx",
             "A data-center board's 54 V bus to a 13.5 V intermediate bus without regulation (a DCX, direct "
             "current transformer): resonant switched-capacitor stages switch at zero current, so their "
             "capacitors charge softly and the converter reaches efficiencies a hard-switched one cannot.",
             f"""Two cascaded 2:1 resonant series-parallel stages (54 V to 27 V to 13.5 V), each with one {rs['c_fly'] * 1e6:g} uF
flying capacitor and a {r['l'] * 1e9:.1f} nH inductor resonating at {rs['f'] / 1e3:g} kHz, {rs['device']} switches ({r['r_sw'] * 1e3:.2f} mOhm at
80 C) and {rs['r_l'] * 1e3:g} mOhm per inductor (ILLUSTRATIVE). Half-sine switch currents raise the conduction
term by pi^2/8: R_out {r['r_out'] * 1e3:.2f} mOhm, against {r['r_out_hard_switched'] * 1e3:.1f} mOhm hard-switched at the same frequency.
At {rs['pout']:g} W: {r['vout']:.2f} V out, intrinsic efficiency {r['eta_intrinsic'] * 100:.1f} % ESTIMATE. A single-inductor 4:1
resonant Dickson was tried first and rejected: its capacitors cannot all charge softly (the derivation
is in the model's comments, and ngspice showed 70 % more voltage drop than its conduction-only model).""",
             sc.resc_netlist(),
             "Open loop by design (a DCX): fixed 50 % phases at the resonant frequency. Planned: an STM32G474 "
             "start-up sequence (pre-charging the flying and intermediate capacitors) and over-current trip.",
             "Start-up and protection firmware, the EPC2302 gate drive (blocked on the same datasheets as "
             "gan-48v-12v-bus), schematic and layout.")


def deferred(cid, why):
    e = catalog.by_id(cid)
    write(LIB / cid / "manifest.json", json.dumps({
        "id": cid, "topology": e["topology"], "application": e["application"], "mcu": e["mcu"],
        "model": "watt_forge/library/wave2.py",
        "artifacts": {"model": {"status": "planned", "blocked": why}},
        "verification": "not started"}, indent=1) + "\n")


def main():
    solar()
    for cid in wave1.SPECS:
        two_level(cid)
    charge_pump_entry()
    sc_entries()
    for cid, why in wave2.DEFERRED.items():
        deferred(cid, why)
    refs = {x["id"]: x for x in json.loads((ROOT / "data" / "references.json").read_text())["references"]}
    hybrid_flagship_docs.generate(write, _r, LIB, refs)
    pointer("flagship-3lfc-48v", "watt_forge/flagship/",
            "the existing 400 W flagship; its schematic, SPICE, HDL and C controller live in hardware/flagship/")


if __name__ == "__main__":
    main()
