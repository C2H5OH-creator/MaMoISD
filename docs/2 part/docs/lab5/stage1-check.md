# Этап 1: контракт BOM и проверка

Документ фиксирует срез ревизии 0006. После реализации этапа 2 текущая ревизия —
0007; актуальные маршруты и порядок проверки приведены в [проверке этапа 2](stage2-check.md).

Реализация подготовлена к приёмке. Полный набор в изолированном Docker-окружении:
186 passed (PostgreSQL 16, Python 3.12). Успешны миграции и alembic check; отдельно
проверены синтаксис Python и конфигурация Compose. Перенос с 0005 проверен на
заполненной тестовой БД. Проверка на копии вашей существующей БД остаётся отдельным
пунктом приёмки. Не применяйте миграцию к рабочей БД для проверки.

## Контракт

- `products.product_kind`: material/part/component/assembly/complex/service, default component.
- Версия: product_id, уникальный version_number в пределах изделия, draft/approved,
  created_at, approved_at, необязательный base_version_id. Draft не имеет даты
  утверждения, approved обязан её иметь. Существующие товары не получают версии автоматически.
- Позиция: parent_version_id, component_version_id, quantity, for_quantity (default 1),
  unit_id, position (default 0), is_base (default false). Оба количества строго > 0,
  Numeric(18,6); норма равна quantity / for_quantity. Порядок >= 0 и уникален в версии;
  при нескольких позициях нужно указывать разные position. Компонент также уникален в версии.
- `is_base` отмечает происхождение из копии базового состава. Модификация хранит полный
  снимок; базовые позиции не добавляются повторно при расчёте.
- История: product_version_id, непустые description/reason, created_at и operations.
  Операции: `add` с `after`, `remove` с `before`, `replace` и `change_quantity`
  с `before` и `after`. Снимок содержит все поля позиции кроме id и parent_version_id.
  Количества в JSON передаются десятичными строками. Pydantic запрещает неизвестные
  операции, пустой список и пробельные тексты. БД проверяет JSONB-массив и непустые тексты.
- Миграция создаёт «Часы»/«ч», если сокращения `ч` нет. Существующий час сохраняется.
  Конфликт полного названия с другой единицей останавливает миграцию без потери данных.
  При downgrade до 0005 час сохраняется, таблицы BOM и история удаляются.

Маршруты BOM, циклы, блокировка записей, утверждение и неизменяемость версий,
автоматическая история и расчёты реализуются на следующих этапах.

## Автоматическая проверка

Из корня репозитория:

```bash
docker compose -f docker-compose.test.yml build tests
docker compose -f docker-compose.test.yml run --rm tests
```

Окружение использует отдельный проект mispris-tests и PostgreSQL в tmpfs.
Миграционные тесты создают временные БД с суффиксом `_test`.
Проверяются чистая установка, перенос с 0005, сохранение товаров и значений параметров,
повторный upgrade с заполненными BOM и историей, alembic check, ограничения количества,
downgrade и повторный upgrade. Контрактные тесты проверяют создание/редактирование
вида изделия через API и сохранение вида при PATCH без этого поля.

Без PostgreSQL, при установленных requirements-dev.txt:

```bash
.venv/bin/python -m pytest -q src/tests/test_bom_schemas.py
.venv/bin/python -m compileall -q src migrations settings.py tests/mock.py
docker compose -f docker-compose.test.yml config --quiet
```

## Проверка вручную

На отдельной копии БД ревизии 0005 сохраните выгрузку данных, выполните
`alembic upgrade head` и `alembic check`. Проверьте ревизию 0006, сохранность товаров,
значений параметров и появление единицы `ч`. Повторите upgrade и сравните данные.
После запуска приложения проверьте `/info/ping`, `/database/tree`, Swagger.
Под admin создайте товар с `product_kind: "assembly"`, затем измените его без передачи
product_kind: вид должен сохраниться. Неизвестный вид и null должны давать 422.
Запись без токена должна возвращать 401, с обычным пользователем — 403.

Если в сети Docker не работает DNS, образ можно собрать через сеть хоста:

```bash
docker build --network host -f Dockerfile.test -t mispris-tests-tests .
docker compose -f docker-compose.test.yml run --rm tests
```
