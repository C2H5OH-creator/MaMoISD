# МиСПрИС API

REST API для классификатора комплектующих ПК и серверов на `FastAPI` и `PostgreSQL`.

Для передачи следующей команде: [что изменено при подготовке к лабораторной №5, текущие правила и оставшиеся работы](docs/developer-handoff.md).

Основа для лабораторной №5 подготовлена: [результаты проверок](docs/readiness.md), [границы и проект следующего расширения BOM](docs/lab5-foundation.md).

## Что реализовано

- хранение дерева категорий в таблице `categories`;
- хранение конечных комплектующих в таблице `products`;
- хранение типизированных характеристик через `parameters`, `category_parameters` и `product_parameter_values`;
- хранение справочника единиц измерения в таблице `measurement_units`;
- хранение классификаторов в таблице `enumerations`;
- хранение значений классификаторов в таблице `enumeration_values`;
- назначение параметров категориям с обязательностью, порядком и числовыми ограничениями;
- создание, изменение, удаление и перемещение категорий;
- создание и редактирование товаров вместе с типизированными значениями;
- создание, изменение, удаление перечислений и их значений;
- добавление одних перечислений внутрь других перечислений;
- получение полного дерева классификатора через API;
- редактирование типизированных характеристик в UI и через отдельные маршруты значений;
- Swagger UI для тестирования запросов.

## Лабораторная №5: этап 1

Основа данных добавлена в ревизии `0006`; текущая ревизия — `0007`. Добавлены вид изделия `product_kind`, таблицы версий,
позиций BOM и истории, а также единица «Часы» (`ч`). Все существующие товары
получают вид `component`; товары и типизированные характеристики сохраняются.
Если единица с сокращением `ч` уже существует, миграция использует её без изменения.
Конфликт названия «Часы» с другим сокращением требует исправления справочника до миграции.
При downgrade до `0005` единица остаётся, новые таблицы удаляются вместе с их данными.

POST `/database/products` принимает `product_kind`: `material`, `part`, `component`,
`assembly`, `complex`, `service` (по умолчанию `component`). PATCH товара может изменить
вид; отсутствие поля сохраняет прежнее значение, `null` запрещён. Вид возвращается
в карточке, списках, поиске и дереве. В форме товара можно выбрать вид изделия.

Контракты версий, позиций и истории определены в `src/api/schemas/bom.py`.
API редактирования BOM реализован на этапе 2. Полный обход состава реализован на этапе 3; сводные нормы реализованы на этапе 4; утверждение версий относится к этапу 6.
[Контракт и проверка этапа 1](docs/2%20part/docs/lab5/stage1-check.md).

## Лабораторная №5: этап 2

После `alembic upgrade head` доступны следующие маршруты (пути относительно `/database`):

| Метод | Путь | Действие |
|---|---|---|
| POST | `/product-versions` | Создать черновую версию, при необходимости с `items` |
| GET | `/products/{product_id}/versions` | Список версий изделия |
| GET | `/product-versions/{version_id}` | Метаданные версии |
| GET | `/product-versions/{version_id}/items` | Прямой состав, по порядку позиций |
| GET | `/product-versions/{version_id}/changes` | История состава |
| POST | `/bom-items` | Добавить позицию |
| PATCH | `/bom-items/{item_id}` | Заменить поля позиции |
| DELETE | `/bom-items/{item_id}` | Удалить позицию |

Чтение публичное, запись требует Bearer-токен администратора. Все изменения требуют
непустую `reason`. DELETE принимает JSON-тело `{"reason":"Причина удаления"}`.
PATCH позиции передаёт `component_version_id`, `quantity`, `unit_id`, `reason`;
`for_quantity`, `position`, `is_base` при пропуске принимают значения 1, 0, false.
Это замена полей позиции, а не частичный PATCH. У каждой позиции должен быть свой position.

Пример создания версии с начальным составом:

