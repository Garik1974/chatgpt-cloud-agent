<?php
// ВикСейл / VikSale /shop/ — отправка заказа через службу доставки в кабинете продавца (26.10.2026, модуль «Логистика», проект §5).
// Два пути: сдать в пункт приёма службы или вызвать курьера службы. Ярлык — печать (в имитации — HTML со штрихкодом). Статусы отправки — ниже, на карте маршрута.
/** @var array $o заказ продавца (Seller::order) @var string $csrf */
use Shop\View;
use Shop\Logistics;
use Shop\Flags;
$c = Logistics::orderCarrier($o);
$ship = Logistics::shipment((int)$o['id']);
$title = Logistics::title((string)$c);
$mode = Logistics::mode((string)$c);
$caps = [];
try { $caps = Logistics::adapter((string)$c, $ship['mode'] ?? ($mode === 'off' ? 'sim' : $mode))->caps(); } catch (\Throwable) {}
$ch = Logistics::choice((int)$o['id']);
$act = '/shop/seller/orders/' . (int)$o['id'] . '/';
$canIntake = Flags::on('shop.logistics.intake') && !empty($caps['intake']);
$canDrop = Flags::on('shop.logistics.dropoff');
$active = $ship !== null && !in_array($ship['status'], ['cancelled', 'invalid'], true);
?>
<div class="lgship">
  <?php if (!$active): ?>
    <?php if ($mode === 'off'): ?><p class="sm">Служба <?= View::e($title) ?> сейчас не подключена. Напишите в поддержку площадки — подскажем, как отправить.</p>
    <?php elseif (!$o['assembled']): ?><p class="sm mut">После отметки «Собран» здесь появится оформление отправления <?= View::e($title) ?>.</p>
    <?php else: ?>
    <form method="post" action="<?= View::e($act) ?>" class="aform" data-lgship>
      <input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="lg_ship">
      <p class="sm">Служба: <b><?= View::e($title) ?></b> · покупатель выбрал <?= ($ch['to_type'] ?? 'door') === 'door' ? 'доставку до двери' : View::e(mb_strtolower(Logistics::TYPE_TEXT[$ch['to_type']] ?? 'пункт выдачи')) . ' <b>' . View::e((string)$ch['point_code']) . '</b> (' . View::e((string)$ch['to_city']) . ')' ?><?= $mode === 'sim' ? ' · <span class="lgpill sim">учебная имитация</span>' : '' ?></p>
      <div class="lgship-ways" role="radiogroup" aria-label="Как передать посылку службе">
        <?php if ($canDrop): $pts = Logistics::receptionPoints((string)$c, (string)($o['seller_city'] ?? '') ?: (string)\Shop\Db::val('SELECT COALESCE(NULLIF(s.wh_city, \'\'), c.city) FROM vs_biz_companies c LEFT JOIN vs_shop_seller_settings s ON s.company_id = c.id WHERE c.id = ?', [(int)$o['company_id']])); ?>
        <label class="lgship-way on"><span><input type="radio" name="handover" value="dropoff" checked> <b>Сдам в пункт приёма</b> <span class="q" tabindex="0" data-tip="Распечатайте ярлык, наклейте на коробку и отнесите в выбранный пункт службы. Пункты — только те, что принимают посылки.">?</span></span>
          <?php if ($pts === []): ?><span class="sm mut">В вашем городе нет пунктов приёма <?= View::e($title) ?>. Вызовите курьера службы.</span>
          <?php else: ?><select name="from_point" aria-label="Пункт приёма"><?php foreach ($pts as $p): ?><option value="<?= View::e($p['code']) ?>"><?= View::e($p['address'] . ' · ' . $p['hours'] . ' · ' . $p['code']) ?></option><?php endforeach; ?></select><?php endif; ?>
        </label>
        <?php endif; ?>
        <?php if ($canIntake): ?>
        <label class="lgship-way<?= $canDrop ? '' : ' on' ?>"><span><input type="radio" name="handover" value="courier"<?= $canDrop ? '' : ' checked' ?>> <b>Вызову курьера службы</b> <span class="q" tabindex="0" data-tip="Курьер <?= View::e($title) ?> заберёт посылку со склада из «Мой склад» в выбранный день и интервал. Ярлык всё равно нужен.">?</span></span>
          <span class="lgship-dims" style="grid-template-columns:1fr 1fr">
            <select name="intake_date" aria-label="День"><?php foreach (Logistics::intakeDays() as $d): ?><option value="<?= View::e($d) ?>"><?= View::e(View::dateLong(new DateTimeImmutable($d))) ?></option><?php endforeach; ?></select>
            <select name="intake_slot" aria-label="Время"><?php foreach (Logistics::INTAKE_SLOTS as $k => [$f, $t]): ?><option value="<?= View::e($k) ?>"><?= View::e($f . '–' . $t) ?></option><?php endforeach; ?></select>
          </span>
        </label>
        <?php elseif ($canDrop): ?>
        <p class="lgship-way sm mut"><?= View::e($title) ?> по нашему договору не забирает посылки курьером — только сдача в пункт приёма.</p>
        <?php endif; ?>
      </div>
      <details><summary class="sm">Вес и размеры коробки (если отличаются от карточек товара)</summary>
        <div class="lgship-dims"><label>Вес, г<input type="number" name="weight_g" min="50" max="30000" step="10" placeholder="авто"></label><label>Длина, см<input type="number" name="len" min="1" max="150" placeholder="авто"></label><label>Ширина, см<input type="number" name="wid" min="1" max="150" placeholder="авто"></label><label>Высота, см<input type="number" name="hgt" min="1" max="150" placeholder="авто"></label></div>
        <p class="sm mut">Если служба перевзвесит посылку и вес окажется больше, разницу удержат из выплаты (договор с продавцом).</p>
      </details>
      <div class="lgship-acts"><button class="btn btn-acc btn-lg" type="submit">Оформить отправление</button><span class="sm mut">Получатель и адрес передаются службе только для этой доставки (152-ФЗ).</span></div>
    </form>
    <script src="/shop/assets/logistics.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/logistics.js') ?>" defer></script>
    <?php endif; ?>
  <?php else: ?>
    <p>Отправление <b><?= View::e($title) ?></b>, трек <code class="trk"><?= View::e((string)$ship['track']) ?></code> · <?= View::e(Logistics::STATUSES[$ship['status']][1] ?? $ship['status']) ?><?= $ship['mode'] === 'sim' ? ' · <span class="lgpill sim">учебная имитация</span>' : '' ?></p>
    <div class="lgship-acts">
      <a class="btn" href="<?= View::e($act) ?>label/" target="_blank" rel="noopener">Печать ярлыка</a>
      <?php if ($ship['status'] === 'awaiting_handover' && $ship['handed_over_at'] !== null): /* итог продавцы/админка № 39: после отметки кнопка не показывается */ ?>
      <span class="sm">Посылка сдана в пункт <?= View::e(View::dateTimeRu((string)$ship['handed_over_at'])) ?> — ждём, когда служба подтвердит приём.</span>
      <?php elseif ($ship['status'] === 'awaiting_handover'): ?>
      <form method="post" action="<?= View::e($act) ?>" class="aform inline"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="lg_handed"><button class="btn btn-acc" type="submit">Посылка сдана в пункт</button></form>
      <span class="sm mut">Сдать до <?= View::e(View::dateLong(new DateTimeImmutable((string)$ship['handover_due']))) ?> · пункт <?= View::e((string)$ship['from_point']) ?></span>
      <?php elseif ($ship['status'] === 'courier_scheduled'): $it = $ship['intake_id'] ? \Shop\Db::row('SELECT intake_date, time_from, time_to FROM vs_shop_intakes WHERE id = ?', [(int)$ship['intake_id']]) : null; ?>
      <span class="sm">Курьер <?= View::e($title) ?> заберёт посылку<?= $it ? ' ' . View::e(View::dateLong(new DateTimeImmutable((string)$it['intake_date']))) . ', ' . View::e(substr((string)$it['time_from'], 0, 5) . '–' . substr((string)$it['time_to'], 0, 5)) : '' ?>. Подготовьте коробку с ярлыком.</span>
      <?php endif; ?>
      <?php if (in_array($ship['status'], ['registered', 'awaiting_handover', 'courier_scheduled'], true) && $ship['handed_over_at'] === null): ?>
      <form method="post" action="<?= View::e($act) ?>" class="aform inline" data-confirm="Отменить отправление <?= View::e((string)$ship['track']) ?>? Его можно будет оформить заново."><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="lg_cancel"><button class="btn btn-sm" type="submit">Отменить отправление</button></form>
      <?php endif; ?>
    </div>
  <?php endif; ?>
</div>
