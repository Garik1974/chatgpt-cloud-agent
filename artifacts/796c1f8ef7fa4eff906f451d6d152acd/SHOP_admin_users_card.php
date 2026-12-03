<?php
// ВикСейл / VikSale /shop/ — админка: карточка пользователя — только просмотр + «глазами пользователя», «Написать», меры (Э35, 26.10.2026). Автор: агент Claude.
// Бухгалтер ($full = false) видит только финансовую часть: заказы и суммы, возвраты, споры, продажи и выплаты магазина. Без контактов, переписки, сеансов и мер.
/** @var array $c @var bool $full @var ?string $role @var array $me */
use Shop\View;
use Shop\Users;
use Shop\Adapters;
use Shop\Admin;
use Shop\Auth;
use Shop\Flags;
use Shop\Seller;
use Shop\Seo;
$csrf = Adapters::csrfToken();
$u = $c['u']; $st = $c['status']; $uid = (int)$u['id'];
$rub = fn($kop) => View::money(intdiv((int)$kop, 100));
$dt = fn($s) => $s ? date('d.m.Y H:i', strtotime((string)$s)) : '—';
$d = fn($s) => $s ? date('d.m.Y', strtotime((string)$s)) : '—';
$ost = \Shop\Admin::ORDER_STATUS;
$retSt = class_exists('Shop\\Returns') ? \Shop\Returns::STATUS : [];
$tkSt = class_exists('Shop\\Support') ? \Shop\Support::STATUS : [];
$modName = ['new' => 'новая', 'auto_ok' => 'бот: ок', 'auto_reject' => 'бот: отказ', 'manual' => 'на ручной проверке', 'approved' => 'одобрена', 'rejected' => 'отклонена'];
$salesOn = $st['sales_until'] && strtotime((string)$st['sales_until']) > time();
$canAct = $full && Flags::on('shop.users.measures') && !$c['deleted'];
$isAdminUser = Admin::can($u);
$who = fn(array $r) => trim((string)($r['admin_name'] ?? '')) !== '' ? (string)$r['admin_name'] : ((string)($r['admin_email'] ?? '') !== '' ? (string)$r['admin_email'] : ((string)($r['admin_phone'] ?? '') !== '' ? Auth::prettyPhone((string)$r['admin_phone']) : 'система'));
?>
<div class="shead"><h1 class="h1"><?= View::e(Users::displayName($u)) ?> <span class="mut">№ <?= $uid ?></span></h1><a class="link sm" href="/shop/admin/users/">← ко всем пользователям</a></div>
<p class="us-row">
  <?php if ($c['deleted']): ?><span class="us-tag">удалил аккаунт</span><?php endif; ?>
  <?php if ((int)$st['blocked']): ?><span class="us-tag red">аккаунт заблокирован с <?= View::e($dt($st['blocked_at'])) ?></span><?php endif; ?>
  <?php if ($salesOn): ?><span class="us-tag red">продажи приостановлены до <?= View::e($dt($st['sales_until'])) ?></span><?php endif; ?>
  <?php if ((int)$st['watch']): ?><span class="us-tag yel">особый контроль: <?= View::e(mb_substr((string)$st['watch_note'], 0, 80)) ?></span><?php endif; ?>
  <?php if ($isAdminUser): ?><span class="us-tag blu">администратор магазина</span><?php endif; ?>
  <?php if ($c['orders_sum']['n'] > 0): ?><span class="us-tag">покупатель</span><?php endif; ?>
  <?php if ($c['companies']): ?><span class="us-tag grn">продавец</span><?php endif; ?>
  <?php if (!empty($c['ad_clients'])): ?><span class="us-tag blu">рекламодатель</span><?php endif; ?>
</p>
<?php if (!$full): ?><div class="us-warn">Вы вошли как бухгалтер: видна только финансовая часть. Контакты, переписка, устройства и меры — у владельца и администратора.</div><?php endif; ?>

