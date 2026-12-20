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


def decide(
    cfg: Config,
    ranked: List[Ranked],
    clusters: Optional[List[int]] = None,
) -> SearchResult:
    """Принимает ранжированный список (idx, sim, item) и возвращает решение.

    clusters — номер группы (дубля) для каждой карточки каталога. Если задан,
    отрыв считается до ближайшего кандидата из другой группы: две карточки
    одного товара (другой размер/цвет) не должны делать результат ambiguous.
    """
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

    top1 = candidates[0]
    top1_sim = top1[1]

    # Ближайший кандидат из другой группы — «не-дубль» лидера.
    top1_cluster = clusters[top1[0]] if clusters is not None else None
    other: Optional[Ranked] = None
    for cand in candidates[1:]:
        if clusters is None or clusters[cand[0]] != top1_cluster:
            other = cand
            break

    if other is not None:
        gap = top1_sim - other[1]
        clear_winner = top1_sim >= cfg.match_min and gap >= cfg.ambiguity_gap
        if clear_winner:
            return SearchResult(
                STATUS_FOUND,
                items=[top1[2]],
                sims=[top1[1]],
                reason=f"Лидер {top1_sim:.3f} с отрывом {gap:.3f} до ближайшего не-дубля.",
            )
        return SearchResult(
            STATUS_AMBIGUOUS,
            items=[c[2] for c in candidates],
            sims=[c[1] for c in candidates],
            reason=f"Несколько близких карточек (отрыв {gap:.3f} < {cfg.ambiguity_gap:.2f}).",
        )

    # 2) Единственный «не-дубль»: остальные кандидаты — тот же товар.
    duplicates = len(candidates) - 1
    suffix = f" ({duplicates + 1} карточки того же товара в каталоге)" if duplicates else ""
    if top1_sim >= cfg.match_min:
        return SearchResult(
            STATUS_FOUND,
            items=[top1[2]],
            sims=[top1[1]],
            reason=f"Уверенное совпадение {top1_sim:.3f}{suffix}.",
        )
    return SearchResult(
        STATUS_AMBIGUOUS,
        items=[c[2] for c in candidates],
        sims=[c[1] for c in candidates],
        reason=f"Единственный кандидат {top1_sim:.3f} ниже порога уверенности {cfg.match_min:.2f}.",
    )


def search(cfg: Config, index: Index, query_vector: np.ndarray) -> SearchResult:
    """Полный цикл: вектор запроса -> решение."""
    raw = index.query(query_vector, top_k=cfg.max_variants + 2)
    ranked: List[Ranked] = [(i, s, index.items[i]) for (i, s) in raw]
    return decide(cfg, ranked, index.clusters_for(cfg))