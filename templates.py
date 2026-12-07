"""
templates.py - the layout styles, and filling free space with extras.

Each *_candidates() function tries one style at many positions in the room and
returns every arrangement whose required pieces all fit:

  l_candidates()             corner L sofa set (the main style)
  armchair_candidates()      sofa + armchair in a corner
  two_armchair_candidates()  sofa facing two armchairs
  u_shape_candidates()       2 sofas facing each other + 2 armchairs
  tv_candidates()            TV on a wall with a sofa facing it
  facing_candidates()        two sofas facing each other (or a narrow room)

add_extras() then adds vases, showcases and (optionally) a dining set.

Positions are given in a local "frame": u runs along a wall, v runs into the room.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, List, Optional

from furniture import Piece
from geometry import Point, convex_hull_area, gap_between
from room import Room

SOFA_LENGTHS = (80, 70)   # try the long sofa first, then the short one


@dataclass
class Candidate:
    kind: str            # "L", "chair", "chairs", "U", "tv", "face" or "narrow"
    pieces: List[Piece]
    symmetry: float      # distance from the middle of the wall (smaller is nicer)
    score: float         # more couches / side tables is better


# ---- Helpers -----------------------------------------------------------------------

def wall_frame(start: Point, d: Point, n: Point) -> Callable[..., Piece]:
    """Returns make(kind, u, v, length, depth, face, optional) that places a piece
    u along the wall and v into the room. face is 'in', 'out', '+u' or '-u'."""
    def make(kind, u, v, length, depth, face, optional=False) -> Piece:
        cx = start[0] + d[0] * u + n[0] * v
        cy = start[1] + d[1] * u + n[1] * v
        f = {"in": n, "out": (-n[0], -n[1]), "+u": d, "-u": (-d[0], -d[1])}[face]
        return Piece(kind, cx, cy, length, depth, f[0], f[1], optional)
    return make


def build(room: Room, spec: List[Piece]) -> Optional[List[Piece]]:
    """Place pieces in order. Optional ones are skipped if they don't fit;
    if a required one doesn't fit the whole arrangement fails (None)."""
    placed: List[Piece] = []
    for piece in spec:
        if room.can_place(piece, placed):
            placed.append(piece)
        elif not piece.optional:
            return None
    return placed


def count(pieces: List[Piece], *kinds: str) -> int:
    return sum(1 for p in pieces if p.kind in kinds)


def on_5cm_grid(x: float, y: float) -> bool:
    return x % 5 == 0 and y % 5 == 0


# ---- Style 1: TV wall --------------------------------------------------------------

def tv_candidates(room: Room) -> List[Candidate]:
    out = []
    for e in room.edges():
        if e.length < 60:
            continue
        make = wall_frame(e.start, e.direction, e.normal)
        c = 30
        while c <= e.length - 30:
            if on_5cm_grid(e.start[0] + e.direction[0] * c, e.start[1] + e.direction[1] * c):
                for sl in SOFA_LENGTHS:
                    spec = [
                        make("tv", c, 10, 50, 20, "in"),
                        make("center_table", c, 55, 40, 20, "in"),
                        make("sofa", c, 100, sl, 20, "out"),
                        make("couch", c - 50, 55, 30, 20, "+u", True),
                        make("couch", c + 50, 55, 30, 20, "-u", True),
                        make("side_table", c - sl / 2 - 10, 100, 20, 20, "out", True),
                        make("side_table", c + sl / 2 + 10, 100, 20, 20, "out", True),
                        make("vase", c - 45, 10, 20, 20, "in", True),
                        make("vase", c + 45, 10, 20, 20, "in", True),
                    ]
                    placed = build(room, spec)
                    if placed and count(placed, "couch") >= 1:
                        out.append(Candidate("tv", placed, abs(c - e.length / 2), count(placed, "couch")))
                        break
            c += 5
    return out


# ---- Corner styles (built from a convex room corner) ------------------------------
#
# In a corner, a runs along one wall and b along the other. spec_fn(make, sofa_len, o)
# returns the pieces; `o` is 0 for the long sofa and -5 for the short one.

