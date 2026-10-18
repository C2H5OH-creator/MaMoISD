from fastapi import APIRouter

from src.api.schemas import SpecificationResponse
from src.db import list_specifications

specifications_router = APIRouter(tags=["database-specifications"])


@specifications_router.get(
    "/specifications",
    response_model=list[SpecificationResponse],
    summary="Справочник спецификаций",
    description="Возвращает уникальные спецификации, которые можно переиспользовать по id.",
)
async def list_specifications_endpoint() -> list[SpecificationResponse]:
    specifications = await list_specifications()
    return [SpecificationResponse(**specification) for specification in specifications]
