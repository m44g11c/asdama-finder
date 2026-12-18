"""Юнит-тесты логики поиска (без torch/CLIP — используется HashEmbedder)."""
from __future__ import annotations

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from asdama_finder.catalog import Catalog, CatalogItem  # noqa: E402
from asdama_finder.config import load_config  # noqa: E402
from asdama_finder.fetch import parse_nmid  # noqa: E402
from asdama_finder.index import Index  # noqa: E402
from asdama_finder.search import (  # noqa: E402
    STATUS_AMBIGUOUS,
    STATUS_FOUND,
    STATUS_NOT_FOUND,
    decide,
)


def _item(i):
    return CatalogItem(id=str(i), name=f"item{i}", link="l", image=f"{i}.jpg")


def _ranked(sims):
    return [(i, s, _item(i)) for i, s in enumerate(sims)]


def _cfg():
    return load_config(None)


# --------------------------- parse_nmid ---------------------------
@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.wildberries.ru/catalog/123456789/detail.aspx", "123456789"),
        ("https://www.wildberries.ru/catalog/krasivaya-123456789/detail.aspx", "123456789"),
        ("https://wildberries.ru/catalog/42", "42"),
        ("  987654  ", "987654"),
    ],
)
def test_parse_nmid(url, expected):
    assert parse_nmid(url) == expected


# --------------------------- decide: not_found ---------------------------
def test_not_found_when_all_below_threshold():
    res = decide(_cfg(), _ranked([0.10, 0.05, 0.02]))
    assert res.status == STATUS_NOT_FOUND
    assert res.items == []


# --------------------------- decide: single found ---------------------------
def test_single_clear_match():
    res = decide(_cfg(), _ranked([0.91, 0.40, 0.30]))
    assert res.status == STATUS_FOUND
    assert len(res.items) == 1
    assert res.items[0].id == "0"


def test_clear_winner_among_candidates():
    # top1 >= match_min и отрыв >= gap -> found, даже если второй тоже выше ambiguous_min
    res = decide(_cfg(), _ranked([0.90, 0.70, 0.60]))
    assert res.status == STATUS_FOUND
    assert res.items[0].id == "0"


# --------------------------- decide: ambiguous ---------------------------
def test_ambiguous_two_close_candidates():
    res = decide(_cfg(), _ranked([0.80, 0.78, 0.50]))
    assert res.status == STATUS_AMBIGUOUS
    assert len(res.items) == 2


def test_ambiguous_single_weak_candidate():
    # единственный кандидат между ambiguous_min и match_min
    res = decide(_cfg(), _ranked([0.72, 0.40]))
    assert res.status == STATUS_AMBIGUOUS
    assert len(res.items) == 1


def test_ambiguous_capped_at_max_variants():
    cfg = _cfg()
    sims = [0.80, 0.79, 0.78, 0.77, 0.76]
    res = decide(cfg, _ranked(sims))
    assert res.status == STATUS_AMBIGUOUS
    assert len(res.items) == cfg.max_variants


# --------------------------- index roundtrip ---------------------------
def test_index_build_and_query(tmp_path):
    cfg = _cfg()
    items = [_item(i) for i in range(4)]
    # фейковые пути к картинкам: Index.build требует файлы, поэтому собираем Index напрямую
    emb = np.random.default_rng(0).standard_normal((4, 16)).astype(np.float32)
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    index = Index(emb, items)
    res = index.query(emb[2], top_k=3)
    assert res[0][0] == 2  # сам запрос — ближайший к себе
    assert res[0][1] == pytest.approx(1.0, abs=1e-4)