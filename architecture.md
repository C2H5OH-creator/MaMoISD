# Архитектура проекта МиСПрИС

REST API классификатора комплектующих ПК и серверов: FastAPI + SQLAlchemy 2.0 (async, Core) + PostgreSQL 16, с одностраничным фронтендом на чистом JS.

## Общая схема

```
Браузер ──> src/static/js/* (SPA, vanilla JS, ES-модули)
                │ fetch /auth/*, /database/*, /info/*
                ▼
        FastAPI (src/main.py)
                │ routers: auth / info / database
                ▼
        src/api/routes/      — тонкие HTTP-обёртки, модели из src/api/schemas/
                │ вызов функций, возвращающих dict
                ▼
        src/db/              — сущностные модули бизнес-логики
                             — schema.py, engine.py, migrations.py и root.py
                │ asyncpg
                ▼
        PostgreSQL
```

Точка входа — `src/main.py`. Схема обновляется до запуска API командой `alembic upgrade head`. В Compose это отдельный сервис `migrate`, от успешного завершения которого зависит `api`. В `lifespan` выполняются:

1. `check_database_ready()` — чтение текущих ревизий Alembic и проверка единственного корня;
2. при остановке или ошибке проверки — `close_engine()`.

API не создаёт БД, таблицы или корень и не исправляет данные при чтении. При несовпадении ревизий запуск прекращается с инструкцией. `POST /database/tables/create` удалён. Подключение существующей схемы к ревизии `0001` выполняется только явно, после строгой проверки; старые несовместимые схемы отклоняются. Подробности: [docs/migrations.md](docs/migrations.md).

## Конфигурация

- Креды PostgreSQL берутся из env `POSTGRES_USER/PASSWORD/HOST/PORT/DB` с фолбэком на `settings.POSTGRES_CREDS`: необязательный `local_settings.py`, иначе пустой `local_settings_template.py`.
- Пользователи auth — только env: `ADMIN_USERNAME/ADMIN_PASSWORD`, `USER_USERNAME/USER_PASSWORD`, секрет `AUTH_SECRET`, TTL `AUTH_TOKEN_TTL_SECONDS` (8 ч по умолчанию). **По умолчанию admin/admin и user/user — для прода обязательно переопределить.**
- В Compose подключение одинаково задано для API и сервиса миграций. Dockerfile копирует шаблон и файлы Alembic; локальные секреты исключены из контекста сборки.

## Слой БД (`src/db/`)

Публичные функции и таблицы реэкспортируются через `src/db/__init__.py`; `src/db/database.py` оставлен только для совместимости старых импортов.

### Подключение и инфраструктура

- `engine.py`: `get_postgres_creds()` / `build_database_url()` формируют URL `postgresql+asyncpg://...` через `SQLAlchemy URL.create`, а ленивые синглтоны `get_engine()` (`pool_pre_ping=True`) и `get_session_factory()` (`expire_on_commit=False`) управляют подключениями. Здесь же находится `close_engine()`; создания БД нет.
- `schema.py` содержит `MetaData` и 10 прикладных `Table`. `migrations.py` проверяет версию БД, `root.py` только читает корень. `bootstrap.py` удалён.
- `migrations/versions/0001_initial_schema.py` содержит замороженную исходную схему и создание корня. `migrations/env.py` поддерживает asyncpg, autogenerate и offline SQL; `validation.py` и `baseline_checks.json` проверяют подключение существующей схемы. `alembic_version` — служебная таблица истории. Ревизии не зависят от меняющейся модели приложения.
- `errors.py` определяет `TreeError`, а `helpers.py` — общие преобразования строк БД в словари и вспомогательные проверки.
- **Каждая бизнес-функция сама открывает свою сессию** через `get_session_factory()()`; записи явно коммитятся, чтения не создают и не исправляют данные.
- ORM не используется — только Core (`Table` + `MetaData`), все функции возвращают `dict[str, object]`.

### Схема данных

