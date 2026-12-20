# Сбор карточек через браузер (если API WB блокирует запросы)

Если `discover`/`fetch` отдают `403`, соберите данные прямо в браузере — он
загружает Wildberries как обычный пользователь.

> `copy()` — это хелпер DevTools (Chrome/Edge/Firefox). В Safari и при запуске
> сниппета не из DevTools (автоматизация, «консоль» расширения) его нет —
> появится `ReferenceError: copy is not defined`. Поэтому ниже сниппеты не
> полагаются на `copy`: результат скачивается файлом и/или кладётся в
> `window.__cards`.

## Вариант A. Только ссылки (потом `fetch`)

1. Откройте каталог ASDAMA и прокрутите вниз, чтобы подгрузились карточки:
   `https://www.wildberries.ru/catalog/zdorove/ozdorovlenie/tags/asdama`
   (или поиск `https://www.wildberries.ru/catalog/0?query=asdama`).
2. Откройте DevTools (F12) → Console и выполните:

```js
(() => {
  const links = [...new Set([...document.querySelectorAll('a[href*="/catalog/"]')]
    .map(a => a.href.match(/\/catalog\/(\d+)\/detail/)?.[1]).filter(Boolean))];
  window.__links = links;
  console.log(links.join('\n'));
  console.log('Всего nmID:', links.length, '→ window.__links');
})();
```

3. Скопируйте вывод из консоли (или выполните `copy(window.__links.join('\n'))`
   в Chrome/Edge/Firefox) в `catalog_links.txt` — по одному nmID на строку — и
   запустите `python -m asdama_finder.cli fetch --links catalog_links.txt`.
   Если и `fetch` блокируется — используйте вариант B.

## Вариант B. Полные карточки (название + фото) → `import`

Один шаг в DevTools → Console на странице каталога/поиска. Название и бренд
берутся из карточек листинга: `[data-testid="productName"]` и
`[data-testid="productBrand"]`, запасной вариант — `aria-label` ссылки
(`«<название> <бренд>»`). Фото — из `img[data-src-pb]` (основной CDN WB),
с откатом на `img.src`.

