"""Record a scripted gameplay clip and turn it into a video/GIF.

The game is driven headlessly through SDL's dummy drivers: two small bots
fight each other with the real physics, hitboxes, camera and particles, so the
clip is actual gameplay rather than an animation mock-up.

Requirements
------------
``pygame-ce`` (already in ``requirements.txt``) plus ``imageio-ffmpeg`` for
encoding:

    pip install imageio-ffmpeg

Usage
-----
From the repository root:

    python tools/record_gameplay.py
    python tools/record_gameplay.py --seconds 18 --gif-width 720

By default the script writes:

    docs/img/gameplay.gif     # README animation
    docs/video/gameplay.mp4   # higher quality version

Use ``--stats-only`` to simulate without writing any file (useful to tune the
bots) and ``--frames-dir`` to dump PNG frames for debugging.
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Keep the generated settings.json out of the repository.
os.chdir(tempfile.mkdtemp(prefix="brawlsmash-record-"))

import pygame  # noqa: E402

from game.constants import SCREEN_WIDTH, SCREEN_HEIGHT  # noqa: E402
from game.match import MatchStatus  # noqa: E402
from game.player import PlayerState  # noqa: E402
from game.sound import SoundManager  # noqa: E402
from main import App, _GameScene  # noqa: E402


# ── Fake keyboard ─────────────────────────────────────────────────────────────

class FakeKeys:
    """Drop-in replacement for ``pygame.key.get_pressed()``."""

    def __init__(self):
        self._down: set[int] = set()

    def set(self, keys) -> None:
        self._down = set(keys)

    def __getitem__(self, key: int) -> bool:
        return key in self._down


# ── Bot ───────────────────────────────────────────────────────────────────────

class Bot:
    """Small heuristic bot that produces readable, fast-paced fights.

    It only "presses" the same keys a player would (movement, jump, light,
    heavy, shield), so every hit in the clip comes from the real game logic.
    """

    def __init__(self, me, foe, controls: dict, rng: random.Random, side: int,
                 *, aggression: float = 0.5, heavy_bias: float = 0.25,
                 shield_bias: float = 0.2, reaction: int = 4,
                 recover: int = 0):
        self.me = me
        self.foe = foe
        self.c = controls
        self.rng = rng
        self.side = side
        self.aggression = aggression
        self.heavy_bias = heavy_bias
        self.shield_bias = shield_bias
        self.reaction = reaction
        self.recover = recover
        self.inrange = 0
        self.attack_cd = 0
        self.jump_cd = 0
        self.shield_cd = 0
        self.shield_frames = 0
        self.jump_frames = 0
        self.air_attack = False
        self.air_attack_used = True
        self.retreat = 0

    # -- helpers -------------------------------------------------------------

    def _toward(self, out: set, x_from: float, x_to: float) -> None:
        if x_to > x_from + 1:
            out.add(self.c["right"])
        elif x_to < x_from - 1:
            out.add(self.c["left"])

    def _tap_jump(self, frames: int = 2) -> None:
        self.jump_frames = frames

    # -- per frame -----------------------------------------------------------

    def keys(self) -> set[int]:
        p, o, c = self.me, self.foe, self.c
        out: set[int] = set()

        self.attack_cd = max(0, self.attack_cd - 1)
        self.jump_cd = max(0, self.jump_cd - 1)
        self.shield_cd = max(0, self.shield_cd - 1)
        self.shield_frames = max(0, self.shield_frames - 1)

        if self.jump_frames > 0:
            out.add(c["jump"])
            self.jump_frames -= 1

        if p.state == PlayerState.DEAD:
            return out

        dx = o.rect.centerx - p.rect.centerx
        adx = abs(dx)
        offstage = (not p.on_ground
                    and (p.rect.centerx < 292 or p.rect.centerx > 988
                         or p.rect.centery > 520))

        # ── Hitstun: DI back toward the stage and slightly upwards ──────────
        if p.state == PlayerState.HITSTUN:
            self._toward(out, p.rect.centerx, SCREEN_WIDTH // 2)
            if p.vy > -1:
                out.add(c["up"])
            return out

        # ── Recovery: drift in, jump, then air-dodge if still falling ───────
        if offstage:
            self._toward(out, p.rect.centerx, SCREEN_WIDTH // 2)
            # ``recover`` lets one bot be slightly worse at recovering, which
            # avoids symmetrical double KOs in the recorded match.
            if p.jumps_remaining > 0 and p.vy > -0.5 + self.recover * 0.1:
                self._tap_jump(3)
            elif p.jumps_remaining == 0 and p.vy > 5 and p._dodge_cooldown == 0:
                out.add(c["shield"])
            return out

        # ── Shield pressure ───────────────────────────────────────────────────
        if self.shield_frames > 0:
            out.add(c["shield"])
            return out
        if (o.state == PlayerState.ATTACKING and adx < 95
                and p.on_ground and self.shield_cd == 0
                and self.rng.random() < self.shield_bias):
            self.shield_frames = self.rng.randint(6, 12)
            self.shield_cd = 140
            out.add(c["shield"])
            return out

        # ── Attack recovery: chain the jab string, skip aerial follow-ups ──
        # (dash_l → uair and ftilt → utilt are real combos, but the upward
        # hitbox whiffs against a grounded opponent, so the demo bot does not
        # use them here.)
        if p.state in (PlayerState.ATTACKING, PlayerState.AIR_ATTACK):
            atk = p._atk_def
            if (atk is not None and p._combo_next in ("jab2", "jab3")
                    and p._atk_frame > atk.startup + atk.active
                    and adx < 75 and self.rng.random() < 0.9):
                self._toward(out, p.rect.centerx, o.rect.centerx)
                out.add(c["light"])
            return out

        # ── Air game ─────────────────────────────────────────────────────────
        if not p.on_ground:
            self._toward(out, p.rect.centerx, o.rect.centerx)
            if (self.air_attack and not self.air_attack_used
                    and adx < 105 and p.vy > -3):
                if adx > 45:
                    out.add(c["right"] if dx > 0 else c["left"])
                out.add(c["light"])
                self.air_attack_used = True
            # Fast-fall onto the opponent for a dair when directly above.
            if p.rect.centery < o.rect.centery - 70 and p.vy > 0:
                out.add(c["down"])
            return out

        # ── Ground neutral ───────────────────────────────────────────────────
        # Stay near the middle of the stage: walk back in instead of poking
        # from the ledge (which would end stocks far too quickly).
        if p.rect.centerx < 350:
            out.add(c["right"])
            return out
        if p.rect.centerx > 930:
            out.add(c["left"])
            return out

        same_level = abs(o.rect.centery - p.rect.centery) < 55

        # Stay on the main floor: drop through the upper platforms instead of
        # letting the bots bounce around on different levels forever.
        if p.on_ground and p.rect.bottom < 470:
            out.add(c["down"])
            self._toward(out, p.rect.centerx, SCREEN_WIDTH // 2)
            return out

        # Keep some spacing: two players standing inside each other end up
        # facing opposite ways and whiff every attack.
        if same_level and adx < 40:
            self.retreat = max(self.retreat, self.rng.randint(5, 10))
        if self.retreat > 0:
            self.retreat -= 1
            if adx < 26:
                self._toward(out, p.rect.centerx, p.rect.centerx + self.side * 80)
            else:
                self._toward(out, p.rect.centerx, p.rect.centerx - dx)
            return out

        # Face the opponent before swinging.
        want_facing = 1 if dx > 0 else -1
        if abs(dx) > 12 and p.facing != want_facing:
            self._toward(out, p.rect.centerx, o.rect.centerx)
            return out

        # Opponent on another platform: reposition under/next to them first.
        if not same_level:
            self._toward(out, p.rect.centerx, o.rect.centerx)
            return out

        # Jump-in to break the monotony of ground pokes.
        if (100 < adx < 210 and self.jump_cd == 0
                and self.rng.random() < 0.006 * self.aggression):
            self._tap_jump(2)
            self.air_attack = True
            self.air_attack_used = False
            self.jump_cd = 120
            self._toward(out, p.rect.centerx, o.rect.centerx)
            return out

        if adx > 96:
            self.inrange = 0
            self._toward(out, p.rect.centerx, o.rect.centerx)
            return out

        # Don't swing at a jumping opponent: the poke would whiff. Wait for
        # them to come down or jump after them.
        if not o.on_ground and o.rect.bottom < p.rect.bottom - 50:
            self.inrange = 0
            self._toward(out, p.rect.centerx, p.rect.centerx - dx * 0.25)
            return out

        # In range: face the opponent and swing, after a short reaction delay.
        self.inrange += 1
        if adx > 78:
            self._toward(out, p.rect.centerx, o.rect.centerx)
        if self.attack_cd == 0 and self.inrange >= self.reaction:
            finisher = o.damage_percent > 75 and adx < 104
            if finisher or (self.rng.random() < self.heavy_bias and adx < 104):
                self._toward(out, p.rect.centerx, o.rect.centerx)
                out.add(c["heavy"])
                self.attack_cd = self.rng.randint(16, 24)
            else:
                out.add(c["light"])
                self.attack_cd = self.rng.randint(
                    max(2, 6 - int(self.aggression * 4)),
                    max(5, 11 - int(self.aggression * 4)),
                )
        return out


# ── Simulation ────────────────────────────────────────────────────────────────

def build_scene(stocks: int) -> tuple[_GameScene, pygame.Surface]:
    pygame.mixer.pre_init(44100, -16, 2, 512)
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("BrawlSmash — recording")
    scene = _GameScene(App._build_bg(), SoundManager())

    scene.match.stocks = {p: stocks for p in scene.players}
    scene.match.max_stocks = stocks
    scene.match.status = MatchStatus.PLAYING
    scene.match._countdown_frame = 0
    scene.match._beeped_phase = 3
    scene.match._fight_banner = 45
    return scene, screen


def simulate(seconds: float, seed: int, stocks: int, fps: int,
             capture=None, frames_dir: Path | None = None,
             log: bool = True):
    """Run the fight. ``capture(frame_bytes, index)`` is called per frame."""
    # Particles and camera shake use the global RNG: seed it so a given
    # ``--seed`` always produces the same clip.
    random.seed(seed)
    scene, screen = build_scene(stocks)
    keys = FakeKeys()
    pygame.key.get_pressed = lambda: keys  # type: ignore[assignment]

    bots = [
        Bot(scene.p1, scene.p2, scene.p1.controls,
            random.Random(seed * 2 + 1), -1,
            aggression=0.90, heavy_bias=0.30, shield_bias=0.12,
            reaction=2, recover=0),
        Bot(scene.p2, scene.p1, scene.p2.controls,
            random.Random(seed * 2 + 2), 1,
            aggression=0.60, heavy_bias=0.20, shield_bias=0.20,
            reaction=4, recover=1),
    ]

    total_frames = int(seconds * fps)
    hits = 0
    kos = 0
    last_ko_frame = -1
    stop_after = None

    for frame in range(total_frames):
        # Let the FIGHT! banner breathe before the bots start moving.
        if scene.match.fight_banner > 20:
            keys.set(set())
        else:
            pressed: set[int] = set()
            for bot in bots:
                pressed |= bot.keys()
            keys.set(pressed)

        before = sum(p.damage_percent for p in scene.players)
        scene.tick([], screen, float(fps))
        after = sum(p.damage_percent for p in scene.players)
        if after > before:
            hits += 1

        if scene.match.status == MatchStatus.GAME_OVER and last_ko_frame < 0:
            last_ko_frame = frame
            stop_after = frame + int(1.6 * fps)

        if capture is not None:
            capture(screen, frame)
        if frames_dir is not None and frame % 6 == 0:
            pygame.image.save(screen, str(frames_dir / f"frame_{frame:04d}.png"))

        if log and frame and frame % fps == 0:
            p1, p2 = scene.players
            print(f"  t={frame // fps:2d}s  "
                  f"P1 {p1.damage_percent:5.1f}% x={p1.rect.centerx:4d} {p1.state.name:9s}  "
                  f"P2 {p2.damage_percent:5.1f}% x={p2.rect.centerx:4d} {p2.state.name:9s}  "
                  f"hits={hits}")

        if stop_after is not None and frame >= stop_after:
            break

    if log:
        p1, p2 = scene.players
        print(f"  frames={frame + 1}  hits={hits}  KO={last_ko_frame >= 0}  "
              f"final P1={p1.damage_percent:.0f}% P2={p2.damage_percent:.0f}%")

    return frame + 1, hits, last_ko_frame


# ── Encoding ──────────────────────────────────────────────────────────────────

def find_ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def record_video(out_mp4: Path, seconds: float, seed: int, stocks: int,
                 fps: int, width: int) -> tuple[Path, int]:
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        raise SystemExit(
            "ffmpeg no está disponible. Instala imageio-ffmpeg:\n"
            "  pip install imageio-ffmpeg"
        )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    height = round(width * SCREEN_HEIGHT / SCREEN_WIDTH / 2) * 2
    small = pygame.Surface((width, height))

    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    written = 0
    to_bytes = getattr(pygame.image, "tobytes", pygame.image.tostring)

    def capture(screen: pygame.Surface, _frame: int) -> None:
        nonlocal written
        pygame.transform.smoothscale(screen, (width, height), small)
        proc.stdin.write(to_bytes(small, "RGB"))
        written += 1

    frames, hits, ko = simulate(seconds, seed, stocks, fps, capture=capture)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(f"ffmpeg falló al codificar el vídeo (código {proc.returncode})")
    print(f"  vídeo: {out_mp4}  ({frames} frames, {written} escritos, KO={ko >= 0})")
    return out_mp4, frames


def encode_gif(mp4: Path, out_gif: Path, width: int, fps: int) -> None:
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        raise SystemExit("ffmpeg no está disponible para generar el GIF.")
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"fps={fps},scale={width}:-1:flags=lanczos,"
        "split[s0][s1];"
        "[s0]palettegen=max_colors=256:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
    )
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", str(mp4), "-vf", vf, "-loop", "0", str(out_gif),
    ]
    subprocess.run(cmd, check=True)
    size_mb = out_gif.stat().st_size / (1024 * 1024)
    print(f"  gif:   {out_gif}  ({size_mb:.2f} MB)")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seconds", type=float, default=16.0,
                        help="maximum clip length (default: 16)")
    parser.add_argument("--seed", type=int, default=39,
                        help="bot RNG seed (default: 39)")
    parser.add_argument("--stocks", type=int, default=1,
                        help="stocks per player (default: 1)")
    parser.add_argument("--fps", type=int, default=30,
                        help="video frame rate (default: 30)")
    parser.add_argument("--width", type=int, default=960,
                        help="video width in pixels (default: 960)")
    parser.add_argument("--gif-width", type=int, default=640,
                        help="GIF width in pixels (default: 640)")
    parser.add_argument("--gif-fps", type=int, default=20,
                        help="GIF frame rate (default: 20)")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "video" / "gameplay.mp4")
    parser.add_argument("--gif", type=Path, default=ROOT / "docs" / "img" / "gameplay.gif")
    parser.add_argument("--stats-only", action="store_true",
                        help="simulate and print stats, write nothing")
    parser.add_argument("--frames-dir", type=Path, default=None,
                        help="also dump a PNG every 6 frames to this directory")
    args = parser.parse_args()

    if args.frames_dir:
        args.frames_dir.mkdir(parents=True, exist_ok=True)

    if args.stats_only:
        simulate(args.seconds, args.seed, args.stocks, args.fps,
                 frames_dir=args.frames_dir)
        return

    mp4, _frames = record_video(args.out, args.seconds, args.seed, args.stocks,
                                args.fps, args.width)
    encode_gif(mp4, args.gif, args.gif_width, args.gif_fps)
    pygame.quit()


if __name__ == "__main__":
    main()
