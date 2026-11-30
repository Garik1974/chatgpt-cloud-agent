/* ВикСейл — пакет 64, раздел «Модерация → Значки: собственник и компании» (модуль vs-dash-owner.js для дашборда 59, 17.10.2026).
   Подключается ПОСЛЕ vs-dash.min.js, регистрируется через VSDashPlugins (VSDash.screen/ui не переопределяет).
   Данные — API /api/v7/admin/owner (api/v7/admin-owner.php). Денег в разделе нет (сумм нет). Вывод — только textContent (без innerHTML и eval).
   Смотрят: Владелец, Администратор, Модератор (очередь, решения, база авто), Бухгалтер (только «Компании»: выписка банка).
   Меняют выключатели: Владелец и Администратор; ключ распознавания и платные/автоматические выключатели — только Владелец по коду из письма. */
(function () {
  'use strict';
  function plug(VD) {
  if (!VD || !VD.ui || !(VD.registerScreen || VD.screen)) return;
  var U = VD.ui, h = U.h, add = U.add, clear = U.clear, q = U.q, tabs = U.tabs, tile = U.tile, card = U.card, btn = U.btn, field = U.field, input = U.input,
    select = U.select, pager = U.pager, loading = U.loading, errorBox = U.errorBox, dialog = U.dialog, req = U.req, qs = U.qs, table = U.table;
  var D = document, root = D.querySelector('[data-vd-root]');
  var toast = U.toast || VD.toast || function () {};
  var API = (root && root.getAttribute('data-owner-api')) || '/api/v7/admin/owner';
  var ROLE = VD.role || 'owner', DEMO = !!VD.demo;
  var OWNER = ROLE === 'owner', EDIT = OWNER || ROLE === 'admin', MOD = EDIT || ROLE === 'moderator', FIN = OWNER || ROLE === 'accountant';
  var HELPS = (root && root.getAttribute('data-owner-help')) || (DEMO ? 'help-owner.html' : '/admin2/help/owner.html');
  var ST = { draft: ['off', 'черновик'], queued: ['wait', 'в очереди'], ocr: ['wait', 'распознаётся'], review: ['wait', 'ждёт модератора'], approved: ['on', 'значок выдан'], rejected: ['bad', 'отказ'],
    expired: ['off', 'закрыта по сроку'], withdrawn: ['off', 'отозвана продавцом'], revoked: ['off', 'значок снят'] };
  var CST = { issued: ['wait', 'код выдан, ждём платёж'], found: ['wait', 'платёж найден — решить'], approved: ['on', 'подтверждена'], mismatch: ['bad', 'ИНН не совпал — решить'], expired: ['off', 'код сгорел'], cancelled: ['off', 'отклонена'] };
  var FN = { doc: 'Документ', date: 'Дата выписки', right: 'Вид права', fio: 'ФИО собственника', cad: 'Кадастровый номер', area: 'Площадь', address: 'Адрес', vin: 'VIN', make: 'Марка', model: 'Модель', year: 'Год выпуска', color: 'Цвет', dup: 'Дубль объекта' };
  var RES = { ok: ['on', 'совпало'], bad: ['bad', 'не совпало'], unk: ['wait', 'проверить'] };
  var FLG = { date_future: 'Дата в будущем — признак подделки', encumbrance: 'Есть обременение (ипотека, арест) — значку не мешает, но видно модератору', fio_typo: 'ФИО отличается на 1 букву — похоже на ошибку распознавания',
    dup_object: 'Этот объект уже подтверждён ДРУГИМ аккаунтом', sig_bad: 'Электронная подпись выписки НЕВЕРНА', year_future: 'Год выпуска в будущем', wrong_doc: 'Не тот документ', old_extract: 'Выписка старая' };
  var DOCT = { egrn_pdf: 'Выписка ЕГРН (PDF)', egrn_photo: 'Выписка ЕГРН (фото)', egrn_xml: 'Выписка ЕГРН (электронная XML)', sts: 'СТС (2 стороны)', pts: 'ПТС', epts: 'ЭПТС (выписка)' };
  var SLOT = { main: 'Документ', side2: 'Вторая сторона', xml: 'Файл XML', sig: 'Файл подписи' };
  var REJ = [['ad_mismatch', 'Не совпадает с объявлением'], ['fio_mismatch', 'ФИО не совпадает с профилем'], ['unreadable', 'Не читается'], ['wrong_doc', 'Не тот документ'], ['old_extract', 'Выписка старше срока'],
    ['not_owner_right', 'Нет права собственности'], ['dup_object', 'Объект подтверждён другим аккаунтом'], ['suspect', 'Подозрение на подделку (Админ/Владелец)']];
  var HT = {
    ob_sum: ['Значки: собственник и компании', 'Значок «Собственник» на объявлениях недвижимости (по выписке ЕГРН) и авто (по СТС/ПТС) и «Проверенная компания» по переводу 1 ₽. Значок бесплатный и одинаковый для всех — его нельзя купить. Документы удаляются после решения.'],
    ob_queue: ['Очередь проверок', 'Заявки, которые бот не смог решить сам: что-то не совпало, не прочиталось или похоже на подделку. Сначала — оплаченные срочные (если включены) и самые старые. Документ хранится не дольше срока из «Числа» — потом заявка закрывается сама.'],
    ob_card: ['Карточка проверки', 'Слева — что прочитано в документе, справа — что в профиле и в объявлении. Зелёное совпало, красное нет, янтарное — посмотрите глазами. Полные ФИО и адрес видны только до решения; каждый просмотр пишется в журнал.'],
    ob_doc: ['Открыть документ', 'Файл скачивается (не открывается поверх админки). Не пересылайте его и не сохраняйте у себя: после решения бот удалит его с сервера по закону о персональных данных.'],
    ob_decide: ['Решение', '«Выдать значок» — всё верно. «Попросить другой документ» — продавцу уйдёт понятная причина, он загрузит заново. «Отказать» — с причиной; «Подозрение на подделку» ставит только Администратор или Владелец: файл опечатывается на 30 дней.'],
    ob_company: ['Проверка компании переводом 1 ₽', 'Компания берёт код VS-… в бизнес-кабинете и переводит 1 ₽ со своего расчётного счёта. Бот САМ забирает входящие платежи по API банка и сверяет код, ИНН (+ ОГРН) и сумму. Совпало — шаг к значку «Проверенная компания». О плательщике храним только ИНН и ОГРН. Сумм здесь нет.'],
    ob_bank: ['Банк по API и запасной путь', 'Основной путь: бот «приём выписки» каждые 15 минут забирает входящие по API банка (подключения пакета 60), бот «сверка» каждые 5 минут сверяет. Запасной: файл выписки 1С (Владелец или Бухгалтер, код «Финансов»). В обоих случаях сохраняются только платежи с кодом VS-… и только ИНН/ОГРН.'],
    ob_reg: ['База автомобилей ВикСейл', 'Данные МАШИН из проверенных СТС/ПТС: марка, модель, год, цвет, мощность, объём. Без ФИО, без госномера; VIN — только первые 11 знаков (без серийного номера) и отпечаток для склейки. Для аналитики цен и подсказок в подаче.'],
    ob_flags: ['Выключатели', 'У каждого — для чего он, что будет при включении и выключении и кого касается. Выключили — новые заявки не принимаются, уже выданные значки остаются до срока. Платные и автоматические — только Владелец по коду.'],
    ob_nums: ['Числа', 'Сроки и лимиты: свежесть выписки, сколько хранится документ в очереди, сколько действует значок, сколько живёт код 1 ₽, сколько загрузок в сутки.'],
    ob_ocr: ['Распознавание документов', 'Несколько российских сервисов: основной (Yandex Vision OCR) и запасной (VK Cloud Vision или свой сервер Smart Engines / Content AI). Не ответил основной — берётся запасной. Ключи вставляет Владелец (код из письма), хранятся шифром, показываются маской. Нет ни одного — все заявки читает модератор.'],
    ob_prov: ['Основной и запасной', 'Основной — им распознаётся каждый документ. Запасной — если основной не ответил, вернул ошибку ключа или исчерпан. У каждого сервиса свой выключатель: выключенный не используется даже как запасной.'],
    ob_vault: ['Хранилище дел', 'Все решённые проверки: данные документа, сверка, решение, согласие и копия документа — шифром (ключ вне базы), файлы вне сайта. Видят только Владелец и Бухгалтер с кодом «Финансов». Поиск — по номеру, ФИО, VIN, кадастровому номеру, ИНН, дате. Каждое действие — в журнал Владельца; массовые действия блокируются.'],
    ob_fwd: ['Переслать в госорган', 'Только по официальному запросу (полиция, суд, следствие, прокуратура, приставы, Росреестр, налоговая). Впишите орган, номер и дату запроса и адрес из запроса. Письмо уходит с официальной почты сайта, копия — Владельцу и Бухгалтеру, подтверждение — кодом. Основание — ст. 6 ч. 1 п. 2 152-ФЗ.'],
    ob_vset: ['Настройки хранилища', 'Официальный адрес отправки, сроки хранения (меняет Владелец), состояние PDF и резервной копии, снятие блока защиты от выгрузки.'],
    ob_mail: ['Официальный адрес отправки', 'Адрес на домене viksale.ru (например official@viksale.ru или noreply@viksale.ru), с которого уходят ответы госорганам. Ящик должен существовать на почте сайта (SPF/DKIM настроены — см. протокол). Меняет только Владелец по коду.'],
    ob_payto: ['Реквизиты для проверки 1 ₽', 'Куда компании переводят 1 ₽: расчётный счёт ИП (не ЮKassa — это платёжный сервис для карт). Пока поля не заполнены, способ «1 ₽» скрыт у компаний. Меняют Владелец и Бухгалтер по коду из письма. Подсказка у каждого поля — где взять.'],
    ob_key: ['Ключ Yandex Cloud', 'API-ключ сервисного аккаунта с ролью ai.vision.user и идентификатор каталога. Ключ из старой админки переносится сюда автоматически (раздел «Перенос ключей из старой админки»). Можно взять ключ YandexGPT из «Ботов и нейросетей», если у аккаунта есть роль.'],
    ob_min: ['Что уходит в сервис', 'Только нужная часть документа: продавец обрезает фото рамкой, сервер убирает EXIF и геометки, переводит в серое, уменьшает. Сервис не сохраняет запросы (заголовок отключения журналирования). Зарубежные сервисы для документов не используются.'],
    ob_stats: ['Статистика', 'Сколько заявок за 30 дней, сколько решил бот и сколько люди, среднее время до решения, частые причины отказа, работа ботов раздела.'],
    ob_log: ['Журнал', 'Каждое действие людей (просмотр документа, решение, выключатель, ключ) и каждый запуск ботов раздела. Без персональных данных — только номер заявки.']
  };
  Object.keys(HT).forEach(function (k) { if (U.HINTS) U.HINTS[k] = HT[k]; });
  function fixQ(box) { [].forEach.call(box.querySelectorAll('.vd-q'), function (b) { if (HT[b.getAttribute('data-q')]) b.setAttribute('data-help', HELPS); }); }
  function qa(k) { var b = q(k); b.setAttribute('data-help', HELPS); return b; }

  if (!D.getElementById('vdoCss')) {
    var css = D.createElement('style'); css.id = 'vdoCss';
    css.textContent = '.vdo-fl{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-bottom:12px}.vdo-fl .vd-field{min-width:150px;flex:1 1 150px}'
      + '.vdo-list{display:flex;flex-direction:column;gap:8px}.vdo-row{display:grid;grid-template-columns:1fr auto;gap:8px 14px;padding:12px 14px;border:1px solid var(--line);border-radius:12px;background:var(--s1)}'
      + '.vdo-row__t{font-weight:600;line-height:1.35;overflow-wrap:anywhere}.vdo-row__s{color:var(--tx2);font-size:13px;margin-top:3px;line-height:1.45;overflow-wrap:anywhere}.vdo-row__m{color:var(--mute);font-size:12.5px;margin-top:4px}'
      + '.vdo-acts{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-start;justify-content:flex-end}.vdo-fast{border-left:4px solid var(--wait-tx,#b7791f)}.vdo-alarm{border-left:4px solid var(--bad)}'
      + '.vdo-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.vdo-chip{font-size:12.5px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);background:var(--s2);color:var(--tx)}.vdo-chip--bad{border-color:var(--bad);color:var(--bad-tx)}'
      + '.vdo-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:14px}.vdo-doc{border:1px solid var(--line);border-radius:12px;padding:12px;background:var(--s0);display:flex;flex-direction:column;gap:8px}'
      + '.vdo-doc svg.vdo-paper{display:block;width:100%;max-width:100%;height:auto;border-radius:8px;background:#fff;stroke:none}.vdo-doc svg.vdo-paper text{stroke:none}.vdo-doc .vd-btn,.vdo-acts .vd-btn{white-space:normal;text-align:left;max-width:100%;height:auto;min-height:36px}.vdo-grid>*{min-width:0}'
      + '.vdo-kv span,.vdo-kv a{overflow-wrap:anywhere;min-width:0}.vdo-kv{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;font-size:13.5px}.vdo-kv b{color:var(--tx2);font-weight:600}'
      + '.vdo-note{padding:10px 14px;border-radius:10px;background:var(--s2);color:var(--tx);font-size:14px;line-height:1.5;margin:0 0 12px}.vdo-note--bad{border-left:4px solid var(--bad)}'
      + '.vdo-flag{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--s1);display:grid;grid-template-columns:1fr auto;gap:6px 14px}.vdo-flag__t{font-weight:600}'
      + '.vdo-flag__w{font-size:13.5px;color:var(--tx2);line-height:1.45}.vdo-flag__d{grid-column:1/-1;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;font-size:12.5px;color:var(--tx2)}.vdo-flag__d span{background:var(--s2);border-radius:8px;padding:6px 8px;line-height:1.4}'
      + '.vdo-flag__d b{display:block;color:var(--tx);font-weight:600;margin-bottom:2px}.vdo-lock{font-size:12px;color:var(--mute)}.vdo-bars{display:flex;align-items:flex-end;gap:4px;height:90px;padding:6px 0}.vdo-bar{flex:1;background:var(--acc);opacity:.85;border-radius:4px 4px 0 0;min-height:2px;position:relative}'
      + '.vdo-bar i{position:absolute;left:0;right:0;bottom:0;background:var(--ok-tx,#1f7a4d);border-radius:4px 4px 0 0}.vdo-days{display:flex;gap:4px;font-size:11px;color:var(--mute)}.vdo-days span{flex:1;text-align:center;overflow:hidden}'
      + '.vdo-sec{margin:14px 0 6px;font-size:15px}.vdo-pw{font-family:ui-monospace,Consolas,monospace}'
      + '@media (max-width:900px){.vdo-grid{grid-template-columns:1fr}}@media (max-width:640px){.vdo-fl .vd-field{flex-basis:100%}.vdo-row{grid-template-columns:1fr}.vdo-acts{justify-content:flex-start}.vdo-kv{grid-template-columns:1fr}.vdo-flag{grid-template-columns:1fr}.vdo-flag__d{grid-template-columns:1fr}}';
    D.head.appendChild(css);
  }
  function get(a, p) { return req(API + '?action=' + encodeURIComponent(a) + (p ? '&' + qs(p) : '')); }
  function post(a, body) {
    return req(API + '?action=' + encodeURIComponent(a), { method: 'POST', body: body || {} }).catch(function (e) {
      if (e.code !== 'CONFIRM_REQUIRED' || !U.codeDialog) throw e;
      return new Promise(function (ok, no) { U.codeDialog('confirm', function () { post(a, body).then(ok, no); }); });
    });
  }
  function fail(e) { toast(e && e.message ? e.message : 'Не получилось. Попробуйте ещё раз'); }
  function num(v) { return v == null ? '—' : Number(v).toLocaleString('ru-RU'); }
  function st(map, k) { var s = map[k] || ['off', k]; return U.status ? U.status(s[0], s[1]) : h('span', { text: s[1] }); }
  function sec(t) { return h('h3.vdo-sec', { text: t }); }

  var S = { tab: 'sum', q: { kind: '', status: 'review', page: 1, appeal: '' }, c: { status: '', page: 1 }, r: { q: '', page: 1 } };
  var ALL = [['sum', 'Сводка'], ['queue', 'Очередь'], ['company', 'Компании (1 ₽)'], ['registry', 'База авто'], ['flags', 'Выключатели'], ['ocr', 'Распознавание'], ['stats', 'Статистика'], ['log', 'Журнал']];
  function list() {
    if (ROLE === 'accountant') return ALL.filter(function (x) { return ['sum', 'company', 'log'].indexOf(x[0]) > -1; });
    if (ROLE === 'moderator') return ALL.filter(function (x) { return ['sum', 'queue', 'company', 'registry', 'stats', 'log'].indexOf(x[0]) > -1; });
    return ALL;
  }

  function screen(box, opt) {
    clear(box);
    if (['owner', 'admin', 'moderator', 'accountant'].indexOf(ROLE) < 0) { box.appendChild(h('div.vd-note.vd-note--info', { text: 'Раздел «Значки: собственник и компании» видят Владелец, Администратор, Модератор и Бухгалтер (только «Компании»).' })); return; }
    var P = new URLSearchParams(location.search), L = list(), t0 = P.get('tab');
    if (t0 && L.some(function (x) { return x[0] === t0; })) S.tab = t0;
    if (P.get('appeal')) { S.tab = 'queue'; S.q.appeal = '1'; S.q.status = 'rejected'; }
    if (L.every(function (x) { return x[0] !== S.tab; })) S.tab = 'sum';
    if (opt && opt.ad && L.some(function (x) { return x[0] === 'queue'; })) { S.tab = 'queue'; S.q = { kind: '', status: '', page: 1, appeal: '', ad: String(opt.ad).replace(/[^0-9A-Za-z_-]/g, '').slice(0, 24) }; }   // 17.10 связи: из карточки объявления
    var tb = h('div'), body = h('div');
    add(box, [card('Значки: собственник и компании', [h('p.vd-tx2', { text: 'Значок «Собственник» на объявлениях недвижимости и авто — по документу (выписка ЕГРН или СТС); «Проверенная компания» — по переводу 1 ₽ со счёта компании. Значок бесплатный, одинаковый для всех и не продаётся. После решения дело уходит в зашифрованное хранилище («Финансы»). Денег в разделе нет.' })], { q: 'ob_sum' }), tb, body]);
    fixQ(box);
    tb.appendChild(tabs(L, S.tab, function (t) { S.tab = t; draw(); }, 'Разделы значков'));
    function draw() {
      [].forEach.call(tb.querySelectorAll('[role=tab]'), function (x) { x.setAttribute('aria-selected', x.getAttribute('data-tab') === S.tab ? 'true' : 'false'); });
      clear(body);
      ({ sum: summary, queue: queue, company: company, registry: registry, flags: flags, ocr: ocr, stats: stats, log: journal })[S.tab](body);
    }
    S.go = function (t, f) { S.tab = t; if (f) f(); draw(); };
    draw();
  }

  /* ---------- сводка ---------- */
  function summary(box) {
    var tl = h('div.vd-tiles'), out = h('div'); add(box, [tl, out]); loading(out);
    get('summary').then(function (j) {
      clear(out);
      var Q = j.queue, T = j.today || {}, tiles = [];
      if (MOD) tiles.push(
        tile('Ждут модератора', num(Q.realty + Q.auto), 'недвижимость ' + Q.realty + ' · авто ' + Q.auto, { tone: (Q.realty + Q.auto) > 20 ? 'bad' : ((Q.realty + Q.auto) ? 'wait' : 'ok'), badge: Q.realty + Q.auto, go: function () { S.go('queue', function () { S.q = { kind: '', status: 'review', page: 1, appeal: '' }; }); } }),
        tile('Самая старая заявка', Q.oldest || '—', 'документ хранится не дольше срока', { tone: Q.oldest ? 'wait' : 'ok', go: function () { S.go('queue'); } }),
        tile('Оспорено', num(Q.appeals), 'отказы, которые продавцы оспорили', { tone: Q.appeals ? 'wait' : 'ok', go: function () { S.go('queue', function () { S.q = { kind: '', status: 'rejected', page: 1, appeal: '1' }; }); } }),
        tile('Значков «Собственник»', num(j.badges.realty + j.badges.auto), 'недвижимость ' + j.badges.realty + ' · авто ' + j.badges.auto, { go: function () { S.go('stats'); } }),
        tile('Решено за сутки', num((+T.ok || 0) + (+T.bad || 0)), 'выдано ' + (+T.ok || 0) + ' · отказ ' + (+T.bad || 0) + ' · бот сам ' + (+T.bot || 0), { go: function () { S.go('stats'); } }));
      tiles.push(tile('Компании (1 ₽)', num(j.company.approved), j.company.ready ? ('ждут платёж ' + j.company.issued + ' · решить ' + j.company.mismatch + (j.company.api ? ' · банк по API' : ' · банк не подключён')) : 'реквизиты не заполнены — способ скрыт', { tone: !j.company.ready ? 'wait' : (j.company.mismatch ? 'wait' : 'ok'), badge: j.company.mismatch, go: function () { S.go('company'); } }));
      if (MOD) tiles.push(
        tile('Хранилище дел', num(j.vault.cases), 'под удержанием ' + j.vault.hold + ' · открывают Владелец и Бухгалтер', FIN ? { go: function () { VD.go ? VD.go('owner_vault') : (location.hash = 'owner_vault'); } } : {}),
        tile('База автомобилей', num(j.registry), 'машин без персональных данных', { go: function () { S.go('registry'); } }));
      add(tl, tiles);
      if (EDIT && !j.ocr.key) out.appendChild(h('p.vdo-note', null, ['Распознавание не подключено — все заявки читает модератор. ', btn('Подключить', function () { S.go('ocr'); }, '.vd-btn--ghost', 'key')]));
      else if (EDIT && j.ocr.fail_streak >= 3) out.appendChild(h('p.vdo-note.vdo-note--bad', { text: 'Сервис распознавания не отвечает (' + j.ocr.fail_streak + ' ошибки подряд) — заявки идут модератору. Бот-диспетчер уже прислал тревогу.' }));
      if (EDIT && !j.auto_approve) out.appendChild(h('p.vd-help', { text: 'Бот пока не выдаёт значки сам — каждое решение подтверждает модератор (выключатель «Бот сам выдаёт значок»). Рекомендация: включить через 2 недели, когда станет видно качество распознавания.' }));
      out.appendChild(h('p.vd-help', { text: 'Сводка раздела уходит главному боту каждое утро в 07:45 (в письмо 08:00). Персональных данных в сводке нет.' }));
    }).catch(function (e) { errorBox(out, e, function () { summary(clear(box)); }); });
  }

  /* ---------- очередь ---------- */
  function queue(box) {
    var fl = h('div.vdo-fl'), out = h('div.vdo-list');
    var sk = select([['', 'Все разделы'], ['realty', 'Недвижимость'], ['auto', 'Авто']], S.q.kind, { 'aria-label': 'Раздел' });
    var ss = select([['review', 'Ждут модератора'], ['queued', 'В очереди бота'], ['approved', 'Значок выдан'], ['rejected', 'Отказ'], ['expired', 'Закрыты по сроку'], ['revoked', 'Значок снят'], ['withdrawn', 'Отозваны'], ['', 'Все']], S.q.status, { 'aria-label': 'Статус' });
    var sa = h('label.vd-chk', null, [h('input', { type: 'checkbox', checked: S.q.appeal === '1' }), ' только оспоренные']);
    sk.addEventListener('change', function () { S.q.kind = sk.value; S.q.page = 1; load(); });
    ss.addEventListener('change', function () { S.q.status = ss.value; S.q.page = 1; load(); });
    sa.querySelector('input').addEventListener('change', function (e) { S.q.appeal = e.target.checked ? '1' : ''; S.q.page = 1; load(); });
    add(fl, [field('Раздел', sk), field('Статус', ss), sa]);
    var adNote = S.q.ad ? h('div.vd-note.vd-note--info', { style: 'margin:8px 0' }, [h('span', { style: 'flex:1', text: 'Только заявки по объявлению № ' + S.q.ad + ' (переход из карточки объявления).' }), btn('Вся очередь', function () { delete S.q.ad; S.q.status = 'review'; S.q.page = 1; clear(box); queue(box); }, '.vd-btn--sm.vd-btn--ghost')]) : null;
    add(box, card('Очередь проверок', [fl, adNote, out], { q: 'ob_queue' })); fixQ(box);
    function load() {
      loading(out);
      get('queue', { kind: S.q.kind, status: S.q.status, page: S.q.page, appeal: S.q.appeal, ad: S.q.ad || '' }).then(function (j) {
        clear(out);
        if (!j.rows.length) { out.appendChild(h('p.vd-mute', { text: S.q.ad ? 'По этому объявлению заявок на значок «Собственник» нет.' : S.q.status === 'review' ? 'Очередь пуста — всё проверено.' : 'Ничего не найдено.' })); return; }
        j.rows.forEach(function (r) {
          var alarm = r.flags.indexOf('dup_object') > -1 || r.flags.indexOf('date_future') > -1 || r.flags.indexOf('sig_bad') > -1;
          var chips = h('div.vdo-chips', null, r.flags.map(function (f) { return h('span.vdo-chip' + (['dup_object', 'date_future', 'sig_bad', 'year_future'].indexOf(f) > -1 ? '.vdo-chip--bad' : ''), { text: FLG[f] || f }); }));
          if (r.fast) chips.appendChild(h('span.vdo-chip', { text: 'срочная (оплачена)' }));
          if (r.appeal) chips.appendChild(h('span.vdo-chip', { text: 'оспорено продавцом' }));
          if (r.hold) chips.appendChild(h('span.vdo-chip.vdo-chip--bad', { text: 'опечатано 30 дней' }));
          out.appendChild(h('div.vdo-row' + (alarm ? '.vdo-alarm' : (r.fast ? '.vdo-fast' : '')), null, [
            h('div', null, [h('div.vdo-row__t', { text: '№ ' + r.id + ' · ' + r.kind_t + ' · ' + (DOCT[r.doc_type] || 'документ') }),
              h('div.vdo-row__s', { text: 'Собственник по документу: ' + r.fio + ' · объект: ' + r.obj + ' · совпало ' + r.score + ' %' }),
              h('div.vdo-row__m', null, [st(ST, r.status), ' ', r.created + (r.decided ? ' → ' + r.decided : '') + ' · ' + ({ yandex_ocr: 'распознал бот', xml: 'электронная выписка', manual: 'читает модератор' }[r.provider] || 'ждёт бота')]), r.flags.length || r.fast || r.appeal || r.hold ? chips : null]),
            h('div.vdo-acts', null, [btn(r.status === 'review' ? 'Проверить' : 'Открыть', function () { openCard(r.id, load); }, r.status === 'review' ? '.vd-btn--main' : '.vd-btn--ghost', 'doc')])]));
        });
        var p = pager(S.q.page, j.more ? S.q.page + 1 : S.q.page, function (x) { S.q.page = x; load(); }); if (p) out.appendChild(p);
      }).catch(function (e) { errorBox(out, e, load); });
    }
    load();
  }
  /* «бумага» для демо: нарисованный образец документа без настоящих данных */
  function paper(kind) {
    var NS = 'http://www.w3.org/2000/svg', s = D.createElementNS(NS, 'svg'); s.setAttribute('viewBox', '0 0 300 190'); s.setAttribute('class', 'vdo-paper'); s.setAttribute('role', 'img'); s.setAttribute('aria-label', 'Образец документа (демо)');
    function el(n, a, t) { var e = D.createElementNS(NS, n); Object.keys(a).forEach(function (k) { e.setAttribute(k, a[k]); }); if (t) e.textContent = t; s.appendChild(e); return e; }
    el('rect', { x: 0, y: 0, width: 300, height: 190, style: 'fill:' + (kind === 'auto' ? '#f3f0e4' : '#ffffff') + ';stroke:#c9c9d6;stroke-width:1' });
    var L = kind === 'auto' ? ['СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТС', 'Регистрационный знак  А•••ВС 77', 'VIN  XTA2•••••••••••45', 'Марка, модель  LADA VESTA', 'Год выпуска  2021', 'Цвет  БЕЛЫЙ', 'Мощность  78/106'] :
      ['ВЫПИСКА ИЗ ЕГРН', 'Кадастровый номер 77:01:****:**12', 'Адрес: г. Москва, ул. Образцовая, д. 7', 'Площадь, м2: 45,6', 'Правообладатель: Иванов И. И.', 'Вид права: Собственность', 'Дата: 10.10.2026'];
    L.forEach(function (t, i) { el('text', { x: 14, y: 24 + i * 23, style: 'fill:#1b1c33;stroke:none;font:' + (i ? '400 11px' : '700 12.5px') + ' Arial,sans-serif' }, t); });
    el('text', { x: 286, y: 182, 'text-anchor': 'end', style: 'fill:#6b6b80;stroke:none;font:400 9px Arial,sans-serif' }, 'ДЕМО — данные выдуманы');
    return s;
  }
  function openCard(id, reload) {
    var wrap = h('div.vd-stack'); loading(wrap);
    var close = dialog('Проверка № ' + id, wrap, [{ t: 'Закрыть' }]);
    get('card', { id: id }).then(function (j) {
      clear(wrap);
      var r = j.row, live = ['review', 'queued', 'ocr'].indexOf(r.status) > -1;
      var docBox = h('div.vdo-doc', null, [h('b', null, ['Документ: ' + (DOCT[r.doc_type] || '—') + ' ', qa('ob_doc')])]);
      if (DEMO && j.files.length) docBox.appendChild(paper(r.kind));
      if (j.files.length) j.files.forEach(function (f) {
        var a = h('a.vd-btn.vd-btn--ghost', { href: API + '?action=doc&id=' + encodeURIComponent(r.id) + '&slot=' + encodeURIComponent(f.slot), download: '', rel: 'noopener', text: 'Скачать: ' + (SLOT[f.slot] || f.slot) + (f.pages > 1 ? ' (' + f.pages + ' стр.)' : '') });
        if (DEMO) a.addEventListener('click', function (e) { e.preventDefault(); toast('В демо файла нет — на сайте документ скачается'); });
        docBox.appendChild(a);
      });
      else docBox.appendChild(h('p.vd-help', { text: r.case_no ? 'Решено: дело и копия документа — в «Финансы → Хранилище дел» (' + r.case_no + '), открывают Владелец и Бухгалтер.' : 'Файла нет (заявка закрыта по сроку или отозвана).' }));
      if (r.hold) docBox.appendChild(h('p.vdo-note.vdo-note--bad', { text: 'Подозрение на подделку: дело в хранилище под удержанием (не удаляется по сроку).' }));
      if (j.sig && j.sig !== 'none') docBox.appendChild(h('p', null, ['Электронная подпись: ', st({ ok: ['on', 'верна'], bad: ['bad', 'НЕВЕРНА'], unknown: ['wait', 'не проверялась'] }, j.sig)]));
      var P = j.profile, pd = j.pd, profileAvailable = !!P && P.available !== false;
      var who = h('div.vdo-kv', null, [h('b', { text: 'ФИО в профиле' }), h('span', { text: profileAvailable ? (P.fio || '—') : 'Решённое дело — в хранилище' }), h('b', { text: 'Телефон' }), h('span', { text: profileAvailable ? (P.phone ? 'подтверждён' : 'НЕ подтверждён') : '—' }),
        h('b', { text: 'Почта' }), h('span', { text: profileAvailable ? (P.email ? 'подтверждена' : 'нет') : '—' }), h('b', { text: 'Объявление' }), j.ad ? h('a', { href: j.ad.url, target: '_blank', rel: 'noopener noreferrer', text: '№ ' + j.ad.id + ' (' + ({ active: 'активно', moderation: 'на модерации', paused: 'на паузе', closed: 'снято', archived: 'в архиве' }[j.ad.status] || j.ad.status) + ')' }) : h('span', { text: 'не привязано' })]);
      if (pd) {
        add(who, [h('b', { text: 'Из документа (полностью)' }), h('span', { text: (pd.holders ? pd.holders.join('; ') : (pd.owner || '—')) })]);
        if (pd.address) add(who, [h('b', { text: 'Адрес в выписке' }), h('span', { text: pd.address })]);
      }
      var M = table([{ t: 'Что', f: function (x) { return FN[x.f] || x.f; } }, { t: 'В документе', k: 'src' }, { t: 'Профиль / объявление', k: 'ad' },
        { t: 'Итог', f: function (x) { return st(RES, x.res); } }, { t: 'Почему', k: 'why' }], j.match, { min: 560, empty: 'Сверки ещё нет — бот не читал документ (распознавание выключено). Сверьте глазами.' });
      var pubKv = h('div.vdo-kv'); Object.keys(j.pub || {}).forEach(function (k) {
        var v = j.pub[k]; if (v === null || v === '' || k === 'ad_print' || k === 'doc_kind') return;
        var L = { area: 'Площадь, м²', date: 'Дата выписки', right: 'Вид права', encumbrance: 'Обременение', make: 'Марка', model: 'Модель', year: 'Год', color: 'Цвет', power_hp: 'Мощность, л. с.', power_kw: 'Мощность, кВт', engine_cc: 'Объём, см³', body: 'Тип ТС', category: 'Категория', eco: 'Экокласс', mass: 'Масса, кг' };
        add(pubKv, [h('b', { text: L[k] || k }), h('span', { text: v === true ? 'есть' : (v === false ? 'нет' : String(v)) })]);
      });
      var chips = h('div.vdo-chips', null, (r.flags || []).map(function (f) { return h('span.vdo-chip' + (['dup_object', 'date_future', 'sig_bad'].indexOf(f) > -1 ? '.vdo-chip--bad' : ''), { text: FLG[f] || f }); }));
      add(wrap, [h('p.vd-help', null, ['Слева — документ, справа — сверка. ', qa('ob_card')]), h('div.vdo-grid', null, [docBox, h('div', null, [who, r.flags.length ? chips : null, sec('Сверка'), M, pubKv.children.length ? sec('Данные машины / объекта (без ПДн)') : null, pubKv.children.length ? pubKv : null])])]);
      if (j.appeal) wrap.appendChild(h('p.vdo-note', { text: 'Продавец оспорил отказ: «' + j.appeal + '»' }));
      if (j.reason_text && !live) wrap.appendChild(h('p.vd-help', { text: 'Решение: ' + j.reason_text + (r.decided ? ' (' + r.decided + ')' : '') }));
      var can = MOD && (live || (r.status === 'rejected' && r.appeal));
      if (can) {
        var rs = select([['', '— причина —']].concat(REJ.filter(function (x) { return x[0] !== 'suspect' || EDIT; })), '', { 'aria-label': 'Причина' });
        var note = input('', { maxlength: '200', placeholder: 'Пояснение продавцу (без персональных данных)', 'aria-label': 'Пояснение' });
        function decide(d) {
          if (d !== 'approve' && !rs.value) { toast('Выберите причину'); rs.focus(); return; }
          post('decide', { id: r.id, decision: d, reason: rs.value, note: note.value }).then(function () { toast(d === 'approve' ? 'Значок выдан, документ будет удалён' : 'Решение отправлено продавцу'); if (close) close(); reload(); }).catch(fail);
        }
        add(wrap, [sec('Решение'), h('div.vdo-fl', null, [field('Причина (для отказа)', rs, '', 'ob_decide'), field('Пояснение', note)]),
          h('div.vdo-acts', { style: 'justify-content:flex-start' }, [
            j.ad && r.status !== 'rejected' ? btn('Выдать значок', function () { decide('approve'); }, '.vd-btn--main', 'check') : (r.status === 'rejected' ? btn('Выдать значок (отказ был ошибкой)', function () { toast('Чтобы выдать после отказа — попросите продавца отправить заявку заново'); }, '.vd-btn--ghost') : null),
            btn('Попросить другой документ', function () { if (!rs.value) rs.value = 'unreadable'; decide('ask'); }, '.vd-btn--ghost', 'doc'),
            btn('Отказать', function () { decide('reject'); }, '.vd-btn--bad', 'x')])]);
        fixQ(wrap);
      }
      fixQ(wrap);
    }).catch(function (e) { errorBox(wrap, e); });
  }

  /* ---------- компании (1 ₽) — проверяет бот по API банка; файл 1С — запасной путь ---------- */
  function company(box) {
    var fl = h('div.vdo-fl'), top = h('div'), out = h('div.vdo-list');
    var ss = select([['', 'Все'], ['found', 'Платёж найден'], ['mismatch', 'ИНН не совпал'], ['issued', 'Ждём платёж'], ['approved', 'Подтверждены'], ['expired', 'Код сгорел']], S.c.status, { 'aria-label': 'Статус' });
    ss.addEventListener('change', function () { S.c.status = ss.value; S.c.page = 1; load(); });
    fl.appendChild(field('Статус', ss));
    add(box, card('Проверка компаний переводом 1 ₽', [top, fl, out], { q: 'ob_company' })); fixQ(box);
    function load() {
      loading(out);
      get('company', { status: S.c.status, page: S.c.page }).then(function (j) {
        clear(out); clear(top);
        if (!j.ready) top.appendChild(h('p.vdo-note.vdo-note--bad', null, ['Реквизиты для перевода не заполнены — способ «1 ₽» выключен и скрыт у компаний. ', FIN ? btn('Заполнить реквизиты', function () { VD.go ? VD.go('owner_req') : (location.hash = 'owner_req'); }, '.vd-btn--sm.vd-btn--ghost', 'key') : 'Заполняют Владелец или Бухгалтер в «Финансах».']));
        top.appendChild(h('div.vdo-kv', null, [h('b', null, ['Банк по API ', qa('ob_bank')]), h('span', { text: j.api ? 'подключён — бот забирает платежи каждые 15 минут (последний раз ' + j.last_fetch + ')' : 'ещё не подключён (пакет 60) — пока работает запасной путь: выписка файлом 1С' }),
          h('b', { text: 'Ждут сверки' }), h('span', { text: String(j.inbox) + ' (сверяет бот каждые 5 минут)' }), h('b', { text: 'Что храним о плательщике' }), h('span', { text: 'только ИНН и ОГРН (маской), дату и «сумма = 1 ₽»' })]));
        if (j.can_upload) {
          var fi = h('input', { type: 'file', accept: '.txt,text/plain', 'aria-label': 'Файл выписки 1С', style: 'max-width:100%' });
          var up = btn('Загрузить выписку 1С', function () {
            if (!fi.files[0]) { toast('Выберите файл выписки'); return; }
            var fd = new FormData(); fd.append('file', fi.files[0]);
            req(API + '?action=bank_upload', { method: 'POST', body: fd }).then(function (x) { toast('Выписка разобрана: с кодом ' + x.with_code + ', подтверждено ' + x.matched); load(); }).catch(fail);
          }, '.vd-btn--ghost', 'upload');
          top.appendChild(h('details', { style: 'margin-top:10px' }, [h('summary', { text: 'Запасной путь: загрузить выписку 1С вручную' }), h('div.vdo-fl', { style: 'margin-top:8px' }, [field('Выписка банка (формат 1С, до 5 МБ)', fi, 'Нужно, только если банк не подключён по API. Файл не сохраняется.'), up])]));
        }
        if (!j.rows.length) { out.appendChild(h('p.vd-mute', { text: 'Ничего не найдено.' })); return; }
        j.rows.forEach(function (r) {
          var m = r.match || {}, mm = Object.keys(m).map(function (k) { return ({ code: 'код', inn: 'ИНН', ogrn: 'ОГРН', sum: 'сумма', term: 'срок' }[k] || k) + ' ' + (m[k] === 'ok' ? '✓' : '✗'); }).join(' · ');
          var acts = [];
          if (EDIT && (r.status === 'found' || r.status === 'mismatch')) acts.push(btn('Подтвердить', function () { cdec(r.id, 'approve'); }, '.vd-btn--main', 'check'), btn('Отклонить', function () { cdec(r.id, 'reject'); }, '.vd-btn--ghost', 'x'));
          out.appendChild(h('div.vdo-row' + (r.status === 'mismatch' ? '.vdo-alarm' : ''), null, [h('div', null, [
            h('div.vdo-row__t', { text: r.code + ' · компания № ' + r.company_id + ' · ИНН ' + r.inn }),
            h('div.vdo-row__s', { text: r.payer_inn ? 'Плательщик: ИНН ' + r.payer_inn + (r.payer_ogrn ? ', ОГРН ' + r.payer_ogrn : '') + (r.date ? ' · платёж от ' + r.date : '') + (mm ? ' · ' + mm : '') : 'Платёж ещё не найден · код до ' + r.expires }),
            h('div.vdo-row__m', null, [st(CST, r.status), ' выдан ' + r.issued + (r.found ? ' · найден ' + r.found : '') + (r.reason ? ' · ' + r.reason : '')])]), h('div.vdo-acts', null, acts)]));
        });
        var p = pager(S.c.page, j.more ? S.c.page + 1 : S.c.page, function (x) { S.c.page = x; load(); }); if (p) out.appendChild(p);
        fixQ(top);
      }).catch(function (e) { errorBox(out, e, load); });
    }
    function cdec(id, d) {
      var note = input('', { maxlength: '200', 'aria-label': 'Пояснение', placeholder: d === 'approve' ? 'например: оплатил директор, подтвердил звонком' : 'например: платёж не от этой компании' });
      dialog(d === 'approve' ? 'Подтвердить компанию' : 'Отклонить проверку', h('div.vd-stack', null, [h('p', { text: d === 'approve' ? 'ИНН плательщика не совпал с ИНН компании. Подтверждайте, только если убедились, что платила эта компания.' : 'Компания увидит, что проверка не прошла, и сможет взять новый код.' }), field('Пояснение', note)]),
        [{ t: 'Отмена' }, { t: d === 'approve' ? 'Подтвердить' : 'Отклонить', main: true, fn: function () { post('company_decide', { id: id, decision: d, note: note.value }).then(function () { toast('Готово'); load(); }).catch(fail); } }]);
    }
    load();
  }

  /* ---------- база авто ---------- */
  function registry(box) {
    var fl = h('div.vdo-fl'), top = h('div'), out = h('div');
    var qi = input(S.r.q, { type: 'search', placeholder: 'Марка, модель или начало VIN', 'aria-label': 'Поиск по базе', maxlength: '40' });
    var t; qi.addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { S.r.q = qi.value.trim(); S.r.page = 1; load(); }, 350); });
    fl.appendChild(field('Поиск', qi));
    add(box, card('База автомобилей ВикСейл', [top, fl, out], { q: 'ob_reg' })); fixQ(box);
    function load() {
      loading(out);
      get('registry', { q: S.r.q, page: S.r.page }).then(function (j) {
        clear(out); clear(top);
        top.appendChild(h('p.vd-help', { text: 'Всего машин: ' + num(j.total) + '. Чаще всего: ' + (j.top || []).map(function (x) { return x.make + ' ' + x.n; }).join(', ') + '. Персональных данных нет: ни ФИО, ни госномера, ни полного VIN.' }));
        out.appendChild(table([{ t: 'VIN (11 знаков)', k: 'vin_prefix' }, { t: 'Марка', k: 'make' }, { t: 'Модель', k: 'model' }, { t: 'Год', k: 'year' }, { t: 'Тип', k: 'body' }, { t: 'Цвет', k: 'color' },
          { t: 'Мощность', f: function (r) { return r.power_hp ? r.power_hp + ' л. с.' + (r.power_kw ? ' / ' + r.power_kw + ' кВт' : '') : '—'; } }, { t: 'Регион', k: 'region_code' }, { t: 'Проверок', k: 'seen_count' }, { t: 'Последняя', k: 'last' },
          { t: '', f: function (r) { return EDIT ? btn(r.fixed_by ? 'Поправлено' : 'Поправить', function () { fix(r); }, '.vd-btn--sm.vd-btn--ghost') : ''; } }], j.rows, { min: 900, empty: 'Пока пусто — база пополняется после проверенных СТС.' }));
        var p = pager(S.r.page, j.more ? S.r.page + 1 : S.r.page, function (x) { S.r.page = x; load(); }); if (p) out.appendChild(p);
      }).catch(function (e) { errorBox(out, e, load); });
    }
    function fix(r) {
      var mk = input(r.make, { maxlength: '60', 'aria-label': 'Марка' }), md = input(r.model, { maxlength: '80', 'aria-label': 'Модель' });
      dialog('Поправить марку и модель', h('div.vd-stack', null, [h('p.vd-help', { text: 'Если распознавание написало марку иначе, чем в каталоге (например, «ТОЙОТА» вместо «TOYOTA»). Бот больше не будет менять эту запись.' }), field('Марка', mk), field('Модель', md)]),
        [{ t: 'Отмена' }, { t: 'Сохранить', main: true, fn: function () { post('registry_fix', { id: r.id, make: mk.value, model: md.value }).then(function () { toast('Сохранено'); load(); }).catch(fail); } }]);
    }
    load();
  }

  /* ---------- выключатели и числа ---------- */
  function flags(box) {
    var out = h('div.vd-stack'), nums = h('div.vdo-fl');
    add(box, [card('Выключатели', [out], { q: 'ob_flags' }), card('Числа', [nums], { q: 'ob_nums' })]); fixQ(box); loading(out);
    get('flags').then(function (j) {
      clear(out);
      j.flags.forEach(function (f) {
        var lock = f.owner_only && !OWNER, swEl = U.sw(f.on, f.t, function (v, undo) {
          post('flag_save', { name: f.name, on: v }).then(function () { toast(f.t + ': ' + (v ? 'включено' : 'выключено')); }).catch(function (e) { fail(e); undo(false); });
        }, { disabled: !EDIT || lock, locked: lock });
        out.appendChild(h('div.vdo-flag', null, [h('div', null, [h('div.vdo-flag__t', { text: f.t }), h('div.vdo-flag__w', { text: f.why }), lock ? h('div.vdo-lock', { text: 'меняет только Владелец, по коду из письма' }) : null,
          f.name === 'company_pay' && !j.pay_ready ? h('div.vdo-lock', { text: 'реквизиты в «Финансах» не заполнены — у компаний способ скрыт' }) : null]), swEl,
          h('div.vdo-flag__d', null, [h('span', null, [h('b', { text: 'Включено' }), f.on_t]), h('span', null, [h('b', { text: 'Выключено' }), f.off_t]), h('span', null, [h('b', { text: 'Кого касается' }), f.who])])]));
      });
      j.nums.forEach(function (n) {
        var lock = n.owner_only && !OWNER;
        var inp = input(String(n.v), { type: 'number', min: String(n.min), max: String(n.max), inputmode: 'numeric', 'aria-label': n.t, disabled: !EDIT || lock });
        inp.addEventListener('change', function () { post('num_save', { name: n.name, value: +inp.value }).then(function () { toast('Сохранено'); }).catch(function (e) { fail(e); inp.value = String(n.v); }); });
        nums.appendChild(field(n.t, inp, n.help + ' (от ' + n.min + ' до ' + n.max + ')' + (n.owner_only ? ' · меняет Владелец по коду' : '')));
      });
    }).catch(function (e) { errorBox(out, e); });
  }

  /* ---------- распознавание: несколько сервисов, основной и запасной ---------- */
  function ocr(box) {
    var out = h('div.vd-stack'); add(box, card('Распознавание документов', [out], { q: 'ob_ocr' })); fixQ(box); loading(out);
    get('ocr').then(function (j) {
      clear(out);
      var opts = j.providers.map(function (p) { return [p.code, p.t]; });
      var sp = select(opts, j.primary, { 'aria-label': 'Основной сервис', disabled: !OWNER }), sb = select([['', '— нет —']].concat(opts), j.backup || '', { 'aria-label': 'Запасной сервис', disabled: !OWNER });
      var ons = {};
      add(out, [h('div.vdo-kv', null, [h('b', { text: 'Состояние' }), st({ on: ['on', 'включено'], off: ['off', 'выключено'] }, j.on ? 'on' : 'off'), h('b', { text: 'Сегодня' }), h('span', { text: num(j.today) + ' из ' + num(j.limit) + ' (предохранитель расходов)' })]),
        h('p.vdo-note', null, ['Только российские сервисы. Что уходит: нужная часть документа, без EXIF и геометок, в оттенках серого. Зарубежные для документов не подключаются. ', qa('ob_min')]),
        h('p.vd-help', { text: 'Ключ Yandex Vision, который уже был в старой админке, переносится сюда автоматически при «Переносе ключей из старой админки» — ложится в слот «Yandex Vision OCR».' }),
        h('div.vdo-fl', null, [field('Основной', sp, 'им распознаётся каждый документ', 'ob_prov'), field('Запасной', sb, 'если основной не ответил или исчерпан')])]);
      j.providers.forEach(function (p) {
        var swEl = U.sw(p.on, p.t, function (v) { ons[p.code] = v; }, { disabled: !OWNER });
        var inputs = p.fields.map(function (f) { var i = input('', { type: f.secret ? 'password' : 'text', autocomplete: 'off', spellcheck: 'false', 'aria-label': f.label, placeholder: p.mask ? 'оставьте пустым — останется текущий' : '' }); i.classList.add('vdo-pw'); return [f, i]; });
        out.appendChild(h('div.vdo-flag', null, [h('div', null, [h('div.vdo-flag__t', { text: p.t + (p.kind === 'own' ? '' : ' — облако') }), h('div.vdo-flag__w', { text: p.d }),
          h('div.vdo-row__m', null, [st({ k: ['on', 'ключ есть: ' + (p.mask || '')], n: ['off', 'ключа нет'] }, p.mask ? 'k' : 'n'), p.fail ? ' · ошибок подряд: ' + p.fail : ''])]), swEl,
          OWNER ? h('div.vdo-flag__d', { style: 'grid-template-columns:1fr' }, [h('div.vdo-fl', null, inputs.map(function (x) { return field(x[0].label, x[1], x[0].hint); })),
            h('div.vdo-acts', { style: 'justify-content:flex-start' }, [btn('Сохранить ключ', function () {
              var fs = {}; inputs.forEach(function (x) { fs[x[0].name] = x[1].value.trim(); });
              if (inputs.some(function (x) { return !x[1].value.trim(); })) { toast('Заполните все поля ключа'); return; }
              post('ocr_key_save', { code: p.code, fields: fs }).then(function (x) { toast('Ключ сохранён: ' + x.mask); ocr(clear(box)); }).catch(fail);
            }, '.vd-btn--sm', 'key'), p.code === 'yandex' && j.from_56 ? btn('Взять ключ YandexGPT («Боты и нейросети»)', function () { post('ocr_key_save', { from_56: true }).then(function (x) { toast('Ключ взят: ' + x.mask); ocr(clear(box)); }).catch(fail); }, '.vd-btn--sm.vd-btn--ghost', 'key') : null,
              p.mask ? btn('Проверить', function () { post('ocr_test', { code: p.code }).then(function (x) { toast(x.msg); }).catch(fail); }, '.vd-btn--sm.vd-btn--ghost', 'check') : null])]) : null]));
      });
      if (OWNER) out.appendChild(h('div.vdo-acts', { style: 'justify-content:flex-start' }, [btn('Сохранить порядок и выключатели', function () { post('ocr_set', { primary: sp.value, backup: sb.value, on: ons }).then(function () { toast('Сохранено'); ocr(clear(box)); }).catch(fail); }, '.vd-btn--main', 'check')]));
      else out.appendChild(h('p.vd-help', { text: 'Ключи и порядок сервисов меняет только Владелец (с кодом из письма).' }));
      out.appendChild(h('p.vd-help', { text: 'Cloud.ru (Сбер): на 17.10 открытого API распознавания документов по ключу не нашли — слота нет; появится — добавим.' }));
      fixQ(out);
    }).catch(function (e) { errorBox(out, e); });
  }

  /* ---------- статистика ---------- */
  function stats(box) {
    var out = h('div'); add(box, card('Статистика за 30 дней', [out], { q: 'ob_stats' })); fixQ(box); loading(out);
    get('stats').then(function (j) {
      clear(out);
      var mx = Math.max.apply(null, [1].concat(j.days.map(function (d) { return +d.n; })));
      var bars = h('div.vdo-bars', { role: 'img', 'aria-label': 'Заявки по дням: всего и выдано' }, j.days.map(function (d) { var b = h('div.vdo-bar', { style: 'height:' + Math.round(+d.n * 100 / mx) + '%', title: d.d + ': заявок ' + d.n + ', выдано ' + d.ok }); b.appendChild(h('i', { style: 'height:' + Math.round((+d.ok || 0) * 100 / Math.max(1, +d.n)) + '%' })); return b; }));
      add(out, [sec('Заявки по дням (зелёным — выдано)'), bars, h('div.vdo-days', null, j.days.map(function (d) { return h('span', { text: d.d.slice(8) }); })),
        sec('Скорость'), table([{ t: 'Раздел', f: function (r) { return r.kind === 'realty' ? 'Недвижимость' : 'Авто'; } }, { t: 'Решений', k: 'n' }, { t: 'Решил бот', k: 'bot' }, { t: 'В среднем до решения', f: function (r) { return r.m == null ? '—' : (r.m < 60 ? r.m + ' мин' : Math.round(r.m / 60) + ' ч'); } }], j.speed, { min: 420 }),
        sec('Причины'), table([{ t: 'Раздел', f: function (r) { return r.kind === 'realty' ? 'Недвижимость' : 'Авто'; } }, { t: 'Итог', f: function (r) { return (j.reason_t[r.reason_code] || r.reason_code).split('.')[0]; } }, { t: 'Сколько', k: 'n' }], j.reasons, { min: 420 }),
        sec('Боты раздела'), h('div.vdo-list', null, j.bots.map(function (b) {
          var run = (j.runs || []).filter(function (x) { return x.bot === b.code; })[0];
          return h('div.vdo-row', null, [h('div', null, [h('div.vdo-row__t', { text: b.t }), h('div.vdo-row__s', { text: b.d }), h('div.vdo-row__m', null, [run ? st({ y: ['on', 'последний запуск успешен'], n: ['bad', 'последний запуск с ошибкой'] }, run.ok ? 'y' : 'n') : st({ w: ['wait', 'ещё не запускался'] }, 'w'), run ? ' ' + run.at : ''])]),
            h('div.vdo-acts', null, [EDIT ? btn('Запустить сейчас', function () { post('run_now', { bot: b.code }).then(function (x) { toast(x.msg); }).catch(fail); }, '.vd-btn--ghost.vd-btn--sm', 'play') : null])]);
        }))]);
    }).catch(function (e) { errorBox(out, e); });
  }

  /* ---------- журнал ---------- */
  function journal(box) {
    var out = h('div'), pg = 1; add(box, card('Журнал', [out], { q: 'ob_log' })); fixQ(box);
    var R = { owner: 'Владелец', admin: 'Администратор', moderator: 'Модератор', accountant: 'Бухгалтер' };
    function load() {
      loading(out);
      get('journal', { page: pg }).then(function (j) {
        clear(out);
        add(out, [h('h3.vdo-sec', { text: 'Действия людей', style: 'margin-top:0' }), table([{ t: 'Когда', k: 'at' }, { t: 'Кто', f: function (r) { return R[r.role] || r.role || 'бот'; } }, { t: 'Что', k: 'what' }], j.people, { min: 520, empty: 'Действий не было.' }),
          j.runs.length ? sec('Запуски ботов') : null, j.runs.length ? table([{ t: 'Когда', k: 'at' }, { t: 'Бот', k: 'bot_t' }, { t: 'Итог', f: function (r) { return U.status ? U.status(r.ok ? 'on' : 'bad', r.ok ? 'успешно' : 'ошибка') : (r.ok ? 'успешно' : 'ошибка'); } },
            { t: 'Длилось', f: function (r) { return r.sec == null ? 'идёт' : r.sec + ' с'; } }, { t: 'Что сделал', k: 'note' }], j.runs, { min: 720 }) : null]);
        var p = pager(pg, j.more ? pg + 1 : pg, function (x) { pg = x; load(); }); if (p) out.appendChild(p);
      }).catch(function (e) { errorBox(out, e, load); });
    }
    load();
  }

  /* ================= «Финансы → Хранилище дел» (Владелец и Бухгалтер, код входа в «Финансы») ================= */
  var VS = { q: {} };
  function vault(box) {
    clear(box);
    if (!FIN) { box.appendChild(h('div.vd-note.vd-note--info', { text: 'Хранилище дел видят только Владелец и Бухгалтер.' })); return; }
    var names = ['no', 'fio', 'vin', 'cad', 'inn', 'from', 'to', 'kind'];
    var caps = { no: 20, fio: 120, vin: 20, cad: 30, inn: 14, from: 10, to: 10, kind: 7 };
    var labels = { no: 'Номер дела / заявки', fio: 'ФИО', vin: 'VIN', cad: 'Кадастровый номер', inn: 'ИНН', from: 'С даты', to: 'По дату', kind: 'Вид' };
    var fl = h('div.vdo-fl'), out = h('div.vdo-list'), set = h('div'), notice = h('p.vd-help', { role: 'status' });
    var disposed = false, observer = null, owned = [], pending = Object.create(null), latest = null;
    var I = { no: input(VS.q.no || '', { placeholder: 'ВС-64-000123 или № заявки', 'aria-label': 'Номер' }), fio: input(VS.q.fio || '', { placeholder: 'Фамилия или ФИО полностью', 'aria-label': 'ФИО' }),
      vin: input(VS.q.vin || '', { placeholder: '17 знаков', 'aria-label': 'VIN' }), cad: input(VS.q.cad || '', { placeholder: '77:01:0001001:1234', 'aria-label': 'Кадастровый номер' }),
      inn: input(VS.q.inn || '', { placeholder: '10 или 12 цифр', 'aria-label': 'ИНН', inputmode: 'numeric' }), from: input(VS.q.from || '', { type: 'date', 'aria-label': 'С даты' }), to: input(VS.q.to || '', { type: 'date', 'aria-label': 'По дату' }) };
    var kind = select([['', 'Все'], ['realty', 'Недвижимость'], ['auto', 'Авто'], ['company', 'Компании (1 ₽)']], VS.q.kind || '', { 'aria-label': 'Вид' });
    I.kind = kind;
    add(fl, [field('Номер дела / заявки', I.no), field('ФИО', I.fio, 'фамилия — по маске; ФИО полностью — точно'), field('VIN', I.vin), field('Кадастровый номер', I.cad), field('ИНН', I.inn), field('С', I.from, 'Московская дата решения'), field('По', I.to, 'Включительно, по московскому времени'), field('Вид', kind)]);
    var go = btn('Найти', submit, '.vd-btn--main', 'search');
    add(box, [card('Хранилище дел проверок', [h('p.vd-tx2', { text: 'Поиск дел проверок значка «Собственник» и компаний (1 ₽) — по признаку, до 20 результатов. Сведения о копии и сроке хранения берутся из записи дела; доступность файла проверяется отдельно.' }), fl, h('div.vdo-acts', { style: 'justify-content:flex-start' }, [go]), notice, out], { q: 'ob_vault' }), set]); fixQ(box);
    for (var node = out; node; node = node.parentNode) owned.push(node);
    function dispose() { if (disposed) return; disposed = true; if (observer) observer.disconnect(); }
    function removed(records) {
      records.forEach(function (record) {
        Array.prototype.forEach.call(record.removedNodes || [], function (node) {
          if (owned.indexOf(node) !== -1 || (node.contains && node.contains(out))) dispose();
        });
      });
    }
    function active() {
      if (disposed) return false;
      if (observer) removed(observer.takeRecords());
      if (!out.isConnected || !box.contains(out)) dispose();
      return !disposed;
    }
    if (typeof MutationObserver === 'function' && D.documentElement) {
      observer = new MutationObserver(removed);
      observer.observe(D.documentElement, { childList: true, subtree: true });
    }
    function values() { var p = {}; names.forEach(function (k) { p[k] = I[k].value; }); return p; }
    function key(p) { return JSON.stringify(names.map(function (k) { return p[k]; })); }
    function blank(v) { return /^[\u0009-\u000D\u0020\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000]*$/.test(v); }
    function validUnicode(v) {
      for (var i = 0; i < v.length; i++) {
        var c = v.charCodeAt(i);
        if (c >= 0xD800 && c <= 0xDBFF) { var next = v.charCodeAt(++i); if (!(next >= 0xDC00 && next <= 0xDFFF)) return false; }
        else if (c >= 0xDC00 && c <= 0xDFFF) return false;
      }
      return true;
    }
    function dateOk(v) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
      var p = v.split('-').map(Number), y = p[0], m = p[1], day = p[2];
      var days = [31, y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
      return y > 0 && m >= 1 && m <= 12 && day >= 1 && day <= days[m - 1];
    }
    function say(text, bad) { notice.textContent = text; notice.setAttribute('role', bad ? 'alert' : 'status'); }
    function validate(p) {
      for (var i = 0; i < names.length; i++) {
        var k = names[i], v = p[k];
        if (typeof v !== 'string' || !validUnicode(v) || Array.from(v).length > caps[k]) {
          say('Проверьте поле «' + labels[k] + '»: допустим текст не длиннее ' + caps[k] + ' символов.', true);
          I[k].focus(); return false;
        }
      }
      if (['', 'realty', 'auto', 'company'].indexOf(p.kind) === -1) { say('Выберите вид дела из списка.', true); kind.focus(); return false; }
      for (var d of ['from', 'to']) {
        var nativeValidity = I[d].validity;
        if ((nativeValidity && (nativeValidity.valid === false || nativeValidity.badInput === true)) || (!blank(p[d]) && !dateOk(p[d]))) { say('Проверьте поле «' + labels[d] + '»: нужна существующая дата ГГГГ-ММ-ДД.', true); I[d].focus(); return false; }
      }
      if (!blank(p.from) && !blank(p.to) && p.from > p.to) { say('Дата «С» не должна быть позже даты «По».', true); I.from.focus(); return false; }
      if (!names.some(function (k) { return k !== 'kind' && !blank(p[k]); })) { say('Укажите хотя бы один признак: номер, ФИО, VIN, кадастровый номер, ИНН или дату. Одного вида дела недостаточно.', true); I.no.focus(); return false; }
      // Send the original strings. PHP remains authoritative for vslText and Core normalization.
      return true;
    }
    function malformed() { var e = new Error('Не удалось прочитать результаты поиска. Повторите запрос позже.'); e.code = 'VAULT_SEARCH_RESPONSE'; return e; }
    function record(v) { return v !== null && typeof v === 'object' && !Array.isArray(v); }
    function checked(j) {
      if (!record(j) || !Array.isArray(j.rows) || j.rows.length > 20 || j.limit !== 20 || typeof j.limit_reached !== 'boolean' || j.limit_reached !== (j.rows.length === 20)) throw malformed();
      var ids = Object.create(null);
      j.rows.forEach(function (r) {
        if (!record(r) || !Number.isSafeInteger(r.id) || r.id < 1 || ids[r.id] || ['realty', 'auto', 'company'].indexOf(r.kind) === -1 || typeof r.file !== 'boolean' || typeof r.hold !== 'boolean') throw malformed();
        ids[r.id] = true;
        ['case_no', 'kind_t', 'result', 'decided', 'fio', 'keep_until'].forEach(function (k) { if (typeof r[k] !== 'string') throw malformed(); });
        if (r.image_until !== null && typeof r.image_until !== 'string') throw malformed();
      });
      return j;
    }
    function updateButton() { if (active()) go.disabled = !!pending[key(values())]; }
    function changed() {
      if (!active()) return;
      latest = null;
      clear(out); out.setAttribute('aria-busy', 'false');
      say('Параметры изменены. Нажмите «Найти», чтобы выполнить поиск.', false); updateButton();
    }
    function render(j) {
      clear(out);
      if (!j.rows.length) { say('По этим признакам ничего не найдено.', false); return; }
      say(j.limit_reached ? 'Показаны первые 20 результатов. Их может быть больше — уточните признаки поиска.' : 'Найдено дел: ' + j.rows.length + '.', false);
      j.rows.forEach(function (r) {
        var copy = r.file ? ' · в деле указана копия документа' + (r.image_until ? ' до ' + r.image_until : '') : ' · копия документа не указана';
        out.appendChild(h('div.vdo-row', null, [h('div', null, [h('div.vdo-row__t', { text: r.case_no + ' · ' + r.kind_t + ' · ' + r.fio }),
          h('div.vdo-row__m', null, [st(r.kind === 'company' ? CST : ST, r.result), ' решение ' + r.decided + ' · срок хранения в записи до ' + r.keep_until + copy + (r.hold ? ' · УДЕРЖАНИЕ' : '')])]),
          h('div.vdo-acts', null, [btn('Открыть', function () { if (active()) openCase(r.id); }, '.vd-btn--main', 'doc')])]));
      });
    }
    function submit() {
      if (!active()) return;
      var p = values(), signature = key(p);
      if (!validate(p)) { latest = null; clear(out); out.setAttribute('aria-busy', 'false'); return; }
      if (pending[signature]) return;
      VS.q = p;
      var request = { key: signature, query: p }; pending[signature] = request; latest = request;
      loading(out); out.setAttribute('aria-busy', 'true'); say('Выполняется поиск…', false); updateButton();
      Promise.resolve().then(function () {
        if (!active()) return;
        return get('vault_search', request.query);
      }).then(function (j) {
        if (!active() || latest !== request || key(values()) !== request.key) return;
        render(checked(j));
      }).catch(function (e) {
        if (!active() || latest !== request || key(values()) !== request.key) return;
        say('Поиск не завершён. Результаты не получены.', true);
        errorBox(out, e && typeof e.code !== 'undefined' ? e : malformed(), function () { if (active()) submit(); });
      }).then(function () {
        delete pending[request.key];
        if (!active()) return;
        if (latest === request) {
          out.setAttribute('aria-busy', 'false');
          if (key(values()) !== request.key) { clear(out); say('Параметры изменены. Нажмите «Найти», чтобы выполнить поиск.', false); }
        }
        updateButton();
      });
    }
    names.forEach(function (k) {
      I[k].addEventListener('input', changed); I[k].addEventListener('change', changed);
      I[k].addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.isComposing && !e.repeat) { e.preventDefault(); submit(); } });
    });
    if (Object.keys(VS.q).some(function (k) { return VS.q[k]; })) submit();
    else say('Введите хотя бы один признак и нажмите «Найти». Списка всех дел нет.', false);
    settings(set);
  }
  function originalPdfControls(box, caseId, files) {
    if (!files || !files.length) return;
    var seen = {}, slots = [], valid = files.every(function (f) {
      if (['main', 'side2', 'xml', 'sig'].indexOf(f.slot) < 0 || seen[f.slot]) return false;
      seen[f.slot] = true; return true;
    });
    if (!valid) { box.appendChild(h('p.vd-help', { text: 'Сведения об исходных PDF неоднозначны. Скачивание недоступно.' })); return; }
    ['main', 'side2'].forEach(function (slot) { if (files.some(function (f) { return f.slot === slot && f.type === 'pdf'; })) slots.push(slot); });
    if (!slots.length) return;
    var id = typeof caseId === 'number' && isFinite(caseId) && Math.floor(caseId) === caseId ? String(caseId) : (typeof caseId === 'string' ? caseId : '');
    if (!/^[1-9][0-9]{0,15}$/.test(id) || (id.length === 16 && id > '9007199254740991')) {
      box.appendChild(h('p.vd-help', { text: 'Не удалось проверить номер дела для скачивания исходного PDF.' })); return;
    }
    var controls = h('div.vdo-acts', { style: 'justify-content:flex-start' }), buttons = [], busy = false;
    var status = h('p.vd-help', { role: 'status', 'aria-live': 'polite' });
    function blocked() { return DEMO || !FIN || !!(root && root.getAttribute('data-viewas')); }
    function blockedText() { return DEMO ? 'В демо исходные PDF не скачиваются.' : 'В режиме просмотра исходные PDF не скачиваются.'; }
    function present() { return D.documentElement.contains(box); }
    function say(text, bad) { status.textContent = text; status.setAttribute('role', bad ? 'alert' : 'status'); }
    function setBusy(on) { busy = on; buttons.forEach(function (b) { b.disabled = on || blocked(); }); }
    function unavailable(message) { var e = new Error(message || 'Исходный PDF недоступен. Повторите запрос кнопкой после устранения причины.'); e.originalPdf = true; return e; }
    function cancelled() { var e = new Error('Скачивание отменено.'); e.name = 'AbortError'; return e; }
    function cancelBody(body) { if (body && typeof body.cancel === 'function') { try { var p = body.cancel(); if (p && p.catch) p.catch(function () {}); } catch (_) {} } }
    function readBody(response, limit, active) {
      if (!response.body || typeof response.body.getReader !== 'function') return Promise.reject(unavailable('Браузер не поддерживает загрузку исходного PDF.'));
      var reader = response.body.getReader(), parts = [], length = 0;
      function next() {
        if (!active()) return Promise.reject(cancelled());
        return reader.read().then(function (part) {
          if (!active()) throw cancelled();
          if (part.done) { var bytes = new Uint8Array(length), offset = 0; parts.forEach(function (p) { bytes.set(p, offset); offset += p.byteLength; }); return bytes; }
          length += part.value.byteLength;
          if (length > limit) throw unavailable('Ответ превышает допустимый размер исходного PDF.');
          parts.push(part.value); return next();
        });
      }
      return next().then(function (bytes) { reader.releaseLock(); return bytes; }, function (e) { cancelBody(reader); reader.releaseLock(); throw e; });
    }
    function responseBytes(response, active) {
      var type = (response.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
      if (type === 'application/json' || /\+json$/.test(type)) return readBody(response, 32768, active).then(function (bytes) {
        var data;
        try { data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)); } catch (_) { throw unavailable(); }
        var error = data && data.error;
        if (error && error.code === 'CODE_REQUIRED') throw unavailable('Обновите финансовый допуск и нажмите кнопку скачивания ещё раз.');
        throw unavailable(error && typeof error.message === 'string' && error.message.trim() ? error.message.slice(0, 300) : 'Исходный PDF недоступен.');
      });
      var size = response.headers.get('Content-Length');
      if (response.status !== 200 || type !== 'application/pdf' || !/^[1-9][0-9]*$/.test(size || '') || Number(size) > 10485760) {
        cancelBody(response.body); return Promise.reject(unavailable());
      }
      return readBody(response, 10485760, active).then(function (bytes) {
        if (bytes.byteLength !== Number(size) || bytes.byteLength < 5 || bytes[0] !== 37 || bytes[1] !== 80 || bytes[2] !== 68 || bytes[3] !== 70 || bytes[4] !== 45) throw unavailable();
        return bytes;
      });
    }
    function download(slot) {
      if (busy || !present()) return;
      if (blocked()) { say(blockedText(), true); return; }
      if (typeof fetch !== 'function' || typeof Blob !== 'function' || typeof URL === 'undefined' || typeof URL.createObjectURL !== 'function' || typeof URL.revokeObjectURL !== 'function') { say('Браузер не поддерживает загрузку исходного PDF.', true); return; }
      var controller = typeof AbortController === 'function' ? new AbortController() : null, observer = null, disposed = false;
      function active() { return !disposed && present() && !blocked(); }
      if (typeof MutationObserver === 'function') {
        observer = new MutationObserver(function () { if (!present()) { disposed = true; if (controller) controller.abort(); } });
        observer.observe(D.documentElement, { childList: true, subtree: true });
      }
      setBusy(true); say('Готовим исходный PDF к скачиванию…', false);
      var options = { method: 'GET', credentials: 'same-origin', mode: 'same-origin', cache: 'no-store', redirect: 'error', headers: { Accept: 'application/pdf, application/json' } };
      if (controller) options.signal = controller.signal;
      Promise.resolve().then(function () {
        if (!active()) throw cancelled();
        return fetch(API + '?action=vault_original_pdf&id=' + encodeURIComponent(id) + '&slot=' + encodeURIComponent(slot), options);
      }).then(function (response) {
        if (!active()) { cancelBody(response.body); throw cancelled(); }
        return responseBytes(response, active);
      }).then(function (bytes) {
        if (!active()) throw cancelled();
        var url = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' })), link = null;
        try {
          link = D.createElement('a'); link.href = url; link.download = 'delo-' + id + '-original-' + slot + '.pdf'; link.hidden = true;
          D.body.appendChild(link); link.click();
        } finally { if (link && link.parentNode) link.parentNode.removeChild(link); setTimeout(function () { URL.revokeObjectURL(url); }, 1000); }
        if (active()) say('Файл передан браузеру для скачивания.', false);
      }).catch(function (e) {
        if (!present()) return;
        if (blocked()) say(blockedText(), true);
        else if (!disposed) say(e && e.originalPdf ? e.message : 'Не удалось скачать исходный PDF. Повторите запрос кнопкой.', true);
      }).then(function () { if (observer) observer.disconnect(); setBusy(false); });
    }
    slots.forEach(function (slot) {
      var b = btn('Скачать исходный PDF (' + (slot === 'main' ? 'основной документ' : 'обратная сторона') + ')', function () { download(slot); }, '.vd-btn--ghost');
      buttons.push(b); controls.appendChild(b);
    });
    setBusy(false); say(blocked() ? blockedText() : 'В деле указан PDF. Доступность исходного файла проверяется при скачивании.', false);
    add(box, [controls, status]);
  }
  function openCase(id) {
    var wrap = h('div.vd-stack'); loading(wrap);
    var close = dialog('Дело', wrap, [{ t: 'Закрыть' }]);
    get('vault_open', { id: id }).then(function (j) {
      clear(wrap); var c = j.case, P = j.data || {}, pd = P.pd || {};
      var kv = h('div.vdo-kv', null, [h('b', { text: 'Дело' }), h('span', { text: c.case_no + ' · ' + c.kind_t }), h('b', { text: 'Итог' }), st(ST, c.result), h('b', { text: 'Решение' }), h('span', { text: c.decided + ((P.decided_by) ? ' (сотрудник)' : ' (бот)') }),
        h('b', { text: 'Хранится до' }), h('span', { text: c.keep_until + (c.image_until ? ' · копия документа до ' + c.image_until : ' · копии документа нет') }), c.hold ? h('b', { text: 'Удержание' }) : null, c.hold ? h('span', { text: c.hold_reason || 'да' }) : null]);
      if (c.kind === 'company') add(kv, [h('b', { text: 'ИНН компании / плательщика' }), h('span', { text: (P.inn || '—') + ' / ' + (P.payer_inn || '—') }), h('b', { text: 'ОГРН плательщика' }), h('span', { text: P.payer_ogrn || '—' }), h('b', { text: 'Код / дата платежа' }), h('span', { text: (P.code || '') + ' / ' + (P.doc_date || '—') })]);
      else add(kv, [h('b', { text: 'ФИО в документе' }), h('span', { text: (pd.holders ? pd.holders.join('; ') : pd.owner) || '—' }), h('b', { text: 'ФИО в профиле' }), h('span', { text: P.profile_fio || '—' }),
        pd.address ? h('b', { text: 'Адрес' }) : null, pd.address ? h('span', { text: pd.address }) : null, pd.cad ? h('b', { text: 'Кадастровый номер' }) : null, pd.cad ? h('span', { text: pd.cad }) : null,
        pd.vin ? h('b', { text: 'VIN / госномер' }) : null, pd.vin ? h('span', { text: pd.vin + (pd.plate ? ' / ' + pd.plate : '') }) : null, h('b', { text: 'Причина' }), h('span', { text: P.reason_text || '—' }),
        h('b', { text: 'Согласие' }), h('span', { text: 'редакция ' + (P.consent_ver || '—') + (P.consent_off ? ' · ОТОЗВАНО' : '') })]);
      var docBox = h('div.vdo-doc', null, [h('b', { text: 'Копия документа' })]);
      var fileRefs = Array.isArray(j.files) && j.files.every(function (f) {
        return f && typeof f === 'object' && !Array.isArray(f) && typeof f.slot === 'string' && f.slot !== '' && ['webp', 'pdf', 'xml', 'sig'].indexOf(f.type) !== -1;
      }) ? j.files : null;
      var pdfReference = fileRefs && fileRefs.some(function (f) { return f && f.type === 'pdf'; });
      if (typeof j.preview === 'string' && j.preview.indexOf('data:image/jpeg;base64,') === 0) docBox.appendChild(h('img', { src: j.preview, alt: 'Копия документа', style: 'max-width:100%;border-radius:8px' }));
      else if (DEMO && c.kind !== 'company') docBox.appendChild(paper(c.kind));
      else docBox.appendChild(h('p.vd-help', { text: c.kind === 'company' ? 'Для проверки компании в карточке показаны сведения о платеже.'
        : fileRefs === null ? 'Не удалось прочитать сведения о копии документа.'
        : !fileRefs.length ? 'В деле нет ссылки на копию документа.'
        : pdfReference ? 'В деле указана копия PDF. Предпросмотр PDF не поддерживается.'
        : 'В деле указана копия документа; предпросмотр недоступен.' }));
      originalPdfControls(docBox, c.id, fileRefs);
      var M = (P.match || []).length ? table([{ t: 'Что', f: function (x) { return FN[x.f] || x.f; } }, { t: 'Документ', k: 'src' }, { t: 'Профиль / объявление', k: 'ad' }, { t: 'Итог', f: function (x) { return st(RES, x.res); } }], P.match, { min: 480 }) : null;
      var L = table([{ t: 'Когда', k: 'at' }, { t: 'Кто', f: function (r) { return { owner: 'Владелец', accountant: 'Бухгалтер' }[r.role] || r.role; } }, { t: 'Что', f: function (r) { return r.act + ': ' + r.what; } }], j.log, { min: 480 });
      add(wrap, [h('div.vdo-grid', null, [docBox, h('div', null, [kv, M ? sec('Сверка') : null, M])]), sec('Журнал дела'), L,
        h('div.vdo-acts', { style: 'justify-content:flex-start' }, [
          (function () { var a = h('a.vd-btn.vd-btn--main', { href: API + '?action=vault_pdf&id=' + encodeURIComponent(c.id), download: '', text: 'Скачать отчёт по делу (PDF/HTML)' }); if (DEMO) a.addEventListener('click', function (e) { e.preventDefault(); toast('В демо отчёт не скачивается.'); }); return a; })(),
          btn('Переслать в госорган', function () { forward(c, j.official_from); }, '.vd-btn--ghost', 'send'),
          OWNER ? btn(c.hold ? 'Снять удержание' : 'Поставить удержание', function () { hold(c); }, '.vd-btn--ghost', 'shield') : null])]);
      wrap.appendChild(h('p.vd-help', { text: 'Скачивание выдаёт отчёт по делу. Оригинальные PDF, указанные в деле, в этот файл не включены.' }));
      if (j.pdf_ready !== true) wrap.appendChild(h('p.vd-help', { text: 'Если PDF-генератор недоступен, сервер выдаёт отчёт в HTML. Его можно открыть и выбрать «Печать → Сохранить как PDF».' }));
      fixQ(wrap);
    }).catch(function (e) { errorBox(wrap, e); });
    function hold(c) {
      var why = input(c.hold_reason || '', { maxlength: '200', 'aria-label': 'Основание', placeholder: 'например: запрос ОМВД № 123 от 01.11.2026' });
      dialog(c.hold ? 'Снять удержание' : 'Поставить удержание', h('div.vd-stack', null, [h('p', { text: c.hold ? 'Сроки хранения снова начнут действовать: копия и дело удалятся по сроку.' : 'Пока стоит удержание, дело и копия документа не удаляются по сроку (запрос органа, спор, подозрение на подделку).' }), c.hold ? null : field('Основание', why)]),
        [{ t: 'Отмена' }, { t: c.hold ? 'Снять' : 'Поставить', main: true, fn: function () { post('vault_hold', { id: c.id, on: !c.hold, reason: why.value }).then(function () { toast('Готово'); if (close) close(); openCase(c.id); }).catch(fail); } }]);
    }
  }
  function forward(c, from) {
    var to = input('', { type: 'email', 'aria-label': 'Адрес получателя', placeholder: 'адрес из официального запроса' }), ag = input('', { maxlength: '160', 'aria-label': 'Орган', placeholder: 'например: ОМВД России по району Пример г. Москвы' });
    var no = input('', { maxlength: '60', 'aria-label': 'Номер запроса' }), dt = input('', { type: 'date', 'aria-label': 'Дата запроса' }), note = h('textarea.vd-in', { rows: '3', maxlength: '500', 'aria-label': 'Сопроводительный текст' });
    var chk = h('input', { type: 'checkbox', id: 'vdoChk' });
    dialog('Переслать дело ' + c.case_no, h('div.vd-stack', null, [
      h('p.vd-help', null, ['Письмо уйдёт ОФИЦИАЛЬНО с адреса ', h('b', { text: from || '(не задан — «Настройки хранилища»)' }), ', копия — Владельцу и Бухгалтеру. Нужен код из письма. ', qa('ob_fwd')]),
      h('div.vdo-fl', null, [field('Адрес получателя (госорган)', to), field('Орган', ag), field('Номер запроса', no), field('Дата запроса', dt)]), field('Сопроводительный текст (необязательно)', note),
      h('label.vd-chk', { for: 'vdoChk' }, [chk, ' Адрес проверен по официальному запросу (нужно, если адрес не на gov.ru и т. п.)']),
      h('p.vd-help', { text: 'Основание передачи — ст. 6 ч. 1 п. 2 152-ФЗ (исполнение закона по запросу органа). На дело ставится удержание — оно не удалится по сроку.' })]),
      [{ t: 'Отмена' }, { t: 'Отправить', main: true, fn: function () {
        if (!to.value || !ag.value || !no.value || !dt.value) { toast('Заполните адрес, орган, номер и дату запроса'); return false; }
        post('vault_forward', { id: c.id, to: to.value, agency: ag.value, req_no: no.value, req_date: dt.value, note: note.value, checked: chk.checked }).then(function (x) { toast(x.msg); }).catch(fail);
      } }]);
  }
  function settings(box) {
    get('vault_settings').then(function (j) {
      clear(box);
      var f = input(j.official_from, { type: 'email', 'aria-label': 'Официальный адрес отправки', placeholder: 'official@viksale.ru', disabled: !j.owner });
      var rows = [h('div.vdo-kv', null, [h('b', { text: 'Сроки' }), h('span', { text: 'дело — ' + j.case_days + ' дн., копия документа — ' + j.image_days + ' дн. (меняет Владелец: «Значки → Выключатели → Числа»)' }),
        h('b', { text: 'PDF' }), h('span', { text: j.pdf_ready ? 'генератор установлен' : 'не установлен — дело скачивается HTML' }), h('b', { text: 'Резервная копия' }), h('span', { text: j.backup_last ? 'последняя ' + j.backup_last + ' (шифр отдельным ключом)' : 'ещё не делалась' })]),
        h('div.vdo-fl', null, [field('Официальный адрес отправки', f, 'с него уходят ответы госорганам; только @viksale.ru', 'ob_mail')])];
      if (j.owner) rows.push(h('div.vdo-acts', { style: 'justify-content:flex-start' }, [btn('Сохранить адрес', function () { post('vault_settings_save', { official_from: f.value.trim() }).then(function () { toast('Сохранено'); }).catch(fail); }, '.vd-btn--sm', 'check')]));
      if (j.blocked.length) rows.push(h('div', null, [sec('Закрыт доступ (защита от выгрузки)')].concat(j.blocked.map(function (b) { return h('div.vdo-row', null, [h('div', { text: 'Сотрудник id ' + b.admin_id + ' — до ' + b.until }), j.owner ? btn('Открыть доступ', function () { post('vault_unblock', { admin_id: b.admin_id }).then(function () { toast('Доступ открыт'); settings(box); }).catch(fail); }, '.vd-btn--sm.vd-btn--ghost') : null]); }))));
      box.appendChild(card('Настройки хранилища', rows, { q: 'ob_vset' })); fixQ(box);
    }).catch(function (e) { errorBox(box, e); });
  }

  /* ================= «Финансы → Реквизиты для проверки 1 ₽» ================= */
  function payto(box) {
    clear(box);
    if (!FIN) { box.appendChild(h('div.vd-note.vd-note--info', { text: 'Реквизиты меняют только Владелец и Бухгалтер.' })); return; }
    var names = ['name', 'inn', 'acc', 'bank', 'bik', 'corr', 'purpose'];
    var out = h('div.vd-stack'), I = {}, labels = {}, save, status, note, busy = false, disposed = false, revision = 0;
    var readOnly = !!(root && root.getAttribute('data-viewas'));
    var controller = typeof AbortController === 'function' ? new AbortController() : null;
    var observer = null, owned = [], lastConfirmed = false;
    add(box, card('Реквизиты для проверки компании 1 ₽', [out], { q: 'ob_payto' })); fixQ(box);
    for (var node = out; node; node = node.parentNode) owned.push(node);
    function dispose() {
      if (disposed) return;
      disposed = true;
      if (observer) observer.disconnect();
      if (controller) controller.abort();
    }
    function removed(records) {
      records.forEach(function (record) {
        Array.prototype.forEach.call(record.removedNodes || [], function (node) {
          if (owned.indexOf(node) !== -1 || (node.contains && node.contains(out))) dispose();
        });
      });
    }
    function active() {
      if (disposed) return false;
      if (observer) removed(observer.takeRecords());
      if (!out.isConnected || !box.contains(out)) dispose();
      return !disposed;
    }
    if (typeof MutationObserver === 'function' && D.documentElement) {
      observer = new MutationObserver(removed);
      observer.observe(D.documentElement, { childList: true, subtree: true });
    }
    function problem(code, message) { var e = new Error(message); e.code = code; return e; }
    function cancelled() { return problem('PAYTO_CANCELLED', 'Подтверждение отменено. Введённые значения оставлены в форме.'); }
    function changed() { return problem('PAYTO_CHANGED', 'Форма изменилась во время подтверждения. Проверьте значения и нажмите «Сохранить» ещё раз.'); }
    function malformed() { return problem('PAYTO_RESPONSE', 'Не удалось прочитать ответ сервера о реквизитах.'); }
    function record(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
    function checkedGet(j) {
      if (!record(j) || !Array.isArray(j.fields) || j.fields.length !== names.length || typeof j.ready !== 'boolean' || typeof j.flag !== 'boolean' || typeof j.example !== 'string') throw malformed();
      var seen = Object.create(null);
      j.fields.forEach(function (f) {
        if (!record(f) || names.indexOf(f.name) === -1 || seen[f.name] || typeof f.label !== 'string' || !f.label || typeof f.hint !== 'string' || typeof f.v !== 'string' || typeof f.ok !== 'boolean') throw malformed();
        seen[f.name] = true;
      });
      return j;
    }
    function checkedSave(j) {
      if (!record(j) || j.ok !== true || typeof j.ready !== 'boolean' || typeof j.flag !== 'boolean') throw malformed();
      return j;
    }
    function stateText(j) {
      return (j.ready ? 'Реквизиты заполнены.' : 'Реквизиты заполнены не полностью или требуют исправления.')
        + ' Переключатель «Проверка компании переводом 1 ₽» ' + (j.flag ? 'включён.' : 'выключен.');
    }
    function setBusy(on) {
      busy = on; out.setAttribute('aria-busy', on ? 'true' : 'false');
      if (save) save.disabled = on || readOnly;
    }
    function say(text, bad) {
      if (!active() || !status) return;
      status.textContent = text; status.className = 'vd-note' + (bad ? ' vd-note--bad' : ' vd-note--info');
      status.setAttribute('role', bad ? 'alert' : 'status'); status.hidden = !text;
    }
    function values() { var p = {}; names.forEach(function (k) { p[k] = I[k].value; }); return p; }
    function unchanged(snapshot, version) {
      return revision === version && names.every(function (k) { return I[k] && I[k].value === snapshot[k]; });
    }
    function normalized(k, v) {
      // Match PHP's Unicode whitespace and default trim; FEFF is not whitespace.
      return v.replace(/[\u0009-\u000D\u0020\u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000]+/g, k === 'name' || k === 'bank' || k === 'purpose' ? ' ' : '')
        .replace(/^[\u0000\u0009\u000A\u000B\u000D\u0020]+|[\u0000\u0009\u000A\u000B\u000D\u0020]+$/g, '');
    }
    function validate(snapshot) {
      var p = {}, errors = [], first = '';
      var patterns = { inn: /^\d{12}$/, acc: /^40802\d{15}$/, bik: /^04\d{7}$/, corr: /^301\d{17}$/ };
      names.forEach(function (k) {
        var v = normalized(k, snapshot[k]), length = Array.from(v).length, ok = true;
        p[k] = v;
        if (v) {
          if (k === 'name' || k === 'bank') ok = length >= (k === 'name' ? 5 : 3) && length <= 160;
          else if (k === 'purpose') ok = length <= 300 && v.indexOf('{code}') !== -1;
          else ok = patterns[k].test(v);
        }
        if (!ok) { errors.push(labels[k]); if (!first) first = k; }
      });
      if (p.corr && p.bik && p.corr.slice(-3) !== p.bik.slice(-3)) { errors.push('Корреспондентский счёт не сходится с БИК'); if (!first) first = 'corr'; }
      if (errors.length) {
        say('Проверьте: ' + errors.join(', ') + '. В назначении нужен {code}, длина — не больше 300 символов.', true);
        if (I[first] && I[first].focus) I[first].focus();
        return null;
      }
      return p;
    }
    // The same dashboard transport/confirmation guards, owned only by this screen.
    // The shared ownerbadge/vault post helper is deliberately unchanged.
    function send(payload, snapshot, version) {
      return Promise.resolve().then(function () {
        if (!active()) throw cancelled();
        if (!unchanged(snapshot, version)) throw changed();
        return req(API + '?action=payto_save', { method: 'POST', body: { fields: payload } });
      }).catch(function (e) {
        if (!active()) throw cancelled();
        if (e.code !== 'CONFIRM_REQUIRED' || typeof U.codeDialog !== 'function') throw e;
        if (!unchanged(snapshot, version)) throw changed();
        return new Promise(function (resolve, reject) {
          var settled = false;
          U.codeDialog('confirm', function () {
            if (settled) return; settled = true;
            if (!active()) { reject(cancelled()); return; }
            if (!unchanged(snapshot, version)) { reject(changed()); return; }
            send(payload, snapshot, version).then(resolve, reject);
          }, function () {
            if (settled) return; settled = true; reject(cancelled());
          }, controller ? controller.signal : undefined);
        });
      });
    }
    function readAfterSave(snapshot, version) {
      say('Сохранение подтверждено. Загружаем сохранённые значения…', false);
      Promise.resolve().then(function () { if (!active()) throw cancelled(); return get('payto'); }).then(function (j) {
        if (!active()) return;
        j = checkedGet(j);
        if (unchanged(snapshot, version)) render(j, 'Сохранение подтверждено.');
        else {
          note.textContent = stateText(j);
          say('Сохранение подтверждено. В форме есть новые несохранённые изменения.', false);
        }
        setBusy(false);
      }).catch(function () {
        if (!active()) return;
        setBusy(false);
        say('Сохранение подтверждено, но перечитать реквизиты не удалось. Введённые значения оставлены в форме.', true);
      });
    }
    function submit() {
      if (!active() || busy || readOnly) return;
      var snapshot = values(), version = revision, payload = validate(snapshot);
      if (!payload) return;
      setBusy(true); say('Проверяем сохранение. Если нужен код, подтвердите действие в окне.', false);
      send(payload, snapshot, version).then(function (j) {
        if (!active()) return;
        j = checkedSave(j); lastConfirmed = true; note.textContent = stateText(j);
        if (unchanged(snapshot, version)) readAfterSave(snapshot, version);
        else { setBusy(false); say('Сохранены значения на момент нажатия. В форме есть новые несохранённые изменения.', false); }
      }).catch(function (e) {
        if (!active()) return;
        setBusy(false);
        if (!e || (typeof e.code !== 'string' && typeof e.code !== 'number')) e = problem('PAYTO_UNCONFIRMED', 'Не удалось подтвердить сохранение.');
        if (e.code === 'PAYTO_CANCELLED' || e.code === 'PAYTO_CHANGED') say(e.message, false);
        else say((e && e.message ? e.message : 'Не удалось подтвердить сохранение.') + ' Введённые значения оставлены в форме. Автоматического повтора нет.', true);
      });
    }
    function render(j, message) {
      clear(out); I = {}; labels = {};
      note = h('p.vdo-note' + (j.ready ? '' : '.vdo-note--bad'), { text: stateText(j) });
      out.appendChild(note);
      var fl = h('div.vdo-fl');
      j.fields.forEach(function (f) {
        labels[f.name] = f.label;
        I[f.name] = f.name === 'purpose' ? h('textarea.vd-in', { rows: '2', 'aria-label': f.label })
          : input(f.v, { 'aria-label': f.label, inputmode: ['inn', 'acc', 'bik', 'corr'].indexOf(f.name) > -1 ? 'numeric' : null });
        if (f.name === 'purpose') I[f.name].value = f.v;
        I[f.name].disabled = readOnly;
        I[f.name].addEventListener('input', function () {
          revision++;
          if (lastConfirmed) say('В форме есть несохранённые изменения.', false);
        });
        var help = q('ob_pt_' + f.name, f.label); help.setAttribute('data-help', HELPS);
        if (U.HINTS) U.HINTS['ob_pt_' + f.name] = [f.label, f.hint];
        var lbl = h('label.vd-field', null, [h('span', null, [f.label + ' ', help]), I[f.name], f.v && !f.ok ? h('small.vd-help', { text: 'неверный формат', style: 'color:var(--bad-tx)' }) : null]);
        if (f.name === 'purpose' || f.name === 'bank' || f.name === 'name') lbl.style.flexBasis = '100%';
        fl.appendChild(lbl);
      });
      status = h('div.vd-note.vd-note--info', { role: 'status', hidden: true });
      save = btn('Сохранить (код из письма)', submit, '.vd-btn--main', 'key');
      add(out, [fl, h('p.vd-help', { text: 'Пример назначения: ' + j.example }), status,
        h('div.vdo-acts', { style: 'justify-content:flex-start' }, [save]),
        h('p.vd-help', { text: readOnly ? 'Просмотр глазами роли: сохранение недоступно.' : 'Изменение реквизитов — финансовое действие: код из письма, запись в «Журнал финансовых действий» и журнал Владельца.' })]);
      setBusy(false); if (message) say(message, false);
    }
    loading(out); setBusy(true);
    Promise.resolve().then(function () { if (!active()) throw cancelled(); return get('payto'); }).then(function (j) {
      if (!active()) return;
      render(checkedGet(j), '');
    }).catch(function (e) {
      if (!active()) return;
      if (!e || (typeof e.code !== 'string' && typeof e.code !== 'number')) e = malformed();
      setBusy(false); errorBox(out, e, function () { if (active()) payto(box); });
    });
  }

  (VD.registerScreen || VD.screen)('ownerbadge', screen);
  (VD.registerScreen || VD.screen)('owner_vault', vault);
  (VD.registerScreen || VD.screen)('owner_req', payto);
  }
  if (window.VSDashPlugins && !Array.isArray(window.VSDashPlugins)) window.VSDashPlugins.push(plug);
  else if (window.VSDash && window.VSDash.ui) plug(window.VSDash);
  else (window.VSDashPlugins = window.VSDashPlugins || []).push(plug);
})();
