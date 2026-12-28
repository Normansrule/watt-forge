# Comparison framework: magnetic, capacitive, hybrid and piezoelectric conversion

REFERENCE ONLY (see SAFETY.md). Written before any result was computed, so the rules below were not
chosen to favour a winner. Results go in `RESULTS.md`; this file changes only if a rule is wrong, and
the change is logged at the bottom.

## 1. Question

At 48 V to 12 V and 300 W, in both power directions, what does each energy-transfer mechanism cost in
loss, volume and money, and when is each the right choice?

| Label | Mechanism | Reference circuit in this study | Regulates? |
|---|---|---|---|
| M | magnetic: all energy passes through an inductor | two-level synchronous GaN buck / boost | yes |
| C | capacitive: all energy passes through capacitors | two cascaded 2:1 series-parallel stages (4:1) | no, fixed 4:1 |
| H | hybrid: capacitors take most of the voltage, a small inductor regulates | **3:1 hybrid Dickson, one inductor (the flagship)** | yes |
| P | piezoelectric: a vibrating resonator replaces the inductor | one resonator, "Vin-Vout, Zero, Vout" sequence | yes, over a narrow range |

## 2. Three classes of evidence, never mixed

| Class | Meaning | How it is shown |
|---|---|---|
| MEASURED | a published hardware measurement, cited in `data/references.json` with its test conditions | table and filled markers |
| SIMULATED | our ngspice or state-space result for ideal switches with resistance | cross-checks only |
| ESTIMATE | our first-order loss model | loss charts, labelled ESTIMATE on the figure |

- Nothing in this repository has been built. No ESTIMATE may be described as measured.
- A MEASURED point and an ESTIMATE never share a bar chart. A scatter may overlay them only with
  different markers and the word ESTIMATE in the legend.
- A peak efficiency is never quoted without its full-load partner, or the words "full load not stated".

## 3. Common operating point (ESTIMATE class)

48 V nominal (40 to 60 V), 12.0 V regulated, 300 W, junctions at 80 C; loads 5 to 100 %; both
directions (step-down from 48 V, step-up from 12 V). C is fixed-ratio, so its output is the ideal
12 V minus its droop and it is compared on loss only, not regulation.

- Same switch for M, C and H (EPC2302, 100 V GaN, verified datasheet values), one per position.
- Same inductor core volume for M and H, swept from 0.1 to 8 cm^3. Each picks its own turns, inductance
  and switching frequency to minimise loss at half load, under the same peak flux density limit.
- Same capacitor technology for C and H, and the same total flying-capacitor energy rating.
- Gate-drive power is included for all. Controller and sensing power is excluded for all.
- P is evaluated on a resonator whose equivalent circuit was *measured* in a cited paper, at that
  resonator's own best power, and then as "how many resonators would 300 W need". It is not scaled by
  wishful thinking into a 300 W part that nobody has made.

## 4. Metrics

1. **Efficiency**: full curve, plus full load, peak, and a load-weighted mean (equal weights at 10, 25,
   50, 75 and 100 %), each direction separately.
2. **Loss breakdown** at full load, by the same six groups for every topology.
3. **Power density**. Two bases that must not be ranked against each other:
   - *converter box* (smallest cuboid around the whole converter), the only basis used for ranking;
   - *component* (resonator only, or power-stage parts only), listed with its basis named.
4. **Cost**: switches at a dated distributor price for 100 pieces, plus counts of drivers and
   floating supplies. Passive and resonator prices are left blank unless a dated source exists. No
   paper found here reports a measured cost, so cost is the weakest axis and says so.
5. **Function**: regulation, both directions, soft charging, zero-voltage switching, balancing need.

## 5. Which published points may be ranked

| Tier | Rule | Use |
|---|---|---|
| A | 48 V class in, 11 to 15 V out, at least 100 W | ranked |
| B | 48 V class in, other output, or below 100 W | context, not ranked |
| C | other voltages | mechanism evidence only |

Every row records: voltages, power, frequency, peak and full-load efficiency, whether gate drive is
included, density and its basis, direction measured, source and verification status. "Not stated"
is written out. Figures that could only be read off a plot are not used.

## 6. Tests the flagship must pass

1. Both flying capacitors soft-charge: with matched capacitors the simulated loss is within 10 % of
   pure conduction loss; the penalty for mismatch is reported.
2. The loss model and the switching simulation agree within 10 % on conduction loss, both directions.
3. Flying-capacitor voltage returns to a third (C1) and two thirds (C2) of the 48 V side after a
   disturbance, in both directions, and stays put at zero current.
4. H beats M at full load at equal inductor volume, or the result says plainly that it does not.

## Change log

- 2026-12-28: first version.
- 2026-12-28, before the results were written up: (1) one fixed core became a sweep of core volume, because
  a single size decides the winner by itself; (2) added R, the 4:1 capacitor converter with small resonant
  inductors, because comparing only the hard-charged version would flatter the hybrid; (3) flying-capacitor
  ripple limited to 2.5 V, because the optimiser otherwise ran to frequencies the loss model does not cover;
  (4) the hybrid's own row uses the board's design values, not a separate optimum.
