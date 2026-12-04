"""Tests for the match state machine."""
from game.constants import RESPAWN_DELAY_FRAMES
from game.match import (
    COUNTDOWN_TOTAL, FIGHT_BANNER_FRAMES, Match, MatchStatus,
)


class FakePlayer:
    def __init__(self, name):
        self.name = name
        self.pending_death = False
        self.respawn_count = 0

    def respawn(self):
        self.respawn_count += 1

    def full_reset(self):
        self.respawn()


def _playing_match(stocks=3):
    players = [FakePlayer("P1"), FakePlayer("P2")]
    match = Match(players, stocks)
    match.status = MatchStatus.PLAYING
    return match, players


def test_countdown_beeps_and_unlocks_control():
    match = Match([FakePlayer("P1"), FakePlayer("P2")])
    beeps = []
    match.on_beep = beeps.append

    match.update()  # first frame announces "3"
    assert beeps == [0]

    for _ in range(COUNTDOWN_TOTAL + 2):
        if match.status == MatchStatus.PLAYING:
            break
        match.update()

    assert match.status == MatchStatus.PLAYING
    assert beeps == [0, 1, 2, 3]
    assert match.fight_banner == FIGHT_BANNER_FRAMES


def test_fight_banner_counts_down_while_playing():
    match, _ = _playing_match()
    match._fight_banner = 2
    match.update()
    assert match.fight_banner == 1
    match.update()
    assert match.fight_banner == 0


def test_ko_queues_respawn_then_returns_player():
    match, (p1, _p2) = _playing_match()
    p1.pending_death = True

    match.update()
    assert match.stocks[p1] == 2
    assert p1.pending_death is False
    assert p1.respawn_count == 0

    for _ in range(RESPAWN_DELAY_FRAMES):
        match.update()
    assert p1.respawn_count == 1


def test_last_stock_sets_winner_and_game_over():
    match, (p1, p2) = _playing_match()
    match.stocks[p1] = 1
    p1.pending_death = True

    match.update()

    assert match.status == MatchStatus.GAME_OVER
    assert match.winner is p2


def test_double_ko_is_a_draw():
    match, (p1, p2) = _playing_match()
    match.stocks[p1] = 1
    match.stocks[p2] = 1
    p1.pending_death = True
    p2.pending_death = True

    match.update()

    assert match.status == MatchStatus.GAME_OVER
    assert match.winner is None


def test_pause_only_toggles_during_play():
    match, _ = _playing_match()
    match.toggle_pause()
    assert match.status == MatchStatus.PAUSED
    match.toggle_pause()
    assert match.status == MatchStatus.PLAYING

    fresh = Match([FakePlayer("A"), FakePlayer("B")])
    fresh.toggle_pause()
    assert fresh.status == MatchStatus.COUNTDOWN


def test_reset_restores_stocks_countdown_and_clears_winner():
    match, (p1, p2) = _playing_match()
    match.stocks[p1] = 0
    match.winner = p2
    match._fight_banner = 10

    match.reset(5)

    assert match.status == MatchStatus.COUNTDOWN
    assert match.winner is None
    assert match.max_stocks == 5
    assert match.stocks[p1] == 5 and match.stocks[p2] == 5
    assert match.fight_banner == 0
    assert p1.respawn_count == 1 and p2.respawn_count == 1
