# Архитектура проекта МиСПрИС

REST API классификатора комплектующих ПК и серверов: FastAPI + SQLAlchemy 2.0 (async, Core) + PostgreSQL 16, с одностраничным фронтендом на чистом JS.

## Общая схема

```
Браузер ──> src/static/* (SPA, vanilla JS)
                │ fetch /auth/*, /database/*, /info/*
                ▼
        FastAPI (src/main.py)
                │ routers: auth / info / database
                ▼
        src/api/database.py  — тонкие HTTP-обёртки, валидация через src/api/models.py
                │ вызов функций, возвращающих dict
                ▼
        src/db/database.py   — схема (SQLAlchemy Core Table), бизнес-логика, DDL-«миграции»
                │ asyncpg
                ▼
        PostgreSQL
```

Точка входа — `src/main.py`. В `lifespan` при старте последовательно выполняются:

1. `create_global_database()` — подключается голым `asyncpg` к системной БД `postgres` и создаёт рабочую БД, если её нет (до 10 попыток с паузой 2 с — ожидание поднятия контейнера);
2. `create_tables()` — `metadata.create_all` + `ensure_root_category()` (создаёт корень «Комплектующие ПК и серверов» и переподвешивает под него старые верхнеуровневые категории) + самописные DDL-патчи `prepare_enumerations_schema()` / `prepare_specifications_schema()` + `migrate_legacy_specifications()`;
3. при остановке — `close_engine()`.

## Конфигурация

- Креды PostgreSQL берутся из env `POSTGRES_USER/PASSWORD/HOST/PORT/DB` с фолбэком на `settings.POSTGRES_CREDS` (`settings.py` — это `from local_settings import *`; шаблон — `local_settings_template.py`).
- Пользователи auth — только env: `ADMIN_USERNAME/ADMIN_PASSWORD`, `USER_USERNAME/USER_PASSWORD`, секрет `AUTH_SECRET`, TTL `AUTH_TOKEN_TTL_SECONDS` (8 ч по умолчанию). **По умолчанию admin/admin и user/user — для прода обязательно переопределить.**
- В docker-compose env пробрасываются из `docker-compose.yml`; Dockerfile копирует `local_settings.py` внутрь образа (файл должен существовать при сборке).

## Слой БД (`src/db/database.py`, ~2900 строк)

### Подключение

- `get_postgres_creds()` / `build_database_url()` — URL `postgresql+asyncpg://...` (пароль через `quote_plus`).
- Ленивые глобальные синглтоны `get_engine()` (`pool_pre_ping=True`) и `get_session_factory()` (`expire_on_commit=False`).
- **Каждая функция сама открывает и коммитит свою сессию** через `get_session_factory()()`. DI-генератор `get_db_session()` существует, но нигде не используется (мёртвый код).
- ORM не используется — только Core (`Table` + `MetaData`), все функции возвращают `dict[str, object]`.

### Схема данных

| Таблица | Назначение | Ключевые особенности |
|---|---|---|
| `categories` | Дерево категорий | самоссылка `parent_id` (RESTRICT), `UNIQUE(parent_id, name)` |
| `products` | Конечные изделия | FK `category_id` (RESTRICT), `price Numeric(12,2)`, `quantity`, CHECK `>= 0`, `UNIQUE(category_id, name)` |
| `specifications` | Справочник уникальных характеристик | `value` XOR `enum_value_id`; `unit_id` XOR пара `custom_unit_*`; enum-значение не может иметь единицу |
| `product_specifications` | M:N товар ↔ спецификация | составной PK `(product_id, specification_id)`, CASCADE |
| `measurement_units` | Единицы измерения | `UNIQUE(full_name)`, `UNIQUE(short_name)` |
| `parameters` | Метаданные параметров | `parameter_type ∈ {integer, real, string, datetime, enum}`, CHECK согласованности типа с `unit_id`/`enum_id` |
| `category_parameters` | Состав параметров категории | `priority`, `is_required`, `is_inherited` (хранятся как Integer 0/1 с CHECK), `source_category_id`, `min_value/max_value` |
| `product_parameter_values` | Значения параметров изделия | 5 nullable-колонок (`val_real/val_int/val_str/val_datetime/enum_value_id`), CHECK «ровно одно заполнено» через `(x IS NOT NULL)::int` |
| `enumerations` | Классификаторы | `UNIQUE(name)` |
| `enumeration_values` | Элементы классификаторов | `item_type ∈ {value, enum}` — значение или ссылка на вложенное перечисление `child_enum_id`; CHECK «ровно один payload», запрет self-child |

Индексов, кроме PK/UNIQUE, нет — включая FK-колонки (`products.category_id`, `product_parameter_values.product_id` и т.д.), по которым постоянно идут выборки.

