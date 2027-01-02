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


# ---------------------------------------------------------------- charge stages
import dataclasses  # noqa: E402
import random  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from watt_forge import spice  # noqa: E402
from watt_forge.library import charge as C  # noqa: E402

FW = ROOT / "library/solar-12v-mppt/firmware"
AGM, LFP = C.LEAD_ACID_AGM, C.LIFEPO4_4S


def _po_written() -> bool:
    try:
        s12.po_step(s12.PoState(), 1000, 1000, s12.PoConfig())
        return True
    except NotImplementedError:
        return False


needs_po = pytest.mark.skipif(not _po_written(), reason="waiting for Alek's po_step")


@pytest.mark.parametrize("a,b", [(7, 2), (-7, 2), (7, -2), (-7, -2), (-18, 10), (0, 3)])
def test_tdiv_truncates_like_c(a, b):
    assert C._tdiv(a, b) == int(a / b)


def test_temperature_compensation_lowers_lead_acid_target_when_hot():
    assert C.target_mv(AGM, C.BULK, 250) == 14400
    assert C.target_mv(AGM, C.BULK, 400) == 14400 - 18 * 15
    assert C.target_mv(AGM, C.FLOAT, 0) == 13600 + 18 * 25
    assert C.target_mv(AGM, C.BULK, 900) == C.target_mv(AGM, C.BULK, 500)   # clamped at 50 C
    assert C.target_mv(LFP, C.BULK, 400) == 14200


def test_bulk_absorb_float_rebulk():
    cs = C.ChargeState()
    assert C.charge_step(cs, AGM, 13000, 7000, 250) == 14400 and cs.state == C.BULK
    C.charge_step(cs, AGM, 14400, 7000, 250)
    assert cs.state == C.ABSORB
    for _ in range(AGM.tail_ticks - 1):
        C.charge_step(cs, AGM, 14400, 900, 250)
    assert cs.state == C.ABSORB
    C.charge_step(cs, AGM, 14400, 1100, 250)                 # a current spike restarts the count
    for _ in range(AGM.tail_ticks):
        tgt = C.charge_step(cs, AGM, 14400, 900, 250)
    assert cs.state == C.FLOAT and tgt == 13600
    for _ in range(AGM.rebulk_ticks):
        C.charge_step(cs, AGM, 12600, 0, 250)
    assert cs.state == C.BULK


def test_absorption_time_limit():
    p = dataclasses.replace(AGM, absorb_max_ticks=50)
    cs = C.ChargeState(state=C.ABSORB)
    for _ in range(50):
        C.charge_step(cs, p, 14400, 5000, 250)
    assert cs.state == C.FLOAT


def test_lifepo4_will_not_charge_below_freezing_and_resumes_with_hysteresis():
    cs = C.ChargeState(state=C.ABSORB, ticks=10)
    assert C.charge_step(cs, LFP, 13300, 3000, -5) == 0 and cs.state == C.INHIBIT
    assert C.charge_step(cs, LFP, 13300, 0, 10) == 0           # inside the 2 C hysteresis
    assert C.charge_step(cs, LFP, 13300, 0, 25) > 0 and cs.state == C.ABSORB


def test_over_voltage_stops_charging():
    cs = C.ChargeState()
    assert C.charge_step(cs, AGM, 15600, 0, 250) == 0 and cs.state == C.INHIBIT
    assert C.charge_step(cs, AGM, 14500, 0, 250) == 0           # stays off until below absorption
    assert C.charge_step(cs, AGM, 13000, 0, 250) == 14400


# ---------------------------------------------------------------- control tick (paths that need no po_step)
def _adc(v, fs):
    return s12.to_adc(v, fs)


def test_tick_sleeps_without_sun_and_stops_on_inhibit():
    cfg, c = s12.CtrlConfig(), s12.Ctrl()
    vb = _adc(12.5, s12.VB_FULL_SCALE)
    assert s12.tick(c, _adc(13.0, s12.V_FULL_SCALE), 0, vb, 0, 250, cfg) == s12.SLEEP
    assert s12.tick(c, _adc(20.0, s12.V_FULL_SCALE), 0, vb, 0, 700, cfg) == s12.OFF   # 70 C


