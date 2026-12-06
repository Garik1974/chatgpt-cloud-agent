# Ответ DeepSeek

- Модель: `deepseek-v4-pro`
- Thinking: `enabled`
- Finish reason: `stop`

---

Проверка: загрузка одного синтетического изображения 1200×800 JPEG, 450 КБ, в допустимом диапазоне для объявления ADV-20931.

Ожидаемый исход: превью создаётся, файл сохраняется, в карточке объявления отображается одна фотография без ошибок.

Минимальное доказательство:
- ID PH-7841 — экран формы загрузки;
- журнал: `upload_ok image_id=PH-7841 size=450KB mime=image/jpeg`;
- API: `GET /listings/ADV-20931/photos` → `[{"id":"PH-7841","status":"active"}]`;
- БД: `photos(id=PH-7841, listing_id=ADV-20931, width=1200, height=800, state='valid')`.
