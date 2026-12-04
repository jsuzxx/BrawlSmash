"""
BrawlSmash v0.6

Controls
────────
P1  A/D move  |  W jump (short-hop: release < 5 frames)  |  F air-dodge/shield
    G light  |  H heavy  |  S fast-fall / platform-drop
    DI: hold any direction during knockback to shift trajectory ±25°

P2  ←/→ move  |  ↑ jump  |  J air-dodge/shield
    K light   |  L heavy  |  ↓ fast-fall / platform-drop

Global: F1 debug  |  P pause  |  R rematch (game-over screen)  |  ESC menu
"""

import sys
import pygame

from game.constants    import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, TITLE,
    BG_BOTTOM, COLOR_P1, COLOR_P2, DEFAULT_STOCKS,
)
from game.stage        import Stage
from game.player       import Player, PlayerState
from game.ui           import HUD
from game.particle     import ParticleSystem
from game.camera       import Camera
from game.sound        import SoundManager
from game.match        import Match, MatchStatus
from game.app_settings import settings
from game.scenes       import TitleScene, SettingsScene

_COMBO_TIMEOUT = 180   # 3 s before combo resets
_COMBO_FADE    = 90    # fade duration in frames


# ── App (scene router) ────────────────────────────────────────────────────────

class App:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()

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
        # Persist once per transition instead of on every slider mouse-move.
        settings.save()
        self._scene = scene
        if scene == "game":
            self._game = _GameScene(self._bg, self.sfx)

    def _on_vol(self, vol: float):
        settings.sfx_volume = vol
        self.sfx.set_volume(vol)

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