```js
(async () => {
  const nmRe = /\/catalog\/(\d+)\/detail/;
  const cards = new Map();                       // id -> {id, name, brand, link, image}
  const add = (id, {name = '', brand = '', link = '', image = ''}) => {
    if (!id) return;
    const c = cards.get(id) || {
      id, name: '', brand: '',
      link: link || `https://www.wildberries.ru/catalog/${id}/detail.aspx`, image: ''};
    if (name && !c.name) c.name = name;
    if (brand && !c.brand) c.brand = brand;
    if (image && !c.image) c.image = image.startsWith('//') ? 'https:' + image : image;
    cards.set(id, c);
  };
  const scrape = () => {
    document.querySelectorAll('[data-nm-id]').forEach(el => {
      const img = el.querySelector('img');
      add(el.getAttribute('data-nm-id'), {
        name: (el.querySelector('[data-testid="productName"]')?.textContent || '').trim(),
        brand: (el.querySelector('[data-testid="productBrand"]')?.textContent || '').trim(),
        link: el.querySelector('a[href*="/catalog/"]')?.href || '',
        image: img?.dataset.srcPb || img?.src || ''});
    });
    document.querySelectorAll('a[href*="/catalog/"]').forEach(a => {   // без data-nm-id
      const m = a.href.match(nmRe); if (!m) return;
      const img = a.parentElement?.querySelector('img');
      add(m[1], {name: a.getAttribute('aria-label') || '', link: a.href,
                 image: img?.dataset.srcPb || img?.src || ''});
    });
  };

  const moreBtn = () => [...document.querySelectorAll('button, a')]
    .find(b => /показать (ещё|больше)/i.test(b.textContent || '') && b.offsetParent);

  const TARGET = 100;                            // сколько карточек нужно набрать
  scrape();
  for (let i = 0; i < 120 && cards.size < TARGET; i++) {   // прокрутка + «Показать ещё»
    const before = cards.size;
    window.scrollTo(0, document.documentElement.scrollHeight);
    const b = moreBtn(); if (b) b.click();
    await new Promise(r => setTimeout(r, 900));
    scrape();
    if (cards.size === before && i > 8) break;   // новые карточки не появляются
  }
  if (cards.size < TARGET) {
    console.warn('Набрано', cards.size, 'из', TARGET,
                 '— откройте каталог/поиск WB с большим числом карточек и повторите');
  }

  const out = [...cards.values()];
  window.__cards = out;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(out, null, 2)], {type: 'application/json'}));
  const a = document.createElement('a');
  a.href = url; a.download = 'cards.json';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  console.log('Всего:', out.length,
              '| с названием:', out.filter(c => c.name).length,
              '| с фото:', out.filter(c => c.image).length);
  console.log('Пример:', out[0]);
  console.log('Не скачался? copy(window.__cards) в DevTools или window.__cards в консоли');
})();
```

### Добор названий (только если часть карточек без `name`)

JSON-эндпоинт WB, батчи по 100 nmID. `credentials: 'omit'` обязателен: с
`'include'` WB не отдаёт `Access-Control-Allow-Credentials: true` и браузер
режет запрос по CORS.

```js
(async () => {
  const cards = window.__cards;                  // из шага выше
  const byId = new Map(cards.map(c => [String(c.id), c]));
  const ids = [...byId.keys()];
  const CH = 100;
  let ok = 0, httpBad = 0, empty = 0;
  for (let i = 0; i < ids.length; i += CH) {
    const ch = ids.slice(i, i + CH);
    const url = 'https://card.wb.ru/cards/v2/detail?appType=1&curr=rub' +
                '&dest=-1257786&spp=30&nm=' + ch.join(';');
    try {
      const r = await fetch(url, {credentials: 'omit'});
      if (!r.ok) { httpBad += ch.length; console.warn('HTTP', r.status, 'батч', i / CH + 1); continue; }
      const j = await r.json();
      const prods = (j && j.data && j.data.products) || [];
      if (!prods.length) { empty += ch.length; console.warn('пусто, батч', i / CH + 1, Object.keys(j || {})); }
      for (const p of prods) {
        const c = byId.get(String(p.id));
        if (!c) continue;
        if (p.name && !c.name) { c.name = p.name; ok++; }
        if (p.brand && !c.brand) c.brand = p.brand;
      }
    } catch (e) { console.warn('fetch упал:', e.message); break; }
    await new Promise(r => setTimeout(r, 300));   // не долбим API
  }

  const url = URL.createObjectURL(
    new Blob([JSON.stringify(cards, null, 2)], {type: 'application/json'}));
  const a = document.createElement('a');
  a.href = url; a.download = 'cards.json';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  console.log('Всего:', cards.length, '| добрано названий:', ok,
              '| HTTP-ошибок:', httpBad, '| пустых:', empty);
})();
```

1. Файл `cards.json` появится в «Загрузках» (если браузер не дал скачать —
   выполните `copy(window.__cards)` в Chrome/Edge/Firefox DevTools и вставьте
   JSON в `cards.json` вручную).
2. Проверьте вывод: `с названием` должно быть ~равно `Всего`. Если 0 и при этом
   `HTTP 403` — эндпоинт режет запросы, подождите и повторите шаг 2 (он
   идемпотентен, `window.__cards` уже на месте).
3. Выполните:

```bash
python -m asdama_finder.cli import cards.json
python -m asdama_finder.cli index
```

`import` скачает фото по ссылке `image` в `data/images/<id>.webp`. Если фото не
скачалось (CDN тоже блокирует), сохраните картинки вручную под именами
`data/images/<id>.webp` и повторите `import` — уже существующие файлы не
перезаписываются.

> Важно: название берётся из данных WB (`card.wb.ru` → `products[].name`) —
> ничего не генерируется. Если у карточки не нашлось имени, `name` останется
> пустым и карточка попадёт в индекс без названия.
