"""What a board's copper does to the circuit: loop inductance, resistance and temperature, estimated
from the finished .kicad_pcb file (numpy and scipy only, no KiCad needed).

    board = Board(path)
    loop_inductance(board, [Part("C60", "1", "2"), Part("Q1", "357", "246"), Part("Q2", "357", "246")])

Method. The top layer is cut into square tiles, and each pair of neighbouring tiles of one net is joined
by a current element with its exact partial inductance (Hoer and Love 1965, thin tapes). At the tens of
megahertz of a switching edge the current spreads so that its magnetic energy is smallest, so the solver
minimises that energy subject to current conservation; the inductance is twice the energy at 1 A. The
solid ground plane under the top layer is a perfect mirror: every element gets an opposite image below it,
and ground vias end on the plane.

What is NOT in it: inductance inside a transistor's package, slots and via holes in the plane,
eddy currents in copper that is not part of the loop, and mutual inductance of vertical vias.
Part bodies are flat sheets at an ASSUMED height (see `Part`), which matters when the plane is close: quote
the spread over that height, not one number. Every result is an ESTIMATE, unmeasured.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
from scipy import fft
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu

MU0 = 4e-7 * math.pi
RHO_CU = 1.72e-8            # ohm m at 20 C
ALPHA_CU = 0.00393          # per K


# ---------------------------------------------------------------- reading the board
_TOK = re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+')


def _parse(text):
    stack, cur = [], []
    for t in _TOK.findall(text):
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(t[1:-1] if t[0] == '"' else t)
    return cur[0]


def _all(x, key):
    return [e for e in x if isinstance(e, list) and e and e[0] == key]


def _one(x, key):
    return next(iter(_all(x, key)), None)


def _xy(pts):
    return np.array([[float(p[1]), float(p[2])] for p in _all(pts, "xy")])


@dataclass
class Pad:
    ref: str
    num: str
    net: str
    shape: np.ndarray       # outline, mm, board coordinates
    layers: tuple
    drill: float = 0.0
    at: tuple = (0.0, 0.0)


@dataclass
class Board:
    """Copper of a .kicad_pcb file with filled zones. Lengths in mm."""
    path: str
    pads: list = field(default_factory=list)
    pours: dict = field(default_factory=dict)       # (layer, net) -> [outline]
    vias: list = field(default_factory=list)        # (x, y, drill, net)
    tracks: list = field(default_factory=list)      # (layer, net, (x0, y0), (x1, y1), width)

    def __post_init__(self):
        with open(self.path, encoding="utf-8") as fh:
            b = _parse(fh.read())
        names = {n[1]: n[2] for n in _all(b, "net")}
        for f in _all(b, "footprint"):
            fx, fy, *rot = (float(v) for v in _one(f, "at")[1:] if v != "unlocked")
            ref = next(p[2] for p in _all(f, "property") if p[1] == "Reference")
            for p in _all(f, "pad"):
                net = _one(p, "net")
                layers = tuple(_one(p, "layers")[1:])
                if net is None or not any(la.endswith(".Cu") for la in layers):
                    continue
                px, py, *prot = (float(v) for v in _one(p, "at")[1:])
                w, h = (float(v) for v in _one(p, "size")[1:3])
                box = [np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2]
                prim = _one(p, "primitives")
                if p[3] == "custom" and prim is not None:
                    box = [_xy(_one(g, "pts")) for g in _all(prim, "gr_poly")]
                a, c = (math.radians(v[0]) if v else 0.0 for v in (prot, rot))     # the pad's angle is absolute
                at = np.array([fx, fy]) + _turn(np.array([[px, py]]), c)[0]
                drill = _one(p, "drill")
                for s in box:
                    self.pads.append(Pad(ref, p[1], net[-1], _turn(s, a) + at, layers,
                                         float(drill[1]) if drill and drill[1][0].isdigit() else 0.0, tuple(at)))
        for z in _all(b, "zone"):
            for fp in _all(z, "filled_polygon"):
                self.pours.setdefault((_one(fp, "layer")[1], _one(z, "net_name")[1]), []).append(_xy(_one(fp, "pts")))
        for v in _all(b, "via"):
            self.vias.append((float(_one(v, "at")[1]), float(_one(v, "at")[2]), float(_one(v, "drill")[1]),
                              names[_one(v, "net")[1]]))
        for s in _all(b, "segment"):
            (x0, y0), (x1, y1) = ((float(_one(s, k)[1]), float(_one(s, k)[2])) for k in ("start", "end"))
            self.tracks.append((_one(s, "layer")[1], names[_one(s, "net")[1]], (x0, y0), (x1, y1),
                                float(_one(s, "width")[1])))

    def pad(self, ref, nums):
        r = [p for p in self.pads if p.ref == ref and p.num in nums]
        if not r:
            raise KeyError(f"{ref} has no pad {nums}")
        return r

    def copper(self, layer, net):
        """Outlines of pours and pads (signal tracks are left out: they carry no power current)."""
        return self.pours.get((layer, net), []) + [
            p.shape for p in self.pads if p.net == net and (layer in p.layers or "*.Cu" in p.layers)]


def _turn(p, a):
    """KiCad turns counter-clockwise on a y-down page."""
    c, s = math.cos(a), math.sin(a)
    return p @ np.array([[c, -s], [s, c]])


class Grid:
    """Square tiles of side d (mm) over a rectangle."""

    def __init__(self, x0, y0, x1, y1, d):
        self.d, self.x0, self.y0 = d, x0, y0
        self.nx, self.ny = int(math.ceil((x1 - x0) / d)), int(math.ceil((y1 - y0) / d))

    def fill(self, outlines) -> np.ndarray:
        """Tiles whose centre lies inside any outline (even-odd rule per outline)."""
        out = np.zeros((self.ny, self.nx), bool)
        xc = self.x0 + (np.arange(self.nx) + 0.5) * self.d
        for p in outlines:
            a, b = p, np.roll(p, -1, axis=0)
            j0 = max(0, int((p[:, 1].min() - self.y0) / self.d - 1))
            j1 = min(self.ny, int((p[:, 1].max() - self.y0) / self.d + 2))
            for j in range(j0, j1):
                y = self.y0 + (j + 0.5) * self.d + 1e-7
                hit = (a[:, 1] > y) != (b[:, 1] > y)
                x = np.sort(a[hit, 0] + (y - a[hit, 1]) * (b[hit, 0] - a[hit, 0]) / (b[hit, 1] - a[hit, 1]))
                out[j] |= np.searchsorted(x, xc) % 2 == 1
        return out

    def tile(self, x, y):
        return int((y - self.y0) / self.d), int((x - self.x0) / self.d)


# ---------------------------------------------------------------- partial inductance of square tiles
def _prim(x, y, z):
    r = np.sqrt(x * x + y * y + z * z)
    with np.errstate(divide="ignore", invalid="ignore"):
        t1 = np.where(x * x + z * z > 0, (x * x - z * z) / 2 * y * np.arcsinh(y / np.sqrt(x * x + z * z)), 0.0)
        t2 = np.where(y * y + z * z > 0, (y * y - z * z) / 2 * x * np.arcsinh(x / np.sqrt(y * y + z * z)), 0.0)
        t3 = x * y * z * np.arctan(x * y / (z * r)) if z > 0 else 0.0
    return t1 + t2 - (x * x - 2 * z * z + y * y) * r / 6 - t3


def tile_kernel(ny, nx, d, z) -> np.ndarray:
    """Mutual partial inductance [H] of two parallel d x d current elements, offsets 0..ny, 0..nx tiles and
    z in height (d, z in m)."""
    g = _prim(*np.meshgrid(np.arange(-1, nx + 2) * d, np.arange(-1, ny + 2) * d), z)
    s = g[2:] - 2 * g[1:-1] + g[:-2]
    k = (s[:, 2:] - 2 * s[:, 1:-1] + s[:, :-2]) / d ** 2
    yy, xx = np.meshgrid(np.arange(nx + 1) * d, np.arange(ny + 1) * d)[::-1]
    r = np.sqrt(xx ** 2 + yy ** 2 + z * z)
    far = r > 60 * d                                          # differences lose digits; 1/r is exact enough
    k[far] = d * d / r[far]
    return MU0 / (4 * math.pi) * k


class Sheets:
    """Current sheets on a tile grid. labels[k] is an integer array: equal non-zero neighbours conduct."""

    def __init__(self, labels, heights, d, mirror=True, links=(), extra_nodes=0):
        """heights: of each sheet above the mirror plane [m]; d: tile side [m]; links: (node, node, henry) for
        vertical connections. Node numbers are layer * ny * nx + row * nx + column, then the extra nodes."""
        self.lab = [np.asarray(a) for a in labels]
        self.nl, (self.ny, self.nx), self.d = len(labels), self.lab[0].shape, d
        n = self.ny * self.nx
        self.n_nodes = self.nl * n + extra_nodes
        idx = np.arange(n).reshape(self.ny, self.nx)
        self.ex, self.ey, tail, head = [], [], [], []
        for k, a in enumerate(self.lab):
            self.ex.append(np.flatnonzero((a[:, :-1] == a[:, 1:]) & (a[:, 1:] != 0)))
            tail.append(idx[:, :-1].ravel()[self.ex[k]] + k * n)
            head.append(idx[:, 1:].ravel()[self.ex[k]] + k * n)
        for k, a in enumerate(self.lab):
            self.ey.append(np.flatnonzero((a[:-1] == a[1:]) & (a[1:] != 0)))
            tail.append(idx[:-1].ravel()[self.ey[k]] + k * n)
            head.append(idx[1:].ravel()[self.ey[k]] + k * n)
        self.n_flat = sum(len(t) for t in tail)
        tail.append(np.array([li[0] for li in links], int))
        head.append(np.array([li[1] for li in links], int))
        self.l_link = np.array([li[2] for li in links], float)
        self.tail, self.head = np.concatenate(tail), np.concatenate(head)
        self.shape = (2 * self.ny, 2 * self.nx)
        self.kern = {}
        for a in range(self.nl):
            for b in range(a, self.nl):
                k = tile_kernel(self.ny, self.nx, d, abs(heights[a] - heights[b]))
                if mirror:
                    k = k - tile_kernel(self.ny, self.nx, d, heights[a] + heights[b])
                full = np.zeros(self.shape)
                iy, ix = (np.minimum(np.arange(m), m - np.arange(m)) for m in self.shape)
                full[:] = k[np.ix_(iy, ix)]
                self.kern[a, b] = self.kern[b, a] = fft.rfft2(full).real      # even, so the transform is real

    def flux(self, i) -> np.ndarray:
        """M i: flux linked by every element."""
        out, p = np.empty_like(i), 0
        for edges, cols, rows in ((self.ex, self.nx - 1, self.ny), (self.ey, self.nx, self.ny - 1)):
            spec, start = [], p
            for e in edges:
                g = np.zeros(rows * cols)
                g[e] = i[p:p + len(e)]
                p += len(e)
                spec.append(fft.rfft2(g.reshape(rows, cols), self.shape, workers=-1))
            p = start
            for a, e in enumerate(edges):
                f = fft.irfft2(sum(self.kern[a, b] * spec[b] for b in range(self.nl)), self.shape, workers=-1)
                out[p:p + len(e)] = f[:rows, :cols].ravel()[e]
                p += len(e)
        out[self.n_flat:] = self.l_link * i[self.n_flat:]
        return out

    def solve(self, src, dst, tol=1e-6):
        """Inductance between nodes src and dst [H] and the element currents for 1 A."""
        m = len(self.tail)
        g = coo_matrix((np.ones(m), (self.tail, self.head)), (self.n_nodes, self.n_nodes))
        comp = connected_components(g, directed=False)[1]
        if comp[src] != comp[dst]:
            raise ValueError("the loop is not closed: no copper path between the port's two sides")
        keep = comp == comp[src]
        num = np.cumsum(keep) - 1
        e = keep[self.tail]
        t, h, k = num[self.tail[e]], num[self.head[e]], np.arange(e.sum())
        a = coo_matrix((np.r_[np.ones(len(k)), -np.ones(len(k))], (np.r_[t, h], np.r_[k, k])),
                       (keep.sum(), len(k))).tocsc()[1:]      # one node is the reference
        b = np.zeros(keep.sum())
        b[num[src]], b[num[dst]] = 1.0, -1.0
        lu = splu((a @ a.T).tocsc())
        at = a.T.tocsr()

        def project(v):
            return v - at @ lu.solve(a @ v)

        def mul(v):
            f = np.zeros(m)
            f[e] = v
            return self.flux(f)[e]
        i = at @ lu.solve(b[1:])                              # any current that satisfies conservation
        r = -project(mul(i))                                  # projected conjugate gradients
        p, rr = r.copy(), r @ r
        stop = tol ** 2 * (mul(i) @ mul(i))
        for _ in range(2000):
            if rr <= stop:
                break
            q = project(mul(p))
            s = rr / (p @ q)
            i += s * p
            r -= s * q
            new = r @ r
            p = r + new / rr * p
            rr = new
        else:
            raise RuntimeError("no convergence")
        full = np.zeros(m)
        full[e] = i
        return float(i @ mul(i)), full


# ---------------------------------------------------------------- loops on a real board
@dataclass(frozen=True)
class Part:
    """A part the loop current crosses, entering at pads `a` and leaving at pads `b` (strings or tuples of pad
    numbers). height: ASSUMED height of its current above the copper, mm; None takes the loop's default."""
    ref: str
    a: tuple
    b: tuple
    height: float = None


