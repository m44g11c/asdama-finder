"""Терминальная анимация ожидания (без внешних зависимостей).

Спиннер рисуется в stderr, чтобы stdout оставался чистым при пайпе/редиректе.
Если поток не TTY (или анимация выключена) — класс ничего не пишет.
"""
from __future__ import annotations

import itertools
import sys
import threading
import time
from typing import Optional, TextIO

FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
RESET = "\033[0m"
DIM = "\033[2m"
CYAN = "\033[36m"


class Spinner:
    """Контекстный менеджер: крутит кадры, пока выполняется блок.

        with Spinner("Загружаю модель CLIP…") as sp:
            model = load()
            sp.update("Кодирую фото…")
    """

    def __init__(
        self,
        text: str,
        stream: Optional[TextIO] = None,
        enabled: Optional[bool] = None,
        interval: float = 0.08,
        color: bool = True,
    ) -> None:
        self.text = text
        self.stream = stream or sys.stderr
        self.interval = interval
        self.color = color
        if enabled is None:
            try:
                enabled = self.stream.isatty()
            except Exception:  # noqa: BLE001 - нестандартный поток
                enabled = False
        self.enabled = bool(enabled)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._t0 = 0.0
        self._last_len = 0

    def update(self, text: str) -> None:
        self.text = text

    def _draw(self) -> None:
        for frame in itertools.cycle(FRAMES):
            if self._stop.is_set():
                break
            elapsed = time.time() - self._t0
            if self.color:
                line = f"\r{CYAN}{frame}{RESET} {self.text} {DIM}{elapsed:5.1f}s{RESET}"
            else:
                line = f"\r{frame} {self.text} {elapsed:5.1f}s"
            self.stream.write(line + " " * max(0, self._last_len - len(line)))
            self.stream.flush()
            self._last_len = len(line)
            if self._stop.wait(self.interval):
                break

    def __enter__(self) -> "Spinner":
        if self.enabled:
            self._t0 = time.time()
            self._thread = threading.Thread(target=self._draw, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc) -> bool:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        if self.enabled:
            self.stream.write("\r" + " " * (self._last_len + 1) + "\r")
            self.stream.flush()
        return False


GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
BOLD = "\033[1m"


class ProgressBar:
    """Контекстный менеджер: анимированный прогресс-бар в stderr.

        with ProgressBar(total=len(paths), text="Кодирую фото") as bar:
            for i, p in enumerate(paths, 1):
                work(p)
                bar.update(i)

    total можно не задавать (неизвестен заранее) и вызвать bar.set_total(n).
    Значение не прыгает рывками: отрисовка плавно догоняет фактический счётчик.
    """

    def __init__(
        self,
        total: Optional[int] = None,
        text: str = "",
        stream: Optional[TextIO] = None,
        enabled: Optional[bool] = None,
        color: bool = True,
        width: int = 24,
        interval: float = 0.08,
    ) -> None:
        self.stream = stream or sys.stderr
        self.interval = interval
        self.width = width
        self.color = color
        self.text = text
        self.total = total
        self.value = 0.0
        self._shown = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._t0 = 0.0
        self._last_len = 0
        if enabled is None:
            try:
                enabled = self.stream.isatty()
            except Exception:  # noqa: BLE001 - нестандартный поток
                enabled = False
        self.enabled = bool(enabled)

    # ---------- управление ----------
    def set_total(self, total: int) -> None:
        with self._lock:
            self.total = total

    def update(self, n: Optional[float] = None, text: Optional[str] = None) -> None:
        with self._lock:
            if n is not None:
                self.value = float(n)
            if text is not None:
                self.text = text

    def set_text(self, text: str) -> None:
        self.update(text=text)

    # ---------- отрисовка ----------
    def _line(self) -> str:
        total = self.total or 0
        ratio = min(1.0, self._shown / total) if total else 0.0
        filled = int(ratio * self.width)
        bar = "█" * filled + "░" * (self.width - filled)
        elapsed = time.time() - self._t0
        if total:
            eta = (elapsed / self._shown * (total - self._shown)) if self._shown > 0 else 0.0
            head = f"{ratio * 100:3.0f}% {int(self._shown)}/{total} {elapsed:4.0f}s ETA {eta:4.0f}s"
        else:
            head = f"{int(self._shown)} {elapsed:4.0f}s"
        if self.color:
            bar = f"{GREEN}{bar[:filled]}{RESET}{DIM}{bar[filled:]}{RESET}"
            return f"\r{bar} {head} {self.text}"
        return f"\r{bar} {head} {self.text}"

    def _paint(self) -> None:
        line = self._line()
        self.stream.write(line + " " * max(0, self._last_len - len(line)))
        self.stream.flush()
        self._last_len = len(line)

    def _tick(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                self._shown += (self.value - self._shown) * 0.35
                if abs(self.value - self._shown) < 0.5:
                    self._shown = self.value
            if self.enabled:
                self._paint()
            if self._stop.wait(self.interval):
                break

    def write(self, text: str) -> None:
        """Печатает строку над баром (предупреждение, ошибка)."""
        if not self.enabled:
            self.stream.write(text + "\n")
            return
        self.stream.write("\r" + " " * (self._last_len + 1) + "\r")
        self.stream.write(text + "\n")
        self._last_len = 0
        self._paint()

    def close(self) -> None:
        with self._lock:
            self._shown = self.value
        if self.enabled:
            self._paint()
            self.stream.write("\n")
            self.stream.flush()

    def __enter__(self) -> "ProgressBar":
        if self.enabled:
            self._t0 = time.time()
            self._thread = threading.Thread(target=self._tick, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc) -> bool:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self.close()
        return False