"""Procedural SFX — no external audio files needed.

The mixer is optional: if the platform has no audio device (CI, servers,
broken drivers) ``SoundManager`` degrades to silence instead of crashing.
"""
import array
import math
import random

import pygame


def _synth(freq_start, freq_end, duration, volume, wave="sine", noise_mix=0.0):
    sr  = 44100
    n   = int(sr * duration)
    buf = array.array("h")
    ph  = 0.0
    for i in range(n):
        p    = i / n
        freq = freq_start + (freq_end - freq_start) * p
        dec  = (1.0 - p) ** 1.5
        ph  += 2.0 * math.pi * freq / sr

        if   wave == "sine":   val = math.sin(ph)
        elif wave == "square": val = 1.0 if math.sin(ph) >= 0 else -1.0
        elif wave == "tri":    val = 2.0 * abs((ph / (2 * math.pi)) % 1.0 - 0.5) - 1.0
        else:                  val = 0.0

        if noise_mix > 0:
            val = val * (1 - noise_mix) + random.uniform(-1, 1) * noise_mix

        s = max(-32767, min(32767, int(val * dec * volume * 32767)))
        buf.append(s); buf.append(s)   # stereo
    return pygame.mixer.Sound(buffer=buf)


class SoundManager:
    def __init__(self):
        self._vol     = 0.7
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        try:
            self._sounds = {
                "jump":      _synth(330, 520, 0.08, 0.30, "sine"),
                "dbl_jump":  _synth(420, 600, 0.07, 0.22, "sine"),
                "land":      _synth(160, 60,  0.07, 0.40, "tri",    noise_mix=0.2),
                "hit_l":     _synth(220, 80,  0.12, 0.45, "square", noise_mix=0.3),
                "hit_h":     _synth(160, 55,  0.18, 0.65, "square", noise_mix=0.4),
                "shield":    _synth(900, 700, 0.07, 0.25, "sine"),
                "shield_br": _synth(300, 80,  0.50, 0.70, "square", noise_mix=0.5),
                "ko":        _synth(350, 80,  0.45, 0.55, "sine"),
                "whoosh_l":  _synth(600, 200, 0.10, 0.20, "tri",    noise_mix=0.4),
                "whoosh_h":  _synth(280, 80,  0.18, 0.35, "tri",    noise_mix=0.5),
                "beep":      _synth(880, 880, 0.08, 0.25, "sine"),
                "beep_go":   _synth(1320, 1320, 0.14, 0.30, "sine"),
            }
        except (pygame.error, OSError, ValueError):
            # No audio device / mixer unavailable: run silently.
            self._sounds = {}

        self.set_volume(self._vol)

    @property
    def available(self) -> bool:
        return bool(self._sounds)

    def set_volume(self, vol: float):
        self._vol = max(0.0, min(1.0, vol))
        for sound in self._sounds.values():
            sound.set_volume(self._vol)

    def _play(self, name: str):
        sound = self._sounds.get(name)
        if sound is not None:
            sound.play()

    def jump(self, is_double: bool = False):
        self._play("dbl_jump" if is_double else "jump")

    def land(self):
        self._play("land")

    def hit(self, damage: float):
        self._play("hit_h" if damage >= 10 else "hit_l")

    def shield_hit(self):
        self._play("shield")

    def shield_break(self):
        self._play("shield_br")

    def ko(self):
        self._play("ko")

    def whoosh(self, is_heavy: bool = False):
        self._play("whoosh_h" if is_heavy else "whoosh_l")

    def beep(self, final: bool = False):
        self._play("beep_go" if final else "beep")
