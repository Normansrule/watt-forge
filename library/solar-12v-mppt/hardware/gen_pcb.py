"""Place the solar-12v-mppt board from circuit.py (run inside KiCad 9's Python, see README.md).

    python gen_pcb.py place   -> solar-12v-mppt.kicad_pcb (placed, unrouted) + .dsn for Freerouting
    python gen_pcb.py finish  -> import the routed .ses, add ground pours, refill zones

Four layers: In1 solid ground; signals on F.Cu, In2 and B.Cu, each poured with ground afterwards. Power nets use a
1 mm net class for their connections and copper pours for their current. REFERENCE ONLY, unbuilt: the layout passes KiCad's design-rule check, which says
nothing about thermal behaviour, switching-loop inductance or EMI until a board is measured.
"""
from __future__ import annotations

import sys
from pathlib import Path

import math
import pcbnew

import circuit

HERE = Path(__file__).resolve().parent
PCB = HERE / "solar-12v-mppt.kicad_pcb"
FPDIR = Path("/usr/share/kicad/footprints")
OX, OY = 100.0, 100.0           # board origin in KiCad coordinates (mm)
W, H = 112.0, 82.0
POWER_NETS = ["PV_IN", "VPV", "VIN", "SW", "VOUT", "VBAT", "BAT_T", "GND"]

# reference: (x, y, rotation in degrees), board coordinates in mm from the top-left corner
PLACE = {
    "J1": (7, 24, 90), "D1": (20, 14, 180), "R1": (20, 26, 0), "U2": (20, 37, 0), "C13": (14, 37, 90),
    "C18": (26, 37, 90),
    "C1": (31, 12, 90), "C2": (35.5, 12, 90), "C3": (40, 12, 90), "C4": (34, 26, 0),
    "Q1": (46, 12, 180), "Q2": (53, 26, 0),
    "R3": (42, 36, 0), "R4": (54, 36, 0), "U1": (48, 44, 90), "C5": (55, 42, 90), "C6": (41, 44, 90),
    "C9": (41, 50, 0), "U3": (93, 24, 0), "C8": (93, 29, 0),
    "L1": (66, 19, 0),
    "C10": (77, 11, 90), "C11": (81.5, 11, 90), "C12": (79, 26, 0),
    "R2": (88, 14, 90), "U4": (92, 37, 0), "C14": (86, 37, 90), "C19": (98, 37, 90),
    "F1": (106, 10, 180), "J2": (105, 24, 270),
    "J4": (56, 64, 0), "R11": (48, 56, 0), "R12": (48, 60, 0),
    "R5": (22, 52, 90), "R6": (22, 60, 90), "C15": (26, 60, 90),
    "R7": (78, 56, 90), "R8": (78, 64, 90), "C16": (82, 64, 90),
    "J3": (100, 70, 0), "R9": (92, 66, 90), "C17": (92, 72, 90),
}


def mm(v):
    return pcbnew.FromMM(v)


