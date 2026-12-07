"""
room.py - the room shape and the placement rules.

Room is built from the editor's floorplan export (living area, walls, doors, windows).
Room.can_place() is the heart of the rules: it decides whether a piece may go
somewhere, using the same gap / clearance rules the editor checks.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from furniture import Piece
from geometry import (Point, Rect, bounding_box, gap_between, overlaps, parse_polygons,
                      point_in_polygon, polygon_area, sample_points)

MIN_GAP = 10           # a gap between two things must be 0 (touching) or at least 10
CORNER_GAP = 15        # same idea for inner (reflex) corners of the room
WINDOW_VIEW_DEPTH = 100  # no TV or showcase this far in front of a window


@dataclass
class Edge:
    """One straight wall of the room outline."""
    start: Point
    length: float
    direction: Point   # unit vector along the wall
    normal: Point      # unit vector pointing into the room


class NoRoom(Exception):
    pass


class Room:
    def __init__(self, floorplan: dict):
        living = parse_polygons(floorplan.get("living"))
        if not living:
            raise NoRoom("floorplan has no living area")
        points = living[0]
        if len(points) > 1 and points[0] == points[-1]:
            points = points[:-1]   # drop the repeated closing point
        self.points: List[Point] = points

        # Internal wall pieces (pillars, stubs) that stick into the room.
        self.walls = [bounding_box(p) for p in parse_polygons(floorplan.get("wall"))]
        self.walls = [w for w in self.walls if self.contains((w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2)]

        side_doors = parse_polygons(floorplan.get("door"))
        all_doors = side_doors + parse_polygons(floorplan.get("front_door"))
        windows = parse_polygons(floorplan.get("window"))

        self.door_swings = [z.grow(4) for z in self.opening_zones(all_doors)]
        self.side_door_zones = self.opening_zones(side_doors)
        self.windows = [bounding_box(w) for w in windows]
        self.window_views = self.opening_zones(windows, depth=WINDOW_VIEW_DEPTH)

        self.area = polygon_area(points)
        self.bounds = bounding_box(points)
        # Inner corners: 3 of the 4 diagonal neighbours are inside the room.
        self.inner_corners = [
            (x, y) for (x, y) in points
            if sum(self.contains(x + a * 2, y + b * 2)
                   for a, b in [(1, 1), (1, -1), (-1, 1), (-1, -1)]) == 3
        ]

    # ---- Basic tests ---------------------------------------------------------------

    def contains(self, x: float, y: float) -> bool:
        """Inside the room outline."""
        return point_in_polygon(x, y, self.points)

    def is_floor(self, x: float, y: float) -> bool:
        """Inside the room and not inside an internal wall."""
        if not self.contains(x, y):
            return False
        return not any(w.x0 < x < w.x1 and w.y0 < y < w.y1 for w in self.walls)

    def fits_inside(self, r: Rect) -> bool:
        shrunk = Rect(r.x0 + 0.5, r.y0 + 0.5, r.x1 - 0.5, r.y1 - 0.5)
        return all(self.is_floor(x, y) for x, y in sample_points(shrunk))

    def _all_same(self, r: Rect) -> bool:
        """The strip is either all floor or all wall - no thin slivers."""
        values = [self.is_floor(x, y) for x, y in sample_points(r, 2.5)]
        return all(values) or not any(values)

    def no_thin_wall_gap(self, r: Rect, d: float = 9.5) -> bool:
        """Around the piece, there must be no gap to a wall smaller than 10."""
        strips = [
            Rect(r.x0 - d, r.y0 + 0.5, r.x0 - 0.5, r.y1 - 0.5),   # left
            Rect(r.x1 + 0.5, r.y0 + 0.5, r.x1 + d, r.y1 - 0.5),   # right
            Rect(r.x0 + 0.5, r.y0 - d, r.x1 - 0.5, r.y0 - 0.5),   # top
            Rect(r.x0 + 0.5, r.y1 + 0.5, r.x1 - 0.5, r.y1 + d),   # bottom
            Rect(r.x0 - d, r.y0 - d, r.x0 - 0.5, r.y0 - 0.5),     # four corners
            Rect(r.x1 + 0.5, r.y0 - d, r.x1 + d, r.y0 - 0.5),
            Rect(r.x0 - d, r.y1 + 0.5, r.x0 - 0.5, r.y1 + d),
            Rect(r.x1 + 0.5, r.y1 + 0.5, r.x1 + d, r.y1 + d),
        ]
        return all(self._all_same(s) for s in strips)

    def opening_zones(self, openings: List[List[Point]], depth: Optional[float] = None) -> List[Rect]:
        """For each door/window, the area just inside the room in front of it.
        By default the zone is as deep as the opening is wide (a door swing)."""
        zones = []
        for pts in openings:
            b = bounding_box(pts)
            vertical = (b.x1 - b.x0) < (b.y1 - b.y0)
            width = (b.y1 - b.y0) if vertical else (b.x1 - b.x0)
            dd = depth or width
            if vertical:
                ym = (b.y0 + b.y1) / 2
                if self.contains(b.x0 - 1, ym):
                    zones.append(Rect(b.x0 - dd, b.y0, b.x0, b.y1))
                else:
                    zones.append(Rect(b.x1, b.y0, b.x1 + dd, b.y1))
            else:
                xm = (b.x0 + b.x1) / 2
                if self.contains(xm, b.y0 - 1):
                    zones.append(Rect(b.x0, b.y0 - dd, b.x1, b.y0))
                else:
                    zones.append(Rect(b.x0, b.y1, b.x1, b.y1 + dd))
        return zones

    def edges(self) -> List[Edge]:
        out = []
        n = len(self.points)
        for i in range(n):
            a, b = self.points[i], self.points[(i + 1) % n]
            length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
            if length < 1:
                continue
            d = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
            normal = (-d[1], d[0])
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if not self.contains(mid[0] + normal[0], mid[1] + normal[1]):
                normal = (-normal[0], -normal[1])
            out.append(Edge(a, length, d, normal))
        return out

    # ---- The placement rules -------------------------------------------------------

    def can_place(self, piece: Piece, placed: List[Piece]) -> bool:
        """May `piece` go where it is, given the pieces already `placed`?
        (Cheap checks come first; the result is the same in any order.)"""
        r = piece.rect()

        # Not in a door's swing area.
        if any(overlaps(z, r) for z in self.door_swings):
            return False

        # Against other furniture: no overlap, no small gap, keep their clearance
        # free, and keep our own clearance free of them.
        mine = piece.clearance_zones()
        for other in placed:
            q = other.rect()
            if overlaps(q, r):
                return False
            if 0.01 < gap_between(q, r) < MIN_GAP:
                return False
            if any(overlaps(z, r) for z in other.clearance_zones()):
                return False
            if any(overlaps(z, q) for z in mine):
                return False

        # Windows and internal walls: touch them or stay 10+ away.
        for w in self.windows + self.walls:
            if 0.01 < gap_between(w, r) < MIN_GAP:
                return False
        for (px, py) in self.inner_corners:
            if 0.01 < gap_between(Rect(px, py, px, py), r) < CORNER_GAP:
                return False

        # TVs and showcases don't block the view out of a window.
        if piece.kind in ("tv", "showcase") and any(overlaps(z, r) for z in self.window_views):
            return False
        if piece.kind == "showcase" and any(gap_between(w, r) < 0.01 for w in self.windows):
            return False

        # Fully on the floor, with no thin gaps to the walls.
        return self.fits_inside(r) and self.no_thin_wall_gap(r)
