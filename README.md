# Поиск игрушек ASDAMA по фотографии (прототип)

Прототип принимает фотографию игрушки и ищет её среди карточек ASDAMA на
Wildberries, отобранных в тестовую базу. Если товар найден — показывает **точное
название из карточки**, артикул, ссылку и фото. Если подходит несколько карточек —
показывает до трёх вариантов и сообщает, что точный товар не определён. Если
подходящей карточки нет — сообщает об этом.

> Название никогда не генерируется: оно берётся из карточки Wildberries при
> выгрузке и хранится в `data/catalog.json`.

---

## Как это работает

1. **Тестовая база** — 100–150 карточек, отобранных вручную из каталога ASDAMA.
   Скрипт `fetch` скачивает по ссылке точное название, артикул, ссылку и главное фото.
2. **Эмбеддинги** — фото из карточек кодируются CLIP-моделью (`ViT-B-32`) в векторы.
   Один и тот же энкодер применяется и к запросу, поэтому сравнивается смысл
   изображения, а не совпадение пикселей (фото из отзыва снято иначе, чем фото
   из карточки).
3. **Поиск** — косинусная близость запроса ко всем векторам каталога.
4. **Решение** (пороги в `config.yaml`):
   - `found` — лидер уверенно выше `match_min` и с отрывом ≥ `ambiguity_gap`
     до ближайшего «не-дубля» (карточки одного товара склеиваются в группу);
   - `ambiguous` — несколько кандидатов выше `ambiguous_min` и близко друг к другу
     (или один, но ниже `match_min`) → до `max_variants` вариантов;
   - `not_found` — все кандидаты ниже `ambiguous_min`.

---

## Установка

Нужен Python 3.9+.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .                   # установит пакет, команду asdama-finder и зависимости
```

> Альтернатива: `pip install -r requirements.txt` и запуск через
> `PYTHONPATH=src python -m asdama_finder.cli ...`.
> `numpy` намеренно закреплён `<2`: torch 2.2.x несовместим с numpy 2.x.

Проверка окружения:

```bash
python -m asdama_finder.cli doctor
```

Первый запуск скачает веса CLIP (~350 МБ) в кэш HuggingFace/open_clip.

`doctor` показывает состояние окружения и данных:

```
  ASDAMA Finder · проверка окружения
  ══════════════════════════════════

  Окружение
    ✔ python       3.9.6
    ✔ torch        2.2.2 · mps
    ✔ open_clip    3.3.0
    ✔ rembg        2.0.61 · u2net 176 МБ
    ✔ CLIP-веса    в кэше HuggingFace

  Данные
    ✔ config       config.yaml
    ✔ каталог      321 карточек · data/catalog.json
    ✔ индекс       321 векторов · 268 групп · data/index
    ✔ картинки     322 файлов · data/images

  Готово к работе · asdama-finder search <фото>
```

---

## Реальный прогон (то, что показывается на записи)

### Шаг 1. Отобрать 100–150 карточек и собрать ссылки

Откройте каталог ASDAMA и вручную пройдите по карточкам игрушек:

```
https://www.wildberries.ru/catalog/zdorove/ozdorovlenie/tags/asdama
```

Сохраните ссылки (по одной на строку) в `catalog_links.txt`. Шаблон —
`catalog_links.example.txt`. Подходят и полные ссылки
`.../catalog/<Артикул>/detail.aspx`, и короткие — артикул извлекается автоматически.

**Автоподбор (можно не вводить вручную).** Команда `discover` сама достаёт
карточки из поиска WB по запросу и пишет ссылки в файл — его можно потом
почистить/подрезать до 100–150 штук:

```bash
python -m asdama_finder.cli discover --query asdama --limit 150
# или сразу выгрузить карточки:
python -m asdama_finder.cli discover --query asdama --limit 150 --fetch
```

> Автоподбор — помощник: финальный список всё равно стоит просмотреть глазами,
> чтобы в тестовую базу попали именно игрушки ASDAMA. Если поиск WB недоступен
> в вашей сети, вернитесь к ручному вводу ссылок.

**Если WB блокирует запросы (403).** Соберите карточки прямо в браузере —
он грузит Wildberries как обычный пользователь. Готовые JS-сниппеты и команда
`import` описаны в `docs/collect_from_browser.md`:

```bash
python -m asdama_finder.cli import cards.json   # JSON, скопированный из консоли браузера
python -m asdama_finder.cli index
```

### Шаг 2. Выгрузить карточки

```bash
python -m asdama_finder.cli fetch --links catalog_links.txt
```

Для каждой карточки в `data/catalog.json` сохраняются: `name` (точное название с WB),
`id` (артикул), `link`, `image` (фото из карточки в `data/images/`).

### Шаг 3. Построить индекс

```bash
python -m asdama_finder.cli index
```

### Шаг 4. Искать по фото

```bash
python -m asdama_finder.cli search path/to/review_photo.jpg
```

Пример вывода:

```
✔ Товар найден
1. Рамка-вкладыш «Улитка», 36х28 см
   Артикул: 123456789
   Ссылка:  https://www.wildberries.ru/catalog/123456789/detail.aspx
   Фото:    data/images/123456789.webp
   Близость: 0.874