<div class="us-grid">
  <div class="us-box"><h2>Профиль</h2>
    <dl>
      <?php if ($full): ?>
      <dt>Телефон</dt><dd><?= View::e($u['phone'] !== '' && !$c['deleted'] ? Auth::prettyPhone($u['phone']) : 'не указан') ?></dd>
      <dt>Почта</dt><dd><?= View::e($u['email'] !== '' ? $u['email'] : 'не указана') ?></dd>
      <?php endif; ?>
      <dt>Регистрация</dt><dd><?= View::e($dt($u['created_at'])) ?><?php if ($full): ?> · <?= View::e($u['phone'] !== '' && !$c['deleted'] ? 'по телефону' : ($u['email'] !== '' ? 'по почте' : '—')) ?>, первое согласие: <?= View::e(Users::srcName($c['first_consent']['src'] ?? null)) ?><?php endif; ?></dd>
      <dt>Последний вход</dt><dd><?= View::e($dt($u['last_login_at'])) ?></dd>
      <dt>Заказы</dt><dd><?= (int)$c['orders_sum']['n'] ?> на <?= View::e($rub($c['orders_sum']['s'])) ?>, оплачено <?= View::e($rub($c['orders_sum']['paid'])) ?></dd>
      <?php if ($full): ?>
      <dt>Согласия</dt><dd><?= (int)$c['consents_n'] ?> записей · <a href="/shop/admin/consents/?s=u%3A<?= $uid ?>">журнал согласий</a></dd>
      <dt>Переписка</dt><dd><?php if (Flags::on('shop.gov.enabled') && Flags::on('shop.gov.feed')): ?><a href="/shop/admin/gov/feed/<?= $uid ?>/"><b>все переписки пользователя</b></a> (письма и СМС, сообщения администрации, обращения, заказы, вопросы, отзывы)<br><span class="sm"><?php endif; ?><a href="/shop/admin/archive/thread/?t=user%3A<?= $uid ?>">архив: письма и СМС</a> · <a href="/shop/admin/archive/thread/?t=admin%3Au<?= $uid ?>">архив: сообщения администрации</a><?php if (Flags::on('shop.gov.enabled') && Flags::on('shop.gov.feed')): ?></span><?php endif; ?></dd><?php /* Э39: строка ведёт в общую ленту переписок */ ?>
      <?php endif; ?>
    </dl>
  </div>
  <?php if ($full): ?>
  <div class="us-box"><h2>Действия</h2>
    <?php if (Flags::on('shop.users.view_as') && !$c['deleted'] && $uid !== (int)$me['id']): ?>
    <form method="post" action="/shop/admin/users/<?= $uid ?>/" class="us-form" id="view">
      <input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="view">
      <b>Посмотреть глазами пользователя <span class="q" tabindex="0" data-tip="Откроется кабинет пользователя так, как видит он, только для чтения: жёлтая плашка, любые изменения отклоняются сервером. Это не вход под ним: его сеанс не создаётся, «последний вход» не меняется, писем о входе нет. Причина обязательна (152-ФЗ: доступ к персональным данным только для цели) и пишется в журнал вместе с числом открытых страниц. Режим сам закончится через 30 минут.">?</span></b>
      <input type="text" name="reason" minlength="10" maxlength="500" required placeholder="Причина, например: проверка жалобы на продавца по обращению № 12" aria-label="Причина просмотра">
      <div class="us-row"><button class="btn" type="submit" name="where" value="buyer">Кабинет покупателя</button><?php if ($c['companies']): ?><button class="btn" type="submit" name="where" value="seller">Кабинет продавца</button><?php endif; ?></div>
    </form>
    <?php endif; ?>
    <?php if (Flags::on('shop.gov.enabled')): /* Э39: переписка и выгрузка по запросу органов — под «глазами пользователя» */ ?>
    <div class="us-row" style="margin:8px 0">
      <?php if (Flags::on('shop.gov.feed')): ?><a class="btn" href="/shop/admin/gov/feed/<?= $uid ?>/">Все переписки пользователя</a><?php endif; ?>
      <a class="btn" href="/shop/admin/gov/new/?uid=<?= $uid ?>">Скачать переписку / PDF для запроса органов</a>
    </div>
    <?php endif; ?>
    <p class="sm"><a href="#msgs">Написать пользователю ↓</a><?php if ($canAct): ?> · <a href="#measures">Меры ↓</a><?php endif; ?></p>
    <?php if ($c['views']): ?><p class="us-note">Последние просмотры: <?php foreach (array_slice($c['views'], 0, 3) as $v): ?><?= View::e($dt($v['started_at']) . ' — ' . $who($v) . ' («' . mb_substr((string)$v['reason'], 0, 60) . '», стр. ' . (int)$v['pages'] . ($v['denied'] ? ', отклонено изменений ' . (int)$v['denied'] : '') . ')') ?>; <?php endforeach; ?></p><?php endif; ?>
  </div>
  <?php endif; ?>
</div>

