"""The progress of a whole run and the time that is left."""

from __future__ import annotations

import pytest

from aynthor.core.estimate import Estimate, time_left

GB = 1 << 30


def test_big_games_count_more_than_small_ones():
    run = Estimate(started=0)
    run.add(1, 9 * GB)
    run.add(2, 1 * GB)
    run.finish(1)
    assert run.fraction == pytest.approx(0.9, abs=0.01)
    assert run.seconds_left(90) == pytest.approx(10, abs=1)


def test_converting_and_sending_are_half_each():
    run = Estimate(started=0)
    run.add(1, GB, sends=True)
    run.update(1, 100)
    assert run.fraction == pytest.approx(0.5)
    run.update(1, 0, sending=True)
    assert run.fraction == pytest.approx(0.5)
    run.update(1, 50, sending=True)
    assert run.fraction == pytest.approx(0.75)


def test_a_game_that_is_only_sent_uses_the_whole_bar():
    run = Estimate(started=0)
    run.add(1, GB, converts=False, sends=True)
    run.update(1, 50, sending=True)
    assert run.fraction == pytest.approx(0.5)


def test_skipped_games_do_not_make_it_look_faster():
    run = Estimate(started=0)
    run.add(1, 50 * GB)
    run.add(2, GB)
    run.skip(1)
    assert run.fraction == 0
    run.update(2, 50)
    assert run.seconds_left(60) == pytest.approx(60)


def test_there_is_no_guess_at_the_start_and_no_error_without_games():
    run = Estimate(started=0)
    assert run.fraction == 1.0
    run.add(1, GB)
    assert run.seconds_left(60) is None
    run.update(1, 50)
    assert run.seconds_left(1) is None


@pytest.mark.parametrize(("seconds", "text"), [
    (10, "less than a minute left"), (61, "about 1 min left"), (59 * 60, "about 59 min left"),
    (3600, "about 1 h left"), (4900, "about 1 h 20 min left"), (3 * 3600 + 100, "about 3 h left")])
def test_time_left(seconds, text):
    assert time_left(seconds) == text
