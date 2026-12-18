"""Логика принятия решения по результатам поиска.

Три исхода (ровно как в ТЗ):
  found      — одна карточка явно подходит;
  ambiguous  — подходит несколько карточек (или одна, но неуверенно) —
               показываем до max_variants вариантов и сообщаем, что точный
               товар не определён;
  not_found  — подходящей карточки в тестовой базе нет.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np

from .catalog import CatalogItem
from .config import Config
from .index import Index

STATUS_FOUND = "found"
STATUS_AMBIGUOUS = "ambiguous"
STATUS_NOT_FOUND = "not_found"

# Элемент ранжированного списка: (индекс карточки, близость, карточка).
Ranked = Tuple[int, float, CatalogItem]


@dataclass
class SearchResult:
    status: str
    items: List[CatalogItem] = field(default_factory=list)
    sims: List[float] = field(default_factory=list)
    reason: str = ""

    @property
    def found(self) -> bool:
        return self.status == STATUS_FOUND

    @property
    def ambiguous(self) -> bool:
        return self.status == STATUS_AMBIGUOUS

    @property
    def not_found(self) -> bool:
        return self.status == STATUS_NOT_FOUND


def decide(cfg: Config, ranked: List[Ranked]) -> SearchResult:
    """Принимает ранжированный список (idx, sim, item) и возвращает решение."""
    if not ranked:
        return SearchResult(STATUS_NOT_FOUND, reason="Каталог пуст или индекс не построен.")

    # Пул кандидатов, прошедших порог ambiguous_min.
    candidates: List[Ranked] = [r for r in ranked if r[1] >= cfg.ambiguous_min][: cfg.max_variants]

    if not candidates:
        top = ranked[0][1]
        return SearchResult(
            STATUS_NOT_FOUND,
            reason=f"Ближайшее совпадение {top:.3f} < порога {cfg.ambiguous_min:.2f}.",
        )

    top1_sim = candidates[0][1]
    second_sim = candidates[1][1] if len(candidates) > 1 else float("-inf")
    gap = top1_sim - second_sim

    # 1) Несколько кандидатов.
    if len(candidates) >= 2:
        clear_winner = top1_sim >= cfg.match_min and gap >= cfg.ambiguity_gap
        if clear_winner:
            best = candidates[0]
            return SearchResult(
                STATUS_FOUND,
                items=[best[2]],
                sims=[best[1]],
                reason=f"Лидер {top1_sim:.3f} с отрывом {gap:.3f}.",
            )
        return SearchResult(
            STATUS_AMBIGUOUS,
            items=[c[2] for c in candidates],
            sims=[c[1] for c in candidates],
            reason=f"Несколько близких карточек (отрыв {gap:.3f} < {cfg.ambiguity_gap:.2f}).",
        )

    # 2) Единственный кандидат.
    only = candidates[0]
    if top1_sim >= cfg.match_min:
        return SearchResult(
            STATUS_FOUND,
            items=[only[2]],
            sims=[only[1]],
            reason=f"Уверенное совпадение {top1_sim:.3f}.",
        )
    return SearchResult(
        STATUS_AMBIGUOUS,
        items=[only[2]],
        sims=[only[1]],
        reason=f"Единственный кандидат {top1_sim:.3f} ниже порога уверенности {cfg.match_min:.2f}.",
    )


def search(cfg: Config, index: Index, query_vector: np.ndarray) -> SearchResult:
    """Полный цикл: вектор запроса -> решение."""
    raw = index.query(query_vector, top_k=cfg.max_variants + 2)
    ranked: List[Ranked] = [(i, s, index.items[i]) for (i, s) in raw]
    return decide(cfg, ranked)