def test_tick_backs_off_when_battery_is_at_its_limit():
    cfg, c = s12.CtrlConfig(), s12.Ctrl()
    vb = _adc(14.6, s12.VB_FULL_SCALE)
    assert s12.tick(c, _adc(21.0, s12.V_FULL_SCALE), 100, vb, 100, 250, cfg) == s12.RUN
    assert c.limiting == 1 and c.po.duty_q15 == cfg.po.duty_min_q15 and c.po.p_prev == -1


@needs_po
def test_charger_runs_bulk_absorb_float_on_a_small_battery():
    prof = dataclasses.replace(AGM, tail_ticks=30)
    batt = s12.Battery(capacity_ah=0.2, soc=0.6)                     # tiny, to compress hours
    recs = s12.run_charger([G_FULL] * 12000, batt, cfg=s12.CtrlConfig(profile=prof))
    states = [r["state"] for r in recs]
    assert C.ABSORB in states and states[-1] == C.FLOAT
    assert max(r["vbat"] for r in recs) <= 14.4 + 0.05             # limiter holds the target


# ---------------------------------------------------------------- NTC
def test_ntc_table_within_half_a_degree_from_minus_20_to_60_c():
    for code in range(0, s12.ADC_MAX + 1):
        t = s12.ntc_celsius(code)
        if -20.0 <= t <= 60.0:
            assert abs(s12.ntc_dc(code) / 10.0 - t) < 0.5, code


# ---------------------------------------------------------------- C == Python
@pytest.fixture(scope="module")
def host(tmp_path_factory):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not installed")
    exe = tmp_path_factory.mktemp("s12") / "s12_host"
    subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion",
                    "-I", str(FW / "core"), "-o", str(exe), *map(str, sorted((FW / "core").glob("*.c"))),
                    str(FW / "host/s12_host.c")], check=True)
    return exe


def _host(exe, *args, stdin=""):
    r = subprocess.run([str(exe), *args], input=stdin, capture_output=True, text=True)
    return r.returncode, [list(map(int, ln.split())) for ln in r.stdout.splitlines()]


def test_c_profiles_match_python(host):
    rc, rows = _host(host, "profiles")
    for row, p in zip(rows, (AGM, LFP)):
        assert row == [getattr(p, f.name) for f in dataclasses.fields(p) if f.name != "key"]


def test_c_ntc_matches_python_on_every_code(host):
    rc, rows = _host(host, "ntc")
    assert [r[0] for r in rows] == [s12.ntc_dc(c) for c in range(s12.ADC_MAX + 1)]


@pytest.mark.parametrize("prof,key", [(AGM, "agm"), (LFP, "lfp")])
def test_c_charge_stages_match_python(host, prof, key):
    rng = random.Random(7)
    seq = [(12500 + 2 * k, 6000, 250) for k in range(1000)]           # bulk up to absorption
    seq += [(prof.absorb_mv, 500, 250)] * (prof.tail_ticks + 5)       # tail current -> float
    seq += [(12000, 0, 250)] * (prof.rebulk_ticks + 5)                # deep discharge -> bulk
    seq += [(13000, 3000, t) for t in (-250, -5, 5, 25, 250, 460, 520, 470, 250)]
    seq += [(15600, 0, 250), (14500, 0, 250), (13000, 0, 250)]        # over-voltage and recovery
    v = 12500
    for k in range(6000):                                             # then wander
        v = min(16000, max(11500, v + rng.randint(-60, 70)))
        t = rng.choice([-250, -5, 5, 25, 250, 440, 460, 520]) if k % 97 == 0 else 250
        seq.append((v, rng.choice([200, 900, 2400, 6000]), t))
    rc, rows = _host(host, "charge", key, stdin="".join(f"{a} {b} {c}\n" for a, b, c in seq))
    cs = C.ChargeState()
    for (vv, ii, tt), row in zip(seq, rows):
        tgt = C.charge_step(cs, prof, vv, ii, tt)
        assert row == [tgt, cs.state, cs.ticks, cs.count, cs.prev]
    assert len(rows) == len(seq)
    assert {r[1] for r in rows} == {0, 1, 2, 3}


