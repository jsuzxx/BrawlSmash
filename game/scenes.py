"""
Non-game screens: TitleScene and SettingsScene.

``handle_events`` returns a scene key ("game", "settings", "title", "quit")
to request a transition, or "" to stay in the current scene.
"""
import random
import pygame

from game.constants  import (
    SCREEN_WIDTH, SCREEN_HEIGHT, WHITE, COLOR_P1, COLOR_P2, VERSION,
)
from game.widgets    import Button, Slider
from game.particle   import ParticleSystem


# ── Helpers ───────────────────────────────────────────────────────────────────

def _center_x(surf: pygame.Surface, ref_w: int = SCREEN_WIDTH) -> int:
    return ref_w // 2 - surf.get_width() // 2


# ── Title Screen ──────────────────────────────────────────────────────────────

class TitleScene:
    """Main menu: Play, Settings, Quit."""

    def __init__(self, bg: pygame.Surface):
        self._bg  = bg
        self._f96 = pygame.font.SysFont("arial", 96, bold=True)
        self._f28 = pygame.font.SysFont("arial", 28)
        self._f32 = pygame.font.SysFont("arial", 32, bold=True)
        self._f15 = pygame.font.SysFont("arial", 15)

        cx = SCREEN_WIDTH // 2
        self._btn_play     = Button(cx - 130, 370, 260, 58, "PLAY",     self._f32)
        self._btn_settings = Button(cx - 130, 450, 260, 58, "SETTINGS", self._f32)
        self._btn_quit     = Button(cx - 130, 530, 260, 58, "QUIT",     self._f32,
                                    color=(70, 40, 40), hover_color=(110, 55, 55))

        self._particles   = ParticleSystem()
        self._ptimer      = 0

        # Pre-render title with shadow
        self._title_sh = self._f96.render("BRAWLSMASH", True, (20, 20, 50))
        self._title    = self._f96.render("BRAWLSMASH", True, WHITE)
        self._sub      = self._f28.render("2D Platform Fighter", True, (130, 130, 185))

    def handle_events(self, events: list) -> str:
        for e in events:
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_RETURN:
                    return "game"
                if e.key == pygame.K_ESCAPE:
                    return "quit"
            if self._btn_play.handle_event(e):
                return "game"
            if self._btn_settings.handle_event(e):
                return "settings"
            if self._btn_quit.handle_event(e):
                return "quit"
        return ""

    def update(self):
        # Ambient floating particles
        self._ptimer += 1
        if self._ptimer >= 6:
            self._ptimer = 0
            x    = random.randint(50, SCREEN_WIDTH - 50)
            col  = random.choice([COLOR_P1, COLOR_P2, (120, 120, 180)])
            vx   = random.uniform(-0.4, 0.4)
            vy   = random.uniform(-1.2, -0.4)
            size = random.randint(2, 5)
            life = random.randint(90, 160)
            from game.particle import Particle
            self._particles._particles.append(
                Particle(x, SCREEN_HEIGHT - 20, vx, vy, col, size, life)
            )
        self._particles.update()

    def draw(self, surface: pygame.Surface):
        surface.blit(self._bg, (0, 0))
        self._particles.draw(surface)

        # Title
        tx = _center_x(self._title)
        surface.blit(self._title_sh, (tx + 4, 154))
        surface.blit(self._title,    (tx,     150))

        # Subtitle
        surface.blit(self._sub, (_center_x(self._sub), 268))

        self._btn_play.draw(surface)
        self._btn_settings.draw(surface)
        self._btn_quit.draw(surface)

        hint = self._f15.render(
            f"ENTER to play  ·  ESC to quit  ·  v{VERSION}", True, (70, 70, 105))
        surface.blit(hint, (_center_x(hint), SCREEN_HEIGHT - 28))


# ── Settings Screen ───────────────────────────────────────────────────────────

class SettingsScene:
    """
    Volume slider + controls reference card.
    Calls on_volume_change(value) when the slider moves so the SoundManager
    can react immediately without coupling to AppSettings.
    """

    _CONTROLS = [
        ("P1", [
            ("Move",      "A / D"),
            ("Jump",      "W  (short-hop: release < 5f)"),
            ("Light",     "G  — jab combo, tilt, aerial"),
            ("Heavy",     "H  — smash, meteor spike"),
            ("Air Dodge", "F  (in air, 8-directional)"),
            ("Shield",    "F  (hold, on ground)"),
            ("FastFall",  "S  (in air)"),
            ("PlatDrop",  "S  (on ground)"),
            ("DI",        "hold dir during knockback"),
        ]),
        ("P2", [
            ("Move",      "← / →"),
            ("Jump",      "↑  (short-hop: release < 5f)"),
            ("Light",     "K"),
            ("Heavy",     "L"),
            ("Air Dodge", "J  (in air, 8-directional)"),
            ("Shield",    "J  (hold, on ground)"),
            ("FastFall",  "↓  (in air)"),
            ("PlatDrop",  "↓  (on ground)"),
            ("DI",        "hold dir during knockback"),
        ]),
    ]

    def __init__(self, bg: pygame.Surface, sfx_volume: float,
                 on_volume_change=None):
        self._bg              = bg
        self._on_vol          = on_volume_change
        self._f32 = pygame.font.SysFont("arial", 32, bold=True)
        self._f22 = pygame.font.SysFont("arial", 22, bold=True)
        self._f18 = pygame.font.SysFont("arial", 18)
        self._f15 = pygame.font.SysFont("arial", 15)

        self._slider = Slider(
            x=SCREEN_WIDTH // 2 - 200, y=140,
            w=400, label="SFX Volume",
            font=self._f18, value=sfx_volume,
        )
        self._btn_back = Button(
            SCREEN_WIDTH // 2 - 110, SCREEN_HEIGHT - 85,
            220, 52, "← BACK", self._f22,
        )

    def handle_events(self, events: list) -> str:
        for e in events:
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                return "title"
            if self._slider.handle_event(e) and self._on_vol:
                self._on_vol(self._slider.value)
            if self._btn_back.handle_event(e):
                return "title"
        return ""

    def update(self):
        pass

    def draw(self, surface: pygame.Surface):
        surface.blit(self._bg, (0, 0))

        # Panel backdrop
        panel = pygame.Surface((SCREEN_WIDTH - 160, SCREEN_HEIGHT - 120), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 130))
        surface.blit(panel, (80, 60))

        # Heading
        head = self._f32.render("SETTINGS", True, WHITE)
        surface.blit(head, (_center_x(head), 74))

        # Slider
        self._slider.draw(surface)

        # Controls reference
        cx = SCREEN_WIDTH // 2
        col_x = [cx - 360, cx + 40]
        y0    = 210

        for i, (player_name, binds) in enumerate(self._CONTROLS):
            hdr = self._f22.render(player_name, True,
                                   COLOR_P1 if i == 0 else COLOR_P2)
            surface.blit(hdr, (col_x[i], y0))
            for j, (action, key) in enumerate(binds):
                y = y0 + 32 + j * 32
                a_surf = self._f18.render(f"{action}:", True, (170, 170, 200))
                k_surf = self._f18.render(key, True, (220, 220, 240))
                surface.blit(a_surf, (col_x[i], y))
                surface.blit(k_surf, (col_x[i] + 145, y))

        global_hint = self._f15.render(
            "F1 debug  ·  P pause  ·  ESC menu", True, (90, 90, 125))
        surface.blit(global_hint, (_center_x(global_hint), SCREEN_HEIGHT - 116))

        self._btn_back.draw(surface)