### Ключевая бизнес-логика

- **Канонические спецификации.** `_get_or_create_canonical_specification()` дедуплицирует спецификации по `(name, value/enum, unit)` с case-insensitive сравнением имени: одинаковые характеристики у разных товаров ссылаются на одну строку справочника. На входе — либо `specification_id` существующей записи, либо описание новой (`resolve_specification_references()`).
- **Наследование параметров.** `assign_parameter_to_category()` при назначении параметра категории автоматически копирует его всем потомкам с `is_inherited=1` и `source_category_id` на источник. `create_category()` наследует параметры родителя. `copy_category_parameters()` — явное копирование от родителя.
- **Значения параметров.** `set_product_parameter_value()` — upsert по `(product, parameter)`; `_validate_product_parameter_value()` проверяет, что параметр назначен категории изделия, тип значения соответствует `parameter_type`, числа попадают в `min/max`, enum-значение принадлежит нужному перечислению и имеет `item_type='value'`.
- **Целостность дерева.** `move_category()` запрещает перенос в себя и в потомка (`_is_descendant()` — подъём по `parent_id`); удаление категории запрещено при наличии детей/товаров и для корня. Вложенность перечислений проверяется на циклы (`_enumeration_contains_child()` — итеративный DFS по БД).
- **Дерево классификатора** `get_tree()` — три запроса (категории, товары, спецификации join'ом) и сборка вложенного дерева в памяти. Это самое эффективное место в слое.
- **Поиск** `filter_products_by_parameters()` загружает все товары категории со значениями и фильтрует **в памяти Python** по операторам `eq | contains | gte | lte`.

### Ошибки

Единственный тип бизнес-ошибки — `TreeError(ValueError)` с русским текстом. Уникальность проверяется предварительными SELECT'ами (`_category_exists_with_name` и др.), `IntegrityError` не обрабатывается — при гонке два параллельных INSERT'а дадут 500 вместо 400 (TOCTOU).

## Слой API (`src/api/database.py`, ~900 строк)

- Один роутер `/database`, внутри — 10 суб-роутеров по сущностям (categories, products, specifications, measurement-units, parameters, category-parameters, product-parameters, product-search, enumerations, service).
- Эндпоинты тонкие: валидация Pydantic → конверсия payload в dict (в т.ч. `float → Decimal` через `Decimal(str(...))`) → вызов функции db-слоя → `Response(**dict)`.
- Доступ: **все GET публичны, все POST/PATCH/PUT/DELETE требуют роль admin** (`Depends(require_admin)`).
- Маппинг ошибок — `_raise_tree_error()` (`src/api/database.py:103`): 404, если в тексте исключения есть подстрока «не найден», иначе 400. Хрупкая эвристика — см. раздел про рефакторинг.

`src/api/info.py` — `GET /info/ping`. `src/api/auth.py` — самодельный токен `payload.signature` (base64-JSON + HMAC-SHA256): `POST /auth/login`, `GET /auth/me`, зависимости `get_current_user` / `require_admin`. Хранения пользователей в БД нет — только env.

## Pydantic-модели (`src/api/models.py`)

Группы по сущностям. Основная ценность — кросс-полевые `model_validator`'ы, дублирующие CHECK'и БД на входе:

- `SpecificationPayload`: либо только `specification_id`, либо новая спецификация; `value` XOR `enum_value_id`; `unit_id` XOR кастомная единица (оба поля или ни одного);
- `ParameterBaseRequest`: enum-параметр требует `enum_id` и запрещает `unit_id`; `unit_id` только для integer/real;
- `ProductParameterValueRequest` / `ProductParameterFilter`: ровно одно из пяти полей значения; оператор фильтра ∈ {eq, contains, gte, lte};
- `CategoryParameter*`: `min_value ≤ max_value`.

Обратите внимание: на API-границе числа — `float` (включая `price`), в БД — `Numeric/Decimal`; конверсия на границе слоёв.

## Фронтенд (`src/static/`)

Одностраничное приложение без сборки и фреймворков: `index.html` (hero, каталог, витрина с фильтрами, корзина, админка), `styles.css`, `app.js` (~1450 строк). В `app.js` — глобальный `state`, объект `els` с ~60 ссылками на DOM, рендер через `innerHTML`/`createElement`. Токен и корзина — в `localStorage`. Фильтрация и сортировка товаров делаются **на клиенте** по полному загруженному списку; серверный `POST /products/search` фронтенд не использует. Админские формы (CRUD категорий/товаров/параметров/перечислений) видны только при `role === "admin"` — это лишь UI, реальная защита на сервере.

## Тесты и seed-данные

`src/tests/` содержит контрактные тесты на `pytest` и `TestClient` с настоящим PostgreSQL. Они проверяют auth, дерево категорий, товары и канонические спецификации, типизированные параметры и наследование, перечисления и поиск. Перед каждым тестом очищается отдельная БД `mispris_test`; рабочая `LNS` не используется. Архитектура и команда запуска описаны в `src/tests/README.md`, зависимости — в `requirements-dev.txt`.

`test.py` — не автотесты, а seed-скрипт на `requests` с идемпотентными `get_or_create_*` (заполняет единицы, перечисления, категории, параметры, 4 товара). Замечания:

- BASE_URL захардкожен на прод `http://mispris.c3h8o.ru/database` (localhost закомментирован);
- скрипт **не отправляет токен**, а все POST требуют admin — в текущем виде падает с 401.

## Как поддерживать

1. **Локальный запуск:** `cp local_settings_template.py local_settings.py`, заполнить креды, `pip install -r requirements.txt`, `uvicorn src.main:app --reload`. Через Docker: `docker compose up --build` (БД `LNS`, Postgres 16, healthcheck перед стартом API).
2. **Добавление эндпоинта** идёт по существующему конвейеру: модель в `models.py` (с валидаторами) → функция в `db/database.py` (открывает сессию, бросает `TreeError` с понятным текстом) → эндпоинт в `api/database.py` в нужном суб-роутере (GET — публичный, пишущий — с `require_admin`) → при необходимости форма в `app.js`.
3. **Изменение схемы БД** сейчас требует трёх мест: определение `Table`, самописный DDL-патч в `prepare_*_schema()` (он выполняется при каждом старте), при необходимости — data-fix (как `ensure_root_category`/`migrate_legacy_specifications`). Новые патчи пишите идемпотентными (`IF EXISTS`/`IF NOT EXISTS`).
4. **Тексты ошибок** в `TreeError` — часть контракта: от слова «не найден» зависит, вернётся 404 или 400. Переименовывая сообщения, проверяйте `_raise_tree_error`.
5. **Перед продом:** переопределить `ADMIN_PASSWORD`, `USER_PASSWORD`, `AUTH_SECRET`; пароль БД в `docker-compose.yml` не коммитить в открытом виде.

## Известные проблемы и план рефакторинга

В порядке убывания выгоды:

1. **Разбить монолит `src/db/database.py`** (2900 строк, 8 сущностей) на пакет `src/db/`: `schema.py` (таблицы), `session.py` (engine/фабрика), `categories.py`, `products.py`, `parameters.py`, `enumerations.py`, `specifications.py`, `tree.py`. Публичные имена реэкспортировать через `src/db/__init__.py` — API-слой менять не придётся.
2. **Завести Alembic.** Сейчас схема описана дважды (Table + DDL-патчи) и может разъехаться; патчи раздуваются при каждом изменении. Первый шаг — сгенерировать baseline-миграцию из текущей схемы и удалить `prepare_*_schema`.
3. **Типизированные исключения.** Заменить `TreeError` + эвристику по подстроке на иерархию (`NotFoundError`, `ConflictError`, `ValidationError`) и маппить по типу в одном exception handler'е FastAPI. Это снимет хрупкость `_raise_tree_error` и пункт 4 из «как поддерживать».
4. **Спустить фильтрацию в SQL.** `filter_products_by_parameters()` фильтрует в памяти, `list_products_by_category_with_parameters()` делает N+1 (`get_product` + `list_product_parameter_values` на товар, каждый — со своей сессией). Фильтры выражаются через `EXISTS` по `product_parameter_values`; заодно фронтенд сможет использовать серверный поиск вместо клиентской фильтрации полного списка.
5. **Пагинация** на всех list-эндпоинтах и `/tree` (`limit/offset` или cursor) — сейчас всё отдаётся целиком.
6. **Обработка гонок.** Обернуть INSERT'ы в перехват `IntegrityError` → `ConflictError` (это надёжнее, чем SELECT-before-INSERT), добавить индексы на FK и `lower(name)` для проверок уникальности.
7. **Убрать мёртвый код:** `get_db_session()`, `src/db/main.py` (дубль `src/main.py` без статики), артефакты старых схем (`enumeration_children`, `specifications.product_id` — остались только в миграционных патчах).
8. **Мелочи:** булевы `is_required/is_inherited` перевести с Integer 0/1 на `Boolean`; `price` на API-границе заменить с `float` на `Decimal`; в `test.py` добавить логин и конфигурируемый BASE_URL, а лучше переписать seed на прямые вызовы db-слоя и отдельно завести pytest с TestClient.
9. **Безопасность auth** (если проект вырастет из учебного): перенести пользователей в БД с хэшированием паролей, токен заменить на стандартный JWT, рассмотреть хранение токена в httpOnly-cookie вместо localStorage.
