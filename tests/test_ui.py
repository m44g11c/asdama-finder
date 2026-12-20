"""Тесты анимации ожидания (без CLIP/torch)."""
from __future__ import annotations

import io
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from asdama_finder.ui import ProgressBar, Spinner  # noqa: E402


def test_disabled_spinner_writes_nothing():
    buf = io.StringIO()
    with Spinner("ищу", stream=buf, enabled=False):
        pass
    assert buf.getvalue() == ""


def test_enabled_spinner_draws_and_clears_line():
    buf = io.StringIO()
    with Spinner("ищу", stream=buf, enabled=True, interval=0.01) as sp:
        sp.update("кодирую")
        time.sleep(0.05)
    out = buf.getvalue()
    assert "ищу" in out
    assert "кодирую" in out
    assert out.endswith("\r")  # строка зачищена, вывод не сдвинут


def test_spinner_without_color_has_no_ansi():
    buf = io.StringIO()
    with Spinner("ищу", stream=buf, enabled=True, interval=0.01, color=False):
        time.sleep(0.03)
    assert "\033[" not in buf.getvalue()


def test_progress_bar_disabled_writes_nothing():
    buf = io.StringIO()
    with ProgressBar(total=3, stream=buf, enabled=False) as bar:
        bar.update(2)
    assert buf.getvalue() == ""


def test_progress_bar_reaches_100_percent():
    buf = io.StringIO()
    with ProgressBar(total=4, stream=buf, enabled=True, interval=0.01, color=False) as bar:
        for i in range(1, 5):
            bar.update(i)
            time.sleep(0.02)
    out = buf.getvalue()
    assert "100%" in out
    assert "4/4" in out
    assert out.endswith("\n")  # после бара перенос строки


def test_progress_bar_without_total_shows_count():
    buf = io.StringIO()
    with ProgressBar(stream=buf, enabled=True, interval=0.01, color=False) as bar:
        bar.update(3)
        time.sleep(0.03)
    out = buf.getvalue()
    assert "3" in out
    assert "%" not in out


def test_progress_bar_write_prints_line_above_bar():
    buf = io.StringIO()
    with ProgressBar(total=2, stream=buf, enabled=True, interval=0.01, color=False) as bar:
        bar.update(1)
        bar.write("фото не загружено")
    assert "фото не загружено\n" in buf.getvalue()