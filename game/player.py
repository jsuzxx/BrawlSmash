"""
Player: physics, combat, state machine, and animated IK character renderer.

Animated character uses a 2-segment IK solver for arms and legs so limbs
always look natural regardless of the pose defined per-state.
"""
import math
import random
import pygame
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional

from game.constants import (
    PLAYER_WIDTH, PLAYER_HEIGHT,
    WALK_SPEED, WALK_ACCEL, RUN_SPEED, RUN_ACCEL, WALK_TO_RUN_FRAMES,
    GROUND_FRICTION, AIR_FRICTION, HITSTUN_FRICTION,
    GRAVITY, MAX_FALL_SPEED, FAST_FALL_SPEED,
    JUMP_FORCE, DOUBLE_JUMP_FORCE,
    BLAST_LEFT, BLAST_RIGHT, BLAST_TOP, BLAST_BOTTOM,
    RESPAWN_INVINCIBILITY_FRAMES, PLATFORM_PASS_FRAMES,
    SHIELD_MAX_HP, SHIELD_DEPLETE, SHIELD_REGEN, SHIELD_BREAK_STUN,
)
from game.hitbox import Hitbox, Hurtbox


# ── Constants ─────────────────────────────────────────────────────────────────

SHORT_HOP_WINDOW  = 5
SHORT_HOP_RATIO   = 0.58

DODGE_SPEED       = 11.0
DODGE_STARTUP     = 3
DODGE_IFRAMES     = 12
DODGE_ENDLAG      = 10
DODGE_TOTAL       = DODGE_STARTUP + DODGE_IFRAMES + DODGE_ENDLAG
DODGE_COOLDOWN    = 55

DI_MAX_ANGLE_DEG  = 25.0

HITLAG_PER_DMG    = 0.4
HITLAG_MIN        = 2
HITLAG_MAX        = 6


# ── State machine ─────────────────────────────────────────────────────────────

class PlayerState(Enum):
    IDLE        = auto()
    WALKING     = auto()
    RUNNING     = auto()
    AIRBORNE    = auto()
    ATTACKING   = auto()
    AIR_ATTACK  = auto()
    AIR_DODGING = auto()
    SHIELDING   = auto()
    HITSTUN     = auto()
    DEAD        = auto()


# ── Attack frame data ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AttackDef:
    name:         str
    startup:      int
    active:       int
    recovery:     int
    hb_offset_x:  int
    hb_offset_y:  int
    hb_w:         int
    hb_h:         int
    damage:       float
    base_kb:      float
    kb_angle:     float
    reverse_kb:   bool = False
    combo_follow: str  = ""
    combo_window: int  = 0

    @property
    def total_frames(self) -> int:
        return self.startup + self.active + self.recovery

    @property
    def is_heavy(self) -> bool:
        return self.name.startswith("heavy") or self.name in (
            "dash_h", "dair_h", "fair_h", "uair_h"
        )


