"""
Persistent game settings: volume and default controls.

Settings are stored in ``settings.json`` next to the working directory. The
file is optional: if it is missing or corrupt, the built-in defaults are used.
Saving is best-effort so a read-only installation directory cannot crash the
game on exit.
"""
import json
import os
from dataclasses import dataclass, field

import pygame


# Default control maps (populated after pygame.init() resolves constants)
def _default_p1():
    return {
        'left':   pygame.K_a,
        'right':  pygame.K_d,
        'up':     pygame.K_w,
        'down':   pygame.K_s,
        'jump':   pygame.K_w,
        'light':  pygame.K_g,
        'heavy':  pygame.K_h,
        'shield': pygame.K_f,
    }


def _default_p2():
    return {
        'left':   pygame.K_LEFT,
        'right':  pygame.K_RIGHT,
        'up':     pygame.K_UP,
        'down':   pygame.K_DOWN,
        'jump':   pygame.K_UP,
        'light':  pygame.K_k,
        'heavy':  pygame.K_l,
        'shield': pygame.K_j,
    }


@dataclass
class AppSettings:
    sfx_volume:  float = 0.70
    p1_controls: dict = field(default_factory=_default_p1)
    p2_controls: dict = field(default_factory=_default_p2)

    _PATH = "settings.json"

    def save(self) -> bool:
        """Persist settings atomically. Returns False instead of raising."""
        self.sfx_volume = max(0.0, min(1.0, self.sfx_volume))
        tmp_path = f"{self._PATH}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump({"sfx_volume": self.sfx_volume}, f, indent=2)
            os.replace(tmp_path, self._PATH)
            return True
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return False

    def load(self) -> None:
        """Load settings, silently keeping defaults when the file is invalid."""
        try:
            with open(self._PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return

        if not isinstance(data, dict):
            return

        try:
            volume = float(data.get("sfx_volume", self.sfx_volume))
        except (TypeError, ValueError):
            return

        self.sfx_volume = max(0.0, min(1.0, volume))


# Module-level singleton: import and use everywhere.
settings = AppSettings()