def corner_candidates(room: Room, kind: str, spec_fn, accept, score_fn) -> List[Candidate]:
    out = []
    pts = room.points
    n = len(pts)
    for i in range(n):
        corner, nxt, prev = pts[i], pts[(i + 1) % n], pts[(i - 1) % n]
        l1 = math.hypot(nxt[0] - corner[0], nxt[1] - corner[1])
        l2 = math.hypot(prev[0] - corner[0], prev[1] - corner[1])
        if l1 < 1 or l2 < 1:
            continue
        d1 = ((nxt[0] - corner[0]) / l1, (nxt[1] - corner[1]) / l1)    # along one wall
        d2 = ((prev[0] - corner[0]) / l2, (prev[1] - corner[1]) / l2)  # along the other
        # Only convex corners (the room is on the inside of the angle).
        if not room.contains(corner[0] + (d1[0] + d2[0]) * 2, corner[1] + (d1[1] + d2[1]) * 2):
            continue

        for o1 in (0, 5):
            for o2 in (0, 5):     # try the corner itself and 5 cm away from each wall
                C = (corner[0] + d1[0] * o2 + d2[0] * o1, corner[1] + d1[1] * o2 + d2[1] * o1)
                found = False
                for D1, D2 in ((d1, d2), (d2, d1)):   # both mirror images
                    def make(kind_, a, b, length, depth, face, optional=False, D1=D1, D2=D2, C=C):
                        cx = C[0] + D1[0] * a + D2[0] * b
                        cy = C[1] + D1[1] * a + D2[1] * b
                        f = {"+a": D1, "-a": (-D1[0], -D1[1]),
                             "+b": D2, "-b": (-D2[0], -D2[1])}[face]
                        return Piece(kind_, cx, cy, length, depth, f[0], f[1], optional)

                    for sl in SOFA_LENGTHS:
                        o = 0 if sl == 80 else -5
                        placed = build(room, spec_fn(make, sl, o))
                        if placed and accept(placed):
                            out.append(Candidate(kind, placed, 0, score_fn(placed)))
                            found = True
                            break
                if found:
                    break   # this offset worked; move on to the next o1
    return out


def l_candidates(room: Room) -> List[Candidate]:
    """Corner L sofa set: plant at the joint, two sofas, 40x40 centre table,
    couches on the open sides, side tables at the ends."""
    def spec(make, sl, o):
        return [
            make("vase", 10, 10, 20, 20, "+b", True),         # plant at the joint
            make("sofa", 60 + o, 10, sl, 20, "+b"),           # sofa along wall 1
            make("sofa", 10, 60 + o, sl, 20, "+a"),           # sofa along wall 2
            make("center_table", 65, 65, 40, 40, "+b"),       # 40x40 centre table
            make("couch", 115, 65, 30, 20, "-a", True),       # couches on open sides
            make("couch", 65, 115, 30, 20, "-b", True),
            make("side_table", 110 + 2 * o, 10, 20, 20, "+b", True),
            make("side_table", 10, 110 + 2 * o, 20, 20, "+a", True),
        ]
    return corner_candidates(room, "L", spec,
                             accept=lambda p: count(p, "couch") >= 1,
                             score_fn=lambda p: count(p, "couch") + 0.5 * count(p, "side_table"))


def armchair_candidates(room: Room) -> List[Candidate]:
    """Sofa + armchair in a corner: sofa on one wall, armchair on the other,
    plant at the joint, side table beside the chair."""
    def spec(make, sl, o):
        return [
            make("vase", 10, 10, 20, 20, "+b", True),
            make("sofa", 60 + o, 10, sl, 20, "+b"),
            make("couch", 10, 35, 30, 20, "+a"),              # the armchair
            make("center_table", 65, 65, 40, 40, "+b"),
            make("side_table", 10, 60, 20, 20, "+a", True),
            make("side_table", 110 + 2 * o, 10, 20, 20, "+b", True),
        ]
    return corner_candidates(room, "chair", spec,
                             accept=lambda p: True,
                             score_fn=lambda p: count(p, "side_table", "vase"))


