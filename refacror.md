# Предложение по рефакторингу проекта

Цель: разбить монолитные файлы (`src/db/database.py` — 2900 строк, `src/api/database.py` — 900 строк, `src/api/models.py` — 600 строк, `src/static/app.js` — 1450 строк) на маленькие модули по сущностям, не меняя поведение API. Это первый этап — только структура файлов. Изменения логики (Alembic, типизированные исключения, SQL-фильтрация, пагинация) — отдельными этапами после.

Принципы разбиения:

- один модуль — одна сущность;
- публичные имена реэкспортируются через `__init__.py`, чтобы точки входа (`src/main.py`, `src/api/`) менялись минимально;
- приватные хелперы (`_get_*_row`, `_row_to_*_dict`, `_*_exists*`) уходят в общий внутренний модуль или в модуль своей сущности;
- сначала перенос кода как есть, правки — потом.

## Целевая структура

```
src/
├── main.py                     # без изменений (импорты поправить на новые пути)
├── api/
│   ├── __init__.py             # сборка api_router — без изменений
│   ├── info.py                 # без изменений
│   ├── auth.py                 # без изменений (179 строк — нормальный размер)
│   ├── errors.py               # _raise_tree_error, _to_decimal, _specs_payload (общие хелперы api-слоя)
│   ├── schemas/                # ← нынешний models.py
│   │   ├── __init__.py         # реэкспорт всех моделей
│   │   ├── common.py           # MessageResponse, DatabaseInfoResponse
│   │   ├── specifications.py   # SpecificationPayload, SpecificationResponse
│   │   ├── measurement_units.py# MeasurementUnit* (3 класса)
│   │   ├── parameters.py       # Parameter* (4 класса)
│   │   ├── category_parameters.py # CategoryParameter* (3 класса)
│   │   ├── product_parameters.py  # ProductParameterValue*, ProductParameterFilter, ProductParameterSearchRequest, ProductWithParameterValuesResponse
│   │   ├── enumerations.py     # Enumeration*, EnumerationValue* (8 классов)
│   │   ├── categories.py       # Category* (4 класса)
│   │   └── products.py         # Product*, ProductMoveRequest (5 классов)
│   └── routes/                 # ← нынешний api/database.py
│       ├── __init__.py         # router = APIRouter(prefix="/database") + include 10 суб-роутеров
│       ├── service.py          # /info, /tables/create, /tree
│       ├── specifications.py   # GET /specifications
│       ├── measurement_units.py
│       ├── parameters.py
│       ├── category_parameters.py
│       ├── product_parameters.py
│       ├── product_search.py
│       ├── categories.py
│       ├── products.py
│       └── enumerations.py     # включая /enumeration-values
├── db/
│   ├── __init__.py             # реэкспорт публичного API db-слоя
│   ├── engine.py               # get_postgres_creds, build_database_url, get_engine,
│   │                           # get_session_factory, close_engine, create_global_database
│   ├── schema.py               # MetaData + все 10 определений Table (~280 строк)
│   ├── bootstrap.py            # create_tables, ensure_root_category,
│   │                           # prepare_enumerations_schema, prepare_specifications_schema,
│   │                           # migrate_legacy_specifications (DDL-патчи; уйдут после Alembic)
│   ├── errors.py               # TreeError (потом — иерархия NotFound/Conflict/Validation)
│   ├── helpers.py              # _row_to_*_dict, _get_*_row, _validate_numeric_bounds,
│   │                           # _decimal_to_float и прочие общие приватные хелперы
│   ├── categories.py           # CRUD категорий + move/delete + _is_descendant
│   ├── products.py             # CRUD товаров + move
│   ├── specifications.py       # канонизация: _find_canonical_specification_id,
│   │                           # _get_or_create_canonical_specification,
│   │                           # resolve_specification_references, list_specifications
│   ├── measurement_units.py    # CRUD единиц
│   ├── parameters.py           # CRUD параметров + _validate_parameter_references
│   ├── category_parameters.py  # assign/list/update/remove/copy + _list_category_descendant_ids
│   ├── product_parameters.py   # set/list/delete значений + _validate_product_parameter_value
│   ├── product_search.py       # list_products_by_category_with_parameters,
│   │                           # filter_products_by_parameters, _product_matches_parameter_filter
│   ├── enumerations.py         # CRUD перечислений и значений + _enumeration_contains_child
│   └── tree.py                 # get_tree, get_database_summary
└── static/
    ├── index.html
    ├── styles.css
    └── js/                     # ← нынешний app.js
        ├── api.js              # fetchJson/requestJson/submitJson, getAuthHeaders
        ├── state.js            # state, els, localStorage (auth, корзина)
        ├── auth.js             # логин/логаут, проверка токена
        ├── catalog.js          # категории, витрина, фильтры/сортировка
        ├── cart.js             # корзина
        ├── admin.js            # админские формы (категории/товары/параметры/перечисления)
        └── main.js             # инициализация, подключение как <script type="module">
```

