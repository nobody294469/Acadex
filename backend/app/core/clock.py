from datetime import datetime, timezone, timedelta
from typing import Optional


class Clock:
    def now(self) -> datetime:
        """Returns the current UTC datetime."""
        raise NotImplementedError


class SystemClock(Clock):
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class ControllableClock(Clock):
    """Controllable clock for unit and integration testing without sleeping."""

    def __init__(self, initial_time: Optional[datetime] = None):
        self._current_time = initial_time or datetime.now(timezone.utc)
        if self._current_time.tzinfo is None:
            self._current_time = self._current_time.replace(tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._current_time

    def advance(self, seconds: float) -> None:
        """Advance the simulated clock by the given number of seconds."""
        self._current_time += timedelta(seconds=seconds)

    def set_time(self, dt: datetime) -> None:
        """Set the simulated clock to a specific datetime."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        self._current_time = dt


_active_clock: Clock = SystemClock()


def get_clock() -> Clock:
    """Returns the globally active clock."""
    global _active_clock
    return _active_clock


def set_clock(clock: Clock) -> None:
    """Sets a custom or controllable clock (typically in tests)."""
    global _active_clock
    _active_clock = clock


def reset_clock() -> None:
    """Resets to default system clock."""
    global _active_clock
    _active_clock = SystemClock()
