"""
BrawlSmash — 2D platform fighter
Entry point and main game loop.

Controls
────────
P1 : A/D move · W jump · W+G up-attack · S+G down-attack · G neutral attack
P2 : ←/→ move · ↑ jump · ↑+L up-attack · ↓+L down-attack · L neutral attack

Tips
────
• Hold the directional key BEFORE pressing attack to trigger tilts.
• Jump is edge-triggered: holding W/↑ lets you follow up with an up-attack
  on the same key without double-jumping.
• F1 toggles hitbox / hurtbox debug overlay.
• ESC to quit.
"""

import sys
import pygame

from game.constants import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, TITLE,
    BG_TOP, BG_BOTTOM, COLOR_P1, COLOR_P2,
)
from game.stage  import Stage
from game.player import Player
from game.ui     import HUD


class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock  = pygame.time.Clock()
        self.debug  = False

        self._bg = self._build_background()
        self._init_entities()

    # ── Setup ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _build_background() -> pygame.Surface:
        """Pre-render a vertical gradient so the fill is free at runtime."""
        bg = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        for y in range(SCREEN_HEIGHT):
            t = y / (SCREEN_HEIGHT - 1)
            color = tuple(int(BG_TOP[c] + (BG_BOTTOM[c] - BG_TOP[c]) * t) for c in range(3))
            pygame.draw.line(bg, color, (0, y), (SCREEN_WIDTH, y))
        return bg

    def _init_entities(self):
        self.stage = Stage()

        controls_p1 = {
            'left':   pygame.K_a,
            'right':  pygame.K_d,
            'up':     pygame.K_w,
            'down':   pygame.K_s,
            'jump':   pygame.K_w,
            'attack': pygame.K_g,
        }
        controls_p2 = {
            'left':   pygame.K_LEFT,
            'right':  pygame.K_RIGHT,
            'up':     pygame.K_UP,
            'down':   pygame.K_DOWN,
            'jump':   pygame.K_UP,
            'attack': pygame.K_l,
        }

        self.p1 = Player(
            x=390, y=410, color=COLOR_P1, controls=controls_p1,
            name="P1", weight=1.0, respawn_pos=(390, 160),
        )
        self.p2 = Player(
            x=850, y=410, color=COLOR_P2, controls=controls_p2,
            name="P2", weight=1.0, respawn_pos=(850, 160),
        )
        self.players = [self.p1, self.p2]
        self.hud     = HUD(self.players)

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

    # ── Per-frame ─────────────────────────────────────────────────────────────

    def _handle_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_F1:
                    self.debug = not self.debug
        return True

    def _update(self, keys):
        for player in self.players:
            player.handle_input(keys)

        self._resolve_hitbox_collisions()

        platforms = self.stage.get_platforms()
        for player in self.players:
            player.update(platforms)

    def _resolve_hitbox_collisions(self):
        """Check every active hitbox against every opponent's hurtbox."""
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
                    if hb_rect.colliderect(defender.hurtbox.get_rect()):
                        defender.receive_hit(hb)
                        hb.hit_targets.add(id(defender))

    def _draw(self):
        self.screen.blit(self._bg, (0, 0))
        self.stage.draw(self.screen)
        for player in self.players:
            player.draw(self.screen, debug=self.debug)
        self.hud.draw(self.screen, fps=self.clock.get_fps(), debug=self.debug)
        pygame.display.flip()


if __name__ == "__main__":
    Game().run()
