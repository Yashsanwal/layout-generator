# Layout Generator — Python version

This is the same generator as `layout-generator.js`, written in Python so it's easier
to read. It opens Chrome, you sign in to the Layout Editor yourself, and then it makes
and saves layouts in that window.

> **Before you use it:** get your supervisor's OK and be open about using it. The editor
> logs every layout loaded this way (`load_layout_json`). Use your own account only.

## Setup (once)

You need Python 3.9 or newer and Google Chrome.

```bash
cd layout-generator/python
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

If you don't have Chrome, also run `playwright install chromium`.

## Run

```bash
source venv/bin/activate
python main.py --user YourUser --count 30 --seconds 60
```

1. A Chrome window opens on your editor page.
2. Sign in there yourself. The script waits until the editor has loaded.
3. It makes layouts and prints one line per room, e.g. `Room 3: SAVED L (9 pieces, 0 violations, loss 0.0)`.
4. Press **Ctrl+C** once to stop after the current room. Press it twice to quit straight away.

Your sign-in is kept in a separate browser profile (`~/.layout-generator-browser`),
so usually you only sign in the first time.

| Option | Meaning | Default |
|---|---|---|
| `--user` | Your editor user name (the end of the URL) | required |
| `--count` | How many layouts to save | 30 |
| `--seconds` | Minimum seconds between two saves (10 or more) | 60 |
| `--style` | Layout style (see below) | `mix` |
| `--dining` | `auto`: near the side door for non-L styles. `yes`: every layout gets one (rooms without space are skipped). `no`: never | `auto` |
| `--profile` | Folder for the script's browser profile | `~/.layout-generator-browser` |

Example: U-shape layouts that always include a dining table:

```bash
python main.py --user YourUser --count 20 --seconds 30 --style U --dining yes
```

### Layout styles

| `--style` | What it makes |
|---|---|
| `mix` | About 93% corner L, the rest TV wall / facing sofas / narrow room |
| `L` | Corner L sofa set: plant at the joint, side tables, 40×40 centre table, couches on the open sides |
| `chair` | Sofa on one wall, armchair on the other wall, plant at the joint, side table beside the chair |
| `chairs` | Sofa on a wall facing two armchairs, with a side table between them |
| `U` | Two armchairs on a wall with side tables, two sofas facing each other, centre table in the middle |
| `face` | Two sofas facing each other across a centre table (wide rooms) |
| `tv` | TV on a wall with the sofa facing it and couches at the sides |
| `narrow` | Sofas on both long walls of a narrow room |
| `any` | A random style for each room |

Every style also adds showcases and plants on free walls. If a room is too small for the
chosen style, it's skipped and the next room is loaded. `narrow` only works in narrow
rooms, so it can take longer.

The timing is controlled from Python, so the Chrome window doesn't need to stay in
front. Just don't close it.

## How the code is organised

Read the files in this order:

| File | What it does |
|---|---|
| `main.py` | Command-line options; opens Chrome and waits for you to sign in |
| `generator.py` | The main loop: choose a layout, let the editor score it, fix problems, save |
| `templates.py` | The layout styles (corner L, TV wall, facing / narrow) and the extras (vases, showcases, dining) |
| `room.py` | The room shape and the placement rules (`Room.can_place`) |
| `furniture.py` | Furniture catalogue, sizes, facing directions, conversion to editor JSON |
| `editor.py` | Everything that talks to the web page: buttons, JSON box, reading the score, pop-ups |
| `geometry.py` | Rectangles, distances, polygons and parsing the editor's shape text |

## Quality rules (same as the JS version)

- Saves only when the editor shows **0 violations** and **heuristic loss below 1**.
- Keeps gaps at 0 or at 10 or more. Stays clear of door swings, the space in front of
  windows (no TV or showcase there) and the clearance around seats and tables.
- On a **small gap** warning it clicks **Stay & fix**, removes the optional piece and
  tries again. It **never** uses "Save anyway".
- Rooms it can't solve cleanly are skipped.
