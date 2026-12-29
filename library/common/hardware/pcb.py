"""PCB generator shared by the library's boards (runs in KiCad 9's Python).

    python pcb.py place  <hardware dir>   -> <name>.kicad_pcb (placed, ground vias, unrouted) + .dsn
    python pcb.py finish <hardware dir>   -> import the routed .ses, pour ground, stitch, refill

Four layers: In1 solid ground; signals on F.Cu, In2 and B.Cu, each poured with ground afterwards.
Power nets get a 1 mm net class. Placement comes from the circuit module's PLACE, or else from a
shelf packing in circuit order. REFERENCE ONLY: a clean design-rule check says nothing about
switching-loop inductance, thermal behaviour or EMI.
"""
from __future__ import annotations

import sys
from pathlib import Path

import math
import re
import pcbnew

from schematic import load

FPDIR = Path("/usr/share/kicad/footprints")
OX, OY = 100.0, 100.0           # board origin in KiCad coordinates (mm)
W = H = 0.0                     # set by setup() from the circuit module and the placement
circuit = PCB = POWER_NETS = PLACE = None
POWER_ZONES: list = []
ZONES_FIRST = False             # True: pour the power zones before routing (hand-placed boards)


def setup(hw: str):
    global circuit, PCB, POWER_NETS, PLACE, POWER_ZONES, ZONES_FIRST, W, H
    hw = Path(hw).resolve()
    circuit = load(hw)
    PCB = hw / f"{circuit.NAME}.kicad_pcb"
    POWER_NETS = circuit.POWER_NETS
    POWER_ZONES = getattr(circuit, "POWER_ZONES", [])
    ZONES_FIRST = getattr(circuit, "ZONES_FIRST", False)
    W = circuit.W
    PLACE = getattr(circuit, "PLACE", None)


def auto_place(fps, margin=1.6, edge=3.0):
    """Shelf packing in circuit order, power-path parts first: a starting placement for the router,
    not a layout an engineer would sign off (see the board README)."""
    global H
    power = [f for f in fps if f[1] & set(POWER_NETS) - {"GND"}]
    rest = [f for f in fps if f not in power]
    x, y, shelf, out = edge, edge, 0.0, {}
    for f, _ in power + rest:
        bb = f.GetBoundingBox(False)
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
        if x + w > W - edge:
            x, y, shelf = edge, y + shelf + margin, 0.0
        cx = pcbnew.ToMM(f.GetPosition().x - bb.GetLeft())
        cy = pcbnew.ToMM(f.GetPosition().y - bb.GetTop())
        out[f.GetReference()] = (x + cx, y + cy, 0)
        x += w + margin
        shelf = max(shelf, h)
    H = round(y + shelf + edge, 1)
    return out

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
            if n and n not in nets:
                nets[n] = pcbnew.NETINFO_ITEM(board, n)
                board.Add(nets[n])
    nsets = ds.m_NetSettings
    power = pcbnew.NETCLASS("Power")
    power.SetTrackWidth(mm(getattr(circuit, "POWER_TRACK", 1.0)))
    power.SetClearance(mm(getattr(circuit, "POWER_CLEARANCE", 0.3)))
    power.SetViaDiameter(mm(getattr(circuit, "POWER_VIA", (1.2, 0.6))[0]))
    power.SetViaDrill(mm(getattr(circuit, "POWER_VIA", (1.2, 0.6))[1]))
    nsets.SetNetclass("Power", power)
    default = nsets.GetDefaultNetclass()
    default.SetTrackWidth(mm(0.3))
    default.SetClearance(mm(0.2))
    default.SetViaDiameter(mm(0.6))
    default.SetViaDrill(mm(0.3))
    for n in POWER_NETS:
        nsets.SetNetclassPatternAssignment(n, "Power")
    fps = []
    for ref, _, value, fp, m, _ in circuit.PARTS:
        lib, name = fp.split(":")
        own = Path(__file__).resolve().parent / "lib" / f"{lib}.pretty"      # parts KiCad does not ship (EPC2302)
        f = pcbnew.FootprintLoad(str(own if own.exists() else FPDIR / f"{lib}.pretty"), name)
        f.SetFPID(pcbnew.LIB_ID(lib, name))
        f.SetReference(ref)
        f.SetValue(value)
        f.SetPosition(vec(0, 0))
        for pad in f.Pads():
            num = pad.GetNumber()
            if m.get(num):
                pad.SetNet(nets[m[num]])
        fps.append((f, set(m.values())))
    global H
    place_at = PLACE or auto_place(fps)
    if PLACE:
        H = circuit.H
    for f, _ in fps:
        x, y, rot = place_at[f.GetReference()]
        f.SetPosition(vec(x, y))
        f.SetOrientationDegrees(rot)
        if getattr(circuit, "REFS_ON_FAB", False):
            f.Reference().SetLayer(pcbnew.F_Fab)
            f.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
            f.Reference().SetTextThickness(mm(0.1))
            f.Reference().SetPosition(f.GetPosition())
        board.Add(f)
    outline(board)
    zone(board, "GND", pcbnew.In1_Cu, (0.5, 0.5, W - 0.5, H - 0.5))   # ground plane, known to the router
    if ZONES_FIRST:                                  # let the router see the power pours as copper
        for net, prio, pts in POWER_ZONES:
            zone(board, net, pcbnew.F_Cu, pts, prio)
        for net, x, y in getattr(circuit, "VIAS", []):
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(vec(x, y))
            v.SetWidth(mm(0.6))
            v.SetDrill(mm(0.3))
            v.SetNet(board.FindNet(net))
            board.Add(v)
        board.Save(str(PCB))                         # the filler needs a board loaded from a file
        board = pcbnew.LoadBoard(str(PCB))
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.BuildConnectivity()
    for n in POWER_NETS:
        board.FindNet(n).SetNetClass(power)
    fanout(board, {f.GetReference() for f, _ in fps})   # a ground via by every SMD ground pad, before routing
    board.Save(str(PCB))
    for x0, y0, x1, y1 in getattr(circuit, "NO_TRACKS", []):   # keep signal tracks from cutting the power pours
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowCopperPour(False)
        z.SetLayer(pcbnew.F_Cu)
        z.Outline().NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            z.Outline().Append(vec(x, y))
        board.Add(z)                                  # in the router's file only, not in the saved board
    dsn = PCB.with_suffix(".dsn")
    pcbnew.ExportSpecctraDSN(board, str(dsn))
    for n in getattr(circuit, "PLANE_ONLY", []):      # already joined by the plane, vias and pours: nothing to route
        dsn.write_text(re.sub(r"(\(net " + re.escape(n) + r"\n)\s*\(pins [^()]*\)\n", r"\1", dsn.read_text()))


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
            if not p.IsOnCopperLayer():              # mask and paste openings
                continue
            bb = p.GetBoundingBox()
            boxes.append((p, [pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())]))
    placed = [(pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y))
              for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]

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
            if f.GetReference() not in refs or f.GetReference() in getattr(circuit, "NO_FANOUT", ()) or p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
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
                print(f"fanout: no room for a ground via at {f.GetReference()}.{p.GetNumber()}")
                continue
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


