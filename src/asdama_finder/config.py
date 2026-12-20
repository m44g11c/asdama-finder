"""Загрузка конфигурации из config.yaml с разумными значениями по умолчанию."""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from typing import Any, Dict

import yaml

DEFAULTS: Dict[str, Any] = {
    "model": {
        "name": "ViT-B-32",
        "pretrained": "openai",
        "device": "auto",
        "image_size": 224,
        # Для весов 'openai' CLIP обучался с QuickGELU — ставим true.
        "quick_gelu": True,
    },
    "search": {
        "match_min": 0.80,
        "ambiguous_min": 0.66,
        "ambiguity_gap": 0.05,
        "max_variants": 3,
        # Близость, выше которой две карточки считаются одним товаром (дубль).
        "duplicate_sim": 0.90,
    },
    "paths": {
        "catalog": "data/catalog.json",
        "images": "data/images",
        "index": "data/index",
    },
    "fetch": {
        "dest": -1257786,
        "image_size": "big",
        "sleep": 0.4,
        "batch_size": 20,
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


@dataclass
class Config:
    data: Dict[str, Any] = field(default_factory=lambda: copy.deepcopy(DEFAULTS))

    # --- model ---
    @property
    def model_name(self) -> str:
        return self.data["model"]["name"]

    @property
    def model_pretrained(self) -> str:
        return self.data["model"]["pretrained"]

    @property
    def device(self) -> str:
        return self.data["model"]["device"]

    @property
    def image_size(self) -> int:
        return int(self.data["model"]["image_size"])

    @property
    def quick_gelu(self) -> bool:
        return bool(self.data["model"].get("quick_gelu", True))

    # --- search ---
    @property
    def match_min(self) -> float:
        return float(self.data["search"]["match_min"])

    @property
    def ambiguous_min(self) -> float:
        return float(self.data["search"]["ambiguous_min"])

    @property
    def ambiguity_gap(self) -> float:
        return float(self.data["search"]["ambiguity_gap"])

    @property
    def max_variants(self) -> int:
        return int(self.data["search"]["max_variants"])

    @property
    def duplicate_sim(self) -> float:
        return float(self.data["search"]["duplicate_sim"])

    # --- paths ---
    @property
    def catalog_path(self) -> str:
        return self.data["paths"]["catalog"]

    @property
    def images_dir(self) -> str:
        return self.data["paths"]["images"]

    @property
    def index_dir(self) -> str:
        return self.data["paths"]["index"]

    # --- fetch ---
    @property
    def dest(self) -> int:
        return int(self.data["fetch"]["dest"])

    @property
    def fetch_image_size(self) -> str:
        return self.data["fetch"]["image_size"]

    @property
    def fetch_sleep(self) -> float:
        return float(self.data["fetch"]["sleep"])

    @property
    def fetch_batch_size(self) -> int:
        return int(self.data["fetch"]["batch_size"])


def load_config(path: str | None = None) -> Config:
    """Читает config.yaml (или путь из переменной ASDAMA_CONFIG) поверх DEFAULTS."""
    if path is None:
        path = os.environ.get("ASDAMA_CONFIG", "config.yaml")
    override: Dict[str, Any] = {}
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            override = yaml.safe_load(fh) or {}
    return Config(data=_deep_merge(DEFAULTS, override))