def test_c_po_step_is_still_waiting_for_the_python_one(host):
    rc, _ = _host(host, "tick", "agm", stdin=f"{_adc(20.0, 33.0)} 2000 {_adc(12.8, 20.0)} 2000 250\n")
    if _po_written():
        assert rc == 0, "Python po_step exists: port it to firmware/core/s12_po.c"
    else:
        assert rc == 3


# ---------------------------------------------------------------- ngspice
def test_netlist_is_fresh_and_passes_the_guard():
    path = ROOT / "library/solar-12v-mppt/sim/solar_12v_buck.cir"
    text = path.read_text()
    duty = float(text.split("duty=")[1].split()[0])
    assert text == s12.spice_netlist(duty)
    spice.check_netlist(text)


def test_ngspice_panel_matches_python_model():
    if not spice.ngspice_available():
        pytest.skip("ngspice not installed")
    text = (ROOT / "library/solar-12v-mppt/sim/solar_12v_buck.cir").read_text()
    r = spice.run(text)
    p_model = r["vpv"] * pv.panel_current(r["vpv"], G_FULL, 25.0, s12.panel())
    assert r["ppv"] == pytest.approx(p_model, rel=0.005)
    assert 0.0 < r["pbat"] < r["ppv"]


# ---------------------------------------------------------------- wave 1
from watt_forge.library import wave1  # noqa: E402

WAVE1 = [e["id"] for e in catalog.load() if e["wave"] == 1]


def test_every_wave1_entry_has_a_manifest_and_model():
    assert len(WAVE1) == 10
    for cid in WAVE1:
        m = json.loads((ROOT / "library" / cid / "manifest.json").read_text())
        assert m["id"] == cid and m["topology"] == catalog.by_id(cid)["topology"]
        assert cid in wave1.SPECS or cid in wave1.EXISTING or cid in wave1.SC_SPEC


@pytest.mark.parametrize("cid", sorted(wave1.SPECS))
def test_wave1_netlist_is_fresh_and_guarded(cid):
    text = (ROOT / "library" / cid / "sim" / f"{cid}.cir").read_text()
    assert text == wave1.spice_netlist(cid)
    spice.check_netlist(text)
    d = wave1.design(cid)
    assert 0.5 < d["eta"] < 1.0 and d["ccm"]


@pytest.mark.parametrize("cid", sorted(wave1.SPECS))
def test_wave1_switching_simulation_matches_the_designer(cid):
    if not spice.ngspice_available():
        pytest.skip("ngspice not installed")
    r = spice.run(wave1.spice_netlist(cid))
    # series-capacitor buck: the buck-based designer misses one switch's extra conduction (see wave2.NOTES)
    tol = 0.02 if wave1.SPECS[cid]["topology"] == "series_cap_buck" else 0.01
    assert r["vout"] == pytest.approx(wave1.expected_vout(cid), rel=tol)


def test_charge_pump_point():
    cp = wave1.charge_pump()
    assert cp["vout"] < 4.5 and 0.9 < cp["eta_intrinsic"] < 1.0


# ---------------------------------------------------------------- flagship hardware
def _refs(text):
    import re
    return set(re.findall(r'\(property "Reference" "([A-Z]+[0-9]+)"', text))


def test_hardware_files_carry_every_part_of_circuit_py():
    import importlib.util
    hw = ROOT / "library/solar-12v-mppt/hardware"
    spec = importlib.util.spec_from_file_location("s12_circuit", hw / "circuit.py")
    circuit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(circuit)
    want = {p[0] for p in circuit.PARTS}
    assert want <= _refs((hw / "solar-12v-mppt.kicad_sch").read_text())
    assert want == _refs((hw / "solar-12v-mppt.kicad_pcb").read_text()) - {""}
    assert (hw / "BOM.csv").read_text() == circuit.bom_csv()


# ---------------------------------------------------------------- wave 1 control loops
from watt_forge.library import loop  # noqa: E402

from watt_forge.library import cascade, wave2  # noqa: E402

LOOP_IDS = sorted(set(wave1.SPECS) - wave2.CASCADE - wave2.NO_LOOP)
CASCADE_IDS = sorted(wave2.CASCADE)
_TUNED = {}


def _tuned(cid):
    if cid not in _TUNED:
        t = loop.tune(cid)
        _TUNED[cid] = (t, loop.config(cid, t))
    return _TUNED[cid]