def drop_doubled_wires(ses: str) -> str:
    """Freerouting sometimes leaves a dead-end stub written twice (once reversed). Drop every wire
    that appears twice; the design-rule check afterwards proves nothing needed was removed."""
    wires = re.findall(r"\(wire\s*\(path (\S+) (\d+)\s+([-\d\s]+?)\)\s*\)", ses)
    count = {}
    for layer, width, pts in wires:
        p = tuple(pts.split())
        q = tuple(sum([list(p[i:i + 2]) for i in range(len(p) - 2, -1, -2)], []))
        key = (layer, width, min(p, q))
        count[key] = count.get(key, 0) + 1

    def keep(m):
        layer, width, pts = m.group(1), m.group(2), m.group(3)
        p = tuple(pts.split())
        q = tuple(sum([list(p[i:i + 2]) for i in range(len(p) - 2, -1, -2)], []))
        return "" if count[(layer, width, min(p, q))] > 1 else m.group(0)
    return re.sub(r"\(wire\s*\(path (\S+) (\d+)\s+([-\d\s]+?)\)\s*\)", keep, ses)


def bridge(board, ref, num, reach=4.0):
    """Join a pad the router left unconnected to the nearest via of its net, with a straight
    0.5 mm F.Cu track (the board's circuit.py lists these in BRIDGES; DRC checks the result)."""
    pad = next(p for p in board.FindFootprintByReference(ref).Pads() if p.GetNumber() == num)
    pc = pad.GetPosition()
    vias = [v for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T and v.GetNetCode() == pad.GetNetCode()]
    v = min(vias, key=lambda v: (v.GetPosition() - pc).EuclideanNorm())
    if pcbnew.ToMM((v.GetPosition() - pc).EuclideanNorm()) > reach:
        raise SystemExit(f"bridge: no {pad.GetNetname()} via within {reach} mm of {ref}.{num}")
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pc)
    t.SetEnd(v.GetPosition())
    t.SetWidth(mm(0.5))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(pad.GetNet())
    board.Add(t)


def finish():
    global H
    board = pcbnew.LoadBoard(str(PCB))
    H = round(pcbnew.ToMM(board.GetBoardEdgesBoundingBox().GetHeight()), 1)
    clean = Path("/tmp") / (PCB.stem + ".clean.ses")
    clean.write_text(drop_doubled_wires(PCB.with_suffix(".ses").read_text()))
    pcbnew.ImportSpecctraSES(board, str(clean))
    for ref, num in getattr(circuit, "BRIDGES", []):
        bridge(board, ref, num)
    for v in board.GetTracks():               # the session import can come back with drill = diameter
        if v.Type() == pcbnew.PCB_VIA_T and v.GetDrillValue() > 0:
            d = pcbnew.ToMM(v.GetDrillValue())
            w = pcbnew.ToMM(v.GetWidth(pcbnew.F_Cu))
            if w < d + 0.2:                       # keep the diameter the router planned with; shrink the drill
                v.SetDrill(mm(round(w - 0.3, 2)))
    for net, prio, pts in [] if ZONES_FIRST else POWER_ZONES:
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
    setup(sys.argv[2])
    {"place": place, "finish": finish}[sys.argv[1]]()
