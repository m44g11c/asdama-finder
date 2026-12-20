"""Тесты CLI: doctor."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from asdama_finder.cli import main  # noqa: E402


def test_doctor_reports_problems(tmp_path, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "paths:\n"
        f"  catalog: {tmp_path / 'catalog.json'}\n"
        f"  images: {tmp_path / 'images'}\n"
        f"  index: {tmp_path / 'index'}\n",
        encoding="utf-8",
    )

    rc = main(["--config", str(cfg), "doctor", "--no-color"])

    out = capsys.readouterr().out
    assert rc == 1
    assert "Есть проблемы" in out
    assert "каталог" in out
    assert "\033[" not in out  # --no-color