| Таблица | Назначение | Ключевые особенности |
|---|---|---|
| `categories` | Дерево категорий | `parent_id` (RESTRICT), `UNIQUE(parent_id, name)`, глобально уникальный `lower(code)`, `sort_order`, необязательный FK `quantity_unit_id` |
| `products` | Конечные изделия | FK `category_id` (RESTRICT), `price Numeric(12,2)`, `quantity`, CHECK `>= 0`, `UNIQUE(category_id, name)` |
| `specifications` | Справочник уникальных характеристик | `value` XOR `enum_value_id`; `unit_id` XOR пара `custom_unit_*`; enum-значение не может иметь единицу |
| `product_specifications` | M:N товар ↔ спецификация | составной PK `(product_id, specification_id)`, CASCADE |
| `measurement_units` | Единицы измерения | `UNIQUE(full_name)`, `UNIQUE(short_name)` |
| `parameters` | Метаданные параметров | `parameter_type ∈ {integer, real, string, datetime, enum}`, CHECK согласованности типа с `unit_id`/`enum_id` |
| `category_parameters` | Самостоятельные назначения параметров категории | `priority`, `is_required Boolean`, `min_value/max_value`, `UNIQUE(category_id, parameter_id)`; признаков действующего наследования нет |
| `product_parameter_values` | Значения параметров изделия | 5 nullable-колонок (`val_real/val_int/val_str/val_datetime/enum_value_id`), CHECK «ровно одно заполнено» через `(x IS NOT NULL)::int` |
| `enumerations` | Классификаторы | `UNIQUE(name)` |
| `enumeration_values` | Элементы классификаторов | `item_type ∈ {value, enum}` — значение или ссылка на вложенное перечисление `child_enum_id`; CHECK «ровно один payload», запрет self-child |

Кроме PK/UNIQUE добавлен уникальный функциональный индекс обозначений категорий. Часть выборок по FK уже покрыта ведущими колонками составных UNIQUE; остальные индексы будут подбираться под SQL-поиск.

### Ключевая бизнес-логика

