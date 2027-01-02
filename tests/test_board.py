"""Board-copper estimates (watt_forge/library/board.py) against closed forms, an independent setup of the
same problem, and the committed GaN boards."""
import math
from pathlib import Path

import numpy as np
import pytest

from watt_forge.library import board as bd

LIB = Path(__file__).resolve().parents[1] / "library"
FET = (("3", "5", "7"), ("2", "4", "6"), bd.DIE_HEIGHT)


def caps(r):
    return [bd.Part(f"C{k}", ("1",), ("2",)) for k in r]


def strip(w, h, length, t, explicit_plane=0.0):
    """Inductance of a w x length strip h above a plane (mm): by mirror, or with the plane as real tiles
    reaching explicit_plane beyond the strip on every side."""
    m = round(explicit_plane / t)
    ny, nx = round(w / t) + 2 * m, round(length / t) + 2 * m
    top = np.zeros((ny, nx), int)
    top[m:ny - m, m:nx - m] = 1
    rows, n = range(m, ny - m), nx * ny
    if not m:
        links = [(n, j * nx, 1e-15) for j in rows] + [(j * nx + nx - 1, n + 1, 1e-15) for j in rows]
        return bd.Sheets([top], [h * 1e-3], t * 1e-3, True, links, 2).solve(n, n + 1)[0]
    s1, s2, far = 2 * n, 2 * n + 1, nx - m - 1
    links = [(s1, j * nx + m, 1e-15) for j in rows] + [(j * nx + m + n, s2, 1e-15) for j in rows] \
        + [(j * nx + far, j * nx + far + n, 1e-15) for j in rows]
    return bd.Sheets([top, np.ones_like(top)], [h * 1e-3, 0.0], t * 1e-3, False, links, 2).solve(s1, s2)[0]


def test_tile_kernel_matches_direct_integration():
    d, z = 1e-3, 0.3e-3
    k = bd.tile_kernel(5, 5, d, z)
    p = np.random.default_rng(0).random((4, 400000)) * d
    for m, n in ((0, 0), (0, 1), (2, 3)):
        r = np.sqrt((p[0] - p[1] + m * d) ** 2 + (p[2] - p[3] + n * d) ** 2 + z * z)
        assert k[m, n] == pytest.approx(bd.MU0 / (4 * math.pi) * d * d * np.mean(1 / r), rel=5e-3)


@pytest.mark.parametrize("w,h", [(4, 0.2), (4, 1), (2, 2)])
def test_strip_over_plane_matches_microstrip_formula(w, h):
    """Hammerstad and Jensen's closed form for a zero-thickness strip in air."""
    u = w / h
    f = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / u) ** 0.7528))
    want = bd.MU0 / (2 * math.pi) * math.log(f / u + math.sqrt(1 + 4 / u ** 2))
    got = (strip(w, h, 40, 0.25) - strip(w, h, 20, 0.25)) / 20e-3         # the difference removes the ends
    assert got == pytest.approx(want, rel=0.015)


def test_mirror_agrees_with_a_plane_made_of_tiles():
    assert strip(4, 0.5, 15, 0.25) == pytest.approx(strip(4, 0.5, 15, 0.25, explicit_plane=6), rel=0.06)


def test_reads_the_board_file():
    b = bd.Board(str(LIB / "gan-48v-12v-bus/hardware/gan-48v-12v-bus.kicad_pcb"))
    q = [p for p in b.pads if p.ref == "Q1"]
    assert {p.net for p in q if p.num in "357"} == {"VIN"} and {p.net for p in q if p.num in "246"} == {"SW"}
    with pytest.raises(KeyError):
        b.pad("Q1", ("99",))
    with pytest.raises(ValueError, match="not closed"):
        bd.loop_inductance(b, [bd.Part("Q1", *FET), *caps(range(60, 68))])


def test_gan_buck_loop():
    b = bd.Board(str(LIB / "gan-48v-12v-bus/hardware/gan-48v-12v-bus.kicad_pcb"))
    loop = [bd.Part("Q1", *FET), bd.Part("Q2", *FET), *caps(range(60, 68))]
    fine, coarse = bd.loop_inductance(b, loop, tile=0.25), bd.loop_inductance(b, loop, tile=0.5)
    assert coarse == pytest.approx(fine, rel=0.12)                        # settled on the tile size
    assert bd.loop_inductance(b, loop, tile=0.5, h_plane=0.1) < 0.75 * coarse       # a nearer plane helps
    one = bd.loop_inductance(b, [*loop[:2], *caps([60])], tile=0.5)
    assert one > coarse                                                   # eight capacitors beat one
