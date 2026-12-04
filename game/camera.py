"""
Camera with smooth zoom (based on player spread) and screen shake.

The world buffer is always rendered at SCREEN_WIDTH × SCREEN_HEIGHT.
When zoom < 1.0 the buffer is scaled down and letterboxed with the background
colour so the action fits in frame as players move apart.
"""
import random
import pygame
from game.constants import SCREEN_WIDTH, SCREEN_HEIGHT, BG_BOTTOM


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class Camera:
    # Zoom range: at these player spreads zoom reaches its limits
    _ZOOM_START_SPREAD = 260   # px between players before zoom starts
    _ZOOM_MIN          = 0.62  # maximum zoom-out
    _ZOOM_SPEED        = 0.045 # lerp factor per frame
    _SHAKE_DECAY       = 0.88

    def __init__(self):
        self.zoom          = 1.0
        self._target_zoom  = 1.0
        self._shake_mag    = 0.0
        self._shake_frames = 0
        self.offset        = (0, 0)

    # ── Public ────────────────────────────────────────────────────────────────

    def shake(self, magnitude: float, frames: int):
        self._shake_mag    = max(self._shake_mag,    magnitude)
        self._shake_frames = max(self._shake_frames, frames)

    def reset(self):
        """Return to the neutral camera state (used between matches)."""
        self.zoom          = 1.0
        self._target_zoom  = 1.0
        self._shake_mag    = 0.0
        self._shake_frames = 0
        self.offset        = (0, 0)

    def update(self, players=None):
        # Zoom target from the bounding box of every living player.
        if players:
            alive = [p for p in players if p.state.name != "DEAD"]
            if len(alive) >= 2:
                xs = [p.rect.centerx for p in alive]
                ys = [p.rect.centery for p in alive]
                spread = max(max(xs) - min(xs), max(ys) - min(ys))
                zoom_range = 1.0 - self._ZOOM_MIN
                t = max(0.0, min(1.0, (spread - self._ZOOM_START_SPREAD) / 800))
                self._target_zoom = 1.0 - zoom_range * t
            else:
                # During a respawn, focus the camera instead of keeping the
                # previous wide framing.
                self._target_zoom = 1.0

        self.zoom = _lerp(self.zoom, self._target_zoom, self._ZOOM_SPEED)

        # Shake
        if self._shake_frames > 0:
            m            = max(1, int(self._shake_mag))
            self.offset  = (random.randint(-m, m), random.randint(-m, m))
            self._shake_mag   *= self._SHAKE_DECAY
            self._shake_frames -= 1
            if self._shake_mag < 0.4:
                self._shake_frames = 0
        else:
            self.offset      = (0, 0)
            self._shake_mag  = 0.0

    def apply(self, world: pygame.Surface, screen: pygame.Surface):
        """Blit world onto screen, applying zoom and shake."""
        if self.zoom >= 0.995:
            screen.blit(world, self.offset)
            return

        sw = int(SCREEN_WIDTH  * self.zoom)
        sh = int(SCREEN_HEIGHT * self.zoom)
        scaled = pygame.transform.smoothscale(world, (sw, sh))
        bx = (SCREEN_WIDTH  - sw) // 2 + self.offset[0]
        by = (SCREEN_HEIGHT - sh) // 2 + self.offset[1]
        screen.fill(BG_BOTTOM)
        screen.blit(scaled, (bx, by))