@pytest.mark.parametrize("cid", LOOP_IDS)
def test_loop_margins_hold_at_every_corner(cid):
    t, _ = _tuned(cid)
    for c in t["corners"]:
        assert c["pm"] >= 44.5 and c["gm_db"] >= 5.9, c


@pytest.mark.parametrize("cid", LOOP_IDS)
def test_loop_closed_loop_simulation(cid):
    _, cfg = _tuned(cid)
    m = loop.metrics(loop.simulate(cid, cfg))
    assert not m["fault"]
    assert abs(m["final_err_pct"]) < 0.5
    assert m["startup_overshoot_pct"] < 2.0
    assert m["load_step_dip_pct"] > -8.0
    assert m["line_ramp_peak_pct"] < 12.0


@pytest.mark.parametrize("cid", LOOP_IDS)
def test_loop_config_header_is_fresh(cid):
    t, cfg = _tuned(cid)
    assert (ROOT / "library" / cid / "firmware" / "wf_config.h").read_text() == loop.c_header(cid, cfg, t)


def test_loop_step_anti_windup_and_latch():
    cfg = loop.LoopCfg(k0=4096, k1=0, k2=0, ref=2000, ref_step=10, duty_min=100, duty_max=30000, ovp=2300)
    st = loop.LoopState()
    for _ in range(5000):                       # output stuck low: duty pins at the limit, no windup
        d = loop.step(cfg, st, 0)
    assert d == 30000 and st.u == 30000 << loop.KI_SHIFT
    assert loop.step(cfg, st, 2400) == 0 and st.fault and loop.step(cfg, st, 1000) == 0


def _loop_host(tmp_path):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not installed")
    src = ROOT / "library/common/firmware"
    exe = tmp_path / "wf_loop_host"
    subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion", f"-I{src}",
                    "-o", str(exe), str(src / "wf_loop.c"), str(src / "host/wf_loop_host.c")], check=True)
    return exe


@pytest.mark.parametrize("cid", LOOP_IDS)
def test_loop_c_matches_python(cid, tmp_path):
    import random
    exe = _loop_host(tmp_path)
    _, cfg = _tuned(cid)
    rng = random.Random(cid)
    k = loop.counts_per_unit(loop.plant(cid))
    meas = [int(v * k + 0.5) for _, v, _ in loop.simulate(cid, cfg, t_end=0.025)[ "trace"]][:3000]
    meas += [rng.randint(0, 4095) for _ in range(500)] + [rng.randint(cfg.ref - 40, cfg.ref + 40) for _ in range(500)]
    st = loop.LoopState()
    want = []
    for m in meas:
        d = loop.step(cfg, st, m)
        want.append(f"{d} {st.fault}")
    args = [str(v) for v in (cfg.k0, cfg.k1, cfg.k2, cfg.ref, cfg.ref_step, cfg.duty_min, cfg.duty_max, cfg.ovp)]
    r = subprocess.run([str(exe), *args], input="\n".join(map(str, meas)) + "\n", capture_output=True, text=True)
    assert r.stdout.split("\n")[:-1] == want


# ---------------------------------------------------------------- wave 1 boards
WAVE1_BOARDS = sorted(p.parent.parent.name for p in (ROOT / "library").glob("*/hardware/circuit.py")
                      if p.parent.parent.name != "solar-12v-mppt")


