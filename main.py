"""
BrawlSmash v0.4

Controls
────────
P1  A/D move  |  W jump (short-hop: release < 5 frames)  |  F shield/air-dodge
    G light attack  |  H heavy attack  |  S fast-fall / platform-drop

P2  ←/→ move  |  ↑ jump  |  K shield/air-dodge
    L light  |  ; heavy  |  ↓ fast-fall / platform-drop

During knockback: hold any direction for DI (up to 25° trajectory shift).
Air dodge: press shield key in the air → 8-directional i-frame dodge.

Global
──────
F1  debug overlay  |  P pause  |  R rematch  |  ESC menu / quit
"""

import sys
import pygame

from game.constants    import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, TITLE,
    BG_BOTTOM, COLOR_P1, COLOR_P2, DEFAULT_STOCKS,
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


# ── App (scene router) ────────────────────────────────────────────────────────

class App:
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

        self._scene = "title"
        self._title    = TitleScene(self._bg)
        self._settings = SettingsScene(
            self._bg, sfx_volume=settings.sfx_volume,
            on_volume_change=self._on_vol,
        )
        self._game: "_GameScene | None" = None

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

        if self._scene == "game" and self._game:
            return self._game.tick(events, self.screen, self.clock.get_fps())

        return ""

    def _switch(self, scene: str):
        self._scene = scene
        if scene == "game":
            self._game = _GameScene(self._bg, self.sfx)

    def _on_vol(self, vol: float):
        settings.sfx_volume = vol
        self.sfx.set_volume(vol)
        settings.save()

    def _quit(self):
        settings.save()
        pygame.quit()
        sys.exit()

    @staticmethod
    def _build_bg() -> pygame.Surface:
        from game.constants import BG_TOP
        bg = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        for y in range(SCREEN_HEIGHT):
            t = y / (SCREEN_HEIGHT - 1)
            c = tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3))
            pygame.draw.line(bg, c, (0, y), (SCREEN_WIDTH, y))
        return bg


# ── Game scene ────────────────────────────────────────────────────────────────

_COMBO_TIMEOUT = 180    # frames before combo counter resets (3 s)
_COMBO_FADE    = 90     # frames to fade out the combo text


