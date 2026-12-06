# Ответ DeepSeek

- Модель: `deepseek-v4-pro`
- Thinking: `enabled`
- Finish reason: `stop`

---

Проверка: В тестовой среде сервиса «ТрекПро» создана одна сессия с переходом по ссылке utm_source=partner&utm_campaign=test. Обезличенный ID anon_7f3a отображается на экране «Согласие на cookies», в журнале событий (page_view, session_start), в ответе API /track и в таблице БД sessions.

Ожидаемый исход: сессия атрибутирована источнику partner; согласие записано; все события связаны с одним ID.

Минимальное доказательство: строка журнала 2025-01-01 10:00:01 anon_7f3a page_view source=partner; запись в БД с consent=1 и source_id=partner.
