# Рефакторинг структуры проекта

**Статус: структурный этап выполнен.** Монолитные файлы разнесены на модули по сущностям без изменения HTTP API, схемы БД и поведения интерфейса. Изменения логики — Alembic, типизированные исключения, SQL-фильтрация, пагинация и индексы — в этот этап не входили.

## Принципы разбиения

- один модуль отвечает за одну сущность или инфраструктурную задачу;
- публичные имена реэкспортируются через `__init__.py`;
- общие приватные хелперы вынесены отдельно, специфичные остались в модуле сущности;
- код переносился без попутных изменений SQL, текстов ошибок и имён функций;
- старые точки импорта сохранены тонкими прослойками совместимости.

## Фактическая структура

```text
src/
├── main.py
├── api/
│   ├── __init__.py
│   ├── auth.py
│   ├── info.py
│   ├── errors.py               # _raise_tree_error, _to_decimal, _specs_payload
│   ├── models.py               # совместимый реэкспорт из schemas
│   ├── database.py             # совместимый реэкспорт router из routes
│   ├── schemas/
│   │   ├── __init__.py         # публичный набор Pydantic-моделей
│   │   ├── common.py
│   │   ├── categories.py
│   │   ├── category_parameters.py
│   │   ├── products.py
│   │   ├── specifications.py
│   │   ├── measurement_units.py
│   │   ├── parameters.py
│   │   ├── product_parameters.py
│   │   └── enumerations.py
│   └── routes/
│       ├── __init__.py         # router(prefix="/database"), include_router
│       ├── service.py          # /info, /tables/create, /tree
│       ├── categories.py
│       ├── category_parameters.py
│       ├── products.py
│       ├── product_parameters.py
│       ├── product_search.py
│       ├── specifications.py
│       ├── measurement_units.py
│       ├── parameters.py
│       └── enumerations.py
├── db/
│   ├── __init__.py             # публичный API слоя БД
│   ├── database.py             # совместимый реэкспорт из src.db
│   ├── engine.py               # креды, URL, engine, session factory, создание БД
│   ├── schema.py               # MetaData и 10 таблиц SQLAlchemy Core
│   ├── bootstrap.py            # create_tables, DDL-патчи, root и legacy-миграция
│   ├── errors.py               # TreeError
│   ├── helpers.py              # общие row/dict-хелперы и валидация
│   ├── categories.py
│   ├── category_parameters.py
│   ├── products.py
│   ├── product_parameters.py
│   ├── product_search.py
│   ├── specifications.py
│   ├── measurement_units.py
│   ├── parameters.py
│   ├── enumerations.py
│   └── tree.py
└── static/
    ├── index.html              # подключает /static/js/main.js как ES-модуль
    ├── styles.css
    └── js/
        ├── state.js            # state, els, auth и корзина в localStorage
        ├── api.js              # fetch-обёртки и auth-заголовки
        ├── utils.js            # общие UI-хелперы и getCartQuantity
        ├── data.js             # загрузка и обновление данных
        ├── catalog.js          # категории, витрина, фильтры и сортировка
        ├── cart.js             # корзина
        ├── admin.js            # административные формы
        ├── auth.js             # вход, выход и проверка токена
        └── main.js             # инициализация и обработчики верхнего уровня
```

`src/api/models.py`, `src/api/database.py` и `src/db/database.py` не являются новыми бизнес-модулями: они лишь сохраняют прежние пути импорта. Основной код находится в `schemas/`, `routes/` и сущностных модулях `src/db/`.

Старый `src/static/app.js` и дублирующий `src/db/main.py` удалены. Неиспользуемый `get_db_session()` не переносился. Во frontend-модулях нет циклических импортов; `data.js` связывает загрузку данных с представлениями, а общий `getCartQuantity` находится в `utils.js`.

## Результаты проверок

- `python -m compileall -q src settings.py test.py` — успешно.
- `pytest -q src/tests` — **67 passed**; тесты используют отдельную PostgreSQL-базу `mispris_test`.
- Канонический список HTTP-маршрутов `path/methods/name` до и после разбиения совпал: **49 маршрутов**, SHA256 `e8d1423675a3582327cbb4025201fa82f1411d55527617e6606ac8ad549fddd3`.
- Все 9 JavaScript-файлов прошли проверку синтаксиса Node и линковку как ES-модули; набор из 73 функций соответствует исходному `app.js`.
- `/` и все 9 модулей возвращаются через HTTP с кодом 200 и содержимым, совпадающим с файлами.
- Headless Chromium через DevTools Protocol успешно выполнил smoke-сценарий: начальный рендер, применение и сброс фильтра, работа с корзиной, вход администратора, создание категории и товара со спецификацией через формы, сохранение корзины после обновления данных и выход. Ошибок runtime/console не обнаружено.

## Дальнейшие этапы

Структурное разбиение не отменяет оставшиеся задачи из `problems.md`: нормальные миграции вместо DDL-патчей, типизированные ошибки, обработку гонок, SQL-фильтрацию, устранение N+1, пагинацию, индексы и усиление безопасности. Их следует выполнять отдельными изменениями с прогоном контрактных тестов.

## Подготовка к лабораторной №5: этап 1, 6 ноября 2026 года

Добавлено самостоятельное тестовое Docker-окружение на Python 3.12 и PostgreSQL 16 без рабочего тома и локальной конфигурации. Исходные 67 контрактных тестов прошли; две дополнительные проверки фиксируют независимость скопированных настроек и повторное копирование без перезаписи. Итог — **69 passed**, одно предупреждение зависимости Starlette/AnyIO.

Инспекция изолированной БД подтвердила состав 10 таблиц, SQL-типы и nullable текущей модели. Успешно проверены синтаксис Python 3.12, обе Compose-конфигурации, HTTP API и статические файлы, авторизация и сохранность тестовых данных после перезапуска Uvicorn. Код приложения и схема не изменены. Рабочая БД и браузерные сценарии не проверялись.

Подробности, целевые правила копирования и границы исходной проверки: [docs/refactoring-baseline.md](docs/refactoring-baseline.md). План: [TODO.md](TODO.md). Коммиты делает пользователь.
