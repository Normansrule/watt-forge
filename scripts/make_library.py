"""Regenerate the converter library's generated files (run by `make data`).

Currently: the solar-12v-mppt ngspice netlist at the model's maximum-power-point duty.
"""
from pathlib import Path

from watt_forge import pv
from watt_forge.library import solar_12v as s12

ROOT = Path(__file__).resolve().parents[1]


def main():
    mpp = pv.global_mpp([1000.0, 1000.0], 25.0, s12.panel())
    duty = round(13.0 / mpp["v"], 4)
    out = ROOT / "library" / "solar-12v-mppt" / "sim" / "solar_12v_buck.cir"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(s12.spice_netlist(duty), encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)} (duty {duty})")


if __name__ == "__main__":
    main()