<?php if ($full): ?>
<details class="us-sec"<?= count($c['sessions']) <= 5 ? ' open' : '' ?>><summary>Устройства и сеансы (<?= count($c['sessions']) ?>)</summary>
  <?php if (!$c['sessions']): ?><p class="mut sm">Записей нет (учёт сеансов ведётся с 26.10).</p><?php else: ?>
  <div class="us-wrap"><table class="us-tbl"><thead><tr><th>Устройство</th><th>Город по IP</th><th>Начало</th><th>Последняя активность</th><th>Состояние</th></tr></thead><tbody>
  <?php foreach ($c['sessions'] as $s): ?><tr><td><?= View::e($s['ua_class']) ?></td><td><?= View::e($s['city'] !== '' ? $s['city'] : '—') ?></td><td class="sm"><?= View::e($dt($s['created_at'])) ?></td><td class="sm"><?= View::e($dt($s['last_seen'])) ?></td><td><?= $s['revoked_at'] ? '<span class="us-tag">завершён ' . View::e($dt($s['revoked_at'])) . '</span>' : '<span class="us-tag grn">активен</span>' ?></td></tr><?php endforeach; ?>
  </tbody></table></div><?php endif; ?>
</details>
<?php endif; ?>

<details class="us-sec" open><summary>Заказы (<?= count($c['orders']) ?>)</summary>
  <?php if (!$c['orders']): ?><p class="mut sm">Заказов нет.</p><?php else: ?>
  <div class="us-wrap"><table class="us-tbl"><thead><tr><th>Номер</th><th>Продавец</th><th>Статус</th><th>Оплата</th><th>Сумма</th><th>Дата</th></tr></thead><tbody>
  <?php foreach ($c['orders'] as $o): ?><tr><td><a href="/shop/admin/orders/<?= (int)$o['id'] ?>/"><?= View::e($o['number']) ?></a></td><td><?= View::e((string)$o['company']) ?></td><td><?= View::e($ost[$o['status']] ?? $o['status']) ?></td><td><?= View::e(Admin::PAY_STATUS[$o['pay_status']] ?? $o['pay_status']) ?></td><td><?= View::e($rub($o['total'])) ?></td><td class="sm"><?= View::e($d($o['created_at'])) ?></td></tr><?php endforeach; ?>
  </tbody></table></div><?php endif; ?>
</details>

<details class="us-sec"<?= $c['returns'] || $c['disputes'] ? ' open' : '' ?>><summary>Возвраты (<?= count($c['returns']) ?>) и споры (<?= count($c['disputes']) ?>)</summary>
  <?php if (!$c['returns'] && !$c['disputes']): ?><p class="mut sm">Нет.</p><?php else: ?>
  <div class="us-wrap"><table class="us-tbl"><thead><tr><th>Что</th><th>Заказ</th><th>Статус</th><th>Сумма</th><th>Дата</th></tr></thead><tbody>
  <?php foreach ($c['returns'] as $r): ?><tr><td>Возврат <?= View::e($r['number']) ?></td><td><?= View::e((string)$r['order_number']) ?></td><td><?= View::e($retSt[$r['status']] ?? $r['status']) ?></td><td><?= View::e($rub($r['refund_amount'])) ?></td><td class="sm"><?= View::e($d($r['created_at'])) ?></td></tr><?php endforeach; ?>
  <?php foreach ($c['disputes'] as $r): ?><tr><td><a href="/shop/admin/disputes/<?= (int)$r['id'] ?>/">Спор № <?= (int)$r['id'] ?></a></td><td>возврат № <?= (int)$r['return_id'] ?></td><td><?= View::e($r['status'] === 'open' ? 'открыт' : 'решён') ?></td><td><?= View::e($rub($r['amount'])) ?></td><td class="sm"><?= View::e($d($r['created_at'])) ?></td></tr><?php endforeach; ?>
  </tbody></table></div><?php endif; ?>
</details>

<?php if ($full): ?>
<details class="us-sec"<?= $c['tickets'] ? ' open' : '' ?>><summary>Обращения в поддержку (<?= count($c['tickets']) ?>)</summary>
  <?php if (!$c['tickets']): ?><p class="mut sm">Обращений нет.</p><?php else: ?>
  <div class="us-wrap"><table class="us-tbl"><thead><tr><th>№</th><th>Тема</th><th>Кому</th><th>Статус</th><th>Обновлено</th></tr></thead><tbody>
  <?php foreach ($c['tickets'] as $t): /* итог-код № 63: обращение продавцу (kind=seller) — переписка по заказу в «Архиве переписки», а не в «Обращениях» (там только поддержка) */ $tkHref = $t['kind'] === 'seller' ? '/shop/admin/archive/thread/?t=' . rawurlencode(!empty($t['order_id']) ? 'order:' . (int)$t['order_id'] : 'ticket:' . (int)$t['id']) : '/shop/admin/tickets/' . (int)$t['id'] . '/'; ?><tr><td><a href="<?= View::e($tkHref) ?>"><?= (int)$t['id'] ?></a></td><td><?= View::e($t['subject']) ?></td><td><?= $t['kind'] === 'seller' ? 'продавцу' : 'поддержке' ?></td><td><?= View::e($tkSt[$t['status']] ?? $t['status']) ?></td><td class="sm"><?= View::e($dt($t['updated_at'] ?? $t['created_at'])) ?></td></tr><?php endforeach; ?>
  </tbody></table></div><?php endif; ?>