# ---- Wall styles (built along one wall) --------------------------------------------
#
# u runs along the wall, v into the room. spec_fn(make, c, sofa_len) returns the pieces
# for a set centred at u = c.

def edge_candidates(room: Room, kind: str, min_length: float, margin: float,
                    spec_fn, score_fn) -> List[Candidate]:
    out = []
    for e in room.edges():
        if e.length < min_length:
            continue
        make = wall_frame(e.start, e.direction, e.normal)
        c = margin
        while c <= e.length - margin:
            if on_5cm_grid(e.start[0] + e.direction[0] * c, e.start[1] + e.direction[1] * c):
                for sl in SOFA_LENGTHS:
                    placed = build(room, spec_fn(make, c, sl))
                    if placed:
                        out.append(Candidate(kind, placed, abs(c - e.length / 2), score_fn(placed)))
                        break
            c += 5
    return out


def two_armchair_candidates(room: Room) -> List[Candidate]:
    """Sofa on a wall facing two armchairs, with a side table between the chairs."""
    def spec(make, c, sl):
        return [
            make("sofa", c, 10, sl, 20, "in"),
            make("center_table", c, 65, 40, 40, "in"),
            make("couch", c - 25, 120, 30, 20, "out"),
            make("couch", c + 25, 120, 30, 20, "out"),
            make("side_table", c, 120, 20, 20, "out", True),
            make("side_table", c - sl / 2 - 10, 10, 20, 20, "in", True),
            make("side_table", c + sl / 2 + 10, 10, 20, 20, "in", True),
        ]
    return edge_candidates(room, "chairs", 100, 45, spec,
                           score_fn=lambda p: count(p, "side_table"))


def u_shape_candidates(room: Room) -> List[Candidate]:
    """U-shape: two armchairs on a wall with side tables, two sofas facing each other,
    centre table in the middle. Tried wide (sofas 150 apart) and compact (120 apart)."""
    def spec(half_gap):
        def make_spec(make, c, sl):
            return [
                make("couch", c - 25, 10, 30, 20, "in"),
                make("couch", c + 25, 10, 30, 20, "in"),
                make("center_table", c, 80, 40, 40, "in"),
                make("sofa", c - half_gap, 80, sl, 20, "+u"),
                make("sofa", c + half_gap, 80, sl, 20, "-u"),
                make("side_table", c, 10, 20, 20, "in", True),
                make("side_table", c - 50, 10, 20, 20, "in", True),
                make("side_table", c + 50, 10, 20, 20, "in", True),
            ]
        return make_spec
    score = lambda p: count(p, "side_table")
    return (edge_candidates(room, "U", 190, 90, spec(75), score) +
            edge_candidates(room, "U", 150, 75, spec(60), score))


# ---- Style 3: facing sofas / narrow room -------------------------------------------

def facing_candidates(room: Room) -> List[Candidate]:
    out = []
    for e in room.edges():
        if e.length < 100:
            continue
        make = wall_frame(e.start, e.direction, e.normal)
        c = 45
        while c <= e.length - 45:
            wx = e.start[0] + e.direction[0] * c
            wy = e.start[1] + e.direction[1] * c
            if on_5cm_grid(wx, wy):
                # How far is it straight across the room from here?
                width = 0
                while width < 400 and room.is_floor(wx + e.normal[0] * (width + 0.5),
                                                    wy + e.normal[1] * (width + 0.5)):
                    width += 1

                for sl in SOFA_LENGTHS:
                    spec = None
                    if 110 <= width <= 140:      # narrow room: sofas on both long walls
                        depth = min(40, math.floor((width - 90) / 10) * 10)
                        if depth < 20:
                            continue
                        mid = math.floor(width / 10 + 0.5) * 5
                        spec = [
                            make("sofa", c, 10, sl, 20, "in"),
                            make("center_table", c, mid, 40, depth, "in"),
                            make("sofa", c, width - 10, sl, 20, "out"),
                            make("side_table", c - sl / 2 - 10, 10, 20, 20, "in", True),
                            make("side_table", c + sl / 2 + 10, width - 10, 20, 20, "out", True),
                            make("vase", c + sl / 2 + 10, 10, 20, 20, "in", True),
                            make("vase", c - sl / 2 - 10, width - 10, 20, 20, "out", True),
                        ]
                    elif width > 170:            # wide room: two facing sofas + couches
                        spec = [
                            make("sofa", c, 10, sl, 20, "in"),
                            make("center_table", c, 65, 40, 40, "in"),
                            make("sofa", c, 120, sl, 20, "out"),
                            make("couch", c - 50, 65, 30, 20, "+u", True),
                            make("couch", c + 50, 65, 30, 20, "-u", True),
                            make("side_table", c - sl / 2 - 10, 10, 20, 20, "in", True),
                            make("side_table", c + sl / 2 + 10, 10, 20, 20, "in", True),
                        ]
                    if not spec:
                        continue
                    placed = build(room, spec)
                    if placed:
                        kind = "narrow" if width <= 170 else "face"
                        out.append(Candidate(kind, placed, abs(c - e.length / 2),
                                             count(placed, "couch", "side_table")))
                        break
            c += 5
    return out


