# Состав исходных папок и прежние отсутствующие цели ссылок

Дата обновления: **23 ноября 2026 года (МСК)**. Согласованная инвентаризация полностью перенесена в `Garik1974/ONLINE-STORE`, ветка `main`.
Состояние исходных файлов подтверждено по коммиту `99a54e1d95d9b74c6d1a5af6e1edda87ac9adb45`; обновление этого отчёта не изменяет файлы проекта.

## 1. Подтверждённые исходные корни и завершённый перенос

Точные исходные корни:

```text
C:\Users\igor_\Desktop\КОД ВС интернет магазин
C:\Users\igor_\Desktop\интернет-магазин
C:\Users\igor_\Desktop\АДМИНКА интернет магазина
```

Перенесены **20 687 из 20 687 исходных путей** в согласованной инвентаризированной области. Ожидающих переноса путей в этом перечне нет.

| Источник | Файлов в инвентаризации | Опубликовано | Ожидают переноса |
| --- | ---: | ---: | ---: |
| `КОД ВС интернет магазин` | 7601 | 7601 | 0 |
| `интернет-магазин` | 11730 | 11730 | 0 |
| `АДМИНКА интернет магазина` | 974 | 974 | 0 |
| `external_assets` | 382 | 382 | 0 |
| **Всего** | **20 687** | **20 687** | **0** |

Счёт ведётся по отдельным исходным путям, включая одинаковое содержимое и 21 исходный путь Git LFS. Четыре служебных файла репозитория учитываются отдельно. Для внешних ресурсов использован только ранее согласованный перечень из 382 файлов под `external_assets/ЛК ВикСейл — для Виктора (GPT)/`.

Исходные файлы на Windows не изменялись. Там, где в экспортной копии требовалась очистка потенциальных значений ключей, cookies или иных проверяемых данных, изменения и контрольные суммы зафиксированы в отчётах соответствующей партии. В остальных проверенных партиях сохранены исходные байты.

[Итоговая сверка полного дерева и исходных путей](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/35af9964fd144597b6b5dfb4b654bde0.json). [Сводный отчёт о переносе](IMPORT_STATUS.md).

**Завершение переноса не меняет исторические результаты анализа ссылок ниже.** Прежние 2133 вычисленные цели первого корня и 27 внешних целей заново не проверялись. Эти ссылки не прибавляются к числу неперенесённых файлов согласованной инвентаризации. Запуск и функциональная проверка магазина в эту работу не входили.
Ранее проверенные пути `C:\Users\igor_\Desktop\internet-store` и `C:\Users\igor_\Desktop\АДМИНКА интернет-магазин` действительно отсутствовали по указанному написанию. Это исторический результат [задания 056bee8f35ffbeb473a1e7a93c5bac54](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/056bee8f35ffbeb473a1e7a93c5bac54.json), повторённый проверкой точных имён. Эти написания не совпадают с подтверждёнными вторым и третьим исходными корнями; вывод об отсутствии самих корней был неверным.

Полнота инвентаризации подтверждена отдельно: [7601 файл первого корня](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/e1ce2cb1d46c4f3fb8b52e71f71c6c96/scoped_scan_summary.json), [11730 файлов второго корня и 974 файла административной части](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/20692d6f26ee4c9f8dcabace0015443e/two_root_inventory/two_roots_scan_summary.json).

## 2. Как читать прежние результаты анализа ссылок

Из [анализа 2085164ed68a420f92dc6d1cff711bd2](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/scan_summary.json), завершённого **22.11.2026 в 11:54:44 МСК**, взяты только записи, чей файл-источник находится в `КОД ВС интернет магазин/`. Получено **2804 записи и 2133 уникальные вычисленные цели** со старым статусом `missing_on_source`. Все **43 файла-источника** этих записей были найдены в инвентаризации первого корня `e1ce2cb1d46c4f3fb8b52e71f71c6c96`, завершённой **22.11.2026 в 13:41:28 МСК**; их четыре контрольных поля (размер, SHA-256, Git blob SHA-1, mtime) совпали с прежними.

Такой статус описывает результат прямой проверки вычисленного пути в прежнем анализе. Он сам по себе не делает строку потерянным исходным файлом: среди целей есть снимки экрана, маршруты, импорты без расширения и префиксы каталогов. Та сверка подтвердила неизменность файлов, содержащих ссылки. После последующих партий переноса **2133 цели заново не проверялись**; их поиск по диску не выполнялся. Эти исторические результаты не являются повторной проверкой всех зависимостей текущего репозитория.

