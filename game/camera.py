import random


class Camera:
    """Stores a screen-shake offset applied to the world surface each frame."""

    def __init__(self):
        self._mag    = 0.0
        self._frames = 0
        self.offset  = (0, 0)

    def shake(self, magnitude: float, frames: int):
        self._mag    = max(self._mag, magnitude)
        self._frames = max(self._frames, frames)

    def update(self):
        if self._frames > 0:
            m = max(1, int(self._mag))
            self.offset  = (random.randint(-m, m), random.randint(-m, m))
            self._mag   *= 0.88
            self._frames -= 1
            if self._mag < 0.5:
                self._frames = 0
        else:
            self.offset = (0, 0)
            self._mag   = 0.0
