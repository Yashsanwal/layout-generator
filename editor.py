"""
editor.py - everything that talks to the Layout Editor web page.

Uses Playwright to control a real Chrome window. All page access goes through the
editor's own controls: its buttons, its JSON box (logged by the editor as
load_layout_json) and its LayoutEditorBridge object. Scores are read from the
editor's own panel, so the editor stays the judge of every layout.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import List, Optional

from playwright.sync_api import Dialog, Page

from geometry import bounding_box, parse_points, parse_polygons


@dataclass
class Score:
    """What the editor's score panel says about the current layout."""
    pieces: int
    violations: Optional[int]   # None if it could not be read
    violation_text: str         # first few violation lines
    heuristics: str             # non-zero heuristic terms, e.g. "H2_balance=0.31"
    total: Optional[float]      # HEURISTIC TOTAL (the loss)

    def ok(self) -> bool:
        return self.violations == 0 and self.total is not None and self.total < 1

    def summary(self) -> str:
        return (f"{self.pieces} pieces, {self.violations} violations, loss {self.total}"
                + (f" [{self.violation_text}]" if self.violation_text else ""))


class Editor:
    def __init__(self, page: Page):
        self.page = page
        self.dialogs: List[str] = []   # every pop-up seen while answering them

    # ---- Small helpers ---------------------------------------------------------------

    def wait(self, ms: int) -> None:
        # page.wait_for_timeout (not time.sleep) so pop-ups keep being handled.
        self.page.wait_for_timeout(ms)

    def is_ready(self) -> bool:
        """Signed in and the editor has loaded."""
        try:
            return self.page.evaluate("""() =>
                typeof LayoutEditorBridge !== 'undefined' &&
                [...document.querySelectorAll('button')]
                    .some(b => /Load Random Floorplan/.test(b.innerText))""")
        except Exception:
            return False   # page is navigating

    def click(self, pattern: str) -> bool:
        """Click the visible button whose text matches the regex `pattern`."""
        return self.page.evaluate("""(src) => {
            const re = new RegExp(src);
            const b = [...document.querySelectorAll('button')]
                .find(b => re.test(b.innerText.trim()) && b.offsetParent);
            if (!b) return false;
            b.click();
            return true;
        }""", pattern)

    def under_review(self) -> str:
        text = self.page.evaluate("() => document.body.innerText")
        m = re.search(r"Under review: \d+", text)
        return m.group(0) if m else ""

    # ---- Pop-ups -------------------------------------------------------------------

    def answer_dialogs(self, on: bool) -> None:
        """While a run is active, answer the editor's pop-ups automatically."""
        if on:
            self.page.on("dialog", self._on_dialog)
        else:
            self.page.remove_listener("dialog", self._on_dialog)

    def _on_dialog(self, dialog: Dialog) -> None:
        msg = dialog.message
        if dialog.type == "confirm":
            self.dialogs.append("C:" + msg)
            # "Save a layout without TV?" -> the editor wants Cancel to continue.
            if re.search("without TV", msg, re.I):
                dialog.dismiss()
            else:
                dialog.accept()
        elif dialog.type == "alert":
            cancelled = " [cancelled]" if re.search("must be", msg, re.I) else ""
            self.dialogs.append("A:" + msg + cancelled)
            dialog.accept()
        elif dialog.type == "prompt":
            self.dialogs.append("P:" + msg)
            dialog.accept(dialog.default_value)
        else:
            dialog.accept()

    # ---- Rooms -----------------------------------------------------------------------

    def floorplan(self) -> dict:
        return self.page.evaluate("() => LayoutEditorBridge.makeFloorplanExportObject()")

    def find_good_room(self, tries: int = 15, max_door: float = 40) -> bool:
        """Load random floorplans until one is big enough (150x150+), simple
        (8 corners or fewer) and has no door wider than `max_door`."""
        for _ in range(tries):
            self.click("Load Random Floorplan")
            self.wait(1500)
            fp = self.floorplan()
            pts = parse_points(fp.get("living") or "")
            if not pts:
                continue
            b = bounding_box(pts)
            widest_door = max([0] + [max(d.x1 - d.x0, d.y1 - d.y0)
                                     for d in map(bounding_box, parse_polygons(fp.get("door")))])
            if b.x1 - b.x0 >= 150 and b.y1 - b.y0 >= 150 and len(pts) <= 8 and widest_door <= max_door:
                return True
        return False

    # ---- Layouts and scores ----------------------------------------------------------

    def read_score(self) -> Score:
        result = self.page.evaluate("""async () => {
            // Expand the score entries so their numbers show up in the page text.
            [...document.querySelectorAll('*')]
                .filter(e => e.children.length === 0 && /^\\d\\. (C|H)\\d+_/.test(e.textContent.trim()))
                .forEach(e => e.click());
            await new Promise(r => setTimeout(r, 250));
            return { text: document.body.innerText,
                     pieces: LayoutEditorBridge.getPlacedFurniture().length };
        }""")
        text = result["text"]

        m = re.search(r"Violations\n(\d+)", text)
        violations = int(m.group(1)) if m else None

        m = re.search(r"Violations\n\d+\n([\s\S]*?)CONSTRAINT LOSS", text)
        lines = m.group(1).split("\n") if m else []
        lines = [l for l in lines if len(l.strip()) > 8 and "No constraint" not in l]
        violation_text = " / ".join(lines[:4])

        terms = [t.replace("\n", "=") for t in re.findall(r"\d\. H\d_\w+\n[\d.]+", text)]
        heuristics = " ".join(t for t in terms if not t.endswith("=0.0000"))

        m = re.search(r"HEURISTIC TOTAL\n([\d.]+)", text)
        total = float(m.group(1)) if m else None

        return Score(result["pieces"], violations, violation_text, heuristics, total)

    def load_layout(self, furniture: List[dict]) -> Score:
        """Put the layout into the editor's JSON box, then wait for a steady score."""
        self.page.evaluate("""(text) => {
            const box = document.getElementById('output');
            const details = box.closest('details');
            if (details) details.open = true;
            const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
            setValue.call(box, text);
            box.dispatchEvent(new Event('input', { bubbles: true }));
            box.dispatchEvent(new Event('change', { bubbles: true }));
        }""", json.dumps({"furniture": furniture}))
        self.wait(1200)
        self.page.evaluate("() => LayoutEditorBridge.goHome()")

        previous, score = None, None
        for _ in range(14):
            self.wait(400)
            score = self.read_score()
            if score == previous and score.pieces == len(furniture) and score.total is not None:
                break
            previous = score
        return score

    def gap_warning(self) -> Optional[str]:
        """The text of the 'Small gap of ...' warning, if one is showing."""
        return self.page.evaluate("""() => {
            const d = [...document.querySelectorAll('*')]
                .find(e => /Small gap of/.test(e.textContent) && e.children.length < 3 && e.offsetParent);
            return d ? d.textContent.trim() : null;
        }""")