class _GameScene:
    def __init__(self, bg: pygame.Surface, sfx: SoundManager):
        self._bg    = bg
        self._sfx   = sfx
        self._world = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

        self.particles = ParticleSystem()
        self.camera    = Camera()
        self.debug     = False

        self._ko_flash = 0
        self._ko_color = (255, 255, 255)

        # Combo tracking: player → (hit_count, timer)
        self._combo: dict = {}
        # Percentage-shake: player → frames remaining
        self._pct_shake: dict = {}

        self._build_entities()

    def _build_entities(self):
        self.stage = Stage()
        self.p1 = self._make_player(390, 410, COLOR_P1,
                                    settings.p1_controls, "P1", (390, 160))
        self.p2 = self._make_player(850, 410, COLOR_P2,
                                    settings.p2_controls, "P2", (850, 160))
        self.players = [self.p1, self.p2]

        self._combo     = {p: (0, 0) for p in self.players}
        self._pct_shake = {p: 0      for p in self.players}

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

    # ── Per-frame ─────────────────────────────────────────────────────────────

    def tick(self, events: list, screen: pygame.Surface, fps: float) -> str:
        result = self._handle_events(events)
        if result:
            return result

        keys = pygame.key.get_pressed()
        if self.match.status == MatchStatus.PLAYING:
            self._update(keys)

        self._draw(screen, fps)
        pygame.display.flip()

        if self._ko_flash > 0:
            self._ko_flash -= 1

        return ""

    def _handle_events(self, events: list) -> str:
        for e in events:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return "title"
                if e.key == pygame.K_p:
                    if self.match.status in (MatchStatus.PLAYING, MatchStatus.PAUSED):
                        self.match.toggle_pause()
                if e.key == pygame.K_r and self.match.status == MatchStatus.GAME_OVER:
                    self._rematch()
                if e.key == pygame.K_F1:
                    self.debug = not self.debug
        return ""

    # ── Update ────────────────────────────────────────────────────────────────

    def _update(self, keys):
        for p in self.players:
            p.handle_input(keys)

        self._resolve_hits(keys)

        plats = self.stage.get_platforms()
        for p in self.players:
            p.update(plats)
            if p.just_landed:
                self._sfx.land()
                self.particles.emit_landing_dust(p.rect.centerx, p.rect.bottom)

        # Combo timer decay
        for p in self.players:
            count, timer = self._combo[p]
            if timer > 0:
                self._combo[p] = (count, timer - 1)
            elif count > 0:
                self._combo[p] = (0, 0)

        # Pct shake decay
        for p in self.players:
            if self._pct_shake[p] > 0:
                self._pct_shake[p] -= 1

        self.match.update()
        self.particles.update()
        self.camera.update(self.players)

    def _resolve_hits(self, keys):
        for attacker in self.players:
            for hb in attacker.active_hitboxes:
                if not hb.active:
                    continue
                hb_rect = hb.get_rect()
                for defender in self.players:
                    if defender is attacker or id(defender) in hb.hit_targets:
                        continue
                    if not hb_rect.colliderect(defender.hurtbox.get_rect()):
                        continue

                    # Pass keys for DI
                    connected = defender.receive_hit(hb, keys)
                    hb.hit_targets.add(id(defender))

                    if connected:
                        # SFX + particles
                        self._sfx.hit(hb.damage)
                        self.particles.emit_hit_sparks(
                            hb_rect.centerx, hb_rect.centery,
                            attacker.facing, hb.damage,
                        )
                        self.camera.shake(min(9.0, hb.damage * 0.45), 10)

                        # Combo counter
                        count, _ = self._combo[attacker]
                        self._combo[attacker] = (count + 1, _COMBO_TIMEOUT)

                        # Pct shake on defender
                        self._pct_shake[defender] = 8
                    else:
                        pass  # shield / i-frame

    # ── Match callbacks ───────────────────────────────────────────────────────

    def _on_ko(self, player):
        self._sfx.ko()
        self.camera.shake(12, 20)
        self._ko_flash = 16
        self._ko_color = player.color
        self.particles.emit_hit_sparks(
            player.rect.centerx, player.rect.centery,
            player.facing, 28.0,
        )
        # Reset combo for eliminated player
        self._combo[player] = (0, 0)

    def _on_respawn(self, player):
        self.particles.emit_respawn_aura(
            player.rect.centerx, player.rect.centery, player.color
        )

    # ── Draw ──────────────────────────────────────────────────────────────────

    def _draw(self, screen: pygame.Surface, fps: float):
        w = self._world
        self.stage.draw(w)
        self.particles.draw(w)

        # Dodge ghost trail
        for p in self.players:
            if p.just_dodging:
                ghost = pygame.Surface(p.rect.size, pygame.SRCALPHA)
                ghost.fill((*p.color, 55))
                w.blit(ghost, p.rect.topleft)

        for p in self.players:
            p.draw(w, debug=self.debug)

        # Apply camera (zoom + shake) to screen
        self.camera.apply(w, screen)

        # KO flash overlay (screen-space, no shake)
        if self._ko_flash > 0:
            ratio = self._ko_flash / 16
            fl = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            fl.fill((*self._ko_color, int(160 * ratio)))
            screen.blit(fl, (0, 0))

        # ── HUD (always screen-space, no shake/zoom) ──────────────────────────
        # Build combo display dict: player → (count, alpha)
        combo_display = {}
        for p in self.players:
            count, timer = self._combo[p]
            if count >= 2 and timer > 0:
                alpha = min(255, timer * 255 // _COMBO_FADE)
                combo_display[p] = (count, alpha)

        pct_shake_vals = [
            (self._pct_shake[p] % 2) * 4 - 2 if self._pct_shake[p] > 0 else 0
            for p in self.players
        ]

        self.hud.draw(
            screen, self.match.stocks,
            fps=fps, debug=self.debug,
            combo=combo_display,
            pct_shake=pct_shake_vals,
        )

        if self.match.status == MatchStatus.GAME_OVER:
            self.hud.draw_game_over(screen, self.match.winner)
        elif self.match.status == MatchStatus.PAUSED:
            self.hud.draw_pause(screen)

    def _rematch(self):
        self.particles._particles.clear()
        self.camera.offset = (0, 0)
        self._combo     = {p: (0, 0) for p in self.players}
        self._pct_shake = {p: 0      for p in self.players}
        self.match.reset(DEFAULT_STOCKS)


if __name__ == "__main__":
    App().run()
