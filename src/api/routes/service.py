from fastapi import APIRouter, Depends

from src.api.auth import require_admin
from src.api.schemas import DatabaseInfoResponse, MessageResponse
from src.db import create_tables, get_database_summary, get_postgres_creds, get_tree

service_router = APIRouter(tags=["database-service"])


@service_router.get(
    "/info",
    response_model=DatabaseInfoResponse,
    summary="Информация о БД",
)
async def get_database_info() -> DatabaseInfoResponse:
    creds = get_postgres_creds()
    summary = await get_database_summary()
    return DatabaseInfoResponse(
        status="ok",
        database=creds["database"],
        host=creds["host"],
        port=creds["port"],
        root_category_id=summary["root_category_id"],
        categories_count=summary["categories_count"],
        products_count=summary["products_count"],
        specifications_count=summary["specifications_count"],
    )


@service_router.post(
    "/tables/create",
    response_model=MessageResponse,
    dependencies=[Depends(require_admin)],
    summary="Создать таблицы БД",
    description="Создает фиксированную схему: categories, products, specifications, measurement_units, enumerations.",
)
async def create_tables_endpoint() -> MessageResponse:
    await create_tables()
    return MessageResponse(
        message="Таблицы categories, products, specifications, measurement_units, enumerations и enumeration_values готовы"
    )


@service_router.get(
    "/tree",
    summary="Получить дерево классификатора",
    description="Возвращает корень, все категории и конечные комплектующие целиком.",
)
async def get_tree_endpoint() -> dict[str, object]:
    return await get_tree()