def _common_hw():
    import importlib.util
    import sys
    sys.path.insert(0, str(ROOT / "library/common/hardware"))
    spec = importlib.util.spec_from_file_location("wf_schematic", ROOT / "library/common/hardware/schematic.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("cid", WAVE1_BOARDS)
def test_wave1_board_files_carry_every_part(cid):
    sch = _common_hw()
    hw = ROOT / "library" / cid / "hardware"
    circuit = sch.load(hw)
    want = {p[0] for p in circuit.PARTS}
    assert len(want) == len(circuit.PARTS)                       # no duplicate references
    assert want <= _refs((hw / f"{cid}.kicad_sch").read_text())
    assert want == _refs((hw / f"{cid}.kicad_pcb").read_text()) - {""}
    assert (hw / "BOM.csv").read_text() == sch.bom_csv(circuit.PARTS)
    m = json.loads((ROOT / "library" / cid / "manifest.json").read_text())
    assert m["artifacts"]["layout"]["status"] == "drawn"


def test_wave1_board_sense_scales_match_the_loop():
    """The divider or amplifier on each board must give the full scale loop.py assumes (within 1.2 %)."""
    def val(s):
        s = s.split()[0]
        for k, mult in (("k", 1e3), ("R", 1.0)):
            if k in s:
                a, b = s.split(k)
                return float(f"{a or 0}.{b or 0}") * mult
        return float(s)
    sch = _common_hw()
    for cid, top, bot, kind in [("auto-led-sepic", "R5", "R6", "div"), ("cuk-low-noise-5v", "R5", "R6", "inv"),
                                ("neg-rail-12v", "R5", "R6", "inv"), ("vrm-4ph-12v-1v", "R5", "R6", "noninv"),
                                ("bidir-48v-12v-auto", "R5", "R6", "div"), ("gan-48v-12v-bus", "R5", "R6", "div")]:
        parts = {p[0]: p for p in sch.load(ROOT / "library" / cid / "hardware").PARTS}
        a, b = val(parts[top][2]), val(parts[bot][2])
        fs = {"div": 3.3 * (a + b) / b, "inv": 3.3 * a / b, "noninv": 3.3 / (1 + a / b)}[kind]
        assert fs == pytest.approx(loop.plant(cid).fs_y, rel=0.012), cid


# ---------------------------------------------------------------- cascaded loops (outer voltage, inner current)
_CASC = {}


def _casc(cid):
    if cid not in _CASC:
        t = cascade.tune(cid)
        _CASC[cid] = (t, cascade.config(cid, t))
    return _CASC[cid]


@pytest.mark.parametrize("cid", CASCADE_IDS)
def test_cascade_margins(cid):
    t, _ = _casc(cid)
    for k in ("inner", "outer"):
        assert t[k]["pm"] >= 44.5 and t[k]["gm_db"] >= 5.9, (k, t[k])
    assert t["inner"]["f_cross"] > t["outer"]["f_cross"]     # the inner loop is the faster one


@pytest.mark.parametrize("cid", CASCADE_IDS)
def test_cascade_closed_loop_simulation(cid):
    _, cfg = _casc(cid)
    m = loop.metrics(cascade.simulate(cid, cfg))
    assert not m["fault"]
    assert abs(m["final_err_pct"]) < 0.5
    assert m["startup_overshoot_pct"] < 2.0
    assert m["load_step_dip_pct"] > -8.0
    assert m["line_ramp_peak_pct"] < 12.0


@pytest.mark.parametrize("cid", CASCADE_IDS)
def test_cascade_beats_the_voltage_loop_on_the_line_ramp(cid):
    """The reason for the cascade: the single voltage loop trips its latch on the input ramp."""
    m = loop.metrics(loop.simulate(cid, loop.config(cid)))
    assert m["fault"]


@pytest.mark.parametrize("cid", CASCADE_IDS)
def test_cascade_config_header_is_fresh(cid):
    t, cfg = _casc(cid)
    assert (ROOT / "library" / cid / "firmware" / "wf_config.h").read_text() == cascade.c_header(cid, cfg, t)


def test_cascade_current_latch():
    o = loop.LoopCfg(k0=4096, k1=0, k2=0, ref=2000, ref_step=2000, duty_min=0, duty_max=20000, ovp=2300)
    cfg = cascade.CascadeCfg(o, cascade.CurCfg(k0=4096, k1=0, k2=0, duty_min=100, duty_max=30000, ocp=3000))
    st = cascade.CascadeState()
    assert cascade.step(cfg, st, 1000, 100) > 0
    assert cascade.step(cfg, st, 1000, 3100) == 0 and st.fault and cascade.step(cfg, st, 1000, 0) == 0


@pytest.mark.parametrize("cid", CASCADE_IDS)
def test_cascade_c_matches_python(cid, tmp_path):
    import random
    if shutil.which("gcc") is None:
        pytest.skip("gcc not installed")
    src = ROOT / "library/common/firmware"
    exe = tmp_path / "wf_cascade_host"
    subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion", f"-I{src}", "-o", str(exe),
                    str(src / "wf_cascade.c"), str(src / "wf_loop.c"), str(src / "host/wf_cascade_host.c")], check=True)
    _, cfg = _casc(cid)
    rng = random.Random(cid)
    meas = cascade.simulate(cid, cfg, t_end=0.025)["meas"][:3000]
    meas += [(rng.randint(0, 4095), rng.randint(0, 3000)) for _ in range(500)]
    st = cascade.CascadeState()
    want = []
    for mv, mi in meas:
        d = cascade.step(cfg, st, mv, mi)
        want.append(f"{d} {st.fault}")
    o, i = cfg.outer, cfg.inner
    args = [str(v) for v in (o.k0, o.k1, o.k2, o.ref, o.ref_step, o.duty_min, o.duty_max, o.ovp,
                             i.k0, i.k1, i.k2, i.duty_min, i.duty_max, i.ocp)]
    r = subprocess.run([str(exe), *args], input="".join(f"{a} {b}\n" for a, b in meas), capture_output=True, text=True)
    assert r.stdout.split("\n")[:-1] == want


