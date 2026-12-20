#!/usr/bin/env python3
"""Красивый прогон тестов.

    .venv/bin/python scripts/run_tests.py            # все тесты
    .venv/bin/python scripts/run_tests.py -k dup     # аргументы уходят в pytest
    .venv/bin/python scripts/run_tests.py --no-color

Вывод: заголовок, список тестов по файлам с ✔/✘/⚠, трейсбеки упавших и итог.
Стандартный вывод pytest перехватывается — в терминал идёт только наш отчёт.
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import pytest  # noqa: E402

from asdama_finder import ui  # noqa: E402


class Reporter:
    """Печатает результаты по мере прогона, вместо стандартного вывода pytest."""

    def __init__(self, color: bool, stream) -> None:
        self.color = color
        self.stream = stream
        self.current_file = None
        self.passed = 0
        self.failed = 0
        self.skipped = 0
        self.t0 = time.time()

    # ---------- helpers ----------
    def _print(self, text: str = "") -> None:
        print(text, file=self.stream)

    def _paint(self, text: str, col: str) -> str:
        return f"{col}{text}{ui.RESET}" if self.color else text

    def _header(self, text: str) -> None:
        self._print(f"\n  {self._paint(text, ui.BOLD)}")

    def _traceback(self, report) -> None:
        for line in str(report.longrepr).splitlines():
            self._print(self._paint(f"      {line}", ui.DIM))

    # ---------- pytest hooks ----------
    def pytest_sessionstart(self, session) -> None:
        self._print(f"  {self._paint('ASDAMA Finder · тесты', ui.BOLD)}")
        self._print(f"  {'═' * 22}")

    def pytest_collectreport(self, report) -> None:
        if report.failed:
            self.failed += 1
            self._print(self._paint(f"    ✘ {report.nodeid} (ошибка сбора)", ui.RED))
            self._traceback(report)

    def pytest_runtest_logstart(self, nodeid, location) -> None:
        path = nodeid.split("::", 1)[0]
        if path != self.current_file:
            self.current_file = path
            self._header(path)

    def pytest_runtest_logreport(self, report) -> None:
        if report.when == "call":
            self._row(report)
        elif report.when == "setup" and report.failed:
            self._row(report)

    def _row(self, report) -> None:
        name = report.nodeid.split("::", 1)[-1]
        if report.failed:
            mark, col = "✘", ui.RED
            self.failed += 1
        elif report.skipped:
            mark, col = "⚠", ui.YELLOW
            self.skipped += 1
        else:
            mark, col = "✔", ui.GREEN
            self.passed += 1
        self._print(f"    {self._paint(mark, col)} {name}")
        if report.failed:
            self._traceback(report)

    def pytest_sessionfinish(self, session, exitstatus) -> None:
        total = self.passed + self.failed + self.skipped
        dur = time.time() - self.t0
        self._print()
        if self.failed:
            summary = self._paint(f"✘ {self.failed} failed", ui.RED + ui.BOLD)
        elif total:
            summary = self._paint(f"✔ {self.passed} passed", ui.GREEN + ui.BOLD)
        else:
            summary = self._paint("Тесты не найдены", ui.YELLOW)
        parts = [summary]
        if self.skipped:
            parts.append(self._paint(f"{self.skipped} skipped", ui.YELLOW))
        if total:
            parts.append(self._paint(f"{dur:.1f}s", ui.DIM))
            parts.append(self._paint(f"(из {total})", ui.DIM))
        self._print("  " + "  ·  ".join(parts))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--no-color", action="store_true")
    args, rest = ap.parse_known_args(argv)
    color = not args.no_color and sys.stdout.isatty()

    real_stdout = sys.stdout
    reporter = Reporter(color, real_stdout)
    captured = io.StringIO()
    code = 1
    try:
        sys.stdout = captured  # вывод pytest глушим, отчёт печатает Reporter
        code = pytest.main(list(rest) + ["-q", "--color", "yes" if color else "no"], plugins=[reporter])
    finally:
        sys.stdout = real_stdout
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())