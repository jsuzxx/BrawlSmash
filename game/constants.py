# ── Screen ────────────────────────────────────────────────────────────────────
SCREEN_WIDTH  = 1280
SCREEN_HEIGHT = 720
FPS           = 60
TITLE         = "BrawlSmash"

# ── Colors ────────────────────────────────────────────────────────────────────
WHITE          = (255, 255, 255)
BLACK          = (0,   0,   0)
YELLOW         = (255, 220,  0)
COLOR_P1       = (220,  55,  55)   # warm red
COLOR_P2       = ( 55, 100, 215)   # cool blue
PLATFORM_COLOR = ( 72,  72, 110)
BG_TOP         = ( 10,  10,  28)
BG_BOTTOM      = ( 20,  18,  50)
DARK_PANEL     = ( 20,  20,  36)

# ── Blast Zones ───────────────────────────────────────────────────────────────
BLAST_LEFT   = -320
BLAST_RIGHT  = SCREEN_WIDTH  + 320
BLAST_TOP    = -380
BLAST_BOTTOM = SCREEN_HEIGHT + 220

# ── Physics ───────────────────────────────────────────────────────────────────
GRAVITY           =  0.65
MAX_FALL_SPEED    = 15.0
WALK_SPEED        =  5.5   # max px/frame under player control
WALK_ACCEL        =  1.2   # px/frame² acceleration
GROUND_FRICTION   =  0.78
AIR_FRICTION      =  0.88
HITSTUN_FRICTION  =  0.97  # slow horizontal decay during knockback
JUMP_FORCE        = -16.0
DOUBLE_JUMP_FORCE = -14.0

# ── Player ────────────────────────────────────────────────────────────────────
PLAYER_WIDTH  = 50
PLAYER_HEIGHT = 68

# Invincibility frames granted on respawn (2 s at 60 FPS)
RESPAWN_INVINCIBILITY_FRAMES = 120
