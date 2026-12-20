Скрипт заполнения карточек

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
  })();