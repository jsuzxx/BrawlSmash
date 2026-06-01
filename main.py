"""
BrawlSmash v0.2 — 2D platform fighter

Controls
────────
P1 : A / D  move     W  jump (edge-trigger)     F  shield
     W + G  up-attack     S + G  down-attack     G  attack
     S (air)  fast-fall   S (ground)  platform drop

P2 : ←/→  move     ↑  jump     K  shield     L  attack
     ↑ + L  up-attack   ↓ + L  down-attack
     ↓ (air)  fast-fall   ↓ (ground)  platform drop

Keys
────
F1  toggle debug (hitboxes + FPS)
P   pause / unpause
ESC quit / cancel win screen
R   rematch (on win screen)
"""

import sys
import pygame

from game.constants import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, TITLE,
    BG_TOP, BG_BOTTOM, COLOR_P1, COLOR_P2,
    DEFAULT_STOCKS,
)
from game.stage    import Stage
from game.player   import Player
from game.ui       import HUD
from game.particle import ParticleSystem
from game.camera   import Camera
from game.sound    import SoundManager
from game.match    import Match, MatchStatus


# ── Controls ──────────────────────────────────────────────────────────────────

_CONTROLS_P1 = {
    'left':   pygame.K_a,
    'right':  pygame.K_d,
    'up':     pygame.K_w,
    'down':   pygame.K_s,
    'jump':   pygame.K_w,
    'attack': pygame.K_g,
    'shield': pygame.K_f,
}

_CONTROLS_P2 = {
    'left':   pygame.K_LEFT,
    'right':  pygame.K_RIGHT,
    'up':     pygame.K_UP,
    'down':   pygame.K_DOWN,
    'jump':   pygame.K_UP,
    'attack': pygame.K_l,
    'shield': pygame.K_k,
}


