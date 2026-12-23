"""How far a run is and how long it still takes."""

from __future__ import annotations

from dataclasses import dataclass, field

# Added to every game, because starting a program takes a moment even for a tiny one.
_PER_GAME = 8 * 1024 * 1024
# Don't guess before this many seconds and this much work.
_MIN_SECONDS = 5.0
_MIN_DONE = 0.01


@dataclass
class _Job:
    weight: int
    converts: bool
    sends: bool
    done: float = 0.0       # 0 to 1


@dataclass
class Estimate:
    """Weighs games by their size. A game that is converted and sent counts half for each."""

    started: float
    _jobs: dict[int, _Job] = field(default_factory=dict)

    def add(self, row: int, size: int, *, converts: bool = True, sends: bool = False) -> None:
        self._jobs[row] = _Job(size + _PER_GAME, converts, sends)

    def update(self, row: int, percent: int, *, sending: bool = False) -> None:
        job = self._jobs.get(row)
        if job is None:
            return
        part = percent / 100
        if job.converts and job.sends:
            part = part / 2 + (0.5 if sending else 0.0)
        job.done = max(job.done, min(1.0, part))

    def finish(self, row: int) -> None:
        if row in self._jobs:
            self._jobs[row].done = 1.0

    def skip(self, row: int) -> None:
        """Take a game out, because skipping it took no time."""
        self._jobs.pop(row, None)

    @property
    def fraction(self) -> float:
        total = sum(job.weight for job in self._jobs.values())
        return sum(job.weight * job.done for job in self._jobs.values()) / total if total else 1.0

    def seconds_left(self, now: float) -> float | None:
        """None while it's too early to tell."""
        elapsed, done = now - self.started, self.fraction
        if elapsed < _MIN_SECONDS or done < _MIN_DONE:
            return None
        return elapsed * (1 - done) / done


def time_left(seconds: float) -> str:
    """`about 5 min left`, rounded more for longer times."""
    if seconds < 60:
        return "less than a minute left"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"about {minutes} min left"
    minutes = round(minutes / 5) * 5
    hours, rest = divmod(minutes, 60)
    return f"about {hours} h {rest} min left" if rest else f"about {hours} h left"