</details>

<details class="us-sec"><summary>Отзывы (<?= count($c['reviews']) ?>) и вопросы (<?= count($c['questions']) ?>)<?= $c['review_complaints'] ? ' · жалоб на отзывы: ' . (int)$c['review_complaints'] : '' ?></summary>
  <?php if (!$c['reviews'] && !$c['questions']): ?><p class="mut sm">Нет.</p><?php else: ?>
  <div class="us-wrap"><table class="us-tbl"><thead><tr><th>Что</th><th>Товар</th><th>Текст</th><th>Статус</th><th>Дата</th></tr></thead><tbody>
  <?php foreach ($c['reviews'] as $r): ?><tr><td>Отзыв, <?= (int)$r['rating'] ?>★</td><td><?= View::e((string)$r['product']) ?></td><td class="sm"><?= View::e(mb_substr((string)$r['body'], 0, 160)) ?></td><td><?= View::e($r['status']) ?></td><td class="sm"><?= View::e($d($r['created_at'])) ?></td></tr><?php endforeach; ?>
  <?php foreach ($c['questions'] as $r): ?><tr><td>Вопрос</td><td><?= View::e((string)$r['product']) ?></td><td class="sm"><?= View::e(mb_substr((string)$r['body'], 0, 160)) ?></td><td><?= View::e($r['status']) ?></td><td class="sm"><?= View::e($d($r['created_at'])) ?></td></tr><?php endforeach; ?>
  </tbody></table></div><p class="sm"><a href="/shop/admin/reviews/">Все отзывы и вопросы →</a></p><?php endif; ?>
</details>

<details class="us-sec"><summary>Избранное (<?= count($c['favorites']) ?>) и адреса (<?= count($c['addresses']) ?>)</summary>
  <?php if ($c['favorites']): ?><p class="sm"><?php foreach ($c['favorites'] as $fv): ?><a href="/shop/tovar/<?= View::e(Seo::slug((string)$fv['name'])) ?>-<?= (int)$fv['product_id'] ?>/" target="_blank" rel="noopener"><?= View::e((string)$fv['name']) ?></a>; <?php endforeach; ?></p><?php endif; ?>
  <?php foreach ($c['addresses'] as $ad): ?><p class="sm"><?= $ad['kind'] === 'pickup' ? 'Пункт выдачи' : 'Курьер' ?>: <?= View::e($ad['city'] . ', ' . $ad['line']) ?><?= (int)$ad['is_default'] ? ' <span class="us-tag">основной</span>' : '' ?></p><?php endforeach; ?>
  <?php if (!$c['favorites'] && !$c['addresses']): ?><p class="mut sm">Пусто.</p><?php endif; ?>
</details>
<?php endif; ?>

<?php foreach ($c['companies'] as $co): $cid = (int)$co['id']; $sale = null; foreach ($c['sales'] as $x) if ((int)$x['company_id'] === $cid) $sale = $x; ?>
<h2 class="ah2">Магазин «<?= View::e($co['name']) ?>» <span class="sstat sstat-<?= View::e((string)$co['status']) ?>"><?= View::e(Seller::STATUS[$co['status']] ?? (string)$co['status']) ?></span></h2>
<div class="us-grid">
  <div class="us-box"><h3>Продажи и деньги</h3>
    <dl>
      <dt>Роль</dt><dd><?= View::e(Seller::ROLES[$co['role']] ?? $co['role']) ?> · ИНН <?= View::e($co['inn']) ?></dd>
      <dt>Заказов</dt><dd><?= (int)($sale['n'] ?? 0) ?> на <?= View::e($rub($sale['s'] ?? 0)) ?>, отменено <?= (int)($sale['cancelled'] ?? 0) ?>, возвратов <?= (int)($sale['returned'] ?? 0) ?></dd>
      <dt>Комиссия площадки</dt><dd><?= View::e($rub($sale['com'] ?? 0)) ?></dd>
      <dt>Выплаты</dt><dd><?php $pn = 0; foreach ($c['payouts'] as $p) if ((int)$p['company_id'] === $cid) { $pn++; echo View::e($d($p['created_at']) . ': ' . $rub($p['amount']) . ' — ' . (Admin::PAYOUT_STATUS[$p['status']] ?? $p['status'])) . '<br>'; } if (!$pn) echo 'нет'; ?></dd>
    </dl>
    <p class="sm"><a href="/shop/admin/sellers/<?= $cid ?>/">Карточка продавца</a> · <a href="/shop/admin/orders/?company=<?= $cid ?>">заказы</a> · <a href="/shop/admin/money/sellers/<?= $cid ?>/">бухгалтерия продавца</a> · <a href="/shop/admin/disputes/">споры</a> <span class="q" tabindex="0" data-tip="Удержания, заморозка выплат и решения по деньгам продавца — только в «Бухгалтерии» и «Спорах по возвратам». Здесь второго учёта нет, только просмотр и ссылки.">?</span></p>
  </div>
  <div class="us-box"><h3>Претензии к товарам</h3>
    <dl>
      <dt>Возвраты</dt><dd><?php $rn = 0; foreach ($c['seller_returns'] as $r) if ((int)$r['company_id'] === $cid) { $rn++; } echo $rn; ?> (последние 20)</dd>
      <dt>Споры</dt><dd><?php $dn = 0; foreach ($c['seller_disputes'] as $r) if ((int)$r['company_id'] === $cid) { $dn++; echo '<a href="/shop/admin/disputes/' . (int)$r['id'] . '/">№ ' . (int)$r['id'] . '</a> '; } if (!$dn) echo 'нет'; ?></dd>
      <?php if ($full): ?><dt>Отзывы 1–2★</dt><dd><?= count($c['bad_reviews']) ?></dd><?php endif; ?>
    </dl>
    <?php if ($full && $c['bad_reviews']): ?><ul class="sm"><?php foreach (array_slice($c['bad_reviews'], 0, 5) as $r): ?><li><?= (int)$r['rating'] ?>★ «<?= View::e(mb_substr((string)$r['body'], 0, 120)) ?>» — <?= View::e((string)$r['product']) ?></li><?php endforeach; ?></ul><?php endif; ?>
  </div>