- **Канонические спецификации.** `_get_or_create_canonical_specification()` дедуплицирует спецификации по `(name, value/enum, unit)` с case-insensitive сравнением имени: одинаковые характеристики у разных товаров ссылаются на одну строку справочника. На входе — либо `specification_id` существующей записи, либо описание новой (`resolve_specification_references()`).
- **Копирование параметров.** `create_category()` копирует назначения непосредственного родителя. `assign_parameter_to_category()` назначает параметр только выбранной категории. Явные `copy_category_parameters()` и `copy_parameters_to_descendants()` добавляют отсутствующие назначения без перезаписи настроек. Общий helper выполняет один `INSERT ... SELECT ... ON CONFLICT DO NOTHING`, а потомки определяются рекурсивным CTE. Изменения, удаления и перемещения категорий не пересчитывают чужие назначения. Подробные правила: [docs/classifier.md](docs/classifier.md).
- **Значения параметров.** `set_product_parameter_value()` — upsert по `(product, parameter)`; `_validate_product_parameter_value()` проверяет, что параметр назначен категории изделия, тип значения соответствует `parameter_type`, числа попадают в `min/max`, enum-значение принадлежит нужному перечислению и имеет `item_type='value'`.
- **Целостность дерева.** `move_category()` запрещает перенос в себя и в потомка (`_is_descendant()` — подъём по `parent_id`); удаление категории запрещено при наличии детей/товаров и для корня. Вложенность перечислений проверяется на циклы (`_enumeration_contains_child()` — итеративный DFS по БД).
- **Дерево классификатора** `get_tree()` — три запроса (категории, товары, спецификации join'ом) и сборка вложенного дерева в памяти. Это самое эффективное место в слое.
- **Метаданные категории.** `code` обязателен, уникальность без учёта регистра закреплена индексом; дубликат преобразуется в `TreeError`. Список и дерево сортируются среди потомков по `sort_order`, имени и ID. PATCH частичный; единицу можно очистить явным null. UI редактирует метаданные и предоставляет обе команды копирования. Единицы загружаются из общего справочника.
- **Поиск** `filter_products_by_parameters()` загружает все товары категории со значениями и фильтрует **в памяти Python** по операторам `eq | contains | gte | lte`.

### Ошибки

Единственный тип бизнес-ошибки — `TreeError(ValueError)` с русским текстом. Уникальность проверяется предварительными SELECT'ами (`_category_exists_with_name` и др.), `IntegrityError` не обрабатывается — при гонке два параллельных INSERT'а дадут 500 вместо 400 (TOCTOU).

## Слой API (`src/api/routes/`)

- `routes/__init__.py` собирает один роутер `/database` из 10 суб-роутеров: `service`, `specifications`, `measurement_units`, `parameters`, `category_parameters`, `product_parameters`, `product_search`, `categories`, `products`, `enumerations`.
- Эндпоинты тонкие: валидация Pydantic → конверсия payload в dict (в т.ч. `float → Decimal` через `Decimal(str(...))`) → вызов функции db-слоя → `Response(**dict)`.
- GET-маршруты публичны. Изменяющие данные POST/PATCH/PUT/DELETE требуют роль admin (`Depends(require_admin)`); исключение — публичный POST `/database/categories/{category_id}/products/search`, который только читает данные.
- Маппинг ошибок — `_raise_tree_error()` в `src/api/errors.py`: 404, если в тексте исключения есть подстрока «не найден», иначе 400. Там же находятся общие `_to_decimal()` и `_specs_payload()`.
- `src/api/database.py` оставлен совместимой прослойкой, экспортирующей собранный `router`.

`src/api/info.py` — `GET /info/ping`. `src/api/auth.py` — самодельный токен `payload.signature` (base64-JSON + HMAC-SHA256): `POST /auth/login`, `GET /auth/me`, зависимости `get_current_user` / `require_admin`. Хранения пользователей в БД нет — только env.

## Pydantic-модели (`src/api/schemas/`)

Модели сгруппированы по сущностям и реэкспортированы через `schemas/__init__.py`; `src/api/models.py` сохраняет старый путь импорта. Основная ценность моделей — кросс-полевые `model_validator`'ы, дублирующие CHECK'и БД на входе:

- `SpecificationPayload`: либо только `specification_id`, либо новая спецификация; `value` XOR `enum_value_id`; `unit_id` XOR кастомная единица (оба поля или ни одного);
- `ParameterBaseRequest`: enum-параметр требует `enum_id` и запрещает `unit_id`; `unit_id` только для integer/real;
- `ProductParameterValueRequest` / `ProductParameterFilter`: ровно одно из пяти полей значения; оператор фильтра ∈ {eq, contains, gte, lte};
- `CategoryParameter*`: `min_value ≤ max_value`.

Обратите внимание: на API-границе числа — `float` (включая `price`), в БД — `Numeric/Decimal`; конверсия на границе слоёв.

## Фронтенд (`src/static/`)

Одностраничное приложение без сборки и фреймворков: `index.html`, `styles.css` и 9 ES-модулей в `js/`. Точка входа — `js/main.js`, подключаемая через `<script type="module">`. Общие `state`, `els` и localStorage находятся в `state.js`; HTTP-обёртки — в `api.js`; загрузка данных — в `data.js`; каталог, корзина, админка и авторизация разнесены по `catalog.js`, `cart.js`, `admin.js` и `auth.js`; общие UI-функции — в `utils.js`. Циклических импортов между модулями нет.

Рендер по-прежнему выполняется через `innerHTML`/`createElement`, токен и корзина хранятся в `localStorage`. Фильтрация и сортировка товаров делаются **на клиенте** по полному загруженному списку; серверный `POST /products/search` фронтенд не использует. Админские формы видны только при `role === "admin"` — это лишь UI, реальная защита находится на сервере.

## Тесты и seed-данные

`src/tests/` содержит контрактные тесты на `pytest` и `TestClient` с настоящим PostgreSQL. Они проверяют auth, дерево категорий, товары и канонические спецификации, типизированные параметры и наследование, перечисления и поиск. Перед каждым тестом очищается отдельная БД `mispris_test`; рабочая `LNS` не используется. Архитектура и команда запуска описаны в `src/tests/README.md`, зависимости — в `requirements-dev.txt`.

Для изолированных проверок добавлены `Dockerfile.test` и самостоятельный `docker-compose.test.yml`: Python 3.12, PostgreSQL 16, отдельная сеть, база в `tmpfs`, без публикации портов и рабочего тома. Тестовый образ получает шаблон настроек и миграции, а подключение задаётся тестовыми переменными окружения. `.dockerignore` исключает Git, локальное виртуальное окружение, секреты, кэши и учебные документы из контекста сборки. Session-фикстура обновляет БД через Alembic; тесты миграций используют отдельные временные БД и проверяют также отказ без исправлений и работу API в read-only транзакциях. Исходное состояние описано в [docs/refactoring-baseline.md](docs/refactoring-baseline.md), реализованные правила копирования — в [docs/classifier.md](docs/classifier.md); план — в [TODO.md](TODO.md).

`test.py` — не автотесты, а seed-скрипт на `requests` с идемпотентными `get_or_create_*` (заполняет единицы, перечисления, категории, параметры, 4 товара). Замечания:

- BASE_URL захардкожен на прод `http://mispris.c3h8o.ru/database` (localhost закомментирован);
- скрипт **не отправляет токен**, а все POST требуют admin — в текущем виде падает с 401.

## Как поддерживать

1. **Локальный запуск:** создать БД, настроить `POSTGRES_*` или `local_settings.py`, `pip install -r requirements.txt`, `alembic upgrade head`, `uvicorn src.main:app --reload`. Через Docker: `docker compose up --build` (PostgreSQL → миграции → API). Для существующей БД без истории предварительно выполнить проверяемое подключение по инструкции миграций.
2. **Добавление эндпоинта** идёт по существующему конвейеру: модель в сущностном модуле `src/api/schemas/` → функция в сущностном модуле `src/db/` (открывает сессию, бросает `TreeError` с понятным текстом) → эндпоинт в `src/api/routes/` → при необходимости форма в подходящем модуле `src/static/js/`. Публичные имена схем и db-функций реэкспортируются через соответствующие `__init__.py`; пишущие маршруты защищаются `require_admin`.
3. **Изменение схемы БД:** определение `Table` в `src/db/schema.py` и новая ревизия Alembic с необходимым переносом данных. Проверить миграцию на чистой и существующей БД; автогенерация требует ручной проверки. Старые ревизии не переписывать вслед за моделью.
4. **Тексты ошибок** в `TreeError` — часть контракта: от слова «не найден» зависит, вернётся 404 или 400. Переименовывая сообщения, проверяйте `_raise_tree_error()` в `src/api/errors.py`.
5. **Перед продом:** переопределить `ADMIN_PASSWORD`, `USER_PASSWORD`, `AUTH_SECRET`; пароль БД в `docker-compose.yml` не коммитить в открытом виде.

## Известные проблемы и следующие этапы

Файловое разбиение и базовый набор контрактных тестов уже выполнены. Оставшиеся изменения в порядке убывания выгоды:

1. **Alembic внедрён.** Исходная ревизия фиксирует текущую схему. Более старые варианты БД требуют отдельного маршрута переноса; автоматический ремонт при запуске удалён.
2. **Типизированные исключения.** Заменить `TreeError` + эвристику по подстроке на иерархию (`NotFoundError`, `ConflictError`, `ValidationError`) и маппить по типу в одном exception handler'е FastAPI. Это снимет хрупкость `_raise_tree_error` и пункт 4 из «как поддерживать».
3. **Спустить фильтрацию в SQL.** `filter_products_by_parameters()` в `src/db/product_search.py` фильтрует в памяти, `list_products_by_category_with_parameters()` делает N+1 (`get_product` + `list_product_parameter_values` на товар, каждый — со своей сессией). Фильтры можно выразить через `EXISTS` по `product_parameter_values`; заодно фронтенд сможет использовать серверный поиск вместо клиентской фильтрации полного списка.
4. **Пагинация** на всех list-эндпоинтах и `/tree` (`limit/offset` или cursor) — сейчас всё отдаётся целиком.
5. **Обработка гонок и индексы.** Обернуть INSERT'ы в перехват `IntegrityError` → `ConflictError` (это надёжнее, чем SELECT-before-INSERT), добавить индексы на FK и `lower(name)` для проверок уникальности.
6. **Типы и seed:** `is_required` уже Boolean, неоднозначные признаки наследования удалены; числовые модели API ещё нужно перевести с `float` на `Decimal`. В `test.py` добавить логин, обязательные обозначения категорий и конфигурируемый BASE_URL либо переписать seed на прямые вызовы db-слоя.
7. **Безопасность auth** (если проект вырастет из учебного): перенести пользователей в БД с хэшированием паролей, токен заменить на стандартный JWT, рассмотреть хранение токена в httpOnly-cookie вместо localStorage.

Подробный список оставшихся проблем находится в `problems.md`, а фактическая структура и результаты проверок рефакторинга — в `refacror.md`.
