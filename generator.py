"""
generator.py - the main loop: pick a room, design a layout, let the editor score it,
fix problems, and save only clean layouts.

Rules this follows (same as the JavaScript version):
  * Save only when the editor shows 0 violations and heuristic loss below 1.
  * On a "small gap" warning: click "Stay & fix", drop the optional piece, try again.
    Never click "Save anyway".
  * Rooms that can't be solved cleanly are skipped.
"""
from __future__ import annotations

import random
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import List

from editor import Editor
from furniture import Piece, to_editor_json
from room import NoRoom, Room
from templates import (Candidate, add_extras, armchair_candidates, facing_candidates,
                       l_candidates, tv_candidates, two_armchair_candidates,
                       u_shape_candidates)

MAX_CANDIDATES_PER_ROOM = 4
MAX_FIX_ATTEMPTS = 6

_NAME = re.compile(r"(?:Sofa|Couch|Side table|Center table|Vase table|Showcase|TV|Dining table medium)\d+")


@dataclass
class Settings:
    count: int = 30            # layouts to save
    seconds: float = 60        # minimum time between two saves
    style: str = "mix"         # see STYLES below
    dining: str = "auto"       # "auto", "yes" (always) or "no" (never)


L_SHARE = 0.93   # in the "mix" style, about 93% of layouts are corner L

# Style name -> function that finds arrangements of that style in a room.
STYLES = {
    "L": l_candidates,                                   # corner L sofa set
    "chair": armchair_candidates,                        # sofa + armchair in a corner
    "chairs": two_armchair_candidates,                   # sofa facing two armchairs
    "U": u_shape_candidates,                             # 2 sofas + 2 armchairs
    "tv": tv_candidates,                                 # TV wall + sofa
    "face": lambda r: [c for c in facing_candidates(r) if c.kind == "face"],
    "narrow": lambda r: [c for c in facing_candidates(r) if c.kind == "narrow"],
}
STYLE_CHOICES = ["mix", *STYLES, "any"]   # "any" = a random style for each room


@dataclass
class Progress:
    saved: int = 0
    rooms: int = 0
    kinds: Counter = field(default_factory=Counter)
    last_save: float = 0.0
    stop: bool = False         # set by Ctrl+C: stop after the current room


def names_in(text: str) -> List[str]:
    """Furniture labels mentioned in an editor message, e.g. ['Sofa1', 'Couch2']."""
    return _NAME.findall(text)


def count_kind(pieces: List[Piece], kind: str) -> int:
    return sum(1 for p in pieces if p.kind == kind)


def without(pieces: List[Piece], remove: List[Piece]) -> List[Piece]:
    return [p for p in pieces if p not in remove]


def drop_last_optional(pieces: List[Piece]) -> bool:
    """Remove the last optional piece. Returns False if there is none."""
    for i in range(len(pieces) - 1, -1, -1):
        if pieces[i].optional:
            del pieces[i]
            return True
    return False


def best_of(pool: List[Candidate]) -> List[Candidate]:
    random.shuffle(pool)                                  # random tie-break...
    pool.sort(key=lambda c: (-c.score, c.symmetry))      # ...best first
    return pool[:3]


def pick_candidates(room: Room, settings: Settings) -> List[Candidate]:
    if settings.style == "mix":
        if random.random() < L_SHARE:
            order = [l_candidates]
        else:   # TV wall or facing / narrow, in random order
            order = random.choice([[tv_candidates, facing_candidates],
                                   [facing_candidates, tv_candidates]])
        return [c for find in order for c in best_of(find(room))]
    if settings.style == "any":
        # Try the styles in random order; use the first one that fits this room.
        for name in random.sample(list(STYLES), len(STYLES)):
            found = best_of(STYLES[name](room))
            if found:
                return found
        return []
    return best_of(STYLES[settings.style](room))


def solve_room(editor: Editor, settings: Settings, progress: Progress, log: List[str]) -> str:
    try:
        room = Room(editor.floorplan())
    except NoRoom:
        return "noroom"

    for cand in pick_candidates(room, settings)[:MAX_CANDIDATES_PER_ROOM]:
        pieces = add_extras(room, cand.pieces,
                            want_dining=settings.dining == "auto" and cand.kind != "L",
                            force_dining=settings.dining == "yes")
        if settings.dining == "yes" and count_kind(pieces, "dining") == 0:
            log.append(f"{cand.kind}: no room for a dining table")
            continue

        for _ in range(MAX_FIX_ATTEMPTS):
            score = editor.load_layout(to_editor_json(pieces))
            log.append(f"{cand.kind}: {score.summary()}")

            # ---- Clean: save it (after waiting for the pace) ----
            if score.ok():
                wait = progress.last_save + settings.seconds - time.time()
                if wait > 0:
                    editor.wait(int(wait * 1000))
                seen = len(editor.dialogs)
                editor.click("Save and next random layout")
                editor.wait(1500)
                gap = editor.gap_warning()
                if gap is None:
                    if any("cancelled" in m for m in editor.dialogs[seen:]):
                        return "CANCELLED"
                    progress.last_save = time.time()
                    progress.kinds[cand.kind] += 1
                    return f"SAVED {cand.kind} ({score.summary()})"

                # Small-gap warning: fix it, never "Save anyway".
                log.append("GAP " + gap[:120])
                editor.click("Stay & fix")
                editor.wait(600)
                culprits = [p for p in pieces if p.optional and p.label in names_in(gap)]
                if culprits:
                    pieces = without(pieces, culprits)
                elif not drop_last_optional(pieces):
                    break
                continue

            # ---- Violations: remove the pieces the editor names ----
            if score.violations is None or score.violations > 0:
                named = names_in(score.violation_text)
                bad = [p for p in pieces if p.label in named]
                if any(not p.optional for p in bad):
                    optional_bad = [p for p in bad if p.optional]
                    if not optional_bad:
                        break          # a required piece is the problem: next candidate
                    pieces = without(pieces, optional_bad)
                elif bad:
                    pieces = without(pieces, bad)
                elif not drop_last_optional(pieces):
                    break
                continue

            # ---- Loss too high: add more extras if possible ----
            if score.total is not None and score.total >= 1:
                more = add_extras(room, pieces, want_dining=False)
                if len(more) > len(pieces):
                    pieces = more
                    continue
                break
    return "FAIL"


def run(editor: Editor, settings: Settings, progress: Progress, report=print) -> None:
    max_rooms = settings.count * 15
    progress.last_save = time.time() - settings.seconds   # first save can happen at once
    editor.answer_dialogs(True)
    try:
        editor.find_good_room()
        while progress.saved < settings.count and progress.rooms < max_rooms and not progress.stop:
            if not editor.is_ready():
                report("The editor isn't ready (signed out?). Sign in in the browser window...")
                while not editor.is_ready():
                    editor.wait(3000)
                editor.find_good_room()

            progress.rooms += 1
            log: List[str] = []
            try:
                result = solve_room(editor, settings, progress, log)
            except Exception as e:   # keep going on one bad room
                result = f"ERROR {e}"
            report(f"Room {progress.rooms}: {result}")

            if result.startswith("SAVED"):
                progress.saved += 1
                report(f"  saved {progress.saved}/{settings.count}  "
                       f"{dict(progress.kinds)}  {editor.under_review()}")
                if progress.saved >= settings.count:
                    break
                editor.wait(1000)
            else:
                editor.click("^Clear all$")
            editor.find_good_room()
    finally:
        editor.answer_dialogs(False)
