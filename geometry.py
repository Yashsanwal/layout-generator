"""
geometry.py - basic shapes and maths used everywhere else.

All furniture is treated as an axis-aligned rectangle (Rect). The editor gives the
room, walls, doors and windows as WKT text such as "POLYGON ((0 0, 300 0, ...))",
which parse_polygons() turns into lists of (x, y) points.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import List, Tuple

Point = Tuple[float, float]


@dataclass(frozen=True)
class Rect:
    """An axis-aligned rectangle from (x0, y0) to (x1, y1)."""
    x0: float
    y0: float
    x1: float
    y1: float

    def grow(self, margin: float) -> "Rect":
        """The same rectangle, made bigger by `margin` on every side."""
        return Rect(self.x0 - margin, self.y0 - margin, self.x1 + margin, self.y1 + margin)


def bounding_box(points: List[Point]) -> Rect:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return Rect(min(xs), min(ys), max(xs), max(ys))


def overlaps(a: Rect, b: Rect) -> bool:
    """True if two rectangles overlap (just touching does not count)."""
    return (a.x0 < b.x1 - 0.01 and b.x0 < a.x1 - 0.01 and
            a.y0 < b.y1 - 0.01 and b.y0 < a.y1 - 0.01)


def gap_between(a: Rect, b: Rect) -> float:
    """Shortest distance between two rectangles (0 if they touch or overlap)."""
    dx = max(0, a.x0 - b.x1, b.x0 - a.x1)
    dy = max(0, a.y0 - b.y1, b.y0 - a.y1)
    return math.hypot(dx, dy)


def sample_points(r: Rect, step: float = 5) -> List[Point]:
    """A grid of test points covering the rectangle (used to check what's under it)."""
    step_x = min(step, max(0.5, r.x1 - r.x0))
    step_y = min(step, max(0.5, r.y1 - r.y0))
    points = []
    x = r.x0
    while x <= r.x1 + 1e-6:
        y = r.y0
        while y <= r.y1 + 1e-6:
            points.append((x, y))
            y += step_y
        x += step_x
    return points


def point_in_polygon(x: float, y: float, polygon: List[Point]) -> bool:
    """Standard ray-casting test: is (x, y) inside the polygon?"""
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def polygon_area(points: List[Point]) -> float:
    """Shoelace formula."""
    total = 0.0
    j = len(points) - 1
    for i in range(len(points)):
        total += (points[j][0] + points[i][0]) * (points[j][1] - points[i][1])
        j = i
    return abs(total / 2)


def convex_hull_area(points: List[Point]) -> float:
    """Area of the convex hull around a set of points (monotone-chain algorithm)."""
    pts = sorted(points)

    def cross(o: Point, a: Point, b: Point) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: List[Point] = []
    for q in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    upper: List[Point] = []
    for q in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    hull = lower[:-1] + upper[:-1]

    area = 0.0
    for i in range(len(hull)):
        x1, y1 = hull[i]
        x2, y2 = hull[(i + 1) % len(hull)]
        area += x1 * y2 - x2 * y1
    return abs(area) / 2


# ---- Reading the editor's WKT text -------------------------------------------------

_POINT = re.compile(r"-?[\d.]+ -?[\d.]+")


def parse_points(text: str) -> List[Point]:
    """'0 0, 300 0, 300 250' -> [(0, 0), (300, 0), (300, 250)]"""
    return [tuple(float(v) for v in m.split(" ")) for m in _POINT.findall(text or "")]


def parse_polygons(text: str) -> List[List[Point]]:
    """Split a POLYGON / MULTIPOLYGON string into separate point lists."""
    if not text or "EMPTY" in text:
        return []
    parts = re.split(r"\)\)\s*,\s*\(\(", text)
    polygons = [parse_points(part) for part in parts]
    return [p for p in polygons if len(p) >= 3]