</div>
<?php endforeach; ?>

<?php if ($full && $c['companies']): ?>
<details class="us-sec" open><summary>Товары продавца (<?= count($c['products']) ?>) — статусы модерации</summary>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/" id="products_off">
  <input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="products_off">
  <div class="us-wrap"><table class="us-tbl"><thead><tr><?php if ($canAct): ?><th><span class="sr-only">Выбрать</span></th><?php endif; ?><th>№</th><th>Товар</th><th>Цена</th><th>Остаток</th><th>Модерация</th><th>Витрина</th><th></th></tr></thead><tbody>
  <?php foreach ($c['products'] as $p): ?><tr>
    <?php if ($canAct): ?><td><input type="checkbox" name="ids[]" value="<?= (int)$p['id'] ?>" aria-label="Выбрать товар № <?= (int)$p['id'] ?>"></td><?php endif; ?>
    <td><?= (int)$p['id'] ?></td><td><a href="/shop/tovar/<?= View::e(Seo::slug((string)$p['name'])) ?>-<?= (int)$p['id'] ?>/" target="_blank" rel="noopener"><?= View::e($p['name']) ?></a><?= (string)$p['mod_reason'] !== '' ? '<br><span class="sm mut">' . View::e(mb_substr((string)$p['mod_reason'], 0, 100)) . '</span>' : '' ?></td>
    <td><?= View::e(View::money((int)$p['price'])) ?></td><td><?= (int)$p['stock'] ?></td>
    <td><span class="us-tag<?= in_array($p['mod_status'], ['rejected', 'auto_reject'], true) ? ' red' : ($p['mod_status'] === 'manual' ? ' yel' : '') ?>"><?= View::e($modName[$p['mod_status']] ?? $p['mod_status']) ?></span></td>
    <td><?= $p['seo_state'] === 'live' ? 'на витрине' : 'снят' ?></td>
    <td><?php if ($canAct): ?><button class="btn btn-sm" type="submit" form="snap-<?= (int)$p['id'] ?>" title="Снять копию страницы в архив">В архив</button><?php endif; ?></td>
  </tr><?php endforeach; ?>
  </tbody></table></div>
  <?php if ($canAct && $c['products']): ?>
  <div class="us-row" style="margin-top:8px"><input type="text" name="reason" minlength="10" maxlength="1000" placeholder="Причина снятия (обязательно, продавец увидит)" aria-label="Причина снятия с продажи" style="flex:1 1 260px"><button class="btn danger" type="submit" data-confirm="Снять отмеченные товары с продажи через модерацию?">Снять отмеченные с продажи</button></div>
  <?php endif; ?>
  </form>
  <?php if ($canAct): foreach ($c['products'] as $p): ?><form method="post" action="/shop/admin/users/<?= $uid ?>/" id="snap-<?= (int)$p['id'] ?>" hidden><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="snapshot"><input type="hidden" name="product_id" value="<?= (int)$p['id'] ?>"><input type="hidden" name="reason" value="Доказательства: копия карточки товара по решению администрации"></form><?php endforeach; endif; ?>