ATTACK_LIBRARY: dict[str, AttackDef] = {
    # ── Ground lights ─────────────────────────────────────────────────────────
    "jab1": AttackDef("jab1", startup=3, active=4, recovery=8,
        hb_offset_x=42, hb_offset_y=0, hb_w=46, hb_h=34,
        damage=4.0, base_kb=3.0, kb_angle=38, combo_follow="jab2", combo_window=14),
    "jab2": AttackDef("jab2", startup=3, active=4, recovery=10,
        hb_offset_x=44, hb_offset_y=-5, hb_w=44, hb_h=32,
        damage=3.5, base_kb=2.5, kb_angle=42, combo_follow="jab3", combo_window=14),
    "jab3": AttackDef("jab3", startup=4, active=5, recovery=14,
        hb_offset_x=46, hb_offset_y=0, hb_w=50, hb_h=38,
        damage=7.0, base_kb=7.0, kb_angle=38),
    "ftilt": AttackDef("ftilt", startup=7, active=5, recovery=12,
        hb_offset_x=52, hb_offset_y=-4, hb_w=56, hb_h=40,
        damage=8.0, base_kb=6.5, kb_angle=36, combo_follow="utilt", combo_window=10),
    "utilt": AttackDef("utilt", startup=5, active=5, recovery=12,
        hb_offset_x=0, hb_offset_y=-52, hb_w=44, hb_h=56,
        damage=9.0, base_kb=9.5, kb_angle=88),
    "dtilt": AttackDef("dtilt", startup=5, active=7, recovery=13,
        hb_offset_x=34, hb_offset_y=24, hb_w=58, hb_h=34,
        damage=7.0, base_kb=6.0, kb_angle=28),
    "dash_l": AttackDef("dash_l", startup=4, active=8, recovery=14,
        hb_offset_x=50, hb_offset_y=-6, hb_w=58, hb_h=48,
        damage=9.0, base_kb=8.0, kb_angle=33, combo_follow="uair", combo_window=8),

    # ── Aerial lights ─────────────────────────────────────────────────────────
    "nair": AttackDef("nair", startup=4, active=10, recovery=7,
        hb_offset_x=0, hb_offset_y=0, hb_w=62, hb_h=66,
        damage=6.0, base_kb=5.5, kb_angle=45, combo_follow="fair", combo_window=12),
    "fair": AttackDef("fair", startup=6, active=6, recovery=13,
        hb_offset_x=50, hb_offset_y=5, hb_w=54, hb_h=44,
        damage=9.0, base_kb=7.5, kb_angle=38),
    "bair": AttackDef("bair", startup=5, active=7, recovery=11,
        hb_offset_x=-50, hb_offset_y=0, hb_w=52, hb_h=42,
        damage=10.0, base_kb=8.5, kb_angle=42, reverse_kb=True),
    "uair": AttackDef("uair", startup=5, active=6, recovery=14,
        hb_offset_x=0, hb_offset_y=-54, hb_w=46, hb_h=56,
        damage=9.0, base_kb=9.5, kb_angle=88),
    "dair_l": AttackDef("dair_l", startup=8, active=6, recovery=14,
        hb_offset_x=0, hb_offset_y=44, hb_w=44, hb_h=36,
        damage=8.0, base_kb=6.0, kb_angle=280),

    # ── Ground heavies ────────────────────────────────────────────────────────
    "heavy_n": AttackDef("heavy_n", startup=16, active=5, recovery=20,
        hb_offset_x=48, hb_offset_y=-2, hb_w=60, hb_h=52,
        damage=18.0, base_kb=14.0, kb_angle=40),
    "heavy_f": AttackDef("heavy_f", startup=18, active=4, recovery=24,
        hb_offset_x=56, hb_offset_y=-4, hb_w=66, hb_h=50,
        damage=22.0, base_kb=17.0, kb_angle=36),
    "heavy_u": AttackDef("heavy_u", startup=14, active=5, recovery=22,
        hb_offset_x=0, hb_offset_y=-56, hb_w=48, hb_h=60,
        damage=16.0, base_kb=15.0, kb_angle=90),
    "heavy_d": AttackDef("heavy_d", startup=12, active=6, recovery=20,
        hb_offset_x=36, hb_offset_y=26, hb_w=64, hb_h=38,
        damage=15.0, base_kb=11.0, kb_angle=25),
    "dash_h": AttackDef("dash_h", startup=8, active=6, recovery=22,
        hb_offset_x=52, hb_offset_y=-8, hb_w=62, hb_h=54,
        damage=14.0, base_kb=12.0, kb_angle=34),

    # ── Aerial heavies ────────────────────────────────────────────────────────
    "dair_h": AttackDef("dair_h", startup=14, active=4, recovery=22,
        hb_offset_x=0, hb_offset_y=46, hb_w=46, hb_h=42,
        damage=20.0, base_kb=13.0, kb_angle=270),
    "fair_h": AttackDef("fair_h", startup=14, active=5, recovery=20,
        hb_offset_x=52, hb_offset_y=4, hb_w=60, hb_h=50,
        damage=18.0, base_kb=14.0, kb_angle=36),
    "uair_h": AttackDef("uair_h", startup=12, active=5, recovery=22,
        hb_offset_x=0, hb_offset_y=-56, hb_w=50, hb_h=60,
        damage=16.0, base_kb=15.0, kb_angle=90),
}


# ── IK limb solver ────────────────────────────────────────────────────────────

def _ik_joint(root: tuple, end: tuple, len1: float, len2: float,
               bend: int = 1) -> tuple:
    """
    2-segment IK: returns the joint (knee/elbow) position.
    bend=1 bends to the left of the root→end vector; -1 bends right.
    """
    rx, ry = root
    ex, ey = end
    dx, dy  = ex - rx, ey - ry
    d       = max(0.001, min(math.hypot(dx, dy), len1 + len2 - 0.01))
    cos_a   = max(-1.0, min(1.0,
                  (d * d + len1 * len1 - len2 * len2) / (2 * d * len1)))
    a       = math.acos(cos_a)
    dir_a   = math.atan2(dy, dx)
    ja      = dir_a + bend * a
    return (int(rx + math.cos(ja) * len1),
            int(ry + math.sin(ja) * len1))


# ── Player ────────────────────────────────────────────────────────────────────

