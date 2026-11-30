/* ВикСейл · vs-dash-alerts.js · сжатая версия; исходник — «Исходники_для_правок» */
/* ВикСейл — пакет 62, раздел «Главное → Тревоги и уведомления» (модуль vs-dash-alerts.js для дашборда 59, 17.10.2026).
Подключается ПОСЛЕ vs-dash.min.js, регистрируется через VSDashPlugins (VSDash.screen/ui не переопределяет).
Данные — API /api/v7/admin/alerts (lib/alerts/VsAlerts.php). Текст карточки — тот же, что в письме (сервер собирает его одним шаблоном).
Видят: Владелец и Бухгалтер — всё; Администратор — только технику без денег (фильтрует сервер). Вывод — только textContent, без innerHTML и eval. */
(function () {
'use strict';
function plug(VD) {
if (!VD || !VD.ui || !(VD.registerScreen || VD.screen)) return;
var U = VD.ui, h = U.h, add = U.add, clear = U.clear, svg = U.svg, q = U.q, tabs = U.tabs, tile = U.tile, sw = U.sw, card = U.card, btn = U.btn,
field = U.field, input = U.input, select = U.select, pager = U.pager, loading = U.loading, errorBox = U.errorBox, dialog = U.dialog, req = U.req, qs = U.qs;
var D = document, root = D.querySelector('[data-vd-root]');
var toast = U.toast || VD.toast || function () {};
var API = (root && root.getAttribute('data-alerts-api')) || '/api/v7/admin/alerts';
var ROLE = VD.role || 'owner', DEMO = !!VD.demo, FIN = ROLE === 'owner' || ROLE === 'accountant';
var HELPA = (root && root.getAttribute('data-alerts-help')) || (DEMO ? 'help-alerts.html' : '/admin2/help/alerts.html');
var LV = { crash: 'Авария', alarm: 'Тревога', warn: 'Внимание', info: 'Инфо' };
var GR = { money: 'Деньги', keys: 'Ключи и реквизиты', login: 'Вход в админку', cred: 'Пароли, почты, роли', tech: 'Техника и боты', fraud: 'Подозрение на обман', law: 'Закон и жалобы', sys: 'Хостинг и сайт' };
var ST = { 'new': 'новое', seen: 'просмотрено', ack: 'разобрано' };
var HOW = { ok: 'принято', me: 'это я', fixed: 'исправлено', 'false': 'ложная тревога' };
var HT = {
al_sum: ['Тревоги и уведомления', 'Все события сторожей сайта в одной ленте: кто, что, когда, какой бот заметил и почему. Тот же текст приходит письмом Владельцу и Бухгалтеру.'],
al_lv: ['Уровни', 'Инфо — колокольчик и сводка 08:00/23:50. Внимание — письмо, не чаще 1 на одно событие за 15 минут. Тревога — письмо сразу всегда. Авария — письмо сразу, напоминание через 1 и 3 часа, пока не нажато «Принять».'],
al_feed: ['Лента событий', 'Свежие сверху. «Ждут решения» — новые и просмотренные, но не разобранные. Нажмите строку — откроется карточка с текстом письма и кнопками.'],
al_card: ['Карточка события', 'Тот же текст, что в письме. «Принять / Разобрано» — убрать из «ждут решения». «Всё в порядке, это я» — если изменение сделали вы. «Отменить изменение» ведёт туда, где отмена делается кодом из письма (только Владелец и Бухгалтер).'],
al_bots: ['Все боты', 'Бот-диспетчер — главный над всеми ботами. Каждую минуту сверяет каждого бота реестра с его расписанием: отчитался ли вовремя, без ошибок ли, какая доля запусков за сутки прошла успешно. Новый бот (например, SEO или сторож согласий) попадает под надзор сам, как только его внесли в реестр.'],
al_watch: ['Сторожа и хостинг', 'Бот-диспетчер каждую минуту проверяет, что каждый сторож отчитался вовремя. Молчит дольше нормы — авария «Сторож молчит» и просьба главному боту перезапустить. Здесь же место на хостинге, сертификат сайта и резервные копии.'],
al_sample: ['Пример письма', 'Как будет выглядеть письмо по любому событию: тема, текст, колокольчик и SMS. Данные выдуманные. «Отправить пробное себе» — письмо придёт только вам.'],
al_set: ['Настройки получателей', 'Письма Владельцу и Бухгалтеру выключить нельзя — это решение Владельца. Можно: письма Администраторам по технике, SMS как запасной канал. Сохранение — кодом из письма.'],
al_sms: ['SMS', 'Выключено по умолчанию. Если включить — SMS придёт при «Аварии» (или с «Тревоги»), а также всегда, когда письмо не ушло. Номера видны только маской.']
};
Object.keys(HT).forEach(function (k) { if (U.HINTS) U.HINTS[k] = HT[k]; });
function qa(k) { var b = q(k); b.setAttribute('data-help', HELPA); return b; }
if (!D.getElementById('vdaCss')) {
var css = D.createElement('style'); css.id = 'vdaCss';
css.textContent = '.vda-lv{display:inline-flex;align-items:center;gap:6px;padding:2px 10px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap;border:1px solid transparent}'
+ '.vda-lv--crash{background:#B3261E;color:#fff}.vda-lv--alarm{background:var(--bad-bg);color:var(--bad-tx);border-color:var(--bad)}'
+ '.vda-lv--warn{background:var(--wait-bg);color:var(--wait-tx)}.vda-lv--info{background:var(--off-bg);color:var(--off-tx)}'
+ '.vda-feed{display:flex;flex-direction:column;gap:8px}.vda-row{display:grid;grid-template-columns:118px 1fr auto;gap:10px 14px;align-items:center;width:100%;text-align:left;padding:12px 14px;border:1px solid var(--line);border-radius:12px;background:var(--s1);color:var(--tx);font:inherit;cursor:pointer;transition:box-shadow .15s,border-color .15s}'
+ '.vda-row--bot{cursor:default}.vda-row--bot:hover{box-shadow:none;border-color:var(--line)}.vda-row:hover,.vda-row:focus-visible{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc)}.vda-row.is-open{border-left:4px solid var(--bad)}'
+ '.vda-row__t{font-weight:600;line-height:1.35}.vda-row__s{color:var(--tx2);font-size:13px;margin-top:3px;line-height:1.4}.vda-row__m{color:var(--mute);font-size:12.5px;text-align:right;white-space:nowrap}'
+ '.vda-letter{background:var(--s0);border:1px solid var(--line);border-radius:12px;padding:14px 16px;overflow-wrap:anywhere}.vda-letter__s{font-weight:700;margin-bottom:10px;line-height:1.4}'
+ '.vda-letter pre{margin:0;white-space:pre-wrap;font:14px/1.55 inherit;font-family:inherit;color:var(--tx)}'
+ '.vda-acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.vda-kv{display:grid;grid-template-columns:max-content 1fr;gap:6px 14px;font-size:14px}.vda-kv b{color:var(--tx2);font-weight:600}'
+ '.vda-fl{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-bottom:12px}.vda-fl .vd-field{min-width:150px;flex:1 1 220px}.vda-fl .vd-sel{width:100%}'
+ '.vda-w{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}.vda-w__i{display:flex;justify-content:space-between;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--s1);font-size:14px}'
+ '.vd-swrow{flex-wrap:wrap}.vda-swdesc{flex:1 1 100%;display:flex;flex-direction:column;gap:2px;margin-top:6px;font-size:13px;color:var(--tx2);line-height:1.45}.vda-sms{font-family:inherit;background:var(--s2);border-radius:10px;padding:8px 12px;display:inline-block}'
+ '@media (max-width:640px){.vda-row{grid-template-columns:1fr;gap:6px}.vda-row__m{text-align:left;white-space:normal}.vda-kv{grid-template-columns:1fr}}';
D.head.appendChild(css);
}
function lv(l) { return h('span.vda-lv.vda-lv--' + (LV[l] ? l : 'info'), { text: LV[l] || l }); }
function get(a, p) { return req(API + '?action=' + encodeURIComponent(a) + (p ? '&' + qs(p) : '')); }
function post(a, body) {
return req(API + '?action=' + encodeURIComponent(a), { method: 'POST', body: body || {} }).catch(function (e) {
if (e.code !== 'CONFIRM_REQUIRED' || !U.codeDialog) throw e;
return new Promise(function (ok, no) { U.codeDialog('confirm', function () { post(a, body).then(ok, no); }); });
});
}
function fail(e) { toast(e && e.message ? e.message : 'Не получилось. Попробуйте ещё раз'); }
var S = { tab: 'feed', f: { level: '', grp: '', status: 'open', days: '7', page: 1 } };
function screen(box, opt) {
opt = opt || {};
var P = new URLSearchParams(location.search);
clear(box);
if (root && root.getAttribute('data-alerts-catalog-ready') === '0') {
box.appendChild(h('div.vd-note.vd-note--info', { role: 'status', 'data-alerts-unavailable': 'catalog', text: 'Раздел временно недоступен. Подключение мониторинга ещё не завершено.' }));
return;
}
if (['owner', 'accountant', 'admin'].indexOf(ROLE) < 0) { box.appendChild(h('div.vd-note.vd-note--info', { text: 'Раздел «Тревоги и уведомления» видят Владелец, Бухгалтер и Администратор.' })); return; }
var head = h('div.vd-tiles');
var tb = h('div');
var body = h('div');
var list = [['feed', 'Лента событий'], ['bots', 'Все боты'], ['watch', 'Сторожа и хостинг'], ['sample', 'Примеры писем']];
if (/^(feed|bots|watch|sample|set)$/.test(P.get('tab') || '')) S.tab = P.get('tab');
if (FIN) list.push(['set', 'Настройки получателей']);
add(box, [card('Тревоги и уведомления', [h('p.vd-tx2', { text: 'Каждое событие любого сторожа: что, кто, когда, какой бот заметил, причина и что уже сделано. Письмо приходит Владельцу и Бухгалтеру; сводка — в 08:00 и 23:50 МСК.' }), head], { q: 'al_sum' }), tb, body]);
var c = box.querySelector('.vd-card__h .vd-q'); if (c) c.setAttribute('data-help', HELPA);
tb.appendChild(tabs(list, S.tab, function (t) { S.tab = t; draw(); }, 'Разделы тревог'));
get('summary').then(function (j) {
var o = j.open || {};
add(head, [tile('Аварии ждут решения', String(o.crash || 0), 'письмо + напоминания', { tone: (o.crash ? 'bad' : 'ok'), go: function () { S.f.level = 'crash'; S.f.status = 'open'; S.tab = 'feed'; draw(); } }),
tile('Тревоги ждут решения', String(o.alarm || 0), 'письмо сразу', { tone: (o.alarm ? 'bad' : 'ok'), go: function () { S.f.level = 'alarm'; S.f.status = 'open'; S.tab = 'feed'; draw(); } }),
tile('Внимание', String(o.warn || 0), 'не разобрано', { tone: (o.warn ? 'wait' : 'ok'), go: function () { S.f.level = 'warn'; S.f.status = 'open'; S.tab = 'feed'; draw(); } }),
tile('Событий за сутки', String(j.today || 0), 'все уровни', { go: function () { S.f = { level: '', grp: '', status: '', days: '1', page: 1 }; S.tab = 'feed'; draw(); } })]);
}).catch(function () {});
function draw() {
[].forEach.call(tb.querySelectorAll('[role=tab]'), function (x) { x.setAttribute('aria-selected', x.getAttribute('data-tab') === S.tab ? 'true' : 'false'); });
clear(body);
if (S.tab === 'feed') feed(body); else if (S.tab === 'bots') bots(body); else if (S.tab === 'watch') watch(body); else if (S.tab === 'sample') sample(body); else settings(body);
}
draw();
var id = +(opt.id || P.get('id') || 0);
if (id > 0) openCard(id, P.get('do') || opt['do'] || '');
}
/* ---------- лента ---------- */
function feed(box) {
var f = S.f;
var sl = select([['', 'Все уровни'], ['crash', 'Авария'], ['alarm', 'Тревога'], ['warn', 'Внимание'], ['info', 'Инфо']], f.level, { 'aria-label': 'Уровень' });
var sg = select([['', 'Все группы']].concat(Object.keys(GR).filter(function (k) { return FIN || k === 'tech' || k === 'sys'; }).map(function (k) { return [k, GR[k]]; })), f.grp, { 'aria-label': 'Группа' });
var ss = select([['open', 'Ждут решения'], ['', 'Все'], ['done', 'Разобранные']], f.status, { 'aria-label': 'Состояние' });
var sd = select([['1', 'Сутки'], ['7', '7 дней'], ['30', '30 дней'], ['90', '90 дней'], ['365', 'Год']], f.days, { 'aria-label': 'Период' });
var out = h('div.vda-feed');
[sl, sg, ss, sd].forEach(function (s) { s.addEventListener('change', function () { f.level = sl.value; f.grp = sg.value; f.status = ss.value; f.days = sd.value; f.page = 1; load(); }); });
add(box, card('Лента событий', [h('div.vda-fl', null, [field('Уровень', sl, null, null), field('Группа', sg), field('Состояние', ss), field('Период', sd)]), out], { q: 'al_feed' }));
fixQ(box);
function load() {
loading(out);
get('list', { level: f.level, grp: f.grp, status: f.status, days: f.days, page: f.page }).then(function (j) {
clear(out);
if (!j.rows.length) { out.appendChild(h('p.vd-mute', { text: f.status === 'open' ? 'Нерешённых событий нет — всё спокойно.' : 'Событий за выбранный период нет.' })); return; }
j.rows.forEach(function (r) {
var b = h('button.vda-row' + (r.status !== 'ack' && (r.level === 'crash' || r.level === 'alarm') ? '.is-open' : ''), { type: 'button', 'aria-label': (LV[r.level] || '') + ': ' + r.title },
[h('div', null, [lv(r.level)]),
h('div', null, [h('div.vda-row__t', { text: r.title }), h('div.vda-row__s', { text: r.bot + ' · кто: ' + r.who + (r.did && r.did !== 'ничего — только сообщил' ? ' · сделано: ' + r.did : '') })]),
h('div.vda-row__m', null, [r.at, h('br'), (ST[r.status] || r.status) + (r.repeat ? ' · повторов ' + r.repeat : '') + (r.mail === 'failed' ? ' · письмо не ушло' : '')])]);
b.addEventListener('click', function () { openCard(r.id, ''); });
out.appendChild(b);
});
var pg = pager(j.page, j.pages, function (p) { f.page = p; load(); }); if (pg) out.appendChild(pg);
}).catch(function (e) { errorBox(out, e, load); });
}
load();
}
function fixQ(box) { [].forEach.call(box.querySelectorAll('.vd-q'), function (b) { if (HT[b.getAttribute('data-q')]) b.setAttribute('data-help', HELPA); }); }
/* ---------- карточка (тот же текст, что в письме) ---------- */
function openCard(id, act) {
var wrap = h('div.vd-stack'); loading(wrap);
var close = dialog('Событие № ' + id, wrap, [{ t: 'Закрыть' }]);
get('card', { id: id }).then(function (c) {
clear(wrap);
var p = c.parts || {};
var acts = h('div.vda-acts');
if (c.status !== 'ack' && c.can_ack) {
acts.appendChild(btn('Принять / Разобрано', function () { ack(c.id, 'ok'); }, '.vd-btn--main', 'check'));
if (!/^(tech|sys)$/.test(c.grp)) acts.appendChild(btn('Всё в порядке, это я', function () { ack(c.id, 'me'); }, '', 'users'));
acts.appendChild(btn('Ложная тревога', function () { ack(c.id, 'false'); }, '.vd-btn--ghost'));
}
if (c.can_undo && c.undo_link) acts.appendChild(btn('Отменить изменение', function () {
dialog('Отменить изменение', h('p', { text: 'Откроется раздел, где изменение отменяется кодом из письма. Отменить могут только Владелец и Бухгалтер; Администратор — только «Заморозить».' }),
[{ t: 'Назад' }, { t: 'Перейти', main: true, fn: function () { if (U.openLink) U.openLink(c.undo_link); else if (/^\/admin2?\//.test(c.undo_link)) location.href = c.undo_link; } }]);
}, '.vd-btn--bad', 'back'));
if (p.link && /^\/admin2?\//.test(p.link)) acts.appendChild(btn('Открыть раздел', function () { if (U.openLink) U.openLink(p.link); else location.href = p.link; }, '.vd-btn--ghost', 'ext'));
var sends = (c.sends || []).map(function (s) { return { mail: 'письмо', bell: 'колокольчик', sms: 'SMS', mailfail: 'письмо не ушло' }[s.ch] + ' → ' + ({ owner: 'Владелец', accountant: 'Бухгалтер', extra: 'Администратор', roles: 'по ролям', queue: 'очередь' }[s.to] || s.to) + ': ' + ({ sent: 'ушло', queued: 'в очереди', retry: 'повтор', fail: 'не ушло', capped: 'сдержано (буря)' }[s.state] || s.state) + ' · ' + s.at; });
add(wrap, [h('div', { style: 'display:flex;gap:8px;align-items:center;flex-wrap:wrap' }, [lv(c.level), h('span.vd-tx2', { text: (GR[c.grp] || '') + ' · ' + (ST[c.status] || c.status) + (c.ack ? ' (' + (HOW[c.ack.how] || '') + ', ' + c.ack.at + ')' : '') }), qa('al_card')]),
h('div.vda-letter', null, [h('div.vda-letter__s', { text: 'Тема: ' + c.letter.subject }), h('pre', { text: c.letter.text })]),
acts, sends.length ? h('p.vd-help', { text: 'Куда ушло: ' + sends.join('; ') }) : null]);
// Deep links open the card; acknowledgement requires an explicit button click.
if (act === 'undo' && c.can_undo) { var ub = acts.querySelector('.vd-btn--bad'); if (ub) ub.click(); }
}).catch(function (e) { errorBox(wrap, e); });
function ack(eid, how) {
post('ack', { id: eid, how: how, note: '' }).then(function () { toast(how === 'me' ? 'Отмечено: это вы' : 'Событие разобрано'); close(); if (VD.refreshBadges) VD.refreshBadges(); var c2 = D.getElementById('vdContent'); if (c2 && S.tab === 'feed') screen(c2, {}); }).catch(fail);
}
}
/* ---------- все боты: главный бот-администратор следит за каждым ---------- */
function bots(box) {
var out = h('div'); add(box, card('Все боты — надзор Бота-диспетчера', [out], { q: 'al_bots' })); fixQ(box); loading(out);
var LT = { on: 'работает', wait: 'ошибки — чинит главный бот', broken: 'молчит — авария', off: 'выключен' };
get('bots').then(function (j) {
clear(out);
var s = j.sum || {}, f = { q: '', only: '' };
var qi = input('', { placeholder: 'Найти бота', 'aria-label': 'Найти бота', type: 'search' });
var so = select([['', 'Все'], ['bad', 'Только с проблемой'], ['guard', 'Только сторожа и важные']], '', { 'aria-label': 'Какие боты' });
var list = h('div.vda-feed');
add(out, [h('div.vd-tiles', null, [tile('Всего ботов', String(s.total || 0), 'под надзором'), tile('Работают', String(s.on || 0), 'вовремя и без ошибок', { tone: 'ok' }),
tile('С проблемой', String(s.bad || 0), 'молчат или ошибаются', { tone: s.bad ? 'bad' : 'ok' }), tile('Выключены', String(s.off || 0), 'людьми или главным ботом', { tone: s.off ? 'wait' : 'ok' })]),
h('div.vda-fl', { style: 'margin-top:12px' }, [field('Поиск', qi), field('Показать', so)]), list,
h('p.vd-help', null, ['Лампочка: зелёная — работает; жёлтая — ошибки подряд, главный бот перезапускает; красная — молчит дольше нормы (письмо-авария); серая — выключен. ',
'Перезапуск, откат и журнал — в разделе ', h('a', { href: DEMO ? '#bots_main' : '/admin/bots.php', text: '«Главный бот, ключи, журнал» (реестр 56)' }), '.'])]);
function draw() {
clear(list);
var R = j.rows.filter(function (r) { return (!f.q || (r.name + ' ' + r.code).toLowerCase().indexOf(f.q) > -1) && (f.only !== 'bad' || r.lamp === 'wait' || r.lamp === 'broken') && (f.only !== 'guard' || r.guard); });
if (!R.length) { list.appendChild(h('p.vd-mute', { text: 'Ничего не найдено.' })); return; }
R.forEach(function (r) {
list.appendChild(h('div.vda-row.vda-row--bot' + (r.lamp === 'broken' ? '.is-open' : ''), null, [
h('div', null, [U.status ? U.status(r.lamp, LT[r.lamp]) : h('span', { text: LT[r.lamp] })]),
h('div', null, [h('div.vda-row__t', { text: r.name + (r.guard ? ' · сторож' : '') }), h('div.vda-row__s', { text: 'Пакет ' + r.pack + ' · ' + r.schedule + (r.err ? ' · последняя ошибка: ' + r.err : '') })]),
h('div.vda-row__m', null, ['успешно: ' + r.last_ok, h('br'), 'за сутки: ' + r.ok + ' из ' + r.runs + (r.bad ? ', ошибок ' + r.bad : '')])]));
});
}
qi.addEventListener('input', function () { f.q = qi.value.trim().toLowerCase(); draw(); });
so.addEventListener('change', function () { f.only = so.value; draw(); });
draw();
}).catch(function (e) { errorBox(out, e); });
}
/* ---------- сторожа и хостинг ---------- */
function watch(box) {
var out = h('div'); add(box, card('Сторожа и хостинг', [out], { q: 'al_watch' })); fixQ(box); loading(out);
var STW = { ok: ['on', 'отчитывается вовремя'], silent: ['broken', 'молчит — авария'], off: ['off', 'выключен'], absent: ['wait', 'не установлен'] };
get('watch').then(function (j) {
clear(out);
add(out, [h('div.vda-kv', null, [h('b', { text: 'Бот-диспетчер' }), h('span', { text: 'последний проход: ' + (j.pulse || '—') }),
h('b', { text: 'Место на хостинге' }), h('span', { text: j.disk || 'не проверено' }), h('b', { text: 'Сертификат сайта' }), h('span', { text: j.ssl ? 'до ' + j.ssl : 'не проверено' }),
h('b', { text: 'Резервная копия' }), h('span', { text: j.backup || 'не проверено' })]), h('h3', { text: 'Сторожа', style: 'margin:16px 0 8px;font-size:15px' })]);
var g = h('div.vda-w');
j.rows.forEach(function (r) { var s = STW[r.state] || ['off', r.state]; g.appendChild(h('div.vda-w__i', null, [h('span', { text: r.name }), U.status ? U.status(s[0], s[1]) : h('span', { text: s[1] })])); });
out.appendChild(g);
}).catch(function (e) { errorBox(out, e); });
}
/* ---------- примеры писем ---------- */
function sample(box) {
var out = h('div.vd-stack'), sel = select([['', 'Загружаем список…']], '', { 'aria-label': 'Событие' });
add(box, card('Примеры писем', [field('Событие', sel, 'Данные в примере выдуманные: ключи — маской, людей нет.'), out], { q: 'al_sample' })); fixQ(box);
get('catalog').then(function (j) {
clear(sel);
var order = ['crash', 'alarm', 'warn', 'info'];
j.items.sort(function (a, b) { return order.indexOf(a.l) - order.indexOf(b.l) || (a.g < b.g ? -1 : a.g > b.g ? 1 : 0); });
if (FIN) sel.appendChild(h('option', { value: 'report.money', text: 'Отчёт · Деньги за сутки (09:00, только Владельцу и Бухгалтеру)' }));
j.items.forEach(function (x) { sel.appendChild(h('option', { value: x.code, text: (LV[x.l] || '') + ' · ' + x.t.replace(/\{[a-z_]+\}/g, '…') + ' — ' + x.b })); });
sel.addEventListener('change', show); show();
}).catch(function (e) { errorBox(out, e); });
function show() {
loading(out);
get('sample', { code: sel.value }).then(function (s) {
clear(out);
add(out, [h('div.vda-letter', null, [h('div.vda-letter__s', { text: 'Тема: ' + s.subject }), h('pre', { text: s.text })]),
h('p', null, [h('b', { text: 'Колокольчик: ' }), s.bell]), h('p', null, [h('b', { text: 'SMS (если включено): ' }), h('span.vda-sms', { text: s.sms })]),
FIN ? h('div.vda-acts', null, [btn('Отправить пробное себе', function () { post('test', { code: sel.value }).then(function (r) { toast(r.ok ? 'Пробное письмо отправлено на ' + r.to : 'Почта сайта не приняла письмо — проверьте подключение'); }).catch(fail); }, '', 'mail')]) : null]);
}).catch(function (e) { errorBox(out, e); });
}
}
/* переключатель с понятным описанием: для чего, что при ВКЛ и при ВЫКЛ */
function swHelp(title, on, fn, why, onT, offT) {
var row = U.swRow(title, why, on, fn);
row.appendChild(h('div.vda-swdesc', null, [h('span', { text: onT }), h('span', { text: offT })]));
return row;
}
/* ---------- настройки (только Владелец и Бухгалтер) ---------- */
function settings(box) {
var out = h('div.vd-stack'); add(box, card('Настройки получателей и каналов', [out], { q: 'al_set' })); fixQ(box); loading(out);
get('settings').then(function (j) {
clear(out);
var adm = j.admin_mail, smsOn = j.sms_on, money = j.money_report !== false;
var rb = input(String(j.refund_big_rub != null ? j.refund_big_rub : 5000), { type: 'number', min: '0', max: '10000000', step: '500', inputmode: 'numeric', 'aria-label': 'Порог крупного возврата, рублей' });
var lvS = select([['crash', 'Только «Авария»'], ['alarm', '«Тревога» и «Авария»']], j.sms_level, { 'aria-label': 'Когда слать SMS' });
var phO = input('', { placeholder: j.sms_owner || '+7 ___ ___-__-__', inputmode: 'tel', 'aria-label': 'Телефон Владельца для SMS', maxlength: '18' });
var phA = input('', { placeholder: j.sms_accountant || '+7 ___ ___-__-__', inputmode: 'tel', 'aria-label': 'Телефон Бухгалтера для SMS', maxlength: '18' });
add(out, [h('div.vda-kv', null, [h('b', { text: 'Владелец' }), h('span', { text: j.owner + ' — все события от «Внимания», выключить нельзя' + (j.owner_duty ? '; копия на дежурную ' + j.owner_duty : '') }),
h('b', { text: 'Бухгалтер' }), h('span', { text: j.accountant + ' — все события от «Внимания», выключить нельзя' }),
h('b', { text: 'Администраторы' }), h('span', { text: (j.admins && j.admins.length ? j.admins.join(', ') : 'почта не задана') + ' — только техника, без денег' }),
h('b', { text: 'Сводка' }), h('span', { text: 'каждый день в ' + j.digest.join(' и ') + ' МСК — обоим, даже если всё спокойно' })]),
swHelp('Письма Администраторам по технике', adm, function (v) { adm = v; }, 'Для чего: Администратор быстрее чинит сломанное — боты, хостинг, почта сайта, службы не отвечают.', 'ВКЛ: при «Тревоге» и «Аварии» по технике письмо получает и Администратор (без денег и сумм).', 'ВЫКЛ: технику видят только Владелец и Бухгалтер; Администратор узнает из колокольчика.'),
swHelp('SMS как запасной канал', smsOn, function (v) { smsOn = v; }, 'Для чего: узнать о беде, даже если почта сайта сломалась или письмо попало в спам.', 'ВКЛ: SMS на телефоны ниже — при «Аварии» (или с «Тревоги», см. ниже) и ВСЕГДА, когда письмо не ушло. Платно: тариф SMS Манго.', 'ВЫКЛ (по умолчанию): только письма и колокольчик.'),
swHelp('Отчёт о деньгах за сутки (09:00 МСК)', money, function (v) { money = v; }, 'Для чего: вместо письма о каждом платеже — одно письмо «ВикСейл: деньги за ДД.ММ»: сколько поступило всего и по маршрутам (доска, магазин, доставка), платежи, возвраты, комиссии, сравнение со вчера.', 'ВКЛ (по умолчанию): письмо каждый день в 09:00 только Владельцу и Бухгалтеру.', 'ВЫКЛ: отчёта нет, цифры — только в «Финансах → Сводка». Тревоги по деньгам (сверка, не тот маршрут, крупный возврат) приходят в любом случае.'),
h('div.vda-fl', null, [field('Крупный возврат — тревога сразу, от ₽', rb, 'Для чего: заметить вывод денег через возвраты. Возврат на эту сумму и больше — письмо «Тревога» обоим сразу. 0 — не сообщать о крупных возвратах.')]),
h('div.vda-fl', null, [field('Когда слать SMS', lvS, 'Только «Авария» — SMS реже, только о стоящих делах. «Тревога» и «Авария» — SMS обо всём серьёзном (дороже).', 'al_sms'), field('Телефон Владельца', phO, j.sms_owner ? 'сейчас: ' + j.sms_owner : 'не задан'), field('Телефон Бухгалтера', phA, j.sms_accountant ? 'сейчас: ' + j.sms_accountant : 'не задан')]),
h('div.vda-acts', null, [btn('Сохранить', function () {
var b = { admin_mail: adm, sms_on: smsOn, sms_level: lvS.value, money_report: money, refund_big_rub: Math.max(0, parseInt(rb.value, 10) || 0) }; if (phO.value.trim()) b.sms_owner = phO.value.trim(); if (phA.value.trim()) b.sms_accountant = phA.value.trim();
post('settings_save', b).then(function () { toast('Сохранено. Владелец и Бухгалтер получили письмо об изменении'); settings(clear(box)); }).catch(fail);
}, '.vd-btn--main', 'check')]), h('p.vd-help', { text: 'Сохранение — кодом из письма. Каждое изменение — в журнале Владельца и письмом обоим.' })]);
fixQ(out);
}).catch(function (e) { errorBox(out, e); });
}
(VD.registerScreen || VD.screen)('alerts', screen);
}
if (window.VSDashPlugins && !Array.isArray(window.VSDashPlugins)) window.VSDashPlugins.push(plug);
else if (window.VSDash && window.VSDash.ui) plug(window.VSDash);
else (window.VSDashPlugins = window.VSDashPlugins || []).push(plug);
})();