```json
{
  "product_id": 1,
  "reason": "Начальная спецификация",
  "items": [
    {"component_version_id": 2, "quantity": "2", "for_quantity": "1", "unit_id": 1, "position": 10}
  ]
}
```

Идентификаторы в примере должны соответствовать существующим изделиям, версиям и единицам.
Номера версий назначаются автоматически в пределах изделия. При ошибке позиции или
цикле откатываются версия, все позиции и история. Пустой черновик не создаёт запись
истории: состава ещё нет. Самовключение и повторение изделия на пути, в том числе
через другие версии, запрещены. Один компонент нельзя включить дважды в одного
родителя; повторение на разных независимых ветвях разрешено. Утверждённые версии и
их прямой состав защищены от изменения и удаления, в том числе через SQL.
`base_version_id` и `is_base=true` пока недоступны для ручной записи: создание
модификаций будет реализовано отдельно.

Миграция `0007` устанавливает триггеры без изменения таблиц и данных. Некорректный
существующий граф отклоняется с откатом миграции. При downgrade до `0006` данные
сохраняются, новая защита снимается. [Проверка этапа 2](docs/2%20part/docs/lab5/stage2-check.md).

## Лабораторная №5: этап 3 — FIND_BOM

Публичный `GET /database/products/{product_id}/bom` возвращает полный состав на одну
единицу изделия (либо на `production_quantity` из query). Необязательный `?version_id=123` выбирает конкретную версию этого
изделия. Без параметра выбирается последняя утверждённая версия, а если её нет —
последний черновик. Существующее изделие без версии или с пустым составом возвращает
`[]`; отсутствующее изделие, версия или версия другого изделия — 404.

Ответ — плоский список в порядке обхода дерева: родитель перед потомками, соседи
по position и id. Каждая строка содержит поля позиции, root_version_id, level (от 1),
path (ID позиций), version_path (корень и версии компонентов), product, unit,
calculated_quantity, unit_price, line_cost, is_leaf. Общий компонент появляется в
каждом пути; строки не объединяются. Поле product.designation — техническое
обозначение `PRD-<id>`, вычисляемое из ID товара. Отдельного пользовательского поля
обозначения товара в текущей схеме нет.

Количество равно произведению quantity / for_quantity вдоль пути. У листа unit_price
берётся из текущей цены каталога; у узла со своим составом — из стоимости его листьев
на единицу узла. line_cost учитывает количество этого вхождения. Суммировать стоимость
всех строк нельзя: промежуточные узлы уже включают своих потомков. Для стоимости
полного состава можно сложить line_cost только листьев. Все десятичные поля — строки,
вычисления выполняются в SQL numeric без float и округления до копеек на этом этапе.
Обход читает полный снимок модификации, не присоединяя её базовый состав повторно.

Схема БД не меняется; текущая ревизия остаётся `0007`.
[Контракт и проверка этапа 3](docs/2%20part/docs/lab5/stage3-check.md).

## Лабораторная №5: этап 4 — CALC_BOM

Публичный `POST /database/products/{product_id}/bom/calculate` выполняет только чтение
и не требует токена. Тело запроса:

```json
{
  "production_quantity": "3",
  "version_id": 123,
  "category_id": 2
}
```

Все поля необязательны: production_quantity по умолчанию 1 (строго положительное),
version_id выбирает конкретную версию, category_id фильтрует категории листовых
компонентов с учётом всех потомков. При пропуске version_id действует тот же выбор,
что у FIND_BOM: последняя approved либо последняя draft. Можно передать `{}`.
Идентификаторы в примере нужно заменить существующими.

Ответ содержит product_id, version_id, production_quantity, category_id, items и
components_cost/services_cost/total_cost. items — листовые компоненты и услуги,
сгруппированные по изделию: product, component_version_ids, unit, quantity, unit_price,
line_cost, is_stock_item. Промежуточные сборки не включаются в сводные нормы или
стоимость повторно. Для services is_stock_item=false; фактическое складское списание
в этом API не выполняется. Итоги относятся к выбранному фильтру, без фильтра — ко всему составу.

