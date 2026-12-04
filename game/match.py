"""Match state machine: countdown, stocks, respawns, pause and win condition.

Players signal death by setting ``player.pending_death = True``. The match
consumes that flag, updates stocks, queues a respawn or ends the game.
"""
from enum import Enum, auto

from game.constants import DEFAULT_STOCKS, RESPAWN_DELAY_FRAMES


# Countdown: 3 … 2 … 1 — each phase is 70 frames (~1.17 s). Once the numbers
# finish the match starts immediately and a short "FIGHT!" banner is shown
# while players already have control.
COUNTDOWN_PHASE_FRAMES = 70
COUNTDOWN_PHASES       = 3
COUNTDOWN_TOTAL        = COUNTDOWN_PHASE_FRAMES * COUNTDOWN_PHASES
FIGHT_BANNER_FRAMES    = 40


class MatchStatus(Enum):
    COUNTDOWN = auto()
    PLAYING   = auto()
    PAUSED    = auto()
    GAME_OVER = auto()


class Match:
    """
    Manages stocks, respawn queue, countdown, and win condition.
    """

    def __init__(self, players, stocks: int = DEFAULT_STOCKS):
        self.players    = players
        self.stocks     = {p: stocks for p in players}
        self.max_stocks = stocks
        self.status     = MatchStatus.COUNTDOWN
        self.winner     = None
        self._respawn_queue: dict = {}
        self._countdown_frame = COUNTDOWN_TOTAL
        self._beeped_phase    = -1
        self._fight_banner    = 0

        # Callbacks
        self.on_ko      = None
        self.on_respawn = None
        self.on_beep    = None   # fn(phase_idx)  0=3, 1=2, 2=1, 3=FIGHT!

    # ── Countdown helpers ─────────────────────────────────────────────────────

    @property
    def countdown_phase(self) -> int:
        """0='3', 1='2', 2='1', -1=not counting down."""
        if self.status != MatchStatus.COUNTDOWN:
            return -1
        elapsed = COUNTDOWN_TOTAL - self._countdown_frame
        return min(COUNTDOWN_PHASES - 1, elapsed // COUNTDOWN_PHASE_FRAMES)

    @property
    def countdown_label(self) -> str:
        p = self.countdown_phase
        return ("3", "2", "1")[p] if p >= 0 else ""

    @property
    def fight_banner(self) -> int:
        """Frames left to display the FIGHT! banner (0 = hidden)."""
        return self._fight_banner

    # ── Per-frame ─────────────────────────────────────────────────────────────

    def update(self):
        if self.status == MatchStatus.COUNTDOWN:
            self._countdown_frame -= 1

            phase = self.countdown_phase
            if phase >= 0 and phase != self._beeped_phase:
                self._beeped_phase = phase
                if self.on_beep:
                    self.on_beep(phase)

            if self._countdown_frame <= 0:
                self.status = MatchStatus.PLAYING
                self._fight_banner = FIGHT_BANNER_FRAMES
                if self.on_beep:
                    self.on_beep(3)
            return

        if self.status == MatchStatus.PLAYING and self._fight_banner > 0:
            self._fight_banner -= 1

        if self.status != MatchStatus.PLAYING:
            return

        for player in self.players:
            if player.pending_death:
                player.pending_death = False
                self._handle_ko(player)

        for player in list(self._respawn_queue):
            self._respawn_queue[player] -= 1
            if self._respawn_queue[player] <= 0:
                del self._respawn_queue[player]
                player.respawn()
                if self.on_respawn:
                    self.on_respawn(player)

    # ── Controls ──────────────────────────────────────────────────────────────

    def toggle_pause(self):
        if self.status == MatchStatus.PLAYING:
            self.status = MatchStatus.PAUSED
        elif self.status == MatchStatus.PAUSED:
            self.status = MatchStatus.PLAYING

    def reset(self, stocks: int = DEFAULT_STOCKS):
        self.max_stocks = stocks
        for player in self.players:
            self.stocks[player] = stocks
            player.full_reset()
        self._respawn_queue.clear()
        self._countdown_frame = COUNTDOWN_TOTAL
        self._beeped_phase    = -1
        self._fight_banner    = 0
        self.status = MatchStatus.COUNTDOWN
        self.winner = None

    # ── Private ───────────────────────────────────────────────────────────────

    def _handle_ko(self, player):
        self.stocks[player] -= 1
        if self.on_ko:
            self.on_ko(player)
        if self.stocks[player] > 0:
            self._respawn_queue[player] = RESPAWN_DELAY_FRAMES
        else:
            self._check_winner()

    def _check_winner(self):
        alive = [p for p, s in self.stocks.items() if s > 0]
        self.winner = alive[0] if len(alive) == 1 else None
        self.status = MatchStatus.GAME_OVER
