"""Командная строка прототипа.

Команды:
    fetch   — выгрузить карточки WB по списку ссылок (ручной отбор)
    index   — построить индекс эмбеддингов каталога
    search  — найти игрушку по фотографии
    eval    — прогнать набор «живых» фото из отзывов и посчитать точность
    doctor  — проверить окружение и данные
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import warnings
from typing import List, Optional

# urllib3 на старом системном LibreSSL ругается — это не наша проблема, глушим.
warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

from .catalog import Catalog
from .config import load_config
from .embed import build_embedder
from .index import Index
from .report import render
from .search import search as run_search


def _load_index(cfg, log=print) -> Index:
    if not Index.exists(cfg):
        log("Индекс не найден. Сначала: python -m asdama_finder.cli index")
        sys.exit(2)
    return Index.load(cfg)


# --------------------------------------------------------------------------- #
def cmd_fetch(args) -> int:
    from .fetch import fetch_catalog, read_links

    cfg = load_config(args.config)
    if not os.path.exists(args.links):
        print(f"Нет файла ссылок: {args.links}")
        return 2
    links = read_links(args.links)
    print(f"Ссылок к обработке: {len(links)}")
    fetch_catalog(cfg, links)
    return 0


def cmd_discover(args) -> int:
    from .fetch import discover_nmids, fetch_catalog, write_links

    cfg = load_config(args.config)
    print(f"Ищу карточки WB по запросу «{args.query}» (до {args.limit})...")
    try:
        ids = discover_nmids(cfg, args.query, args.limit)
    except RuntimeError as exc:
        print(f"Не удалось: {exc}")
        print("Поиск WB может быть недоступен в вашей сети — тогда впишите ссылки вручную.")
        return 3
    if not ids:
        print("Ничего не найдено.")
        return 3
    write_links(ids, args.out)
    print(f"Готово: {len(ids)} ссылок -> {args.out}")
    print("Проверьте/подрежьте файл до 100–150 карточек, затем:")
    print(f"  python -m asdama_finder.cli fetch --links {args.out}")
    if args.fetch:
        print("Запускаю fetch...")
        fetch_catalog(cfg, ids)
    return 0


def cmd_import(args) -> int:
    from .fetch import import_cards

    cfg = load_config(args.config)
    if not os.path.exists(args.json):
        print(f"Нет файла: {args.json}")
        return 2
    import_cards(cfg, args.json)
    return 0


def cmd_index(args) -> int:
    cfg = load_config(args.config)
    catalog = Catalog.load(cfg.catalog_path)
    print(f"Карточек в каталоге: {len(catalog)}")
    if not len(catalog):
        print("Каталог пуст. Сначала выполните fetch.")
        return 2
    embedder = build_embedder(cfg)
    index = Index.build(cfg, catalog, embedder)
    index.save(cfg)
    print(f"Индекс сохранён: {cfg.index_dir} ({len(index)} векторов)")
    return 0


def cmd_search(args) -> int:
    cfg = load_config(args.config)
    index = _load_index(cfg)
    embedder = build_embedder(cfg)
    if not os.path.exists(args.image):
        print(f"Нет файла: {args.image}")
        return 2
    vec = embedder.encode_pil(_open_image(args.image))
    result = run_search(cfg, index, vec)
    print(render(result, query_path=args.image, use_color=not args.no_color))
    if args.debug:
        raw = index.query(vec, top_k=cfg.max_variants + 2)
        print("\n-- debug: топ близостей --")
        for i, s in raw:
            print(f"  {s:.3f}  {index.items[i].id}  {index.items[i].name[:50]}")
    if args.open and result.items:
        _try_open(os.path.join(cfg.images_dir, result.items[0].image))
    return 0


def cmd_eval(args) -> int:
    cfg = load_config(args.config)
    index = _load_index(cfg)
    embedder = build_embedder(cfg)
    rows = _read_manifest(args.manifest)
    ok = amb = miss = wrong = 0
    total = len(rows)
    print(f"Проверяю {total} фото из отзывов...\n")
    for path, expected in rows:
        if not os.path.exists(path):
            print(f"  ! нет файла {path}")
            continue
        vec = embedder.encode_pil(_open_image(path))
        res = run_search(cfg, index, vec)
        got_ids = [it.id for it in res.items]
        if expected == "none":
            if res.not_found:
                ok += 1
                mark = "OK  "
            else:
                wrong += 1
                mark = "WRONG"
        elif expected in got_ids and res.found:
            ok += 1
            mark = "OK  "
        elif expected in got_ids and res.ambiguous:
            amb += 1
            mark = "AMB "
        elif res.not_found:
            miss += 1
            mark = "MISS"
        else:
            wrong += 1
            mark = "WRONG"
        print(f"  [{mark}] {os.path.basename(path):28s} ожидалось={expected:12s} -> {got_ids}")
    print(f"\nИтого: {ok} ok, {amb} ambiguous, {miss} not_found, {wrong} wrong (из {total})")
    if total:
        print(f"Точность (ok / всего): {ok/total:.1%}")
    return 0


def cmd_doctor(args) -> int:
    cfg = load_config(args.config)
    print("== Окружение ==")
    try:
        import torch

        print(f"  torch {torch.__version__}  device={cfg.device}")
    except Exception as exc:  # noqa: BLE001
        print(f"  torch недоступен: {exc}")
    try:
        import open_clip  # noqa: F401

        print("  open_clip: ok")
    except Exception as exc:  # noqa: BLE001
        print(f"  open_clip недоступен: {exc}")
    print("== Данные ==")
    print(f"  config: {'ok' if os.path.exists('config.yaml') else 'нет config.yaml (дефолты)'}")
    print(f"  каталог: {cfg.catalog_path} ({'есть' if os.path.exists(cfg.catalog_path) else 'нет'})")
    print(f"  индекс:  {'есть' if Index.exists(cfg) else 'нет'}")
    print(f"  картинки: {cfg.images_dir} ({len(os.listdir(cfg.images_dir)) if os.path.isdir(cfg.images_dir) else 0} файлов)")
    return 0


# --------------------------------------------------------------------------- #
def _open_image(path: str):
    from PIL import Image

    return Image.open(path)


def _try_open(path: str) -> None:
    try:
        import subprocess

        if sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        elif os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.run(["xdg-open", path], check=False)
    except Exception:  # noqa: BLE001
        pass


def _read_manifest(path: str):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            q = row[0].strip()
            if q.lower() == "query":  # строка заголовка CSV
                continue
            exp = row[1].strip() if len(row) > 1 else ""
            rows.append((q, exp))
    return rows


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="asdama-finder", description="Поиск игрушек ASDAMA по фото (прототип)")
    p.add_argument("--config", default=None, help="путь к config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="выгрузить карточки WB по списку ссылок")
    f.add_argument("--links", default="catalog_links.txt")
    f.set_defaults(func=cmd_fetch)

    dc = sub.add_parser("discover", help="авто-подбор ссылок WB по запросу (вместо ручного ввода)")
    dc.add_argument("--query", default="asdama", help="поисковый запрос (по умолчанию asdama)")
    dc.add_argument("--limit", type=int, default=150, help="сколько карточек максимум (100–150)")
    dc.add_argument("--out", default="catalog_links.txt", help="куда сохранить ссылки")
    dc.add_argument("--fetch", action="store_true", help="сразу запустить fetch по найденным ссылкам")
    dc.set_defaults(func=cmd_discover)

    im = sub.add_parser("import", help="импорт карточек из JSON, собранного в браузере")
    im.add_argument("json", help="путь к JSON с карточками")
    im.set_defaults(func=cmd_import)

    i = sub.add_parser("index", help="построить индекс эмбеддингов")
    i.set_defaults(func=cmd_index)

    s = sub.add_parser("search", help="найти игрушку по фотографии")
    s.add_argument("image", help="путь к фото")
    s.add_argument("--debug", action="store_true")
    s.add_argument("--no-color", action="store_true")
    s.add_argument("--open", action="store_true", help="открыть фото найденного товара")
    s.set_defaults(func=cmd_search)

    e = sub.add_parser("eval", help="оценка на фото из отзывов")
    e.add_argument("manifest", help="CSV: путь_к_фото,ожидаемый_артикул (или none)")
    e.set_defaults(func=cmd_eval)

    d = sub.add_parser("doctor", help="проверка окружения")
    d.set_defaults(func=cmd_doctor)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())