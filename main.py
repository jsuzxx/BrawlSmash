"""
BrawlSmash v0.3
Entry point — App manages scene transitions (Title → Settings → Game).

In-game controls
────────────────
P1 : A/D move   W jump   F shield   G light attack   H heavy attack
     S (air) fast-fall   S (ground) platform drop

P2 : ←/→ move   ↑ jump   K shield   L light attack   ; heavy attack
     ↓ (air) fast-fall   ↓ (ground) platform drop

Global
──────
P       pause / resume
F1      debug overlay (hitboxes + FPS)
R       rematch (on win screen)
ESC     back / quit
"""

import sys
import pygame

from game.constants    import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, TITLE,
    BG_TOP, BG_BOTTOM, COLOR_P1, COLOR_P2, DEFAULT_STOCKS,
)
from game.stage        import Stage
from game.player       import Player
from game.ui           import HUD
from game.particle     import ParticleSystem
from game.camera       import Camera
from game.sound        import SoundManager
from game.match        import Match, MatchStatus
from game.app_settings import settings
from game.scenes       import TitleScene, SettingsScene


# ── App ───────────────────────────────────────────────────────────────────────

class App:
    """Top-level object. Owns the window, clock, and scene stack."""

    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock  = pygame.time.Clock()

        settings.load()

        self._bg  = self._build_bg()
        self.sfx  = SoundManager()
        self.sfx.set_volume(settings.sfx_volume)

        self._scene: str = "title"   # "title" | "settings" | "game"
        self._title    = TitleScene(self._bg)
        self._settings = SettingsScene(
            self._bg,
            sfx_volume=settings.sfx_volume,
            on_volume_change=self._on_volume_change,
        )
        self._game: "_GameScene | None" = None

    # ── Loop ──────────────────────────────────────────────────────────────────

    def run(self):
        while True:
            events = pygame.event.get()
            for e in events:
                if e.type == pygame.QUIT:
                    self._quit()

            result = self._dispatch(events)
            if result == "quit":
                self._quit()
            elif result and result != self._scene:
                self._switch(result)

            self.clock.tick(FPS)

    def _dispatch(self, events: list) -> str:
        if self._scene == "title":
            self._title.update()
            self._title.draw(self.screen)
            pygame.display.flip()
            return self._title.handle_events(events)

        if self._scene == "settings":
            self._settings.update()
            self._settings.draw(self.screen)
            pygame.display.flip()
            return self._settings.handle_events(events)

        if self._scene == "game":
            return self._game.tick(events, self.screen, self.clock.get_fps())

        return ""

    def _switch(self, scene: str):
        self._scene = scene
        if scene == "game":
            self._game = _GameScene(self._bg, self.sfx)

    def _on_volume_change(self, vol: float):
        settings.sfx_volume = vol
        self.sfx.set_volume(vol)
        settings.save()

    def _quit(self):
        settings.save()
        pygame.quit()
        sys.exit()

    @staticmethod
    def _build_bg() -> pygame.Surface:
        bg = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        for y in range(SCREEN_HEIGHT):
            t = y / (SCREEN_HEIGHT - 1)
            c = tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3))
            pygame.draw.line(bg, c, (0, y), (SCREEN_WIDTH, y))
        return bg


# ── Game scene ────────────────────────────────────────────────────────────────