def vec(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def outline(board):
    pts = [(0, 0), (W, 0), (W, H), (0, H)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)


# copper pours on F.Cu carrying each power net's current (board mm; higher priority wins overlaps)
POWER_ZONES = [
    ("PV_IN", 1, [(4.8, 21.8), (11, 21.8), (11, 11.8), (18.2, 11.8), (18.2, 23), (13, 23), (13, 26.2), (4.8, 26.2)]),
    ("VIN", 2, [(22.3, 12.3), (41.8, 12.3), (41.8, 9.3), (47.5, 9.3), (47.5, 30), (22.3, 30)]),
    ("VPV", 3, [(18.4, 11.8), (24, 11.8), (24, 16.2), (21.9, 16.2), (21.9, 28.5), (15.5, 28.5), (15.5, 23.6), (18.4, 23.6)]),
    ("SW", 4, [(48, 9), (63, 9), (63, 29.5), (51.3, 29.5), (51.3, 23.3), (48, 23.3)]),
    ("VOUT", 5, [(64, 11.4), (85.5, 11.4), (85.5, 15.8), (90.3, 15.8), (90.3, 18.8), (79.4, 18.8), (79.4, 29.5), (64, 29.5)]),
    ("VBAT", 6, [(85.8, 4.5), (98.5, 4.5), (98.5, 12.3), (85.8, 12.3)]),
    ("BAT_T", 7, [(100.5, 4.5), (111.3, 4.5), (111.3, 26.4), (100.5, 26.4)]),
]


def zone(board, net, layer, rect, priority=0):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(board.FindNet(net))
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    ol = z.Outline()
    ol.NewOutline()
    if len(rect) == 4 and not isinstance(rect[0], tuple):
        x0, y0, x1, y1 = rect
        rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for x, y in rect:
        ol.Append(vec(x, y))
    board.Add(z)
    return z


def place():
    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(4)
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)    # solid ground plane: the router stays off it
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(1.6))
    nets = {}
    for _, _, _, _, m, _ in circuit.PARTS:
        for n in m.values():
            if n not in nets:
                nets[n] = pcbnew.NETINFO_ITEM(board, n)
                board.Add(nets[n])
    nsets = ds.m_NetSettings
    power = pcbnew.NETCLASS("Power")
    power.SetTrackWidth(mm(1.0))
    power.SetClearance(mm(0.3))
    power.SetViaDiameter(mm(1.2))
    power.SetViaDrill(mm(0.6))
    nsets.SetNetclass("Power", power)
    default = nsets.GetDefaultNetclass()
    default.SetTrackWidth(mm(0.3))
    default.SetClearance(mm(0.2))
    default.SetViaDiameter(mm(0.6))
    default.SetViaDrill(mm(0.3))
    for n in POWER_NETS:
        nsets.SetNetclassPatternAssignment(n, "Power")
    for ref, _, value, fp, m, _ in circuit.PARTS:
        lib, name = fp.split(":")
        f = pcbnew.FootprintLoad(str(FPDIR / f"{lib}.pretty"), name)
        f.SetReference(ref)
        f.SetValue(value)
        x, y, rot = PLACE[ref]
        f.SetPosition(vec(x, y))
        f.SetOrientationDegrees(rot)
        for pad in f.Pads():
            num = pad.GetNumber()
            if num in m:
                pad.SetNet(nets[m[num]])
        board.Add(f)
    outline(board)
    zone(board, "GND", pcbnew.In1_Cu, (0.5, 0.5, W - 0.5, H - 0.5))   # ground plane, known to the router
    board.BuildConnectivity()
    for n in POWER_NETS:
        board.FindNet(n).SetNetClass(power)
    board.Save(str(PCB))
    pcbnew.ExportSpecctraDSN(board, str(PCB.with_suffix(".dsn")))


def fanout(board, refs, clearance=0.25):
    """A ground via beside the named parts' surface-mount ground pads, with a short track, so each
    reaches the In1 plane directly. Used for the two pads that the pours leave as islands."""
    segs = []
    for t in board.GetTracks():
        if t.GetNetname() == "GND":
            continue
        a, b = t.GetStart(), t.GetEnd()
        segs.append((pcbnew.ToMM(a.x), pcbnew.ToMM(a.y), pcbnew.ToMM(b.x), pcbnew.ToMM(b.y), pcbnew.ToMM(t.GetWidth()) / 2))

    def seg_dist(x, y, a, b, c, d):
        vx, vy = c - a, d - b
        L = vx * vx + vy * vy
        u = 0.0 if L == 0 else max(0.0, min(1.0, ((x - a) * vx + (y - b) * vy) / L))
        return math.hypot(x - a - u * vx, y - b - u * vy)
    net = board.FindNet("GND")
    boxes = []
    for f in board.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            boxes.append((p, [pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())]))
    placed = []

    def free(x, y, own, vr, gap):
        if not (1.5 < x - OX < W - 1.5 and 1.5 < y - OY < H - 1.5):
            return False
        r = vr + gap
        for p, (a, b, c, d) in boxes:
            if p.GetNetname() != "GND" and a - r < x < c + r and b - r < y < d + r:
                return False
        if any(seg_dist(x, y, a, b, c, d) < w + r for a, b, c, d, w in segs):
            return False
        return all(math.hypot(x - u, y - v) > 1.0 for u, v in placed)

    def path_clear(p, px, py, x1, y1, tw):
        n = max(2, int(math.hypot(x1 - px, y1 - py) / 0.1))
        for i in range(n + 1):
            x, y = px + (x1 - px) * i / n, py + (y1 - py) * i / n
            if any(seg_dist(x, y, a, b, c, d) < w + tw / 2 + 0.2 for a, b, c, d, w in segs):
                return False
            r = tw / 2 + 0.2
            for q, (a, b, c, d) in boxes:
                if q is not p and q.GetNetname() != "GND" and a - r < x < c + r and b - r < y < d + r:
                    return False
        return True

    # (via diameter, drill, clearance): the standard via first, then a smaller one at the board's
    # minimum clearance for pins hemmed in by other tracks (U2 pin 2)
    sizes = ((0.6, 0.3, clearance), (0.45, 0.25, 0.2))
    for f in board.GetFootprints():
        fc = f.GetPosition()
        for p in f.Pads():
            if f.GetReference() not in refs or p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            pc = p.GetPosition()
            px, py = pcbnew.ToMM(pc.x), pcbnew.ToMM(pc.y)
            dx, dy = px - pcbnew.ToMM(fc.x), py - pcbnew.ToMM(fc.y)
            n = math.hypot(dx, dy)
            dx, dy = (dx / n, dy / n) if n > 1e-6 else (0.0, 1.0)
            bb = p.GetBoundingBox()
            hw, hh = pcbnew.ToMM(bb.GetWidth()) / 2, pcbnew.ToMM(bb.GetHeight()) / 2
            r2 = math.sqrt(0.5)
            dirs = [(dx, dy), (-dy, dx), (dy, -dx), (-dx, -dy)]
            dirs += [((a + c) * r2, (b + d) * r2) for (a, b), (c, d) in zip(dirs, dirs[1:] + dirs[:1])]
            spot = None
            for dia, drill, gap in sizes:
                for ux, uy in dirs:
                    edge = abs(ux) * hw + abs(uy) * hh
                    for extra in (0.25, 0.5, 0.9, 1.4, 2.0):
                        x, y = px + ux * (edge + dia / 2 + extra), py + uy * (edge + dia / 2 + extra)
                        if free(x, y, p, dia / 2, gap) and path_clear(p, px, py, x, y, 0.3):
                            spot = (x, y)
                            break
                    if spot:
                        break
                if spot:
                    break
            if not spot:
                raise SystemExit(f"fanout: no room for a ground via at {f.GetReference()}.{p.GetNumber()}")
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pcbnew.VECTOR2I(mm(spot[0]), mm(spot[1])))
            v.SetWidth(mm(dia))
            v.SetDrill(mm(drill))
            v.SetNet(net)
            board.Add(v)
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pc)
            t.SetEnd(v.GetPosition())
            t.SetWidth(mm(0.3))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNet(net)
            board.Add(t)
            placed.append(spot)


