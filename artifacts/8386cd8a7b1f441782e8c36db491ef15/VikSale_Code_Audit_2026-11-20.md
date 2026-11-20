# VikSale: список лишнего и незавершённого кода

Репозиторий: **Garik1974/COPY-VikSale**. Проверенная версия: [`56e0c579`](https://github.com/Garik1974/COPY-VikSale/commit/56e0c579c3a1e02cce457c858c52e6506500f59a).

## Объём и способ проверки

Проверены дерево и содержимое 2003 файлов (2 000 файлов сайта и 3 служебных документа копии); прочитаны 1596 текстовых файлов. Статический поиск выполнялся по 942 файлам кода и шаблонов. Байты скачанного снимка сверены с Git blob SHA и размерами. Основные кандидаты проверены вручную по маршрутам, include/require и содержимому файлов.
Технический результат: [repository_static_audit.json](https://github.com/Garik1974/chatgpt-cloud-agent/blob/main/artifacts/4ef904578f944ca78fe74011425cf7ac/repository_static_audit.json).

В COPY-VikSale и на хостинге ничего не удалялось и не изменялось. Код сайта не запускался. Список ниже содержит разные действия: удаление конкретного мёртвого фрагмента, рассмотрение целого файла как кандидата, перенос демо либо исправление действующей заглушки.

## Сводка

| Группа | Количество | Объём | Вывод |
|---|---:|---:|---|
| Точные API-копии в templates | 48 | 868 753 байта | Дубли подтверждены; удалить только лишние копии после разбора связей. |
| Старые неточные API-копии в templates | 5 | 174 110 байт | Сохранить актуальные api/v7; старую группу архивировать после проверки. |
| Демо-комплект | 22 | 374 271 байт | Вынести из рабочей поставки вместе с демо-исходниками сборки. |
| Корневые дубли библиотек | 3 | 69 480 байт | Канонические подключения идут в подпапки. |
| Учебный адаптер и пустой CSS | 2 | 3 392 байта | Пример вынести; CSS убрать вместе с link. |
| Дополнительные неправильно размещённые API | 4 | 42 896 байт | Решить судьбу функциональности; автоматически не удалять. |

Всего в файловой части списка — **84 пути, 1 532 902 байта**. Это объём рассматриваемых файлов, а не обещание безопасно удалить весь объём. Отдельно перечислены фрагменты и действующие заглушки.

## 1. Подтверждённые лишние фрагменты

| Файл и строки | Основание | Действие |
|---|---|---|
| [index.php:627–639](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L627) | Повтор маршрута /catalog/auto; тот же блок уже расположен в 134–146. | Удалить повторный нижний блок. |
| [index.php:640–664](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L640) | Второй /pages/ недостижим: обработчик 355–422 с тем же условием завершает запрос. | Удалить старый нижний обработчик. |
| [index.php:667–774](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L667) | Второй /category/ недостижим: первый обработчик 425–593 завершает все ветви через exit. | Удалить повторный нижний обработчик. |
| [index.php:777–814](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L777) | Старая форма /login недостижима: URL перехвачен в 37–40. | Удалить старый обработчик и его неисполняемый HTML. |
| [index.php:816–880](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L816) | Старая форма /register недостижима: URL перехвачен в 37–40. | Удалить старый обработчик и его неисполняемые запросы/HTML. |
| [index.php:190–197](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L190) | Восемь str_replace заменяют каждую строку на неё же. | Удалить эти восемь операций без эффекта. |
| [lib_layout.php:17–22](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib_layout.php#L17) | Пустой foreach по трём шаблонам; тело не выполняет преобразований. | Удалить пустой цикл и связанный unset. |
| [lib_layout.php:91–93](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib_layout.php#L91) | Часть CSS-свойств перекрыта более поздними правилами 118–126 и 135. | Убрать только перекрытые background/color; сохранить box-shadow и другие действующие свойства. |

Ранний вход/регистрация ссылается на auth-original-page.php, отсутствующий в этой копии. Это не делает нижние формы резервными: неуспешный require прервёт выполнение, до нижней ветки оно не дойдёт.

## 2. 53 старые и дублированные API-копии в templates

API-маршрутизатор использует [api/v7/lk-*.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L118), а страницы кабинета — [templates/account-*.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/index.php#L895). Прямая раздача templates запрещена правилом в [.htaccess](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/.htaccess#L23). У многих ошибочных копий require ищет templates/_lk_common.php, которого в репозитории нет.

**Связи, которые нельзя потерять:** templates/lk-contact.php вызывает lk-contact-lib.php; templates/lk-register.php вызывает lk-register-lib.php и lk-contact-lib.php. Эти вызывающие файлы сами относятся к старым API в неправильном каталоге. Поэтому группу нужно разобрать целиком, а не удалять по маске.

| Кандидат | Сохранить актуальную версию | Тип | Байты |
|---|---|---|---:|
| [templates/lk-addresses.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-addresses.php) | `api/v7/lk-addresses.php` | точный дубль | 11640 |
| [templates/lk-ads-native-shop.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-ads-native-shop.php) | `api/v7/lk-ads-native-shop.php` | точный дубль | 4672 |
| [templates/lk-ads-native.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-ads-native.php) | `api/v7/lk-ads-native.php` | точный дубль | 27634 |
| [templates/lk-app-notify.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-app-notify.php) | `api/v7/lk-app-notify.php` | точный дубль | 2280 |
| [templates/lk-avatar.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-avatar.php) | `api/v7/lk-avatar.php` | точный дубль | 3921 |
| [templates/lk-biz-growth.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-biz-growth.php) | `api/v7/lk-biz-growth.php` | точный дубль | 6709 |
| [templates/lk-biz-kyc.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-biz-kyc.php) | `api/v7/lk-biz-kyc.php` | точный дубль | 9784 |
| [templates/lk-biz.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-biz.php) | `api/v7/lk-biz.php` | точный дубль | 102551 |
| [templates/lk-consents.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-consents.php) | `api/v7/lk-consents.php` | точный дубль | 3739 |
| [templates/lk-contact-lib.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-contact-lib.php) | `api/v7/lk-contact-lib.php` | точный дубль | 11348 |
| [templates/lk-delivery.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-delivery.php) | `api/v7/lk-delivery.php` | точный дубль | 1421 |
| [templates/lk-favorites.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-favorites.php) | `api/v7/lk-favorites.php` | точный дубль | 28679 |
| [templates/lk-legal.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-legal.php) | `api/v7/lk-legal.php` | точный дубль | 1543 |
| [templates/lk-mailings.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-mailings.php) | `api/v7/lk-mailings.php` | точный дубль | 20358 |
| [templates/lk-messages-complaint.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-messages-complaint.php) | `api/v7/lk-messages-complaint.php` | точный дубль | 4120 |
| [templates/lk-messages.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-messages.php) | `api/v7/lk-messages.php` | точный дубль | 26748 |
| [templates/lk-notifications.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-notifications.php) | `api/v7/lk-notifications.php` | точный дубль | 12317 |
| [templates/lk-offers.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-offers.php) | `api/v7/lk-offers.php` | точный дубль | 10395 |
| [templates/lk-orders.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-orders.php) | `api/v7/lk-orders.php` | точный дубль | 19314 |
| [templates/lk-overview.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-overview.php) | `api/v7/lk-overview.php` | точный дубль | 10874 |
| [templates/lk-owner.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-owner.php) | `api/v7/lk-owner.php` | точный дубль | 20108 |
| [templates/lk-phone-adapter.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-phone-adapter.php) | `api/v7/lk-phone-adapter.php` | точный дубль | 6831 |
| [templates/lk-plates.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-plates.php) | `api/v7/lk-plates.php` | точный дубль | 4797 |
| [templates/lk-portfolio.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-portfolio.php) | `api/v7/lk-portfolio.php` | точный дубль | 19208 |
| [templates/lk-pro-go.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-pro-go.php) | `api/v7/lk-pro-go.php` | точный дубль | 5325 |
| [templates/lk-pro-sitelink.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-pro-sitelink.php) | `api/v7/lk-pro-sitelink.php` | точный дубль | 76148 |
| [templates/lk-pro.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-pro.php) | `api/v7/lk-pro.php` | точный дубль | 28573 |
| [templates/lk-profile-restore.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-profile-restore.php) | `api/v7/lk-profile-restore.php` | точный дубль | 13110 |
| [templates/lk-profile.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-profile.php) | `api/v7/lk-profile.php` | точный дубль | 33160 |
| [templates/lk-promotion.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-promotion.php) | `api/v7/lk-promotion.php` | точный дубль | 16017 |
| [templates/lk-realty.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-realty.php) | `api/v7/lk-realty.php` | точный дубль | 42530 |
| [templates/lk-receipts.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-receipts.php) | `api/v7/lk-receipts.php` | точный дубль | 12929 |
| [templates/lk-referral.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-referral.php) | `api/v7/lk-referral.php` | точный дубль | 4987 |
| [templates/lk-register-lib.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-register-lib.php) | `api/v7/lk-register-lib.php` | точный дубль | 49309 |
| [templates/lk-reviews.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-reviews.php) | `api/v7/lk-reviews.php` | точный дубль | 22651 |
| [templates/lk-security-hooks.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-security-hooks.php) | `api/v7/lk-security-hooks.php` | точный дубль | 9149 |
| [templates/lk-security.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-security.php) | `api/v7/lk-security.php` | точный дубль | 10234 |
| [templates/lk-settings-notify.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-settings-notify.php) | `api/v7/lk-settings-notify.php` | точный дубль | 3422 |
| [templates/lk-settings.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-settings.php) | `api/v7/lk-settings.php` | точный дубль | 25316 |
| [templates/lk-social.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-social.php) | `api/v7/lk-social.php` | точный дубль | 4016 |
| [templates/lk-stats.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-stats.php) | `api/v7/lk-stats.php` | точный дубль | 12509 |
| [templates/lk-travel.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-travel.php) | `api/v7/lk-travel.php` | точный дубль | 31183 |
| [templates/lk-verification.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-verification.php) | `api/v7/lk-verification.php` | точный дубль | 3138 |
| [templates/lk-video-lib.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-video-lib.php) | `api/v7/lk-video-lib.php` | точный дубль | 61131 |
| [templates/lk-video.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-video.php) | `api/v7/lk-video.php` | точный дубль | 4857 |
| [templates/lk-vikcoins.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-vikcoins.php) | `api/v7/lk-vikcoins.php` | точный дубль | 13569 |
| [templates/lk-viksale-id.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-viksale-id.php) | `api/v7/lk-viksale-id.php` | точный дубль | 5699 |
| [templates/lk-wallet.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-wallet.php) | `api/v7/lk-wallet.php` | точный дубль | 8800 |
| [templates/lk-addad.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-addad.php) | `api/v7/lk-addad.php` | старая версия | 65006 |
| [templates/lk-chat.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-chat.php) | `api/v7/lk-chat.php` | старая версия | 43809 |
| [templates/lk-enter-lib.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-enter-lib.php) | `api/v7/lk-enter-lib.php` | старая версия | 13611 |
| [templates/lk-enter.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-enter.php) | `api/v7/lk-enter.php` | старая версия | 17600 |
| [templates/lk-location.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-location.php) | `api/v7/lk-location.php` | старая версия | 34084 |

Четыре других API в templates:

| Путь | Что сделать |
|---|---|
| [templates/lk-contact.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-contact.php#L10) | Правильно подключить функцию либо архивировать как устаревшую; одноимённого api/v7-файла нет. |
| [templates/lk-register.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-register.php#L25) | Правильно подключить функцию либо архивировать как устаревшую; одноимённого api/v7-файла нет. |
| [templates/lk-chatplus.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-chatplus.php#L12) | Правильно подключить функцию либо архивировать как устаревшую; одноимённого api/v7-файла нет. |
| [templates/lk-spell.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/lk-spell.php#L13) | Правильно подключить функцию либо архивировать как устаревшую; одноимённого api/v7-файла нет. |

Три настоящих интерфейсных файла этой группы — `templates/lk-nav.php`, `templates/lk-app-block.php`, `templates/lk-helpbot-snippet.php`. Их наличие — ещё одна причина не использовать массовое удаление `templates/lk-*.php`.

## 3. Демонстрационные файлы

| Файл | Основание | Байты |
|---|---|---:|
| [templates/home.demo.html](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/home.demo.html) | Офлайн-макет главной; реальный index.php читает templates/home.html. | 83241 |
| [assets/src/demo-data.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/src/demo-data.js) | Фиктивные объявления, демонстрационная реклама и переходы между макетами. | 13343 |
| [assets/src/home-a.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/src/home-a.js) | Старый движок главной на VH_DEMO и демонстрационных изображениях. | 63439 |
| [assets/home-a.min.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/home-a.min.js) | Сборка старого движка; живая главная использует home-vitrine-live.js. | 44083 |
| [assets/src/cat-nav.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/src/cat-nav.js) | Переписывает рабочие адреса категорий в адреса офлайн-макетов. | 1970 |
| [assets/cat-nav.min.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/cat-nav.min.js) | Сборка демонстрационной навигации. | 1157 |
| [assets/infeed-demo.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/infeed-demo.js) | Демонстрационная реклама; в исходнике прямо указано не ставить на сайт. | 5894 |
| [templates/category.html](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/templates/category.html) | Демонстрационный шаблон категории; действующие категории формируются PHP. | 72824 |
| [assets/src/category.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/src/category.js) | Демонстрационный контроллер категории с фиктивными количествами. | 28976 |
| [assets/category.min.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/category.min.js) | Сборка демонстрационного контроллера категории. | 20007 |
| [assets/src/devices.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/src/devices.js) | Стенд предпросмотра index.html в iframe; страница стенда отсутствует. | 4162 |
| [assets/devices.min.js](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/devices.min.js) | Сборка стенда предпросмотра макетов. | 3361 |
| [assets/demo/drill.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/drill.webp) | Картинка старого демо-комплекта. | 4630 |
| [assets/demo/jacket1.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/jacket1.webp) | Картинка старого демо-комплекта. | 1926 |
| [assets/demo/laptop1.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/laptop1.webp) | Картинка старого демо-комплекта. | 2130 |
| [assets/demo/laptop2.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/laptop2.webp) | Картинка старого демо-комплекта. | 4170 |
| [assets/demo/laptop3.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/laptop3.webp) | Картинка старого демо-комплекта. | 3340 |
| [assets/demo/phones1.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/phones1.webp) | Картинка старого демо-комплекта. | 2386 |
| [assets/demo/rack.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/rack.webp) | Картинка старого демо-комплекта. | 3266 |
| [assets/demo/room.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/room.webp) | Картинка старого демо-комплекта. | 3698 |
| [assets/demo/sofa1.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/sofa1.webp) | Картинка старого демо-комплекта. | 2504 |
| [assets/demo/sofa2.webp](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/demo/sofa2.webp) | Картинка старого демо-комплекта. | 3764 |

Сборщик `assets/src/build_min.py` обрабатывает все JS/CSS исходники из assets/src. Если убрать только сжатый файл, он появится снова при следующей сборке. Демо следует перемещать согласованно. `assets/home-a.min.css` остаётся нужным: его использует живая главная и общий макет.

Ссылки на category.html в описаниях баннеров и обработка одноимённого URL в index.php не являются загрузкой templates/category.html. Проверка файлов в VsBanners.php смотрит другие старые пути `/assets/js/...`, отсутствующие в текущем дереве.

## 4. Другие кандидаты

| Путь | Причина и действие |
|---|---|
| [lib/VsModer66Core.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib/VsModer66Core.php) | Точная копия lib/moder/VsModer66Core.php; найденные внешние подключения идут к версии в подпапке. Убрать корневой дубль после проверки внешних сценариев. Core и Watermark рассматривать парой. |
| [lib/VsWatermark66.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib/VsWatermark66.php) | Точная копия lib/moder/VsWatermark66.php; найденные внешние подключения идут к версии в подпапке. Убрать корневой дубль после проверки внешних сценариев. Core и Watermark рассматривать парой. |
| [lib/VsSeoPlus.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib/VsSeoPlus.php) | Точная копия lib/seo/VsSeoPlus.php; найденные внешние подключения идут к версии в подпапке. Убрать корневой дубль после проверки внешних сценариев. Core и Watermark рассматривать парой. |
| [lib/connect/adapters/example_new_service.php](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib/connect/adapters/example_new_service.php#L3) | Учебный адаптер, IMPLEMENTED=false; регистрация в registry.php закомментирована. Вынести в docs/examples или исключить из рабочей поставки. |
| [css/vs-suggest.min.css](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/css/vs-suggest.min.css#L1) | Содержит только комментарий «пусто», но подключён к действующим страницам. Убрать файл и соответствующие link в шаблонах/макете одновременно. |

## 5. Действующие заглушки: требуется исправление

| Место | Что обнаружено | Действие |
|---|---|---|
| [bootstrap.php:163](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/bootstrap.php#L163) | vslRateIp() имеет пустое тело в предусмотренных bootstrap контекстах. | Согласовать с настоящей реализацией ограничения запросов; не удалять вызовы вслепую. |
| [bootstrap.php:164](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/bootstrap.php#L164) | vslImage() всегда возвращает null в предусмотренных bootstrap контекстах. | Заменить корректным подключением реализации обработки изображения. |
| [bootstrap.php:165–166](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/bootstrap.php#L165) | Пустые vsDo()/vsHook(); наличие vsHook мешает загрузке настоящего движка, обёрнутого function_exists. | Исправить порядок загрузки настоящего ядра хуков, затем убрать заглушки. |
| [admin2/assets/vs-dash-chat.min.js:2–41](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/admin2/assets/vs-dash-chat.min.js#L2) | Временная заглушка админского чата; mount/destroy пустые, рисуется сообщение о неработающем модуле. | Восстановить рабочий модуль; простое удаление файла чат не исправит. |
| [api/v7/lk-realty.php:35–77](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/api/v7/lk-realty.php#L35) | Десять незаполненных адаптеров возвращают null/false/[] вместо загрузки, подборок, чата, PDF, избранного и жалоб. | Реализовать адаптеры и проверить маршруты, сохранить сам endpoint. |
| [lib/dash/VsDashLegacy.php:11–18](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib/dash/VsDashLegacy.php#L11) | Пустая VSDASH_LEGACY; общие CRUD операции отвечают USE_OLD. | Завершить мост совместимости либо согласованно убрать соответствующие вызовы. |
| [api/v7/lk-addad.php:35–85](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/api/v7/lk-addad.php#L35) | EDIT_PENDING, десять выключенных дополнительных возможностей, FEATURE_PENDING. | Завершить сценарии подачи/редактирования, не удалять работающий API. |
| [assets/home-vitrine-live.js:695–709](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/assets/home-vitrine-live.js#L695) | Обработчики отсутствующей демо-панели и demo-настройки остались в живом скрипте. | Убрать только управление демо-панелью; сохранить начальный setHero(..., false) и расчёт раскладки. |
| [lib/dash/VsBanners.php:320–324](https://github.com/Garik1974/COPY-VikSale/blob/56e0c579c3a1e02cce457c858c52e6506500f59a/lib/dash/VsBanners.php#L320) | VSBN_LAYOUT_FILES проверяет отсутствующие старые пути в assets/css и assets/js. | Исправить список наблюдаемых файлов; сохранить функцию контроля раскладки. |

Это признаки незавершённых реализаций. Статический анализ не доказывает, что целиком не работает соответствующий раздел живого сайта: маршруты и конфигурация среды могут отличаться.

## 6. Что не следует удалять по одному названию

- `api/v7/lk-addad-legacy-lib.php`: текущий endpoint подключает эту библиотеку.
- `lib/seo/alerts-stub.php`, `lib/owner/alerts-stub.php`, `lib/plates/alerts-stub.php`: используемые резервные обёртки настоящего механизма оповещений.
- Каталог `38_О компании, помощь, приложение/1_Файлы_для_сайта/`: PHP-компонент действительно нужен страницам, документам и помощи.
- Пары assets/css и css, assets/js и js для vs-lk-core: оба варианта URL встречаются в действующих шаблонах. Сначала нужно унифицировать подключения.
- Старые admin/login.php, admin/2fa.php и другие одинаковые редиректы: сохраняют работоспособность старых адресов.
- tools/* и cron/*: отсутствие ссылок из HTML не доказывает ненужность CLI-инструмента или задания cron.
- COPY_MANIFEST.json, COPY_REPORT.md, BACKUP_STATUS_2026-11-20.md: служебные документы копии, а не мусорный исполняемый код.

По Git SHA найдено **92 группы точных дублей, 100 дополнительных экземпляров и 2 147 038 байт повторного содержимого**. Эти цифры включают используемые по разным адресам ресурсы и не равны объёму безопасного удаления.

## Ограничения выводов

Проверен конкретный снимок репозитория, а не все файлы хостинга, БД и внешнее расписание cron. Отсутствие строковой ссылки не исключает динамического или внешнего вызова. Индекс кандидатов полного сканера покрывает 49 из 53 API-копий; остальные четыре проверялись непосредственным сравнением файлов. Формулировка «кандидат» намеренно не равна «можно удалить без проверки».

Практический порядок очистки: сначала мёртвые фрагменты и учебный пример; затем демо со сборщиком; затем группа API-копий вместе с зависимыми старыми обработчиками. Действующие заглушки чата, недвижимости и хуков требуют отдельного исправления.
