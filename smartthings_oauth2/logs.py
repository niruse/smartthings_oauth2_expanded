"""This integration's own log: in memory, bounded, never on disk.

While the integration is loaded, everything its modules log goes to a ring of the last MAX_LINES
lines (each cut to MAX_CHARS), so it can never fill the disk however long it runs. Warnings and
errors are also passed on to Home Assistant's log as usual; info and debug lines stay in memory only.

Configure > "Detailed logs" adds the debug lines. To read the log:
Settings > Devices & services > SmartThings OAuth2 > (menu) > Download diagnostics.
Nothing secret is logged anywhere in this integration, so the log holds no tokens.
"""
from __future__ import annotations

import logging
from collections import deque

PACKAGE = __name__.rpartition(".")[0]   # custom_components.smartthings_oauth2
MAX_LINES = 300
MAX_CHARS = 500


class _Ring(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: deque[str] = deque(maxlen=MAX_LINES)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(self.format(record)[:MAX_CHARS])
        except Exception:  # a log line must never break the integration
            pass


class _ToHomeAssistant(logging.Handler):
    """Warnings and errors still reach Home Assistant's own log (and the Repairs/log UI)."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:
        parent = logging.getLogger(PACKAGE).parent
        if parent is not None:
            parent.handle(record)


class IntegrationLog:
    def __init__(self) -> None:
        self.ring = _Ring()
        self._forward = _ToHomeAssistant()
        self._logger = logging.getLogger(PACKAGE)
        self._saved: tuple[int, bool] | None = None

    def start(self, detailed: bool) -> None:
        self._saved = (self._logger.level, self._logger.propagate)
        self._logger.addHandler(self.ring)
        self._logger.addHandler(self._forward)
        self._logger.propagate = False          # info/debug never reach the log file
        self._logger.setLevel(logging.DEBUG if detailed else logging.INFO)

    def stop(self) -> None:
        self._logger.removeHandler(self.ring)
        self._logger.removeHandler(self._forward)
        if self._saved is not None:
            self._logger.setLevel(self._saved[0])
            self._logger.propagate = self._saved[1]
            self._saved = None

    def lines(self) -> list[str]:
        return list(self.ring.lines)