# ---------------------------------------------------------------- 2:1 charge pump, direct charging
from watt_forge.library import cp_direct  # noqa: E402


def test_cp_direct_charges_in_cc_then_hands_off():
    c = cp_direct.Cfg()
    r = cp_direct.simulate(c)
    tr = r["trace"]
    assert r["mode"] == cp_direct.DONE and r["soc"] > 0.85
    cc = [x for x in tr if x[4] == cp_direct.CC and x[0] > 5]
    assert all(abs(x[2] - c.i_set_ma) < 150 for x in cc)                 # within about one PPS step
    assert max(x[1] for x in tr) < c.v_cv_mv + 20 < c.ovp_mv
    assert all(x[3] % cp_direct.PPS_STEP_MV == 0 for x in tr)


def test_cp_direct_latches():
    c = cp_direct.Cfg()
    st = cp_direct.State()
    assert cp_direct.step(c, st, 3700, 0) > 0
    assert cp_direct.step(c, st, 3700, c.ocp_ma + 1) == 0 and st.mode == cp_direct.FAULT
    assert cp_direct.step(c, st, 3700, 0) == 0
    st = cp_direct.State()
    cp_direct.step(c, st, 3700, 0)
    assert cp_direct.step(c, st, c.ovp_mv + 1, 0) == 0 and st.mode == cp_direct.FAULT


def test_cp_direct_config_header_is_fresh():
    p = ROOT / "library/phone-charge-pump-2to1/firmware/cp_config.h"
    assert p.read_text() == cp_direct.c_header()


def test_cp_direct_c_matches_python(tmp_path):
    import random
    if shutil.which("gcc") is None:
        pytest.skip("gcc not installed")
    src = ROOT / "library/phone-charge-pump-2to1/firmware"
    exe = tmp_path / "cp_host"
    subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion", f"-I{src / 'core'}", "-o", str(exe),
                    str(src / "core/cp_direct.c"), str(src / "host/cp_host.c")], check=True)
    c = cp_direct.Cfg()
    rng = random.Random(7)
    runs = [[(x[1], x[2]) for x in cp_direct.simulate(c)["trace"]][:4000],
            [(rng.randint(3000, 4400), rng.randint(-500, 7000)) for _ in range(300)],
            [(rng.randint(3500, 4300), rng.randint(0, 6000)) for _ in range(300)]]
    args = [str(getattr(c, k)) for k in c.__dataclass_fields__]
    for meas in runs:
        st = cp_direct.State()
        want = []
        for v, i in meas:
            want.append(f"{cp_direct.step(c, st, v, i)} {st.mode}")
        r = subprocess.run([str(exe), *args], input="".join(f"{v} {i}\n" for v, i in meas),
                           capture_output=True, text=True)
        assert r.stdout.split("\n")[:-1] == want


# ---------------------------------------------------------------- switched-capacitor entries
from watt_forge.library import sc_models  # noqa: E402

SC_NETS = {"dickson-bias-15v": sc_models.dickson_netlist, "ladder-cell-balancer":
           lambda: sc_models.ladder_netlist([3.70, 3.75, 3.70, 3.70]), "resc-54v-13v5-dcx": sc_models.resc_netlist}


