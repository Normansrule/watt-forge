"""Bidirectional hybrid Dickson flagship: loss models, simulations, controller, C port, comparison data.

`balance_step` is left for Alek. The tests at the end describe what it has to do; they are expected to
fail with NotImplementedError until it is written, and start passing by themselves after that."""
import json
import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from watt_forge import spice
from watt_forge.library import hd_control as hc, hybrid_dickson as hd, piezo

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "library" / "hybrid-dickson-48v-12v-bidir"
FW = DIR / "firmware"
R = json.loads((DIR / "results.json").read_text())
BOTH = pytest.mark.parametrize("i", [25.0, -25.0], ids=["step-down", "step-up"])


def _conduction(i):
    """The loss model's resistive part at a signed current (inductor and 12 V capacitor excluded)."""
    out, info = hd._h_losses(hd.SPEC, i, hd.SPEC["vh"])
    return out["Switch conduction"] + out["Capacitors"] - hd.SPEC["esr"] * info["ripple"] ** 2 / 12


# ---------------------------------------------------------------- power stage
@BOTH
def test_soft_charging_loss_is_conduction_only(i):
    r = hd.run_open(i)
    assert r["p_loss"] == pytest.approx(r["p_res"], rel=0.01)              # nothing is lost outside the resistances
    assert r["p_res"] == pytest.approx(_conduction(r["i"]), rel=0.03)


def test_capacitor_mismatch_costs_loss():
    assert hd.run_open(25.0, c2=0.6 * hd.SPEC["c_fly"])["p_res"] > 1.2 * hd.run_open(25.0)["p_res"]


@BOTH
def test_ngspice_agrees_with_the_loss_model(i):
    if not spice.ngspice_available():
        pytest.skip("ngspice not installed")
    m = spice.run(hd.netlist(i), timeout_s=180)
    loss = m["ph"] - m["pl"]
    assert m["il"] == pytest.approx(i, abs=1.0)
    assert loss == pytest.approx(_conduction(m["il"]), rel=0.10)
    assert m["v2"] == pytest.approx(32.0, abs=0.3)


def test_soft_edge_changes_sides_with_the_power_direction():
    down, up = hd.point("H", 1.0, 1), hd.point("H", 1.0, -1)
    assert (down["zvs_rise"], down["zvs_fall"]) == (False, True)
    assert (up["zvs_rise"], up["zvs_fall"]) == (True, False)
    light = hd.point("H", 0.05, 1)
    assert light["zvs_fall"]


def test_netlists_are_fresh_and_guarded():
    for name, i, kw in (("step-down", 25.0, {}), ("step-up", -25.0, {}), ("edges", 25.0, dict(coss=True, dead=12e-9))):
        text = (DIR / "sim" / f"{DIR.name}-{name}.cir").read_text()
        assert text == hd.netlist(i, **kw)
        assert spice.check_netlist(text) == []


def test_trim_between_the_a_pulses_works_at_every_current():
    a_vs_a = [hd.trim_effect(i, (0.01, -0.01, 0.0)) for i in (28.0, 0.0, -28.0)]
    assert max(a_vs_a) < 1.05 * min(a_vs_a) and min(a_vs_a) > 0
    a_vs_b = [hd.trim_effect(i, (0.01, 0.01, -0.02)) for i in (28.0, -28.0)]
    assert a_vs_b[0] > 0 > a_vs_b[1]                                       # why the obvious trim was dropped


# ---------------------------------------------------------------- piezoelectric stage
@pytest.mark.parametrize("vin,vout,i_l", [(275, 150, 0.2), (275, 150, 0.25), (275, 100, 0.3), (48, 12, 0.05)])
def test_piezo_formula_matches_the_time_stepped_resonator(vin, vout, i_l):
    s = piezo.simulate(vin, vout, i_l)
    assert s["pin"] == pytest.approx(s["pout"] + s["loss"], rel=0.002)
    assert piezo.f_series() < s["f"] < piezo.f_parallel()                 # the inductive region
    assert piezo.point(vin, vout, s["pout"], s["f"])["loss"] == pytest.approx(s["loss"], rel=0.05)


def test_piezo_ceiling_is_above_the_measured_point():
    p = piezo.PAPER
    assert piezo.point(p["vin"], p["vout"], p["pout"], p["f"])["eta"] > p["eta_measured"]


# ---------------------------------------------------------------- comparison data
def test_measured_rows_follow_the_framework():
    refs = {r["id"]: r for r in json.loads((ROOT / "data/references.json").read_text())["references"]}
    for r in json.loads((DIR / "measured.json").read_text())["rows"]:
        assert r["ref"] in refs
        assert r["eta_peak"] or r["eta_full"]
        if r["tier"] == "A":
            assert 40 <= r["vin"] <= 60 and 11 <= r["vout"] <= 15 and r["pout_w"] >= 100
        if r["density_basis"] and "only" in r["density_basis"]:
            assert "NOT comparable" in r["density_basis"]


