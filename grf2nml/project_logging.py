"""Centralna konfiguracja logowania i raportowania postępu dla grf2nml.

Używa standardowego modułu ``logging`` Pythona. Komunikaty przeznaczone
dla użytkownika (postęp konwersji) trafiają na stdout na poziomie INFO.
Komunikaty diagnostyczne (DEBUG, WARNING, ERROR) trafiają do pliku logu,
jeśli został wskazany.
"""

import logging
import sys
import time
from pathlib import Path


def setup_logging(
    log_file: str | None = None,
    log_level: str = "INFO",
) -> logging.Logger:
    """Skonfiguruj logger ``grf2nml`` i zwróć go.

    Args:
        log_file: Ścieżka do pliku logu. Jeśli None, nie tworzy pliku.
        log_level: Poziom szczegółowości dla pliku logu (DEBUG, INFO, WARNING).

    Returns:
        Skonfigurowany logger ``grf2nml``.
    """
    logger = logging.getLogger("grf2nml")
    logger.setLevel(logging.DEBUG)

    # Usuń istniejące handlers (np. przy wielokrotnym wywołaniu w testach)
    logger.handlers.clear()

    # Handler na stdout: tylko komunikaty INFO i wyżej, prosty format
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(logging.INFO)
    stdout_handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(stdout_handler)

    # Handler do pliku: poziom konfigurowalny, szczegółowy format
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_level = getattr(logging, log_level.upper(), logging.INFO)
        file_handler.setLevel(file_level)
        file_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
            )
        )
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Zwróć logger pod nazwą ``grf2nml.<name>``."""
    return logging.getLogger(f"grf2nml.{name}")


class Progress:
    """Helper do raportowania postępu długich iteracji w jednej linii terminala.

    Na początku każdego etapu wypisywana jest osobna linia ``[stage] Starting...``.
    Podczas wykonywania etapu postęp jest aktualizowany za pomocą ``\\r``,
    bez rozpoczynania nowej linii. Po zakończeniu etapu wypisywany jest znak
    nowej linii.

    Komunikaty są wysyłane okresowo (co ``min_interval`` sekund), a nie przy
    każdej iteracji, aby nie obciążać I/O. Końcowy stan jest zawsze pokazywany.
    """

    def __init__(
        self,
        logger: logging.Logger,
        stage: str,
        total: int | None = None,
        min_interval: float = 1.0,
    ) -> None:
        self.logger = logger
        self.stage = stage
        self.total = total
        self.count = 0
        self.min_interval = min_interval
        self._last_time = 0.0
        self._last_length = 0
        self._started = False

    def start(self, extra: str = "") -> None:
        """Wypisz osobną linię informującą o rozpoczęciu etapu."""
        if self._started:
            return
        print(f"[{self.stage}] Starting...{extra}", flush=True)
        self._started = True

    def _render(self, count: int, extra: str) -> str:
        """Renderuj komunikat postępu z dopełnieniem spacjami."""
        if self.total:
            pct = int(count * 100 / self.total)
            count_text = f"{count}/{self.total}"
        else:
            pct = 0
            count_text = f"{count}/-"
        msg = f"[{self.stage}] {pct:3d}% ({count_text}) {extra}"
        # Dopełnij spacjami, aby wyczyścić resztę poprzedniego (dłuższego) komunikatu
        padded = msg + " " * max(0, self._last_length - len(msg))
        self._last_length = len(msg)
        return padded

    def tick(self, count: int | None = None, extra: str = "") -> None:
        """Zgłoś postęp. ``count`` nadpisuje licznik, jeśli podany."""
        if count is not None:
            self.count = count
        else:
            self.count += 1

        now = time.time()
        ready = now - self._last_time >= self.min_interval
        finished = self.total is not None and self.count >= self.total

        if not self._started:
            self.start()

        if ready or finished:
            self._last_time = now
            msg = self._render(self.count, extra)
            print(f"\r{msg}", end="", flush=True)
            if finished:
                print()
                self._last_length = 0

    def finish(self) -> None:
        """Zakończ linię postępu znakiem nowej linii."""
        if self._started and self._last_length > 0:
            print()
            self._last_length = 0