Количество — сумма произведений норм вдоль всех путей, умноженная на production_quantity.
Вычисления и суммирование выполняются в PostgreSQL numeric, десятичные поля возвращаются
строками. Стоимость работ включается в общий итог. Разные единицы у одного суммируемого
компонента дают 400; конверсия даже между граммами и килограммами не выполняется.
У разных изделий могут быть разные единицы. Для пустого состава/фильтра items пуст,
итоги равны нулю. Отсутствующее изделие, версия, категория или чужая версия дают 404;
некорректные входные значения — 422. Схема БД остаётся на ревизии `0007`.
[Контракт и проверка этапа 4](docs/2%20part/docs/lab5/stage4-check.md).

## Лабораторная №5: этап 5 — карточка состава

В каталоге название товара и кнопка «Состав и расчёт» открывают карточку изделия.
Она доступна без входа: выбор версии, количество выпуска, дерево компонентов и услуг,
сводные нормы, стоимость комплектующих, работ и общий итог. Кнопка «Пересчитать»
обновляет дерево и нормы через API. Числа форматируются из десятичных строк, без
промежуточного преобразования денежных сумм в JavaScript Number.

Администратору доступны создание пустого черновика, поиск компонента, выбор его
версии и единицы, добавление, замена, изменение нормы и удаление позиции с причиной.
Если у компонента нет версии, её можно создать отдельной кнопкой. Редактируется
прямой состав выбранного черновика; для вложенного узла откройте его собственную
карточку из каталога. Утверждённый состав доступен только для просмотра. Новая версия
пока пустая; копирование и утверждение относятся к этапу 6. Ошибки API показываются
в карточке; при несовместимых единицах дерево остаётся доступным для исправления.

GET `/database/products/{id}/bom` дополнен необязательным `production_quantity`
(Decimal > 0, до 18 цифр и 6 десятичных знаков, по умолчанию 1). Исходные quantity и
for_quantity остаются нормами позиции; calculated_quantity и line_cost относятся к
выбранному выпуску. Миграция не требуется, head остаётся `0007`. Каталожная цена
товара и рассчитанная стоимость состава показываются отдельно; корзина использует
каталожную цену и прежние правила остатка.
[Проверка интерфейса и подготовка отдельного стенда](docs/2%20part/docs/lab5/stage5-check.md).

## Структура БД

Сервис использует одиннадцать прикладных таблиц:

- `product_versions` — версии изделий и ссылка на конкретную базовую версию;
- `bom_items` — позиции состава между версиями;
- `specification_changes` — история изменений с JSONB-операциями;
- `categories`
  хранит категории классификатора и ссылки на родительские категории;
- `products`
  хранит конечные комплектующие;
- `measurement_units`
  хранит единицы измерения: полное название, сокращенное название и описание;
- `parameters`
  хранит метаданные параметров изделий: код, название, тип, единицу измерения или перечисление;
- `category_parameters`
  хранит состав параметров классов изделий, порядок, обязательность и числовые ограничения;
- `product_parameter_values`
  хранит значения параметров конкретных изделий в отдельных полях по типам;
- `enumerations`
  хранит сами классификаторы;
- `enumeration_values`
  хранит конечные значения классификаторов и ссылки на вложенные перечисления.

Служебные таблицы: `alembic_version` хранит ревизию схемы, `catalog_write_guard` сериализует записи каталога. Ревизия `0005` переносит старые характеристики в типизированные параметры и удаляет `specifications` и `product_specifications`.

### ERD-диаграмма

Ниже показаны связи таблиц ревизии `0006`. Ревизия `0005` удалила старую модель характеристик, а `0006` добавила основу BOM.

