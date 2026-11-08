# Этап 5: карточка сборочного изделия

Это описание среза этапа 5 (0007). Текущая ревизия после этапа 6 — 0008;
утверждение, копирование и история описаны в [проверке этапа 6](stage6-check.md).

## Что проверить

Название товара и кнопка «Состав и расчёт» в каталоге открывают карточку. Без входа
доступны версии, количество выпуска, дерево, сводные нормы и три стоимости:
комплектующие, работы, итог. Для демо-ПК ожидаются 149610 за один, 448830 за три;
при выпуске трёх — 6 SATA-кабелей, 60 винтов, 6 г пасты и 3 часа сборки.
В карточке видны вентиляторы, крепёж, упаковка и работа по настройке.

Количество можно вводить с точкой или запятой, затем нажать «Пересчитать».
Дерево и сводные нормы рассчитывает API, денежные строки форматируются без Number.
GET /database/products/{id}/bom дополнительно принимает production_quantity: > 0,
не более 18 цифр и 6 десятичных знаков. По умолчанию 1. Локальные нормы quantity и
for_quantity при этом не меняются. Изменения схемы БД нет, head остаётся 0007.

Под администратором:

1. Откройте изделие, укажите причину и создайте пустую версию.
2. Найдите компонент по названию, выберите его изделие, версию и единицу.
   Если версий нет, укажите причину и явно создайте пустую версию компонента.
3. Введите расход, «для количества», порядок и причину; сохраните позицию.
4. Используйте «Изменить» для нормы или замены компонента. Для удаления нажмите
   «Удалить», укажите причину и подтвердите кнопкой в форме.
5. Сверьте результат с GET /product-versions/{id}/items и /changes.
6. Попробуйте дубликат или цикл: ошибка должна быть видна в карточке, прежний состав
   и история должны сохраниться. При несовместимых единицах дерево доступно для исправления.

Редактируется прямой состав выбранной версии, вложенные сборки — в их собственных
карточках. У approved версии редактор скрыт. Новая версия пока не копирует старую;
утверждение и копирование будут на этапе 6. Цена каталога отображается отдельно от
стоимости состава; корзина по-прежнему использует каталожную цену и остаток.

## Автоматические проверки

Фактический полный прогон: **210 passed**, Python 3.12, PostgreSQL 16.
Браузерная проверка Chromium прошла на 1440×1000 и 390×844: 149610/448830,
нормы и суммы API, роли, CRUD позиций и история, дубликат без частичной записи,
создание версии компонента, readonly approved; ошибок JavaScript нет.
Визуально проверены мобильное размещение и контраст кнопок. Синтаксис Python,
ES-модулей и конфигурация Compose проверены. Рабочая БД не затрагивалась.

Полный набор API/БД:

```bash
docker compose -f docker-compose.test.yml build tests
docker compose -f docker-compose.test.yml run --rm tests
```

При проблеме DNS Docker сборка:

```bash
docker build --network host -f Dockerfile.test -t mispris-tests-tests .
```

Синтаксис без запуска PostgreSQL:

```bash
.venv/bin/python -m compileall -q src migrations settings.py tests/browser_bom.py tests/seed_bom_ui.py
for module in src/static/js/*.js; do node --input-type=module --check < "$module"; done
docker compose -f docker-compose.test.yml config --quiet
```

Node нужен только для необязательной проверки синтаксиса, сборки фронтенда нет.

## Отдельный локальный стенд для Chromium

Используется отдельная БД mispris_ui_stage5_test в изолированном Compose-проекте.
Не объединяйте его с рабочим Compose. Создание БД выполняется один раз:

```bash
docker compose -f docker-compose.test.yml up -d postgres
docker compose -f docker-compose.test.yml exec -T postgres createdb -U mispris_test mispris_ui_stage5_test
docker compose -f docker-compose.test.yml run --rm -e POSTGRES_DB=mispris_ui_stage5_test tests alembic upgrade head
docker compose -f docker-compose.test.yml run --rm --name mispris-ui-stage5 -p 127.0.0.1:18000:8000 -e POSTGRES_DB=mispris_ui_stage5_test -e ADMIN_USERNAME=test_admin -e ADMIN_PASSWORD=test_admin_password -e USER_USERNAME=test_user -e USER_PASSWORD=test_user_password -e AUTH_SECRET=test_only_ui_secret tests uvicorn src.main:app --host 0.0.0.0 --port 8000
```

Последняя команда запускает сервер. В другом терминале установите requirements-dev.txt
и подготовьте демо через HTTP (только пустой каталог локальной БД *_test):

```bash
PYTHONPATH=. .venv/bin/python tests/seed_bom_ui.py --output /tmp/mispris-ui-fixture.json
```

Для проверки approved подготовьте одну версию SQL-командой **только на этой тестовой БД**:

```bash
docker compose -f docker-compose.test.yml exec -T postgres psql -U mispris_test -d mispris_ui_stage5_test -v ON_ERROR_STOP=1 -c "UPDATE product_versions SET status='approved',approved_at=now() WHERE status='draft' AND product_id IN (SELECT id FROM products WHERE name='AMD Ryzen 5 7600')"
```

Инструмент браузерной проверки необязателен и не входит в зависимости приложения.
Нужен установленный Chromium; путь можно передать через --chromium:

```bash
.venv/bin/python -m pip install --target /tmp/mispris-playwright playwright
PYTHONPATH=/tmp/mispris-playwright:. .venv/bin/python tests/browser_bom.py --fixture /tmp/mispris-ui-fixture.json
```

Проверяется Chromium на 1440×1000 и 390×844: открытие карточки, числа и итог,
скрытие форм для посетителя/пользователя, запрет API (403), создание версий,
add/edit/replace/delete, история, ошибка дубликата без частичных записей, отдельное
создание версии компонента и просмотр approved. Ошибки JavaScript приводят к отказу
проверки. Скрипт создаёт дополнительные демонстрационные изделия только на *_test.
Скриншоты по умолчанию: /tmp/mispris-ui-artifacts/bom-desktop.png и bom-mobile.png.

Для ручной проверки: http://127.0.0.1:18000/. Тестовые учётные записи:
`test_admin / test_admin_password`, `test_user / test_user_password`.
Остановка только UI: `docker stop mispris-ui-stage5`. PostgreSQL в этом проекте
хранит тестовые данные в tmpfs; его остановка удаляет тестовые БД.
