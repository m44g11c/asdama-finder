"""Красивый вывод результата поиска в терминал."""
from __future__ import annotations

import os

from .catalog import CatalogItem
from .search import SearchResult

# ANSI-цвета (без внешних зависимостей).
RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
DIM = "\033[2m"


def _fmt_item(it: CatalogItem, sim: float, idx: int) -> str:
    lines = [
        f"{BOLD}{idx}. {it.name}{RESET}",
        f"   {CYAN}Артикул:{RESET} {it.id}",
        f"   {CYAN}Ссылка:{RESET}  {it.link}",
        f"   {CYAN}Фото:{RESET}    {os.path.join('data/images', it.image)}",
        f"   {DIM}Близость: {sim:.3f}{RESET}",
    ]
    return "\n".join(lines)


def render(result: SearchResult, query_path: str = "", use_color: bool = True) -> str:
    global RESET, BOLD, GREEN, YELLOW, RED, CYAN, DIM
    if not use_color:
        RESET = BOLD = GREEN = YELLOW = RED = CYAN = DIM = ""

    out = []
    if query_path:
        out.append(f"{DIM}Запрос: {query_path}{RESET}")

    if result.found:
        out.append(f"\n{GREEN}{BOLD}✔ Товар найден{RESET}")
        out.append(_fmt_item(result.items[0], result.sims[0], 1))
        out.append(f"{DIM}   ({result.reason}){RESET}")

    elif result.ambiguous:
        out.append(f"\n{YELLOW}{BOLD}⚠ Точный товар не определён{RESET}")
        out.append(
            f"{YELLOW}Подходит несколько карточек — вот до {len(result.items)} вариантов:{RESET}"
        )
        for i, (it, sim) in enumerate(zip(result.items, result.sims), 1):
            out.append(_fmt_item(it, sim, i))
        out.append(f"{DIM}   ({result.reason}){RESET}")

    else:
        out.append(f"\n{RED}{BOLD}✘ Товар не найден в тестовой базе{RESET}")
        out.append(f"{RED}{result.reason}{RESET}")

    return "\n".join(out)