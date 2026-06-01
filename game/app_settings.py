"""
Persistent game settings: volume, controls, etc.
Saves to settings.json in the working directory.
"""
import json
import pygame
from dataclasses import dataclass, field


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
        'light':  pygame.K_l,
        'heavy':  pygame.K_SEMICOLON,
        'shield': pygame.K_k,
    }


@dataclass
class AppSettings:
    sfx_volume:  float = 0.70
    p1_controls: dict  = field(default_factory=_default_p1)
    p2_controls: dict  = field(default_factory=_default_p2)

    _PATH = "settings.json"

    def save(self):
        with open(self._PATH, "w") as f:
            json.dump({"sfx_volume": self.sfx_volume}, f, indent=2)

    def load(self):
        try:
            with open(self._PATH) as f:
                data = json.load(f)
            self.sfx_volume = float(data.get("sfx_volume", self.sfx_volume))
        except (FileNotFoundError, json.JSONDecodeError, ValueError):
            pass


# Module-level singleton — import and use everywhere
settings = AppSettings()