def test_results_support_what_the_text_claims():
    p = R["points"]
    for d in ("down", "up"):
        for k in "MCRH":
            assert sum(p[k][d]["losses"].values()) == pytest.approx(p[k][d]["loss"], rel=1e-4)
            assert p[k][d]["eta_full"] < 0.993                            # above this would need the word "unproven"
        assert p["H"][d]["loss"] < p["M"][d]["loss"]
    by_volume = {x["volume"]: x for x in R["pareto"]}
    assert by_volume[4e-6]["M"]["loss"] < by_volume[4e-6]["H"]["loss"]     # and the plain buck wins when big
    assert hd.fly_ripple("H", hd.SPEC) <= hd.RIPPLE_MAX


# ---------------------------------------------------------------- controller (balance held at zero)
def _down(load):
    return lambda k: (hc.STEP_DOWN, load)


def _up(load):
    return lambda k: (hc.STEP_UP, load)


def _reversal(k):
    return (hc.STEP_DOWN, 25.0) if k < 900 else (hc.STEP_UP, 6.0) if k < 1800 else (hc.STEP_DOWN, 8.0)


@pytest.mark.parametrize("profile,col,target", [(_down(25.0), 2, 12.0), (_down(0.0), 2, 12.0),
                                                (_up(6.25), 1, 48.0), (_up(0.5), 1, 48.0)])
def test_regulates_in_both_directions(profile, col, target):
    r = hc.bench(profile, balance=hc.no_trim, cycles=2600)
    assert r["ctrl"].mode == hc.RUN
    assert r["rows"][-1][col] == pytest.approx(target, rel=0.01)


def test_power_reverses_without_a_fault():
    r = hc.bench(_reversal, balance=hc.no_trim, cycles=2700)
    i = [x[4] for x in r["rows"]]
    assert r["ctrl"].mode == hc.RUN
    assert i[899] > 20 and i[1799] < -20 and i[-1] > 5
    assert max(map(abs, i)) < 40


def test_mismatch_without_the_balance_step_ends_in_a_flying_capacitor_fault():
    r = hc.bench(_reversal, balance=hc.no_trim, cycles=2700, skew=0.0045)
    assert (r["ctrl"].mode, r["ctrl"].fault) == (hc.FAULT, hc.F_FLYCAP)


def _codes(vh=48.0, vl=12.0, v2=32.0, i=0.0):
    return hc.adc(vh, 66.0), hc.adc(vl, 16.5), hc.adc(v2, 49.5), int(round(2048 + i / 66 * 2048))


def test_precharge_waits_then_faults_latch():
    cfg = hc.Cfg(pre_cycles=5)
    c = hc.Ctrl()
    assert hc.tick(c, *_codes(v2=20.0), hc.STEP_DOWN, cfg, hc.no_trim) == hc.PRECHARGE and c.count == 0
    assert hc.tick(hc.Ctrl(count=4), *_codes(vh=30.0, v2=20.0), hc.STEP_UP, cfg, hc.no_trim) == hc.PRECHARGE
    modes = [hc.tick(c, *_codes(), hc.STEP_DOWN, cfg, hc.no_trim) for _ in range(5)]
    assert modes == [hc.PRECHARGE] * 4 + [hc.RUN]
    for bad, why in ((dict(i=46.0), hc.F_CURRENT), (dict(i=-46.0), hc.F_CURRENT), (dict(v2=37.0), hc.F_FLYCAP),
                     (dict(vl=14.5), hc.F_VL_HIGH), (dict(vh=63.0, v2=42.0), hc.F_VH_HIGH),
                     (dict(vh=37.0, v2=24.7), hc.F_VH_LOW)):
        c = hc.Ctrl(count=cfg.pre_cycles)
        assert hc.tick(c, *_codes(), hc.STEP_DOWN, cfg, hc.no_trim) == hc.RUN
        assert hc.tick(c, *_codes(**bad), hc.STEP_DOWN, cfg, hc.no_trim) == hc.FAULT and c.fault == why
        assert hc.tick(c, *_codes(), hc.STEP_DOWN, cfg, hc.no_trim) == hc.FAULT      # stays off
    c = hc.Ctrl(count=cfg.pre_cycles)
    hc.tick(c, *_codes(), hc.STEP_DOWN, cfg, hc.no_trim)
    assert hc.tick(c, *_codes(), hc.STOP, cfg, hc.no_trim) == hc.OFF


def test_dead_time_follows_the_current():
    def edges(i):
        c = hc.Ctrl(count=hc.Cfg().pre_cycles)
        hc.tick(c, *_codes(i=i), hc.STEP_DOWN if i > 0 else hc.STEP_UP, hc.Cfg(), hc.no_trim)
        return c.dt_rise, c.dt_fall
    cfg = hc.Cfg()
    r, f = edges(28.0)
    assert r == cfg.dt_hard and 5 <= f * 0.735 <= 8                       # about 168 nC / 31 A
    r, f = edges(-28.0)
    assert f == cfg.dt_hard and 5 <= r * 0.735 <= 8
    assert min(edges(0.5)) > cfg.dt_hard                                  # near zero both edges are soft