</details>
<details class="us-sec"><summary>История модерации</summary>
  <?php if (!$c['mod_history'] && !$c['seller_log']): ?><p class="mut sm">Записей нет.</p><?php endif; ?>
  <?php foreach ($c['seller_log'] as $l): ?><p class="sm"><?= View::e($dt($l['created_at'])) ?> — <?= View::e($l['action']) ?> <?= View::e((string)$l['note']) ?></p><?php endforeach; ?>
  <?php foreach ($c['mod_history'] as $l): ?><p class="sm"><?= View::e($dt($l['ts'])) ?> — бот <?= View::e($l['bot']) ?>: <?= View::e($l['verdict']) ?> · <?= View::e((string)$l['name']) ?> <?= View::e((string)$l['reason']) ?></p><?php endforeach; ?>
</details>
<?php endif; ?>

<?php if ($full && !empty($c['ad_clients'])): ?>
<details class="us-sec" open><summary>Рекламодатель: кампании (<?= count($c['campaigns']) ?>)</summary>
  <?php foreach ($c['ad_clients'] as $ac): ?><p class="sm"><a href="/shop/admin/ads/clients/<?= (int)$ac['id'] ?>/"><?= View::e($ac['name']) ?></a> · ИНН <?= View::e((string)$ac['inn']) ?> · <?= View::e($ac['status']) ?></p><?php endforeach; ?>
  <?php if ($c['campaigns']): ?><div class="us-wrap"><table class="us-tbl"><thead><tr><th>№</th><th>Название</th><th>Место</th><th>Статус</th><th>Период</th><th>erid</th></tr></thead><tbody>
  <?php foreach ($c['campaigns'] as $k): ?><tr><td><a href="/shop/admin/ads/campaigns/<?= (int)$k['id'] ?>/"><?= (int)$k['id'] ?></a></td><td><?= View::e($k['title']) ?></td><td><?= View::e($k['place_code']) ?></td><td><?= View::e($k['status']) ?></td><td class="sm"><?= View::e($d($k['period_from']) . ' – ' . $d($k['period_to'])) ?></td><td class="sm"><?= View::e((string)$k['erid']) ?></td></tr><?php endforeach; ?>
  </tbody></table></div><?php else: ?><p class="mut sm">Кампаний нет.</p><?php endif; ?>
</details>
<?php endif; ?>

<?php if ($full): ?>
<h2 class="ah2" id="msgs">Переписка с администрацией <span class="q" tabindex="0" data-tip="Служебные сообщения от администрации (не реклама). Пользователь видит их в центре уведомлений и в разделе кабинета «Сообщения администрации», там же отвечает. Каждое сообщение и ответ — в архиве переписки (нить admin:u<?= $uid ?>). Письмо и СМС — по галочкам, если включены выключатели; на локальном сервере наружу ничего не уходит.">?</span>
<?php if (Flags::on('shop.gov.enabled')): /* Э39: выписка только этой нити, причина обязательна */ ?><details class="us-quick"><summary>Скачать эту переписку (PDF)</summary><form method="post" action="/shop/admin/gov/thread/" target="_blank"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="uid" value="<?= $uid ?>"><input type="hidden" name="t" value="admin:u<?= $uid ?>"><input type="text" name="reason" minlength="10" maxlength="500" required placeholder="Причина: например, жалоба пользователя № …" aria-label="Причина выписки"><button class="btn btn-sm" type="submit">Открыть печатную форму</button></form></details><?php endif; ?></h2>
<div class="us-thread">
  <?php if (!$c['msgs']): ?><p class="mut sm">Сообщений пока нет.</p><?php endif; ?>
  <?php foreach ($c['msgs'] as $m): ?>
  <div class="us-msg <?= $m['from_kind'] === 'admin' ? 'adm' : 'usr' ?>">
    <div class="meta"><?= $m['from_kind'] === 'admin' ? 'Администрация' . ($m['admin_name'] ? ' (' . View::e($m['admin_name']) . ')' : '') . ' · ' . View::e($m['subject']) . ' · каналы: ' . View::e($m['channels']) . ($m['read_at'] ? ' · прочитано ' . View::e($dt($m['read_at'])) : ' · не прочитано') : 'Ответ пользователя' ?> · <?= View::e($dt($m['created_at'])) ?></div>
    <div class="body"><?= View::e($m['body']) ?></div>
  </div>
  <?php endforeach; ?>
