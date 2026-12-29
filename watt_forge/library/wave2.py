"""Converter library, wave 2: inductor-based entries built on the wave 1 machinery.

Interleaved stages (`phases` > 1) are designed one phase at a time by the first-order designer at
pout / phases; the averaged control model treats the phases as one equivalent phase (L / phases,
on-resistance / phases), which assumes the currents share evenly. Two topologies the designer does
not know reuse a relative's sizing:
  - zeta: the SEPIC's (same switch voltage vin + vout, same switch and diode currents);
  - series_cap_buck: a buck from vin / 2 per phase (the series capacitor holds vin / 2, so each
    phase switches half the input), with its own averaged model and switching netlist.
Every efficiency is an ESTIMATE from a first-order model. REFERENCE ONLY.
"""
from __future__ import annotations

SI, SIC, SIC12 = "ISC030N10NM6", "C3M0015065K", "C3M0032120K"

SPECS = {
    "vrm-4ph-12v-1v":     dict(topology="buck", vin=12.0, vout=1.0, pout=120.0, fs=500e3, device=SI, phases=4),
    "fuelcell-boost-2ph": dict(topology="boost", vin=220.0, vout=400.0, pout=1500.0, fs=100e3, device=SIC, phases=2),
    "pv-string-boost-sic": dict(topology="boost", vin=500.0, vout=800.0, pout=5000.0, fs=50e3, device=SIC12, phases=2),
    "zeta-3v3":           dict(topology="zeta", vin=3.7, vout=3.3, pout=3.0, fs=500e3, device=SI),
    "bidir-48v-12v-auto": dict(topology="buck", vin=48.0, vout=13.0, pout=3000.0, fs=150e3, device=SI, phases=4),
    "series-cap-buck-12v-1v": dict(topology="series_cap_buck", vin=12.0, vout=1.0, pout=30.0, fs=500e3,
                                   device=SI, phases=2),
}
WHY = {
    "pv-string-boost-sic": "A string of panels gives 200-600 V depending on sun and temperature; a boost lifts it "
                           "to the inverter's 800 V bus and sets the string's operating point for maximum power. "
                           "800 V needs 1200 V SiC switches; two interleaved phases share 5 kW.",
    "vrm-4ph-12v-1v": "120 A at 1 V is too much for one inductor; four interleaved phases share the current and "
                      "cancel most of the output ripple, so the output capacitor and each inductor stay small.",
    "fuelcell-boost-2ph": "A vehicle fuel-cell stack (150-300 V here) gives a low, load-dependent voltage and wants a smooth input current; "
                          "two interleaved boost phases halve the input ripple and split the heat. 400 V out "
                          "needs 650 V SiC switches.",
    "fuelcell-boost-2ph": dict(topology="boost", vin=220.0, vout=400.0, pout=1500.0, fs=100e3, device=SIC, phases=2),
    "zeta-3v3": "A Li-ion cell (2.8-4.2 V) sits both above and below 3.3 V; the zeta steps up or down with a "
                "non-inverted output, and its output inductor gives continuous output current (low ripple).",
    "bidir-48v-12v-auto": "A mild hybrid moves power both ways between the 48 V and 12 V batteries: a synchronous "
                          "buck run backwards is a boost, so one interleaved half-bridge stage covers both "
                          "directions. Four phases share 3 kW.",
    "series-cap-buck-12v-1v": "A capacitor in series with the first phase makes each switch see only half the "
                              "input, and the phases share current by themselves; at a 12:1 ratio that doubles "
                              "the duty cycle and cuts switching loss.",
}
NOTES = {
    "pv-string-boost-sic": "Switches: Wolfspeed C3M0032120K (1200 V, 32 mOhm), added to data/devices.json from its "
                           "datasheet. Its output-capacitance charge is an ESTIMATE (the datasheet text gives "
                           "Eoss without its voltage), so the switching-loss part of this efficiency is the "
                           "least certain.",
    "vrm-4ph-12v-1v": "A digital loop at 200 kHz is far slower than a production processor regulator (which "
                      "crosses over near 100 kHz with an adaptive voltage position); here the slow loop is "
                      "paid for with a large bulk capacitor.",
    "fuelcell-boost-2ph": "A single voltage loop crosses over at only about 130 Hz here (right-half-plane zero "
                          "and LC resonance near 1 kHz) and trips the over-voltage latch on a fast input ramp, "
                          "so this entry uses a cascaded loop with an inner average-current loop. "
                          "The F280049C control rate is set at 100 kHz; the shared C loop is plain C99 with "
                          "int64 sums and has only been compile-checked for Cortex-M, not for the C28x.",
    "bidir-48v-12v-auto": "The loop regulates the 12 V side (buck direction) only; the boost direction, current "
                          "sharing between phases and direction changes are not modelled.",
    "series-cap-buck-12v-1v": "The averaged model keeps the series capacitor as a state, so its self-balancing "
                              "is in the loop; both phases are assumed to have identical inductors.",
}
# entries whose loop is cascaded (outer voltage, inner average current): watt_forge/library/cascade.py
CASCADE = {"fuelcell-boost-2ph"}
# entries whose regulated quantity is not the output: no output loop is generated
NO_LOOP = {"pv-string-boost-sic"}
# entries this wave cannot model yet, and why
DEFERRED = {
}

# boards not drawn yet: why, and what would unblock them
HARDWARE_BLOCKED = {
    "zeta-3v3": (
        "The high-side P-channel switch needs a gate swing of the full cell voltage, and a 2.8-4.2 V "
        "cell is below the minimum supply of every MOSFET gate driver in the KiCad 9 libraries (4.5 V). "
        "Recommended change: an integrated buck-boost IC (TI TPS63000 family, in the KiCad library) "
        "with the RP2040 as supervisor; its component values need its datasheet."),
    "series-cap-buck-12v-1v": (
        "The first phase's high-side switch has its source on the series capacitor, which sits at half "
        "the input while the second phase conducts, so a standard bootstrap half-bridge driver (HIP2101) "
        "cannot be assumed to refresh its supply; the gate-drive scheme needs a datasheet-backed design "
        "(TI's integrated series-capacitor buck, TPS54A20, is not in the KiCad 9 libraries)."),
    "fuelcell-boost-2ph": (
        "The designed switch, the 650 V SiC C3M0015065K, has no KiCad 9 symbol, so its pinout cannot be "
        "checked there; and the board generator has no creepage and clearance rules for a 400 V bus yet. "
        "Needs the C3M0015065K datasheet and high-voltage design rules."),
}