HEIGHTS = (0.25, 0.5, 1.0)          # mm, for ceramic capacitors; a flat GaN package uses DIE_HEIGHT
DIE_HEIGHT = 0.2
H_PLANE = 0.2                       # mm from the top copper to the first inner layer, ASSUMED


def via_inductance(h, drill) -> float:
    """Short barrel of length h between the top copper and a plane (m), with its mirror image."""
    return MU0 * h / (2 * math.pi) * math.asinh(2 * h / (drill / 2))


def loop_inductance(board: Board, parts, tile=0.4, h_plane=H_PLANE, height=0.5, ground="GND", margin=3.0,
                    window=None, detail=False):
    """Inductance [H] of the loop that closes through `parts`, in series or in parallel as the copper joins
    them. The first part is the port: the result is what a source inside it would see.

    The first part must carry ALL of the loop current (a transistor, not one capacitor of a bank)."""
    pads = [(p, board.pad(p.ref, p.a), board.pad(p.ref, p.b)) for p in parts]
    nets = sorted({q.net for _, a, b in pads for q in a + b})
    pts = np.concatenate([q.shape for _, a, b in pads for q in a + b])
    x0, y0, x1, y1 = window or (*(pts.min(0) - margin), *(pts.max(0) + margin))
    g = Grid(x0, y0, x1, y1, tile)
    n, d = g.nx * g.ny, tile * 1e-3
    top = np.zeros((g.ny, g.nx), int)
    for k, net in enumerate(nets, 1):
        top[g.fill(board.copper("F.Cu", net)) & (top == 0)] = k
    levels = sorted({_height(p, height) for p in parts})
    body = {h: np.zeros_like(top) for h in levels}
    plane = (1 + len(levels)) * n
    s1, s2 = plane + 1, plane + 2
    links = []
    hp = h_plane * 1e-3
    if ground in nets:
        for x, y, drill in [(x, y, dr) for x, y, dr, net in board.vias if net == ground] \
                + [(*p.at, p.drill) for p in board.pads if p.net == ground and p.drill > 0]:
            j, i = g.tile(x, y)
            if 0 <= j < g.ny and 0 <= i < g.nx and top[j, i] == nets.index(ground) + 1:
                links.append((j * g.nx + i, plane, via_inductance(hp, drill * 1e-3)))
    for k, (p, a, b) in enumerate(pads, 1):
        hb = _height(p, height)
        box = np.concatenate([q.shape for q in a + b])
        outline = [np.array([[box[:, 0].min(), box[:, 1].min()], [box[:, 0].max(), box[:, 1].min()],
                             [box[:, 0].max(), box[:, 1].max()], [box[:, 0].min(), box[:, 1].max()]])]
        where = g.fill(outline)
        if (body[hb][where] != 0).any():
            raise ValueError(f"{p.ref} overlaps another part")
        body[hb][where] = k
        off = (1 + levels.index(hb)) * n
        up = via_inductance(hb * 1e-3, d)
        for side, group in enumerate((a, b)):
            cells = np.flatnonzero(g.fill([q.shape for q in group]) & where & (top != 0))
            if not len(cells):
                raise ValueError(f"{p.ref}: no tile on pads {group[0].num}; use a smaller tile")
            for c in cells:
                if k == 1 and side == 0:                      # the port: cut open at pads `a` of the first part
                    links += [(s1, c, up / 2), (c + off, s2, up / 2)]
                else:
                    links.append((c, c + off, up))
    sh = Sheets([top] + [body[h] for h in levels], [hp] + [hp + h * 1e-3 for h in levels], d, True, links, 3)
    value, cur = sh.solve(s1, s2)
    return (value, cur, sh, g, nets) if detail else value


def _height(p, default):
    return p.height if p.height is not None else default


def loop_range(board, parts, **kw) -> tuple:
    """(low, nominal, high) inductance over the ASSUMED capacitor body heights."""
    return tuple(loop_inductance(board, parts, height=h, **kw) for h in HEIGHTS)
