"""Generate the documentation screenshots in docs/img/.

Run from the repository root:

    python tools/capture_screenshots.py

The script forces SDL's dummy drivers, so it works on CI/headless machines
without opening a window.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Keep the generated settings.json out of the repository.
os.chdir(tempfile.mkdtemp(prefix="brawlsmash-shots-"))

import pygame  # noqa: E402

from game.match import MatchStatus  # noqa: E402
from game.player import PlayerState  # noqa: E402
from main import App  # noqa: E402


class Keys:
    def __getitem__(self, _key):
        return False


def capture():
    out_dir = ROOT / "docs" / "img"
    out_dir.mkdir(parents=True, exist_ok=True)

    app = App()

    # ── Title screen ──────────────────────────────────────────────────────
    for _ in range(90):
        app._title.update()
        app._title.draw(app.screen)
    pygame.image.save(app.screen, str(out_dir / "title.png"))

    # ── Gameplay ──────────────────────────────────────────────────────────
    app._switch("game")
    game = app._game

    while game.match.status == MatchStatus.COUNTDOWN:
        game.match.update()
    game.match._fight_banner = 0

    for player, x, damage, facing in (
        (game.p1, 500, 57.0, 1),
        (game.p2, 590, 83.0, -1),
    ):
        player.rect.topleft = (x, 422)
        player.x, player.y = float(x), 422.0
        player.on_ground = True
        player.facing = facing
        player.damage_percent = damage
        player.state = PlayerState.IDLE

    # Start a forward heavy so the screenshot shows an active hitbox and the
    # hit feedback (sparks, shockwave and floating damage number).
    game.p1._start_attack("heavy_f")
    for _ in range(21):
        game._update(Keys())

    game._draw(app.screen, 60.0)
    pygame.image.save(app.screen, str(out_dir / "gameplay.png"))

    print(f"Screenshots written to {out_dir}")


if __name__ == "__main__":
    capture()
    pygame.quit()