</div>
<?php if (Flags::on('shop.users.message') && !$c['deleted']): ?>
<form method="post" action="/shop/admin/users/<?= $uid ?>/" class="us-form" id="message">
  <input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="message">
  <b>Написать пользователю</b>
  <label class="sm">Шаблон <select name="tpl" data-tpl>
    <?php foreach (Users::TEMPLATES as $k => [$tn, $ts, $tb]): ?><option value="<?= $k ?>" data-subject="<?= View::e($ts) ?>" data-body="<?= View::e(str_replace('{name}', trim($u['name']) !== '' ? 'Здравствуйте, ' . trim($u['name']) . '!' : 'Здравствуйте!', $tb)) ?>"<?= $k === 'free' ? ' selected' : '' ?>><?= View::e($tn) ?></option><?php endforeach; ?>
  </select></label>
  <input type="text" name="subject" maxlength="160" placeholder="Тема" aria-label="Тема сообщения" value="Сообщение от администрации">
  <textarea name="body" maxlength="4000" required aria-label="Текст сообщения"><?= View::e(trim($u['name']) !== '' ? 'Здравствуйте, ' . trim($u['name']) . '!' : 'Здравствуйте!') ?>&#10;&#10;&#10;&#10;Администрация ВикСейл / VikSale</textarea>
  <div class="us-row sm">
    <label><input type="checkbox" name="mail" value="1"<?= Flags::on('shop.users.message_mail') && $u['email'] !== '' ? '' : ' disabled' ?>> копия письмом<?= $u['email'] === '' ? ' (почты нет)' : '' ?></label>
    <label><input type="checkbox" name="sms" value="1"<?= Flags::on('shop.users.message_sms') && $u['phone'] !== '' ? '' : ' disabled' ?>> уведомление по СМС<?= !Flags::on('shop.users.message_sms') ? ' (выключено)' : '' ?></label>
  </div>
  <p class="us-note">Служебное сообщение, не реклама: без скидок и предложений товаров (38-ФЗ). Поля в [квадратных скобках] из шаблона нужно заполнить — иначе отправка не пройдёт.</p>
  <div><button class="btn btn-acc" type="submit">Отправить</button></div>
</form>
<?php endif; ?>
<?php endif; ?>

<?php if ($canAct): ?>
<h2 class="ah2" id="measures">Меры <span class="q" tabindex="0" data-tip="Каждая мера — только с причиной и записью в журнал (раздел «Журнал» и история ниже). Блокировка аккаунта завершает все сеансы и запрещает выдачу кода входа. Приостановка продаж — через блокировку магазина в «Продавцах»: товары уходят с витрины и возвращаются сами по сроку. Снятие товаров — через модерацию карточек: продавец видит причину. Деньги продавца — только в «Бухгалтерии» и «Спорах».">?</span></h2>
<?php if ($isAdminUser): ?><div class="us-warn">Это администратор магазина: блокировка и приостановка продаж здесь недоступны.</div><?php endif; ?>
<details class="us-reg"><summary><b>Регламент: запрещённые товары (наркотики, оружие, подделки)</b></summary>
  <ol>
    <li>Сохранить доказательства: в списке товаров кнопка «В архив» или ниже «Снять копию всех товаров» — копия страницы уходит в архив переписки под запрет на уничтожение.</li>
    <li>Снять товары с продажи (отметить в списке → «Снять отмеченные») и приостановить продажи магазина.</li>
    <li>Заблокировать аккаунт, если нарушение грубое или повторное. Поставить «на особый контроль» связанные аккаунты.</li>
    <li>При признаках преступления сообщение в полицию направляет владелец площадки лично (по месту регистрации ИП или через сайт МВД). Система и сотрудники ничего никуда автоматически не отправляют. Запрос полиции потом оформляется в «Архив переписки → Запросы госорганов».</li>
    <li>Деньги продавца не трогать здесь: удержание выплаты — только в «Бухгалтерии», решения по возвратам — в «Спорах».</li>
  </ol>