class Player:
    def __init__(self, x, y, color, controls, name="P?",
                 weight=1.0, respawn_pos=None):
        self.name        = name
        self.color       = color
        self.weight      = weight
        self.respawn_pos = respawn_pos or (x, y)
        self.controls    = controls

        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(x, y, PLAYER_WIDTH, PLAYER_HEIGHT)

        self.vx: float = 0.0
        self.vy: float = 0.0
        self.facing: int = 1

        self.on_ground       = False
        self.jumps_remaining = 2
        self.just_landed     = False

        self.damage_percent   = 0.0
        self.hurtbox          = Hurtbox(self)
        self.active_hitboxes: list[Hitbox] = []

        # Attack
        self._atk_def:   Optional[AttackDef] = None
        self._atk_frame: int = 0

        # Combo window
        self._combo_next:      str = ""
        self._combo_remaining: int = 0

        # Hitlag
        self.hitlag_frames: int = 0

        # Air dodge
        self._dodge_frame:    int   = 0
        self._dodge_cooldown: int   = 0
        self._dodge_vx:       float = 0.0
        self._dodge_vy:       float = 0.0

        # Short hop
        self._shorthop_window: int = 0

        # Timers
        self._hitstun_frames    = 0
        self._invincible_frames = 0
        self._platform_pass     = 0

        # Shield
        self._shield_hp     = SHIELD_MAX_HP
        self._shield_broken = False

        # Run streak
        self._dir_streak = 0
        self._prev_h_dir = 0

        # Match
        self.pending_death = False

        # Optional visual callback: fn(player) when the shield shatters.
        self.on_shield_break = None

        self.state = PlayerState.AIRBORNE

        # Key edge-detection
        self._prev: dict[int, bool] = {}

        # Animation counter (drives limb poses)
        self._anim_frame: int = 0

        # Precomputed dark/light variants of color
        self._col_dark  = tuple(max(0,   c - 52) for c in color)
        self._col_light = tuple(min(255, c + 45) for c in color)

    # ── Public API ────────────────────────────────────────────────────────────

    def handle_input(self, keys):
        if self.hitlag_frames > 0:
            return

        c = self.controls

        def just(k):    return bool(keys[k]) and not self._prev.get(k, False)
        def released(k): return not bool(keys[k]) and self._prev.get(k, False)

        jump_jp      = just(c['jump'])
        light_jp     = just(c['light'])
        heavy_jp     = just(c['heavy'])
        down_jp      = just(c['down'])
        shield_jp    = just(c['shield'])
        shield_held  = bool(keys[c['shield']])
        jump_released = released(c['jump'])

        for k in c.values():
            self._prev[k] = bool(keys[k])

        blocked   = self.state in (PlayerState.HITSTUN, PlayerState.DEAD,
                                   PlayerState.AIR_DODGING)
        in_attack = self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK)

        # Short hop — check even when blocked.
        # Releasing early must CUT the jump, i.e. make vy less negative.
        # (Using min() here was a bug: it kept the full jump velocity.)
        if self._shorthop_window > 0:
            if jump_released:
                self.vy = max(self.vy, JUMP_FORCE * SHORT_HOP_RATIO)
                self._shorthop_window = 0
            else:
                self._shorthop_window -= 1

        if blocked:
            return

        # Shield (ground) / Air dodge (air)
        if self.on_ground and shield_held and not in_attack and not self._shield_broken:
            self.state    = PlayerState.SHIELDING
            self._shield_hp = max(0.0, self._shield_hp - SHIELD_DEPLETE)
            if self._shield_hp <= 0:
                self._trigger_shield_break()
            return
        elif self.state == PlayerState.SHIELDING:
            self.state = PlayerState.IDLE

        if shield_jp and not self.on_ground and self._dodge_cooldown == 0:
            self._start_air_dodge(keys, c)
            return

        # Horizontal movement
        if not in_attack:
            h_dir = -1 if keys[c['left']] else (1 if keys[c['right']] else 0)
            self._dir_streak = (
                min(self._dir_streak + 1, WALK_TO_RUN_FRAMES + 1)
                if h_dir == self._prev_h_dir and h_dir != 0 else 0
            )
            self._prev_h_dir = h_dir

            is_running = self._dir_streak >= WALK_TO_RUN_FRAMES and self.on_ground
            spd = RUN_SPEED if is_running else WALK_SPEED
            acc = RUN_ACCEL if is_running else WALK_ACCEL

            if h_dir == -1:
                self.vx = max(self.vx - acc, -spd)
                self.facing = -1
            elif h_dir == 1:
                self.vx = min(self.vx + acc, spd)
                self.facing = 1
        else:
            self._dir_streak = 0
            self._prev_h_dir = 0

        # Fast fall / platform drop
        if down_jp:
            if not self.on_ground and self.vy >= 0:
                self.vy = FAST_FALL_SPEED
            elif self.on_ground:
                self._platform_pass = PLATFORM_PASS_FRAMES

        # Jump (short-hop aware)
        jumped = False
        if jump_jp and self.jumps_remaining > 0:
            is_dbl = self.jumps_remaining < 2
            self.vy  = DOUBLE_JUMP_FORCE if is_dbl else JUMP_FORCE
            self.jumps_remaining -= 1
            self.on_ground = False
            self._platform_pass = 0
            jumped = True
            if not is_dbl:
                self._shorthop_window = SHORT_HOP_WINDOW
            if hasattr(self, '_sfx_jump'):
                self._sfx_jump(is_dbl)

        # Combo cancel
        in_recovery = (in_attack and self._atk_def is not None
                       and self._atk_frame > self._atk_def.startup + self._atk_def.active)
        can_combo   = bool(self._combo_next) and self._combo_remaining > 0 and in_recovery

        # Light attack
        if light_jp and not jumped:
            if can_combo:
                self._start_attack(self._combo_next)
                self._combo_next = ""; self._combo_remaining = 0
            elif not in_attack:
                self._select_attack(keys, c, heavy=False)

        # Heavy attack
        if heavy_jp and not jumped and not in_attack:
            self._select_attack(keys, c, heavy=True)

    def update(self, platforms):
        if self.hitlag_frames > 0:
            self.hitlag_frames -= 1
            return

        prev_ground = self.on_ground
        self._update_physics(platforms)
        self.just_landed = self.on_ground and not prev_ground
        self._update_combat()
        self._update_state()
        self._check_blast_zones()
        self._anim_frame += 1

    def receive_hit(self, hitbox: Hitbox, keys=None) -> bool:
        if self._invincible_frames > 0 or self.state == PlayerState.DEAD:
            return False
        if (self.state == PlayerState.AIR_DODGING
                and DODGE_STARTUP < self._dodge_frame <= DODGE_STARTUP + DODGE_IFRAMES):
            return False
        if self.state == PlayerState.SHIELDING:
            self._shield_hp -= hitbox.damage * 2.5
            if self._shield_hp <= 0:
                self._trigger_shield_break()
            if hasattr(self, '_sfx_shield'):
                self._sfx_shield()
            return False

        self.damage_percent += hitbox.damage
        kb        = self._compute_kb(hitbox.damage, hitbox.base_kb)
        angle_rad = math.radians(hitbox.kb_angle)
        h_dir     = -hitbox.owner.facing if hitbox.reverse_kb else hitbox.owner.facing
        self.vx   =  math.cos(angle_rad) * kb * h_dir
        self.vy   = -math.sin(angle_rad) * kb

        if keys is not None:
            self._apply_di(keys)

        self._hitstun_frames = max(8, int(kb * 0.65))
        self.state     = PlayerState.HITSTUN
        self.on_ground = False

        lag = max(HITLAG_MIN, min(HITLAG_MAX, int(hitbox.damage * HITLAG_PER_DMG)))
        self.hitlag_frames         = lag
        hitbox.owner.hitlag_frames = lag
        return True

    def respawn(self):
        rx, ry = self.respawn_pos
        self.x, self.y = float(rx), float(ry)
        self.rect.topleft = (rx, ry)
        self.vx = self.vy = 0.0
        self.damage_percent   = 0.0
        self.on_ground        = False
        self.jumps_remaining  = 2
        self._hitstun_frames  = 0
        self._platform_pass   = 0
        self._shield_hp       = SHIELD_MAX_HP
        self._shield_broken   = False
        self.hitlag_frames    = 0
        self._dodge_frame     = 0
        self._dodge_cooldown  = 0
        self._shorthop_window = 0
        self.active_hitboxes.clear()
        self._atk_def   = None
        self._atk_frame = 0
        self._combo_next      = ""
        self._combo_remaining = 0
        self.pending_death    = False
        self.state            = PlayerState.AIRBORNE
        self._invincible_frames = RESPAWN_INVINCIBILITY_FRAMES
        self._dir_streak = 0
        self._prev_h_dir = 0

    def full_reset(self):
        self.respawn()

    # ── Draw ──────────────────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, debug: bool = False):
        if self.state == PlayerState.DEAD and not self.pending_death:
            return

        flickering = (self._invincible_frames > 0
                      and (self._invincible_frames // 4) % 2 == 1)

        # Color variants
        if self.hitlag_frames > 0:
            col = (255, 255, 255)
        elif flickering:
            col = (200, 200, 225)
        elif (self.state == PlayerState.AIR_DODGING
              and DODGE_STARTUP < self._dodge_frame <= DODGE_STARTUP + DODGE_IFRAMES):
            col = self._col_light
        else:
            col = self.color

        dark  = tuple(max(0,   c - 52) for c in col)
        light = tuple(min(255, c + 45) for c in col)

        # Draw shield
        if self.state == PlayerState.SHIELDING:
            self._draw_shield(surface)

        # Animated character (IK limbs)
        self._draw_character(surface, col, dark, light)

        # Speed lines on heavy attack active frames
        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            self._draw_speed_lines(surface)

        # Hitstun red vignette
        if self.state == PlayerState.HITSTUN and self.hitlag_frames == 0:
            ov = pygame.Surface(self.rect.size, pygame.SRCALPHA)
            ov.fill((255, 0, 0, 50))
            surface.blit(ov, self.rect.topleft)

        if debug:
            self.hurtbox.draw(surface)
        for hb in self.active_hitboxes:
            hb.draw(surface)

    @property
    def just_dodging(self) -> bool:
        return self.state == PlayerState.AIR_DODGING

    # ── Private: IK character renderer ───────────────────────────────────────

    def _get_limb_targets(self):
        """
        Returns (lfoot, rfoot, lhand, rhand, lean_deg) in screen coords
        based on current state and animation frame.
        """
        f   = self._anim_frame
        cx  = self.rect.centerx
        fwd = self.facing
        hy  = self.rect.bottom - 5   # hip y
        sy  = self.rect.y + 34       # shoulder y

        # Defaults
        lf = (cx - 9,  hy)
        rf = (cx + 9,  hy)
        lh = (cx - 18, sy + 14)
        rh = (cx + 18, sy + 14)
        lean = 0

        s = self.state

        if s == PlayerState.IDLE:
            bob = math.sin(f * 0.07) * 2.0
            lf  = (cx - 9,  int(hy + 1))
            rf  = (cx + 9,  int(hy - 1))
            lh  = (cx - 18, int(sy + 14 + bob))
            rh  = (cx + 18, int(sy + 11 - bob))

        elif s == PlayerState.WALKING:
            sp  = 0.22
            sw  = math.sin(f * sp)
            lft = max(0.0, -sw) * 6
            lf  = (int(cx - 9  + sw * 12), int(hy - lft))
            rf  = (int(cx + 9  - sw * 12), int(hy + lft * 0.4))
            lh  = (int(cx - 16 - sw * 9),  int(sy + 13))
            rh  = (int(cx + 16 + sw * 9),  int(sy + 13))
            lean = fwd * 4

        elif s == PlayerState.RUNNING:
            sp  = 0.32
            sw  = math.sin(f * sp)
            lft = max(0.0, -sw) * 13
            lf  = (int(cx - 9  + sw * 22), int(hy - lft))
            rf  = (int(cx + 9  - sw * 22), int(hy + lft * 0.4))
            lh  = (int(cx - 13 - sw * 22), int(sy + 8))
            rh  = (int(cx + 13 + sw * 22), int(sy + 8))
            lean = fwd * 13

        elif s == PlayerState.AIRBORNE:
            if self.vy < 0:   # rising
                lf  = (cx - 12, hy - 10)
                rf  = (cx + 7,  hy - 5)
                lh  = (cx - 22, sy + 5)
                rh  = (cx + 22, sy + 5)
                lean = fwd * 5
            else:             # falling
                lf  = (cx - 9,  hy + 10)
                rf  = (cx + 9,  hy + 10)
                lh  = (cx - 24, sy + 12)
                rh  = (cx + 24, sy + 12)

        elif s == PlayerState.HITSTUN:
            lean = -fwd * 20
            lf   = (cx - 14 - fwd * 4, hy - 3)
            rf   = (cx + 10 + fwd * 4, hy + 5)
            lh   = (cx - 24, sy - 2)
            rh   = (cx + 24, sy + 4)

        elif s in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            atk = self._atk_def
            if atk:
                active = atk.startup < self._atk_frame <= atk.startup + atk.active
                if active:
                    lf  = (cx - 9,  hy)
                    rf  = (cx + 9,  hy)
                    rh  = (int(cx + fwd * 28), int(sy + 4))
                    lh  = (int(cx - fwd * 6),  int(sy + 18))
                else:
                    lf  = (cx - 9, hy); rf = (cx + 9, hy)
                    rh  = (int(cx + fwd * 10), int(sy + 15))
                    lh  = (int(cx - fwd * 16), int(sy + 12))
            lean = fwd * 7

        elif s == PlayerState.SHIELDING:
            lf   = (cx - 7,  hy)
            rf   = (cx + 7,  hy)
            lh   = (cx - 15, sy + 4)
            rh   = (cx + 15, sy + 4)
            lean = 0

        elif s == PlayerState.AIR_DODGING:
            # Streamlined in dodge direction
            dvx = self._dodge_vx
            dvy = self._dodge_vy
            mag = max(1.0, math.hypot(dvx, dvy))
            nx, ny = dvx / mag, dvy / mag
            lf  = (int(cx + nx * 2),  int(hy - ny * 8))
            rf  = (int(cx + nx * 8),  int(hy - ny * 14))
            lh  = (int(cx + nx * 14), int(sy + 6))
            rh  = (int(cx + nx * 20), int(sy))
            lean = fwd * 18

        return lf, rf, lh, rh, lean

    def _draw_character(self, surface: pygame.Surface,
                        col: tuple, dark: tuple, light: tuple):
        cx      = self.rect.centerx
        hy      = self.rect.bottom - 5
        sy      = self.rect.y + 34
        head_cy = self.rect.y + 14

        lfoot, rfoot, lhand, rhand, lean = self._get_limb_targets()

        hip_l    = (cx - 8,  hy)
        hip_r    = (cx + 8,  hy)
        shldr_l  = (cx - 10, sy)
        shldr_r  = (cx + 10, sy)

        # IK joints
        lknee  = _ik_joint(hip_l,   lfoot, 16, 14, bend=-1)
        rknee  = _ik_joint(hip_r,   rfoot, 16, 14, bend=1)
        lelbow = _ik_joint(shldr_l, lhand, 13, 11, bend=1)
        relbow = _ik_joint(shldr_r, rhand, 13, 11, bend=-1)

        W = 4   # limb stroke width

        # ── Legs ──────────────────────────────────────────────────────────────
        for hip, knee, foot in ((hip_l, lknee, lfoot), (hip_r, rknee, rfoot)):
            pygame.draw.line(surface, dark, hip,  knee, W)
            pygame.draw.line(surface, dark, knee, foot, W)
            pygame.draw.circle(surface, dark, foot, 4)

        # ── Back arm ──────────────────────────────────────────────────────────
        if self.facing == 1:
            ba_s, ba_e, ba_h = shldr_l, lelbow, lhand
        else:
            ba_s, ba_e, ba_h = shldr_r, relbow, rhand
        pygame.draw.line(surface, dark, ba_s, ba_e, W - 1)
        pygame.draw.line(surface, dark, ba_e, ba_h, W - 1)
        pygame.draw.circle(surface, dark, ba_h, 3)

        # ── Body ──────────────────────────────────────────────────────────────
        # Apply lean as a horizontal offset to the top of the body
        lean_px = int(lean / 90 * 10)   # convert degrees to pixel offset
        body_pts = [
            (cx - 12 + lean_px, sy - 4),
            (cx + 12 + lean_px, sy - 4),
            (cx + 11,           hy + 2),
            (cx - 11,           hy + 2),
        ]
        pygame.draw.polygon(surface, col, body_pts)
        pygame.draw.polygon(surface, dark, body_pts, 2)

        # Collar / chest highlight
        chest_x = cx + lean_px
        pygame.draw.line(surface, light,
                         (chest_x - 5, sy),
                         (chest_x + 5, sy), 3)

        # ── Front arm ─────────────────────────────────────────────────────────
        if self.facing == 1:
            fa_s, fa_e, fa_h = shldr_r, relbow, rhand
        else:
            fa_s, fa_e, fa_h = shldr_l, lelbow, lhand
        pygame.draw.line(surface, dark, fa_s, fa_e, W)
        pygame.draw.line(surface, dark, fa_e, fa_h, W)
        pygame.draw.circle(surface, dark, fa_h, 4)

        # ── Head ──────────────────────────────────────────────────────────────
        hx = cx + lean_px
        # Neck
        pygame.draw.line(surface, dark, (hx, sy - 4), (hx, head_cy + 14), 5)
        # Head
        pygame.draw.circle(surface, col,  (hx, head_cy), 15)
        pygame.draw.circle(surface, dark, (hx, head_cy), 15, 2)
        # Hair streak
        pygame.draw.line(surface, light,
                         (hx - 8, head_cy - 10), (hx + 8, head_cy - 13), 3)
        # Eye
        ex = hx + 8 * self.facing
        ey = head_cy - 2
        pygame.draw.circle(surface, (255, 255, 255), (ex, ey), 5)
        if self.state == PlayerState.HITSTUN:
            # X eyes
            pygame.draw.line(surface, (30, 30, 30),
                             (ex - 3, ey - 3), (ex + 3, ey + 3), 2)
            pygame.draw.line(surface, (30, 30, 30),
                             (ex + 3, ey - 3), (ex - 3, ey + 3), 2)
        else:
            pygame.draw.circle(surface, (20, 20, 20),
                               (ex + 2 * self.facing, ey), 3)

    def _draw_speed_lines(self, surface: pygame.Surface):
        """Manga-style speed lines behind heavy-attack hitboxes during active frames."""
        if not self._atk_def or not self._atk_def.is_heavy:
            return
        atk = self._atk_def
        if not (atk.startup < self._atk_frame <= atk.startup + atk.active):
            return

        for hb in self.active_hitboxes:
            if not hb.active:
                continue
            hbr = hb.get_rect()
            cx, cy = hbr.centerx, hbr.centery

            # Deterministic per-frame RNG so lines don't flicker per pixel
            rng = random.Random(self._atk_frame * 13 + id(hb))
            trail_angle = math.radians(atk.kb_angle) + math.pi

            for _ in range(6):
                off   = rng.randint(-20, 20)
                ln    = rng.randint(20, 44)
                perp  = trail_angle + math.pi / 2
                sx    = int(cx + math.cos(perp) * off)
                sy_   = int(cy + math.sin(perp) * off)
                ex_   = int(sx + math.cos(trail_angle) * ln * self.facing)
                ey_   = int(sy_ + math.sin(trail_angle) * ln)
                # Bright line in attacker color
                c = self._col_light
                pygame.draw.line(surface, c, (sx, sy_), (ex_, ey_), 2)

    def _draw_shield(self, surface: pygame.Surface):
        ratio  = max(0.1, self._shield_hp / SHIELD_MAX_HP)
        radius = int(36 * ratio + 6)
        cx, cy = self.rect.center
        ov = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        alpha = int(180 * ratio)
        pygame.draw.circle(ov, (100, 180, 255, alpha),
                           (radius + 2, radius + 2), radius)
        pygame.draw.circle(ov, (180, 220, 255, min(255, alpha + 60)),
                           (radius + 2, radius + 2), radius, 3)
        surface.blit(ov, (cx - radius - 2, cy - radius - 2))

    # ── Private: input helpers ────────────────────────────────────────────────

    def _start_air_dodge(self, keys, c):
        h = -1 if keys[c['left']] else (1 if keys[c['right']] else 0)
        v = -1 if keys[c['up']]  else (1 if keys[c['down']]  else 0)
        if h == 0 and v == 0:
            h = self.facing
        ln = math.hypot(h, v)
        self._dodge_vx    = (h / ln) * DODGE_SPEED
        self._dodge_vy    = (v / ln) * DODGE_SPEED
        self._dodge_frame = 0
        self._dodge_cooldown = 0
        self.state = PlayerState.AIR_DODGING

    def _select_attack(self, keys, c, heavy: bool):
        up    = keys[c['up']];   down  = keys[c['down']]
        left  = keys[c['left']]; right = keys[c['right']]

        if self.on_ground:
            is_run = (self._dir_streak >= WALK_TO_RUN_FRAMES
                      and self.state == PlayerState.RUNNING)
            if heavy:
                if is_run:                   name = "dash_h"
                elif up:                     name = "heavy_u"
                elif down:                   name = "heavy_d"
                elif right or left:
                    self.facing = 1 if right else -1; name = "heavy_f"
                else:                        name = "heavy_n"
            else:
                if is_run:                   name = "dash_l"
                elif up:                     name = "utilt"
                elif down:                   name = "dtilt"
                elif right:
                    self.facing = 1;         name = "ftilt"
                elif left:
                    self.facing = -1;        name = "ftilt"
                else:                        name = "jab1"
        else:
            fwd  = (right and self.facing == 1)  or (left  and self.facing == -1)
            back = (right and self.facing == -1) or (left  and self.facing == 1)
            if heavy:
                if up:      name = "uair_h"
                elif down:  name = "dair_h"
                else:       name = "fair_h"
            else:
                if up:      name = "uair"
                elif down:  name = "dair_l"
                elif back:  name = "bair"
                elif fwd:   name = "fair"
                else:       name = "nair"

        self._start_attack(name)

    def _start_attack(self, name: str):
        atk = ATTACK_LIBRARY.get(name)
        if atk is None:
            return
        self._atk_def   = atk
        self._atk_frame = 0
        self.state = PlayerState.ATTACKING if self.on_ground else PlayerState.AIR_ATTACK
        if hasattr(self, '_sfx_whoosh'):
            self._sfx_whoosh(atk.is_heavy)

    # ── Private: combat ───────────────────────────────────────────────────────

    def _compute_kb(self, damage: float, base_kb: float) -> float:
        return min(base_kb + (damage * self.damage_percent * self.weight) / 10.0, 55.0)

    def _apply_di(self, keys):
        c = self.controls
        di_x = -1 if keys[c['left']] else (1 if keys[c['right']] else 0)
        di_y = -1 if keys[c['up']]   else (1 if keys[c['down']]   else 0)
        if di_x == 0 and di_y == 0:
            return
        spd = math.hypot(self.vx, self.vy)
        if spd < 0.001:
            return
        cur = math.atan2(-self.vy, self.vx)
        di  = math.atan2(-di_y, di_x)
        diff = di - cur
        while diff >  math.pi: diff -= 2 * math.pi
        while diff < -math.pi: diff += 2 * math.pi
        rot = max(-math.radians(DI_MAX_ANGLE_DEG),
                  min( math.radians(DI_MAX_ANGLE_DEG), diff * 0.35))
        new = cur + rot
        self.vx =  math.cos(new) * spd
        self.vy = -math.sin(new) * spd

    def _trigger_shield_break(self):
        self._shield_hp     = 0.0
        self._shield_broken = True
        self.vy             = -18.0
        self.vx             = 0.0
        self._hitstun_frames = SHIELD_BREAK_STUN
        self.state          = PlayerState.HITSTUN
        self.on_ground      = False
        if hasattr(self, '_sfx_shield_break'):
            self._sfx_shield_break()
        if self.on_shield_break:
            self.on_shield_break(self)

    def _tick_attack(self):
        if self._atk_def is None:
            return
        atk = self._atk_def
        self._atk_frame += 1
        if self._atk_frame == atk.startup + 1:
            self.active_hitboxes.append(Hitbox(
                owner=self,
                offset_x=atk.hb_offset_x, offset_y=atk.hb_offset_y,
                width=atk.hb_w, height=atk.hb_h,
                damage=atk.damage, base_kb=atk.base_kb,
                kb_angle=atk.kb_angle, duration=atk.active,
                reverse_kb=atk.reverse_kb,
            ))
        if (self._atk_frame == atk.startup + atk.active + 1
                and atk.combo_follow and atk.combo_window > 0):
            self._combo_next      = atk.combo_follow
            self._combo_remaining = min(atk.combo_window, atk.recovery)
        if self._atk_frame >= atk.total_frames:
            self._atk_def = None; self._atk_frame = 0

    def _tick_air_dodge(self):
        self._dodge_frame += 1
        if self._dodge_frame <= DODGE_STARTUP:
            t = self._dodge_frame / DODGE_STARTUP
            self.vx = self._dodge_vx * t
            self.vy = self._dodge_vy * t
        elif self._dodge_frame <= DODGE_STARTUP + DODGE_IFRAMES:
            self.vx = self._dodge_vx
            self.vy = self._dodge_vy
        else:
            self.vx *= 0.80; self.vy *= 0.80
        if self._dodge_frame >= DODGE_TOTAL:
            self.state           = PlayerState.AIRBORNE
            self._dodge_cooldown = DODGE_COOLDOWN

    # ── Private: physics ──────────────────────────────────────────────────────

    def _update_physics(self, platforms):
        if self.state == PlayerState.AIR_DODGING:
            old_bottom  = self.rect.bottom
            self.y     += self.vy; self.x += self.vx
            self.rect.x = int(self.x); self.rect.y = int(self.y)
            self.on_ground = False
            self._resolve_platforms(platforms, old_bottom)
            if self.on_ground: self.y = float(self.rect.y)
            return

        if not self.on_ground:
            self.vy = min(self.vy + GRAVITY, MAX_FALL_SPEED)

        if self.state == PlayerState.HITSTUN:         self.vx *= HITSTUN_FRICTION
        elif self.state == PlayerState.SHIELDING:     self.vx *= 0.60
        elif self.on_ground:                          self.vx *= GROUND_FRICTION
        else:                                         self.vx *= AIR_FRICTION

        self.x += self.vx; self.rect.x = int(self.x)

        old_bottom     = self.rect.bottom
        self.y        += self.vy; self.rect.y = int(self.y)
        self.on_ground = False

        if self._platform_pass > 0:
            self._platform_pass -= 1
        else:
            self._resolve_platforms(platforms, old_bottom)

        if self.on_ground: self.y = float(self.rect.y)

    def _resolve_platforms(self, platforms, old_bottom: int):
        for p in platforms:
            if not (self.vy >= 0
                    and old_bottom <= p.rect.top + 2
                    and self.rect.bottom >= p.rect.top
                    and self.rect.right  > p.rect.left
                    and self.rect.left   < p.rect.right):
                continue
            self.rect.bottom = p.rect.top
            self.y           = float(self.rect.y)
            self.vy          = 0.0
            self.on_ground   = True
            self.jumps_remaining = 2
            self._shield_broken  = False
            self._dodge_cooldown = 0

    # ── Private: update passes ────────────────────────────────────────────────

    def _update_combat(self):
        self.active_hitboxes = [hb for hb in self.active_hitboxes if hb.active]
        for hb in self.active_hitboxes: hb.update()

        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            self._tick_attack()
        if self.state == PlayerState.AIR_DODGING:
            self._tick_air_dodge()

        if self._combo_remaining > 0:
            self._combo_remaining -= 1
            if self._combo_remaining == 0: self._combo_next = ""

        if self.state == PlayerState.HITSTUN:
            self._hitstun_frames = max(0, self._hitstun_frames - 1)
        if self._invincible_frames > 0: self._invincible_frames -= 1
        if self._dodge_cooldown > 0:    self._dodge_cooldown    -= 1

        if self.state != PlayerState.SHIELDING and not self._shield_broken:
            self._shield_hp = min(SHIELD_MAX_HP, self._shield_hp + SHIELD_REGEN)

    def _update_state(self):
        if self.state == PlayerState.DEAD: return
        if self.state == PlayerState.AIR_DODGING: return
        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            if self._atk_def is not None: return
        if self.state == PlayerState.HITSTUN:
            if self._hitstun_frames > 0: return
        if self.state == PlayerState.SHIELDING: return

        if self.on_ground:
            run = self._dir_streak >= WALK_TO_RUN_FRAMES and abs(self.vx) > 0.3
            self.state = (PlayerState.RUNNING if run
                          else PlayerState.WALKING if abs(self.vx) > 0.3
                          else PlayerState.IDLE)
        else:
            self.state = PlayerState.AIRBORNE

    def _check_blast_zones(self):
        if (self.rect.x      < BLAST_LEFT  or self.rect.right  > BLAST_RIGHT or
            self.rect.y      < BLAST_TOP   or self.rect.bottom > BLAST_BOTTOM):
            self.state         = PlayerState.DEAD
            self.pending_death = True
            self.active_hitboxes.clear()
