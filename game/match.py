from enum import Enum, auto
from game.constants import DEFAULT_STOCKS, RESPAWN_DELAY_FRAMES


class MatchStatus(Enum):
    PLAYING   = auto()
    PAUSED    = auto()
    GAME_OVER = auto()


class Match:
    """
    Manages stocks, respawn queue, and win condition.
    Players signal death via player.pending_death = True;
    Match decides whether to respawn or eliminate.
    """

    def __init__(self, players, stocks: int = DEFAULT_STOCKS):
        self.players         = players
        self.stocks          = {p: stocks for p in players}
        self.max_stocks      = stocks
        self.status          = MatchStatus.PLAYING
        self.winner          = None
        self._respawn_queue: dict = {}   # player → countdown frames
        # callbacks set by Game to trigger particles / sound
        self.on_ko       = None   # fn(player)
        self.on_respawn  = None   # fn(player)

    # ── Per-frame ─────────────────────────────────────────────────────────────

    def update(self):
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
        self.status = MatchStatus.PLAYING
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
        if len(alive) == 1:
            self.winner = alive[0]
        self.status = MatchStatus.GAME_OVER
