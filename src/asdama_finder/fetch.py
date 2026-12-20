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
import json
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

# Эндпоинты поиска WB (разные версии/хосты — пробуем по очереди).
SEARCH_ENDPOINTS = [
    "https://search.wb.ru/exactmatch/ru/common/v13/search",
    "https://search.wb.ru/exactmatch/ru/common/v9/search",
    "https://search.wb.ru/exactmatch/ru/common/v4/search",
    "https://u-search.wb.ru/exactmatch/ru/common/v9/search",
    "https://u-search.wb.ru/exactmatch/ru/common/v4/search",
]


def _browser_headers() -> dict:
    """Заголовки, максимально похожие на браузер (WB чувствителен к ним)."""
    return {
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        "Origin": "https://www.wildberries.ru",
        "Referer": "https://www.wildberries.ru/",
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }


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
    session.headers.update(_browser_headers())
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


# --------------------------------------------------------------------------- #
# Автоматический подбор карточек через поиск WB (опционально, вместо ручного) #
# --------------------------------------------------------------------------- #
def _search_once(session: requests.Session, query: str, cfg: Config, page: int, limit: int):
    """Один запрос к поиску WB. Перебирает эндпоинты, возвращает data.products."""
    params = {
        "query": query,
        "resultset": "catalog",
        "limit": limit,
        "dest": cfg.dest,
        "spp": 30,
        "appType": 1,
        "curr": "rub",
        "lang": "ru",
        "page": page,
    }
    last_exc = None
    for url in SEARCH_ENDPOINTS:
        try:
            resp = session.get(url, params=params, timeout=15)
            if resp.status_code != 200:
                last_exc = RuntimeError(f"HTTP {resp.status_code} ({url})")
                continue
            data = resp.json() or {}
            products = (data.get("data") or {}).get("products")
            if products is None:
                last_exc = RuntimeError(f"нет products в ответе ({url})")
                continue
            return products
        except (requests.RequestException, ValueError) as exc:
            last_exc = exc
            continue
    raise RuntimeError(f"Поиск WB недоступен: {last_exc}")


def discover_nmids(cfg: Config, query: str = "asdama", limit: int = 150, log=print) -> List[str]:
    """Возвращает список nmID из поиска WB по запросу (постранично, до limit)."""
    session = requests.Session()
    session.headers.update(_browser_headers())
    ids: List[str] = []
    seen = set()
    page = 1
    while len(ids) < limit:
        products = _search_once(session, query, cfg, page, 100)
        if not products:
            break
        new = 0
        for p in products:
            nm = str(p.get("id") or "")
            if nm and nm not in seen:
                seen.add(nm)
                ids.append(nm)
                new += 1
                if len(ids) >= limit:
                    break
        log(f"  страница {page}: +{new} (всего {len(ids)})")
        if new == 0:
            break
        page += 1
        time.sleep(cfg.fetch_sleep)
    return ids[:limit]


def write_links(ids: List[str], path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# Ссылки на карточки WB (авто-подбор по запросу asdama).\n")
        fh.write("# Можно отредактировать: оставить 100–150 нужных строк.\n")
        for nm in ids:
            fh.write(f"https://www.wildberries.ru/catalog/{nm}/detail.aspx\n")


# --------------------------------------------------------------------------- #
# Импорт карточек из JSON, собранного в браузере (если API WB заблокирован)   #
# --------------------------------------------------------------------------- #
def import_cards(cfg: Config, json_path: str, log=print, progress=None) -> Catalog:
    """Строит catalog.json из JSON-файла с полями id/name/link/image.

    Формат (массив объектов):
        [{"id": "123", "name": "Название", "link": "https://...",
          "image": "https://basket.../1.webp"}, ...]
    Поле image — ссылка на фото (скачивается) или image_path — локальный файл.

    progress — необязательный ProgressBar: показывает ход импорта; предупреждения
    печатаются над баром, чтобы не ломать отрисовку.
    """
    with open(json_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("items") or data.get("cards") or []

    def warn(text: str) -> None:
        if progress is not None:
            progress.write(text)
        else:
            log(text)

    session = requests.Session()
    session.headers.update(_browser_headers())
    os.makedirs(cfg.images_dir, exist_ok=True)

    catalog = Catalog()
    total = len(data)
    if progress is not None:
        progress.set_total(total)
    for n, c in enumerate(data, 1):
        link = c.get("link") or ""
        nm = str(c.get("id") or parse_nmid(link) or "")
        if not nm:
            warn(f"[{n}/{total}] пропуск (нет id)")
            if progress is not None:
                progress.update(n)
            continue
        name = c.get("name") or ""
        img_name = f"{nm}.webp"
        img_path = os.path.join(cfg.images_dir, img_name)
        ok = os.path.exists(img_path)
        if not ok:
            src = c.get("image") or c.get("image_url")
            if src and str(src).startswith("http"):
                ok = _download_image(session, str(src), img_path)
            elif c.get("image_path") and os.path.exists(c["image_path"]):
                with open(c["image_path"], "rb") as fsrc, open(img_path, "wb") as fdst:
                    fdst.write(fsrc.read())
                ok = True
        if not ok:
            warn(f"[{n}/{total}] {nm}: фото не загружено (заполните вручную {img_name})")
        catalog.append(
            CatalogItem(
                id=nm,
                name=name,
                brand=c.get("brand", ""),
                link=link or f"https://www.wildberries.ru/catalog/{nm}/detail.aspx",
                image=img_name,
                source=json_path,
            )
        )
        if progress is not None:
            progress.update(n)
        else:
            log(f"[{n}/{total}] {nm}: {name[:60]}")
    catalog.save(cfg.catalog_path)
    log(f"Готово: {len(catalog)} карточек -> {cfg.catalog_path}")
    return catalog