class _GameScene:
    def __init__(self, bg: pygame.Surface, sfx: SoundManager):
        self._bg    = bg
        self._sfx   = sfx
        self._world = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

        self.particles = ParticleSystem()
        self.camera    = Camera()
        self.debug     = False

        self._ko_flash  = 0
        self._ko_color  = (255, 255, 255)

        # Combo tracking: player → (count, timer)
        self._combo: dict = {}
        # Pct shake: player → frames remaining
        self._pct_shake: dict = {}

        # Run dust timer: player → frames since last puff
        self._run_dust_timer: dict = {}

        self._build_entities()

    def _build_entities(self):
        self.stage = Stage()
        self.p1 = self._make_player(390, 410, COLOR_P1,
                                    settings.p1_controls, "P1", (390, 160))
        self.p2 = self._make_player(850, 410, COLOR_P2,
                                    settings.p2_controls, "P2", (850, 160))
        self.players = [self.p1, self.p2]

        self._combo          = {p: (0, 0) for p in self.players}
        self._pct_shake      = {p: 0      for p in self.players}
        self._run_dust_timer = {p: 0      for p in self.players}

        self.hud   = HUD(self.players)
        self.match = Match(self.players, DEFAULT_STOCKS)
        self.match.on_ko      = self._on_ko
        self.match.on_respawn = self._on_respawn
        self.match.on_beep    = self._on_beep

    def _make_player(self, x, y, color, ctrl, name, respawn):
        p = Player(x=x, y=y, color=color, controls=ctrl,
                   name=name, weight=1.0, respawn_pos=respawn)
        p._sfx_jump         = self._sfx.jump
        p._sfx_shield       = self._sfx.shield_hit
        p._sfx_shield_break = self._sfx.shield_break
        p._sfx_whoosh       = self._sfx.whoosh
        p.on_shield_break   = lambda pl: self.particles.emit_shield_break(
            pl.rect.centerx, pl.rect.centery, pl.color)
        return p

    # ── Per-frame ─────────────────────────────────────────────────────────────

    def tick(self, events: list, screen: pygame.Surface, fps: float) -> str:
        result = self._handle_events(events)
        if result:
            return result

        keys = pygame.key.get_pressed()
        # Update physics/combat only while playing
        if self.match.status == MatchStatus.PLAYING:
            self._update(keys)
        # Countdown advances regardless
        if self.match.status == MatchStatus.COUNTDOWN:
            self.match.update()

        self._draw(screen, fps)
        pygame.display.flip()

        if self._ko_flash > 0:
            self._ko_flash -= 1
        return ""

    # ── Events ────────────────────────────────────────────────────────────────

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

            # Running dust puff every 6 frames
            if p.state == PlayerState.RUNNING:
                self._run_dust_timer[p] = self._run_dust_timer.get(p, 0) + 1
                if self._run_dust_timer[p] >= 6:
                    self._run_dust_timer[p] = 0
                    self.particles.emit_run_dust(
                        p.rect.centerx - p.facing * 12, p.rect.bottom, p.facing)
            else:
                self._run_dust_timer[p] = 0

        # Combo timer decay
        for p in self.players:
            count, timer = self._combo[p]
            self._combo[p] = (count if timer > 1 else 0, max(0, timer - 1))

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

                    connected = defender.receive_hit(hb, keys)
                    hb.hit_targets.add(id(defender))

                    if connected:
                        self._sfx.hit(hb.damage)
                        cx, cy = hb_rect.centerx, hb_rect.centery
                        self.particles.emit_hit_sparks(cx, cy, attacker.facing, hb.damage)
                        self.particles.emit_shockwave(cx, cy, attacker.color, hb.damage)
                        self.particles.emit_damage_number(
                            defender.rect.centerx,
                            defender.rect.top - 10,
                            hb.damage, defender.color
                        )
                        self.camera.shake(min(9.0, hb.damage * 0.45), 10)

                        count, _ = self._combo[attacker]
                        self._combo[attacker] = (count + 1, _COMBO_TIMEOUT)
                        self._pct_shake[defender] = 8

    # ── Match callbacks ───────────────────────────────────────────────────────

    def _on_ko(self, player):
        self._sfx.ko()
        self.camera.shake(12, 22)
        self._ko_flash = 18
        self._ko_color = player.color
        self.particles.emit_hit_sparks(
            player.rect.centerx, player.rect.centery,
            player.facing, 30.0)
        self.particles.emit_shockwave(
            player.rect.centerx, player.rect.centery,
            player.color, 30.0)
        self.hud.push_ko_text(player)
        self._combo[player] = (0, 0)

    def _on_respawn(self, player):
        self.particles.emit_respawn_aura(
            player.rect.centerx, player.rect.centery, player.color)

    def _on_beep(self, phase_idx: int):
        self._sfx.beep(final=(phase_idx == 3))

    # ── Draw ──────────────────────────────────────────────────────────────────

    def _draw(self, screen: pygame.Surface, fps: float):
        w = self._world
        self.stage.draw(w)
        self.particles.draw(w)

        # Dodge ghost trail
        for p in self.players:
            if p.just_dodging:
                ghost = pygame.Surface(p.rect.size, pygame.SRCALPHA)
                ghost.fill((*p.color, 50))
                w.blit(ghost, p.rect.topleft)

        for p in self.players:
            p.draw(w, debug=self.debug)

        self.camera.apply(w, screen)

        # KO flash
        if self._ko_flash > 0:
            ratio = self._ko_flash / 18
            fl = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            fl.fill((*self._ko_color, int(150 * ratio)))
            screen.blit(fl, (0, 0))

        # Combo display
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
            max_stocks=self.match.max_stocks,
        )

        # Countdown overlay (drawn on top of HUD). FIGHT! is shown while the
        # players already have control, so the match never feels frozen.
        if self.match.status == MatchStatus.COUNTDOWN:
            self.hud.draw_countdown(
                screen, self.match.countdown_label, self.match.countdown_phase)
        elif self.match.fight_banner > 0:
            self.hud.draw_countdown(screen, "FIGHT!", 3)

        if self.match.status == MatchStatus.GAME_OVER:
            self.hud.draw_game_over(screen, self.match.winner)
        elif self.match.status == MatchStatus.PAUSED:
            self.hud.draw_pause(screen)

    def _rematch(self):
        self.particles.clear()
        self.camera.reset()
        self._ko_flash       = 0
        self._combo          = {p: (0, 0) for p in self.players}
        self._pct_shake      = {p: 0      for p in self.players}
        self._run_dust_timer = {p: 0      for p in self.players}
        self.match.reset(DEFAULT_STOCKS)


def main():
    App().run()


if __name__ == "__main__":
    main()