```mermaid
erDiagram
    products ||--o{ product_versions : "product_id"
    product_versions |o--o{ product_versions : "base_version_id"
    product_versions ||--o{ bom_items : "parent_version_id"
    product_versions ||--o{ bom_items : "component_version_id"
    measurement_units ||--o{ bom_items : "unit_id"
    product_versions ||--o{ specification_changes : "product_version_id"
    categories ||--o{ categories : "parent_id (подкатегории)"
    categories ||--o{ products : "category_id"
    categories ||--o{ category_parameters : "category_id"
    measurement_units |o--o{ categories : "quantity_unit_id"
    parameters ||--o{ category_parameters : "parameter_id"
    products ||--o{ product_parameter_values : "product_id"
    parameters ||--o{ product_parameter_values : "parameter_id"
    enumeration_values |o--o{ product_parameter_values : "enum_value_id"
    enumerations ||--o{ enumeration_values : "enum_id"
    enumerations |o--o{ enumeration_values : "child_enum_id (вложенные)"
    measurement_units |o--o{ parameters : "unit_id"
    enumerations |o--o{ parameters : "enum_id"

    categories {
        int id PK
        string name
        int parent_id FK
        string code "уникальное обозначение"
        int sort_order
        int quantity_unit_id FK
    }
    products {
        int id PK
        string name
        int category_id FK
        numeric price
        string status "draft|active"
        int quantity
        string description
    }
    measurement_units {
        int id PK
        string full_name
        string short_name
        string description
    }
    parameters {
        int id PK
        string code
        string name
        string description
        string parameter_type "integer|real|string|datetime|enum"
        int unit_id FK
        int enum_id FK
    }
    category_parameters {
        int id PK
        int category_id FK
        int parameter_id FK
        int priority
        boolean is_required
        numeric min_value
        numeric max_value
    }
    product_parameter_values {
        int id PK
        int product_id FK
        int parameter_id FK
        numeric val_real
        int val_int
        string val_str
        datetime val_datetime
        int enum_value_id FK
    }
    enumerations {
        int id PK
        string name
        string description
        datetime created_at
        datetime updated_at
    }
    enumeration_values {
        int id PK
        int enum_id FK
        string item_type "value|enum"
        string value
        int child_enum_id FK
        int priority
        string description
    }
```

Ключевые связи:

- `categories.parent_id` — самоссылка, образует дерево категорий;
- `enumeration_values.child_enum_id` — позволяет вкладывать одни перечисления в другие;
- `parameters` ссылается либо на `measurement_units` (числовые типы), либо на `enumerations` (тип enum);
- `product_parameter_values` хранит значение ровно в одной из пяти колонок `val_*` / `enum_value_id`;
- `categories.quantity_unit_id` — базовая единица количества изделий категории; `NULL` означает, что она не задана;
- `category_parameters` хранит самостоятельные назначения; копирование не создаёт действующую связь наследования.

## Запуск

### Через Docker

Для новой БД:

```bash
docker compose up --build
```