class Game:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock  = pygame.time.Clock()
        self.debug  = False

        self._bg        = self._build_background()
        self._world_buf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.sfx        = SoundManager()
        self.particles  = ParticleSystem()
        self.camera     = Camera()

        self._ko_flash      = 0   # frames of white KO flash
        self._ko_flash_color = (255, 255, 255)

        self._init_entities()

    # ── Setup ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _build_background() -> pygame.Surface:
        bg = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        for y in range(SCREEN_HEIGHT):
            t = y / (SCREEN_HEIGHT - 1)
            c = tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3))
            pygame.draw.line(bg, c, (0, y), (SCREEN_WIDTH, y))
        return bg

    def _make_player(self, x, y, color, controls, name, respawn_pos):
        p = Player(x=x, y=y, color=color, controls=controls,
                   name=name, weight=1.0, respawn_pos=respawn_pos)
        # Attach sound callbacks
        p._sfx_jump         = self.sfx.jump
        p._sfx_shield       = self.sfx.shield_hit
        p._sfx_shield_break = self.sfx.shield_break
        return p

    def _init_entities(self):
        self.stage = Stage()
        self.p1 = self._make_player(390, 410, COLOR_P1, _CONTROLS_P1,
                                    "P1", respawn_pos=(390, 160))
        self.p2 = self._make_player(850, 410, COLOR_P2, _CONTROLS_P2,
                                    "P2", respawn_pos=(850, 160))
        self.players = [self.p1, self.p2]
        self.hud     = HUD(self.players)

        self.match = Match(self.players, stocks=DEFAULT_STOCKS)
        self.match.on_ko      = self._on_ko
        self.match.on_respawn = self._on_respawn

    # ── Match callbacks ───────────────────────────────────────────────────────

    def _on_ko(self, player):
        self.sfx.ko()
        self.camera.shake(10, 18)
        self._ko_flash       = 12
        self._ko_flash_color = player.color
        self.particles.emit_hit_sparks(
            player.rect.centerx, player.rect.centery,
            player.facing, 20.0,
        )

    def _on_respawn(self, player):
        self.particles.emit_respawn_aura(
            player.rect.centerx, player.rect.centery, player.color
        )

    # ── Game loop ─────────────────────────────────────────────────────────────

    def run(self):
        while True:
            if not self._handle_events():
                break
            keys = pygame.key.get_pressed()
            self._update(keys)
            self._draw()
            self.clock.tick(FPS)

        pygame.quit()
        sys.exit()

    # ── Events ────────────────────────────────────────────────────────────────

    def _handle_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.match.status == MatchStatus.GAME_OVER:
                        return False
                    if self.match.status == MatchStatus.PAUSED:
                        self.match.toggle_pause()
                    else:
                        return False

                elif event.key == pygame.K_p:
                    if self.match.status in (MatchStatus.PLAYING,
                                             MatchStatus.PAUSED):
                        self.match.toggle_pause()

                elif event.key == pygame.K_r:
                    if self.match.status == MatchStatus.GAME_OVER:
                        self._rematch()

                elif event.key == pygame.K_F1:
                    self.debug = not self.debug

        return True

    # ── Update ────────────────────────────────────────────────────────────────

    def _update(self, keys):
        if self.match.status != MatchStatus.PLAYING:
            if self._ko_flash > 0:
                self._ko_flash -= 1
            return

        # Input
        for player in self.players:
            player.handle_input(keys)

        # Hitbox collision
        self._resolve_hits()

        # Physics + combat
        platforms = self.stage.get_platforms()
        for player in self.players:
            player.update(platforms)
            if player.just_landed:
                self.sfx.land()
                self.particles.emit_landing_dust(
                    player.rect.centerx, player.rect.bottom
                )

        # Match (stocks / respawn)
        self.match.update()

        # Particles + camera
        self.particles.update()
        self.camera.update()

        if self._ko_flash > 0:
            self._ko_flash -= 1

    def _resolve_hits(self):
        for attacker in self.players:
            for hb in attacker.active_hitboxes:
                if not hb.active:
                    continue
                hb_rect = hb.get_rect()
                for defender in self.players:
                    if defender is attacker:
                        continue
                    if id(defender) in hb.hit_targets:
                        continue
                    if not hb_rect.colliderect(defender.hurtbox.get_rect()):
                        continue

                    connected = defender.receive_hit(hb)
                    hb.hit_targets.add(id(defender))

                    if connected:
                        # Feedback
                        impact_x = hb_rect.centerx
                        impact_y = hb_rect.centery
                        self.sfx.hit(hb.damage)
                        self.particles.emit_hit_sparks(
                            impact_x, impact_y, attacker.facing, hb.damage
                        )
                        shake_mag = min(9.0, hb.damage * 0.45)
                        self.camera.shake(shake_mag, 10)

    # ── Draw ──────────────────────────────────────────────────────────────────

    def _draw(self):
        # World layer (subject to camera shake)
        w = self._world_buf
        w.blit(self._bg, (0, 0))
        self.stage.draw(w)
        self.particles.draw(w)
        for player in self.players:
            player.draw(w, debug=self.debug)

        # Blit world with shake offset
        self.screen.fill(BG_BOTTOM)
        self.screen.blit(w, self.camera.offset)

        # KO flash (white/color flash over screen, no shake)
        if self._ko_flash > 0:
            ratio = self._ko_flash / 12
            flash_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            flash_surf.fill((*self._ko_flash_color, int(180 * ratio)))
            self.screen.blit(flash_surf, (0, 0))

        # HUD (always on top, no shake)
        self.hud.draw(self.screen, self.match.stocks,
                      fps=self.clock.get_fps(), debug=self.debug)

        # Overlays
        if self.match.status == MatchStatus.GAME_OVER:
            self.hud.draw_game_over(self.screen, self.match.winner)
        elif self.match.status == MatchStatus.PAUSED:
            self.hud.draw_pause(self.screen)

        pygame.display.flip()

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _rematch(self):
        self.particles._particles.clear()
        self.camera.offset = (0, 0)
        self.match.reset(DEFAULT_STOCKS)


if __name__ == "__main__":
    Game().run()