def finish():
    board = pcbnew.LoadBoard(str(PCB))
    pcbnew.ImportSpecctraSES(board, str(PCB.with_suffix(".ses")))
    fanout(board, {"U2", "C4"})
    for net, prio, pts in POWER_ZONES:
        zone(board, net, pcbnew.F_Cu, pts, prio)
    for layer in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):   # ground pours around the routing
        zone(board, "GND", layer, (0.5, 0.5, W - 0.5, H - 0.5))
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    stitch(board)
    filler.Fill(board.Zones())
    board.Save(str(PCB))


def stitch(board, pitch=4.0, keep=0.65):
    """Ground vias tying the pours together: on a grid wherever every ground layer has room, then
    one more in each poured island that the grid missed (islands cut off by the power pours)."""
    gnd = [z for z in board.Zones() if z.GetNetname() == "GND"]
    net = board.FindNet("GND")
    layers = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    ring = [(0, 0)] + [(keep * dx, keep * dy) for dx, dy in
                       ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7))]
    pads = []
    for f in board.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            pads.append((pcbnew.ToMM(bb.GetLeft()) - OX - 0.8, pcbnew.ToMM(bb.GetTop()) - OY - 0.8,
                         pcbnew.ToMM(bb.GetRight()) - OX + 0.8, pcbnew.ToMM(bb.GetBottom()) - OY + 0.8))
    vias = [(pcbnew.ToMM(t.GetPosition().x) - OX, pcbnew.ToMM(t.GetPosition().y) - OY)
            for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]

    def ok(x, y):
        if any(a <= x <= c and b <= y <= d for a, b, c, d in pads):
            return False
        if any((x - vx) ** 2 + (y - vy) ** 2 < 1.5 ** 2 for vx, vy in vias):
            return False
        return all(any(z.HitTestFilledArea(layer, vec(x + ox, y + oy)) for z in gnd if z.GetLayer() == layer)
                   for layer in layers for ox, oy in ring)

    def add(x, y):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(vec(x, y))
        v.SetWidth(mm(0.6))
        v.SetDrill(mm(0.3))
        v.SetNet(net)
        board.Add(v)
        vias.append((x, y))

    y = 2.5
    while y < H - 2:
        x = 2.5
        while x < W - 2:
            if ok(x, y):
                add(x, y)
            x += pitch
        y += pitch
    for z in gnd:
        if z.GetLayer() == pcbnew.In1_Cu:
            continue
        polys = z.GetFilledPolysList(z.GetLayer())
        for k in range(polys.OutlineCount()):
            chain = polys.Outline(k)
            if any(chain.PointInside(vec(vx, vy)) for vx, vy in vias):
                continue
            bb = chain.BBox()
            x0, y0 = pcbnew.ToMM(bb.GetLeft()) - OX, pcbnew.ToMM(bb.GetTop()) - OY
            x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
            done = False
            yy = y0 + 0.25
            while yy < y1 and not done:
                xx = x0 + 0.25
                while xx < x1 and not done:
                    if chain.PointInside(vec(xx, yy)) and ok(xx, yy):
                        add(xx, yy)
                        done = True
                    xx += 0.25
                yy += 0.25


if __name__ == "__main__":
    {"place": place, "finish": finish}[sys.argv[1]]()
