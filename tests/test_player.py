"""Tests for player physics, attack selection and damage handling."""
from types import SimpleNamespace

import pygame
import pytest

from game.app_settings import settings
from game.constants import (
    BLAST_LEFT, JUMP_FORCE, RESPAWN_INVINCIBILITY_FRAMES, SHIELD_MAX_HP,
)
from game.hitbox import Hitbox
from game.player import (
    DODGE_IFRAMES, DODGE_STARTUP, SHORT_HOP_RATIO, SHORT_HOP_WINDOW,
    Player, PlayerState,
)
from tests.helpers import Keys


def make_player(on_ground=True):
    player = Player(
        x=100, y=100, color=(220, 55, 55),
        controls=settings.p1_controls, name="P1", respawn_pos=(100, 100),
    )
    player.on_ground = on_ground
    player.state = PlayerState.IDLE if on_ground else PlayerState.AIRBORNE
    return player


def make_hitbox(damage=10.0, base_kb=5.0, angle=45.0, facing=1):
    owner = SimpleNamespace(facing=facing, hitlag_frames=0)
    return Hitbox(
        owner=owner, offset_x=0, offset_y=0, width=20, height=20,
        damage=damage, base_kb=base_kb, kb_angle=angle, duration=3,
    )


def test_short_hop_cuts_jump_when_button_released_early():
    player = make_player()
    player.handle_input(Keys([pygame.K_w]))

    assert player.vy == JUMP_FORCE
    assert player.jumps_remaining == 1
    assert player._shorthop_window == SHORT_HOP_WINDOW

    player.handle_input(Keys())  # release within the window
    assert player.vy == pytest.approx(JUMP_FORCE * SHORT_HOP_RATIO)
    assert player.vy > JUMP_FORCE  # less negative = lower jump


def test_full_hop_keeps_jump_velocity_when_held():
    player = make_player()
    player.handle_input(Keys([pygame.K_w]))
    for _ in range(SHORT_HOP_WINDOW + 1):
        player.handle_input(Keys([pygame.K_w]))

    assert player.vy == JUMP_FORCE
    assert player._shorthop_window == 0


def test_ground_attack_selection():
    player = make_player()
    player._select_attack(Keys(), player.controls, heavy=False)
    assert player._atk_def.name == "jab1"

    player._select_attack(Keys([pygame.K_d]), player.controls, heavy=False)
    assert player._atk_def.name == "ftilt"

    player._select_attack(Keys([pygame.K_w]), player.controls, heavy=True)
    assert player._atk_def.name == "heavy_u"

    player._select_attack(Keys([pygame.K_d]), player.controls, heavy=True)
    assert player._atk_def.name == "heavy_f"


def test_aerial_attack_selection_uses_relative_direction():
    player = make_player(on_ground=False)
    player.facing = 1

    player._select_attack(Keys(), player.controls, heavy=False)
    assert player._atk_def.name == "nair"

    player._select_attack(Keys([pygame.K_w]), player.controls, heavy=False)
    assert player._atk_def.name == "uair"

    player._select_attack(Keys([pygame.K_a]), player.controls, heavy=False)
    assert player._atk_def.name == "bair"

    player._select_attack(Keys([pygame.K_d]), player.controls, heavy=True)
    assert player._atk_def.name == "fair_h"


def test_receive_hit_applies_damage_and_knockback():
    player = make_player(on_ground=False)
    hitbox = make_hitbox()

    assert player.receive_hit(hitbox) is True
    assert player.damage_percent == pytest.approx(10.0)
    assert player.state == PlayerState.HITSTUN
    assert player.vx > 0
    assert player.vy < 0
    assert player.hitlag_frames >= 2
    assert hitbox.owner.hitlag_frames == player.hitlag_frames


def test_shield_blocks_damage_and_spends_shield_hp():
    player = make_player()
    player.state = PlayerState.SHIELDING
    before = player._shield_hp

    assert player.receive_hit(make_hitbox()) is False
    assert player.damage_percent == 0
    assert player._shield_hp == pytest.approx(before - 25.0)
    assert player.state == PlayerState.SHIELDING


def test_shield_break_fires_callback():
    player = make_player()
    player.state = PlayerState.SHIELDING
    player._shield_hp = 1.0
    calls = []
    player.on_shield_break = calls.append

    assert player.receive_hit(make_hitbox()) is False
    assert calls == [player]
    assert player._shield_broken is True
    assert player.state == PlayerState.HITSTUN


def test_air_dodge_iframes_ignore_hits():
    player = make_player(on_ground=False)
    player.state = PlayerState.AIR_DODGING
    player._dodge_frame = DODGE_STARTUP + 1

    assert player.receive_hit(make_hitbox()) is False
    assert player.damage_percent == 0

    player._dodge_frame = DODGE_STARTUP + DODGE_IFRAMES + 1
    assert player.receive_hit(make_hitbox()) is True


def test_respawn_invincibility_ignores_hits():
    player = make_player()
    player._invincible_frames = RESPAWN_INVINCIBILITY_FRAMES
    assert player.receive_hit(make_hitbox()) is False


def test_blast_zone_marks_player_dead():
    player = make_player()
    player.rect.x = BLAST_LEFT - 1

    player._check_blast_zones()

    assert player.pending_death is True
    assert player.state == PlayerState.DEAD
    assert player.active_hitboxes == []


def test_respawn_restores_state():
    player = make_player()
    player.damage_percent = 87.0
    player.pending_death = True
    player.rect.x = 9999

    player.respawn()

    assert player.damage_percent == 0
    assert player.pending_death is False
    assert player.rect.topleft == (100, 100)
    assert player.state == PlayerState.AIRBORNE
    assert player._invincible_frames == RESPAWN_INVINCIBILITY_FRAMES
    assert player._shield_hp == SHIELD_MAX_HP
