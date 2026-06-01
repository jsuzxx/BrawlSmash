from enum import Enum, auto
from game.constants import DEFAULT_STOCKS, RESPAWN_DELAY_FRAMES


# Countdown: 3 … 2 … 1 … FIGHT! each phase is 70 frames (~1.17 s)
COUNTDOWN_PHASE_FRAMES = 70
COUNTDOWN_PHASES       = 4   # "3", "2", "1", "FIGHT!"
COUNTDOWN_TOTAL        = COUNTDOWN_PHASE_FRAMES * COUNTDOWN_PHASES


class MatchStatus(Enum):
    COUNTDOWN = auto()
    PLAYING   = auto()
    PAUSED    = auto()
    GAME_OVER = auto()


class Match:
    """
    Manages stocks, respawn queue, countdown, and win condition.
    Players signal death via player.pending_death = True.
    """

    def __init__(self, players, stocks: int = DEFAULT_STOCKS):
        self.players    = players
        self.stocks     = {p: stocks for p in players}
        self.max_stocks = stocks
        self.status     = MatchStatus.COUNTDOWN
        self.winner     = None
        self._respawn_queue: dict = {}
        self._countdown_frame = COUNTDOWN_TOTAL

        # Callbacks
        self.on_ko      = None
        self.on_respawn = None
        self.on_beep    = None   # fn(phase_idx)  0=3,1=2,2=1,3=FIGHT

    # ── Countdown helper ──────────────────────────────────────────────────────

    @property
    def countdown_phase(self) -> int:
        """0=3, 1=2, 2=1, 3=FIGHT!, -1=done"""
        if self.status != MatchStatus.COUNTDOWN:
            return -1
        elapsed = COUNTDOWN_TOTAL - self._countdown_frame
        return min(3, elapsed // COUNTDOWN_PHASE_FRAMES)

    @property
    def countdown_label(self) -> str:
        p = self.countdown_phase
        return ("3", "2", "1", "FIGHT!")[p] if p >= 0 else ""

    # ── Per-frame ─────────────────────────────────────────────────────────────

    def update(self):
        if self.status == MatchStatus.COUNTDOWN:
            prev_phase = self.countdown_phase
            self._countdown_frame -= 1
            new_phase  = self.countdown_phase
            if new_phase != prev_phase and new_phase >= 0 and self.on_beep:
                self.on_beep(new_phase)
            if self._countdown_frame <= 0:
                self.status = MatchStatus.PLAYING
            return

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
        for player in self.players:
            self.stocks[player] = stocks
            player.full_reset()
        self._respawn_queue.clear()
        self._countdown_frame = COUNTDOWN_TOTAL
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
