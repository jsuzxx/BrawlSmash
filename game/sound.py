"""Procedural SFX — no external audio files needed."""
import array
import math
import random
import pygame


def _synth(freq_start, freq_end, duration, volume, wave="sine", noise_mix=0.0):
    sample_rate = 44100
    n           = int(sample_rate * duration)
    buf         = array.array("h")
    phase       = 0.0
    for i in range(n):
        progress = i / n
        freq     = freq_start + (freq_end - freq_start) * progress
        decay    = (1.0 - progress) ** 1.5
        phase   += 2.0 * math.pi * freq / sample_rate

        if wave == "sine":
            val = math.sin(phase)
        elif wave == "square":
            val = 1.0 if math.sin(phase) >= 0 else -1.0
        elif wave == "tri":
            val = 2.0 * abs((phase / (2 * math.pi)) % 1.0 - 0.5) - 1.0
        else:
            val = 0.0

        if noise_mix > 0:
            val = val * (1 - noise_mix) + random.uniform(-1, 1) * noise_mix

        s = max(-32767, min(32767, int(val * decay * volume * 32767)))
        buf.append(s)   # left
        buf.append(s)   # right
    return pygame.mixer.Sound(buffer=buf)


class SoundManager:
    def __init__(self):
        self._volume   = 0.7
        self._jump     = _synth(330, 520, 0.08, 0.30, "sine")
        self._dbl_jump = _synth(420, 600, 0.07, 0.22, "sine")
        self._land     = _synth(160, 60,  0.07, 0.40, "tri",    noise_mix=0.2)
        self._hit_l    = _synth(220, 80,  0.12, 0.45, "square", noise_mix=0.3)
        self._hit_h    = _synth(160, 55,  0.18, 0.65, "square", noise_mix=0.4)
        self._shield   = _synth(900, 700, 0.07, 0.25, "sine")
        self._shld_brk = _synth(300, 80,  0.50, 0.70, "square", noise_mix=0.5)
        self._ko       = _synth(350, 80,  0.45, 0.55, "sine")
        self._all = [self._jump, self._dbl_jump, self._land,
                     self._hit_l, self._hit_h, self._shield,
                     self._shld_brk, self._ko]
        self.set_volume(self._volume)

    def set_volume(self, vol: float):
        self._volume = max(0.0, min(1.0, vol))
        for s in self._all:
            s.set_volume(self._volume)

    def jump(self, is_double: bool = False):
        (self._dbl_jump if is_double else self._jump).play()

    def land(self):
        self._land.play()

    def hit(self, damage: float):
        (self._hit_h if damage >= 10 else self._hit_l).play()

    def shield_hit(self):
        self._shield.play()

    def shield_break(self):
        self._shld_brk.play()

    def ko(self):
        self._ko.play()
