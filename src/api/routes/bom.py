from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status

from src.api.auth import require_admin
from src.api.schemas.common import NumericValue
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    BomCalculateRequest, BomCalculateResponse, ProductChangeResponse, RegisterChangeRequest,
    ModificationCreateRequest, ModificationCreateResponse,
    BomChangeReasonRequest, BomItemCreateRequest, BomItemResponse, BomItemUpdateRequest, BomTreeItemResponse,
    MessageResponse, ProductVersionCreateRequest, ProductVersionResponse, SpecificationChangeResponse,
)
from src.db import TreeError
from src.db.bom_calculation import calculate_bom
from src.db.modifications import create_modification
from src.db.bom import (
    create_bom_item, create_product_version, delete_bom_item, find_bom, get_product_version,
    approve_product_version, create_draft_from_version, list_product_changes, register_change,
    list_bom_items, list_product_versions, list_specification_changes, update_bom_item,
)

bom_router = APIRouter(tags=["database-bom"])


@bom_router.post("/product-versions", response_model=ProductVersionResponse,
                 status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                 summary="Создать черновую версию с начальным составом")
async def create_version_endpoint(payload: ProductVersionCreateRequest) -> dict[str, object]:
    try:
        return await create_product_version(
            product_id=payload.product_id, base_version_id=payload.base_version_id,
            items=[item.model_dump() for item in payload.items], reason=payload.reason,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.get("/products/{product_id}/versions", response_model=list[ProductVersionResponse],
                summary="Получить версии изделия")
async def list_versions_endpoint(product_id: int) -> list[dict[str, object]]:
    try:
        return await list_product_versions(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.get("/product-versions/{version_id}", response_model=ProductVersionResponse,
                summary="Получить версию изделия")
async def get_version_endpoint(version_id: int) -> dict[str, object]:
    try:
        return await get_product_version(version_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.get("/product-versions/{version_id}/items", response_model=list[BomItemResponse],
                summary="Получить прямой состав версии")
async def list_items_endpoint(version_id: int) -> list[dict[str, object]]:
    try:
        return await list_bom_items(version_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.get("/product-versions/{version_id}/changes", response_model=list[SpecificationChangeResponse],
                summary="Получить историю состава версии")
async def list_changes_endpoint(version_id: int) -> list[dict[str, object]]:
    try:
        return await list_specification_changes(version_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.post("/bom-items", response_model=BomItemResponse, status_code=status.HTTP_201_CREATED,
                 dependencies=[Depends(require_admin)], summary="Добавить позицию состава")
async def create_item_endpoint(payload: BomItemCreateRequest) -> dict[str, object]:
    try:
        return await create_bom_item(
            parent_version_id=payload.parent_version_id, reason=payload.reason,
            item=payload.model_dump(exclude={"parent_version_id", "reason"}),
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.patch("/bom-items/{item_id}", response_model=BomItemResponse,
                  dependencies=[Depends(require_admin)], summary="Изменить позицию состава")
async def update_item_endpoint(item_id: int, payload: BomItemUpdateRequest) -> dict[str, object]:
    try:
        return await update_bom_item(item_id, reason=payload.reason,
                                     item=payload.model_dump(exclude={"reason"}))
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.delete("/bom-items/{item_id}", response_model=MessageResponse,
                   dependencies=[Depends(require_admin)], summary="Удалить позицию состава с записью причины")
async def delete_item_endpoint(item_id: int, payload: BomChangeReasonRequest) -> MessageResponse:
    try:
        await delete_bom_item(item_id, reason=payload.reason)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Позиция спецификации id={item_id} удалена")


@bom_router.get("/products/{product_id}/bom", response_model=list[BomTreeItemResponse],
                summary="Получить полный состав изделия на заданное количество выпуска")
async def find_bom_endpoint(
    product_id: int, version_id: int | None = Query(default=None, gt=0),
    # Ограничения Decimal задаём явно и для query-параметра.
    production_quantity: NumericValue = Query(
        default=Decimal("1"), gt=0, max_digits=18, decimal_places=6, allow_inf_nan=False,
    ),
) -> list[dict[str, object]]:
    try:
        return await find_bom(product_id, version_id=version_id, production_quantity=production_quantity)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.post("/products/{product_id}/bom/calculate", response_model=BomCalculateResponse,
                 summary="Рассчитать сводные нормы и стоимость состава")
async def calculate_bom_endpoint(product_id: int, payload: BomCalculateRequest) -> dict[str, object]:
    try:
        return await calculate_bom(product_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.post("/product-versions/{version_id}/draft", response_model=ProductVersionResponse,
                 status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                 summary="Создать черновик на основе утверждённой версии")
async def clone_version_endpoint(version_id: int, payload: BomChangeReasonRequest) -> dict[str, object]:
    try:
        return await create_draft_from_version(version_id, reason=payload.reason)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.post("/product-versions/{version_id}/approve", response_model=ProductVersionResponse,
                 dependencies=[Depends(require_admin)], summary="Утвердить версию и зафиксировать снимок")
async def approve_version_endpoint(version_id: int, payload: BomChangeReasonRequest) -> dict[str, object]:
    try:
        return await approve_product_version(version_id, reason=payload.reason)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.post("/product-versions/{version_id}/changes", response_model=SpecificationChangeResponse,
                 status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                 summary="Зарегистрировать примечание к версии")
async def register_change_endpoint(version_id: int, payload: RegisterChangeRequest) -> dict[str, object]:
    try:
        return await register_change(version_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.get("/products/{product_id}/changes", response_model=list[ProductChangeResponse],
                summary="Получить историю всех версий изделия")
async def product_changes_endpoint(product_id: int) -> list[dict[str, object]]:
    try:
        return await list_product_changes(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@bom_router.post("/product-versions/{base_version_id}/modifications", response_model=ModificationCreateResponse,
                 status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                 summary="Создать отдельное изделие-модификацию с копией базового состава")
async def create_modification_endpoint(base_version_id: int, payload: ModificationCreateRequest) -> dict[str, object]:
    try:
        return await create_modification(base_version_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)
