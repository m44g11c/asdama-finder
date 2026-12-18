"""Кодирование изображений в векторы (эмбеддинги) через CLIP.

Ключевая идея: и фото из карточки, и «живое» фото из отзыва кодируются одной
и той же моделью, поэтому косинусная близость отражает сходство игрушки,
а не совпадение пикселей.
"""
from __future__ import annotations

import os
from typing import List, Sequence

import numpy as np

from .config import Config


def _resolve_device(pref: str) -> str:
    import torch

    if pref and pref != "auto":
        return pref
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class ClipEmbedder:
    """Обёртка над open_clip: encode_image / encode_batch."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._model = None
        self._preprocess = None
        self._tokenizer = None
        self.device = _resolve_device(cfg.device)

    # -- ленивая загрузка модели, чтобы CLI не грузил веса без надобности --
    def _ensure_model(self) -> None:
        if self._model is not None:
            return
        import open_clip
        import torch

        model, _, preprocess = open_clip.create_model_and_transforms(
            self.cfg.model_name,
            pretrained=self.cfg.model_pretrained,
            force_quick_gelu=self.cfg.quick_gelu,
        )
        model = model.to(self.device).eval()
        self._model = model
        self._preprocess = preprocess
        self._tokenizer = open_clip.get_tokenizer(self.cfg.model_name)
        self._torch = torch

    def _encode_tensors(self, tensors) -> np.ndarray:
        import torch

        self._ensure_model()
        out = []
        with torch.no_grad():
            for batch in tensors:
                feats = self._model.encode_image(batch.to(self.device))
                feats = feats / feats.norm(dim=-1, keepdim=True)
                out.append(feats.cpu().numpy())
        return np.concatenate(out, axis=0).astype(np.float32)

    def encode_paths(self, paths: Sequence[str], batch_size: int = 16) -> np.ndarray:
        """Кодирует список путей к изображениям -> матрица (N, D), нормированная."""
        from PIL import Image

        self._ensure_model()
        tensors = []
        for path in paths:
            with Image.open(path) as img:
                img = img.convert("RGB")
                tensors.append(self._preprocess(img).unsqueeze(0))
        # группируем в батчи
        batched = [self._torch.cat(tensors[i : i + batch_size]) for i in range(0, len(tensors), batch_size)]
        return self._encode_tensors(batched)

    def encode_pil(self, image) -> np.ndarray:
        """Кодирует одно изображение PIL -> (1, D)."""
        self._ensure_model()
        tensor = self._preprocess(image.convert("RGB")).unsqueeze(0)
        return self._encode_tensors([tensor])


class HashEmbedder:
    """Детерминированный «заглушечный» эмбеддер для тестов без torch/CLIP.

    Не для продакшена — только чтобы unit-тесты логики поиска бежали быстро
    и без загрузки моделей.
    """

    def __init__(self, cfg: Config, dim: int = 64) -> None:
        self.cfg = cfg
        self.dim = dim

    def _vec(self, path: str) -> np.ndarray:
        import hashlib

        h = hashlib.sha256(path.encode("utf-8")).digest()
        rng = np.random.default_rng(int.from_bytes(h[:8], "big"))
        v = rng.standard_normal(self.dim).astype(np.float32)
        return v / (np.linalg.norm(v) + 1e-9)

    def encode_paths(self, paths: Sequence[str], batch_size: int = 16) -> np.ndarray:
        return np.stack([self._vec(p) for p in paths]).astype(np.float32)

    def encode_pil(self, image) -> np.ndarray:  # pragma: no cover - заглушка
        raise NotImplementedError("HashEmbedder не умеет кодировать PIL")


def build_embedder(cfg: Config, prefer_hash: bool = False) -> object:
    """Фабрика: CLIP по умолчанию, Hash — если явно попросили (тесты/демо без torch)."""
    if prefer_hash or os.environ.get("ASDAMA_HASH_EMBEDDER") == "1":
        return HashEmbedder(cfg)
    return ClipEmbedder(cfg)