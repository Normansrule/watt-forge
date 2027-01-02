# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Bidirectional hybrid GaN flagship** (`library/hybrid-dickson-48v-12v-bidir/`): a 3:1 hybrid Dickson converter, 48 V to 12 V, 300 W in either direction, with seven EPC2302 transistors. It has loss models, a switching simulator, ngspice netlists, integer control in Python and C (soft charging, adaptive dead time, flying-capacitor balance, reversal of power flow), STM32G474 firmware, a schematic and a routed board. Simulated and compile-checked only; unbuilt.
- **Comparison of magnetic, capacitive, hybrid and piezoelectric conversion**: the rules were written before any result, and published measurements with their conditions are kept apart from our own estimates. Includes a loss breakdown per topology and a piezoelectric stage model checked against a time-stepped simulation.
- EPC2302 KiCad symbol and land pattern, drawn from the maker's datasheet (`library/common/hardware/lib/`).
- Ten verified references for hybrid, switched-capacitor and piezoelectric converters.

## [0.2.1] - 2026-11-29

Maintenance release. No change to any model, figure or page content.

### Changed
- Desktop: tauri 2.12.1 → 2.12.7 and tauri-build 2.7.1 → 2.7.6 (moved together, `Cargo.lock` rebuilt), serde_json 1.0.151 → 1.0.154. The release workflow and `docs/PUBLISH.md` Block 2 now install tauri-cli pinned to 2.12.4 instead of any `^2`.
- GitHub Actions, still pinned by full commit SHA: setup-node v4.4.0 → v7.0.0, gitleaks-action v2.3.9 → v3.0.0, action-gh-release v2.3.2 → v3.0.3, attest-build-provenance v2.4.0 → v4.2.2, sbom-action v0.20.5 → v0.24.3. The majors move these actions to the Node 24 runtime; none changes an input this repository uses. gitleaks-action v2 no longer runs on GitHub-hosted runners since Node 20 was removed (2026-09-16).
- `requires-python` is now `>=3.11`, matching the lockfile (numpy 2.4 needs 3.11). This fixes the weekly Dependabot pip job, which had failed since 2026-10-16.
- The macOS desktop build runs on `macos-15`; GitHub retired the `macos-14` runner image.
- CI checks every generated file with `make check-generated`, which now includes the flagship spreadsheet, notebook and ngspice netlist.

### Fixed
- `make data` rewrote `loss_model.xlsx` (timestamps) and `loss_model.ipynb` (random cell ids) on every run. Both are now byte-for-byte reproducible.
- `.venv/` and `venv/` are ignored by git and left out of the release ZIP, so a local virtual environment can no longer be committed.
- `docs/PUBLISH.md` Block 2 deletes a stale `.deb` before a local `cargo tauri build`, so it cannot install an older build.

## [0.2.0] - 2026-10-04

### Added
- **Control-algorithm library** (`watt_forge/control/`) with eight maximum power point tracking (MPPT) algorithms: perturb and observe (fixed and variable step), incremental conductance (fixed and variable step), fractional open-circuit voltage, extremum seeking (injected dither; ripple correlation control is the same principle using switching ripple), particle swarm, and global scan-and-track.
- **MPPT benchmark**: closed-loop plant with input-voltage-loop dynamics, sensor noise and 12-bit quantisation. Profiles are compressed EN 50530-style irradiance ramps, cloud edges, partial shading and steady light, scored by dynamic MPPT efficiency (EN 50530 definition) and energy delivered to the battery. Three noise seeds per result.
- **Comparable tuning**: each tracker's two key parameters are chosen by a grid search of 8 to 12 combinations on a separate tuning profile (`scripts/tune_mppt.py`). Grids were re-centred until each winner was bracketed by lower-scoring values (particle swarm's restart threshold across two passes) or sat at a physical floor.
- **Efficiency controls** on the flagship loss model. Adaptive switching frequency and adaptive dead time are online hill climbs limited to realistic measurement resolution and averaged over 20 noise trials. Burst mode accounts for its input-ripple MPPT mismatch, and bypass for pinning the panel at battery voltage. A daily energy waterfall shows where the energy goes.
- **Three-language parity**: JavaScript ports (`docs/js/model/mppt.js`, `effctl.js`) match Python to rounding error, and the C references (`hardware/flagship/control/wf_mppt.c`) match decision for decision.
- **Control lab** page: leaderboard, live races in a Web Worker, a tuning playground, the efficiency-control explorer and a day of sun. The control lesson was rewritten with all eight algorithms, their equations and references.
- 15 new verified references (MPPT, extremum seeking, efficiency control, EN 50530).
- An independent reviewer checked the new figures, equations and claims against the code and data, twice; the corrections it found are included.
- Section sub-navigation for lessons and tools, a structured footer, and self-hosted Inter and JetBrains Mono fonts (OFL). There are still no third-party requests.
- Community files: contributing guide, security policy, code of conduct, citation metadata, issue and pull-request templates.

### Changed
- The site's safety notice is now a one-line strip on every page (still on every page).
- GitHub Actions pins updated to the versions Dependabot proposed (still pinned by full commit SHA).

## [0.1.0] - 2026-10-02

### Added
- Seven lessons, six interactive tools, the flagship hybrid three-level GaN buck-boost reference design (schematic, BOM, loss model, circuit simulation, ngspice cross-check, C controller, Verilog modulator).
- Desktop app (Tauri 2) with a sandboxed ngspice runner, and installers for Linux, Windows and macOS on every release.
- Installable offline web app, signed releases with SBOM, checksums and Sigstore provenance.

[0.2.1]: https://github.com/Normansrule/watt-forge/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Normansrule/watt-forge/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Normansrule/watt-forge/releases/tag/v0.1.0