@pytest.mark.parametrize("cid", sorted(SC_NETS))
def test_sc_netlist_is_fresh_and_guarded(cid):
    text = (ROOT / "library" / cid / "sim" / f"{cid}.cir").read_text()
    assert text == SC_NETS[cid]()
    spice.check_netlist(text)


def test_sc_dickson_regulates_and_matches_ngspice():
    s, p = sc_models.DICKSON, sc_models.dickson_point()
    assert p["f_range"][0] and p["f_range"][1]                     # 15 V reachable over 3.0-3.6 V
    if not spice.ngspice_available():
        pytest.skip("ngspice not installed")
    r = spice.run(sc_models.dickson_netlist())
    drop_model = s["n"] * s["vin"] - s["vout"]
    assert (s["n"] * s["vin"] - r["vout"]) == pytest.approx(drop_model, rel=0.05)


def test_sc_ladder_matches_ngspice_and_balances():
    v = [3.70, 3.75, 3.70, 3.70]
    lb = sc_models.ladder_balance(v)
    assert lb["trace"][-1][1] < 0.002 and abs(sum(lb["v"]) - sum(v)) < 1e-6     # charge moved, not burned
    if not spice.ngspice_available():
        pytest.skip("ngspice not installed")
    r = spice.run(sc_models.ladder_netlist(v))
    req = sc_models.ladder_r_eq()
    for k in range(3):                 # the SSL/FSL blend is an approximation: within 15 %
        want = (v[k + 1] - v[k]) / req
        assert r[f"i{k + 1}"] == pytest.approx(want, rel=0.15, abs=1e-6)


def test_sc_resc_matches_ngspice():
    p = sc_models.resc_point()
    assert p["r_out"] < p["r_out_hard_switched"] / 4
    if not spice.ngspice_available():
        pytest.skip("ngspice not installed")
    r = spice.run(sc_models.resc_netlist(), timeout_s=300)
    v = sc_models.RESC["vin"] / 4
    assert (v - r["vout"]) == pytest.approx(v - p["vout"], rel=0.10)


# ---------------------------------------------------------------- switched-capacitor control
from watt_forge.library import sc_control  # noqa: E402


def test_dickson_loop_regulates():
    s = sc_models.DICKSON
    r = sc_control.dickson_simulate()
    assert not r["fault"]

    def w(a, b):
        return [v for t, v, _, _ in r["trace"] if a <= t < b]
    assert abs(sum(w(0.39, 0.4)) / len(w(0.39, 0.4)) / s["vout"] - 1) < 0.005
    assert max(w(0, 0.15)) < 1.03 * s["vout"]
    assert min(w(0.15, 0.25)) > 0.93 * s["vout"] and min(w(0.25, 0.4)) > 0.93 * s["vout"]


def test_sc_control_headers_are_fresh():
    assert (ROOT / "library/dickson-bias-15v/firmware/dk_config.h").read_text() == sc_control.dickson_c_header()
    assert (ROOT / "library/ladder-cell-balancer/firmware/lb_config.h").read_text() == sc_control.ladder_c_header()


def test_ladder_enable_hysteresis_and_limits():
    c = sc_control.LadderCfg()
    assert sc_control.ladder_step(c, 0, [3700, 3730, 3700, 3700]) == 1
    assert sc_control.ladder_step(c, 1, [3700, 3710, 3700, 3700]) == 1        # inside the band: keep
    assert sc_control.ladder_step(c, 0, [3700, 3710, 3700, 3700]) == 0
    assert sc_control.ladder_step(c, 1, [3700, 3703, 3700, 3700]) == 0
    assert sc_control.ladder_step(c, 1, [2700, 3730, 3700, 3700]) == 0        # a cell out of range


def _sc_host(tmp_path, folder, name):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not installed")
    src = ROOT / "library" / folder / "firmware"
    exe = tmp_path / name
    subprocess.run(["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion", f"-I{src / 'core'}", "-o",
                    str(exe), *[str(p) for p in (src / "core").glob("*.c")], str(src / "host" / f"{name}.c")], check=True)
    return exe


