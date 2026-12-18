"""Построение и загрузка индекса эмбеддингов каталога."""
from __future__ import annotations

import os
from typing import List, Optional, Tuple

import numpy as np

from .catalog import Catalog, CatalogItem
from .config import Config


class Index:
    """Матрица эмбеддингов + список карточек в том же порядке.

    Формат на диске:
      <index_dir>/embeddings.npy  — (N, D) float32, нормированные строки
      <index_dir>/ids.txt         — по одному id карточки на строку
    """

    def __init__(self, embeddings: np.ndarray, items: List[CatalogItem]) -> None:
        self.embeddings = embeddings
        self.items = items

    def __len__(self) -> int:
        return len(self.items)

    # ---------- построение ----------
    @staticmethod
    def build(cfg: Config, catalog: Catalog, embedder, log=print) -> "Index":
        paths = [os.path.join(cfg.images_dir, it.image) for it in catalog.items]
        missing = [p for p in paths if not os.path.exists(p)]
        if missing:
            raise FileNotFoundError(
                f"Не найдено {len(missing)} файлов изображений. Первый: {missing[0]}"
            )
        log(f"Кодирую {len(paths)} изображений каталога ...")
        emb = embedder.encode_paths(paths)
        return Index(emb, list(catalog.items))

    # ---------- сохранение / загрузка ----------
    def save(self, cfg: Config) -> None:
        os.makedirs(cfg.index_dir, exist_ok=True)
        np.save(os.path.join(cfg.index_dir, "embeddings.npy"), self.embeddings)
        with open(os.path.join(cfg.index_dir, "ids.txt"), "w", encoding="utf-8") as fh:
            for it in self.items:
                fh.write(it.id + "\n")

    @staticmethod
    def load(cfg: Config, catalog: Optional[Catalog] = None) -> "Index":
        emb = np.load(os.path.join(cfg.index_dir, "embeddings.npy"))
        with open(os.path.join(cfg.index_dir, "ids.txt"), "r", encoding="utf-8") as fh:
            ids = [ln.strip() for ln in fh if ln.strip()]
        if catalog is None:
            catalog = Catalog.load(cfg.catalog_path)
        by_id = {it.id: it for it in catalog.items}
        items = [by_id[i] for i in ids if i in by_id]
        if len(items) != len(ids):
            raise ValueError("В индексе есть id, которых нет в каталоге — пересоберите индекс.")
        return Index(emb, items)

    @staticmethod
    def exists(cfg: Config) -> bool:
        return os.path.exists(os.path.join(cfg.index_dir, "embeddings.npy"))

    # ---------- поиск ----------
    def query(self, vector: np.ndarray, top_k: int = 5) -> List[Tuple[int, float]]:
        """Возвращает список (индекс_в_каталоге, косинусная_близость), отсортированный."""
        v = vector.reshape(-1)
        v = v / (np.linalg.norm(v) + 1e-9)
        sims = self.embeddings @ v  # строки нормированы -> это косинус
        k = min(top_k, len(sims))
        idx = np.argpartition(-sims, k - 1)[:k]
        idx = idx[np.argsort(-sims[idx])]
        return [(int(i), float(sims[i])) for i in idx]