"""Модель каталога: карточка товара и операции чтения/записи catalog.json."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class CatalogItem:
    """Одна карточка товара из тестовой базы.

    Поля взяты из карточки Wildberries:
      id      — артикул (nmID), он же часть ссылки;
      name    — точное название из карточки (не генерируется!);
      link    — ссылка на карточку WB;
      image   — путь к фото из карточки относительно data/images;
      brand   — бренд (для отладки/вывода);
      source  — исходный URL, откуда получена карточка.
    """

    id: str
    name: str
    link: str
    image: str
    brand: str = ""
    source: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "CatalogItem":
        return CatalogItem(
            id=str(d["id"]),
            name=d["name"],
            link=d["link"],
            image=d["image"],
            brand=d.get("brand", ""),
            source=d.get("source", ""),
            extra=d.get("extra", {}) or {},
        )


class Catalog:
    """Список карточек с сохранением в JSON."""

    def __init__(self, items: Optional[List[CatalogItem]] = None) -> None:
        self.items: List[CatalogItem] = items or []

    def __len__(self) -> int:
        return len(self.items)

    def __iter__(self):
        return iter(self.items)

    def append(self, item: CatalogItem) -> None:
        self.items.append(item)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        payload = {"count": len(self.items), "items": [i.to_dict() for i in self.items]}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    @staticmethod
    def load(path: str) -> "Catalog":
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        raw = payload["items"] if isinstance(payload, dict) else payload
        return Catalog([CatalogItem.from_dict(d) for d in raw])