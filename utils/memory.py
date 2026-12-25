"""Keeps downloads within a memory limit, so a long queue doesn't slow the whole computer down."""

import time
from typing import Optional

import psutil

MB = 1024 * 1024
CHECK_SECONDS = 1.0
SONG_MB = 150  # what a download that just started is about to use
LOW_MEMORY_MB = 1024  # free memory the computer always keeps


def app_memory_mb() -> float:
    """Return the memory used by HARMONI and every program it started, in MB."""
    me = psutil.Process()
    total = 0
    for process in [me, *me.children(recursive=True)]:
        try:
            total += process.memory_info().rss
        except psutil.Error:
            pass  # it just ended
    return total / MB


class MemoryGuard:
    """Decides whether another download may start."""

    def __init__(self):
        """Create the guard."""
        self._checked_at = float("-inf")
        self._used = 0.0
        self._free = 0.0

    def hold_reason(self, limit_gb: int, starting: int) -> Optional[str]:
        """Return why new downloads should wait, or None when there is room for one more.

        @param limit_gb: Most memory HARMONI may use, or 0 for no limit.
        @param starting: Downloads that started too recently to show up in the measurement.
        """
        now = time.monotonic()
        if now - self._checked_at >= CHECK_SECONDS:
            self._checked_at = now
            self._used = app_memory_mb()
            self._free = psutil.virtual_memory().available / MB
        needed = (starting + 1) * SONG_MB
        if limit_gb and self._used + needed > limit_gb * 1024:
            return f"HARMONI is at its {limit_gb} GB memory limit"
        if self._free - needed < LOW_MEMORY_MB:
            return "This computer is low on memory"
        return None
