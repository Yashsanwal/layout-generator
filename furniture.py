"""
furniture.py - the furniture catalogue and a placed piece of furniture.

Each Piece has a centre (cx, cy), a length along its back and a depth, and the
direction it faces (fx, fy), which is one of (0, 1), (0, -1), (1, 0) or (-1, 0).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional

from geometry import Rect


@dataclass(frozen=True)
class FurnitureType:
    id: int              # inventory id in the editor
    name: str            # editor display name ("Sofa", "Couch", ...)
    type: str            # editor type code
    clearance: Optional[str]  # free space needed: "front", "all" or None


CATALOGUE: Dict[str, FurnitureType] = {
    "tv":           FurnitureType(1, "TV", "tv", "front"),
    "couch":        FurnitureType(3, "Couch", "couch", "front"),
    "sofa":         FurnitureType(4, "Sofa", "couch", "front"),
    "showcase":     FurnitureType(6, "Showcase", "showcase", "front"),
    "center_table": FurnitureType(7, "Center table", "center_table", "all"),
    "side_table":   FurnitureType(8, "Side table", "side_table", "front"),
    "vase":         FurnitureType(9, "Vase table", "vase_table", None),
    "dining":       FurnitureType(11, "Dining table medium", "dining_set", "all"),
}

CLEARANCE = 20  # cm of free space kept in front of (or around) a piece


# eq=False: two pieces are only "the same" if they are the same object.
@dataclass(eq=False)
class Piece:
    kind: str          # key into CATALOGUE
    cx: float          # centre x
    cy: float          # centre y
    length: float      # size along the back
    depth: float       # size front-to-back
    fx: float          # facing direction x
    fy: float          # facing direction y
    optional: bool = False   # may be dropped if it causes a problem
    label: str = ""          # editor name, e.g. "Sofa2" (set by to_editor_json)

    def rect(self) -> Rect:
        """The footprint on the floor."""
        faces_up_or_down = abs(self.fy) > 0.5
        w, h = (self.length, self.depth) if faces_up_or_down else (self.depth, self.length)
        return Rect(self.cx - w / 2, self.cy - h / 2, self.cx + w / 2, self.cy + h / 2)

    def clearance_zones(self) -> List[Rect]:
        """Space that must stay free so the piece can be used."""
        r = self.rect()
        need = CATALOGUE[self.kind].clearance
        if not need:
            return []
        if need == "all":
            return [r.grow(CLEARANCE)]
        if self.fx > 0.5:
            return [Rect(r.x1, r.y0, r.x1 + CLEARANCE, r.y1)]
        if self.fx < -0.5:
            return [Rect(r.x0 - CLEARANCE, r.y0, r.x0, r.y1)]
        if self.fy > 0.5:
            return [Rect(r.x0, r.y1, r.x1, r.y1 + CLEARANCE)]
        return [Rect(r.x0, r.y0 - CLEARANCE, r.x1, r.y0)]


def angle_of(fx: float, fy: float) -> int:
    """Editor rotation angle for a facing direction."""
    if fy > 0.5:
        return 0
    if fy < -0.5:
        return 180
    if fx < -0.5:
        return 90
    return 270


def to_editor_json(pieces: List[Piece]) -> List[dict]:
    """Convert pieces to the editor's furniture JSON. Also gives each piece its label."""
    counts: Counter = Counter()
    out = []
    for p in pieces:
        t = CATALOGUE[p.kind]
        counts[t.id] += 1
        p.label = f"{t.name}{counts[t.id]}"
        out.append({
            "inventory_id": t.id,
            "instance_id": counts[t.id],
            "name": t.name,
            "type": t.type,
            "x": p.cx,
            "y": p.cy,
            "bbox_size_x": p.length,
            "bbox_size_y": p.depth,
            "angle": angle_of(p.fx, p.fy),
            "annotation": p.label,
        })
    return out
