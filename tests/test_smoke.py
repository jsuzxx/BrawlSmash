"""End-to-end smoke test: boot the app, start a match and land a hit."""
import pygame

from game.app_settings import settings
from game.match import COUNTDOWN_TOTAL, MatchStatus
from main import App
from tests.helpers import Keys


def test_app_boots_title_and_simulates_a_match(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "_PATH", str(tmp_path / "settings.json"))

    app = App()
    app._title.update()
    app._title.draw(app.screen)

    app._switch("game")
    game = app._game

    for _ in range(COUNTDOWN_TOTAL + 5):
        game.tick([], app.screen, 60.0)

    assert game.match.status == MatchStatus.PLAYING

    # Put both players on the main platform, face each other and jab.
    game.p1.rect.topleft = (600, 422)
    game.p1.x, game.p1.y = 600.0, 422.0
    game.p1.on_ground = True
    game.p1.facing = 1
    game.p2.rect.topleft = (650, 422)
    game.p2.x, game.p2.y = 650.0, 422.0
    game.p2.on_ground = True

    game.p1._start_attack("jab1")
    for _ in range(20):
        game._update(Keys())

    assert game.p2.damage_percent > 0