## Разнесение `src/db/database.py` по файлам

| Функции (нынешние строки) | Куда |
|---|---|
| `get_postgres_creds`, `build_database_url`, `get_engine`, `get_session_factory`, `close_engine`, `create_global_database` (310–389) | `db/engine.py` |
| `get_db_session` (351) | удалить — нигде не используется |
| 10 определений `Table` (40–305) | `db/schema.py` |
| `TreeError` (306) | `db/errors.py` |
| `create_tables`, `prepare_enumerations_schema`, `prepare_specifications_schema`, `migrate_legacy_specifications`, `ensure_root_category` (390–410, 542–829, 1258–1305) | `db/bootstrap.py` |
| `_row_to_*_dict` ×8, `_decimal_to_float`, `_get_*_row` ×8, `_validate_numeric_bounds` (411–541, 830–1014) | `db/helpers.py` |
| `_*_exists*` хелперы (903–1061) | в модуль своей сущности (categories/products/...) |
| `_enumeration_contains_child` (1062) | `db/enumerations.py` |
| `_find_canonical_specification_id`, `_get_or_create_canonical_specification`, `resolve_specification_references`, `list_specifications` (1094–1257, 2794) | `db/specifications.py` |
| CRUD measurement units (1306–1419) | `db/measurement_units.py` |
| CRUD parameters + `_validate_parameter_references` (1420–1575) | `db/parameters.py` |
| `assign/list/update/remove/copy_category_parameters`, `_list_category_descendant_ids` (1576–1789) | `db/category_parameters.py` |
| `set/list/delete_product_parameter_value`, `_validate_product_parameter_value`, `_count_parameter_value_fields` (1790–1997) | `db/product_parameters.py` |
| `list_products_by_category_with_parameters`, `filter_products_by_parameters`, `_product_matches_parameter_filter` (1998–2109) | `db/product_search.py` |
| CRUD enumerations и значений (2126–2439) | `db/enumerations.py` |
| CRUD categories + `_is_descendant` (2110–2125, 2440–2600) | `db/categories.py` |
| CRUD products + move (2601–2778) | `db/products.py` |
| `get_database_summary`, `get_tree` (2779–2907) | `db/tree.py` |

Зависимости между модулями односторонние: `schema`/`engine`/`errors`/`helpers` — базовые; сущностные модули импортируют их и друг друга по минимуму (`products` → `specifications`, `category_parameters` → `categories` и т.п.). `src/db/main.py` — удалить (дубль `src/main.py` без статики).

## Разнесение `src/api/database.py` по файлам

Каждый суб-роутер (их уже 10, они обозначены в коде) становится отдельным файлом в `src/api/routes/` — по совпадающим именам с db-модулями, плюс `service.py`. Общее (`_raise_tree_error`, `_to_decimal`, `_specs_payload`) — в `src/api/errors.py`. `__init__.py` собирает общий `router` с префиксом `/database`.

## Разнесение `src/api/models.py` по файлам

Директория `src/api/schemas/` по таблице выше: 8 файлов по группам сущностей + `common.py`. Импорты в роутерах — из пакета (`from src.api.schemas import ...`), чтобы `__init__.py` с реэкспортом скрывал внутреннее дробление.

## Разнесение `src/static/app.js`

ES-модули без сборки (`<script type="module" src="/static/js/main.js">`): `api.js` (все fetch-обёртки), `state.js` (state/els/localStorage), дальше по экранам — `auth.js`, `catalog.js`, `cart.js`, `admin.js`. Админку, если она разрастётся, можно потом дробить дальше на форму на файл.

## Порядок работ

1. Поднять текущее состояние и зафиксировать контракт: прогнать seed/`test.py` (предварительно починив в нём логин), сохранить ответы ключевых эндпоинтов как эталон для сравнения «до/после».
2. `src/api/models.py` → `src/api/schemas/` — самый безопасный шаг (только классы, нет логики).
3. `src/db/database.py` → пакет `src/db/`: сначала `engine.py`/`schema.py`/`errors.py`/`helpers.py`, потом сущностные модули, последним — `bootstrap.py`. После каждого переноса — прогон эталона.
4. `src/api/database.py` → `src/api/routes/`.
5. `app.js` → `static/js/`, проверить фронт вручную по основным сценариям.
6. Удалить мёртвый код: `get_db_session`, `src/db/main.py`.
7. Обновить `README.md` (раздел «Полезные файлы проекта») и `архитектура.md` под новую структуру.

Правило на весь этап: не трогать логику, SQL, тексты ошибок и имена — только перенос. Любые «попутные улучшения» выносить в следующие этапы (Alembic, исключения, SQL-фильтрация, пагинация, индексы), иначе регрессии будет не отловить.
