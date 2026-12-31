# Store art tools

Renders the images in `steam/store/` from the real game. Needs Python with Playwright, Pillow,
NumPy and OpenCV. Run everything from this folder:

1. `MJ_BOT_SPEED=8 node srv.mjs` (the game on port 3311, leave it running)
2. `python logo.py`, `python final.py`, then `python comp.py` (make a `store` folder first): capsules and library art
3. `python shots.py`: plays a real match and captures gameplay screenshots

Rules learned from the poker game's review: capsules carry the game title and nothing else, the
library hero has no text, and screenshots show the real game with its real interface.
