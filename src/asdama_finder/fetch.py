"""Выгрузка карточек Wildberries по списку ссылок (ручной отбор 100–150 шт.).

Скрипт НЕ обходит весь каталог — он берёт ровно те карточки, которые кандидат
отобрал вручную и вписал в catalog_links.txt (по одной ссылке на строку).

Для каждой карточки сохраняет:
  * точное название (name) — из карточки WB, ничего не генерируется;
  * артикул (id / nmID);
  * ссылку (link);
  * главное фото (images/<id>.webp).

Использование:
    python -m asdama_finder.cli fetch --links catalog_links.txt
"""
from __future__ import annotations

import os
import re
import time
from typing import Dict, List, Optional

import requests

from .catalog import Catalog, CatalogItem
from .config import Config

CARD_V2 = "https://card.wb.ru/cards/v2/detail"
CARD_V1 = "https://card.wb.ru/cards/detail"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# Список корзин WB, которые пробуем, если не удалось определить корзину иначе.
DEFAULT_BASKETS = list(range(1, 31))


def parse_nmid(text: str) -> Optional[str]:
    """Достаёт nmID (артикул) из ссылки WB.

    Поддерживает:
      .../catalog/123456789/detail.aspx
      .../catalog/slug-123456789/detail.aspx
      .../123456789
      просто "123456789"
    """
    text = text.strip()
    if not text:
        return None
    # последнее число в строке
    nums = re.findall(r"\d+", text)
    return nums[-1] if nums else None


def read_links(path: str) -> List[str]:
    links: List[str] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            links.append(line)
    return links


def _image_urls(nm: str, vol: Optional[int], part: Optional[int], baskets) -> List[str]:
    vol = vol if vol is not None else int(nm) // 100000
    part = part if part is not None else int(nm) // 1000
    urls = []
    for b in baskets:
        urls.append(f"https://basket{b}.wbbasket.ru/vol{vol}/part{part}/{nm}/images/big/1.webp")
    # запасной вариант через общий хост
    urls.append(f"https://basket.wbbasket.ru/vol{vol}/part{part}/{nm}/images/big/1.webp")
    return urls


def _fetch_product(session: requests.Session, nm: str, cfg: Config) -> Optional[dict]:
    params = {"appType": "1", "curr": "rub", "dest": cfg.dest, "spp": "30", "nm": nm}
    resp = session.get(CARD_V2, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    products = (data or {}).get("data", {}).get("products", []) or []
    return products[0] if products else None


def _download_image(session: requests.Session, url: str, dest: str) -> bool:
    try:
        r = session.get(url, timeout=20)
        if r.status_code == 200 and r.content:
            with open(dest, "wb") as fh:
                fh.write(r.content)
            return True
    except requests.RequestException:
        pass
    return False


def fetch_catalog(cfg: Config, links: List[str], log=print) -> Catalog:
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept": "*/*", "Accept-Language": "ru-RU,ru;q=0.9"})
    os.makedirs(cfg.images_dir, exist_ok=True)

    catalog = Catalog()
    seen = set()
    total = len(links)
    for n, link in enumerate(links, 1):
        nm = parse_nmid(link)
        if not nm or nm in seen:
            log(f"[{n}/{total}] пропуск (нет/дубль nmID): {link}")
            continue
        seen.add(nm)
        try:
            product = _fetch_product(session, nm, cfg)
        except requests.RequestException as exc:
            log(f"[{n}/{total}] {nm}: ошибка запроса ({exc})")
            product = None
        if not product:
            log(f"[{n}/{total}] {nm}: карточка не найдена")
            continue

        name = product.get("name") or ""
        brand = product.get("brand") or ""
        pics = str(product.get("pics") or nm)
        vol = product.get("vol")
        part = product.get("part")

        img_name = f"{nm}.webp"
        img_path = os.path.join(cfg.images_dir, img_name)
        ok = os.path.exists(img_path)
        if not ok:
            for url in _image_urls(nm, vol, part, DEFAULT_BASKETS):
                if _download_image(session, url, img_path):
                    ok = True
                    break
        if not ok:
            log(f"[{n}/{total}] {nm}: фото не скачано (заполните вручную {img_name})")

        catalog.append(
            CatalogItem(
                id=nm,
                name=name,
                brand=brand,
                link=f"https://www.wildberries.ru/catalog/{nm}/detail.aspx",
                image=img_name,
                source=link,
                extra={"pics": pics, "vol": vol, "part": part},
            )
        )
        log(f"[{n}/{total}] {nm}: {name[:60]}")
        time.sleep(cfg.fetch_sleep)

    catalog.save(cfg.catalog_path)
    log(f"Готово: {len(catalog)} карточек -> {cfg.catalog_path}")
    return catalog