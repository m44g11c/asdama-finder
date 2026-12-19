# Сбор карточек через браузер (если API WB блокирует запросы)

Если `discover`/`fetch` отдают `403`, соберите данные прямо в браузере — он
загружает Wildberries как обычный пользователь.

## Вариант A. Только ссылки (потом `fetch`)

1. Откройте каталог ASDAMA и прокрутите вниз, чтобы подгрузились карточки:
   `https://www.wildberries.ru/catalog/zdorove/ozdorovlenie/tags/asdama`
   (или поиск `https://www.wildberries.ru/catalog/0?query=asdama`).
2. Откройте DevTools (F12) → Console и выполните:

```js
copy([...new Set([...document.querySelectorAll('a[href*="/catalog/"]')]
  .map(a => a.href.match(/\/catalog\/(\d+)\/detail/)?.[1]).filter(Boolean))].join('\n'))
```

3. Вставьте результат в `catalog_links.txt` (по одному nmID на строку) и запустите
   `python -m asdama_finder.cli fetch --links catalog_links.txt`.
   Если и `fetch` блокируется — используйте вариант B.

## Вариант B. Полные карточки (название + фото) → `import`

Тот же DevTools → Console, на странице каталога/поиска:

```js
(async () => {
  const hrefs = [...new Set([...document.querySelectorAll('a[href*="/catalog/"]')]
    .map(a => a.href).filter(h => /\/catalog\/\d+\/detail/.test(h)))];
  const out = [];
  for (const href of hrefs) {
    const id = (href.match(/\/catalog\/(\d+)\/detail/) || [])[1];
    if (!id) continue;
    let name = '', image = '';
    try {
      const html = await (await fetch(href, {credentials: 'include'})).text();
      const doc = new DOMParser().parseFromString(html, 'text/html');
      name = (doc.querySelector('h1')?.textContent ||
              doc.querySelector('meta[property="og:title"]')?.content || '').trim();
      image = doc.querySelector('meta[property="og:image"]')?.content || '';
    } catch (e) {}
    out.push({id, name, link: href, image});
  }
  await copy(JSON.stringify(out, null, 2));
  console.log('Скопировано карточек:', out.length);
})();
```

1. Вставьте скопированный JSON в файл `cards.json`.
2. Выполните:

```bash
python -m asdama_finder.cli import cards.json
python -m asdama_finder.cli index
```

`import` скачает фото по ссылке `image` в `data/images/<id>.webp`. Если фото не
скачалось (CDN тоже блокирует), сохраните картинки вручную под именами
`data/images/<id>.webp` и повторите `import` — уже существующие файлы не
перезаписываются.

> Важно: в Варианте B название берётся из самой карточки WB (`og:title`/`h1`) —
> ничего не генерируется.