"""Shared constants: screen, colours, physics, combat and match tuning.

Keeping these values in one module makes balancing and future mod support
predictable. Runtime-adjustable values (volume, controls) live in
``game.app_settings`` instead.
"""
from game import __version__

# ── Version ───────────────────────────────────────────────────────────────────
VERSION = __version__

# ── Screen ────────────────────────────────────────────────────────────────────
SCREEN_WIDTH  = 1280
SCREEN_HEIGHT = 720
FPS           = 60
TITLE         = "BrawlSmash"

# ── Colors ────────────────────────────────────────────────────────────────────
WHITE          = (255, 255, 255)
BLACK          = (0,   0,   0)
YELLOW         = (255, 220,  0)
ORANGE         = (255, 140,  0)
COLOR_P1       = (220,  55,  55)
COLOR_P2       = ( 55, 100, 215)
PLATFORM_COLOR = ( 72,  72, 110)
BG_TOP         = ( 10,  10,  28)
BG_BOTTOM      = ( 20,  18,  50)
DARK_PANEL     = ( 20,  20,  36)

# ── Blast Zones ───────────────────────────────────────────────────────────────
BLAST_LEFT   = -320
BLAST_RIGHT  = SCREEN_WIDTH  + 320
BLAST_TOP    = -380
BLAST_BOTTOM = SCREEN_HEIGHT + 220

# ── Base Physics ──────────────────────────────────────────────────────────────
GRAVITY           =  0.65
MAX_FALL_SPEED    = 15.0
FAST_FALL_SPEED   = 13.0
WALK_SPEED        =  5.5
WALK_ACCEL        =  1.2
RUN_SPEED         =  8.5
RUN_ACCEL         =  1.8
WALK_TO_RUN_FRAMES =  10    # consecutive direction frames to trigger run
GROUND_FRICTION   =  0.78
AIR_FRICTION      =  0.88
HITSTUN_FRICTION  =  0.97
JUMP_FORCE        = -16.0
DOUBLE_JUMP_FORCE = -14.0

# ── Player ────────────────────────────────────────────────────────────────────
PLAYER_WIDTH  = 50
PLAYER_HEIGHT = 68
RESPAWN_INVINCIBILITY_FRAMES = 120
PLATFORM_PASS_FRAMES         =  15   # frames to ignore platforms on drop

# ── Shield ────────────────────────────────────────────────────────────────────
SHIELD_MAX_HP      = 100.0
SHIELD_DEPLETE     =   0.9   # HP lost per frame while held
SHIELD_REGEN       =   0.35  # HP recovered per frame while idle
SHIELD_BREAK_STUN  = 200     # hitstun frames on shield break

# ── Match ─────────────────────────────────────────────────────────────────────
DEFAULT_STOCKS      = 3
RESPAWN_DELAY_FRAMES = 90    # frames between KO and respawn