| Категория | Записей ссылок | Уникальных целей |
| --- | ---: | ---: |
| Явная файловая ссылка в прежней проверке | 1 | 1 |
| Ресурсы старых визуальных отчётов | 2673 | 2078 |
| Ссылки снимков и резервных копий | 101 | 44 |
| Модули без расширения; кандидаты .js найдены при прежней сверке | 20 | 5 |
| Веб-маршруты или ресурсы; физический файл не доказан | 4 | 3 |
| Каталоги или префиксы выражений | 5 | 2 |
| **Всего** | **2804** | **2133** |

В разделах 3–6 и приложениях А–Б приведены все 2133 уникальные цели без сокращения имён. Пути внутри первого корня записаны относительно следующей базы:

```text
C:\Users\igor_\Desktop\КОД ВС интернет магазин
```

Для восстановления полного Windows-пути добавьте относительный каталог и имя файла к этой базе; `/` в относительной записи соответствует `\` в исходном пути. В приложениях заголовок задаёт родительский каталог, а каждая строка блока — одно полное имя файла. Повторные ссылки на одну цель учитываются в колонке «Записей ссылок», но имя цели перечислено один раз.

## 3. Явная файловая ссылка в прежней проверке

Единственная цель категории `current_file_literal_absent`:

| Цель относительно первого корня | Ссылающийся файл |
| --- | --- |
| `install/shop_catalog_data.sql` | `install/build_install.php` (строка 118) |

Это ссылка установочного сценария на SQL-файл. Цель отсутствовала при прежней адресной проверке. Сценарий сборки не запускался, SQL-файл не создавался и по другим каталогам не искался.

## 4. Импорты модулей без расширения

Пять вычисленных путей не имеют расширения, но соответствующие `.js` присутствовали в прежней инвентаризации и в перечне первого корня `e1ce2cb1d46c4f3fb8b52e71f71c6c96` от 22.11.2026. Эти записи не включаются в перечень доказанно утраченных модулей; поддержка разрешения расширений зависит от используемого механизма запуска или сборки, который здесь не исполнялся.

| Вычисленная цель относительно первого корня | Найденный файл относительно первого корня |
| --- | --- |
| `tmp/css_work/classify` | `tmp/css_work/classify.js` |
| `tmp/css_work/cssparse` | `tmp/css_work/cssparse.js` |
| `tmp/css_work/layerize` | `tmp/css_work/layerize.js` |
| `tmp/css_work/mclass` | `tmp/css_work/mclass.js` |
| `tmp/css_work/usage` | `tmp/css_work/usage.js` |

## 5. Веб-маршруты и ресурсы

Эти три цели вычислены из веб-ссылок. Наличие отдельного физического файла рядом со страницей не установлено как обязательное условие работы:

| Вычисленная цель относительно первого корня | Ссылающиеся файлы |
| --- | --- |
| `www/admin/menu59.js` | `www/admin/index.php` (строка 123) |
| `www/shop/robots.txt` | `www/shop/templates/admin_seo_robots.php` (строка 11) |
| `www/shop/sitemap.xml` | `www/shop/templates/admin_seo_main.php` (строка 15); `www/shop/templates/admin_seo_sitemap.php` (строка 17) |

`robots.txt` и `sitemap.xml` оставлены как веб-цели, для которых физическая зависимость не доказана. Для `menu59.js` прежний анализ учитывал маршрутизацию через административную страницу и внешний каталог демонстрации; вычисленный соседний файл не признан отдельной недостающей зависимостью. HTTP-проверка работоспособности маршрутов в рамках этой записи не выполнялась.

## 6. Каталоги и части динамических выражений

Две цели являются каталогами или префиксами выражений; их нельзя подсчитывать как два отсутствующих файла:

| Вычисленная цель относительно первого корня | Ссылающиеся файлы |
| --- | --- |
| `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/lib/shopmoney/banks` | `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/lib/shopmoney/ShopBankAdapter.php` (строка 58) |
| `tmp/css_steps/assets` | `tmp/css_steps/final/layout.php` (строка 40); `tmp/css_steps/3/layout.php` (строка 40); `tmp/css_steps/2/layout.php` (строка 34); `tmp/css_steps/1/layout.php` (строка 34) |

Отдельно прежний анализ содержит четыре маски со статусом `dynamic_reference_not_resolved`. Они не входят в 2133 цели со статусом `missing_on_source` и не являются названиями отсутствующих файлов:

| Маска относительно первого корня | Ссылающийся файл |
| --- | --- |
| `www/shop/lib/bots/*.php` | `www/shop/lib/Bots.php` (строка 59) |
| `www/shop/lib/connections/*.php` | `www/shop/lib/Connections.php` (строка 560) |
| `www/shop/lib/flags/*.php` | `www/shop/lib/Flags.php` (строка 49) |
| `www/shop/sql/*.sql` | `www/shop/sql/migrate.php` (строка 19) |

## 7. Прежние отсутствующие внешние цели

Основание внешней связи первого корня — литералы в `КОД ВС интернет магазин/www/admin/index.php`, строки 29–30: каталог `ЛК ВикСейл — для Виктора (GPT)` и его `59_Новый дашборд ВикСейл Admin/2_Демо`. SHA-256 этого файла (`191c0e7b71eb49b1db7b5b6bc13e63ba069c7d01dd76ee1349ab2bed36fe1ac6`) был подтверждён инвентаризацией первого корня `e1ce2cb1d46c4f3fb8b52e71f71c6c96` от 22.11.2026. [Прежняя проверка связанных ресурсов 6f36eae8537d4319bda0a2cadb6a00f3](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/6f36eae8537d4319bda0a2cadb6a00f3/external_scan_summary.json) завершена **22.11.2026 в 12:30:15 МСК**.

В [полном прежнем перечне внешних отсутствующих целей](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/6f36eae8537d4319bda0a2cadb6a00f3/external_missing_001.json) — **104 ссылки на 27 уникальных путей**. Ниже перечислены все 27. Это результат прежней проверки: после последующих партий переноса **27 внешних целей заново не проверялись**, их поиск по диску не выполнялся. Данные из других старых исходных корней сюда не добавлены.

База внешних путей:

```text
C:\Users\igor_\Desktop\ЛК ВикСейл — для Виктора (GPT)
```

Используемый префикс перенесённых внешних ресурсов в репозитории: `external_assets/ЛК ВикСейл — для Виктора (GPT)/`. Перечень ниже сам по себе не задаёт список уже перенесённых файлов.

```text
00_ВикДруг — плашка поддержки (общий компонент)/2_Демо/…/00_ВикДруг — плашка поддержки (общий компонент)/2_Демо/vikdrug-demo.js
00_Демо-маршрутизатор (НЕ ставить на сайт)/index.html
26_Касса ВикСейл (единая оплата)/img/brand/vs-bg-pattern.svg
31_Бухгалтер (деньги, ВикКойны, отчёты)/img/brand/vs-bg-pattern.svg
32_Автомодератор (отзывы, жалобы, чат)/img/brand/vs-bg-pattern.svg
37_Каталог авто и популярные запросы/img/brand/vs-bg-pattern.svg
38_О компании, помощь, приложение/00_ВикДруг — плашка поддержки (общий компонент)/2_Демо/vikdrug-demo.js
38_О компании, помощь, приложение/img/brand/vs-bg-pattern.svg
39_Блог для бизнеса и Журнал/img/brand/vs-bg-pattern.svg
40_Привязка ВКонтакте и Telegram/img/brand/vs-bg-pattern.svg
41_Рекламный менеджер и робот ОРД/img/brand/vs-bg-pattern.svg
43_Видео и доп. фото в объявлении/img/brand/vs-bg-pattern.svg
45_Игра ВикСейл — концепции на выбор/_common/img/brand/vs-bg-pattern.svg
45_Игра ВикСейл — концепции на выбор/admin/help/img/brand/vs-bg-pattern.svg
45_Игра ВикСейл — концепции на выбор/img/brand/vs-bg-pattern.svg
46_Цены и тарифы — редактор с историей/img/brand/vs-bg-pattern.svg
47_Регистрация — промокод друга и «Бизнес»/img/brand/vs-bg-pattern.svg
50_Срок действия ВикКойнов/img/brand/vs-bg-pattern.svg
53_Нативная реклама в лентах/img/brand/vs-bg-pattern.svg
54_Помощники Гарик и Ника/2_Демо/assets/img/brand/vs-bg-pattern.svg
54_Помощники Гарик и Ника/img/brand/vs-bg-pattern.svg
56_Управление ботами и нейросети/img/brand/vs-bg-pattern.svg
58_Телефония и SMS — Манго/img/brand/vs-bg-pattern.svg
59_Новый дашборд ВикСейл Admin/2_Демо/broken-file.webp
60_Платёжные системы и защита денег/img/brand/vs-bg-pattern.svg
61_Службы доставки — подключения и доход/img/brand/vs-bg-pattern.svg
img/brand/vs-bg-pattern.svg
```

Символ `…` в первой строке — буквальный символ из исходной ссылки, а не сокращение этого отчёта. Такие ошибочные или шаблонные строки сохранены как результат вычисления пути; их не исправляли догадкой.

## 8. Старые ссылки незапущенного сценария сборки

Следующие два пути ранее были отмечены как отсутствующие в контексте старого сценария сборки:

```text
C:\Users\igor_\shop-source
C:\Users\igor_\shop-content-manifest.json
```

Основание — [прежний аудит 708a63598bb44222a65c8147170b8409](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/708a63598bb44222a65c8147170b8409.json) и запись `previously_missing_not_rechecked_by_this_scan` в анализе зависимостей. Сценарий не запускался. Эти динамические выходные пути **сейчас не перепроверялись** и по диску не искались; они не включены в 20 687 принятых к переносу исходных путей, 2133 исторические цели первого корня или 27 исторических внешних целей.

## 9. Источники и границы проверки

- [Подтверждённые точные имена исходных каталогов](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/source-name-check-20261122-01/exact_source_names.json), 22.11.2026, 15:29:26 МСК.
- [Полная инвентаризация второго корня и административной части](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/20692d6f26ee4c9f8dcabace0015443e/two_root_inventory/two_roots_scan_summary.json).
- [Завершённая цепочка переноса обычных файлов](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/eb5c0852ade14914ace5e0533a86b8d4.json) и [завершённая партия четырёх MP4](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/55135395dc394b0786f3eb2217737aad.json).
- Последующие подтверждённые партии: [38 файлов](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/c2e2907c8434cdd33359bcc39b1d9da5.json), [18 Markdown](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/c086bb8764da277bee0398a59ed32b36.json), [18 внешних JavaScript](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/477804cfcf40b3fc74b8d9e878ddbf5a.json), [один внешний HTML](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/results/2454343d1974f0b7678c4b8b1f307e5b.json).
- [Историческое состояние переноса на коммите 1d3d210aae2a753bf5a938ac5cdb2a6554722a65](https://github.com/Garik1974/ONLINE-STORE/blob/1d3d210aae2a753bf5a938ac5cdb2a6554722a65/IMPORT_STATUS.md).
- [Инвентаризация первого корня: e1ce2cb1d46c4f3fb8b52e71f71c6c96](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/e1ce2cb1d46c4f3fb8b52e71f71c6c96/scoped_scan_summary.json); [финальный маркер](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/completed/e1ce2cb1d46c4f3fb8b52e71f71c6c96.json), 22.11.2026, 13:41:28 МСК.
- [Прежний анализ ссылок: 2085164ed68a420f92dc6d1cff711bd2](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/scan_summary.json); [финальный маркер](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/completed/2085164ed68a420f92dc6d1cff711bd2.json), 22.11.2026, 11:54:44 МСК.
- Исходные записи ссылок прежнего анализа: [часть 1](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/local_references_001.json), [часть 2](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/local_references_002.json), [часть 3](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/local_references_003.json), [часть 4](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/local_references_004.json), [часть 5](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/2085164ed68a420f92dc6d1cff711bd2/local_references_005.json). В этом документе использованы только записи с `source`, начинающимся с `КОД ВС интернет магазин/`.
- [Прежний внешний перечень](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/6f36eae8537d4319bda0a2cadb6a00f3/external_missing_001.json); [финальный маркер](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/completed/6f36eae8537d4319bda0a2cadb6a00f3.json), 22.11.2026, 12:30:15 МСК.

Системные каталоги Windows, установленная среда PHP, OpenServer/XAMPP, браузерные профили и кэши не использовались как источники недостающих файлов. PHP отражён отдельно в `ENV_REQUIREMENTS.md`. Обход диска ради отсутствующих целей и запуск старых сценариев не выполнялись.

## Приложение А. Ссылки исторических снимков и резервных копий

**101 запись, 44 уникальные цели.** Категория `historical_snapshot_or_backup_reference_absent`. Это ссылки из сохранённых копий или промежуточных снимков; они отделены от текущей явной файловой ссылки раздела 3. Все каталоги ниже заданы относительно первого корня.

**Каталог:** `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/admin/` — 2.

```text
messages.php
prices.php
```

**Каталог:** `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/admin2/help/` — 1.

```text
shop.html
```

**Каталог:** `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/api/lib/` — 1.

```text
VsHelp.php
```

**Каталог:** `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/assets/js/` — 1.

```text
vs-hints-ru.min.js
```

**Каталог:** `_АРХИВ — старый магазин пакета 55 (НЕ ИСПОЛЬЗУЕТСЯ, только для сверки)/www/templates/templates/` — 2.

```text
shop.php
shop_old.php
```

**Каталог:** `tmp/css_steps/0/assets/` — 11.

```text
ads-track.js
cookie.js
formerr.js
header.js
header_v1.js
help.js
help_assist.js
shop.js
stats-client.js
suggest.js
theme.js
```

**Каталог:** `tmp/css_steps/0/tools/` — 1.

```text
verify_assets.js
```

**Каталог:** `tmp/css_steps/1/` — 1.

```text
verify_assets.js
```

**Каталог:** `tmp/css_steps/2/` — 1.

```text
verify_assets.js
```

**Каталог:** `tmp/css_steps/3/` — 1.

```text
verify_assets.js
```

**Каталог:** `tmp/css_steps/assets/` — 19.

```text
ads-track.js
base.css
cookie.css
cookie.js
formerr.css
formerr.js
header.css
header.js
header_v1.css
header_v1.js
help.css
help.js
help_assist.css
help_assist.js
shop.js
stats-client.js
suggest.css
suggest.js
theme.js
```

**Каталог:** `tmp/install_bak_2610/` — 1.

```text
shop_catalog_data.sql
```

**Каталог:** `www/shop/_backup_admin_2026-10-31/shop/` — 1.

```text
index.php
```

**Каталог:** `www/shop/assets/` — 1.

```text
shop.css
```

## Приложение Б. Ресурсы старых визуальных отчётов

**2673 записи, 2078 уникальных целей.** Категория `historical_report_resource_absent`. Это отсутствовавшие ресурсы прежних визуальных отчётов — главным образом снимки экранов и изображения сравнения. Они не объявлены потерянными рабочими модулями магазина. Все каталоги ниже заданы относительно первого корня.

**Каталог:** `tmp/vc_ref_27/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/dark/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/dark/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/dark/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/light/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/light/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `tmp/vc_ref_27/light/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/dark/catalog/` — 6.

```text
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/dark/home/` — 9.

```text
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
laptop-1280.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/dark/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/light/catalog/` — 6.

```text
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/light/home/` — 9.

```text
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
laptop-1280.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/_разница/light/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/dark/catalog/` — 6.

```text
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/dark/home/` — 9.

```text
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
laptop-1280.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/dark/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/light/catalog/` — 6.

```text
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/light/home/` — 9.

```text
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129.png
laptop-1280.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_16-39/light/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/_разница/light/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/dark/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/dark/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/dark/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/light/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/light/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-26_17-21/light/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_00-17/_разница/dark/catalog/` — 1.

```text
laptop-1366.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_00-17/dark/catalog/` — 1.

```text
laptop-1366.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/dark/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/dark/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/light/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_02-46/light/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/dark/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/dark/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/dark/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/light/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/light/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/_разница/light/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/dark/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/dark/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/dark/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/light/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/light/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-12/light/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/dark/cart/` — 8.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/dark/catalog/` — 7.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/dark/checkout/` — 8.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/dark/home/` — 7.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/dark/product/` — 6.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/light/cart/` — 8.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/light/catalog/` — 7.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/light/checkout/` — 8.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/light/home/` — 7.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/_разница/light/product/` — 6.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
iphone-15.png
iphone-se.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/dark/cart/` — 24.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/dark/catalog/` — 23.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/dark/checkout/` — 24.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/dark/home/` — 23.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/dark/product/` — 22.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/light/cart/` — 24.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/light/catalog/` — 23.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/light/checkout/` — 24.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/light/home/` — 23.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/проверка_устройства/2026-10-27_03-27/light/product/` — 22.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/dark/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/dark/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/dark/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/dark/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/dark/product/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/light/cart/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/light/catalog/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/light/checkout/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/light/home/` — 25.

```text
fold-closed.png
fold-open.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-6.png
ipad-mini-land.png
ipad-mini.png
ipad-pro-129-land.png
ipad-pro-129.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
laptop-1366.png
laptop-1440.png
laptop-1536.png
pc-1920.png
pc-2560.png
redmi-note-13.png
```

**Каталог:** `ОТЧЁТЫ/эталон_устройства/light/product/` — 16.

```text
fold-closed.png
galaxy-a55.png
galaxy-s24.png
galaxy-tab-s9-land.png
galaxy-tab-s9.png
ipad-air-land.png
ipad-air.png
ipad-mini-6-land.png
ipad-mini-land.png
ipad-mini.png
iphone-15-pm.png
iphone-15.png
iphone-16-pm.png
iphone-se.png
laptop-1280.png
redmi-note-13.png
```
