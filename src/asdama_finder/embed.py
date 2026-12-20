"""Кодирование изображений в векторы (эмбеддинги) через CLIP.

Ключевая идея: и фото из карточки, и «живое» фото из отзыва кодируются одной
и той же моделью, поэтому косинусная близость отражает сходство игрушки,
а не совпадение пикселей.

Перед кодированием с любого изображения снимается фон (rembg / U2Net) и объект
кладётся на белый — фон карточки WB и фон комнаты на фото из отзыва не мешают
сравнению. Шаг безусловный: флага в конфиге нет, обе стороны пайплайна
(индекс и запрос) обрабатываются одинаково.
"""
from __future__ import annotations

import os
from typing import List, Sequence

import numpy as np

from .config import Config

# Модель u2net весит ~176 МБ, поэтому сессия rembg — одна на весь процесс.
# CPUExecutionProvider явно: с дефолтным CoreML-провайдером macOS печатает в
# stderr «Context leak detected, CoreAnalytics returned false», да ещё и
# инициализируется в ~5 раз дольше. На CPU u2net и так быстрый (~0.4 с/фото).
_REMBG_SESSION = None


def _rembg_session():
    global _REMBG_SESSION
    if _REMBG_SESSION is None:
        try:
            from rembg import new_session
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise RuntimeError(
                "Для удаления фона нужен rembg. Установите: pip install 'rembg[cpu]'"
            ) from exc
        _REMBG_SESSION = new_session("u2net", providers=["CPUExecutionProvider"])
    return _REMBG_SESSION


def _on_white(cutout):
    """rembg отдаёт RGBA с прозрачным фоном — кладём объект на белый и делаем RGB.

    Наивно конвертировать в RGB нельзя: прозрачные пиксели сохраняют исходный
    цвет фона, и он вернётся в картинку.
    """
    from PIL import Image

    if cutout.mode != "RGBA":
        cutout = cutout.convert("RGBA")
    canvas = Image.new("RGBA", cutout.size, (255, 255, 255, 255))
    canvas.alpha_composite(cutout)
    return canvas.convert("RGB")


def remove_background(image):
    """Убирает фон (rembg / U2Net) -> RGB-картинка объекта на белом фоне."""
    from rembg import remove

    return _on_white(remove(image, session=_rembg_session()))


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

    def encode_paths(self, paths: Sequence[str], batch_size: int = 16, progress=None) -> np.ndarray:
        """Кодирует список путей к изображениям -> матрица (N, D), нормированная.

        progress — необязательный объект с методом update(n): показывает ход
        кодирования (см. asdama_finder.ui.ProgressBar).
        """
        from PIL import Image

        self._ensure_model()
        tensors = []
        for i, path in enumerate(paths, 1):
            with Image.open(path) as img:
                rgb = remove_background(img.convert("RGB"))
                tensors.append(self._preprocess(rgb).unsqueeze(0))
            if progress is not None:
                progress.update(i)
        # группируем в батчи
        batched = [self._torch.cat(tensors[i : i + batch_size]) for i in range(0, len(tensors), batch_size)]
        return self._encode_tensors(batched)

    def encode_pil(self, image) -> np.ndarray:
        """Кодирует одно изображение PIL -> (1, D)."""
        self._ensure_model()
        rgb = remove_background(image.convert("RGB"))
        tensor = self._preprocess(rgb).unsqueeze(0)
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

    def encode_paths(self, paths: Sequence[str], batch_size: int = 16, progress=None) -> np.ndarray:
        if progress is not None:
            progress.set_total(len(paths))
        out = []
        for i, p in enumerate(paths, 1):
            out.append(self._vec(p))
            if progress is not None:
                progress.update(i)
        return np.stack(out).astype(np.float32)

    def encode_pil(self, image) -> np.ndarray:  # pragma: no cover - заглушка
        raise NotImplementedError("HashEmbedder не умеет кодировать PIL")


def build_embedder(cfg: Config, prefer_hash: bool = False) -> object:
    """Фабрика: CLIP по умолчанию, Hash — если явно попросили (тесты/демо без torch)."""
    if prefer_hash or os.environ.get("ASDAMA_HASH_EMBEDDER") == "1":
        return HashEmbedder(cfg)
    return ClipEmbedder(cfg)