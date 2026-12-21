"""Converter library: catalog integrity and the solar-12v-mppt flagship controller."""
import json
from pathlib import Path

import pytest

from watt_forge import pv
from watt_forge.library import catalog, solar_12v as s12

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- catalog
def test_catalog_has_at_least_30_valid_entries():
    entries = catalog.load()
    assert len(entries) >= 30
    assert catalog.validate(entries) == []


def test_catalog_covers_every_requested_family():
    tops = {e["topology"] for e in catalog.load()}
    fams = {e["family"] for e in catalog.load()}
    for t in ("buck", "boost", "inverting_buck_boost", "four_switch_buck_boost", "flyback",
              "llc", "cuk", "sepic"):
        assert t in tops, t
    for f in ("hybrid_switched_capacitor", "piezoelectric", "capacitive", "switched_capacitor"):
        assert f in fams, f
    assert any("GaN" in e["semiconductors"] for e in catalog.load())


def test_flagship_entry_manifest_matches_catalog():
    m = json.loads((ROOT / "library/solar-12v-mppt/manifest.json").read_text())
    e = catalog.by_id("solar-12v-mppt")
    for k in ("topology", "application", "mcu"):
        assert m[k] == e[k]


# ---------------------------------------------------------------- flagship controller
G_FULL = [1000.0, 1000.0]


def _mpp_w(g):
    return pv.global_mpp(g, 25.0, s12.panel())["p"]


def _avg_p(recs):
    return sum(r["p"] for r in recs) / len(recs)


def test_po_converges_to_mpp_from_a_high_voltage_start():
    st = s12.PoState(duty_q15=s12.PoConfig().duty_min_q15)          # start near Voc
    recs = s12.run([G_FULL] * 300, st=st)
    assert _avg_p(recs[-60:]) >= 0.98 * _mpp_w(G_FULL)


def test_po_tracks_an_irradiance_drop():
    g_low = [400.0, 400.0]
    recs = s12.run([G_FULL] * 150 + [g_low] * 200)
    assert _avg_p(recs[-60:]) >= 0.97 * _mpp_w(g_low)


def test_po_survives_adc_noise():
    recs = s12.run([G_FULL] * 300, bench=s12.Bench(noise_lsb=2.0))
    assert _avg_p(recs[-100:]) >= 0.96 * _mpp_w(G_FULL)


def test_po_stays_inside_duty_limits_and_integer():
    cfg = s12.PoConfig()
    for start in (cfg.duty_min_q15, cfg.duty_max_q15):
        for r in s12.run([G_FULL] * 120 + [[150.0, 150.0]] * 120, st=s12.PoState(duty_q15=start)):
            assert isinstance(r["duty_q15"], int)
            assert cfg.duty_min_q15 <= r["duty_q15"] <= cfg.duty_max_q15


def test_po_is_deterministic():
    a = s12.run([G_FULL] * 80, bench=s12.Bench(noise_lsb=2.0))
    b = s12.run([G_FULL] * 80, bench=s12.Bench(noise_lsb=2.0))
    assert [r["duty_q15"] for r in a] == [r["duty_q15"] for r in b]
