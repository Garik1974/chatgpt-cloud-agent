<?php
/** Ordinary seller page. Selection is read-only; native owner API authorizes each action. */
declare(strict_types=1);

$vsoUid = (int)(function_exists('currentUserId') ? currentUserId() : 0);
if ($vsoUid < 1) {
    header('Location: /login?back=/account/owner/', true, 303);
    return;
}
if (!in_array($_SERVER['REQUEST_METHOD'] ?? 'GET', ['GET', 'HEAD'], true)) {
    http_response_code(405);
    header('Allow: GET, HEAD');
    echo '<p>Откройте раздел «Значки и проверки» через меню кабинета.</p>';
    return;
}
header('Cache-Control: no-store');
header('X-Robots-Tag: noindex, nofollow');
$vsoEscape = static fn(string $value): string => htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
$vsoCandidates = [];
$vsoError = false;
$vsoPartial = false;
$vsoEnabled = false;
$vsoNext = null;
$vsoBefore = null;
$vsoCursorInvalid = false;
if (array_key_exists('before', $_GET)) {
    $vsoRawBefore = $_GET['before'];
    if (!is_string($vsoRawBefore) || preg_match('/^[1-9][0-9]*$/D', $vsoRawBefore) !== 1) {
        $vsoCursorInvalid = true;
    } else {
        $vsoBefore = filter_var($vsoRawBefore, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]);
        if ($vsoBefore === false) $vsoCursorInvalid = true;
    }
}
// Existing native editable status names; no public publication is required for a submitted snapshot.
$vsoStatuses = [
    'draft' => 'Черновик', 'moderation' => 'На модерации', 'rejected' => 'Нужны исправления',
    'published' => 'Опубликовано', 'active' => 'Опубликовано', 'closed' => 'Снято с публикации',
    'archived' => 'В архиве', 'expired' => 'Срок публикации истёк',
];
try {
    if (!defined('VSL_NO_JSON')) define('VSL_NO_JSON', true);
    require_once dirname(__DIR__) . '/api/v7/_lk_common.php';
    require_once dirname(__DIR__) . '/lib/owner/VsOwnerCore.php';
    require_once dirname(__DIR__) . '/lib/listings/VsListingForm.php';
    $vsoEnabled = vs64On();
    if ($vsoEnabled && !$vsoCursorInvalid) {
        $vsoFlags = ['realty' => vs64Flag('realty'), 'auto' => vs64Flag('auto')];
        $vsoArgs = [$vsoUid];
        $vsoSql = "SELECT id,user_id,category_id,title,status,hidden FROM ads WHERE user_id = ?
                   AND status IN ('draft','moderation','rejected','published','active','closed','archived','expired')";
        if ($vsoBefore !== null) { $vsoSql .= ' AND id < ?'; $vsoArgs[] = $vsoBefore; }
        $vsoRows = vsfQuery(db(), $vsoSql . ' ORDER BY id DESC LIMIT 21', $vsoArgs)->fetchAll(PDO::FETCH_ASSOC);
        if (count($vsoRows) > 20) {
            $vsoRows = array_slice($vsoRows, 0, 20);
            $vsoNext = (int)$vsoRows[count($vsoRows) - 1]['id'];
        }
        $vsoKinds = [];
        foreach ($vsoRows as $vsoRow) {
            $vsoId = (int)$vsoRow['id'];
            if ($vsoId < 1 || (int)$vsoRow['user_id'] !== $vsoUid) continue;
            try {
                $vsoCategory = (int)$vsoRow['category_id'];
                if (!array_key_exists($vsoCategory, $vsoKinds)) {
                    $vsoSchema = vsfSchema($vsoCategory);
                    $vsoKinds[$vsoCategory] = ['realty_flat' => 'realty', 'auto_cars' => 'auto'][$vsoSchema['category']['kind'] ?? ''] ?? null;
                }
                $vsoKind = $vsoKinds[$vsoCategory];
                if ($vsoKind === null || !$vsoFlags[$vsoKind]) continue;
                // The native adapter verifies the committed listing and its matching submitted snapshot.
                // Private address, VIN and other source facts stay on the server and are never rendered here.
                $vsoFacts = vs64AdFacts($vsoId);
                if (!$vsoFacts || ($vsoFacts['id'] ?? null) !== $vsoId || ($vsoFacts['user_id'] ?? null) !== $vsoUid
                    || ($vsoFacts['_facts_basis'] ?? null) !== 'native-v1' || ($vsoFacts['kind'] ?? null) !== $vsoKind
                    || !isset($vsoStatuses[$vsoFacts['status'] ?? ''])) continue;
                $vsoCandidates[] = [
                    'id' => $vsoId, 'kind' => $vsoKind,
                    'title' => mb_substr((string)$vsoRow['title'], 0, 160),
                    'status' => (int)$vsoRow['hidden'] !== 0 ? 'Скрыто' : $vsoStatuses[$vsoFacts['status']],
                ];
            } catch (Throwable $vsoItemError) {
                $vsoPartial = true;
            }
        }
    }
} catch (Throwable $vsoLoadError) {
    $vsoError = true;
    $vsoCandidates = [];
    $vsoNext = null;
}
if ($vsoCursorInvalid) http_response_code(400);
?>
<link rel="stylesheet" href="/assets/lk/vs-lk-owner.min.css?v=20261201.1">
<section class="vso" aria-labelledby="vso-page-title">
  <div class="vso-card">
    <h1 class="vso-h1" id="vso-page-title">Значки и проверки</h1>
    <p>Подтвердите по документу, что вы собственник автомобиля или недвижимости.</p>
    <p class="vso-help">Для проверки нужны подтверждённый телефон и ФИО в профиле. Покупателям ФИО из документа не показывается.</p>
    <div class="vso-row">
      <a class="vso-btn vso-btn--ghost" href="/account/ads/">Мои объявления</a>
      <a class="vso-btn vso-btn--ghost" href="/account/profile/">Профиль</a>
      <a class="vso-btn vso-btn--ghost" href="/account/">Личный кабинет</a>
    </div>
  </div>
  <section class="vso-card" aria-labelledby="vso-ad-choice-title">
    <h2 class="vso-h" id="vso-ad-choice-title">Выберите своё объявление</h2>
    <?php if ($vsoCursorInvalid): ?>
      <p class="vso-note is-bad">Некорректная страница списка. <a href="/account/owner/">Открыть начало списка</a>.</p>
    <?php elseif ($vsoError): ?>
      <p class="vso-note is-bad" role="status">Не получилось загрузить объявления для проверки. Откройте раздел позже.</p>
    <?php elseif (!$vsoEnabled): ?>
      <p class="vso-help">Проверка документов сейчас недоступна.</p>
    <?php else: ?>
      <p class="vso-help">Здесь показаны ваши автомобили и квартиры с отправленными данными объявления. Дождаться публикации для подачи документа не требуется.</p>
      <?php if (!$vsoCandidates): ?>
        <p class="vso-help">На этой странице нет объявлений, доступных для проверки. Проверьте данные в разделе «Мои объявления».</p>
      <?php endif; ?>
      <?php foreach ($vsoCandidates as $vsoCandidate): ?>
        <div class="vso-item">
          <div>
            <h3 class="vso-h"><?= $vsoEscape($vsoCandidate['title'] !== '' ? $vsoCandidate['title'] : 'Объявление № ' . $vsoCandidate['id']) ?></h3>
            <p class="vso-meta"><?= $vsoCandidate['kind'] === 'auto' ? 'Автомобиль' : 'Квартира' ?> · № <?= (int)$vsoCandidate['id'] ?> · <?= $vsoEscape($vsoCandidate['status']) ?></p>
          </div>
          <button type="button" class="vso-btn vso-btn--main" data-vs-owner-get data-kind="<?= $vsoEscape($vsoCandidate['kind']) ?>" data-ad="<?= (int)$vsoCandidate['id'] ?>">Получить значок «Собственник»</button>
        </div>
      <?php endforeach; ?>
      <?php if ($vsoPartial): ?>
        <p class="vso-note" role="status">Данные части объявлений пока недоступны для проверки. Проверьте сведения в разделе «Мои объявления».</p>
      <?php endif; ?>
      <?php if ($vsoBefore !== null || $vsoNext !== null): ?>
        <nav class="vso-row" aria-label="Страницы собственных объявлений">
          <?php if ($vsoBefore !== null): ?><a class="vso-btn vso-btn--ghost" href="/account/owner/">К новым объявлениям</a><?php endif; ?>
          <?php if ($vsoNext !== null): ?><a class="vso-btn vso-btn--ghost" href="/account/owner/?before=<?= (int)$vsoNext ?>">Следующие объявления</a><?php endif; ?>
        </nav>
      <?php endif; ?>
    <?php endif; ?>
  </section>
</section>
<?php if ($vsoEnabled && !$vsoError && !$vsoCursorInvalid): ?>
<div class="vso" data-vs-owner-page></div>
<noscript><p>Для загрузки документа и просмотра проверок включите JavaScript.</p></noscript>
<script src="/assets/lk/vs-lk-owner.min.js?v=20261201.1" defer></script>
<?php endif; ?>
