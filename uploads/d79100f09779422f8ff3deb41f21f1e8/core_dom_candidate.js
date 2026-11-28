/* ВикСейл — пакет 67 (+59, 54). vs-dash-anim.js v1.0 (17.10.2026) — раздел админки «Анимация» (меню «Контент сайта», ключ anim).  */
!function(){"use strict";(window.VSDashPlugins=window.VSDashPlugins||[]).push((function(e){var n=e.ui;if(n&&e.registerScreen){var t=n.h,a=n.add,i=n.clear,r=n.btn,o=n.card,l=n.dialog,d=n.status,s=e.toast,c=n.fail,u=document,m=u.querySelector("[data-vd-root]"),p=n.safePath&&n.safePath(m.getAttribute("data-anim-api"))||"/api/v7/admin/anim",f=m.getAttribute("data-anim-js")||(e.demo?"../../67_Анимация и праздники/1_Файлы_для_сайта/js/vs-anim.min.js":"/js/vs-anim.min.js"),v=e.role,h="owner"===v||"editor"===v||"admin"===v&&!(!e.can||!e.can(["owner","editor"],"anim")),g="owner"===v||"accountant"===v,b="owner"===v,_={snow:["Снег","decor","Снежинки падают поверх страницы 30 секунд и тают. У посетителя — кнопка «❄» включить/выключить."],garland:["Гирлянда в шапке","decor","Тонкая гирлянда по нижнему краю шапки, огоньки мягко мерцают. Кнопки не перекрывает."],logo:["Украшение логотипа","decor","Маленький колпачок или картинка из Медиатеки на уголке логотипа."],topbar:["Полоска под шапкой","decor","Узкая строка поздравления под шапкой с крестиком. Место под неё резервирует страница — сдвигов нет."],bouquet:["Букет из угла","moment","Карточка с букетом мягко выезжает из правого нижнего угла, поздравляет и сама уходит."],card:["Открытка из угла","moment","Карточка-открытка из угла: картинка, заголовок, текст, одна кнопка. Сама уходит."],scene:["Сценка с Гариком и Никой","moment","Гарик (и Ника) выходят из угла — случайно слева или справа, Гарик держит баннер-«снежок», открытку или звезду с текстом, сверху может появиться облачко с надписью. 6–12 секунд, «×» или Esc. При «уменьшить движение» — без ходьбы. Нет утверждённой картинки персонажа — показывается обычная открытка."],mascot:["Гарик или Ника","moment","Помощник в праздничном образе — карточка из угла. Нужна утверждённая картинка из Медиатеки (папка «Гарик и Ника»). Пока картинки нет — не показывается."]},y={"":"по виду (встроенный пример)",bouquet:"букет тюльпанов (пример)",gift:"подарок (пример)",star:"звезда, сдержанно (пример)",candle:"свеча памяти (пример)"},x=[["home","Главная"],["search","Выдача и поиск"],["ad","Страница объявления"],["lk","Личный кабинет"],["chat","Сообщения"],["shop","Интернет-магазин"],["mail","Письма (картинка в шапке письма)"]],k=[["corner","Угол экрана (справа снизу)"],["page","Вся страница поверх (снег)"],["header","Шапка"],["logo","Логотип"],["topbar","Полоска под шапкой"]],w={snow:"page",garland:"header",logo:"logo",topbar:"topbar",bouquet:"corner",card:"corner",mascot:"corner",scene:"corner"},C=[["any","Любой (всем)"],["f","Женщинам — если пол указан в профиле"],["m","Мужчинам — если пол указан в профиле"]],S=[["snow","Снежок (круглый)"],["card","Открытка"],["star","Открытка-звезда (тихо)"]],q=[["rand","Случайно: слева или справа"],["l","Слева"],["r","Справа"]],E=[["visit","При заходе на страницу"],["first","Первый вход на сайт"],["ad_published","После публикации объявления"],["deal_done","После завершённой сделки"],["cart","Открыл корзину магазина"],["return30","Вернулся после 30 дней"],["vip_birthday","День рождения VIP (если сам указал дату)"]],j=[["all","Все"],["guests","Гости (без входа)"],["new","Новые (до 30 дней)"],["vip","VIP"],["business","Бизнес"],["private","Частные лица"]],P=[["all","Телефон и компьютер"],["phone","Только телефон"],["pc","Только компьютер"]],L=[["visit","Раз за визит"],["day","Раз в день"],["once","Один раз за всё время"],["always","Каждую страницу (только декор)"]],O=[["today","Не показывать до завтра"],["event","Не показывать до конца праздника"],["never","Больше никогда"]],A=["Пн","Вт","Ср","Чт","Пт","Сб","Вс"],V=["","Москва","Санкт-Петербург","Новосибирск","Екатеринбург","Казань","Красноярск","Норильск"],G={anim:["Анимация","Один пульт для всех «живых» мелочей сайта: снег, гирлянда, праздничный логотип, поздравления из угла, Гарик и Ника, полоски-поздравления.\n\nКаждая штука — отдельный бокс со своим выключателем, датами, местом, частотой и статистикой. Общие правила показа (не больше одного поздравления за визит, пауза) защищают посетителя от «ёлки из всплывашек».\n\nМеняют: Владелец, Редактор, Администратор (в режиме наладки). Акции с ВикКойнами — Владелец и Бухгалтер. Каждое изменение — в истории и журнале Владельца."],anim_master:["Праздничный слой на сайте","Главный выключатель. Выключено — на сайте не показывается НИЧЕГО из этого раздела (боксы сохраняются). Нужен на случай жалоб, траура, сбоя.\n\nНа сайте — в течение минуты."],anim_cap:["Общие правила показа","Защита посетителя от навязчивости — действует на все боксы сразу:\n• «Моментов» (поздравлений из угла) за визит — по умолчанию 1;\n• за день — 2;\n• пауза между моментами — 30 минут;\n• показ через 3 секунды после загрузки страницы (не мешает загрузке).\nДекор (снег, гирлянда, логотип) сюда не считается — он тихий и не всплывает."],anim_cap_visit:["Моментов за визит","Сколько поздравлений из угла может увидеть человек за одно посещение. Рекомендуем 1: второе подряд уже раздражает."],anim_cap_day:["Моментов за день","Потолок на сутки по всем боксам. Рекомендуем 2."],anim_cap_gap:["Пауза между моментами, минут","Минимальный перерыв между двумя поздравлениями у одного человека. Рекомендуем 30–60."],anim_cap_delay:["Задержка после загрузки, секунд","Поздравление появляется не сразу, а когда страница уже открылась и человек начал смотреть. Рекомендуем 3–5."],anim_box:["Бокс","Одна анимация, поздравление или плашка. Внутри: выключатель, цель, сценарий простыми словами, где/когда/кому/как часто показывать, предпросмотр, статистика и история."],anim_on:["Выключатель бокса","Включено — бокс работает в свои даты и часы. Выключено — не показывается никогда, настройки сохраняются."],anim_name:["Название","Для сотрудников, посетитель его не видит. Пример: «8 Марта — букет из угла»."],anim_reason:["Повод","Готовый список поводов: праздник, акция, сезон, событие сайта (первое объявление, сделка, возвращение) или другое. По поводу удобно искать боксы и смотреть статистику: что работает лучше — поздравления или акции."],anim_goal:["Для чего включаем","Цель простыми словами: поздравить, напомнить об акции, порадовать постоянных, подсказать новичку. Цель видна в карточке бокса и в журнале — по ней через месяц понятно, сработало ли (смотрите статистику кликов и закрытий). Посетитель цель не видит.\n\nПример: «Поздравить женщин с 8 Марта, ничего не продаём»."],anim_prompt:["Что должно происходить","Опишите действия анимации или персонажа по шагам, как рассказали бы дизайнеру: кто появляется, откуда, что говорит или держит, сколько длится, как уходит, кому и как часто.\n\nПример: «Через 3 секунды из правого угла выходит Гарик с букетом, машет, держит открытку „С 8 Марта!“, через 9 секунд уходит. Только женщинам, один раз за всё время».\n\nЕсли подключена нейросеть (раздел «Боты и нейросети», ключ — пакет 56), кнопка «Собрать сценарий по описанию» сама заполнит поля ниже — проверьте и сохраните. Без ключа поля заполняются вручную. Текст на сайт не выводится, но виден в карточке бокса и в журнале."],anim_compose:["Собрать сценарий по описанию","Нейросеть читает сценарий и заполняет поля: вид, где, когда, кому, как часто, длительность, тексты. Заполненные поля подсвечиваются. Ничего не сохраняется само — сначала проверьте.\n\nВ запрос уходит только текст сценария, без данных людей. Расход — в лимите раздела «Боты и нейросети»."],anim_kind:["Вид","Как это выглядит на сайте. Декор (снег, гирлянда, логотип, полоска) — тихий, не всплывает. Момент (букет, открытка, Гарик/Ника) — карточка из угла; за визит — не больше одного момента на всех."],anim_art:["Рисунок","Встроенные рисунки — ПРИМЕРЫ (лёгкие SVG в коде сайта), ждут утверждения Владельцем. Можно выбрать картинку из Медиатеки — тогда рисунок не нужен."],anim_img:["Картинка из Медиатеки","WebP/PNG/JPEG (анимированный WebP — до 500 КБ). Показывается только утверждённая Владельцем картинка; «пример» на сайт не попадёт."],anim_title:["Заголовок","Крупная строка поздравления, до 60 знаков. Пример: «С 8 Марта!»"],anim_text:["Текст","Одна-две короткие фразы, до 180 знаков. Тепло, без давления «купи срочно». Для 9 Мая и 23 Февраля — сдержанно."],anim_btn:["Кнопка","Текст (до 40 знаков) и адрес на нашем сайте (начинается с «/»). Чужие адреса не принимаются. Если ведёт на акцию — у акции должны быть опубликованные правила. Пусто — кнопки нет."],anim_tone:["Тон","Обычный — цветная кнопка, мягкое появление. Сдержанный — без кнопок и ярких цветов, без движения (для 9 Мая, траурных и памятных дат)."],anim_pages:["Где показывать: страницы","На каких страницах сайта бокс может появиться. «Письма» — картинка бокса в шапке праздничных писем (рассылки 49), если выбрана картинка."],anim_place:["Место на странице","Подставляется по виду: снег — поверх страницы, гирлянда — шапка, украшение — логотип, полоска — под шапкой, моменты — угол экрана. На телефоне угол поднимается над нижним меню."],anim_event:["Праздник","К какому событию календаря относится бокс. Даты праздника подставляются сами, их можно сузить. «Без праздника» — для событий вроде «после публикации объявления»."],anim_dates:["Даты показа «с … по …»","Включительно, по Москве. Пусто — без ограничений по датам (тогда обязательно событие-триггер)."],anim_yearly:["Каждый год","После окончания бот «Праздничный календарь» сам перенесёт даты на следующий год — бокс снова сработает в новые даты. Выключать не нужно."],anim_days:["Дни недели","Пусто — любой день."],anim_hours:["Часы показа","С какого по какой час (по Москве). Пусто — весь день. Пример: новогодняя открытка — с 18 до 23 31 декабря."],anim_trigger:["Событие","Когда именно показать: при заходе на страницу или после действия человека (публикация объявления, сделка, корзина, возвращение после перерыва). День рождения — только если человек сам указал дату в профиле."],anim_aud:["Кому","Все или группа. Группы считает сервер — список людей сюда не выгружается."],anim_city:["Город","Пусто — все города. Город берётся из выбора на сайте, не из адреса IP."],anim_device:["Устройство","Телефон, компьютер или оба."],anim_freq:["Как часто","Раз за визит / раз в день / один раз за всё время. «Каждую страницу» — только для тихого декора (гирлянда, логотип)."],anim_pause:["Пауза между показами, часов","Минимум между двумя показами этого бокса одному человеку. 0 — без паузы (действует «как часто»)."],anim_max:["Максимум показов на человека","0 — без ограничения. Пример: 3 — после трёх показов бокс этому человеку больше не появится."],anim_dur:["Длительность, секунд","Сколько держится момент (4–30 с) или идёт снег (до 120 с). Наведение мыши и фокус — пауза."],anim_close:["Что при закрытии","Если человек нажал «×» или Esc: не показывать до завтра / до конца праздника / больше никогда."],anim_prio:["Приоритет","1–100. Если в одну минуту подходят несколько моментов, покажется один — с бо́льшим приоритетом. Остальные подождут другой визит."],anim_conflict:["Конфликты","Боксы, которые могут совпасть по датам, страницам и событию. Это не ошибка: покажется один по приоритету, а общий потолок не даст показать оба."],anim_preview:["Предпросмотр","Как увидит человек на телефоне и компьютере, в тёмной и светлой теме, с включённым «уменьшить движение». Ничего не записывается в статистику."],anim_test:["Показать мне","Демо: покажет бокс прямо на этой странице. На сайте: откроет главную в новой вкладке с этим боксом только для вас (ссылка живёт 15 минут, посетителям не видна, в статистику не идёт)."],anim_stats:["Статистика","Показы, закрытия «×», клики по кнопке — штуки и доли, без рублей. Одна запись — один человек за день, без личных данных."],anim_hist:["История изменений","Кто, когда и что поменял: было → стало. Дублируется в журнал Владельца. Удалить нельзя."],anim_status:["Состояние","Показывается сейчас / ждёт дат / выключено / нет картинки / картинка не утверждена."],anim_events:["Праздники и сезоны","Календарь событий России. У каждого — даты показа «с … по …», выключатель, где показывать и боксы праздника. Выключили праздник — выключены все его боксы.\n\n9 Мая и 23 Февраля — только сдержанное оформление, без акций и продаж (решение команды: уважение важнее охвата)."],anim_ev_places:["Где показывать праздник","Быстрый выбор мест для всех боксов праздника: шапка (гирлянда), логотип, главная, кабинет, письма. Точнее — в каждом боксе."],anim_media:["Медиатека","Хранилище картинок, баннеров, стикеров, фонов и анимаций для праздников. Папки — по праздникам; теги и поиск.\n\nФорматы: WebP (в т. ч. анимированный), PNG, JPEG. SVG, GIF, Lottie и видео — нельзя: SVG может нести код, GIF и Lottie тяжёлые. Встроенные SVG-рисунки — только из кода пакета (проверены).\n\nЗагрузка — через общий щит загрузок: тип по содержимому, пересохранение (метаданные и GPS удаляются), случайное имя. «Пример» на сайт не попадает, пока Владелец не нажмёт «Утвердить»."],anim_upload:["Загрузить","Картинка до 300 КБ, анимированный WebP — до 500 КБ, сторона до 1600 px. Чем легче, тем быстрее сайт на телефоне."],anim_approve:["Утвердить","Только Владелец. Пока не утверждено — картинка помечена «пример» и на сайт не выводится."],anim_promo:["Акции к праздникам","Шаблоны праздничных механик: календарь подарков, бесплатное поднятие, конкурс, стикеры, открытка другу.\n\nЗакон (38-ФЗ «О рекламе», ст. 9): у акции — сроки, организатор, правила и где их прочитать; правила публикуются ДО включения. Конкурс с призами — публичный конкурс (ГК РФ ст. 1057–1061).\n\nВикКойны — только через единый учёт ТЗ v7 (bonusCredit), в пределах потолков. Менять суммы и включать акции с ВикКойнами — Владелец и Бухгалтер, с кодом из письма."],anim_rules:["Правила акции (публичные)","Текст правил для страницы акции: организатор (ИП Заревнюк И. В., ОГРНИП), сроки, кто участвует, что получает, ограничения, как отказаться. Без опубликованных правил акцию включить нельзя."],anim_coins_day:["ВикКойнов в день","Сколько ВикКойнов можно получить за один день акции. Начисление — учёт ТЗ v7, срок жизни — по правилу пакета 50."],anim_coins_max:["Максимум на человека","Потолок за всю акцию для одного человека."],anim_budget:["Общий потолок акции","Сколько ВикКойнов всего может выдать акция. Дошли до потолка — акция сама останавливается, Владельцу и Бухгалтеру приходит тревога."],anim_sched:["Расписание","Что и когда включится или выключится в ближайшие 90 дней. Включает и выключает бот «Праздничный календарь» (реестр ботов 56) — сбои приходят тревогой (62)."],anim_day:["Что увидит посетитель в день…","Выберите дату — покажем, какие боксы в этот день будут работать и какой момент выиграет по приоритету."],anim_char:["Персонаж","Картинка Гарика или Ники из Медиатеки (папка «Гарик и Ника»): прозрачный фон, WebP до 40 КБ. На сайт идёт только утверждённая Владельцем. Персонаж 1 держит баннер, персонаж 2 подходит к нему через секунду (необязательно)."],anim_shape:["Баннер в руках","Снежок — круглый белый (Новый год). Открытка — светлая карточка рядом с персонажем (8 Марта, 23 Февраля). Звезда — тихая открытка для Рождества. Текст — из полей «Заголовок» и «Текст»."],anim_cloud:["Облачко сверху","Короткая надпись в белом облачке над сценкой, до 60 знаков. Пусто — без облачка. Шапку сайта не закрывает."],anim_side:["Откуда выходит","Случайно — каждый раз из другого угла (не надоедает). Можно закрепить левый или правый угол."],anim_sparkle:["Огоньки на костюме","Маленькие разноцветные огоньки мерцают на персонаже (гирлянда на костюме и посохе). При «уменьшить движение» не мерцают."],anim_garland:["Гирлянда по краю","Карточку оплетает гирлянда — огоньки бегут по краю. Для сдержанного тона не включается."],anim_chance:["Иногда (вероятность за визит), %","100 — при каждом подходящем визите. 30 — примерно в каждом третьем: «иногда, хаотично», чтобы не приедалось. Жребий бросается один раз за визит. Общие потолки и частота бокса действуют всё равно."],anim_gender:["Пол (если указан)","Пол берётся ТОЛЬКО из профиля, если человек сам его указал (поле необязательное) и согласился на персональные поздравления. Мы не угадываем пол по имени или фото.\n\nЖенщинам — 8 Марта, мужчинам — 23 Февраля. Человек другого пола такой бокс не увидит."],anim_neutral:["Нейтральное поздравление","Гостю и тем, кто пол не указал, — то же поздравление обычной открыткой без персонажа (букет / звезда). Выключено — им ничего не показывается."],anim_mascot_fut:["Праздничные образы Гарика и Ники","Дед Мороз-Гарик, Снегурочка-Ника, Гарик с букетом, Ника в пилотке — сейчас временные (утверждённые Гарик и Ника + шапка, кокошник, букет, пилотка). Настоящие образы рисуются в Figma в том же стиле, загружаются в Медиатеку (папка «Гарик и Ника»), Владелец утверждает — и они сами встают в сценки (поля «Персонаж 1/2» в боксах)."]};Object.keys(G).forEach((function(e){n.HINTS[e]||(n.HINTS[e]=G[e])})),n.IC&&!n.IC.sparkle&&(n.IC.sparkle="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9zM5 2l.6 1.4L7 4l-1.4.6L5 6l-.6-1.4L3 4l1.4-.6z"),n.IC&&!n.IC.eye&&(n.IC.eye="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z");var N=n.safePath&&n.safePath(m.getAttribute("data-anim-help"))||(e.demo?"help-anim.html":"/admin2/help/anim.html"),D=function(e,t){var a=n.q(e,t);return a.setAttribute("data-help",N),a},I=[["holiday","Праздник"],["promo","Акция"],["season","Сезон"],["site","Событие сайта"],["other","Другое"]],M="Через 3 секунды из правого угла выходит Гарик с букетом, машет, держит открытку «С 8 Марта!», через 9 секунд уходит. Только женщинам, один раз за всё время.",J="vsd_anim_demo_v3",z="../../../КОНСТРУКТОР САЙТОВ VikSale/Варианты и выборы оформления (не для Виктора)/Праздники — анимации (варианты)/_главная_копия/assets/",W=null,F={"январ":1,"феврал":2,"март":3,"апрел":4,"ма":5,"июн":6,"июл":7,"август":8,"сентябр":9,"октябр":10,"ноябр":11,"декабр":12};e.registerScreen("anim",(function (ART, AUD, B, CITIES, CLOSE, COINS, D, DAYS, DEV, EDIT, ENGINE, FREQ, GEN, HELP_ANIM, KIND, KPLACE, OWNER, PAGES, PLACE, PROMPT_EX, R, REASON, SHAPE, SIDE, T, TRIG, U, VD, add, addD, api, artNode, btn, card, clear, conflicts, dialog, evOf, h, iso, q, root, rus, siteBox, state, status, toast, today) {
  var demoURLs = {},
    engineWait = null;
  // Shared for the lifetime of the registered CORE screen, not an individual mount.
  var capPending = false, capUncertain = false, capEpoch = 0, writeInFlight = 0, mediaInFlight = 0;
  var capKnownId = null, capStorageKey = 'vs.anim.cap.operation.v1';
  function capId(v) { return typeof v === 'string' && /^[a-f0-9]{32}$/.test(v); }
  function capRemember(id) {
    capKnownId = id;
    try { if (id === null) sessionStorage.removeItem(capStorageKey); else sessionStorage.setItem(capStorageKey, id); return id === null || sessionStorage.getItem(capStorageKey) === id; }
    catch (e) { return false; }
  }
  try { var savedCapId = sessionStorage.getItem(capStorageKey); if (capId(savedCapId)) { capKnownId = savedCapId; capUncertain = true; } } catch (e) {}
  function syncDemoURLs(s) {
    var used = {};
    (s.media || []).forEach(function (m) {
      if (m.url) used[m.url] = true;
    });
    Object.keys(demoURLs).forEach(function (u) {
      if (!used[u]) {
        URL.revokeObjectURL(u);
        delete demoURLs[u];
      }
    });
  }
  function inDates(b, d) {
    return (!b.from || d >= b.from) && (!b.to || d <= b.to);
  }
  function neutralOf(sb) {
    // гость / пол не указан: та же открытка без персонажа (так делает сервер — vsanNeutral)
    var n = {};
    for (var k in sb) n[k] = sb[k];
    n.kind = 'card';
    n.chars = [];
    n.cloud = '';
    n.img = '';
    return n;
  }
  function loadEngine() {
    if (window.VSAnim) return Promise.resolve(window.VSAnim);
    if (engineWait) return engineWait;
    engineWait = new Promise(function (ok, no) {
      var sc = D.createElement('script'),
        nn = D.querySelector('script[nonce]');
      if (nn) sc.nonce = nn.nonce || nn.getAttribute('nonce');
      sc.src = ENGINE;
      function finish() {
        sc.onload = sc.onerror = null;
        if (sc.parentNode) sc.remove();
        engineWait = null;
      }
      sc.onload = function () {
        finish();
        if (window.VSAnim) ok(window.VSAnim);else no(new Error('Не загрузился механизм анимации (vs-anim.min.js)'));
      };
      sc.onerror = function () {
        finish();
        no(new Error('Не загрузился механизм анимации (vs-anim.min.js)'));
      };
      D.head.appendChild(sc);
    });
    return engineWait;
  }
  return function (box, opt) {
    var S = null,
      tab = opt && opt.tab || 'pult',
      body = h('div'),
      head = h('div');
    var dead = false,
      view = 0,
      sequence = 0,
      pending = {},
      views = [],
      dialogs = [],
      observer = null,
      actionOwner = null;
    if (['pult', 'mascot', 'events', 'media', 'promo', 'sched'].indexOf(tab) < 0) tab = 'pult';
    function quiet() {
      var e = new Error('Действие больше не актуально');
      e.animQuiet = true;
      return e;
    }
    function live() {
      return !dead && box.isConnected && head.parentNode === box && body.parentNode === box;
    }
    function fail(e) {
      if (live() && !(e && e.animQuiet)) U.fail(e);
    }
    function revokeConfirmations(owner) { Object.keys(pending).forEach(function (key) { var op = pending[key]; if (op && op.revokeConfirmation && (!owner || op.confirmOwner === owner)) op.revokeConfirmation(false, true); }); }
    function clearView() { revokeConfirmations();clearMascot();
      view++;
      var old = views;
      views = [];
      old.forEach(function (fn) {
        fn();
      });
    }
    function dispose() {
      if (dead) return;
      dead = true;
      clearView();
      if (observer) observer.disconnect();
      dialogs.slice().forEach(function (d) {
        d.close();
      });
      pending = {};
    }
    function watchOwn() {
      if (!live()) {
        dispose();
        return;
      }
      dialogs.slice().forEach(function (d) {
        if (!d.node.isConnected) d.finish();
      });
      box.querySelectorAll('.vd-q[data-q^="anim"]:not([data-help])').forEach(function (b) {
        b.setAttribute('data-help', HELP_ANIM);
      });
    }
    function ownDialog(title, node, buttons, after) {
      var finished = false,
        d = {
          node: node,
          close: null,
          finish: function () {
            if (finished) return;
            finished = true;
            dialogs = dialogs.filter(function (x) {
              return x !== d;
            });
            if (after) after();
          }
        };
      var close = dialog(title, node, buttons, function () { revokeConfirmations(node); });
      d.close = function () {
        close();
        d.finish();
      };
      dialogs.push(d);
      return d.close;
    }
    function formStamp() {
      return JSON.stringify([].map.call(body.querySelectorAll('input,select,textarea'), function (x) {
        return [x.value, !!x.checked];
      }));
    }
    function record(x) {
      return x !== null && typeof x === 'object' && !Array.isArray(x);
    }
    function strings(x) {
      return Array.isArray(x) && x.every(function (v) {
        return typeof v === 'string';
      });
    }
    function fields(x, names, type) {
      return record(x) && names.every(function (k) {
        return typeof x[k] === type && (type !== 'number' || isFinite(x[k]));
      });
    }
    function validState(j) {
      if (!record(j) || typeof j.master !== 'boolean' || typeof j.ai !== 'boolean' || !fields(j.cap, ['visit', 'day', 'gap_min', 'delay_s'], 'number') || !record(j.mascot_slots)) return false;
      if (!VD.demo && !fields(j.can, ['edit', 'coins', 'approve'], 'boolean')) return false;
      if (!VD.demo && (!record(j.cap_op) || j.cap_op.protocol !== 1 || !/^[a-f0-9]{64}$/.test(j.cap_op.revision || '') || ['NONE','PREPARED','EXPIRED','COMMITTED','CANCELLED'].indexOf(j.cap_op.state) < 0 || typeof j.cap_op.busy !== 'boolean' || typeof j.cap_op.own !== 'boolean' || j.cap_op.busy !== (j.cap_op.state === 'PREPARED') || (j.cap_op.own ? !capId(j.cap_op.id) : j.cap_op.id !== null) || (j.cap_op.state === 'NONE' && j.cap_op.own))) return false;
      if (!['boxes', 'events', 'media', 'promos', 'log'].every(function (k) {
        return Array.isArray(j[k]);
      })) return false;
      return j.boxes.every(function (b) {
        return fields(b, ['id', 'name', 'kind', 'title', 'event', 'from', 'to', 'trigger'], 'string') && typeof b.on === 'boolean' && strings(b.pages) && Array.isArray(b.days) && b.days.every(function (v) {
          return typeof v === 'number' && isFinite(v);
        }) && fields(b.btn, ['t', 'href'], 'string') && fields(b.st, ['shows', 'closes', 'clicks'], 'number');
      }) && j.events.every(function (e) {
        return fields(e, ['key', 't', 'from', 'to', 'tone'], 'string') && typeof e.on === 'boolean' && strings(e.places);
      }) && j.media.every(function (m) {
        return fields(m, ['id', 'name', 'type', 'folder', 'by', 'at', 'url'], 'string') && typeof m.example === 'boolean' && strings(m.tags);
      }) && j.promos.every(function (p) {
        return fields(p, ['key', 't', 'about', 'from', 'to', 'rules_url'], 'string') && (p.rules === null || typeof p.rules === 'string') && fields(p, ['on', 'coins'], 'boolean') && fields(p, ['coins_day', 'coins_max', 'budget'], 'number');
      }) && j.log.every(function (l) {
        return fields(l, ['at', 'who', 'what', 'box', 'before', 'after'], 'string');
      });
    }
    function accept(j) {
      if (!validState(j)) throw new Error('Получен некорректный ответ раздела «Анимация». Повторите загрузку.');
      S = j;
      if (!VD.demo && j.cap_op.busy) capUncertain = true;
      if (VD.demo) syncDemoURLs(j);
    }
    if (!(EDIT || COINS || R === 'admin')) {
      box.appendChild(h('div.vd-note.vd-note--info', null, h('span', {
        text: 'Раздел «Анимация» открыт Владельцу, Редактору, Администратору и Бухгалтеру.'
      })));
      return;
    }
    box.appendChild(head);
    box.appendChild(body);
    U.loading(body);
    if (window.MutationObserver) {
      observer = new MutationObserver(watchOwn);
      observer.observe(root, {
        childList: true,
        subtree: true
      });
    }
    loadEngine().catch(function () {/* предпросмотр покажет предупреждение */});
    function load() {
      if (!live()) return;
      if (capPending) { capRecovery(); return; }
      var id = ++sequence, epoch = capEpoch;
      revokeConfirmations(); clearMascot();U.loading(body);
      api('state').then(function (j) {
        if (!live() || id !== sequence) return;
        if (capPending || epoch !== capEpoch) { capRecovery(); return; }
        accept(j);
        if (!VD.demo && (capKnownId !== null || j.cap_op.busy)) { capUncertain = true; capRecovery(); return; }
        capUncertain = false;
        paint();
      }).catch(function (e) {
        if (live() && id === sequence) { if (capUncertain) capRecovery(); else U.errorBox(body, e, load); }
      });
    }
    function capRecovery() {
      if (!live()) return;
      clearView(); clear(head); clear(body);
      body.appendChild(h('div.vd-note.vd-note--info', null, h('span', {
        text: capPending ? 'Предыдущее сохранение ещё выполняется. Дождитесь его завершения и обновите состояние.' : 'Результат сохранения не подтверждён или правила заняты другим окном. Уточните исход операции перед следующим действием.'
      })));
      body.appendChild(btn('Обновить состояние', load, '.vd-btn--sm', 'refresh-cw'));
      var rid = capKnownId || (S && S.cap_op && S.cap_op.own ? S.cap_op.id : null);
      if (!VD.demo && !capPending && EDIT && capId(rid)) body.appendChild(btn('Уточнить / отменить сохранение', function () { reconcileCap(rid); }, '.vd-btn--sm', 'refresh-cw'));
    }
    function capCall(action, data) { return Promise.resolve().then(function () { return api(action, data); }); }
    function terminalCap(j, id, allowed) {
      return record(j) && record(j.cap_result) && j.cap_result.id === id && allowed.indexOf(j.cap_result.outcome) !== -1;
    }
    function capFinish(j, id, allowed) {
      if (!terminalCap(j,id,allowed)) throw new Error('Нет подтверждения результата операции');
      if (!validState(j)) throw new Error('Не получено актуальное состояние');
      if (!capRemember(null)) { capKnownId=id; throw new Error('Не удалось очистить локальную отметку операции'); }
      if (live()) { accept(j); capUncertain=j.cap_op.busy; if (capUncertain) capRecovery(); else paint(); }
      else capUncertain=false;
    }
    function reconcileCap(id) {
      if (!live() || capPending || !EDIT || !capId(id)) return;
      capPending=true; capUncertain=true; capEpoch++; sequence++;
      capRemember(id); capRecovery();
      capCall('cap_reconcile',{op_id:id}).then(function(j){
        capPending=false; capFinish(j,id,['COMMITTED','CANCELLED','SUPERSEDED']);
        if (live()) toast(j.cap_result.outcome==='COMMITTED'?'Сохранение подтверждено сервером':j.cap_result.outcome==='CANCELLED'?'Операция отменена сервером':'Операция больше не активна; загружено текущее состояние');
      }).catch(function(e){capPending=false;capUncertain=true;if(live())capRecovery();});
    }
    function saveCap(cap) {
      if (!live() || capPending || capUncertain || capKnownId !== null || !EDIT || !S || !S.cap_op || S.cap_op.busy || Object.keys(pending).length || writeInFlight || mediaInFlight) return;
      var revision=S.cap_op.revision, intent=JSON.parse(JSON.stringify(cap));
      capPending=true; capUncertain=true; capEpoch++; sequence++;
      // Freeze the form immediately. If the mount disappears before prepare returns, do not send business save.
      capRecovery();
      capCall('cap_prepare',{cap:intent,revision:revision}).then(function(j){
        var id=j && j.cap_result && j.cap_result.id;
        if (!capId(id) || !terminalCap(j,id,['PREPARED'])) throw new Error('Подготовка не подтверждена');
        if (!capRemember(id)) throw new Error('Не удалось сохранить отметку операции; запись не отправлена');
        if (!live()) throw quiet();
        return capCall('cap_save',{cap:intent,op_id:id}).then(function(result){
          capPending=false; capFinish(result,id,['COMMITTED']); if(live())toast('Общие правила сохранены');
        });
      }).catch(function(e){capPending=false;capUncertain=true;if(live())capRecovery();});
    }
    function act(a, payload, msg) {
      if (!live() || capPending || capUncertain || (!VD.demo && a === 'cap_save')) return Promise.reject(quiet());
      if (a === 'cap_save' && (Object.keys(pending).length || writeInFlight || mediaInFlight)) return Promise.reject(quiet());
      var key = a + ':' + (payload.id || (payload.box || {}).id || (payload.ev || {}).key || (payload.promo || {}).key || payload.ev || '');
      var previous = pending[key]; if (previous && !previous.waitingForCode) return Promise.reject(quiet());
      if (previous && previous.revokeConfirmation) previous.revokeConfirmation(true);
      var snapshot = JSON.parse(JSON.stringify(payload)), at = view, owner = actionOwner, stamp = formStamp(), id = ++sequence, op, sendNow, rejectOp;
      var controller = null, confirmObserver = null, confirmNodes = [], listening = false, revoked = false;
      function current() { return live() && at === view && pending[key] === op && (!owner || owner.isConnected); }
      function releaseConfirmation() {
        if (confirmObserver) { confirmObserver.disconnect(); confirmObserver = null; }
        if (listening) { body.removeEventListener('input', intentChanged, true); body.removeEventListener('change', intentChanged, true); listening = false; }
        confirmNodes = []; op.revokeConfirmation = null; op.confirmOwner = null;
      }
      function finishCancelled() {
        if (!op.waitingForCode) return;
        op.waitingForCode = false; if (pending[key] === op) delete pending[key]; rejectOp(quiet());
      }
      function revokeConfirmation(superseded, ownerLost) {
        if (ownerLost) op.confirmationOwnerLost = true;
        if (revoked) return; revoked = true;
        if (superseded === true) op.confirmationSuperseded = true;
        var signalOwner = controller; controller = null; releaseConfirmation();
        if (signalOwner) signalOwner.abort(); finishCancelled();
      }
      function checkConfirmation(records) {
        if (revoked) return;
        var lostNode = records.some(function (r) {
          return [].some.call(r.removedNodes, function (n) { return confirmNodes.indexOf(n) !== -1; });
        });
        if (!current() || lostNode) revokeConfirmation(false, true);
        else if (stamp !== formStamp()) revokeConfirmation();
      }
      function intentChanged() { checkConfirmation([]); }
      function startConfirmation() {
        if (a !== 'promo_save') return;
        op.confirmOwner = owner; op.revokeConfirmation = revokeConfirmation;
        if (typeof AbortController !== 'function' || typeof MutationObserver !== 'function') return;
        try {
          controller = new AbortController(); var signal = controller.signal;
          if (!signal || typeof signal.aborted !== 'boolean' || typeof signal.addEventListener !== 'function' || typeof signal.removeEventListener !== 'function' || typeof controller.abort !== 'function') { controller = null; return; }
          [box, head, body, owner].forEach(function (n) { for (; n; n = n.parentNode) if (confirmNodes.indexOf(n) === -1) confirmNodes.push(n); });
          confirmObserver = new MutationObserver(checkConfirmation); confirmObserver.observe(D.documentElement, { childList: true, subtree: true });
          listening = true; body.addEventListener('input', intentChanged, true); body.addEventListener('change', intentChanged, true);
        } catch (e) { controller = null; releaseConfirmation(); }
      }
      function confirmationCurrent() {
        if (confirmObserver) checkConfirmation(confirmObserver.takeRecords());
        return !revoked && current() && stamp === formStamp();
      }
      op = new Promise(function (resolve, reject) {
        rejectOp = reject;
        function send(confirmed) {
          if (!current()) { reject(quiet()); return; } op.waitingForCode = false;
          var request;
          try { request = api(a, snapshot); } catch (e) { reject(e); return; }
          Promise.resolve(request).then(function (j) {
            if (!current() || id !== sequence) throw quiet(); accept(j);
            if (stamp !== formStamp()) { if (msg) toast(msg + ' Новые правки в полях сохранены на экране.'); throw quiet(); }
            if (msg) toast(msg); paint(); resolve(j);
          }).catch(function (e) {
            if (!current()) { reject(quiet()); return; }
            if (!confirmed && e && e.code === 'CONFIRM_REQUIRED' && a === 'promo_save') {
              if (!confirmationCurrent()) { reject(quiet()); return; }
              // The pinned owner-aware CORE API has four formal arguments. Never fall back to the older unsafe contract.
              if (!controller || !confirmObserver || typeof U.codeDialog !== 'function' || U.codeDialog.length < 4) { reject(e); return; }
              op.waitingForCode = true;
              var used = false;
              try {
                U.codeDialog('confirm', function () {
                  if (used) return; used = true;
                  if (!confirmationCurrent()) { revokeConfirmation(); finishCancelled(); return; }
                  op.waitingForCode = false; releaseConfirmation(); controller = null; send(true);
                }, function () { if (used) return; used = true; revokeConfirmation(); finishCancelled(); }, controller.signal);
              } catch (ex) { revokeConfirmation(); finishCancelled(); }
              return;
            }
            reject(e);
          });
        }
        sendNow = send;
      });
      pending[key] = op; writeInFlight++; startConfirmation();
      if (a === 'cap_save') { capPending = true; capUncertain = true; capEpoch++; }
      sendNow(false);
      function settled() { writeInFlight--; releaseConfirmation(); controller = null; if (pending[key] === op) delete pending[key]; }
      op.then(function () {
        settled(); if (a === 'cap_save') { capPending = false; capUncertain = false; }
      }, function () {
        settled(); if (a === 'cap_save') { capPending = false; capUncertain = true; if (live()) capRecovery(); }
      });
      return op;
    }
    function paint() {
      if (!live()) return;
      if (!VD.demo && (capPending || capUncertain || capKnownId !== null || (S.cap_op && S.cap_op.busy))) { capRecovery(); return; }
      revokeConfirmations(); clearMascot();clear(head);
      clear(body);
      add(head, [h('div.vd-row', {
        style: 'margin-bottom:10px;flex-wrap:wrap'
      }, [q('anim'), h('span.vd-mute', {
        text: 'Контент сайта → Анимация (пакет 67): праздники, поздравления, Гарик и Ника'
      }), h('span.vd-sp'), !EDIT ? h('span.vd-chip', {
        text: COINS ? 'Боксы — просмотр; акции с ВикКойнами — можно менять' : 'Только просмотр'
      }) : null])]);
      var on = S.boxes.filter(function (b) {
        return state(S, b)[0] === 'on';
      }).length;
      head.appendChild(U.tabs([['pult', 'Пульт' + (on ? ' · сейчас ' + on : '')], ['mascot', 'Помощники Гарик и Ника'], ['events', 'Праздники и сезоны'], ['media', 'Медиатека'], ['promo', 'Акции к праздникам'], ['sched', 'Расписание и история']], tab, function (t) {
        tab = t;
        
        paintTab();
      }, 'Разделы анимации'));
      paintTab();
    }
    function paintTab() {
      if (!live()) return;
      clearView();
      clear(body);
      body.style.marginTop = '12px';
      ({
        pult: pult,
        mascot: mascot,
        events: events,
        media: mediaTab,
        promo: promo,
        sched: sched
      })[tab]();
    }

    /* ===== 1. ПУЛЬТ ===== */
    var filt = {
      ev: '',
      st: '',
      q: ''
    };
    function pult() {
      var sw = U.swRow('Праздничный слой на сайте', S.master ? 'Включён — боксы работают по своим датам' : 'Выключен — на сайте ничего из этого раздела не показывается', !!S.master, function (v, cb) {
        confirmNote(v ? 'Включить праздничный слой' : 'Выключить праздничный слой', v ? 'Боксы снова начнут показываться по своим датам и правилам.' : 'На сайте сразу пропадут снег, гирлянды и поздравления. Настройки сохранятся.', v ? 'Включить' : 'Выключить', function () {
          return act('master', {
            on: v
          }, v ? 'Праздничный слой включён' : 'Праздничный слой выключен');
        }, function () {
          cb(false);
        });
      }, {
        disabled: !EDIT
      });
      var c = S.cap || {};
      var iv = U.input(c.visit, {
          type: 'number',
          min: '0',
          max: '3',
          'aria-label': 'Моментов за визит'
        }),
        id = U.input(c.day, {
          type: 'number',
          min: '0',
          max: '5',
          'aria-label': 'Моментов за день'
        }),
        ig = U.input(c.gap_min, {
          type: 'number',
          min: '0',
          max: '1440',
          'aria-label': 'Пауза между моментами, минут'
        }),
        il = U.input(c.delay_s, {
          type: 'number',
          min: '1',
          max: '30',
          'aria-label': 'Задержка после загрузки, секунд'
        });
      [iv, id, ig, il].forEach(function (x) {
        x.disabled = !EDIT;
      });
      var capSave = btn('Сохранить правила', function () {
        var cap = {
          visit: clamp(iv.value, 0, 3),
          day: clamp(id.value, 0, 5),
          gap_min: clamp(ig.value, 0, 1440),
          delay_s: clamp(il.value, 1, 30)
        };
        if (VD.demo) act('cap_save', {cap: cap}, 'Общие правила сохранены').catch(fail);
        else saveCap(cap);
      }, '.vd-btn--sm', 'check');
      capSave.disabled = !EDIT;
      body.appendChild(card('Главное', [sw, h('div.vd-form', {
        style: 'margin-top:12px;grid-template-columns:repeat(auto-fill,minmax(170px,1fr))'
      }, [U.field('Моментов за визит', iv, null, 'anim_cap_visit'), U.field('Моментов за день', id, null, 'anim_cap_day'), U.field('Пауза между моментами, мин', ig, null, 'anim_cap_gap'), U.field('Задержка после загрузки, с', il, null, 'anim_cap_delay')]), h('div.vd-row', {
        style: 'margin-top:10px'
      }, [capSave, h('span.vd-help', {
        text: 'Декор (снег, гирлянда, логотип) в эти потолки не входит — он тихий.'
      })])], {
        q: 'anim_cap'
      }));
      var fe = U.select([['', 'Все праздники']].concat(S.events.map(function (e) {
        return [e.key, e.t];
      })).concat([['-', 'Без праздника (события)']]), filt.ev, {
        'aria-label': 'Праздник'
      });
      var fs = U.select([['', 'Любое состояние'], ['on', 'Показывается сейчас'], ['wait', 'Ждёт / нужна картинка'], ['off', 'Выключено']], filt.st, {
        'aria-label': 'Состояние'
      });
      var fq = U.input(filt.q, {
        type: 'search',
        placeholder: 'Поиск по названию',
        'aria-label': 'Поиск по названию'
      });
      var list = h('div.va-boxes');
      function draw() {
        clear(list);
        var rows = S.boxes.filter(function (b) {
          if (filt.ev === '-' ? !!b.event : filt.ev && b.event !== filt.ev) return false;
          if (filt.st && state(S, b)[0] !== filt.st) return false;
          return !filt.q || (b.name + ' ' + b.title).toLowerCase().indexOf(filt.q.toLowerCase()) > -1;
        });
        if (!rows.length) list.appendChild(h('p.vd-mute', {
          text: 'Боксов по фильтру нет.'
        }));
        rows.forEach(function (b) {
          list.appendChild(boxCard(b));
        });
      }
      fe.addEventListener('change', function () {
        filt.ev = fe.value;
        draw();
      });
      fs.addEventListener('change', function () {
        filt.st = fs.value;
        draw();
      });
      fq.addEventListener('input', function () {
        filt.q = fq.value;
        draw();
      });
      var nb = btn('Новый бокс', function () {
        editor(B({
          on: false,
          name: '',
          event: filt.ev && filt.ev !== '-' ? filt.ev : ''
        }));
      }, '.vd-btn--main', 'sparkle');
      nb.disabled = !EDIT;
      body.appendChild(card('Боксы', [h('div.vd-filters', null, [U.field('Праздник', fe), U.field('Состояние', fs), U.field('Поиск', fq), nb]), list], {
        q: 'anim_box'
      }));
      draw();
    }
    function boxCard(b) {
      var st = state(S, b),
        k = KIND[b.kind] || ['—', 'moment'],
        e = b.event ? evOf(S, b.event) : null,
        cf = b.on ? conflicts(S, b) : [];
      var sw = U.sw(!!b.on, 'Бокс «' + b.name + '» включён', function (v, cb) {
        act('box_toggle', {
          id: b.id,
          on: v
        }, v ? 'Бокс включён' : 'Бокс выключен').catch(function (x) {
          cb(false);
          fail(x);
        });
      }, {
        disabled: !EDIT
      });
      var stt = b.st || {},
        sh = +stt.shows || 0;
      return h('article.va-box' + (b.on ? '' : '.is-off'), {
        'aria-label': b.name
      }, [h('div.va-box__h', null, [h('span.va-ic', null, artNode(b, S)), h('h3', {
        text: b.name || 'Без названия'
      }), sw]), b.goal ? h('p.va-box__goal', null, [h('b', {
        text: 'Для чего: '
      }), (b.reason ? T(REASON, b.reason) + ' · ' : '') + b.goal]) : null, b.prompt ? h('p.va-box__goal.va-box__do', {
        title: b.prompt
      }, [h('b', {
        text: 'Что происходит: '
      }), b.prompt]) : null, h('div.va-box__meta', null, [status(st[0], st[1]), h('span.vd-chip', {
        text: k[0]
      }), h('span.vd-chip', {
        text: k[1] === 'decor' ? 'декор' : 'момент'
      }), e ? h('span.vd-chip', {
        text: e.t
      }) : h('span.vd-chip', {
        text: T(TRIG, b.trigger)
      }), b.from || b.to ? h('span.vd-chip', {
        text: (rus(b.from) || '…') + ' — ' + (rus(b.to) || '…')
      }) : null, h('span.vd-chip', {
        text: T(FREQ, b.freq)
      }), h('span.vd-chip', {
        text: 'приоритет ' + (b.prio || 50)
      }), cf.length ? h('span.vd-chip', {
        title: 'Совпадает с: ' + cf.map(function (x) {
          return x.name;
        }).join(', '),
        text: '⚠ совпадает с ' + cf.length
      }) : null]), h('div.va-box__st', {
        'aria-label': 'Статистика'
      }, [h('span', null, [h('b', {
        text: U.fmt(sh)
      }), 'показов']), h('span', null, [h('b', {
        text: sh ? Math.round((+stt.closes || 0) * 100 / sh) + ' %' : '—'
      }), 'закрыли «×»']), h('span', null, [h('b', {
        text: sh ? Math.round((+stt.clicks || 0) * 100 / sh) + ' %' : '—'
      }), 'нажали кнопку'])]), h('div.va-box__a', null, [btn(EDIT ? 'Изменить' : 'Открыть', function () {
        editor(JSON.parse(JSON.stringify(b)));
      }, '.vd-btn--sm', 'pen'), btn('Предпросмотр', function () {
        previewDlg(b);
      }, '.vd-btn--sm.vd-btn--ghost', 'eye'), btn('Показать мне', function () {
        testMe(b);
      }, '.vd-btn--sm.vd-btn--ghost', 'play'), btn('История', function () {
        histDlg(b);
      }, '.vd-btn--sm.vd-btn--ghost', 'journal')])]);
    }

    /* ===== редактор бокса ===== */
    function editor(b) {
      if (!live()) return;
      clearView();
      clear(body);
      var ro = !EDIT,
        F = {},
        editView = view,
        composing = false;
      function inp(k, v, a) {
        var x = U.input(v, a || {});
        x.disabled = ro;
        F[k] = x;
        return x;
      }
      function sel(k, opts, v, a) {
        var x = U.select(opts, v, a || {});
        x.disabled = ro;
        F[k] = x;
        return x;
      }
      function ta(k, v, a) {
        var x = h('textarea.vd-ta', Object.assign({
          rows: '3',
          style: 'width:100%;font-family:inherit'
        }, a || {}));
        x.value = v || '';
        x.disabled = ro;
        F[k] = x;
        return x;
      }
      function checks(k, opts, vals, lbl) {
        var w = h('div.va-checks', {
          role: 'group',
          'aria-label': lbl
        });
        F[k] = [];
        opts.forEach(function (o) {
          var c = h('input', {
            type: 'checkbox',
            value: o[0],
            checked: vals.indexOf(o[0]) > -1,
            disabled: ro
          });
          F[k].push(c);
          w.appendChild(h('label.vd-check', null, [c, h('span', {
            text: o[1]
          })]));
        });
        return w;
      }
      var top = h('div.vd-row', {
        style: 'margin-bottom:12px;flex-wrap:wrap'
      }, [btn('← Ко всем боксам', function () {
        paintTab();
      }, '.vd-btn--sm.vd-btn--ghost'), h('h2', {
        style: 'margin:0;font-size:17px;font-weight:500',
        text: b.id ? b.name : 'Новый бокс'
      }), h('span.vd-sp'), ro ? h('span.vd-chip', {
        text: 'Только просмотр'
      }) : null]);
      body.appendChild(top);
      var left = h('div'),
        right = h('div.va-ed__pv');
      body.appendChild(h('div.va-ed', null, [left, right]));
      var onSw = U.swRow('Бокс включён', 'Работает в свои даты и часы', !!b.on, function (v) {
        b.on = v;
      }, {
        disabled: ro
      });
      var promptTa = ta('prompt', b.prompt, {
        rows: '4',
        maxlength: '1000',
        'aria-label': 'Что должно происходить',
        placeholder: 'Например: на главной 7 и 8 марта из правого угла появляется букет «С 8 Марта!», через 10 секунд уходит, один раз за всё время'
      });
      var compBtn = btn('Собрать сценарий по описанию', function () {
        if (!live() || editView !== view || composing || ro || capPending || capUncertain) return;
        if (!S.ai) {
          toast('Нейросеть не подключена (раздел «Боты и нейросети»). Заполните поля вручную.');
          return;
        }
        var t = promptTa.value.trim();
        if (t.length < 15) {
          toast('Опишите сценарий подробнее — хотя бы одно предложение');
          return;
        }
        composing = true;
        compBtn.disabled = true;
        var accepted = JSON.stringify(read());
        api('compose', {
          text: t
        }).then(function (j) {
          if (!live() || editView !== view || JSON.stringify(read()) !== accepted) return;
          var f = j && j.fields;
          if (Array.isArray(f) && !f.length) f = {};
          var textFields = ['kind', 'art', 'event', 'from', 'to', 'trigger', 'aud', 'device', 'freq', 'tone', 'title', 'text', 'btn_t'];
          if (!record(f) || !Object.keys(f).every(function (k) {
            if (k === 'pages') return strings(f[k]) && f[k].every(function (v) {
              return PAGES.some(function (p) {
                return p[0] === v && v !== 'mail';
              });
            });
            if (k === 'mail') return typeof f[k] === 'boolean';
            if (k === 'dur_s') return typeof f[k] === 'number' && isFinite(f[k]);
            if (textFields.indexOf(k) < 0 || typeof f[k] !== 'string') return false;
            return !F[k] || F[k].tagName !== 'SELECT' || [].some.call(F[k].children, function (option) {
              return option.value === f[k];
            });
          })) throw new Error('Получен некорректный ответ сборки сценария');
          if (!Object.keys(f).length) {
            toast('Подходящие поля не получены. Уточните описание или заполните поля вручную.');
            return;
          }
          fill(f);
          toast(j.note && typeof j.note === 'string' ? j.note : 'Поля заполнены — проверьте и сохраните');
        }).catch(function (e) {
          if (live() && editView === view && JSON.stringify(read()) === accepted) fail(e);
        }).then(function () {
          composing = false;
          if (live() && editView === view) compBtn.disabled = ro;
        });
      }, '.vd-btn--sm', 'sparkle');
      compBtn.disabled = ro;
      left.appendChild(fs('1. Что это и зачем', [onSw, h('div.vd-form', null, [h('div.vd-wide', null, U.field('Название (для сотрудников)', inp('name', b.name, {
        maxlength: '80',
        placeholder: '8 Марта — букет из угла'
      }), null, 'anim_name')), U.field('Повод', sel('reason', [['', '— выберите —']].concat(REASON), b.reason || (b.event ? 'holiday' : ''), {
        'aria-label': 'Повод'
      }), null, 'anim_reason'), U.field('Для чего включаем', inp('goal', b.goal, {
        maxlength: '160',
        placeholder: 'Поздравить; ничего не продаём'
      }), null, 'anim_goal'), h('div.vd-wide', null, U.field('Что должно происходить', promptTa, 'Пример: «' + PROMPT_EX + '»', 'anim_prompt')), h('div.vd-wide.vd-row', null, [btn('Вставить пример', function () {
        if (!promptTa.value.trim() || confirm('Заменить описание примером?')) {
          promptTa.value = PROMPT_EX;
          flash([promptTa]);
        }
      }, '.vd-btn--sm.vd-btn--ghost', 'pen')]), h('div.vd-wide.vd-row', null, [compBtn, q('anim_compose'), h('span.vd-help', {
        text: S.ai ? 'Нейросеть подключена — поля заполнятся сами, проверьте.' : 'Нейросеть не подключена — заполните поля вручную.'
      })])])]));
      var kindSel = sel('kind', Object.keys(KIND).map(function (k) {
        return [k, KIND[k][0] + (KIND[k][1] === 'decor' ? ' — декор' : ' — момент')];
      }).concat(KIND[b.kind] ? [] : [[b.kind, 'Неизвестный вид — выберите подходящий']]), b.kind, {
        'aria-label': 'Вид'
      });
      var kindHelp = h('small.vd-help', {
        text: (KIND[b.kind] || [])[2] || ''
      });
      var imgOpts = [['', 'Без картинки (встроенный рисунок)']].concat(S.media.filter(function (m) {
        return m.type !== 'css';
      }).map(function (m) {
        return [m.id, m.name + (m.example ? ' — пример' : '')];
      }));
      left.appendChild(fs('2. Что видит человек', [h('div.vd-form', null, [h('div', null, [U.field('Вид', kindSel, null, 'anim_kind'), kindHelp]), U.field('Рисунок', sel('art', Object.keys(ART).map(function (k) {
        return [k, ART[k]];
      }), b.art, {
        'aria-label': 'Рисунок'
      }), null, 'anim_art'), U.field('Картинка из Медиатеки', sel('img', imgOpts, b.img, {
        'aria-label': 'Картинка из Медиатеки'
      }), null, 'anim_img'), U.field('Тон', sel('tone', [['joy', 'Обычный'], ['calm', 'Сдержанный (без кнопок и движения)']], b.tone, {
        'aria-label': 'Тон'
      }), null, 'anim_tone'), h('div.vd-wide', null, U.field('Заголовок', inp('title', b.title, {
        maxlength: '60',
        placeholder: 'С 8 Марта!'
      }), null, 'anim_title')), h('div.vd-wide', null, U.field('Текст', ta('text', b.text, {
        rows: '2',
        maxlength: '180',
        'aria-label': 'Текст',
        placeholder: 'Весеннего настроения и удачных находок.'
      }), null, 'anim_text')), U.field('Кнопка: текст', inp('btn_t', (b.btn || {}).t, {
        maxlength: '40',
        placeholder: 'Пусто — без кнопки'
      }), null, 'anim_btn'), U.field('Кнопка: адрес на сайте', inp('btn_href', (b.btn || {}).href, {
        maxlength: '200',
        placeholder: '/ny/calendar'
      }), null, 'anim_btn'), U.field('Снег: густота', sel('density', [['normal', 'Обычная'], ['low', 'Редкая']], b.density, {
        'aria-label': 'Густота снега'
      })), h('label.vd-check', null, [F.garland = h('input', {
        type: 'checkbox',
        checked: !!b.garland,
        disabled: ro
      }), h('span', {
        text: 'Гирлянда по краю открытки'
      }), q('anim_garland')])])]));
      var charOpts = [['', '— нет —']].concat(S.media.filter(function (m) {
        return m.folder === 'mascot';
      }).map(function (m) {
        return [m.id, m.name + (m.example ? ' — пример' : '')];
      }));
      left.appendChild(fs('2а. Сценка с Гариком и Никой (для вида «Сценка»)', [h('div.vd-form', null, [U.field('Персонаж 1 (держит баннер)', sel('char1', charOpts, b.char1, {
        'aria-label': 'Персонаж 1'
      }), null, 'anim_char'), U.field('Персонаж 2 (подходит)', sel('char2', charOpts, b.char2, {
        'aria-label': 'Персонаж 2'
      }), null, 'anim_char'), U.field('Баннер в руках', sel('shape', SHAPE, b.shape, {
        'aria-label': 'Баннер в руках'
      }), null, 'anim_shape'), U.field('Откуда выходит', sel('side', SIDE, b.side, {
        'aria-label': 'Откуда выходит'
      }), null, 'anim_side'), h('div.vd-wide', null, U.field('Облачко сверху', inp('cloud', b.cloud, {
        maxlength: '60',
        placeholder: 'С наступающим Новым годом!'
      }), null, 'anim_cloud')), h('label.vd-check', null, [F.sparkle = h('input', {
        type: 'checkbox',
        checked: !!b.sparkle,
        disabled: ro
      }), h('span', {
        text: 'Огоньки на костюме'
      }), q('anim_sparkle')])])]));
      var placeOut = h('span.vd-chip', {
        text: T(PLACE, KPLACE[b.kind])
      });
      left.appendChild(fs('3. Где показывать', [h('div.vd-form', null, [h('div.vd-wide', null, [h('div.vd-row', {
        style: 'margin-bottom:6px'
      }, [h('span.vd-tx2', {
        text: 'Страницы'
      }), q('anim_pages')]), checks('pages', PAGES, (b.pages || []).concat(b.mail ? ['mail'] : []), 'Страницы')]), h('div.vd-wide.vd-row', null, [h('span.vd-tx2', {
        text: 'Место на странице:'
      }), placeOut, q('anim_place')])])]));
      var evSel = sel('event', [['', 'Без праздника']].concat(S.events.map(function (e) {
        return [e.key, e.t + ' (' + rus(e.from) + ' — ' + rus(e.to) + ')'];
      })), b.event, {
        'aria-label': 'Праздник'
      });
      var dayW = h('div.va-days', {
        role: 'group',
        'aria-label': 'Дни недели'
      });
      F.days = [];
      DAYS.forEach(function (d, i) {
        var c = h('input', {
          type: 'checkbox',
          value: String(i + 1),
          checked: (b.days || []).indexOf(i + 1) > -1,
          disabled: ro
        });
        F.days.push(c);
        dayW.appendChild(h('label', null, [c, d]));
      });
      evSel.addEventListener('change', function () {
        var e = evOf(S, evSel.value);
        if (e) {
          F.from.value = e.from;
          F.to.value = e.to;
          if (e.tone === 'calm') F.tone.value = 'calm';
          flash([F.from, F.to]);
        }
      });
      left.appendChild(fs('4. Когда', [h('div.vd-form', null, [h('div.vd-wide', null, U.field('Праздник', evSel, null, 'anim_event')), U.field('С (включительно)', inp('from', b.from, {
        type: 'date'
      }), null, 'anim_dates'), U.field('По (включительно)', inp('to', b.to, {
        type: 'date'
      }), null, 'anim_dates'), h('label.vd-check', null, [F.yearly = h('input', {
        type: 'checkbox',
        checked: b.yearly !== false,
        disabled: ro
      }), h('span', {
        text: 'Каждый год'
      }), q('anim_yearly')]), U.field('Событие', sel('trigger', TRIG, b.trigger, {
        'aria-label': 'Событие'
      }), null, 'anim_trigger'), h('div.vd-wide', null, [h('div.vd-row', {
        style: 'margin-bottom:6px'
      }, [h('span.vd-tx2', {
        text: 'Дни недели'
      }), q('anim_days')]), dayW]), U.field('Часы с', sel('h_from', hours('Весь день'), b.h_from, {
        'aria-label': 'Часы с'
      }), null, 'anim_hours'), U.field('Часы по', sel('h_to', hours('До конца дня'), b.h_to, {
        'aria-label': 'Часы по'
      }), null, 'anim_hours')])]));
      left.appendChild(fs('5. Кому', [h('div.vd-form', null, [U.field('Кому', sel('aud', AUD, b.aud, {
        'aria-label': 'Кому'
      }), null, 'anim_aud'), U.field('Город', sel('city', CITIES.map(function (c) {
        return [c, c || 'Все города'];
      }), b.city, {
        'aria-label': 'Город'
      }), null, 'anim_city'), U.field('Устройство', sel('device', DEV, b.device, {
        'aria-label': 'Устройство'
      }), null, 'anim_device'), U.field('Пол (если указан)', sel('gender', GEN, b.gender, {
        'aria-label': 'Пол (если указан)'
      }), null, 'anim_gender'), h('label.vd-check', null, [F.neutral = h('input', {
        type: 'checkbox',
        checked: b.neutral !== false,
        disabled: ro
      }), h('span', {
        text: 'Гостю и без пола — нейтральное поздравление'
      }), q('anim_neutral')])])]));
      left.appendChild(fs('6. Как часто и сколько', [h('div.vd-form', null, [U.field('Как часто', sel('freq', FREQ, b.freq, {
        'aria-label': 'Как часто'
      }), null, 'anim_freq'), U.field('Пауза между показами, ч', inp('pause_h', b.pause_h, {
        type: 'number',
        min: '0',
        max: '720'
      }), null, 'anim_pause'), U.field('Максимум показов на человека', inp('max', b.max, {
        type: 'number',
        min: '0',
        max: '50'
      }), null, 'anim_max'), U.field('Длительность, секунд', inp('dur_s', b.dur_s, {
        type: 'number',
        min: '4',
        max: '120'
      }), null, 'anim_dur'), U.field('Что при закрытии «×»', sel('close', CLOSE, b.close, {
        'aria-label': 'Что при закрытии'
      }), null, 'anim_close'), U.field('Приоритет (1–100)', inp('prio', b.prio, {
        type: 'number',
        min: '1',
        max: '100'
      }), null, 'anim_prio'), U.field('Иногда: вероятность за визит, %', inp('chance', b.chance == null ? 100 : b.chance, {
        type: 'number',
        min: '1',
        max: '100'
      }), null, 'anim_chance')])]));
      var cfBox = h('div');
      left.appendChild(fs('7. Конфликты', [cfBox], 'anim_conflict'));
      var stt = b.st || {};
      if (b.id) left.appendChild(fs('Статистика', [h('dl.vd-kv', null, [h('dt', {
        text: 'Показы'
      }), h('dd', {
        text: U.fmt(stt.shows || 0)
      }), h('dt', {
        text: 'Закрыли «×»'
      }), h('dd', {
        text: U.fmt(stt.closes || 0)
      }), h('dt', {
        text: 'Нажали кнопку'
      }), h('dd', {
        text: U.fmt(stt.clicks || 0)
      }), h('dt', {
        text: 'Доля нажатий'
      }), h('dd', {
        text: stt.shows ? Math.round(stt.clicks * 1000 / stt.shows) / 10 + ' %' : '—'
      })])], 'anim_stats'));
      var save = btn('Сохранить', function () {
        var nb = read();
        var e2 = validate(nb);
        if (e2) {
          toast(e2);
          return;
        }
        act('box_save', {
          box: nb
        }, 'Бокс сохранён. На сайте — в течение минуты. Запись — в истории.').then(function () {
          tab = 'pult';
          paintTab();
        }).catch(fail);
      }, '.vd-btn--main', 'check');
      var del = b.id ? btn('В архив', function () {
        confirmNote('Убрать бокс в архив', 'Бокс «' + b.name + '» перестанет показываться и уйдёт в архив (восстановит Виктор по журналу).', 'В архив', function () {
          return act('box_delete', {
            id: b.id
          }, 'Бокс убран в архив').then(function () {
            paintTab();
          });
        });
      }, '.vd-btn--bad.vd-btn--ghost') : null;
      save.disabled = ro;
      if (del) del.disabled = ro;
      left.appendChild(h('div.vd-row', {
        style: 'gap:8px;flex-wrap:wrap'
      }, [save, btn('Показать мне', function () {
        testMe(read());
      }, '.vd-btn--ghost', 'play'), q('anim_test'), b.id ? btn('История', function () {
        histDlg(b);
      }, '.vd-btn--ghost', 'journal') : null, h('span.vd-sp'), del]));
      var pv = previewPanel(function () {
        return read();
      });
      right.appendChild(card('Предпросмотр', [pv.node], {
        q: 'anim_preview'
      }));
      loadEngine().then(pv.redraw, pv.redraw);
      function read() {
        var o = JSON.parse(JSON.stringify(b));
        ['name', 'reason', 'goal', 'prompt', 'kind', 'art', 'img', 'tone', 'title', 'text', 'density', 'event', 'from', 'to', 'trigger', 'h_from', 'h_to', 'aud', 'city', 'device', 'freq', 'close', 'char1', 'char2', 'shape', 'side', 'cloud', 'gender'].forEach(function (k) {
          if (F[k]) o[k] = String(F[k].value || '').trim();
        });
        ['pause_h', 'max', 'dur_s', 'prio', 'chance'].forEach(function (k) {
          o[k] = +F[k].value || 0;
        });
        o.sparkle = !!F.sparkle.checked;
        o.garland = !!F.garland.checked;
        o.neutral = !!F.neutral.checked;
        o.btn = {
          t: F.btn_t.value.trim(),
          href: F.btn_href.value.trim()
        };
        var pg = F.pages.filter(function (c) {
          return c.checked;
        }).map(function (c) {
          return c.value;
        });
        o.mail = pg.indexOf('mail') > -1;
        o.pages = pg.filter(function (x) {
          return x !== 'mail';
        });
        o.days = F.days.filter(function (c) {
          return c.checked;
        }).map(function (c) {
          return +c.value;
        });
        o.yearly = !!F.yearly.checked;
        return o;
      }
      function upd() {
        var o = read();
        kindHelp.textContent = (KIND[o.kind] || [])[2] || '';
        placeOut.textContent = T(PLACE, KPLACE[o.kind]);
        clear(cfBox);
        var cf = conflicts(S, o);
        if (!cf.length) cfBox.appendChild(h('p.vd-help', {
          style: 'margin:0',
          text: 'Совпадений нет: в эти даты и на этих страницах других включённых ' + ((KIND[o.kind] || [])[1] === 'decor' ? 'украшений этого вида' : 'моментов') + ' нет.'
        }));else cfBox.appendChild(h('div.vd-note.vd-note--info', null, h('span', {
          text: 'Могут совпасть: ' + cf.map(function (x) {
            return '«' + x.name + '» (приоритет ' + x.prio + ')';
          }).join(', ') + '. Покажется один — с бо́льшим приоритетом' + ((KIND[o.kind] || [])[1] === 'moment' ? '; общий потолок не даст показать оба за визит.' : '.')
        })));
        pv.redraw();
      }
      function fill(f) {
        var touched = [];
        Object.keys(f).forEach(function (k) {
          if (k === 'pages' && Array.isArray(f.pages)) {
            F.pages.forEach(function (c) {
              c.checked = f.pages.indexOf(c.value) > -1 || c.value === 'mail' && f.mail;
              touched.push(c.parentNode);
            });
            return;
          }
          if (k === 'mail') {
            F.pages.forEach(function (c) {
              if (c.value === 'mail') {
                c.checked = f.mail;
                touched.push(c.parentNode);
              }
            });
            return;
          }
          if (k === 'btn_t') {
            F.btn_t.value = f.btn_t;
            touched.push(F.btn_t);
            return;
          }
          if (Object.prototype.hasOwnProperty.call(F, k) && F[k] && !Array.isArray(F[k]) && ['yearly', 'sparkle', 'garland', 'neutral'].indexOf(k) < 0) {
            F[k].value = f[k];
            touched.push(F[k]);
          }
        });
        if (f.event && !f.from) {
          var e = evOf(S, f.event);
          if (e) {
            F.from.value = e.from;
            F.to.value = e.to;
            touched.push(F.from, F.to);
          }
        }
        flash(touched);
        upd();
      }
      left.addEventListener('input', upd);
      left.addEventListener('change', upd);
      upd();
    }
    function hours(z) {
      var o = [['', z]];
      for (var i = 0; i < 24; i++) o.push([String(i), (i < 10 ? '0' : '') + i + ':00']);
      return o;
    }
    function flash(list) {
      list.forEach(function (x) {
        if (!x) return;
        x.classList.add('va-filled');
        var t = setTimeout(function () {
          if (live() && x.isConnected) x.classList.remove('va-filled');
        }, 2600);
        views.push(function () {
          clearTimeout(t);
        });
      });
    }
    function fs(title, kids, qk) {
      return h('fieldset.va-fs', null, [h('legend', null, [title, qk ? q(qk) : null])].concat(kids));
    }
    function validate(o) {
      if (!o.name) return 'Укажите название бокса';
      if (!KIND[o.kind]) return 'Выберите вид';
      if (o.btn.t && !/^\/(?!\/)[A-Za-z0-9\/_\-.?=&%#]*$/.test(o.btn.href)) return 'Адрес кнопки — только наш сайт, начинается с «/» (латиница, без пробелов)';
      if (o.btn.href && !o.btn.t) return 'У кнопки нет текста';
      if (o.from && o.to && o.from > o.to) return 'Дата «с» позже даты «по»';
      if (!o.from && !o.to && o.trigger === 'visit' && KIND[o.kind][1] === 'moment') return 'Для момента без дат выберите событие (например, «после публикации объявления»)';
      if (o.freq === 'always' && KIND[o.kind][1] === 'moment') return '«Каждую страницу» — только для декора. Для момента выберите «раз за визит» или реже';
      if (o.tone === 'calm' && o.btn.t) return 'Сдержанный тон — без кнопок. Уберите кнопку или смените тон';
      if (o.event === 'may9' && o.btn.t) return '9 Мая — без кнопок и акций';
      if (o.event === 'may9' && o.on && R !== 'owner') return '9 Мая включает только Владелец';
      if (o.event === 'may9' && o.kind === 'scene') return '9 Мая — без персонажей и сценок: тонкая полоса или тихая открытка';
      if (o.kind === 'scene' && !o.char1) return 'Выберите персонажа 1 (картинка из Медиатеки, папка «Гарик и Ника»)';
      if (o.chance < 1 || o.chance > 100) return 'Вероятность — от 1 до 100 %';
      if (!o.pages.length && !o.mail) return 'Выберите хотя бы одну страницу';
      if (o.h_from !== '' && o.h_to !== '' && +o.h_from >= +o.h_to) return 'Часы: «с» должно быть раньше «по»';
      return '';
    }
    function clamp(v, a, b) {
      v = Math.round(+v || 0);
      return Math.min(b, Math.max(a, v));
    }

    /* ===== предпросмотр «как увидит человек» ===== */
    function previewPanel(get) {
      var dev = 'ph',
        lt = false,
        rm = false,
        cur = null,
        stopped = false,
        at = view;
      var stage = h('div.va-stage.va-stage--ph'),
        mock = h('div.va-mock', {
          'aria-hidden': 'true'
        });
      function mk() {
        clear(mock);
        var hd = h('header', null, [h('a.va-logo', {
          text: 'ВикСейл',
          'data-vs-logo': ''
        }), h('span.va-srch')]);
        mock.appendChild(hd);
        mock.appendChild(h('div.vsa-t-slot'));
        var g = h('div.va-grid');
        for (var i = 0; i < 8; i++) g.appendChild(h('div.va-cell'));
        mock.appendChild(g);
      }
      stage.appendChild(mock);
      function b(t, fn, on) {
        var x = btn(t, function () {
          fn();
          bar.querySelectorAll('[data-g="' + x.getAttribute('data-g') + '"]').forEach(function (y) {
            y.setAttribute('aria-pressed', y === x ? 'true' : 'false');
          });
          redraw();
        }, '.vd-btn--sm');
        x.setAttribute('aria-pressed', on ? 'true' : 'false');
        return x;
      }
      var b1 = b('Телефон', function () {
          dev = 'ph';
        }, true),
        b2 = b('Компьютер', function () {
          dev = 'pc';
        }, false);
      b1.setAttribute('data-g', 'd');
      b2.setAttribute('data-g', 'd');
      var b3 = b('Тёмная', function () {
          lt = false;
        }, true),
        b4 = b('Светлая', function () {
          lt = true;
        }, false);
      b3.setAttribute('data-g', 't');
      b4.setAttribute('data-g', 't');
      var rmB = btn('Уменьшить движение: выкл', function () {
        rm = !rm;
        rmB.lastChild.textContent = 'Уменьшить движение: ' + (rm ? 'вкл' : 'выкл');
        rmB.setAttribute('aria-pressed', rm ? 'true' : 'false');
        redraw();
      }, '.vd-btn--sm');
      rmB.setAttribute('aria-pressed', 'false');
      var guest = false,
        gB = btn('Смотрит: свой пол', function () {
          guest = !guest;
          gB.lastChild.textContent = guest ? 'Смотрит: гость / пол не указан' : 'Смотрит: свой пол';
          gB.setAttribute('aria-pressed', guest ? 'true' : 'false');
          redraw();
        }, '.vd-btn--sm');
      var again = btn('Повторить', function () {
        redraw();
      }, '.vd-btn--sm.vd-btn--ghost', 'play');
      var bar = h('div.va-pvbar', null, [b1, b2, b3, b4, rmB, gB, again]);
      var note = h('p.vd-help', {
        style: 'margin-top:8px'
      });
      var t = 0;
      function stop() {
        if (stopped) return;
        stopped = true;
        clearTimeout(t);
        if (cur && typeof cur.stop === 'function') cur.stop();
        cur = null;
        views = views.filter(function (fn) {
          return fn !== stop;
        });
      }
      views.push(stop);
      function redraw() {
        if (stopped || !live() || at !== view || !stage.isConnected) return;
        clearTimeout(t);
        t = setTimeout(function () {
          if (stopped || !live() || at !== view || !stage.isConnected) {
            stop();
            return;
          }
          if (cur && cur.stop) cur.stop();
          cur = null;
          stage.className = 'va-stage va-stage--' + dev + (lt ? ' is-lt' : '');
          mk();
          var vw = dev === 'ph' ? 375 : 1280,
            vh = dev === 'ph' ? 750 : 800; // настоящий размер экрана, уменьшенный под окно предпросмотра
          mock.style.width = vw + 'px';
          mock.style.height = vh + 'px';
          mock.style.transform = 'scale(' + ((stage.clientWidth || (dev === 'ph' ? 240 : 380)) / vw).toFixed(4) + ')';
          if (!window.VSAnim || typeof window.VSAnim.preview !== 'function') {
            note.textContent = 'Механизм анимации не загрузился — предпросмотр недоступен.';
            return;
          }
          var bx = get();
          var sb = siteBox(S, bx);
          gB.style.display = bx.gender && bx.gender !== 'any' ? '' : 'none';
          if (guest && bx.gender && bx.gender !== 'any') {
            if (!bx.neutral) {
              note.textContent = 'Гостю и тем, кто пол не указал, этот бокс не показывается (нейтральное поздравление выключено).';
              return;
            }
            sb = neutralOf(sb);
          }
          cur = window.VSAnim.preview(sb, {
            sel: {
              header: 'header',
              logo: '[data-vs-logo]'
            }
          }, {
            host: mock,
            phone: dev === 'ph',
            light: lt,
            rm: rm
          });
          note.textContent = rm && bx.kind === 'snow' ? 'С «уменьшить движение» снег не показывается — так и задумано.' : bx.kind === 'mascot' && !sb.img ? 'Гарик/Ника не показываются, пока нет картинки из Медиатеки.' : (KIND[bx.kind] || [])[2] || '';
        }, 120);
      }
      return {
        node: h('div', null, [bar, stage, note]),
        redraw: redraw,
        stop: stop
      };
    }
    function previewDlg(b) {
      var pv = previewPanel(function () {
        return b;
      });
      ownDialog('Предпросмотр: ' + (b.name || 'бокс'), h('div', {
        style: 'min-width:min(560px,80vw)'
      }, [pv.node]), [{
        t: 'Закрыть'
      }], pv.stop);
      loadEngine().then(pv.redraw, pv.redraw);
    }
    var testPending = null;
    function testMe(b) {
      if (!live() || capPending || capUncertain || testPending && testPending.view === view) return;
      var at = view,
        operation = {
          view: view
        };
      if (!VD.demo) {
        if (!b.id) {
          toast('Сначала сохраните бокс');
          return;
        }
        testPending = operation;
        api('test_link', {
          id: b.id
        }).then(function (j) {
          if (!live() || at !== view || testPending !== operation) return;
          /* АУДИТ-3 19-10: блокировка // сохранена; AP095 дополнительно проверяет строковый тип. */
          var u = j && typeof j.url === 'string' && /^\/(?:search\/|account\/(?:messages\/)?)?\?vs_anim_preview=1#vs_anim_test=[a-f0-9]{24}$/.test(j.url) ? j.url : '';
          if (u) window.open(u, '_blank', 'noopener');else toast('Ссылка не получена');
        }).catch(function (e) {
          if (live() && at === view && testPending === operation) fail(e);
        }).then(function () {
          if (testPending === operation) testPending = null;
        });
        return;
      }
      testPending = operation;
      loadEngine().then(function (A) {
        if (!live() || at !== view || testPending !== operation) return;
        if (!A || typeof A.test !== 'function') throw new Error('Предпросмотр недоступен');
        var shown = A.test(siteBox(S, b), {
          sel: {
            header: '.vd-top',
            logo: '.vd-brand'
          }
        });
        if (shown && typeof shown.stop === 'function') views.push(function () {
          shown.stop();
        });
        toast('Показано на этой странице только вам. В статистику не идёт.');
      }).catch(function (e) {
        if (live() && at === view && testPending === operation) fail(e);
      }).then(function () {
        if (testPending === operation) testPending = null;
      });
    }
    function histDlg(b) {
      var rows = (S.log || []).filter(function (x) {
        return x.box === b.name;
      });
      ownDialog('История: ' + b.name, h('div', {
        style: 'min-width:min(640px,86vw)'
      }, [U.table([{
        t: 'Когда',
        k: 'at'
      }, {
        t: 'Кто',
        k: 'who'
      }, {
        t: 'Что',
        k: 'what'
      }, {
        t: 'Для чего',
        f: function (x) {
          return x.goal ? (x.reason ? x.reason + ' · ' : '') + x.goal : '—';
        }
      }, {
        t: 'Что происходит',
        f: function (x) {
          return short(x.prompt);
        }
      }, {
        t: 'Было',
        f: function (x) {
          return short(x.before);
        }
      }, {
        t: 'Стало',
        f: function (x) {
          return short(x.after);
        }
      }], rows, {
        min: 900,
        empty: 'Изменений ещё не было (в демо история копится в этой вкладке браузера).'
      }), h('p.vd-help', {
        text: 'Те же записи — в «Журнале действий Владельца». Удалить нельзя.'
      })]), [{
        t: 'Закрыть'
      }]);
    }
    function short(v) {
      v = String(v == null ? '' : v);
      return v.length > 120 ? v.slice(0, 117) + '…' : v || '—';
    }
    function confirmNote(title, text, okText, run, cancel) {
      var note = h('textarea.vd-ta', {
        rows: '2',
        maxlength: '200',
        'aria-label': 'Комментарий для журнала (по желанию)',
        placeholder: 'Почему меняем (по желанию)',
        style: 'min-height:60px;font-family:inherit;width:100%'
      });
      var node = h('div.vd-stack', null, [h('p', {
          text: text
        }), h('label.vd-field', null, [h('span', {
          text: 'Комментарий для журнала'
        }), note])]),
        work = null,
        done = false, ownerView = view, ownerLost = false;
      function restore() {
        if (!done && cancel) cancel();
      }
      ownDialog(title, node, [{
        t: 'Отмена'
      }, {
        t: okText,
        main: true,
        fn: function (close) {
          if (!live() || ownerView !== view || ownerLost || !node.isConnected || work && (work.confirmationOwnerLost || !work.waitingForCode)) return false;
          var attempt;
          try {
            actionOwner = node;
            attempt = run(note.value.trim());
          } catch (e) {
            restore();
            fail(e);
            return false;
          } finally {
            actionOwner = null;
          }
          work = attempt;
          attempt.then(function () {
            if (work !== attempt || !node.isConnected) return;
            done = true;
            close();
          }).catch(function (e) {
            if (work !== attempt || !node.isConnected) return;
            work = null;
            if (attempt.confirmationOwnerLost) ownerLost = true; if (!attempt.confirmationSuperseded) restore();
            fail(e);
          });
          return false;
        }
      }], restore);
    }

    /* ===== 2. ПОМОЩНИКИ ГАРИК И НИКА — встраиваем готовый экран пакета 54, не дублируем ===== */
    var mascotBody=null,mascotDispose=null;function clearMascot(){var close=mascotDispose;mascotDispose=null;mascotBody=null;if(typeof close==="function")close();}
    function mascot() {
      var sub = h('div');
      var can54 = ['owner', 'accountant', 'admin'].indexOf(R) > -1;
      if (VD.SCREENS && VD.SCREENS.mascot_anim && can54) {
        body.appendChild(h('p.vd-help', {
          style: 'margin:0 0 10px',
          text: 'Это тот же экран, что «Помощники: живая анимация» (пакет 54) — изменения здесь и там одни и те же.'
        }));
        body.appendChild(sub);
        mascotBody=sub;var cleanup=VD.SCREENS.mascot_anim(sub,{});mascotDispose=typeof cleanup==="function"?cleanup:null;
      } else body.appendChild(h('div.vd-note.vd-note--info', null, h('span', {
        text: can54 ? 'Модуль живой анимации помощников (vs-dash-mascot.js, пакет 54) не подключён на этой странице.' : 'Выключатель живой анимации и выбор сценария видят Владелец, Бухгалтер и Администратор (пакет 54).'
      })));
      var opts = [['', 'Нет картинки — не показывать']].concat(S.media.filter(function (m) {
        return m.folder === 'mascot';
      }).map(function (m) {
        return [m.id, m.name + (m.example ? ' — пример, не утверждено' : '')];
      }));
      var rows = S.events.map(function (e) {
        var s = U.select(opts, (S.mascot_slots || {})[e.key] || '', {
          'aria-label': 'Картинка для ' + e.t
        });
        s.disabled = !EDIT;
        s.addEventListener('change', function () {
          act('slot_save', {
            ev: e.key,
            media: s.value
          }, 'Сохранено').catch(fail);
        });
        return {
          t: e.t,
          s: s
        };
      });
      body.appendChild(card('Праздничные образы Гарика и Ники (на будущее)', [h('p.vd-help', {
        style: 'margin:0 0 10px',
        text: 'Сейчас картинок нет — помощники в праздники выглядят как обычно. Картинки не генерируем без решения Владельца: сначала дизайнер, потом «Утвердить» в Медиатеке.'
      }), U.table([{
        t: 'Праздник',
        k: 't'
      }, {
        t: 'Картинка из Медиатеки (папка «Гарик и Ника»)',
        f: function (x) {
          return x.s;
        }
      }], rows, {
        min: 420
      })], {
        q: 'anim_mascot_fut'
      }));
    }

    /* ===== 3. ПРАЗДНИКИ И СЕЗОНЫ ===== */
    function events() {
      var wrap = h('div');
      S.events.forEach(function (e) {
        var n = S.boxes.filter(function (b) {
          return b.event === e.key;
        }).length;
        var sw = U.sw(!!e.on, 'Праздник «' + e.t + '» включён', function (v, cb) {
          saveEv(e, {
            on: v
          }).catch(function (x) {
            cb(false);
            fail(x);
          });
        }, {
          disabled: !EDIT
        });
        var f1 = U.input(e.from, {
            type: 'date',
            'aria-label': e.t + ': с'
          }),
          f2 = U.input(e.to, {
            type: 'date',
            'aria-label': e.t + ': по'
          });
        f1.disabled = f2.disabled = !EDIT;
        var pl = h('div.vd-chips', {
          role: 'group',
          'aria-label': 'Где показывать: ' + e.t
        });
        [['header', 'шапка'], ['logo', 'логотип'], ['home', 'главная'], ['lk', 'кабинет'], ['mail', 'письма']].forEach(function (p) {
          var c = h('input', {
            type: 'checkbox',
            checked: (e.places || []).indexOf(p[0]) > -1,
            disabled: !EDIT,
            'aria-label': p[1]
          });
          c.addEventListener('change', function () {
            var ps = (e.places || []).filter(function (x) {
              return x !== p[0];
            });
            if (c.checked) ps.push(p[0]);
            saveEv(e, {
              places: ps
            }).catch(fail);
          });
          pl.appendChild(h('label.vd-chip', null, [c, p[1]]));
        });
        var sv = btn('Сохранить даты', function () {
          if (f1.value && f2.value && f1.value > f2.value) {
            toast('Дата «с» позже даты «по»');
            return;
          }
          saveEv(e, {
            from: f1.value,
            to: f2.value
          }).catch(fail);
        }, '.vd-btn--sm');
        sv.disabled = !EDIT;
        var main = S.boxes.filter(function (b) {
          return b.event === e.key && KIND[b.kind] && KIND[b.kind][1] === 'moment';
        })[0] || S.boxes.filter(function (b) {
          return b.event === e.key;
        })[0];
        wrap.appendChild(h('div.va-ev', null, [h('div', null, [h('h3', null, [e.t, ' ', e.tone === 'calm' ? h('span.vd-chip', {
          style: 'font-size:11px;padding:2px 7px',
          text: 'сдержанно'
        }) : null]), h('small', {
          text: (e.note ? e.note + ' ' : '') + 'Боксов: ' + n + '.'
        }), h('div', {
          style: 'margin-top:6px'
        }, pl)]), h('div.vd-row', {
          style: 'flex-wrap:wrap;gap:6px'
        }, [h('label.vd-field', {
          style: 'flex:1 1 130px'
        }, [h('span', {
          text: 'с'
        }), f1]), h('label.vd-field', {
          style: 'flex:1 1 130px'
        }, [h('span', {
          text: 'по'
        }), f2]), sv]), h('div.vd-row', {
          style: 'flex-wrap:wrap;gap:6px;justify-content:flex-end'
        }, [sw, btn('Боксы (' + n + ')', function () {
          filt.ev = e.key;
          tab = 'pult';
          paint();
        }, '.vd-btn--sm.vd-btn--ghost', 'cards'), main ? btn('Предпросмотр', function () {
          previewDlg(main);
        }, '.vd-btn--sm.vd-btn--ghost', 'eye') : null, EDIT ? btn('Новый бокс', function () {
          tab = 'pult';
          paint();
          editor(B({
            event: e.key,
            from: e.from,
            to: e.to,
            tone: e.tone === 'calm' ? 'calm' : 'joy',
            name: e.t + ' — '
          }));
        }, '.vd-btn--sm.vd-btn--ghost', 'sparkle') : null])]));
      });
      body.appendChild(card('Праздники и сезоны России', [h('p.vd-help', {
        style: 'margin:0 0 10px',
        text: 'Даты по Москве. «Каждый год» — бот «Праздничный календарь» сам переносит даты на следующий год. Выключенный праздник выключает все свои боксы.'
      }), wrap], {
        q: 'anim_events'
      }));
    }
    function saveEv(e, ch) {
      var ev = {
        key: e.key
      };
      Object.keys(ch).forEach(function (k) {
        ev[k] = ch[k];
      });
      return act('event_save', {
        ev: ev
      }, 'Праздник «' + e.t + '» сохранён');
    }

    /* ===== 4. МЕДИАТЕКА ===== */
    var mf = {
      folder: '',
      type: '',
      q: ''
    };
    function mediaTab() {
      var folders = [['', 'Все папки']].concat(S.events.map(function (e) {
        return [e.key, e.t];
      })).concat([['mascot', 'Гарик и Ника'], ['common', 'Общее']]);
      var types = [['', 'Все виды'], ['svg', 'Встроенный SVG (из кода)'], ['css', 'CSS-анимация (из кода)'], ['webp', 'WebP'], ['webp_anim', 'Анимированный WebP'], ['png', 'PNG'], ['jpg', 'JPEG']];
      var fsel = U.select(folders, mf.folder, {
          'aria-label': 'Папка'
        }),
        tsel = U.select(types, mf.type, {
          'aria-label': 'Вид файла'
        }),
        qq = U.input(mf.q, {
          type: 'search',
          placeholder: 'Название или тег',
          'aria-label': 'Поиск по названию и тегам'
        });
      var grid = h('div.va-media');
      function draw() {
        clear(grid);
        var rows = S.media.filter(function (m) {
          return (!mf.folder || m.folder === mf.folder) && (!mf.type || m.type === mf.type) && (!mf.q || (m.name + ' ' + (m.tags || []).join(' ')).toLowerCase().indexOf(mf.q.toLowerCase()) > -1);
        });
        if (!rows.length) grid.appendChild(h('p.vd-mute', {
          text: 'Ничего не найдено.'
        }));
        rows.forEach(function (m) {
          var th = h('div.va-mi__th');
          if (m.url) {
            var ti = h('img', {
              src: m.url,
              alt: '',
              loading: 'lazy'
            });
            ti.addEventListener('error', function () {
              ti.replaceWith(h('span.vd-mute', {
                text: 'файл-пример — у Игоря, придёт после «да»'
              }));
            });
            th.appendChild(ti);
          } else if (window.VSAnim && window.VSAnim.art && typeof window.VSAnim.art[m.art] === 'function') th.appendChild(window.VSAnim.art[m.art]());else th.appendChild(h('span.vd-mute', {
            text: m.type === 'css' ? 'CSS-анимация' : m.art === 'hat' ? 'колпачок' : m.art === 'garland' ? 'гирлянда' : '—'
          }));
          var ap = OWNER && m.example ? btn('Утвердить', function () {
            act('media_approve', {
              id: m.id
            }, 'Утверждено — можно выводить на сайт').catch(fail);
          }, '.vd-btn--sm', 'check') : null;
          var dl = EDIT && !/^пакет/.test(m.by) ? btn('Удалить', function () {
            confirmNote('Удалить из Медиатеки', 'Файл «' + m.name + '» уйдёт в корзину на 30 дней. Боксы с ним перестанут его показывать.', 'Удалить', function () {
              return act('media_delete', {
                id: m.id
              }, 'Удалено (в корзину на 30 дней)');
            });
          }, '.vd-btn--sm.vd-btn--ghost') : null;
          grid.appendChild(h('div.va-mi', null, [th, h('div.va-mi__n', {
            text: m.name
          }), h('div.vd-row', {
            style: 'flex-wrap:wrap'
          }, [m.example ? h('span.va-ex', {
            text: 'пример — не утверждено'
          }) : h('span.va-ok', {
            text: 'утверждено'
          }), h('span.vd-mute', {
            text: T(types, m.type) + (m.kb ? ', ' + m.kb + ' КБ' : '')
          })]), h('span.vd-mute', {
            text: 'Папка: ' + T(folders, m.folder) + (m.tags && m.tags.length ? ' · #' + m.tags.join(' #') : '')
          }), h('span.vd-mute', {
            text: 'Загрузил: ' + m.by + ', ' + m.at
          }), h('div.vd-row', {
            style: 'flex-wrap:wrap'
          }, [ap, dl])]));
        });
      }
      fsel.addEventListener('change', function () {
        mf.folder = fsel.value;
        draw();
      });
      tsel.addEventListener('change', function () {
        mf.type = tsel.value;
        draw();
      });
      qq.addEventListener('input', function () {
        mf.q = qq.value;
        draw();
      });
      var up = btn('Загрузить', function () {
        uploadDlg(folders);
      }, '.vd-btn--main', 'upload');
      up.disabled = !EDIT;
      body.appendChild(card('Медиатека', [h('div.vd-filters', null, [U.field('Папка', fsel), U.field('Вид', tsel), U.field('Поиск', qq), up, q('anim_upload')]), grid, h('p.vd-help', {
        style: 'margin-top:10px',
        text: 'Встроенные рисунки (букет, подарок, звезда, свеча, колпачок, гирлянда, снег) — примеры из кода пакета 67, весят 0,4–2 КБ. На сайте показываются, пока Владелец не заменит их своими картинками; в отчётах помечены «пример».'
      })], {
        q: 'anim_media'
      }));
      var mediaView = view;
      function currentDraw() {
        if (live() && mediaView === view && grid.isConnected) draw();
      }
      if (!window.VSAnim) loadEngine().then(currentDraw, currentDraw);else draw();
    }
    function sniff(buf) {
      // тип по содержимому (как щит загрузок), не по имени
      var b = new Uint8Array(buf),
        s = function (o, n) {
          return String.fromCharCode.apply(null, b.slice(o, o + n));
        };
      if (b[0] === 0xFF && b[1] === 0xD8 && b[2] === 0xFF) return 'jpg';
      if (s(1, 3) === 'PNG') return 'png';
      if (s(0, 4) === 'RIFF' && s(8, 4) === 'WEBP') {
        if (s(12, 4) === 'VP8X' && b[20] & 2) return 'webp_anim';
        return 'webp';
      }
      return '';
    }
    function uploadDlg(folders) {
      var file = h('input', {
        type: 'file',
        accept: 'image/webp,image/png,image/jpeg',
        'aria-label': 'Файл'
      });
      var name = U.input('', {
        maxlength: '80',
        placeholder: 'Например: Ника с букетом',
        'aria-label': 'Название'
      });
      var fold = U.select(folders.slice(1), 'common', {
        'aria-label': 'Папка'
      });
      var tags = U.input('', {
        maxlength: '120',
        placeholder: 'через запятую: букет, весна',
        'aria-label': 'Теги'
      });
      var msg = h('p.vd-help', {
        text: 'WebP, PNG, JPEG. Картинка до 300 КБ, анимированный WebP — до 500 КБ. SVG, GIF, Lottie, видео — нельзя.'
      });
      var node = h('div.vd-form', null, [h('div.vd-wide', null, U.field('Файл', file)), U.field('Название', name), U.field('Папка', fold), h('div.vd-wide', null, U.field('Теги', tags)), h('div.vd-wide', null, msg)]),
        busy = false,
        at = view;
      function current() {
        return live() && at === view && node.isConnected;
      }
      ownDialog('Загрузить в Медиатеку', node, [{
        t: 'Отмена'
      }, {
        t: 'Загрузить',
        main: true,
        fn: function (close) {
          if (!current() || busy || !EDIT || capPending || capUncertain) return false;
          var f = file.files && file.files[0];
          if (!f) {
            msg.textContent = 'Выберите файл';
            return false;
          }
          if (!name.value.trim()) {
            msg.textContent = 'Укажите название';
            return false;
          }
          var accepted = {
              name: name.value.trim().slice(0, 80),
              folder: fold.value,
              tags: tags.value.split(',').map(function (x) {
                return x.trim().slice(0, 24);
              }).filter(Boolean).slice(0, 8)
            },
            url = '',
            id = 0;
          busy = true; mediaInFlight++;
          Promise.resolve().then(function () {
            if (!current()) throw quiet();
            return f.slice(0, 32).arrayBuffer();
          }).then(function (buf) {
            if (!current()) throw quiet();
            var t = sniff(buf),
              kb = Math.round(f.size / 102.4) / 10;
            if (!t) throw new Error('Этот файл не подходит: по содержимому это не WebP, PNG или JPEG. SVG, GIF, Lottie и видео загружать нельзя.');
            if (f.size > (t === 'webp_anim' ? 500 : 300) * 1024) throw new Error('Слишком тяжёлый файл: ' + kb + ' КБ. Предел — ' + (t === 'webp_anim' ? 500 : 300) + ' КБ. Сожмите и попробуйте снова.');
            id = ++sequence;
            if (VD.demo) {
              url = URL.createObjectURL(f);
              demoURLs[url] = true;
              if (capPending || capUncertain) return Promise.reject(quiet());
              return api('media_upload', {
                item: {
                  name: accepted.name,
                  type: t,
                  folder: accepted.folder,
                  tags: accepted.tags,
                  kb: kb,
                  url: url
                }
              });
            }
            var fd = new FormData();
            fd.append('file', f);
            fd.append('name', accepted.name);
            fd.append('folder', accepted.folder);
            fd.append('tags', accepted.tags.join(','));
            if (capPending || capUncertain) return Promise.reject(quiet());
            return api('media_upload', fd);
          }).then(function (j) {
            if (!current() || id !== sequence) {
              if (VD.demo && j && Array.isArray(j.media)) syncDemoURLs(j);
              return;
            }
            accept(j);
            close();
            toast('Загружено. Пока это «пример» — на сайт попадёт после «Утвердить» Владельцем.');
            paintTab();
          }).catch(function (e) {
            if (url) {
              URL.revokeObjectURL(url);
              delete demoURLs[url];
            }
            if (current() && !(e && e.animQuiet)) msg.textContent = e.message || 'Не получилось загрузить файл';
          }).then(function () {
            busy = false; mediaInFlight--;
          });
          return false;
        }
      }]);
    }

    /* ===== 5. АКЦИИ К ПРАЗДНИКАМ ===== */
    function promo() {
      body.appendChild(h('div.vd-note.vd-note--info', {
        style: 'margin-bottom:12px'
      }, h('span', {
        text: 'Все механики — под выключателями и по умолчанию ВЫКЛЮЧЕНЫ. ВикКойны — только через единый учёт ТЗ v7 (bonusCredit), срок жизни — по пакету 50. Промокоды к праздникам — в разделе «Промокоды».'
      })));
      body.appendChild(h('div.vd-row', {
        style: 'margin-bottom:12px'
      }, [btn('Открыть «Промокоды»', function () {
        VD.go('refguard');
      }, '.vd-btn--sm.vd-btn--ghost', 'gift'), q('anim_promo')]));
      S.promos.forEach(function (p) {
        var canP = p.coins ? COINS : EDIT || COINS;
        var on = U.swRow(p.t, p.on ? 'Включена: ' + rus(p.from) + ' — ' + rus(p.to) : 'Выключена (черновик)', !!p.on, function (v, cb) {
          var nb = rd();
          nb.on = v;
          confirmNote(v ? 'Включить акцию' : 'Выключить акцию', v ? 'Акция начнёт работать в свои даты. Правила должны быть опубликованы по адресу ' + nb.rules_url + '.' + (p.coins ? ' ВикКойны начисляются по учёту ТЗ v7 в пределах потолков.' : '') : 'Акция остановится сразу. Уже начисленное не отзывается.', v ? 'Включить' : 'Выключить', function () {
            var currentDraft = rd();
            currentDraft.on = v;
            if (JSON.stringify(currentDraft) !== JSON.stringify(nb)) return Promise.reject(new Error('Поля акции изменились. Закройте подтверждение и повторите переключение для новых значений.'));
            return act('promo_save', {
              promo: nb
            }, v ? 'Акция включена' : 'Акция выключена');
          }, function () {
            cb(false);
          });
        }, {
          disabled: !canP
        });
        var f1 = U.input(p.from, {
            type: 'date',
            'aria-label': p.t + ': с'
          }),
          f2 = U.input(p.to, {
            type: 'date',
            'aria-label': p.t + ': по'
          });
        var rules = h('textarea.vd-ta.va-rules', {
          rows: '5',
          maxlength: '6000',
          'aria-label': 'Правила акции',
          placeholder: 'Организатор: ИП Фамилия Имя Отчество, ОГРНИП …. Сроки: … Кто участвует: … Что получает участник: … Ограничения: … Как отказаться: …',
          style: 'width:100%;font-family:inherit'
        });
        rules.value = p.rules || '';
        var url = U.input(p.rules_url, {
          maxlength: '120',
          'aria-label': 'Адрес страницы правил'
        });
        var cd = U.input(p.coins_day, {
            type: 'number',
            min: '0',
            max: '100',
            'aria-label': 'ВикКойнов в день'
          }),
          cm = U.input(p.coins_max, {
            type: 'number',
            min: '0',
            max: '5000',
            'aria-label': 'Максимум на человека'
          }),
          bu = U.input(p.budget, {
            type: 'number',
            min: '0',
            max: '10000000',
            'aria-label': 'Общий потолок ВикКойнов'
          });
        [f1, f2, rules, url].forEach(function (x) {
          x.disabled = !canP;
        });
        [cd, cm, bu].forEach(function (x) {
          x.disabled = !COINS;
        });
        function rd() {
          return {
            key: p.key,
            on: !!p.on,
            from: f1.value,
            to: f2.value,
            rules: rules.value.trim(),
            rules_url: url.value.trim(),
            coins_day: +cd.value || 0,
            coins_max: +cm.value || 0,
            budget: +bu.value || 0
          };
        }
        var sv = btn('Сохранить', function () {
          var nb = rd();
          if (nb.from && nb.to && nb.from > nb.to) {
            toast('Дата «с» позже даты «по»');
            return;
          }
          if (!/^\/pages\/[a-z0-9\-\/]{2,80}$/.test(nb.rules_url)) {
            toast('Адрес правил — страница сайта: /pages/akcii/…');
            return;
          }
          act('promo_save', {
            promo: nb
          }, 'Акция сохранена').catch(fail);
        }, '.vd-btn--sm', 'check');
        sv.disabled = !canP;
        body.appendChild(h('section.vd-card.va-promo', {
          'aria-label': p.t,
          style: 'margin-bottom:12px'
        }, [on, h('p.vd-tx2', {
          style: 'margin:8px 0 0',
          text: p.about
        }), h('div.vd-form', null, [U.field('С', f1), U.field('По', f2), h('div.vd-wide', null, U.field('Правила акции (публичные)', rules, rules.value.length + ' знаков; для включения — не меньше 200', 'anim_rules')), h('div.vd-wide', null, U.field('Страница правил на сайте', url)), p.coins ? U.field('ВикКойнов в день', cd, null, 'anim_coins_day') : null, p.coins ? U.field('Максимум на человека', cm, null, 'anim_coins_max') : null, p.coins ? h('div.vd-wide', null, U.field('Общий потолок акции, ВикКойнов', bu, null, 'anim_budget')) : null]), h('div.vd-row', {
          style: 'margin-top:10px;flex-wrap:wrap'
        }, [sv, p.coins ? h('span.vd-chip', {
          text: 'с ВикКойнами: меняют Владелец и Бухгалтер'
        }) : h('span.vd-chip', {
          text: 'без ВикКойнов'
        })])]));
      });
    }

    /* ===== 6. РАСПИСАНИЕ И ИСТОРИЯ ===== */
    function sched() {
      var d0 = new Date(),
        ev = [];
      S.boxes.forEach(function (b) {
        if (!b.on) return;
        if (b.from) ev.push([b.from, 'Включится', b]);
        if (b.to) ev.push([iso(addD(new Date(b.to), 1)), 'Выключится', b]);
      });
      var lim = iso(addD(d0, 90)),
        t0 = today();
      ev = ev.filter(function (x) {
        return x[0] >= t0 && x[0] <= lim;
      }).sort(function (a, b) {
        return a[0] < b[0] ? -1 : 1;
      });
      var tl = h('ol.va-tl');
      if (!ev.length) tl.appendChild(h('li', null, [h('span', {
        text: '—'
      }), h('span', {
        text: 'В ближайшие 90 дней ничего не включается и не выключается.'
      })]));
      ev.forEach(function (x) {
        tl.appendChild(h('li' + (x[1] === 'Выключится' ? '.is-off' : ''), null, [h('b', {
          style: 'font-weight:500',
          text: rus(x[0])
        }), h('span', {
          text: x[1] + ': «' + x[2].name + '»'
        })]));
      });
      var dp = U.input(iso(addD(d0, 70)), {
          type: 'date',
          'aria-label': 'Дата'
        }),
        out = h('div', {
          style: 'margin-top:10px'
        });
      function day() {
        clear(out);
        var d = dp.value;
        if (!d) return;
        var act2 = S.boxes.filter(function (b) {
          var e = b.event ? evOf(S, b.event) : null;
          return S.master && b.on && (!e || e.on) && inDates(b, d) && (b.trigger || 'visit') === 'visit';
        });
        var mo = act2.filter(function (b) {
          return KIND[b.kind] && KIND[b.kind][1] === 'moment';
        }).sort(function (a, b) {
          return b.prio - a.prio;
        });
        out.appendChild(U.table([{
          t: 'Бокс',
          k: 'name'
        }, {
          t: 'Вид',
          f: function (b) {
            return KIND[b.kind] ? KIND[b.kind][0] : '—';
          }
        }, {
          t: 'Страницы',
          f: function (b) {
            return (b.pages || []).map(function (p) {
              return T(PAGES, p);
            }).join(', ');
          }
        }, {
          t: 'Кто покажется',
          f: function (b) {
            return KIND[b.kind] && KIND[b.kind][1] === 'decor' ? 'декор — тихо, вместе с другими' : b === mo[0] ? 'момент — покажется первым (приоритет ' + b.prio + ')' : 'момент — ждёт следующего визита';
          }
        }], act2, {
          min: 560,
          empty: 'В этот день праздничных боксов нет.'
        }));
      }
      dp.addEventListener('change', day);
      body.appendChild(card('Ближайшие 90 дней', [tl], {
        q: 'anim_sched'
      }));
      body.appendChild(card('Что увидит посетитель в день…', [h('div.vd-filters', null, [U.field('Дата', dp)]), out], {
        q: 'anim_day'
      }));
      body.appendChild(card('История изменений (все боксы)', [U.table([{
        t: 'Когда',
        k: 'at'
      }, {
        t: 'Кто',
        k: 'who'
      }, {
        t: 'Что',
        k: 'what'
      }, {
        t: 'Бокс',
        f: function (x) {
          return x.box || '—';
        }
      }, {
        t: 'Для чего',
        f: function (x) {
          return x.goal ? (x.reason ? x.reason + ' · ' : '') + x.goal : '—';
        }
      }, {
        t: 'Что происходит',
        f: function (x) {
          return short(x.prompt);
        }
      }, {
        t: 'Было',
        f: function (x) {
          return short(x.before);
        }
      }, {
        t: 'Стало',
        f: function (x) {
          return short(x.after);
        }
      }], (S.log || []).slice(0, 100), {
        min: 1000,
        empty: 'Изменений ещё не было.'
      })], {
        q: 'anim_hist'
      }));
      day();
    }
    load();return dispose;
  };
}(y, j, $, V, O, g, u, A, P, h, f, L, C, N, _, w, b, x, k, M, v, I, S, q, R, E, n, e, a, B, ee, fe, r, o, i, ue, l, se, t, T, D, m, le, me, ce, d, s, oe)))}function R(e,n){for(var t=0;t<e.length;t++)if(e[t][0]===n)return e[t][1];return n||"—"}function T(e){var n=function(e){return(e<10?"0":"")+e};return e.getFullYear()+"-"+n(e.getMonth()+1)+"-"+n(e.getDate())}function B(e,n){var t=new Date(e);return t.setDate(t.getDate()+n),t}function U(){var e=new Date,n=function(e){return(e<10?"0":"")+e};return n(e.getDate())+"."+n(e.getMonth()+1)+"."+e.getFullYear()+" "+n(e.getHours())+":"+n(e.getMinutes())}function H(){return{owner:"Заревнюк И. В.",accountant:"Дружинина О. Н.",admin:"Васильков В. В.",editor:"Редактор"}[v]||"Сотрудник"}function $(e){var n={id:"",on:!1,name:"",goal:"",prompt:"",kind:"card",art:"",img:"",title:"",text:"",btn:{t:"",href:""},tone:"joy",pages:["home"],mail:!1,event:"",from:"",to:"",yearly:!0,days:[],h_from:"",h_to:"",trigger:"visit",aud:"all",city:"",device:"all",freq:"day",pause_h:0,max:0,dur_s:10,close:"event",prio:50,density:"normal",char1:"",char2:"",shape:"snow",cloud:"",side:"rand",sparkle:!1,garland:!1,chance:100,gender:"any",neutral:!0,reason:"",st:{shows:0,closes:0,clicks:0}};return Object.keys(e||{}).forEach((function(t){n[t]=e[t]})),n}function Y(e,n,t,a,i,r,o,l){return{id:e,name:n,type:t,folder:a,tags:i,by:r.by,at:r.at,example:r.example,art:o,kb:l,url:""}}function Z(e,n,t,a,i,r,o){return{key:e,t:n,about:t,coins:a,on:!1,from:"",to:"",rules:"",rules_url:"/pages/akcii/"+e.replace("_","-"),coins_day:i,coins_max:r,budget:o,status:"draft"}}function X(){if(W)return W;var n=null;try{n=JSON.parse(localStorage.getItem(J)||"null")}catch(e){n=null}return W=n&&n.boxes?n:function(){var n,t,a,i,r,o=(t=function(e){var n=new Date(e,11,0);return n.setDate(n.getDate()-n.getDay()),n}(n=2026),a=new Date(n,10,1),i=B(a,(4-a.getDay()+7)%7+21),r=B(i,1),[{key:"ny",t:"Новый год",from:n+"-12-20",to:n+1+"-01-08",on:!0,tone:"joy",places:["header","logo","home","lk","mail"]},{key:"xmas",t:"Рождество",from:n+1+"-01-06",to:n+1+"-01-08",on:!0,tone:"calm",places:["home","lk"],note:"Тепло и спокойно: звезда, свечи, Гарик и Ника с открыткой-звездой. Без призывов. С 6 по 8 января рождественская открытка главнее новогодней, снег остаётся."},{key:"val",t:"14 февраля",from:n+1+"-02-13",to:n+1+"-02-14",on:!1,tone:"joy",places:["home"]},{key:"f23",t:"23 Февраля",from:n+1+"-02-21",to:n+1+"-02-23",on:!0,tone:"calm",places:["home"],note:"Сдержанно: без «мужских» шуток и стереотипов, без военной атрибутики."},{key:"m8",t:"8 Марта",from:n+1+"-03-06",to:n+1+"-03-08",on:!0,tone:"joy",places:["home","lk"]},{key:"may1",t:"1 Мая",from:n+1+"-04-30",to:n+1+"-05-01",on:!1,tone:"joy",places:["home"]},{key:"may9",t:"9 Мая — День Победы",from:n+1+"-05-08",to:n+1+"-05-09",on:!1,tone:"calm",places:["home"],note:"Только память и уважение: без акций, кнопок «купить», шуток и георгиевской ленты в оформлении. Включает Владелец."},{key:"jun12",t:"День России",from:n+1+"-06-11",to:n+1+"-06-12",on:!1,tone:"calm",places:["home"]},{key:"sep1",t:"1 сентября",from:n+1+"-08-25",to:n+1+"-09-01",on:!1,tone:"joy",places:["home"],note:"Сезон «школьных» объявлений — хороший повод для подборки."},{key:"mom",t:"День матери",from:T(B(t,-2)),to:T(t),on:!1,tone:"joy",places:["home"]},{key:"bf",t:"Чёрная пятница (по желанию)",from:T(r),to:T(B(r,3)),on:!1,tone:"joy",places:["home"],note:"Только если есть реальная выгода для людей (скидки на услуги ВикСейл). Иначе не включать."}]),l=[$({id:"ny_snow",on:!0,name:"Новый год — снег",goal:"Праздничное настроение с первого экрана, без помех работе.",prompt:"В новогодние дни на главной, в выдаче и на странице объявления 30 секунд идёт лёгкий снег и тает. У посетителя есть кнопка «снег вкл/выкл». Раз за визит.",kind:"snow",event:"ny",from:"2026-12-20",to:"2027-01-08",pages:["home","search","ad"],freq:"visit",dur_s:30,prio:10,close:"event"}),$({id:"ny_garland",on:!0,name:"Новый год — гирлянда в шапке",goal:"Тихий декор на весь период.",prompt:"Гирлянда по нижнему краю шапки на всех страницах, огоньки мягко мерцают.",kind:"garland",event:"ny",from:"2026-12-20",to:"2027-01-08",pages:["home","search","ad","lk","chat","shop"],freq:"always",prio:5}),$({id:"ny_logo",on:!0,name:"Новый год — колпачок с огоньками на логотипе",goal:"Новогодний логотип без замены фирменного знака.",prompt:"На кубик логотипа надет крупный колпачок набекрень, по нему бегут маленькие разноцветные огоньки. На всех страницах.",kind:"logo",event:"ny",from:"2026-12-20",to:"2027-01-08",pages:["home","search","ad","lk","chat","shop"],mail:!0,freq:"always",prio:5}),$({id:"ny_scene_pre",on:!0,name:"Новый год — Дед Мороз-Гарик и Снегурочка-Ника (до 31.12)",goal:"Удивить и порадовать, иногда — не каждый визит.",prompt:"Иногда, хаотично из разных углов, выходит Гарик в костюме Деда Мороза с посохом в огоньках, держит снежок «Поздравляем с наступающим Новым годом!», к нему подходит Ника-Снегурочка, сверху облачко с надписью. 9 секунд.",kind:"scene",char1:"c1",char2:"c2",shape:"snow",sparkle:!0,cloud:"С наступающим Новым годом!",side:"rand",chance:30,event:"ny",from:"2026-12-20",to:"2026-12-30",title:"Поздравляем",text:"с наступающим Новым годом!",pages:["home","search","lk"],freq:"day",dur_s:9,prio:70,close:"event"}),$({id:"ny_scene",on:!0,name:"Новый год — Дед Мороз-Гарик и Снегурочка-Ника (31.12–05.01)",goal:"Поздравить с наступившим годом.",prompt:"С 31 декабря по 5 января то же, но «С Новым 2027 годом!».",kind:"scene",char1:"c1",char2:"c2",shape:"snow",sparkle:!0,cloud:"С Новым 2027 годом!",side:"rand",chance:30,event:"ny",from:"2026-12-31",to:"2027-01-05",title:"С Новым 2027 годом!",text:"Счастья и удачных находок!",pages:["home","search","lk"],freq:"day",dur_s:9,prio:70,close:"event"}),$({id:"ny_card",on:!0,name:"Новый год — открытка в гирлянде",goal:"Поздравить и мягко рассказать про «Новогодний календарь».",prompt:"С 31 декабря по 2 января на главной и в кабинете из правого угла выезжает открытка, оплетённая гирляндой с бегущими огоньками: «С Новым 2027 годом!», кнопка «Новогодний календарь». 12 секунд. Один раз.",kind:"card",art:"gift",garland:!0,event:"ny",from:"2026-12-31",to:"2027-01-02",title:"С Новым 2027 годом!",text:"Пусть всё нужное находится быстро, а ненужное — продаётся легко.",btn:{t:"Новогодний календарь",href:"/ny/calendar"},pages:["home","lk"],freq:"once",dur_s:12,prio:80,close:"never"}),$({id:"xmas_scene",on:!0,name:"Рождество — Гарик и Ника с открыткой-звездой",goal:"Тепло и уважительно поздравить. Без призывов.",prompt:"С 6 по 8 января Гарик и Ника спокойно появляются (без ходьбы) с открыткой-звездой «С Рождеством Христовым! Мира, тепла и света вашему дому». Снег остаётся. Один раз.",kind:"scene",tone:"calm",char1:"c5",char2:"c6",shape:"star",event:"xmas",from:"2027-01-06",to:"2027-01-08",title:"С Рождеством Христовым!",text:"Мира, тепла и света вашему дому.",pages:["home","lk"],freq:"once",dur_s:9,prio:90,close:"never"}),$({id:"m8_scene",on:!0,name:"8 Марта — Гарик с букетом (женщинам)",goal:"Тёплое личное поздравление; ничего не продаём.",prompt:"7 и 8 марта Гарик выходит с букетом и открыткой «С 8 Марта!». Только зарегистрированным женщинам (пол указан). Гостям — нейтральная открытка с букетом. Один раз.",kind:"scene",char1:"c3",shape:"card",art:"bouquet",gender:"f",neutral:!0,event:"m8",from:"2027-03-07",to:"2027-03-08",title:"С 8 Марта!",text:"Весеннего настроения, тепла и удачных находок.",pages:["home","lk"],freq:"once",dur_s:9,prio:80,close:"never"}),$({id:"f23_scene",on:!0,name:"23 Февраля — Ника в пилотке (мужчинам)",goal:"Поздравить уважительно, без стереотипов.",prompt:"23 февраля Ника в пилотке поздравляет открыткой «С Днём защитника Отечества!». Только зарегистрированным мужчинам (пол указан). Гостям — сдержанная открытка со звездой. Один раз.",kind:"scene",char1:"c4",shape:"card",art:"star",gender:"m",neutral:!0,event:"f23",from:"2027-02-23",to:"2027-02-23",title:"С Днём защитника Отечества!",text:"Спасибо, что защищаете и бережёте.",pages:["home","lk"],freq:"once",dur_s:9,prio:80,close:"never"}),$({id:"may9_bar",on:!1,name:"9 Мая — тонкая полоса «С Днём Победы» (включает Владелец)",goal:"Память и уважение. Без персонажей, движения и коммерции.",prompt:"9 мая под шапкой спокойная тонкая полоса «С Днём Победы. Помним. Благодарим.», без кнопок и анимации.",kind:"topbar",tone:"calm",event:"may9",from:"2027-05-09",to:"2027-05-09",text:"С Днём Победы. Помним. Благодарим.",pages:["home","search","ad","lk"],freq:"always",prio:90,close:"today"}),$({id:"first_ad",on:!1,name:"Поздравление с первым объявлением",goal:"Порадовать новичка и подсказать продвижение.",prompt:"После публикации первого объявления из угла выезжает открытка «Ваше первое объявление опубликовано!», кнопка «Как продать быстрее». Только новые. Один раз.",kind:"card",art:"gift",event:"",from:"",to:"",trigger:"ad_published",aud:"new",title:"Первое объявление опубликовано!",text:"Поздравляем! Хорошие фото и честная цена — половина успеха.",btn:{t:"Как продать быстрее",href:"/help/sell-faster"},pages:["lk"],freq:"once",dur_s:12,prio:60,close:"never"}),$({id:"jun12_bar",on:!1,name:"День России — полоска под шапкой",goal:"Короткое поздравление без всплываний.",prompt:"12 июня под шапкой главной узкая строка «С Днём России!» с крестиком.",kind:"topbar",tone:"calm",event:"jun12",from:"2027-06-12",to:"2027-06-12",text:"С Днём России!",pages:["home"],freq:"day",prio:20,close:"event"})];l.forEach((function(e){e.reason=e.event?"holiday":"site"})),l.forEach((function(e){e.st="first_ad"===e.id?{shows:1840,closes:260,clicks:410}:{shows:0,closes:0,clicks:0}}));var d={by:"пакет 67 (встроенный)",at:"17.10.2026",example:!0},s=[Y("m1","Букет тюльпанов","svg","m8",["букет","весна"],d,"bouquet",2.1),Y("m2","Подарок","svg","ny",["подарок","открытка"],d,"gift",1.2),Y("m3","Звезда, сдержанно","svg","f23",["звезда"],d,"star",.6),Y("m4","Свеча памяти","svg","may9",["память"],d,"candle",.6),Y("m5","Колпачок с огоньками на логотип","svg","ny",["логотип"],d,"hat",.9),Y("m6","Снег (CSS)","css","ny",["снег","фон"],d,"snow",0),Y("m7","Гирлянда (SVG)","svg","ny",["гирлянда","шапка"],d,"garland",.7),c("c1","Гарик — Дед Мороз (временный)","mascot",["персонаж","новый год"],"holiday/garik_dm.webp",24.2),c("c2","Ника — Снегурочка (временная)","mascot",["персонаж","новый год"],"holiday/nika_sn.webp",21.1),c("c3","Гарик с букетом (временный)","mascot",["персонаж","8 марта"],"holiday/garik_m8.webp",20.7),c("c4","Ника в пилотке (временная)","mascot",["персонаж","23 февраля"],"holiday/nika_f23.webp",20.9),c("c5","Гарик (утверждён, пакет 54)","mascot",["персонаж"],"holiday/garik_wave-pc.webp",11.5,!0),c("c6","Ника (утверждена, пакет 54)","mascot",["персонаж"],"holiday/nika_base-pc.webp",10.9,!0)];function c(n,t,a,i,r,o,l){return{id:n,name:t,type:"webp",folder:a,tags:i,by:l?"пакет 54 (утверждено 16.10)":"дизайн 17.10 (пример)",at:"18.10.2026",example:!l,art:"",kb:o,url:e.demo?z+r:""}}[["ny","Новый год","ny_card",6,"открытка"],["ny","Новый год","ny_st",8,"стикер"],["xmas","Рождество","xmas_card",2,"открытка"],["m8","8 Марта","m8_card",3,"открытка"],["f23","23 Февраля","f23_card",3,"открытка"],["may9","9 Мая","may9_card",2,"открытка"]].forEach((function(e){for(var n=1;n<=e[3];n++)s.push(c(e[2]+n,("стикер"===e[4]?"Стикер ":"Открытка ")+e[1]+" № "+n,e[0],[e[4],e[1].toLowerCase()],"../../Медиатека — открытки и стикеры (примеры)/"+e[1]+"/"+e[2]+n+".webp","стикер"===e[4]?6:12))}));var u=[Z("ny_cal","Новогодний календарь","Заходи каждый день с 25 декабря по 8 января — открывай окошко и получай немного ВикКойнов.",!0,5,50,3e5),Z("ny_lift","Новогодняя витрина","Одно бесплатное поднятие объявления в праздники (с 28 декабря по 8 января) для каждого, кто подал объявление.",!1,0,0,0),Z("ny_contest","Конкурс «Лучшее объявление-подарок»","Публичный конкурс: подайте объявление в рубрике «Подарки», жюри ВикСейл выберет 10 лучших — призы ВикКойнами и VIP на месяц.",!0,0,1e3,1e4),Z("ny_stickers","Новогодние стикеры в сообщениях","Набор праздничных стикеров в окне сообщений с 20 декабря по 14 января. Бесплатно, без ВикКойнов.",!1,0,0,0),Z("ny_friend","Новогодняя открытка другу (ВикДруг)","Отправь другу открытку со своей ссылкой ВикДруга: друг регистрируется — оба получают ВикКойны по правилам ВикДруга.",!0,0,0,0)];return u[0].from="2026-12-25",u[0].to="2027-01-08",u[1].from="2026-12-28",u[1].to="2027-01-08",u[2].from="2026-12-15",u[2].to="2027-01-10",u[3].from="2026-12-20",u[3].to="2027-01-14",u[4].from="2026-12-20",u[4].to="2027-01-14",{master:!0,cap:{visit:1,day:2,gap_min:30,delay_s:3},ai:!0,boxes:l,events:o,media:s,promos:u,mascot_slots:{},log:[]}}(),W}function K(e,n,t,a,i,r){e.log.unshift({at:U(),who:H(),role:v,what:n,box:t||"",before:null==a?"":a,after:null==i?"":i,reason:r?R(I,r.reason||""):"",goal:r?String(r.goal||"").slice(0,160):"",prompt:r?String(r.prompt||"").slice(0,300):""}),e.log=e.log.slice(0,300)}function Q(e,n){var t=new Error(e);return t.code=n||403,t}function ee(t,a){return e.demo?new Promise((function(e,n){setTimeout((function(){try{e(function(e,n){var t=X();if("state"===e)return t;if(["box_save","box_toggle","box_delete","master","cap_save","event_save","media_upload","media_delete","slot_save"].indexOf(e)>-1&&!h)throw Q("Менять могут Владелец, Редактор или Администратор в режиме наладки");if("master"===e)K(t,"Праздничный слой на сайте","",t.master?"включён":"выключен",n.on?"включён":"выключен"),t.master=!!n.on;else if("cap_save"===e)K(t,"Общие правила показа","",JSON.stringify(t.cap),JSON.stringify(n.cap)),t.cap=n.cap;else if("box_save"===e){var a=$(n.box),i=te(t.boxes,a.id);a.id?(a.st=t.boxes[i].st,K(t,"Бокс изменён",a.name,JSON.stringify(ne(t.boxes[i])),JSON.stringify(ne(a)),a),t.boxes[i]=a):(a.id="b"+Date.now().toString(36),a.st={shows:0,closes:0,clicks:0},t.boxes.unshift(a),K(t,"Новый бокс",a.name,"",JSON.stringify(ne(a)),a))}else if("box_toggle"===e){var r=te(t.boxes,n.id);if(r<0)throw Q("Бокс не найден",404);if(n.on&&"may9"===t.boxes[r].event&&"owner"!==v)throw Q("9 Мая включает только Владелец");K(t,n.on?"Бокс включён":"Бокс выключен",t.boxes[r].name,t.boxes[r].on?"вкл":"выкл",n.on?"вкл":"выкл",t.boxes[r]),t.boxes[r].on=!!n.on}else if("box_delete"===e){var o=te(t.boxes,n.id);o>-1&&(K(t,"Бокс удалён в архив",t.boxes[o].name,"есть","архив",t.boxes[o]),t.boxes.splice(o,1))}else if("event_save"===e){var l=t.events.filter((function(e){return e.key===n.ev.key}))[0];if(!l)throw Q("Праздник не найден",404);K(t,"Праздник «"+l.t+"»","",l.on+" "+l.from+"…"+l.to,n.ev.on+" "+n.ev.from+"…"+n.ev.to),Object.keys(n.ev).forEach((function(e){l[e]=n.ev[e]}))}else if("media_upload"===e){var d=n.item;d.id="u"+Date.now().toString(36),d.by=H(),d.at=U().slice(0,10),d.example=!0,t.media.unshift(d),K(t,"Загружено в Медиатеку",d.name,"",d.type+", "+d.kb+" КБ")}else if("media_approve"===e){if(!b)throw Q("Утверждает только Владелец");var s=t.media.filter((function(e){return e.id===n.id}))[0];s&&(s.example=!1,K(t,"Картинка утверждена",s.name,"пример","утверждено"))}else if("media_delete"===e){var c=te(t.media,n.id);c>-1&&(K(t,"Удалено из Медиатеки (в корзину на 30 дней)",t.media[c].name,"есть","корзина"),t.media.splice(c,1))}else if("slot_save"===e)t.mascot_slots[n.ev]=n.media||"",K(t,"Праздничный образ помощника",n.ev,"",n.media||"пусто");else if("promo_save"===e){var u=t.promos.filter((function(e){return e.key===n.promo.key}))[0];if(!u)throw Q("Акция не найдена",404);if(u.coins&&!g)throw Q("Акции с ВикКойнами меняют Владелец и Бухгалтер");if(!u.coins&&!h&&!g)throw Q("Недостаточно прав");if(n.promo.on&&String(n.promo.rules||"").trim().length<200)throw Q("Сначала опишите правила акции (не меньше 200 знаков) — без опубликованных правил включать нельзя (38-ФЗ)",422);K(t,"Акция «"+u.t+"»","",(u.on?"вкл":"выкл")+", "+u.coins_day+"/"+u.coins_max+"/"+u.budget,(n.promo.on?"вкл":"выкл")+", "+n.promo.coins_day+"/"+n.promo.coins_max+"/"+n.promo.budget),Object.keys(n.promo).forEach((function(e){u[e]=n.promo[e]})),u.status=u.on?"on":"draft"}else{if("compose"===e)return{fields:ae(n.text||""),note:"Демо: поля собраны разбором по словам. На сайте — нейросеть из раздела «Боты и нейросети»."};if("test_link"===e)return{url:""}}return function(){try{localStorage.setItem(J,JSON.stringify(W,(function(e,n){return"url"===e&&/^blob:/.test(n)?"":n})))}catch(e){}}(),t}(t,a||{}))}catch(e){n(e)}}),120)})):"state"===t?n.req(p+"?action=state"):"media_upload"===t?n.req(p+"?action=media_upload",{method:"POST",body:a}):n.req(p+"?action="+encodeURIComponent(t),{method:"POST",body:a||{}})}function ne(e){return{on:e.on,reason:e.reason||"",goal:e.goal||"",kind:e.kind,title:e.title,from:e.from,to:e.to,pages:(e.pages||[]).join(","),freq:e.freq,prio:e.prio}}function te(e,n){for(var t=0;t<e.length;t++)if(e[t].id===n)return t;return-1}function ae(e){var n,t=String(e).toLowerCase(),a={};/букет|цвет|тюльпан/.test(t)?(a.kind="bouquet",a.art="bouquet"):/снег|снежин/.test(t)?a.kind="snow":/гирлянд/.test(t)?a.kind="garland":/логотип/.test(t)?a.kind="logo":/полоск|строк/.test(t)?a.kind="topbar":/гарик|ника/.test(t)?a.kind="mascot":/открытк|подар|карточк/.test(t)&&(a.kind="card",a.art=/подар/.test(t)?"gift":"");var i=[];[["главн","home"],["выдач|поиск","search"],["объявлени","ad"],["кабинет","lk"],["сообщени","chat"],["магазин","shop"]].forEach((function(e){new RegExp(e[0]).test(t)&&i.push(e[1])})),/после публикац/.test(t)?(a.trigger="ad_published",i=i.filter((function(e){return"ad"!==e}))):/первый вход|впервые/.test(t)?a.trigger="first":/сделк/.test(t)?a.trigger="deal_done":/корзин/.test(t)?a.trigger="cart":/вернул/.test(t)&&(a.trigger="return30"),i.length&&(a.pages=i),/письм/.test(t)&&(a.mail=!0),/только телефон|на телефоне/.test(t)&&!/компьютер/.test(t)?a.device="phone":/только компьютер/.test(t)?a.device="pc":/телефон и компьютер|везде/.test(t)&&(a.device="all"),/vip/.test(t)?a.aud="vip":/бизнес/.test(t)?a.aud="business":/новы[мх]|новичк|только новые/.test(t)?a.aud="new":/гост/.test(t)&&(a.aud="guests"),/один раз|однажды|раз за всё время/.test(t)?a.freq="once":/раз в день|ежедневно/.test(t)?a.freq="day":/раз за визит|каждый визит/.test(t)&&(a.freq="visit"),(n=/(\d{1,3})\s*сек/.exec(t))&&(a.dur_s=Math.min(120,+n[1])),/сдержанн|тих|памят/.test(t)&&(a.tone="calm");var r=2026;if(/8 марта/.test(t)?a.event="m8":/нов(ый|ым|ого) год|новогод/.test(t)?a.event="ny":/23 феврал/.test(t)?(a.event="f23",a.tone="calm"):/9 мая|побед/.test(t)?(a.event="may9",a.tone="calm"):/14 феврал|влюбл/.test(t)&&(a.event="val"),n=/с (\d{1,2}) ?([а-я]+)? по (\d{1,2}) ([а-я]+)/.exec(t)){var o=ie(n[4]),l=n[2]?ie(n[2]):o;if(l&&o){var d=l>=10?r:r+1,s=o>=10?r:r+1;a.from=d+"-"+re(l)+"-"+re(+n[1]),a.to=s+"-"+re(o)+"-"+re(+n[3])}}else if((n=/(\d{1,2}) и (\d{1,2}) ([а-я]+)/.exec(t))&&ie(n[3])){var c=ie(n[3]),u=c>=10?r:r+1;a.from=u+"-"+re(c)+"-"+re(+n[1]),a.to=u+"-"+re(c)+"-"+re(+n[2])}var m=String(e).match(/[«"]([^»"]{2,60})[»"]/g);return m&&m[0]&&(a.title=m[0].replace(/[«»"]/g,"")),m&&m[1]&&(/кнопк/.test(t)?a.btn_t=m[1].replace(/[«»"]/g,""):a.text=m[1].replace(/[«»"]/g,"")),m&&m[2]&&/кнопк/.test(t)&&(a.btn_t=m[2].replace(/[«»"]/g,"")),a}function ie(e){for(var n in F)if(0===e.indexOf(n))return F[n];return 0}function re(e){return(e<10?"0":"")+e}function oe(){return T(new Date)}function le(e){if(!e)return"";var n=e.split("-");return n[2]+"."+n[1]+"."+n[0]}function de(e,n){return(e.media||[]).filter((function(e){return e.id===n}))[0]||null}function se(e,n){return(e.events||[]).filter((function(e){return e.key===n}))[0]||null}function ce(e,n){var t=oe(),a=n.event?se(e,n.event):null,i=n.img?de(e,n.img):null;return e.master?n.on?a&&!a.on?["off","праздник выключен"]:"mascot"!==n.kind||i?i&&i.example?["wait","картинка не утверждена"]:n.to&&t>n.to?["off","даты прошли"]:n.from&&t<n.from?["wait","ждёт: с "+le(n.from)]:["on","показывается сейчас"]:["wait","нет картинки"]:["off","выключено"]:["off","слой выключен"]}function ue(e,n){var t=_[n.kind]?_[n.kind][1]:"moment";return(e.boxes||[]).filter((function(e){return!(e.id===n.id||!e.on||!_[e.kind])&&_[e.kind][1]===t&&("decor"!==t||e.kind===n.kind)&&(e.trigger||"visit")===(n.trigger||"visit")&&!!function(e,n){return(!e.to||!n.from||e.to>=n.from)&&(!n.to||!e.from||n.to>=e.from)}(e,n)&&(e.pages||[]).some((function(e){return(n.pages||[]).indexOf(e)>-1}))}))}function me(n,t){var a=t.img?de(n,t.img):null;return{id:t.id,kind:t.kind,layer:_[t.kind]?_[t.kind][1]:"moment",art:t.art,img:a&&!a.example||a&&a.url&&e.demo?a.url:"",title:t.title,text:t.text,btn:t.btn&&t.btn.t&&t.btn.href?{t:t.btn.t,href:t.btn.href}:null,tone:t.tone,freq:t.freq,pause_h:+t.pause_h||0,max:+t.max||0,dur_s:+t.dur_s||10,close:t.close,prio:+t.prio||50,device:t.device,trigger:t.trigger,density:t.density,until:t.to?t.to+"T23:59:59":"",chars:[t.char1,t.char2].map((function(t){var a=t?de(n,t):null;return a&&a.url&&(e.demo||!a.example)?a.url:""})).filter(Boolean),shape:t.shape,cloud:t.cloud,side:"rand"===t.side?"":t.side,sparkle:!!t.sparkle,garland:!!t.garland,chance:+t.chance||100}}function pe(){return window.VSAnim?Promise.resolve(window.VSAnim):new Promise((function(e,n){var t=u.createElement("script"),a=u.querySelector("script[nonce]");a&&(t.nonce=a.nonce||a.getAttribute("nonce")),t.src=f,t.onload=function(){e(window.VSAnim)},t.onerror=function(){n(new Error("Не загрузился механизм анимации (vs-anim.min.js)"))},u.head.appendChild(t)}))}function fe(e,a){var i=e.img?de(a,e.img):null;if(i&&i.url)return t("img",{src:i.url,alt:""});var r=window.VSAnim&&window.VSAnim.art,o=e.art||("bouquet"===e.kind?"bouquet":"card"===e.kind?"gift":"");return r&&r[o]?r[o]("calm"===e.tone?"#8a96a8":null):n.svg?n.svg("snow"===e.kind?"star":"sparkle"):null}}))}();
