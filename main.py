"""
main.py - start here.

    python main.py --user YourUser --count 30 --seconds 60 --style mix --dining auto

Opens Chrome on your Layout Editor page. Sign in yourself in that window; the script
waits, then starts making layouts. Press Ctrl+C once to stop after the current room,
twice to quit straight away.

Your sign-in is remembered in a separate browser profile (see --profile), so next
time you usually won't need to sign in again.
"""
from __future__ import annotations

import argparse
import os
import signal
import sys

from playwright.sync_api import sync_playwright

from editor import Editor
from generator import STYLE_CHOICES, Progress, Settings, run

EDITOR_URL = "https://www.cse.iitb.ac.in/~aatmaj/app/{user}"


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Make living-room layouts in the IITB Layout Editor.")
    ap.add_argument("--user", required=True, help="your editor user name (the end of the URL)")
    ap.add_argument("--count", type=int, default=30, help="layouts to save (default 30)")
    ap.add_argument("--seconds", type=float, default=60,
                    help="minimum seconds between saves, 10 or more (default 60)")
    ap.add_argument("--style", choices=STYLE_CHOICES, default="mix",
                    help="layout style: mix (mostly corner L, default), L (corner L sofa set), "
                         "chair (sofa + armchair in a corner), chairs (sofa facing two armchairs), "
                         "U (2 sofas + 2 armchairs), face (facing sofas), tv (TV wall + sofa), "
                         "narrow (narrow room), any (random style each room)")
    ap.add_argument("--dining", choices=["auto", "yes", "no"], default="auto",
                    help="dining table: auto (near the side door for non-L styles, default), "
                         "yes (always), no (never)")
    ap.add_argument("--profile", default=os.path.expanduser("~/.layout-generator-browser"),
                    help="folder for the script's own browser profile")
    return ap.parse_args()


def open_browser(p, profile: str):
    """Use the installed Google Chrome; fall back to Playwright's own Chromium."""
    try:
        return p.chromium.launch_persistent_context(profile, channel="chrome",
                                                    headless=False, no_viewport=True)
    except Exception:
        return p.chromium.launch_persistent_context(profile, headless=False, no_viewport=True)


def main() -> None:
    args = parse_args()
    settings = Settings(count=max(1, args.count),
                        seconds=max(10.0, args.seconds),
                        style=args.style, dining=args.dining)
    progress = Progress()

    # First Ctrl+C: finish the current room, then stop. Second Ctrl+C: quit now.
    def on_ctrl_c(signum, frame):
        if progress.stop:
            raise KeyboardInterrupt
        progress.stop = True
        print("\nStopping after the current room... (Ctrl+C again to quit now)")
    signal.signal(signal.SIGINT, on_ctrl_c)

    with sync_playwright() as p:
        browser = open_browser(p, args.profile)
        page = browser.pages[0] if browser.pages else browser.new_page()
        page.goto(EDITOR_URL.format(user=args.user))
        editor = Editor(page)

        if not editor.is_ready():
            print("Sign in to the Layout Editor in the Chrome window that just opened.")
            print("Waiting...")
            while not editor.is_ready() and not progress.stop:
                editor.wait(2000)
        if progress.stop:
            browser.close()
            return

        print(f"Editor ready. Making {settings.count} layouts, at least "
              f"{settings.seconds:.0f}s apart, style: {settings.style}, dining: {settings.dining}.")
        try:
            run(editor, settings, progress)
        except KeyboardInterrupt:
            print("Stopped.")
        print(f"Done: saved {progress.saved} layouts in {progress.rooms} rooms. "
              f"Types: {dict(progress.kinds)}. {editor.under_review()}")
        browser.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
