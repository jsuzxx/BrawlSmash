import math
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

SHORT_HOP_WINDOW  = 5       # frames after ground jump where release = short hop
SHORT_HOP_RATIO   = 0.58    # short hop is 58% of full jump height

DODGE_SPEED       = 11.0
DODGE_STARTUP     = 3       # frames before i-frames begin
DODGE_IFRAMES     = 12      # invincibility window
DODGE_ENDLAG      = 10      # recovery frames after i-frames
DODGE_TOTAL       = DODGE_STARTUP + DODGE_IFRAMES + DODGE_ENDLAG
DODGE_COOLDOWN    = 55      # frames before can dodge again

DI_MAX_ANGLE_DEG  = 25.0    # max trajectory deviation from Directional Influence

HITLAG_PER_DMG    = 0.4     # hitlag frames = damage × this (clamped 2–6)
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
    AIR_DODGING = auto()   # Brawlhalla-style directional air dodge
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


# ── Attack library (20 moves: 12 light + 8 heavy) ─────────────────────────────

ATTACK_LIBRARY: dict[str, AttackDef] = {

    # ── Ground lights ─────────────────────────────────────────────────────────
    "jab1": AttackDef(
        "jab1", startup=3, active=4, recovery=8,
        hb_offset_x=42, hb_offset_y=0, hb_w=46, hb_h=34,
        damage=4.0, base_kb=3.0, kb_angle=38,
        combo_follow="jab2", combo_window=14,
    ),
    "jab2": AttackDef(
        "jab2", startup=3, active=4, recovery=10,
        hb_offset_x=44, hb_offset_y=-5, hb_w=44, hb_h=32,
        damage=3.5, base_kb=2.5, kb_angle=42,
        combo_follow="jab3", combo_window=14,
    ),
    "jab3": AttackDef(
        "jab3", startup=4, active=5, recovery=14,
        hb_offset_x=46, hb_offset_y=0, hb_w=50, hb_h=38,
        damage=7.0, base_kb=7.0, kb_angle=38,
    ),
    "ftilt": AttackDef(
        "ftilt", startup=7, active=5, recovery=12,
        hb_offset_x=52, hb_offset_y=-4, hb_w=56, hb_h=40,
        damage=8.0, base_kb=6.5, kb_angle=36,
        combo_follow="utilt", combo_window=10,
    ),
    "utilt": AttackDef(
        "utilt", startup=5, active=5, recovery=12,
        hb_offset_x=0, hb_offset_y=-52, hb_w=44, hb_h=56,
        damage=9.0, base_kb=9.5, kb_angle=88,
    ),
    "dtilt": AttackDef(
        "dtilt", startup=5, active=7, recovery=13,
        hb_offset_x=34, hb_offset_y=24, hb_w=58, hb_h=34,
        damage=7.0, base_kb=6.0, kb_angle=28,
    ),
    "dash_l": AttackDef(
        "dash_l", startup=4, active=8, recovery=14,
        hb_offset_x=50, hb_offset_y=-6, hb_w=58, hb_h=48,
        damage=9.0, base_kb=8.0, kb_angle=33,
        combo_follow="uair", combo_window=8,
    ),

    # ── Aerial lights ─────────────────────────────────────────────────────────
    "nair": AttackDef(
        "nair", startup=4, active=10, recovery=7,
        hb_offset_x=0, hb_offset_y=0, hb_w=62, hb_h=66,
        damage=6.0, base_kb=5.5, kb_angle=45,
        combo_follow="fair", combo_window=12,
    ),
    "fair": AttackDef(
        "fair", startup=6, active=6, recovery=13,
        hb_offset_x=50, hb_offset_y=5, hb_w=54, hb_h=44,
        damage=9.0, base_kb=7.5, kb_angle=38,
    ),
    "bair": AttackDef(
        "bair", startup=5, active=7, recovery=11,
        hb_offset_x=-50, hb_offset_y=0, hb_w=52, hb_h=42,
        damage=10.0, base_kb=8.5, kb_angle=42,
        reverse_kb=True,
    ),
    "uair": AttackDef(
        "uair", startup=5, active=6, recovery=14,
        hb_offset_x=0, hb_offset_y=-54, hb_w=46, hb_h=56,
        damage=9.0, base_kb=9.5, kb_angle=88,
    ),
    "dair_l": AttackDef(
        "dair_l", startup=8, active=6, recovery=14,
        hb_offset_x=0, hb_offset_y=44, hb_w=44, hb_h=36,
        damage=8.0, base_kb=6.0, kb_angle=280,
    ),

    # ── Ground heavies ────────────────────────────────────────────────────────
    "heavy_n": AttackDef(
        "heavy_n", startup=16, active=5, recovery=20,
        hb_offset_x=48, hb_offset_y=-2, hb_w=60, hb_h=52,
        damage=18.0, base_kb=14.0, kb_angle=40,
    ),
    "heavy_f": AttackDef(
        "heavy_f", startup=18, active=4, recovery=24,
        hb_offset_x=56, hb_offset_y=-4, hb_w=66, hb_h=50,
        damage=22.0, base_kb=17.0, kb_angle=36,
    ),
    "heavy_u": AttackDef(
        "heavy_u", startup=14, active=5, recovery=22,
        hb_offset_x=0, hb_offset_y=-56, hb_w=48, hb_h=60,
        damage=16.0, base_kb=15.0, kb_angle=90,
    ),
    "heavy_d": AttackDef(
        "heavy_d", startup=12, active=6, recovery=20,
        hb_offset_x=36, hb_offset_y=26, hb_w=64, hb_h=38,
        damage=15.0, base_kb=11.0, kb_angle=25,
    ),
    "dash_h": AttackDef(
        "dash_h", startup=8, active=6, recovery=22,
        hb_offset_x=52, hb_offset_y=-8, hb_w=62, hb_h=54,
        damage=14.0, base_kb=12.0, kb_angle=34,
    ),

    # ── Aerial heavies ────────────────────────────────────────────────────────
    "dair_h": AttackDef(
        "dair_h", startup=14, active=4, recovery=22,
        hb_offset_x=0, hb_offset_y=46, hb_w=46, hb_h=42,
        damage=20.0, base_kb=13.0, kb_angle=270,
    ),
    "fair_h": AttackDef(
        "fair_h", startup=14, active=5, recovery=20,
        hb_offset_x=52, hb_offset_y=4, hb_w=60, hb_h=50,
        damage=18.0, base_kb=14.0, kb_angle=36,
    ),
    "uair_h": AttackDef(
        "uair_h", startup=12, active=5, recovery=22,
        hb_offset_x=0, hb_offset_y=-56, hb_w=50, hb_h=60,
        damage=16.0, base_kb=15.0, kb_angle=90,
    ),
}


