<?php
/** Package 44 markup with server taxonomy and public ads; rendered by vsCategoryRoute. */
$href = static fn(string $slug = ''): string => VsCategoryRead::url($slug,$base);
$iconHtml = static function (array $row, int $size = 56) use ($e,$base): string {
    $src = VsCategoryRead::icon($row['icon'] ?? '');
    return $src !== '' ? '<img src="'.$e($base.'/'.$src).'" width="'.$size.'" height="'.$size.'" alt="" decoding="async" loading="lazy">'
        : '<span class="cat__ic--none" aria-hidden="true">◇</span>';
};
$renderTree = static function (int $parent) use (&$renderTree,$tree,$href,$e): void {
    if (empty($tree['kids'][$parent])) return;
    echo '<ul>';
    foreach ($tree['kids'][$parent] as $node) {
        $row = $tree['by'][$node];
        echo '<li><a href="'.$e($href($row['slug'])).'">'.$e($row['name']).'</a>';
        $renderTree($node); echo '</li>';
    }
    echo '</ul>';
};
?>
<main class="vh-wrap cp<?= $catalog ? ' cp--root' : '' ?>" id="vsCategoryPage">
  <nav class="cp-crumbs" aria-label="Хлебные крошки"><ol>
    <li><a href="<?= $e($base.'/') ?>">Главная</a></li>
    <?php if (!$catalog): ?><li><a href="<?= $e($href()) ?>">Все категории</a></li><?php endif; ?>
    <?php foreach ($trail as $crumb): ?><li><?php if ($crumb['id'] === $id): ?><span aria-current="page"><?= $e($crumb['name']) ?></span><?php else: ?><a href="<?= $e($href($crumb['slug'])) ?>"><?= $e($crumb['name']) ?></a><?php endif; ?></li><?php endforeach; ?>
    <?php if (!$id): ?><li><span aria-current="page"><?= $e($category['name']) ?></span></li><?php endif; ?>
  </ol></nav>
  <header class="cp-head">
    <?php if ($category['icon']): ?><span class="cp-category-icon"><?= $iconHtml($category,48) ?></span><?php endif; ?>
    <div class="cp-head__tx"><h1><?= $e($category['name']) ?></h1>
      <?php if ($catalog): ?><p class="cp-head__m">Выберите раздел или найдите нужную категорию.</p><?php elseif ($kids): ?><p class="cp-head__m">Объявления этого раздела и его подкатегорий.</p><?php endif; ?>
    </div>
    <?php if (!$catalog): ?>
    <a class="btn cp-back" href="<?= $e($category['parent_id'] ? $href($tree['by'][$category['parent_id']]['slug']) : $href().'#'.($trail[0]['slug'] ?? '')) ?>">← Назад к разделам</a>
    <?php endif; ?>
  </header>

  <?php if ($catalog): ?>
    <section class="cp-section" aria-label="Каталог разделов">
      <div id="vsAllCats"></div>
      <div id="vsCatalogFallback">
        <ul class="cp-subs"><?php foreach ($tree['kids'][0] ?? [] as $child): $row=$tree['by'][$child]; ?><li><a class="cat" href="<?= $e($href($row['slug'])) ?>"><?= $iconHtml($row) ?><span class="cat__t"><?= $e($row['name']) ?></span></a></li><?php endforeach; ?></ul>
      </div>
      <details class="cp-directory"><summary>Все разделы списком</summary><?php $renderTree(0); ?></details>
    </section>
  <?php else: ?>
    <?php if ($kids): ?>
    <section class="cp-section" aria-label="Подкатегории"><ul class="cp-subs">
      <?php foreach ($kids as $child): $row=$tree['by'][$child]; ?><li><a class="cat" href="<?= $e($href($row['slug'])) ?>"><?= $iconHtml($row) ?><span class="cat__t"><?= $e($row['name']) ?></span></a></li><?php endforeach; ?>
    </ul></section>
    <?php elseif ($id && $category['parent_id']): ?>
    <section class="cp-leaf cp-section" aria-label="Другие подкатегории"><span class="cp-leaf__t">В этом разделе</span>
      <?php foreach ($tree['kids'][$category['parent_id']] ?? [] as $sibling): $row=$tree['by'][$sibling]; ?><a class="chip" href="<?= $e($href($row['slug'])) ?>"<?= $sibling === $id ? ' aria-current="page"' : '' ?>><?= $e($row['name']) ?></a><?php endforeach; ?>
    </section>
    <?php endif; ?>
    <div class="cp-lay">
      <aside class="cp-f" id="cpFilters" aria-label="Фильтры объявлений">
        <form method="get" action="<?= $e($href($slug)) ?>" id="cpFilter">
          <h2>Фильтры</h2>
          <fieldset><legend><label for="cpQuery">Название или описание</label></legend><input type="text" id="cpQuery" name="q" maxlength="120" value="<?= $e($f['q']) ?>" placeholder="Что ищем?"></fieldset>
          <fieldset><legend><label for="cpCity">Город</label></legend><select name="city_id" id="cpCity"><option value="">Вся Россия</option>
            <?php foreach ($cities as $city): ?><option value="<?= (int)$city['id'] ?>"<?= (int)$city['id'] === $f['city_id'] ? ' selected' : '' ?>><?= $e($city['name'].(!empty($city['region_name']) ? ' · '.$city['region_name'] : '')) ?></option><?php endforeach; ?>
          </select></fieldset>
          <fieldset><legend>Цена, ₽</legend><div class="cp-f__row"><input type="text" inputmode="numeric" pattern="[0-9]{0,12}" name="price_min" aria-label="Цена от" placeholder="От" value="<?= $e($f['price_min'] ?? '') ?>"><input type="text" inputmode="numeric" pattern="[0-9]{0,12}" name="price_max" aria-label="Цена до" placeholder="До" value="<?= $e($f['price_max'] ?? '') ?>"></div></fieldset>
          <fieldset><legend>Объявления</legend><label class="cp-ck"><input type="checkbox" name="photo" value="1"<?= $f['photo'] ? ' checked' : '' ?>> С фотографией</label></fieldset>
          <?php foreach ($dicts as $dictName=>$dict): ?>
          <fieldset><legend><?= $e($dict['title']) ?></legend><div class="cp-options">
            <?php foreach ($dict['items'] as $option): ?><label class="cp-ck"><input type="checkbox" name="filter[<?= $e($dictName) ?>][]" value="<?= $e($option['code']) ?>"<?= in_array($option['code'],$f['filter'][$dictName] ?? [],true) ? ' checked' : '' ?>><?= $e($option['n']) ?></label><?php endforeach; ?>
          </div></fieldset>
          <?php endforeach; ?>
          <div class="cp-f__go"><button class="btn btn--acc" type="submit">Применить фильтры</button><a class="btn" href="<?= $e($href($slug)) ?>">Сбросить</a></div>
        </form>
      </aside>
      <section class="cp-res" aria-label="Объявления">
        <div class="cp-bar"><h2>Объявления <span class="cp-bar__n"><?= number_format($total,0,',',' ') ?></span></h2>
          <button type="button" class="btn cp-ftog" aria-expanded="false" aria-controls="cpFilters" id="cpFilterToggle">Фильтры</button>
          <label class="cp-sort" for="cpSort">Сортировка <select name="sort" id="cpSort" form="cpFilter"><?php foreach (VsCategoryRead::SORTS as $value=>$label): ?><option value="<?= $e($value) ?>"<?= $f['sort'] === $value ? ' selected' : '' ?>><?= $e($label) ?></option><?php endforeach; ?></select></label>
          <button type="submit" form="cpFilter" class="btn cp-sort-apply">Применить</button>
        </div>
        <?php if (!$items): ?><div class="cp-404"><p>По выбранным условиям объявлений пока нет.</p><a class="btn" href="<?= $e($href($slug)) ?>">Сбросить фильтры</a></div>
        <?php else: ?><div class="cp-grid">
          <?php foreach ($items as $item): ?>
          <article class="cp-cell cp-live-card"><a href="<?= $e($base.'/ad/'.(int)$item['id'].'/') ?>">
            <?php if (!empty($photos[(int)$item['id']])): ?><img class="cp-live-photo" src="<?= $e($base.$photos[(int)$item['id']]) ?>" alt="" width="400" height="300" loading="lazy" decoding="async"><?php endif; ?>
            <div class="cp-card-copy"><h3><?= $e($item['title']) ?></h3><p class="cp-price"><?= $item['price'] !== null && (int)$item['price'] > 0 ? number_format((int)$item['price'],0,',',' ').' ₽' : 'Цена договорная' ?></p>
              <?php if (!empty($item['city_name'])): ?><p class="cp-card-meta"><?= $e($item['city_name']) ?></p><?php endif; ?>
              <p class="cp-card-meta"><?= $e($tree['by'][(int)$item['category_id']]['name'] ?? '') ?></p>
            </div>
          </a></article>
          <?php endforeach; ?>
        </div><?php endif; ?>
        <?php if ($pages > 1): ?><div class="cp-more"><p class="cp-more__n">Страница <?= $page ?> из <?= $pages ?></p><nav class="cp-pager" aria-label="Страницы объявлений">
          <?php if ($page > 1): ?><a class="btn" href="<?= $e(VsCategoryRead::pageUrl($slug,$f,$page-1,$base)) ?>" rel="prev">← Назад</a><?php endif; ?>
          <?php for ($p=max(1,$page-2);$p<=min($pages,$page+2);$p++): ?><a class="btn" href="<?= $e(VsCategoryRead::pageUrl($slug,$f,$p,$base)) ?>"<?= $p === $page ? ' aria-current="page"' : '' ?>><?= $p ?></a><?php endfor; ?>
          <?php if ($page < $pages): ?><a class="btn" href="<?= $e(VsCategoryRead::pageUrl($slug,$f,$page+1,$base)) ?>" rel="next">Вперёд →</a><?php endif; ?>
        </nav></div><?php endif; ?>
      </section>
    </div>
  <?php endif; ?>
  <script type="application/json" id="vsCategoryData"><?= json_encode($client,JSON_HEX_TAG|JSON_HEX_AMP|JSON_HEX_APOS|JSON_HEX_QUOT|JSON_INVALID_UTF8_SUBSTITUTE|JSON_THROW_ON_ERROR) ?></script>
</main>