</details>
<div class="us-acts">
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="warning">
    <b>Предупреждение</b><textarea name="reason" minlength="10" maxlength="1000" required placeholder="Что нарушено (пользователь получит это в сообщении)" aria-label="Причина предупреждения"></textarea>
    <label class="sm"><input type="checkbox" name="mail" value="1"> копия письмом</label>
    <button class="btn" type="submit">Вынести предупреждение</button></form>

  <?php if ($c['companies'] && !$isAdminUser): ?>
  <?php if ($salesOn): ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="sales_unblock"><input type="hidden" name="company_id" value="<?= (int)$st['sales_company'] ?>">
    <b>Продажи приостановлены до <?= View::e($dt($st['sales_until'])) ?></b><input type="text" name="reason" minlength="5" maxlength="1000" required placeholder="Почему возобновить раньше срока" aria-label="Причина возобновления">
    <button class="btn" type="submit">Возобновить продажи</button></form>
  <?php else: ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="sales_block">
    <b>Временно приостановить продажи</b>
    <select name="company_id" aria-label="Магазин"><?php foreach ($c['companies'] as $co): ?><option value="<?= (int)$co['id'] ?>"><?= View::e($co['name']) ?></option><?php endforeach; ?></select>
    <select name="days" aria-label="Срок"><option value="1">1 день</option><option value="3">3 дня</option><option value="7" selected>7 дней</option><option value="14">14 дней</option><option value="30">30 дней</option></select>
    <textarea name="reason" minlength="10" maxlength="1000" required placeholder="Причина (продавец увидит в кабинете)" aria-label="Причина приостановки"></textarea>
    <button class="btn danger" type="submit" data-confirm="Приостановить продажи магазина? Товары уйдут с витрины до конца срока.">Приостановить</button></form>
  <?php endif; ?>
  <?php endif; ?>

  <?php if (!$isAdminUser): ?>
  <?php if ((int)$st['blocked']): ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="unblock">
    <b>Аккаунт заблокирован</b><span class="sm mut">Причина: <?= View::e((string)$st['blocked_reason']) ?></span><input type="text" name="reason" minlength="5" maxlength="1000" required placeholder="Почему разблокировать" aria-label="Причина разблокировки">
    <button class="btn" type="submit">Разблокировать</button></form>
  <?php else: ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="block">
    <b>Заблокировать аккаунт</b><textarea name="reason" minlength="10" maxlength="1000" required placeholder="Причина (в журнал)" aria-label="Причина блокировки"></textarea>
    <?php $ownCo = array_filter($c['companies'], fn($co) => ($co['role'] ?? '') === 'owner'); if ($ownCo): /* итог продавцы/админка № 30 */ ?>
    <label class="radio sm"><input type="checkbox" name="stop_sales" value="1" checked> <span>Остановить и продажи его магазинов (<?= View::e(implode(', ', array_map(fn($co) => '«' . $co['name'] . '»', $ownCo))) ?>): товары уйдут с витрины, пока магазин не разблокируют в «Продавцах»</span></label>
    <?php endif; ?>
    <button class="btn danger" type="submit" data-confirm="Заблокировать аккаунт? Все его сеансы будут завершены, войти он не сможет.">Заблокировать</button></form>
  <?php endif; ?>
  <?php endif; ?>

  <?php if ((int)$st['watch']): ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="unwatch">
    <b>На особом контроле</b><span class="sm mut"><?= View::e((string)$st['watch_note']) ?></span><input type="text" name="reason" minlength="5" maxlength="1000" required placeholder="Почему снять" aria-label="Причина снятия контроля">
    <button class="btn" type="submit">Снять с контроля</button></form>
  <?php else: ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="watch">
    <b>На особый контроль</b><textarea name="reason" minlength="10" maxlength="500" required placeholder="Что проверять модераторам" aria-label="Пометка для модераторов"></textarea>
    <button class="btn" type="submit">Поставить на контроль</button></form>
  <?php endif; ?>

  <?php if ($c['companies']): ?>
  <form method="post" action="/shop/admin/users/<?= $uid ?>/"><input type="hidden" name="csrf" value="<?= View::e($csrf) ?>"><input type="hidden" name="act" value="snapshot"><input type="hidden" name="product_id" value="0">
    <b>Снять копию страниц в архив</b><textarea name="reason" minlength="10" maxlength="1000" required placeholder="Зачем: например, подозрение на продажу запрещённого товара" aria-label="Причина копии"></textarea>
    <button class="btn" type="submit">Снять копию всех товаров</button></form>
  <?php endif; ?>
</div>

<details class="us-sec" open><summary>Журнал мер (<?= count($c['measures']) ?>)</summary>
  <?php if (!$c['measures']): ?><p class="mut sm">Мер не было.</p><?php else: ?>
  <div class="us-wrap"><table class="us-tbl"><thead><tr><th>Когда</th><th>Мера</th><th>Причина</th><th>Срок</th><th>Кто</th></tr></thead><tbody>
  <?php foreach ($c['measures'] as $m): ?><tr><td class="sm"><?= View::e($dt($m['created_at'])) ?></td><td><?= View::e(Users::MEASURES[$m['kind']] ?? $m['kind']) ?></td><td class="sm"><?= View::e(mb_substr((string)$m['reason'], 0, 300)) ?></td><td class="sm"><?= View::e($m['until_at'] ? $dt($m['until_at']) : '—') ?></td><td class="sm"><?= View::e($who($m)) ?></td></tr><?php endforeach; ?>
  </tbody></table></div><?php endif; ?>
</details>
<?php endif; ?>
<script src="/shop/assets/users.js?v=<?= (int)@filemtime(__DIR__ . '/../assets/users.js') ?>" defer></script>
