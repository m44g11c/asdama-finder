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
      <index_dir>/clusters.txt    — номер группы (дубля) для каждой карточки

    Группы склеиваются по близости эмбеддингов ≥ search.duplicate_sim: в одной
    группе лежат разные карточки одного и того же товара (другой размер, цвет,
    комплект). Решение принимается по отрыву до ближайшего «не-дубля», иначе
    второй кандидат — та же игрушка — вечно давал бы ambiguous.
    """

    def __init__(
        self,
        embeddings: np.ndarray,
        items: List[CatalogItem],
        clusters: Optional[List[int]] = None,
    ) -> None:
        self.embeddings = embeddings
        self.items = items
        self._clusters = clusters

    def __len__(self) -> int:
        return len(self.items)

    # ---------- группы (дубли) ----------
    @staticmethod
    def cluster(embeddings: np.ndarray, threshold: float) -> List[int]:
        """Жадная кластеризация: карточка идёт в первую группу, чей представитель
        с ней похож ≥ threshold. Возвращает номер группы для каждой карточки."""
        labels: List[int] = []
        reps: List[int] = []
        for i in range(len(embeddings)):
            for label, rep in enumerate(reps):
                if float(embeddings[i] @ embeddings[rep]) >= threshold:
                    labels.append(label)
                    break
            else:
                labels.append(len(reps))
                reps.append(i)
        return labels

    def clusters_for(self, cfg: Config) -> List[int]:
        """Номера групп; считаются на лету, если индекс сохранён без них."""
        if self._clusters is None:
            self._clusters = self.cluster(self.embeddings, cfg.duplicate_sim)
        return self._clusters

    # ---------- построение ----------
    @staticmethod
    def build(cfg: Config, catalog: Catalog, embedder, log=print, progress=None) -> "Index":
        paths = [os.path.join(cfg.images_dir, it.image) for it in catalog.items]
        missing = [p for p in paths if not os.path.exists(p)]
        if missing:
            raise FileNotFoundError(
                f"Не найдено {len(missing)} файлов изображений. Первый: {missing[0]}"
            )
        if progress is not None:
            progress.set_total(len(paths))
        log(f"Кодирую {len(paths)} изображений каталога ...")
        emb = embedder.encode_paths(paths, progress=progress)
        index = Index(emb, list(catalog.items))
        clusters = index.clusters_for(cfg)
        log(f"Групп (с учётом дублей): {len(set(clusters))} из {len(clusters)} карточек")
        return index

    # ---------- сохранение / загрузка ----------
    def save(self, cfg: Config) -> None:
        os.makedirs(cfg.index_dir, exist_ok=True)
        np.save(os.path.join(cfg.index_dir, "embeddings.npy"), self.embeddings)
        with open(os.path.join(cfg.index_dir, "ids.txt"), "w", encoding="utf-8") as fh:
            for it in self.items:
                fh.write(it.id + "\n")
        if self._clusters is not None:
            with open(os.path.join(cfg.index_dir, "clusters.txt"), "w", encoding="utf-8") as fh:
                for c in self._clusters:
                    fh.write(f"{c}\n")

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
        clusters = None
        clusters_path = os.path.join(cfg.index_dir, "clusters.txt")
        if os.path.exists(clusters_path):
            with open(clusters_path, "r", encoding="utf-8") as fh:
                clusters = [int(ln) for ln in fh if ln.strip()]
            if len(clusters) != len(items):
                clusters = None
        return Index(emb, items, clusters)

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