# ── Player ────────────────────────────────────────────────────────────────────

class Player:
    def __init__(
        self,
        x: int, y: int,
        color: tuple,
        controls: dict,
        name: str = "P?",
        weight: float = 1.0,
        respawn_pos: Optional[tuple] = None,
    ):
        self.name        = name
        self.color       = color
        self.weight      = weight
        self.respawn_pos = respawn_pos or (x, y)
        self.controls    = controls   # keys: left,right,up,down,jump,light,heavy,shield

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

        # Combo
        self._combo_next:      str = ""
        self._combo_remaining: int = 0

        # ── NEW: Hitlag ────────────────────────────────────────────────────────
        # Both attacker and defender freeze for hitlag_frames when a hit lands.
        self.hitlag_frames: int = 0

        # ── NEW: Air dodge ─────────────────────────────────────────────────────
        self._dodge_frame:    int = 0
        self._dodge_cooldown: int = 0
        self._dodge_vx:     float = 0.0
        self._dodge_vy:     float = 0.0

        # ── NEW: Short hop ────────────────────────────────────────────────────
        # Window of frames after ground jump where releasing the key = short hop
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

        # Match hook
        self.pending_death = False

        self.state = PlayerState.AIRBORNE

        self._prev: dict[int, bool] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    def handle_input(self, keys):
        # During hitlag: freeze all input
        if self.hitlag_frames > 0:
            return

        c = self.controls

        def just(key) -> bool:
            return bool(keys[key]) and not self._prev.get(key, False)

        def released(key) -> bool:
            return not bool(keys[key]) and self._prev.get(key, False)

        jump_jp   = just(c['jump'])
        light_jp  = just(c['light'])
        heavy_jp  = just(c['heavy'])
        down_jp   = just(c['down'])
        shield_jp = just(c['shield'])
        shield_held = bool(keys[c['shield']])
        jump_released = released(c['jump'])

        for k in c.values():
            self._prev[k] = bool(keys[k])

        blocked   = self.state in (PlayerState.HITSTUN, PlayerState.DEAD,
                                   PlayerState.AIR_DODGING)
        in_attack = self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK)

        # ── Short hop check (runs even when "blocked") ────────────────────────
        if self._shorthop_window > 0:
            if jump_released:
                # Released within window → compress jump
                self.vy = min(self.vy, JUMP_FORCE * SHORT_HOP_RATIO)
                self._shorthop_window = 0
            else:
                self._shorthop_window -= 1

        if blocked:
            return

        # ── Shield (ground only) / Air dodge (air only) ───────────────────────
        if self.on_ground and shield_held and not in_attack and not self._shield_broken:
            self.state    = PlayerState.SHIELDING
            self._shield_hp = max(0.0, self._shield_hp - SHIELD_DEPLETE)
            if self._shield_hp <= 0:
                self._trigger_shield_break()
            return
        elif self.state == PlayerState.SHIELDING:
            self.state = PlayerState.IDLE

        # Air dodge — Brawlhalla style
        if shield_jp and not self.on_ground and self._dodge_cooldown == 0:
            self._start_air_dodge(keys, c)
            return

        # ── Horizontal movement ───────────────────────────────────────────────
        if not in_attack:
            h_dir = (-1 if keys[c['left']] else (1 if keys[c['right']] else 0))
            self._dir_streak = (
                min(self._dir_streak + 1, WALK_TO_RUN_FRAMES + 1)
                if h_dir == self._prev_h_dir and h_dir != 0
                else 0
            )
            self._prev_h_dir = h_dir

            is_running = self._dir_streak >= WALK_TO_RUN_FRAMES and self.on_ground
            speed = RUN_SPEED if is_running else WALK_SPEED
            accel = RUN_ACCEL if is_running else WALK_ACCEL

            if h_dir == -1:
                if self.vx > -speed:
                    self.vx = max(self.vx - accel, -speed)
                self.facing = -1
            elif h_dir == 1:
                if self.vx < speed:
                    self.vx = min(self.vx + accel, speed)
                self.facing = 1
        else:
            self._dir_streak = 0
            self._prev_h_dir = 0

        # ── Fast fall / Platform drop ─────────────────────────────────────────
        if down_jp:
            if not self.on_ground and self.vy >= 0:
                self.vy = FAST_FALL_SPEED
            elif self.on_ground:
                self._platform_pass = PLATFORM_PASS_FRAMES

        # ── Jump (short hop aware) ─────────────────────────────────────────────
        jumped = False
        if jump_jp and self.jumps_remaining > 0:
            is_dbl = self.jumps_remaining < 2
            self.vy = DOUBLE_JUMP_FORCE if is_dbl else JUMP_FORCE
            self.jumps_remaining -= 1
            self.on_ground = False
            self._platform_pass = 0
            jumped = True
            if not is_dbl:
                self._shorthop_window = SHORT_HOP_WINDOW  # ground jump only
            if hasattr(self, '_sfx_jump'):
                self._sfx_jump(is_dbl)

        # ── Combo cancel window ───────────────────────────────────────────────
        in_recovery = (
            in_attack and self._atk_def is not None
            and self._atk_frame > self._atk_def.startup + self._atk_def.active
        )
        can_combo = bool(self._combo_next) and self._combo_remaining > 0 and in_recovery

        # ── Light attack ──────────────────────────────────────────────────────
        if light_jp and not jumped:
            if can_combo:
                self._start_attack(self._combo_next)
                self._combo_next      = ""
                self._combo_remaining = 0
            elif not in_attack:
                self._select_attack(keys, c, heavy=False)

        # ── Heavy attack ──────────────────────────────────────────────────────
        if heavy_jp and not jumped and not in_attack:
            self._select_attack(keys, c, heavy=True)

    def update(self, platforms):
        # Hitlag freeze — skip ALL updates except countdown
        if self.hitlag_frames > 0:
            self.hitlag_frames -= 1
            return

        prev_ground = self.on_ground
        self._update_physics(platforms)
        self.just_landed = self.on_ground and not prev_ground
        self._update_combat()
        self._update_state()
        self._check_blast_zones()

    def receive_hit(self, hitbox: Hitbox, keys=None) -> bool:
        """
        Apply damage + knockback. Returns True if hit connected.
        Optional `keys` enables Directional Influence (DI).
        """
        if self._invincible_frames > 0 or self.state == PlayerState.DEAD:
            return False

        # Air-dodge i-frame window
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

        # ── DI: rotate knockback vector based on held direction ────────────────
        if keys is not None:
            self._apply_di(keys)

        self._hitstun_frames = max(8, int(kb * 0.65))
        self.state     = PlayerState.HITSTUN
        self.on_ground = False

        # Hitlag: freeze both defender and attacker
        lag = max(HITLAG_MIN, min(HITLAG_MAX, int(hitbox.damage * HITLAG_PER_DMG)))
        self.hitlag_frames          = lag
        hitbox.owner.hitlag_frames  = lag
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
        self._atk_def         = None
        self._atk_frame       = 0
        self._combo_next      = ""
        self._combo_remaining = 0
        self.pending_death    = False
        self.state            = PlayerState.AIRBORNE
        self._invincible_frames = RESPAWN_INVINCIBILITY_FRAMES
        self._dir_streak      = 0
        self._prev_h_dir      = 0

    def full_reset(self):
        self.respawn()

    def draw(self, surface: pygame.Surface, debug: bool = False):
        if self.state == PlayerState.DEAD and not self.pending_death:
            return

        flickering = (self._invincible_frames > 0
                      and (self._invincible_frames // 4) % 2 == 1)

        # Hitlag: white flash on both attacker and defender
        if self.hitlag_frames > 0:
            col = (255, 255, 255)
        elif flickering:
            col = (200, 200, 225)
        else:
            col = self.color

        # Air dodge trail (ghost images handled externally via just_dodging property)
        if self.state == PlayerState.AIR_DODGING:
            i_active = DODGE_STARTUP < self._dodge_frame <= DODGE_STARTUP + DODGE_IFRAMES
            if i_active:
                # Cyan tint during i-frames
                col = tuple(min(255, int(c * 0.4 + 0.6 * 200)) for c in self.color)
                col = (col[0], int(col[1] * 0.7 + 0.3 * 255), int(col[2] * 0.7 + 0.3 * 255))

        if self.state == PlayerState.SHIELDING:
            self._draw_shield(surface)

        self._draw_body(surface, col)
        self._draw_head(surface, col)

        if self.state == PlayerState.HITSTUN and self.hitlag_frames == 0:
            ov = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
            ov.fill((255, 0, 0, 55))
            surface.blit(ov, self.rect.topleft)

        if debug:
            self.hurtbox.draw(surface)
        for hb in self.active_hitboxes:
            hb.draw(surface)

    @property
    def just_dodging(self) -> bool:
        return self.state == PlayerState.AIR_DODGING

    # ── Private: input helpers ────────────────────────────────────────────────

    def _start_air_dodge(self, keys, c):
        h = (-1 if keys[c['left']] else (1 if keys[c['right']] else 0))
        v = (-1 if keys[c['up']]  else (1 if keys[c['down']]  else 0))
        if h == 0 and v == 0:
            h = self.facing   # default: dodge in facing direction

        length = math.sqrt(h * h + v * v)
        self._dodge_vx    = (h / length) * DODGE_SPEED
        self._dodge_vy    = (v / length) * DODGE_SPEED
        self._dodge_frame = 0
        self._dodge_cooldown = 0
        self.state = PlayerState.AIR_DODGING

    def _select_attack(self, keys, c, heavy: bool):
        up    = keys[c['up']]
        down  = keys[c['down']]
        left  = keys[c['left']]
        right = keys[c['right']]

        if self.on_ground:
            is_running = (self._dir_streak >= WALK_TO_RUN_FRAMES
                          and self.state == PlayerState.RUNNING)
            if heavy:
                if is_running:              name = "dash_h"
                elif up:                    name = "heavy_u"
                elif down:                  name = "heavy_d"
                elif right or left:
                    self.facing = 1 if right else -1
                    name = "heavy_f"
                else:                       name = "heavy_n"
            else:
                if is_running:              name = "dash_l"
                elif up:                    name = "utilt"
                elif down:                  name = "dtilt"
                elif right:
                    self.facing = 1;        name = "ftilt"
                elif left:
                    self.facing = -1;       name = "ftilt"
                else:                       name = "jab1"
        else:
            fwd  = (right and self.facing == 1)  or (left  and self.facing == -1)
            back = (right and self.facing == -1) or (left  and self.facing == 1)
            if heavy:
                if up:         name = "uair_h"
                elif down:     name = "dair_h"
                else:          name = "fair_h"
            else:
                if up:         name = "uair"
                elif down:     name = "dair_l"
                elif back:     name = "bair"
                elif fwd:      name = "fair"
                else:          name = "nair"

        self._start_attack(name)

    def _start_attack(self, name: str):
        atk = ATTACK_LIBRARY.get(name)
        if atk is None:
            return
        self._atk_def   = atk
        self._atk_frame = 0
        self.state = PlayerState.ATTACKING if self.on_ground else PlayerState.AIR_ATTACK

    # ── Private: combat ───────────────────────────────────────────────────────

    def _compute_kb(self, damage: float, base_kb: float) -> float:
        """KB = B + ((D × P × W) / 10), ceiling at 55."""
        return min(base_kb + (damage * self.damage_percent * self.weight) / 10.0, 55.0)

    def _apply_di(self, keys):
        """Directional Influence: rotate KB vector by up to DI_MAX_ANGLE_DEG."""
        c = self.controls
        di_x = (-1 if keys[c['left']] else (1 if keys[c['right']] else 0))
        di_y = (-1 if keys[c['up']]   else (1 if keys[c['down']]   else 0))
        if di_x == 0 and di_y == 0:
            return

        speed = math.sqrt(self.vx ** 2 + self.vy ** 2)
        if speed < 0.001:
            return

        cur_angle = math.atan2(-self.vy, self.vx)
        di_angle  = math.atan2(-di_y, di_x)
        diff      = di_angle - cur_angle
        while diff >  math.pi: diff -= 2 * math.pi
        while diff < -math.pi: diff += 2 * math.pi

        max_rot   = math.radians(DI_MAX_ANGLE_DEG)
        rotation  = max(-max_rot, min(max_rot, diff * 0.35))
        new_angle = cur_angle + rotation
        self.vx   =  math.cos(new_angle) * speed
        self.vy   = -math.sin(new_angle) * speed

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

        # Open combo window at start of recovery
        if (self._atk_frame == atk.startup + atk.active + 1
                and atk.combo_follow and atk.combo_window > 0):
            self._combo_next      = atk.combo_follow
            self._combo_remaining = min(atk.combo_window, atk.recovery)

        if self._atk_frame >= atk.total_frames:
            self._atk_def   = None
            self._atk_frame = 0

    def _tick_air_dodge(self):
        self._dodge_frame += 1
        if self._dodge_frame <= DODGE_STARTUP:
            # Startup: slow into dodge velocity
            t = self._dodge_frame / DODGE_STARTUP
            self.vx = self._dodge_vx * t
            self.vy = self._dodge_vy * t
        elif self._dodge_frame <= DODGE_STARTUP + DODGE_IFRAMES:
            # i-frame window: full velocity
            self.vx = self._dodge_vx
            self.vy = self._dodge_vy
        else:
            # End-lag: decelerate
            self.vx *= 0.80
            self.vy *= 0.80

        if self._dodge_frame >= DODGE_TOTAL:
            self.state           = PlayerState.AIRBORNE
            self._dodge_cooldown = DODGE_COOLDOWN

    # ── Private: physics ──────────────────────────────────────────────────────

    def _update_physics(self, platforms):
        if self.state == PlayerState.AIR_DODGING:
            # Dodge controls its own velocity; gravity suspended
            old_bottom  = self.rect.bottom
            self.y     += self.vy
            self.x     += self.vx
            self.rect.x = int(self.x)
            self.rect.y = int(self.y)
            self.on_ground = False
            self._resolve_platforms(platforms, old_bottom)
            if self.on_ground:
                self.y = float(self.rect.y)
            return

        # Normal physics
        if not self.on_ground:
            self.vy = min(self.vy + GRAVITY, MAX_FALL_SPEED)

        if self.state == PlayerState.HITSTUN:
            self.vx *= HITSTUN_FRICTION
        elif self.state == PlayerState.SHIELDING:
            self.vx *= 0.60
        elif self.on_ground:
            self.vx *= GROUND_FRICTION
        else:
            self.vx *= AIR_FRICTION

        self.x += self.vx
        self.rect.x = int(self.x)

        old_bottom     = self.rect.bottom
        self.y        += self.vy
        self.rect.y    = int(self.y)
        self.on_ground = False

        if self._platform_pass > 0:
            self._platform_pass -= 1
        else:
            self._resolve_platforms(platforms, old_bottom)

        if self.on_ground:
            self.y = float(self.rect.y)

    def _resolve_platforms(self, platforms, old_bottom: int):
        for plat in platforms:
            if not (
                self.vy >= 0
                and old_bottom <= plat.rect.top + 2
                and self.rect.bottom >= plat.rect.top   # >= fixes oscillation bug
                and self.rect.right  > plat.rect.left
                and self.rect.left   < plat.rect.right
            ):
                continue
            self.rect.bottom = plat.rect.top
            self.y           = float(self.rect.y)
            self.vy          = 0.0
            self.on_ground   = True
            self.jumps_remaining = 2
            self._shield_broken  = False
            self._dodge_cooldown = 0   # landing resets dodge

    # ── Private: update passes ────────────────────────────────────────────────

    def _update_combat(self):
        self.active_hitboxes = [hb for hb in self.active_hitboxes if hb.active]
        for hb in self.active_hitboxes:
            hb.update()

        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            self._tick_attack()

        if self.state == PlayerState.AIR_DODGING:
            self._tick_air_dodge()

        if self._combo_remaining > 0:
            self._combo_remaining -= 1
            if self._combo_remaining == 0:
                self._combo_next = ""

        if self.state == PlayerState.HITSTUN:
            self._hitstun_frames = max(0, self._hitstun_frames - 1)

        if self._invincible_frames > 0:
            self._invincible_frames -= 1

        if self._dodge_cooldown > 0:
            self._dodge_cooldown -= 1

        if self.state != PlayerState.SHIELDING and not self._shield_broken:
            self._shield_hp = min(SHIELD_MAX_HP, self._shield_hp + SHIELD_REGEN)

    def _update_state(self):
        if self.state == PlayerState.DEAD:
            return
        if self.state == PlayerState.AIR_DODGING:
            return   # _tick_air_dodge handles the transition
        if self.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            if self._atk_def is not None:
                return
        if self.state == PlayerState.HITSTUN:
            if self._hitstun_frames > 0:
                return
        if self.state == PlayerState.SHIELDING:
            return

        if self.on_ground:
            running = self._dir_streak >= WALK_TO_RUN_FRAMES and abs(self.vx) > 0.3
            self.state = (PlayerState.RUNNING if running
                          else PlayerState.WALKING if abs(self.vx) > 0.3
                          else PlayerState.IDLE)
        else:
            self.state = PlayerState.AIRBORNE

    def _check_blast_zones(self):
        if (self.rect.x      < BLAST_LEFT   or
            self.rect.right  > BLAST_RIGHT  or
            self.rect.y      < BLAST_TOP    or
            self.rect.bottom > BLAST_BOTTOM):
            self.state         = PlayerState.DEAD
            self.pending_death = True
            self.active_hitboxes.clear()

    # ── Private: draw helpers ─────────────────────────────────────────────────

    def _draw_body(self, surface: pygame.Surface, color: tuple):
        body = pygame.Rect(self.rect.x + 7, self.rect.y + 26,
                           self.rect.width - 14, self.rect.height - 26)
        dark = tuple(max(0, c - 45) for c in color)
        pygame.draw.rect(surface, color, body, border_radius=6)
        pygame.draw.rect(surface, dark,  body, 2, border_radius=6)
        for off in (-9, 9):
            leg = pygame.Rect(self.rect.centerx + off - 5,
                              self.rect.bottom - 8, 10, 8)
            pygame.draw.rect(surface, dark, leg, border_radius=4)

    def _draw_head(self, surface: pygame.Surface, color: tuple):
        cx   = self.rect.centerx
        cy   = self.rect.y + 14
        dark = tuple(max(0, c - 45) for c in color)
        pygame.draw.circle(surface, color, (cx, cy), 15)
        pygame.draw.circle(surface, dark,  (cx, cy), 15, 2)
        ex = cx + 8 * self.facing
        ey = cy - 2
        pygame.draw.circle(surface, (255, 255, 255), (ex, ey), 5)
        pygame.draw.circle(surface, (20, 20, 20), (ex + 2 * self.facing, ey), 3)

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