Сервис `migrate` применяет Alembic-миграции после готовности PostgreSQL; API запускается после успешной миграции. Сам API схему не изменяет. Для существующей БД без истории Alembic сначала выполните проверяемое подключение по [инструкции](docs/migrations.md#существующая-бд-без-истории-alembic); обычный запуск не будет автоматически менять её структуру.

После запуска будут доступны:

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Локально

Нужна предварительно созданная PostgreSQL-база. Подключение задаётся через `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB` либо `local_settings.py`, созданный из шаблона. При полностью заданном окружении локальный файл не нужен и в Docker-образ не копируется.

Установка зависимостей:

```bash
pip install -r requirements.txt
```

Обновление схемы и запуск:

```bash
alembic upgrade head
uvicorn src.main:app --reload
```

Миграции, первый переход существующей БД и правила изменения схемы: [docs/migrations.md](docs/migrations.md).

## Проверки и подготовка к лабораторной №5

План рефакторинга: [TODO.md](TODO.md). Исходная схема и согласованные правила копирования параметров: [docs/refactoring-baseline.md](docs/refactoring-baseline.md).

Контрактные тесты можно запустить без локального Python и `local_settings.py`, в отдельном Docker-окружении:

```bash
docker compose -f docker-compose.test.yml build tests
docker compose -f docker-compose.test.yml run --rm tests
docker compose -f docker-compose.test.yml down
```

Используются Python 3.12 и PostgreSQL 16. Тестовая БД находится в `tmpfs`, без публикации порта и подключения рабочего тома `pg_data`; при остановке контейнера PostgreSQL её данные исчезают. Этот Compose-файл запускается самостоятельно, без объединения с рабочим. Подробности: [src/tests/README.md](src/tests/README.md).

## Основные эндпоинты

### Служебные

- `GET /info/ping` — проверка доступности API
- `GET /database/info` — краткая информация о БД
- Создание таблиц через HTTP удалено; используйте `alembic upgrade head` перед запуском API.

### Категории

- `GET /database/categories` — получить список категорий
- `GET /database/categories/{category_id}` — получить категорию
- `POST /database/categories` — создать категорию
- `PATCH /database/categories/{category_id}` — изменить метаданные категории
- `PATCH /database/categories/{category_id}/move` — переместить категорию
- `DELETE /database/categories/{category_id}` — удалить категорию

Пример создания категории:

```json
{
  "code": "CPU",
  "name": "Процессоры для ПК",
  "parent_id": 2,
  "sort_order": 10,
  "quantity_unit_id": null
}
```

Если `parent_id` не передан, категория создается под корнем.

`code` обязателен и уникален во всём классификаторе без учёта регистра. `sort_order` задаёт порядок среди потомков; при совпадении используются название и ID. PATCH частичный: пропущенные поля сохраняются, `quantity_unit_id: null` очищает единицу. Обозначение сохраняется при переименовании и перемещении; имя и обозначение корня менять нельзя. Подробности и перенос существующих данных: [docs/classifier.md](docs/classifier.md).

### Товары

- `GET /database/products?limit=24&offset=0&sort=default` — получить страницу товаров
- `GET /database/products/{product_id}` — получить товар
- `POST /database/products` — создать товар
- `PATCH /database/products/{product_id}` — изменить товар
- `PATCH /database/products/{product_id}/status` — активировать с проверкой обязательных параметров или вернуть в черновик
- `PATCH /database/products/{product_id}/move` — переместить товар
- `DELETE /database/products/{product_id}` — удалить товар

Пример создания товара с типизированными характеристиками:

```json
{
  "category_id": 7,
  "name": "AMD Ryzen 7 5700X, AM4, OEM",
  "price": "14990.00",
  "quantity": 7,
  "description": "Процессор для ПК",
  "parameter_values": [
    { "parameter_id": 1, "val_str": "AM4" },
    { "parameter_id": 2, "val_int": 8 }
  ]
}
```

Каждый параметр должен быть назначен категории товара, а значение должно соответствовать его типу. При создании и PATCH основные поля и значения сохраняются в одной транзакции. PATCH товара требует `name`, `price`, `quantity` и заменяет весь набор значений: отсутствующие в списке параметры удаляются, существующие обновляются через upsert. Пропущенный `parameter_values` равнозначен пустому списку; пропущенное `description` очищает описание. Это не частичный PATCH по аналогии с категорией. Для изменения одного значения используйте отдельный PUT параметра. Дубликаты `parameter_id` и неизвестные поля тела товара отклоняются.

Новые изделия имеют `status: "draft"`. Активация (`{"status":"active"}`) требует заполненных обязательных параметров. PostgreSQL проверяет типы, диапазоны, назначение категории, вложенные перечисления и конкурентные изменения. Цена, вещественные значения и границы передаются в ответах десятичными строками; для точных входных значений также используйте строки. Подробности: [docs/integrity.md](docs/integrity.md).

Старый `GET /database/specifications` удалён; поле `specifications` в POST/PATCH товара отклоняется с 422. Перед запуском текущего API ревизия `0005` переносит старые записи в `parameter_values` и удаляет обе старые таблицы. При конфликтах миграция останавливается без автоматического исправления данных.

### Единицы измерения

- `GET /database/measurement-units` — получить список единиц измерения
- `POST /database/measurement-units` — создать единицу измерения
- `GET /database/measurement-units/{unit_id}` — получить единицу измерения
- `PATCH /database/measurement-units/{unit_id}` — изменить единицу измерения
- `DELETE /database/measurement-units/{unit_id}` — удалить единицу измерения

Пример создания единицы измерения:

```json
{
  "full_name": "нанометры",
  "short_name": "нм",
  "description": "Единица измерения длины"
}
```

### Параметры изделий

- `GET /database/parameters` — получить список параметров
- `POST /database/parameters` — создать параметр
- `GET /database/parameters/{parameter_id}` — получить параметр
- `PATCH /database/parameters/{parameter_id}` — изменить параметр
- `DELETE /database/parameters/{parameter_id}` — удалить параметр

Пример числового параметра:

```json
{
  "code": "tech_process",
  "name": "Техпроцесс",
  "description": "Технологический процесс производства",
  "parameter_type": "integer",
  "unit_id": 1,
  "enum_id": null
}
```

Пример параметра-перечисления:

```json
{
  "code": "socket",
  "name": "Сокет",
  "description": "Процессорный разъем",
  "parameter_type": "enum",
  "unit_id": null,
  "enum_id": 1
}
```

### Параметры категорий

- `GET /database/categories/{category_id}/parameters` — получить параметры категории
- `POST /database/categories/{category_id}/parameters` — назначить параметр категории
- `PATCH /database/category-parameters/{category_parameter_id}` — изменить настройки параметра категории
- `DELETE /database/category-parameters/{category_parameter_id}` — удалить параметр из категории
- `POST /database/categories/{category_id}/parameters/copy-from-parent` — скопировать параметры родителя
- `POST /database/categories/{category_id}/parameters/copy-to-descendants` — добавить отсутствующие назначения всем потомкам, ответ `{"copied_count": N}`

Создание подкласса копирует текущие назначения непосредственного родителя. Позднейшее назначение параметра действует только на выбранную категорию. Обе операции копирования сохраняют существующие настройки, а изменения и удаления назначений независимы. `is_inherited` и `source_category_id` удалены; `is_required` хранится как Boolean. В админском интерфейсе доступны обе команды копирования.

Пример назначения числового параметра категории:

```json
{
  "parameter_id": 1,
  "priority": 10,
  "is_required": true,
  "min_value": 1,
  "max_value": 100
}
```

### Значения параметров изделий

- `GET /database/products/{product_id}/parameters` — получить значения параметров изделия
- `PUT /database/products/{product_id}/parameters/{parameter_id}` — записать или обновить значение параметра изделия
- `DELETE /database/products/{product_id}/parameters/{parameter_id}` — удалить значение параметра изделия
- `GET /database/categories/{category_id}/products-with-parameters?limit=24&offset=0&sort=default` — получить страницу изделий категории со значениями параметров
- `POST /database/products/search` — поиск по всему каталогу или выбранной категории
- `POST /database/categories/{category_id}/products/search` — тот же поиск с фиксированной категорией

Пример целочисленного значения:

```json
{
  "val_int": 8
}
```

Пример вещественного значения:

```json
{
  "val_real": "3.5"
}
```

Пример значения-перечисления:

```json
{
  "enum_value_id": 1
}
```

Пример фильтрации по числовому параметру:

```json
{
  "filters": [
    {
      "parameter_id": 2,
      "operator": "gte",
      "val_int": 8
    }
  ]
}
```

Пример фильтрации по перечислению:

```json
{
  "filters": [
    {
      "parameter_id": 1,
      "operator": "eq",
      "enum_value_id": 3
    }
  ]
}
```

При заданном `category_id` выбираются товары только этой категории, без подкатегорий. Без `category_id` поиск охватывает весь каталог. `query` ищет по названию и описанию товара и названию категории; значения характеристик отбираются отдельными типизированными фильтрами.

Все фильтры в списке объединяются через AND. `eq` доступен для всех типов, `contains` — для строк, `gte` и `lte` — для integer, real и datetime. Общий поиск дополнительно принимает `category_id`, `query` (название, описание или категория), `min_price`, `max_price`, `in_stock_only`, `sort`, `limit` и `offset`. Сортировки: `default`, `name-asc`, `price-asc`, `price-desc`, `quantity-desc`; `limit` находится в диапазоне 1–100, `offset` неотрицателен.

Ответ обоих POST-маршрутов поиска и обоих GET-списков имеет единый формат: `items` — только текущая страница, `total` — число всех подходящих изделий, `limit` и `offset` — применённые параметры:

```json
{
  "items": [],
  "total": 0,
  "limit": 24,
  "offset": 0
}
```

Интерфейс использует этот же API и не загружает весь каталог для фильтрации.

Пример ответа `GET /database/products/1/parameters`:

```json
[
  {
    "id": 4,
    "product_id": 1,
    "parameter_id": 2,
    "val_real": "3.500000",
    "val_int": null,
    "val_str": null,
    "val_datetime": null,
    "enum_value_id": null,
    "parameter": {
      "id": 2,
      "code": "tech_process",
      "name": "Техпроцесс",
      "description": null,
      "parameter_type": "real",
      "unit_id": 1,
      "enum_id": null
    }
  }
]
```

Те же значения входят в поле `parameter_values` ответов товара и дерева каталога. В интерфейсе форма товара загружает назначения выбранной категории и показывает подходящий элемент ввода для каждого типа. Числа передаются без промежуточного JavaScript Number для вещественных значений; перечисления ограничены допустимыми конечными значениями, включая вложенные.

### Перечисления

- `GET /database/enumerations` — получить список перечислений
- `POST /database/enumerations` — создать перечисление
- `GET /database/enumerations/{enumeration_id}` — получить перечисление вместе со значениями
- `PATCH /database/enumerations/{enumeration_id}` — изменить перечисление
- `DELETE /database/enumerations/{enumeration_id}` — удалить перечисление
- `GET /database/enumerations/{enumeration_id}/values` — получить значения перечисления
- `POST /database/enumerations/{enumeration_id}/values` — добавить конечное значение или вложенное перечисление
- `PATCH /database/enumeration-values/{value_id}` — изменить элемент перечисления
- `DELETE /database/enumeration-values/{value_id}` — удалить элемент перечисления

Пример создания перечисления:

```json
{
  "name": "Форматы материнских плат",
  "description": "Допустимые форм-факторы материнских плат"
}
```

Пример добавления значения в перечисление:

```json
{
  "item_type": "value",
  "value": "ATX",
  "priority": 10,
  "description": "Стандартный полноразмерный форм-фактор"
}
```

Пример добавления другого перечисления внутрь перечисления:

```json
{
  "item_type": "enum",
  "child_enum_id": 2,
  "priority": 20,
  "description": "Вложенный классификатор совместимых форм-факторов"
}
```

### Дерево классификатора

- `GET /database/tree` — получить все дерево целиком

В ответе возвращаются:

- корневая категория;
- все дочерние категории;
- все товары в соответствующих категориях;
- список типизированных `parameter_values` у каждого товара.

## Бизнес-ограничения

Сервис возвращает ошибку, если:

- указана несуществующая родительская категория;
- создается дублирующаяся категория на одном уровне дерева;
- создается дублирующийся товар в одной категории;
- удаляется несуществующая категория или товар;
- удаляется категория, в которой есть подкатегории или товары;
- категория переносится в саму себя или в собственного потомка;
- товар переносится в категорию, где уже есть товар с таким же именем;
- передан несуществующий `parameter_id` или параметр не назначен категории;
- значение не соответствует типу, диапазону или перечислению параметра;
- в `parameter_values` один параметр передан несколько раз;
- передан несуществующий `enum_value_id`;
- создается перечисление с уже существующим именем;
- создается дублирующееся значение внутри одного перечисления;
- перечисление добавляется внутрь самого себя;
- добавление вложенного перечисления создает цикл.

## Демонстрационные данные

После запуска приложения и применения миграций пустой каталог можно наполнить командой:

```bash
python test.py
```

`test.py` — именно seed-скрипт, а не автотест. Он использует только стандартную библиотеку Python, входит администратором и создаёт 17 категорий, 109 изделий, 48 параметров, 112 конечных значений перечислений и 581 значение характеристик. Набор охватывает основные компоненты ПК и серверов: процессоры, платы, память, накопители, питание, корпуса и охлаждение, а также вентиляторы, термопасту и термопрокладки, SATA/SAS/Ethernet/силовые кабели, винты и стойки, сетевые адаптеры, RAID/HBA, backplane и rack-принадлежности. 107 изделий активируются, два остаются черновиками.

По умолчанию используется `http://127.0.0.1:8000` и учётные данные из `ADMIN_USERNAME`/`ADMIN_PASSWORD` (либо учебные `admin/admin`). Другой адрес и пользователя можно передать явно:

```bash
python test.py --base-url http://127.0.0.1:8000 --username admin --password admin
```

Переменная `DEMO_SEED_BASE_URL` задаёт адрес без аргумента командной строки. Скрипт изменяет выбранную БД: перед запуском проверьте адрес, а для доступа извне используйте HTTPS. Повторный запуск безопасен: существующие единицы, перечисления, категории, параметры, назначения и изделия пропускаются без дублей и перезаписи. Несовместимые существующие параметры останавливают наполнение с диагностикой.

## Полезные файлы проекта

- [src/main.py](src/main.py) — запуск приложения;
- [src/api/routes/__init__.py](src/api/routes/__init__.py) — сборка HTTP-маршрутов `/database`, сущностные роутеры находятся рядом;
- [src/api/schemas/__init__.py](src/api/schemas/__init__.py) — публичный набор Pydantic-моделей, сгруппированных по сущностям;
- [src/db/__init__.py](src/db/__init__.py) — публичный API слоя БД; схема находится в `schema.py`, подключение — в `engine.py`, бизнес-логика — в сущностных модулях;
- [src/static/js/main.js](src/static/js/main.js) — входной ES-модуль интерфейса;
- [architecture.md](architecture.md) — подробное описание архитектуры;
- [src/tests/README.md](src/tests/README.md) — архитектура и запуск контрактных тестов;
- [docs/database_description.md](docs/1%20part/ИИ_текст/database_description.md) — раздел про БД для отчета;
- [docs/server_description.md](docs/1%20part/ИИ_текст/server_description.md) — раздел про серверную часть;
- [docs/conclusion.md](docs/1%20part/ИИ_текст/conclusion.md) — заключение;
- [docs/appendix_a.md](docs/1%20part/ИИ_текст/appendix_a.md) — приложение А.

Файлы `src/api/models.py`, `src/api/database.py` и `src/db/database.py` сохранены как прослойки совместимости со старыми импортами. Новый код следует размещать в пакетах `src/api/schemas/`, `src/api/routes/` и сущностных модулях `src/db/`.

## Подготовка объединения характеристик

Для ревизий `0003` и `0004` до переноса доступен read-only аудит: `python -m src.db.audit_specifications > specification-audit.json`. Он показывает предполагаемый перенос и конфликты, не изменяет БД. Ревизия `0005` повторно проверяет данные, переносит характеристики и удаляет старые таблицы; API и UI используют типизированные параметры. После `0005` аудит старой модели неприменим. [Правила, коды завершения и ограничения](docs/specification-transfer.md).
