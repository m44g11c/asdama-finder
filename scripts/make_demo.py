"""Сборка демо-набора для офлайн-показа прототипа.

Демо НЕ использует реальные товары ASDAMA — это набор открытых (CC/PD) фото
игрушек с Wikimedia Commons, чтобы программу можно было запустить и показать
без доступа к Wildberries. Реальный прогон делается через `fetch` по ссылкам ASDAMA.

Что делает скрипт:
  1. берёт фото из demo_assets/raw/;
  2. раскладывает их в data/images/ и пишет data/catalog.json (demo-карточки);
  3. делает «живые» фото из отзывов — трансформированные версии (кроп, поворот,
     цвет, шум) и складывает в demo_queries/;
  4. пишет demo_queries/manifest.csv для команды `eval`.

Запуск:  python scripts/make_demo.py
"""
from __future__ import annotations

import json
import os
import random
import sys

from PIL import Image, ImageEnhance, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from asdama_finder.catalog import Catalog, CatalogItem  # noqa: E402

RAW = os.path.join(ROOT, "demo_assets", "raw")
IMAGES = os.path.join(ROOT, "data", "images")
QUERIES = os.path.join(ROOT, "demo_queries")
CATALOG = os.path.join(ROOT, "data", "catalog.json")

DEMO_NAMES = {
    "wooden building blocks": "Демо: деревянные строительные блоки",
    "toy drum": "Демо: игрушечный барабан",
    "alphabet blocks": "Демо: кубики с буквами",
    "wooden puzzle": "Демо: деревянная головоломка",
    "toy boat": "Демо: игрушечная лодка",
}


def _load_raw():
    with open(os.path.join(RAW, "manifest.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _to_rgb_jpg(src: str, dst: str, max_side: int = 512) -> None:
    with Image.open(src) as im:
        im = im.convert("RGB")
        w, h = im.size
        scale = min(1.0, max_side / max(w, h))
        if scale < 1.0:
            im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        im.save(dst, "JPEG", quality=90)


def _make_review_photo(src: str, dst: str, seed: int) -> None:
    """Имитирует «живое» фото из отзыва: кроп, поворот, цвет, шум."""
    rnd = random.Random(seed)
    with Image.open(src) as im:
        im = im.convert("RGB")
        w, h = im.size
        # лёгкий кроп
        cw, ch = int(w * rnd.uniform(0.78, 0.92)), int(h * rnd.uniform(0.78, 0.92))
        left, top = rnd.randint(0, w - cw), rnd.randint(0, h - ch)
        im = im.crop((left, top, left + cw, top + ch))
        # поворот
        im = im.rotate(rnd.uniform(-8, 8), expand=True, fillcolor=(30, 30, 30))
        # цвет/яркость/контраст
        im = ImageEnhance.Color(im).enhance(rnd.uniform(0.8, 1.15))
        im = ImageEnhance.Brightness(im).enhance(rnd.uniform(0.85, 1.12))
        im = ImageEnhance.Contrast(im).enhance(rnd.uniform(0.9, 1.1))
        # лёгкое размытие + шум
        im = im.filter(ImageFilter.GaussianBlur(rnd.uniform(0.2, 0.8)))
        im.save(dst, "JPEG", quality=88)


def main() -> int:
    raw = _load_raw()
    os.makedirs(IMAGES, exist_ok=True)
    os.makedirs(QUERIES, exist_ok=True)

    catalog = Catalog()
    for idx, item in enumerate(raw):
        nm = f"demo{idx:02d}"
        img_name = f"{nm}.jpg"
        _to_rgb_jpg(os.path.join(ROOT, item["file"]), os.path.join(IMAGES, img_name))
        name = DEMO_NAMES.get(item["term"], f"Демо-игрушка №{idx}")
        catalog.append(
            CatalogItem(
                id=nm,
                name=name,
                brand="DEMO (Wikimedia Commons)",
                link=f"https://commons.wikimedia.org/wiki/File:{item['title'].replace('File:', '')}",
                image=img_name,
                source=item["file"],
                extra={"license": item["license"], "term": item["term"]},
            )
        )
    catalog.save(CATALOG)
    print(f"Каталог: {len(catalog)} демо-карточек -> {CATALOG}")

    # «живые» фото: по одному на карточку
    rows = []
    for idx, item in enumerate(raw):
        q = os.path.join(QUERIES, f"query_{idx:02d}.jpg")
        _make_review_photo(os.path.join(ROOT, item["file"]), q, seed=100 + idx)
        rows.append((os.path.relpath(q, ROOT), f"demo{idx:02d}"))
        print(f"  query_{idx:02d}.jpg  -> ожидаем demo{idx:02d}")

    # «спорное» фото: смесь двух похожих карточек (блоки) -> ожидаем ambiguous
    if len(raw) >= 3:
        amb_q = os.path.join(QUERIES, "query_amb.jpg")
        with Image.open(os.path.join(ROOT, raw[0]["file"])) as a, Image.open(
            os.path.join(ROOT, raw[2]["file"])
        ) as b:
            a = a.convert("RGB").resize((400, 300))
            b = b.convert("RGB").resize((400, 300))
            blend = Image.blend(a, b, 0.5)
        blend.save(amb_q, "JPEG", quality=90)
        rows.append((os.path.relpath(amb_q, ROOT), "demo00"))
        print("  query_amb.jpg -> ожидаем ambiguous (смесь блоков)")

    # фото, которого нет в базе -> not_found
    none_q = os.path.join(QUERIES, "query_none.jpg")
    with Image.new("RGB", (400, 300), (200, 210, 220)) as im:
        for x in range(400):
            for y in range(0, 300, 1):
                im.putpixel((x, y), (x % 256, y % 256, (x + y) % 256))
    im.save(none_q, "JPEG", quality=90)
    rows.append((os.path.relpath(none_q, ROOT), "none"))
    print("  query_none.jpg -> ожидаем none (не найдено)")

    manifest = os.path.join(QUERIES, "manifest.csv")
    with open(manifest, "w", encoding="utf-8") as fh:
        fh.write("query,expected\n")
        for q, exp in rows:
            fh.write(f"{q},{exp}\n")
    print(f"Манифест: {manifest} ({len(rows)} фото)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())