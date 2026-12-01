<?php
/* Include after #vslProfile in templates/account-profile.php, inside authenticated LK main.
 * Separate root survives rendering of the public profile editor.
 */
?>
<section class="vsl vsl-panel" id="owner-identity" aria-labelledby="owner-identity-title">
  <h2 class="vsl-h2" id="owner-identity-title">ФИО для проверки собственности</h2>
  <p>Укажите фамилию и имя как в документе собственника. Эти данные видите вы и сотрудники, проверяющие документы. В публичном профиле остаётся выбранное вами имя.</p>
  <form method="post" action="/api/v7/lk/owner-profile?action=save">
    <div class="vsl-field"><label class="vsl-label" for="owner-last-name">Фамилия</label><input class="vsl-input" id="owner-last-name" name="last_name" autocomplete="family-name" maxlength="100" required disabled></div>
    <div class="vsl-field"><label class="vsl-label" for="owner-first-name">Имя</label><input class="vsl-input" id="owner-first-name" name="first_name" autocomplete="given-name" maxlength="100" required disabled></div>
    <div class="vsl-field"><label class="vsl-label" for="owner-middle-name">Отчество (если есть)</label><input class="vsl-input" id="owner-middle-name" name="middle_name" autocomplete="additional-name" maxlength="100" disabled></div>
    <p class="vsl-acts"><button class="vsl-btn vsl-btn--main" type="submit" disabled>Сохранить ФИО</button><button class="vsl-btn vsl-btn--ghost" type="button" data-owner-identity-clear hidden disabled>Удалить ФИО</button></p>
  </form>
  <p class="vsl-help" data-owner-identity-message role="status" aria-live="polite">Загружаем ФИО…</p>
  <button class="vsl-btn vsl-btn--ghost" type="button" data-owner-identity-reload>Обновить</button>
  <noscript><p>Для заполнения ФИО включите JavaScript.</p></noscript>
</section>
<script src="/js/vs-lk-owner-profile.js?v=b4593183098b3d52" defer></script>
