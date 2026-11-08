from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas.bom import BomCalculateResponse, BomTreeItemResponse
from src.api.schemas.common import NumericValue
from src.api.schemas.configuration import (
    ConfigurationCalculateRequest, ConfigurationPreviewRequest, ConfigurationTemplateCreateRequest,
    ConfigurationTemplateResponse, ConfigurationVariantCreateRequest, ConfigurationVariantResponse, ConfigurationViewResponse,
)
from src.db import TreeError
from src.db.configuration import (
    create_configuration_template, create_configuration_variant, get_configuration_template, get_configuration_variant,
    list_configuration_templates, list_configuration_variants, preview_configuration, view_configuration_variant,
)

configuration_router = APIRouter(tags=['database-configuration'])


@configuration_router.post(
    '/product-versions/{version_id}/configuration-templates', response_model=ConfigurationTemplateResponse,
    status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
    summary='Создать неизменяемый шаблон конфигурации',
)
async def create_template_endpoint(version_id: int, payload: ConfigurationTemplateCreateRequest) -> dict[str, object]:
    try:
        return await create_configuration_template(version_id, **payload.model_dump(mode='json'))
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.get(
    '/products/{product_id}/configuration-templates', response_model=list[ConfigurationTemplateResponse],
    summary='Получить шаблоны конфигурации изделия',
)
async def list_templates_endpoint(product_id: int, version_id: int | None = Query(default=None, gt=0)) -> list[dict[str, object]]:
    try:
        return await list_configuration_templates(product_id, version_id=version_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.get('/configuration-templates/{template_id}', response_model=ConfigurationTemplateResponse, summary='Получить шаблон конфигурации')
async def get_template_endpoint(template_id: int) -> dict[str, object]:
    try:
        return await get_configuration_template(template_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.post(
    '/configuration-templates/{template_id}/preview', response_model=ConfigurationViewResponse,
    summary='Проверить и рассчитать конфигурацию без записи',
)
async def preview_endpoint(template_id: int, payload: ConfigurationPreviewRequest) -> dict[str, object]:
    try:
        return await preview_configuration(template_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.post(
    '/configuration-templates/{template_id}/variants', response_model=ConfigurationVariantResponse,
    status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
    summary='Сохранить допустимый вариант исполнения',
)
async def create_variant_endpoint(template_id: int, payload: ConfigurationVariantCreateRequest) -> dict[str, object]:
    try:
        variant = await create_configuration_variant(template_id, **payload.model_dump())
        return {key: value for key, value in variant.items() if key != 'snapshot'}
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.get(
    '/configuration-templates/{template_id}/variants', response_model=list[ConfigurationVariantResponse],
    summary='Получить сохранённые варианты шаблона',
)
async def list_variants_endpoint(template_id: int) -> list[dict[str, object]]:
    try:
        return await list_configuration_variants(template_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.get('/configuration-variants/{variant_id}', response_model=ConfigurationVariantResponse, summary='Получить выбранную конфигурацию варианта')
async def get_variant_endpoint(variant_id: int) -> dict[str, object]:
    try:
        variant = await get_configuration_variant(variant_id)
        return {key: value for key, value in variant.items() if key != 'snapshot'}
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.get(
    '/configuration-variants/{variant_id}/bom', response_model=list[BomTreeItemResponse],
    summary='Получить полный состав сохранённого варианта',
)
async def variant_bom_endpoint(
    variant_id: int,
    production_quantity: NumericValue = Query(default=Decimal('1'), gt=0, max_digits=18, decimal_places=6, allow_inf_nan=False),
) -> list[dict[str, object]]:
    try:
        return (await view_configuration_variant(variant_id, production_quantity=production_quantity))['tree']
    except TreeError as exc:
        _raise_tree_error(exc)


@configuration_router.post(
    '/configuration-variants/{variant_id}/calculate', response_model=BomCalculateResponse,
    summary='Рассчитать нормы сохранённого варианта',
)
async def variant_calculate_endpoint(variant_id: int, payload: ConfigurationCalculateRequest) -> dict[str, object]:
    try:
        return (await view_configuration_variant(variant_id, **payload.model_dump()))['calculation']
    except TreeError as exc:
        _raise_tree_error(exc)