```

Флаги: `--debug` (показать все близости), `--open` (открыть фото товара),
`--no-color`.

### Шаг 5. Проверка на живых фото из отзывов

Соберите CSV `review_manifest.csv` (`путь, ожидаемый_артикул`; для фото не из базы —
`none`):

```bash
python -m asdama_finder.cli eval review_manifest.csv
```

Скрипт печатает по каждому фото результат (`OK / AMB / MISS / WRONG`) и итоговую
точность.

---

## Демо-режим (без Wildberries)

Если Wildberries недоступен (например, блокирует запросы), можно показать работу
на открытых фото игрушек из Wikimedia Commons:

```bash
python scripts/make_demo.py      # соберёт демо-каталог и «живые» фото
python -m asdama_finder.cli index
python -m asdama_finder.cli search demo_queries/query_00.jpg
python -m asdama_finder.cli eval demo_queries/manifest.csv
```

Демо-карточки помечены `Демо:` и не являются товарами ASDAMA — это только
демонстрация пайплайна.

---

## Настройка порогов

Всё в `config.yaml`:

| Параметр | Смысл |
|---|---|
| `search.match_min` | выше — однозначное совпадение |
| `search.ambiguous_min` | выше — кандидат в пул |
| `search.ambiguity_gap` | минимальный отрыв лидера, чтобы не считать неоднозначным |
| `search.duplicate_sim` | выше — две карточки считаются одним товаром (дубль); отрыв считается до ближайшего «не-дубля» |
| `search.max_variants` | сколько вариантов показывать (по умолчанию 3) |

Если промахи — поднимите `ambiguous_min`; если всё «неоднозначно» — поднимите
`match_min` или уменьшите `ambiguity_gap`.

Про дубли: в каталоге WB один товар часто лежит несколькими карточками (другой
размер, цвет, комплект) — их эмбеддинги близки на ≥ `duplicate_sim`. Такие
карточки склеиваются в группу при построении индекса (`data/index/clusters.txt`),
и отрыв для решения считается до ближайшего кандидата **из другой группы**.
Поэтому «чаэс макет цветной» 0.880 против «чаэс макет цветной большой размер»
0.850 — это found, а не ambiguous.

---

## Тесты

```bash
make test
```

То же, что `.venv/bin/python scripts/run_tests.py` — свой отчёт вместо стандартного
вывода pytest (аргументы уходят в pytest: `scripts/run_tests.py -k duplicate`):

```
  ASDAMA Finder · тесты
  ══════════════════════

  tests/test_search.py
    ✔ test_clear_winner_among_candidates
    ✔ test_duplicate_second_candidate_does_not_block_found
    ...
  tests/test_ui.py
    ✔ test_progress_bar_reaches_100_percent

  ✔ 28 passed  ·  3.8s  ·  (из 28)
```

Упавший тест печатается с трейсбеком, итог — `✘ N failed`, код возврата 1.
`--no-color` — без ANSI. Обычный `pytest` тоже работает.

---

## Структура

```
src/asdama_finder/
  config.py   — конфиг
  catalog.py  — модель каталога (catalog.json)
  fetch.py    — выгрузка карточек WB по ссылкам
  embed.py    — CLIP-эмбеддинги
  index.py    — индекс и поиск векторов
  search.py   — логика решения (found / ambiguous / not_found)
  report.py   — вывод в терминал
  cli.py      — команды fetch/index/search/eval/doctor
scripts/make_demo.py — сборка демо-набора
tests/        — юнит-тесты логики
```

---

## Ограничения прототипа

- Выгрузка карточек WB зависит от доступности `card.wb.ru` и может требовать
  ручного заполнения отдельных фото (см. `fetch.py`).
- CLIP хорошо различает разные игрушки, но очень похожие товары одного бренда
  могут уходить в `ambiguous` — это ожидаемо и регулируется порогами.
- Прототип не обходит весь каталог: база — ровно 100–150 карточек, отобранных вручную.