# ---------------------------------------------------------------- C port
@pytest.fixture(scope="module")
def build(tmp_path_factory):
    if not shutil.which("cc"):
        pytest.skip("no C compiler")
    out = tmp_path_factory.mktemp("hd")

    def make(balance):
        exe = out / Path(balance).stem
        subprocess.run(["cc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion", f"-I{FW / 'core'}",
                        "-o", str(exe), str(FW / "core/hd.c"), str(FW / balance), str(FW / "host/hd_host.c")], check=True)
        return exe
    return make


def _state(c):
    return [c.mode, c.fault, c.direction, c.i_ref, c.integ_v, c.integ_i, c.d_q15, c.w1_q15, c.w2_q15,
            c.dt_rise, c.dt_fall, c.bal.trim_q15]


def _run_c(exe, codes, count):
    text = "\n".join(" ".join(map(str, a)) for a in codes)
    out = subprocess.run([str(exe), str(count)], input=text, capture_output=True, text=True, check=True).stdout
    return [list(map(int, line.split())) for line in out.splitlines()]


def test_c_matches_python_bit_for_bit(build):
    exe, cfg, rnd = build("host/hd_balance_none.c"), hc.Cfg(), random.Random(7)
    runs = [(hc.bench(_reversal, balance=hc.no_trim, cycles=2700, skew=s)["codes"], cfg.pre_cycles) for s in (0.0, 0.0045)]
    for lo, hi, dv in ((900, 3200, 200), (0, 4095, 400)):                 # inside the limits, then anywhere
        for _ in range(1 if dv == 200 else 40):
            codes, req = [], 1
            for _ in range(8000 if dv == 200 else 200):
                vh = rnd.randint(2500, 3700)
                req = rnd.choice((1, 2)) if rnd.random() < 0.02 else req
                codes.append((vh, rnd.randint(2000, 3500), int(vh * 8 / 9) + rnd.randint(-dv, dv), rnd.randint(lo, hi), req))
            runs.append((codes, rnd.choice((0, cfg.pre_cycles))))
    for codes, count in runs:
        c, want = hc.Ctrl(count=count), []
        for a in codes:
            hc.tick(c, *a, cfg, hc.no_trim)
            want.append(_state(c))
        assert _run_c(exe, codes, count) == want


def test_c_config_header_is_fresh():
    assert (FW / "core/hd_config.h").read_text() == hc.c_header()


def _balance_written() -> bool:
    try:
        hc.balance_step(hc.BalanceState(), 32000, 48000, hc.Cfg())
        return True
    except NotImplementedError:
        return False


def test_c_balance_step_waits_for_or_matches_python(build):
    exe, cfg = build("core/hd_balance.c"), hc.Cfg()
    codes = hc.bench(_reversal, balance=hc.no_trim, cycles=600, v2=33.5)["codes"]
    out = _run_c(exe, codes, cfg.pre_cycles)
    if not _balance_written():
        assert out[-1][:2] == [hc.FAULT, 6]                               # HD_F_TODO: refuses to switch
        return
    c, want = hc.Ctrl(count=cfg.pre_cycles), []
    for a in codes:
        hc.tick(c, *a, cfg)
        want.append(_state(c))
    assert out == want, "port balance_step to firmware/core/hd_balance.c"


# ---------------------------------------------------------------- for Alek: what balance_step has to do
todo = pytest.mark.xfail(raises=NotImplementedError, strict=False, reason="balance_step is Alek's to write")


@todo
def test_balance_step_pushes_the_right_way_and_stays_limited():
    cfg = hc.Cfg()
    assert hc.balance_step(hc.BalanceState(), 31000, 48000, cfg) > 0      # C2 low: raise it
    assert hc.balance_step(hc.BalanceState(), 33000, 48000, cfg) < 0
    st = hc.BalanceState()
    for _ in range(500):                                                  # long saturation must not wind up
        t = hc.balance_step(st, 29000, 48000, cfg)
        assert isinstance(t, int) and abs(t) <= cfg.trim_max_q15
    after = [hc.balance_step(st, 33500, 48000, cfg) for _ in range(25)]
    assert after[-1] < 0


@todo
@pytest.mark.parametrize("profile", [_down(25.0), _down(0.0), _up(6.25)], ids=["25 A down", "no load", "full power up"])
@pytest.mark.parametrize("v2", [30.5, 33.5])
def test_balance_recovers_from_a_disturbance(profile, v2):
    r = hc.bench(profile, cycles=2500, v2=v2)
    assert r["ctrl"].mode == hc.RUN
    tail = [x[3] - 2 / 3 * x[1] for x in r["rows"][-200:]]
    assert max(map(abs, tail)) < 1.0


@todo
@pytest.mark.parametrize("skew", [0.0045, -0.0045])
def test_balance_survives_a_reversal_with_10_ns_of_mismatch(skew):
    r = hc.bench(_reversal, cycles=2700, skew=skew)
    assert r["ctrl"].mode == hc.RUN
    assert math.fabs(r["rows"][-1][3] - 2 / 3 * r["rows"][-1][1]) < 2.0