# ---- Extras: vases, showcases, dining ----------------------------------------------

def covered_area(pieces: List[Piece]) -> float:
    corners = []
    for p in pieces:
        r = p.rect()
        corners += [(r.x0, r.y0), (r.x1, r.y0), (r.x0, r.y1), (r.x1, r.y1)]
    return convex_hull_area(corners)


def extra_options(room: Room) -> List[Piece]:
    """Every spot where an extra piece could go."""
    out = []
    for e in room.edges():
        make = wall_frame(e.start, e.direction, e.normal)
        u = 10
        while u <= e.length - 10:
            out.append(make("vase", u, 10, 20, 20, "in", True))
            u += 5
        for length in (80, 60, 40):
            u = length / 2
            while u <= e.length - length / 2:
                out.append(make("showcase", u, 10, length, 20, "in", True))
                out.append(make("showcase", u, 5, length, 10, "in", True))
                u += 5
    b = room.bounds
    x = b.x0 + 15
    while x <= b.x1 - 15:
        y = b.y0 + 15
        while y <= b.y1 - 15:
            out.append(Piece("dining", x, y, 30, 50, 0, 1, True))
            out.append(Piece("dining", x, y, 30, 50, 1, 0, True))
            y += 5
        x += 5
    return out


EXTRA_LIMITS = {"vase": 3, "showcase": 2, "dining": 1}
TARGET_COVERAGE = 0.86


def add_extras(room: Room, pieces: List[Piece], want_dining, force_dining: bool = False) -> List[Piece]:
    """want_dining: add a dining set near the side door (within 70) if one fits.
    force_dining: add it wherever it fits (nearest the side door) and make it required."""
    pieces = list(pieces)
    options = extra_options(room)

    if want_dining or force_dining:
        best, best_dist = None, 1e9
        for f in options:
            if f.kind != "dining":
                continue
            r = f.rect()
            d = min(gap_between(z, r) for z in room.side_door_zones) if room.side_door_zones else 0
            if d < best_dist and room.can_place(f, pieces):
                best, best_dist = f, d
        if best and (best_dist < 70 or force_dining):
            if force_dining:
                best.optional = False
            pieces.append(best)

    # Then up to 5 vases/showcases, each time the one that spreads the layout most.
    for _ in range(5):
        coverage = covered_area(pieces) / room.area
        if coverage >= TARGET_COVERAGE:
            break
        best, best_gain = None, 0.0
        for f in options:
            if f.kind == "dining" or count(pieces, f.kind) >= EXTRA_LIMITS[f.kind]:
                continue
            if not room.can_place(f, pieces):
                continue
            gain = covered_area(pieces + [f]) / room.area - coverage
            if f.kind == "showcase":
                gain *= 1.3   # showcases are preferred a little
            if gain > best_gain + 0.005:
                best, best_gain = f, gain
        if not best:
            break
        pieces.append(best)
    return pieces