def test_dickson_loop_c_matches_python(tmp_path):
    import random
    exe = _sc_host(tmp_path, "dickson-bias-15v", "dk_host")
    c = sc_control.dickson_cfg()
    rng = random.Random(3)
    meas = [m for _, _, _, m in sc_control.dickson_simulate(c)["trace"]][:400]
    meas += [rng.randint(0, 3700) for _ in range(300)] + [rng.randint(3000, 4095) for _ in range(50)]
    st = sc_control.DicksonState()
    want = []
    for m in meas:
        want.append(f"{sc_control.dickson_step(c, st, m)} {st.fault}")
    args = [str(getattr(c, k)) for k in c.__dataclass_fields__]
    r = subprocess.run([str(exe), *args], input="\n".join(map(str, meas)) + "\n", capture_output=True, text=True)
    assert r.stdout.split("\n")[:-1] == want


def test_ladder_enable_c_matches_python(tmp_path):
    import random
    exe = _sc_host(tmp_path, "ladder-cell-balancer", "lb_host")
    c = sc_control.LadderCfg()
    rng = random.Random(4)
    rows = [[rng.randint(3650, 3760) for _ in range(4)] for _ in range(500)]
    rows += [[rng.randint(2600, 4400) for _ in range(4)] for _ in range(200)]
    en, want = 0, []
    for v in rows:
        en = sc_control.ladder_step(c, en, v)
        want.append(str(en))
    args = [str(getattr(c, k)) for k in c.__dataclass_fields__]
    r = subprocess.run([str(exe), *args], input="".join(" ".join(map(str, v)) + "\n" for v in rows),
                       capture_output=True, text=True)
    assert r.stdout.split("\n")[:-1] == want


# ---------------------------------------------------------------- STM32G474 hardware layer
G474_IDS = sorted(p.parent.parent.parent.parent.name for p in (ROOT / "library").glob("*/firmware/hal/stm32g474/board.h")
                  if p.parent.parent.parent.parent.name != "solar-12v-mppt")


def test_g474_layer_covers_every_stm32_board():
    boards = {b for b in WAVE1_BOARDS if catalog.by_id(b)["mcu"] == "stm32g474"}
    assert boards and boards <= set(G474_IDS)


@pytest.mark.parametrize("cid", G474_IDS)
def test_g474_board_h_matches_design_loop_and_board(cid):
    import re
    h = (ROOT / "library" / cid / "firmware/hal/stm32g474/board.h").read_text()
    val = {k: int(v) for k, v in re.findall(r"#define (WF_\w+)\s+(\d+)u", h)}
    cfg = (ROOT / "library" / cid / "firmware/wf_config.h").read_text()
    tick = int(re.search(r"WF_TICK_PERIODS (\d+)u", cfg).group(1))
    fs = wave1.SPECS[cid]["fs"]
    assert val["WF_PWM_HZ"] == fs and tick == loop.tick_periods(cid)
    assert fs / tick == pytest.approx(loop.f_ctrl(cid)) and loop.f_ctrl(cid) <= loop.F_CTRL_BY_MCU["stm32g474"]
    assert val["WF_PHASES"] == wave1.SPECS[cid].get("phases", 1)
    assert 170e6 * 32 / fs == int(170e6 * 32 / fs)            # whole HRTIM period counts
    # every PWM net named in board.h is on the power board's controller header, and so is the sense net
    sch = _common_hw()
    nets = {n for p in sch.load(ROOT / "library" / cid / "hardware").PARTS if p[2] == "TO MCU" for n in p[4].values()}
    named = set(re.findall(r"\*\s+(\w+): P[A-C]\d+", h)) - {"LD2"}
    assert named <= nets, named - nets
    assert ("PWM_L" in nets or "PWML1" in nets) == bool(val["WF_COMPLEMENTARY"])


@pytest.mark.parametrize("cid", G474_IDS)
def test_g474_image_compiles(cid):
    if shutil.which("arm-none-eabi-gcc") is None or not (ROOT / "library/solar-12v-mppt/firmware/.cache/cmsis/.ok").exists():
        pytest.skip("arm-none-eabi-gcc or the CMSIS headers not present")
    subprocess.run(["make", "-s", "-C", str(ROOT / "library" / cid / "firmware")], check=True, capture_output=True)
