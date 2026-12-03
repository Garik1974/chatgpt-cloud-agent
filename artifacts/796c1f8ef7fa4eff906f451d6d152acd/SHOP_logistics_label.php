<?php
// ВикСейл / VikSale /shop/ — ярлык отправления для печати (26.10.2026, модуль «Логистика»). Отдельная страница без шапки сайта, формат 100×150 мм.
// В имитации — учебный ярлык с пометкой «УЧЕБНЫЙ» и маской телефона. Настоящий ярлык службы (PDF) подключится вместе с её сервисом.
// Отдаётся только продавцу своего заказа и администратору (LogisticsControllers). Штрихкод — Code 128 своим кодом, без внешних сервисов.
/** @var array $l Logistics::labelData */
use Shop\View;
?><!doctype html>
<html lang="ru"><head><link rel="icon" href="/shop/assets/favicon.ico" sizes="any"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>Ярлык <?= View::e($l['track'] ?: $l['number']) ?> — ВикСейл / VikSale</title>
<style>
:root{color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#EEF1F4;color:#111;font:14px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
.bar{max-width:420px;margin:16px auto;padding:0 16px;display:flex;gap:8px;align-items:center;justify-content:space-between}
.bar button{min-height:40px;padding:8px 16px;border:0;border-radius:10px;background:#2E7D5B;color:#fff;font:inherit;cursor:pointer}
.lbl{position:relative;width:100mm;max-width:calc(100vw - 32px);min-height:150mm;margin:0 auto 24px;padding:5mm;background:#fff;border:1px solid #111;overflow:hidden}
.row{border-bottom:1px solid #111;padding:2mm 0}
.row:last-child{border-bottom:0}
.k{font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#333}
.big{font-size:20px;font-weight:700;letter-spacing:.02em}
.bc svg{display:block;width:100%;height:auto;max-height:22mm}
.bc2 svg{display:block;width:70%;height:auto;max-height:12mm}
.two{display:grid;grid-template-columns:1fr 1fr;gap:3mm}
.wm{position:absolute;inset:0;display:grid;place-items:center;pointer-events:none}
.wm span{transform:rotate(-30deg);font-size:46px;font-weight:800;color:rgba(200,0,0,.12);letter-spacing:.1em}
.sim{margin-top:2mm;font-size:11px;color:#8A2C14}
@media print{body{background:#fff}.bar{display:none}.lbl{margin:0;border:0;width:100mm;min-height:150mm}@page{size:100mm 150mm;margin:0}}
</style></head><body>
<div class="bar"><span>Ярлык отправления</span><button type="button" data-print>Печать</button></div>
<div class="lbl">
  <?php if ($l['sim']): ?><div class="wm" aria-hidden="true"><span>УЧЕБНЫЙ</span></div><?php endif; ?>
  <div class="row"><div class="k">Служба доставки</div><div class="big"><?= View::e($l['carrier']) ?></div></div>
  <div class="row bc"><?= $l['barcode'] /* SVG собран кодом, текст только ASCII */ ?><div class="big" style="font-size:16px"><?= View::e($l['track'] ?: 'трек появится позже') ?></div></div>
  <div class="row"><div class="k">Получатель</div><b><?= View::e($l['recipient']) ?></b>, <?= View::e($l['phone']) ?><br><div class="k" style="margin-top:1mm"><?= $l['to_type'] === 'door' ? 'Адрес доставки' : 'Пункт выдачи' ?></div><?= View::e($l['to']) ?></div>
  <div class="row"><div class="k">Отправитель (продавец ВикСейл / VikSale)</div><?= View::e($l['from']) ?><?php if ($l['handover'] === 'dropoff' && $l['from_point'] !== ''): ?><br><span class="k">Пункт приёма:</span> <?= View::e($l['from_point']) ?><?php elseif ($l['handover'] === 'courier'): ?><br><span class="k">Забор курьером службы</span><?php endif; ?></div>
  <div class="row two"><div><div class="k">Вес</div><?= number_format($l['weight'] / 1000, 2, ',', ' ') ?> кг</div><div><div class="k">Габариты · мест</div><?= View::e($l['dims']) ?> · <?= (int)$l['places'] ?></div></div>
  <div class="row bc2"><div class="k">Заказ</div><?= $l['barcode_order'] ?><b><?= View::e($l['number']) ?></b></div>
  <?php if ($l['sim']): ?><p class="sim">Учебный ярлык: служба ещё не подключена, отправление создано имитацией. Для настоящей отправки не годится.</p><?php endif; ?>
</div>
<script src="/shop/assets/logistics.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/logistics.js') ?>"></script>
</body></html>
