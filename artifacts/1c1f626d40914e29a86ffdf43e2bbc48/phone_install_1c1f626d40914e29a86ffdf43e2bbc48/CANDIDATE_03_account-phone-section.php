<?php
/* First phone confirmation for the authenticated current profile.
 * Kept outside #vslProfile: no dependency on the missing legacy profile bundle.
 * No contact values or proof are rendered by this template.
 */
?>
<section class="vsl vsl-panel" id="phone" data-profile-phone aria-labelledby="profile-phone-title">
  <h2 class="vsl-h2" id="profile-phone-title">Подтверждение телефона</h2>
  <p>Подтвердите свой номер с помощью SMS. Номер привязывается к текущему профилю после проверки кода.</p>
  <p class="vsl-help" data-phone-message role="status" aria-live="polite">Проверяем состояние телефона…</p>
  <form data-phone-send method="post" action="/api/v7/lk/profile?action=phone-send" hidden>
    <div class="vsl-field">
      <label class="vsl-label" for="profile-phone-number">Номер мобильного телефона</label>
      <input class="vsl-input" id="profile-phone-number" name="phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="24" placeholder="+7 9XX XXX-XX-XX" required disabled>
    </div>
    <p class="vsl-acts"><button class="vsl-btn vsl-btn--main" type="submit" disabled>Получить код по SMS</button></p>
    <p class="vsl-help" data-phone-wait aria-live="polite"></p>
  </form>
  <form data-phone-confirm method="post" action="/api/v7/lk/profile?action=phone-confirm" hidden>
    <div class="vsl-field">
      <label class="vsl-label" for="profile-phone-code">Код из SMS</label>
      <input class="vsl-input" id="profile-phone-code" name="code" type="text" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required disabled>
    </div>
    <p class="vsl-help">Введите код, который вы запросили в этом сеансе. Новый запрос отменяет предыдущий код.</p>
    <p class="vsl-acts"><button class="vsl-btn vsl-btn--main" type="submit" disabled>Подтвердить номер</button></p>
  </form>
  <button class="vsl-btn vsl-btn--ghost" data-phone-reload type="button">Обновить состояние</button>
  <noscript><p>Для подтверждения телефона включите JavaScript.</p></noscript>
</section>
<script src="/js/vs-lk-phone.js?v=ap008-phone-1" defer></script>
