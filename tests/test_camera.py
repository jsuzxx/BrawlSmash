"""Tests for camera zoom and shake state."""
from types import SimpleNamespace

import pygame
import pytest

from game.camera import Camera


class FakePlayer:
    def __init__(self, x, y, dead=False):
        self.rect = pygame.Rect(x, y, 50, 68)
        self.state = SimpleNamespace(name="DEAD" if dead else "IDLE")


def test_camera_zooms_out_when_players_are_far_apart():
    camera = Camera()
    players = [FakePlayer(0, 0), FakePlayer(1000, 0)]

    for _ in range(150):
        camera.update(players)

    assert camera.zoom < 1.0
    assert camera.zoom >= Camera._ZOOM_MIN - 0.01


def test_camera_zooms_in_again_when_spread_is_small():
    camera = Camera()
    players = [FakePlayer(600, 0), FakePlayer(680, 0)]

    for _ in range(150):
        camera.update(players)

    assert camera.zoom == pytest.approx(1.0, abs=0.02)


def test_camera_focuses_when_only_one_player_is_alive():
    camera = Camera()
    players = [FakePlayer(0, 0), FakePlayer(1000, 0)]

    for _ in range(150):
        camera.update(players)
    assert camera.zoom < 1.0

    players[1].state = SimpleNamespace(name="DEAD")
    for _ in range(200):
        camera.update(players)

    assert camera._target_zoom == 1.0
    assert camera.zoom == pytest.approx(1.0, abs=0.02)


def test_camera_reset_clears_zoom_and_shake():
    camera = Camera()
    camera.zoom = 0.7
    camera._target_zoom = 0.7
    camera.shake(10, 20)

    camera.reset()

    assert camera.zoom == 1.0
    assert camera._target_zoom == 1.0
    assert camera.offset == (0, 0)
    assert camera._shake_frames == 0


def test_camera_handles_empty_player_list():
    camera = Camera()
    camera.update([])
    assert camera._target_zoom == 1.0
