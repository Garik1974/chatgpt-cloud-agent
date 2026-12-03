<?php
// ВикСейл / VikSale /shop/ — карта маршрута заказа (26.10.2026, модуль «Логистика», проект §7). Один шаблон для покупателя, «Где мой заказ», продавца и админки.
// Без внешних карт: города и шаги. Место — только город и пункт (публичные данные служб); для гостя (public) — только города.
/** @var array $rm результат Logistics::routeMap @var string $aud buyer|seller|admin|public */
use Shop\View;
$aud = $aud ?? 'buyer';
$fmt = static function (?string $dt, bool $time = true): string {
    if ($dt === null || $dt === '') return '';
    $d = new DateTimeImmutable($dt);
    return View::dateLong($d) . ($time && strlen($dt) > 10 && $d->format('H:i') !== '00:00' ? ', ' . $d->format('H:i') : '');
};
$cities = array_values(array_filter([$rm['from_city'], $rm['hub'], $rm['to_city']], fn($c) => $c !== null && $c !== ''));
$cities = array_values(array_unique($cities));
$passedLc = array_map('mb_strtolower', $rm['passed']);
$doneSteps = array_filter($rm['steps'], fn($s) => $s['state'] === 'done');
$lastCode = $doneSteps ? end($doneSteps)['code'] : '';
?>
<link rel="stylesheet" href="/shop/assets/logistics.css?v=<?= (int)@filemtime(__DIR__ . '/../assets/logistics.css') ?>">
<section class="rmap" aria-label="Карта маршрута заказа">
  <div class="rmap-head">
    <h2>Карта маршрута</h2>
    <span class="rmap-st"><?= View::e($rm['ship_id'] ? $rm['status_text'] : 'Отправление ещё не оформлено') ?></span>
  </div>
  <p class="sm mut" style="margin:2px 0 0"><?= View::e($rm['title']) ?><?php if ($rm['track'] !== '' && $aud !== 'public'): ?> · трек <code class="trk" data-copy="<?= View::e($rm['track']) ?>" title="Нажмите, чтобы скопировать"><?= View::e($rm['track']) ?></code><?php endif; ?><?php if ($rm['eta']['promised']): ?> · обещано к <?= View::e($fmt($rm['eta']['promised'], false)) ?><?php endif; ?></p>
  <?php if ($rm['sim']): ?><span class="rmap-sim" title="Службы ещё не подключены: шаги и трек — учебная имитация">Учебные данные (имитация)</span><?php endif; ?>
  <?php if (count($cities) > 1): ?>
  <div class="rmap-route" aria-label="Маршрут по городам">
    <?php foreach ($cities as $i => $c): $on = in_array(mb_strtolower($c), $passedLc, true); ?>
      <?php if ($i > 0): $prevOn = in_array(mb_strtolower($cities[$i - 1]), $passedLc, true); $fill = $on ? 100 : ($prevOn && in_array($lastCode, ['accepted', 'in_transit'], true) ? 50 : 0); ?><span class="rmap-line" aria-hidden="true"><i style="width:<?= $fill ?>%"></i></span><?php endif; ?>
      <span class="rmap-city<?= $on ? ' on' : '' ?>"><?= View::e($c) ?></span>
    <?php endforeach; ?>
  </div>
  <?php endif; ?>
  <ol class="rmap-steps">
    <?php foreach ($rm['steps'] as $s): $st = $s['state']; ?>
    <li class="<?= View::e($st) ?>">
      <span class="rmap-dot" aria-hidden="true"><?= $st === 'done' ? '✓' : ($st === 'late' ? '!' : '') ?></span>
      <span class="rmap-b">
        <b><?= View::e($s['title']) ?><span class="vh"> — <?= ['done' => 'выполнено', 'current' => 'сейчас', 'late' => 'опаздывает', 'skipped' => 'пропущено службой', 'planned' => 'по плану'][$st] ?? '' ?></span></b>
        <span class="rmap-meta">
          <?php if ($s['at']): ?><?= View::e($fmt($s['at'])) ?><?php elseif ($s['plan']): ?><span class="<?= $st === 'late' ? 'rmap-late' : '' ?>">план: <?= View::e($fmt($s['plan'], false)) ?><?= $st === 'late' ? ' — опаздывает' : '' ?></span><?php endif; ?>
          <?php if ($s['place']): ?> · <?= View::e($s['place']) ?><?php endif; ?>
          <?php if ($s['source'] !== 'план' && $s['at']): ?> · <?= View::e($s['source']) ?><?php endif; ?>
          <?php if ($aud === 'admin' && !empty($s['raw'])): ?> · <span class="rmap-raw"><?= View::e($s['raw']) ?></span><?php endif; ?>
        </span>
      </span>
    </li>
    <?php endforeach; ?>
  </ol>
  <?php foreach ($rm['alerts'] as $a): ?><p class="rmap-alert" role="status"><b><?= View::e($a['title']) ?></b> · <?= View::e($fmt($a['at'])) ?><?= $a['place'] ? ' · ' . View::e($a['place']) : '' ?><?= $aud === 'admin' ? ' · <span class="rmap-raw">' . View::e((string)$a['raw']) . '</span>' : '' ?></p><?php endforeach; ?>
  <?php if ($rm['to_pvz'] && $aud !== 'public' && $rm['point_address'] !== ''): ?><p class="rmap-foot">Пункт выдачи <?= View::e($rm['point_code']) ?>: <?= View::e($rm['to_city'] . ', ' . $rm['point_address']) ?><?= $rm['point_hours'] !== '' ? ' · ' . View::e($rm['point_hours']) : '' ?><?= $rm['storage_until'] ? ' · хранится до ' . View::e($fmt($rm['storage_until'], false)) : '' ?></p><?php endif; ?>
  <p class="rmap-foot">Склада и пунктов выдачи у ВикСейл / VikSale нет: посылку везёт <?= View::e($rm['title']) ?>, шаги приходят от службы<?= $rm['updated_at'] ? ' (последнее обновление ' . View::e($fmt($rm['updated_at'])) . ')' : '' ?>.<?php if ($aud === 'admin' && $rm['next_check']): ?> Следующая проверка: <?= View::e($fmt($rm['next_check'])) ?>.<?php endif; ?></p>
</section>