class _GameScene:
    """Wraps all gameplay: physics, combat, match, particles, camera."""

    def __init__(self, bg: pygame.Surface, sfx: SoundManager):
        self._bg        = bg
        self._sfx       = sfx
        self._world     = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.particles  = ParticleSystem()
        self.camera     = Camera()
        self.debug      = False
        self._ko_flash  = 0
        self._ko_color  = (255, 255, 255)

        self._build_entities()

    def _build_entities(self):
        self.stage = Stage()

        p1_ctrl = settings.p1_controls
        p2_ctrl = settings.p2_controls

        self.p1 = self._make_player(390, 410, COLOR_P1, p1_ctrl, "P1", (390, 160))
        self.p2 = self._make_player(850, 410, COLOR_P2, p2_ctrl, "P2", (850, 160))
        self.players = [self.p1, self.p2]

        self.hud   = HUD(self.players)
        self.match = Match(self.players, DEFAULT_STOCKS)
        self.match.on_ko      = self._on_ko
        self.match.on_respawn = self._on_respawn

    def _make_player(self, x, y, color, ctrl, name, respawn):
        p = Player(x=x, y=y, color=color, controls=ctrl,
                   name=name, weight=1.0, respawn_pos=respawn)
        p._sfx_jump         = self._sfx.jump
        p._sfx_shield       = self._sfx.shield_hit
        p._sfx_shield_break = self._sfx.shield_break
        return p

    # ── Per-frame entry ───────────────────────────────────────────────────────

    def tick(self, events: list, screen: pygame.Surface, fps: float) -> str:
        result = self._handle_events(events)
        if result:
            return result

        keys = pygame.key.get_pressed()
        if self.match.status == MatchStatus.PLAYING:
            self._update(keys)

        self._draw(screen, fps)
        pygame.display.flip()

        # Countdown KO flash regardless of pause state
        if self._ko_flash > 0:
            self._ko_flash -= 1

        return ""

    # ── Events ────────────────────────────────────────────────────────────────

    def _handle_events(self, events: list) -> str:
        for e in events:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    if self.match.status == MatchStatus.GAME_OVER:
                        return "title"
                    return "title"
                if e.key == pygame.K_p:
                    if self.match.status in (MatchStatus.PLAYING, MatchStatus.PAUSED):
                        self.match.toggle_pause()
                if e.key == pygame.K_r:
                    if self.match.status == MatchStatus.GAME_OVER:
                        self._rematch()
                if e.key == pygame.K_F1:
                    self.debug = not self.debug
        return ""

    # ── Update ────────────────────────────────────────────────────────────────

    def _update(self, keys):
        for p in self.players:
            p.handle_input(keys)

        self._resolve_hits()

        plats = self.stage.get_platforms()
        for p in self.players:
            p.update(plats)
            if p.just_landed:
                self._sfx.land()
                self.particles.emit_landing_dust(p.rect.centerx, p.rect.bottom)

        self.match.update()
        self.particles.update()
        self.camera.update()

    def _resolve_hits(self):
        for attacker in self.players:
            for hb in attacker.active_hitboxes:
                if not hb.active:
                    continue
                hb_rect = hb.get_rect()
                for defender in self.players:
                    if defender is attacker or id(defender) in hb.hit_targets:
                        continue
                    if hb_rect.colliderect(defender.hurtbox.get_rect()):
                        if defender.receive_hit(hb):
                            hb.hit_targets.add(id(defender))
                            self._sfx.hit(hb.damage)
                            self.particles.emit_hit_sparks(
                                hb_rect.centerx, hb_rect.centery,
                                attacker.facing, hb.damage,
                            )
                            self.camera.shake(min(9.0, hb.damage * 0.45), 10)
                        else:
                            hb.hit_targets.add(id(defender))

    # ── Match callbacks ───────────────────────────────────────────────────────

    def _on_ko(self, player):
        self._sfx.ko()
        self.camera.shake(10, 18)
        self._ko_flash = 14
        self._ko_color = player.color
        self.particles.emit_hit_sparks(
            player.rect.centerx, player.rect.centery,
            player.facing, 25.0,
        )

    def _on_respawn(self, player):
        self.particles.emit_respawn_aura(
            player.rect.centerx, player.rect.centery, player.color
        )

    # ── Draw ──────────────────────────────────────────────────────────────────

    def _draw(self, screen: pygame.Surface, fps: float):
        w = self._world
        w.blit(self._bg, (0, 0))
        self.stage.draw(w)
        self.particles.draw(w)
        for p in self.players:
            p.draw(w, debug=self.debug)

        screen.fill(BG_BOTTOM)
        screen.blit(w, self.camera.offset)

        if self._ko_flash > 0:
            ratio = self._ko_flash / 14
            fl = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            fl.fill((*self._ko_color, int(170 * ratio)))
            screen.blit(fl, (0, 0))

        self.hud.draw(screen, self.match.stocks,
                      fps=fps, debug=self.debug)

        if self.match.status == MatchStatus.GAME_OVER:
            self.hud.draw_game_over(screen, self.match.winner)
        elif self.match.status == MatchStatus.PAUSED:
            self.hud.draw_pause(screen)

    def _rematch(self):
        self.particles._particles.clear()
        self.camera.offset = (0, 0)
        self.match.reset(DEFAULT_STOCKS)


if __name__ == "__main__":
    App().run()
