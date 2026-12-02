<?php
/**
 * ВикСейл «Бухгалтер» — СВОДКА. GET /api/v7/admin/acc/summary?from=YYYY-MM-DD&to=YYYY-MM-DD&seg=all|private|business[&format=xlsx|csv|pdf]
 * Только чтение учёта ТЗ v7 (vsAccSummary). Ничего не пишет, кроме журнала выгрузок.
 */
declare(strict_types=1);
require_once __DIR__ . '/_acc_lib.php';

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') vslErr(405, 'METHOD');
$me = vsAccAdmin(); vsAccNeed('view');
if (!vsAccFlag('enabled')) vslErr(404, 'NOT_AVAILABLE', 'Раздел выключен (accountant.enabled)');
$p = vsAccPeriod(); $seg = vsAccSeg();
$fmt = vslGet('format', ['json', 'xlsx', 'csv', 'pdf'], 'json');
vsAccRate($fmt === 'json' ? 'summary' : 'export', $fmt === 'json' ? 120 : 30, 600);
$s = vsAccSummary($p, $seg);
unset($s['_raw']);

if ($fmt === 'json') { $s['role'] = $me['role']; $s['flags'] = ['fees_note' => !$s['money']['fees_estimated'] ? '' : 'оценка по ставкам из настроек']; vslOk($s); }

vsAccNeed('export');
$segT = ['all' => 'все', 'private' => 'частные лица', 'business' => 'бизнес'][$seg];
$m = $s['money']; $c = $s['coins'];
$rows = [];
foreach ($m['groups'] as $g) $rows[] = ['Выручка: ' . $g['title'], $g['money'], (string)$g['count'], (string)$g['coins'], $g['coins_share'] . ' %'];
foreach ([['Поступило денег всего', $m['paid_in']], ['  в т. ч. оплаты услуг картой/СБП', $m['paid_in_orders']], ['  в т. ч. пополнения Кошелька', $m['paid_in_topups']],
          ['Возвраты на карту', $m['refunds_card']], ['Возвраты в Кошелёк', $m['refunds_wallet']], ['Комиссии эквайеров' . ($m['fees_estimated'] ? ' (оценка)' : ''), $m['fees']],
          ['Чистый приход', $m['net']], ['База УСН (поступило − возвраты на карту)', $m['usn_base']], ['УСН 6 % (справочно)', $m['usn6']],
          ['Выручка от рекламы', $m['ads']], ['Сбор 3 % с рекламы (оценка)', $m['fee3']]] as [$t, $v]) $rows[] = [$t, $v, '', '', ''];
foreach ($c['credited'] as $k) $rows[] = ['ВикКойны начислено: ' . $k['title'], '', '', (string)$k['amount'], ''];
foreach ([['ВикКойны списано (оплаты)', $c['spent']], ['ВикКойны сгорело', $c['expired']], ['ВикКойны отменено', $c['cancelled']], ['ВикКойны вернулись', $c['restored']],
          ['ВикКойны в обороте (сейчас)', $c['circulation']], ['ВикКойны на проверке (сейчас)', $c['review_now']]] as [$t, $v]) $rows[] = [$t, '', '', (string)$v, ''];
$rows[] = ['Доля оплат ВикКойнами (предел 50 %)', '', '', '', $c['share_pct'] . ' %'];
$head = ['Показатель', 'Сумма, ₽', 'Заказов', 'ВикКойны', 'Доля'];
$base = 'viksale_svodka_' . $p['from'] . '_' . $p['to'] . '_' . $seg;
vsAccLog('export_summary', $p['from'] . '..' . $p['to'], ['format' => $fmt, 'seg' => $seg]);
if ($fmt === 'csv') vsAccSendCsv($base, $head, $rows);
if ($fmt === 'xlsx') vsAccSendXlsx($base, 'Сводка', $head, $rows);
vsAccSendPdf($base, vsAccDoc('Сводка ВикСейл', 'Период ' . $p['from'] . ' — ' . $p['to'] . ' (МСК), профили: ' . $segT, $head, $rows,
    ['УСН 6 % и сбор 3 % — справочные оценки, не заменяют расчёт бухгалтера (взносы уменьшают налог; сбор 3 % считается за квартал).',
     'Комиссии эквайеров: ' . ($m['fees_estimated'] ? 'оценка по ставкам из настроек.' : 'по данным эквайеров.')]));
