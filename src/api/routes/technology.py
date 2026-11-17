"""Маршрутная технология: справочники, маршруты изделий, типовые техпроцессы, расчёты.

Запись — только для admin; чтение и расчёты публичны (по образцу CALC_BOM лабы 5).
"""
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status

from src.api.auth import require_admin
from src.api.errors import _raise_tree_error
from src.api.schemas import (
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    GrcCreateRequest,
    GrcResponse,
    GrcUpdateRequest,
    MessageResponse,
    OperationClassCreateRequest,
    OperationClassResponse,
    OperationClassUpdateRequest,
    OperationInputCreateRequest,
    OperationInputResponse,
    OperationMaterialsResponse,
    OperationResourceCreateRequest,
    OperationResourceResponse,
    ProductCostingResponse,
    ProductLaborResponse,
    ProductMaterialsResponse,
    ProductResponse,
    ProductTypicalProcessRequest,
    ProfessionCreateRequest,
    ProfessionRateResponse,
    ProfessionRateSetRequest,
    ProfessionResponse,
    ProfessionUpdateRequest,
    RouteOperationCreateRequest,
    RouteOperationResponse,
    RouteOperationUpdateRequest,
    TechnologyCalculationRequest,
    TechnologyRouteResponse,
    TypicalProcessCreateRequest,
    TypicalProcessOperationCreateRequest,
    TypicalProcessOperationResponse,
    TypicalProcessOperationUpdateRequest,
    TypicalProcessResourceCreateRequest,
    TypicalProcessResourceResponse,
    TypicalProcessResourceUpdateRequest,
    TypicalProcessResponse,
    TypicalProcessUpdateRequest,
)
from src.api.schemas.common import NumericValue
from src.db import (
    TreeError,
    assign_typical_process,
    calculate_cost,
    create_department,
    create_grc,
    create_operation_class,
    create_operation_input,
    create_operation_resource,
    create_profession,
    create_route_operation,
    create_typical_process,
    create_typical_process_operation,
    create_typical_process_resource,
    delete_department,
    delete_grc,
    delete_operation_class,
    delete_operation_input,
    delete_operation_resource,
    delete_profession,
    delete_profession_rate,
    delete_route_operation,
    delete_typical_process,
    delete_typical_process_operation,
    delete_typical_process_resource,
    find_technology_route,
    get_department,
    get_grc,
    get_operation_class,
    get_product,
    get_profession,
    get_route_operation,
    get_typical_process,
    list_departments,
    list_grcs,
    list_operation_classes,
    list_operation_inputs,
    list_operation_resources,
    list_profession_rates,
    list_professions,
    list_route_operations,
    list_typical_process_operations,
    list_typical_process_resources,
    list_typical_processes,
    operation_materials,
    remove_typical_process,
    set_profession_rate,
    summarize_labor,
    summarize_materials,
    update_department,
    update_grc,
    update_operation_class,
    update_profession,
    update_route_operation,
    update_typical_process,
    update_typical_process_operation,
    update_typical_process_resource,
)

technology_router = APIRouter(tags=["database-technology"])

# --- Справочники: подразделения ---

@technology_router.get("/departments", response_model=list[DepartmentResponse],
                        summary="Получить список подразделений")
async def list_departments_endpoint() -> list[dict[str, object]]:
    return await list_departments()


@technology_router.post("/departments", response_model=DepartmentResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Создать подразделение")
async def create_department_endpoint(payload: DepartmentCreateRequest) -> dict[str, object]:
    try:
        return await create_department(code=payload.code, name=payload.name, description=payload.description)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/departments/{department_id}", response_model=DepartmentResponse,
                       summary="Получить подразделение")
async def get_department_endpoint(department_id: int) -> dict[str, object]:
    try:
        return await get_department(department_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/departments/{department_id}", response_model=DepartmentResponse,
                         dependencies=[Depends(require_admin)], summary="Изменить подразделение")
async def update_department_endpoint(department_id: int, payload: DepartmentUpdateRequest) -> dict[str, object]:
    try:
        return await update_department(
            department_id, code=payload.code, name=payload.name, description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/departments/{department_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить подразделение")
async def delete_department_endpoint(department_id: int) -> MessageResponse:
    try:
        await delete_department(department_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Подразделение id={department_id} удалено")


# --- Справочники: ГРЦ ---

@technology_router.get("/grcs", response_model=list[GrcResponse], summary="Получить список ГРЦ")
async def list_grcs_endpoint() -> list[dict[str, object]]:
    return await list_grcs()


@technology_router.post("/grcs", response_model=GrcResponse, status_code=status.HTTP_201_CREATED,
                        dependencies=[Depends(require_admin)], summary="Создать ГРЦ")
async def create_grc_endpoint(payload: GrcCreateRequest) -> dict[str, object]:
    try:
        return await create_grc(
            code=payload.code, name=payload.name,
            description=payload.description, department_id=payload.department_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/grcs/{grc_id}", response_model=GrcResponse, summary="Получить ГРЦ")
async def get_grc_endpoint(grc_id: int) -> dict[str, object]:
    try:
        return await get_grc(grc_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/grcs/{grc_id}", response_model=GrcResponse,
                         dependencies=[Depends(require_admin)], summary="Изменить ГРЦ")
async def update_grc_endpoint(grc_id: int, payload: GrcUpdateRequest) -> dict[str, object]:
    try:
        return await update_grc(
            grc_id, code=payload.code, name=payload.name,
            description=payload.description, department_id=payload.department_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/grcs/{grc_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить ГРЦ")
async def delete_grc_endpoint(grc_id: int) -> MessageResponse:
    try:
        await delete_grc(grc_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"ГРЦ id={grc_id} удалён")


# --- Справочники: профессии и ставки ---

@technology_router.get("/professions", response_model=list[ProfessionResponse],
                       summary="Получить список профессий")
async def list_professions_endpoint() -> list[dict[str, object]]:
    return await list_professions()


@technology_router.post("/professions", response_model=ProfessionResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Создать профессию")
async def create_profession_endpoint(payload: ProfessionCreateRequest) -> dict[str, object]:
    try:
        return await create_profession(code=payload.code, name=payload.name, description=payload.description)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/professions/{profession_id}", response_model=ProfessionResponse,
                       summary="Получить профессию")
async def get_profession_endpoint(profession_id: int) -> dict[str, object]:
    try:
        return await get_profession(profession_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/professions/{profession_id}", response_model=ProfessionResponse,
                         dependencies=[Depends(require_admin)], summary="Изменить профессию")
async def update_profession_endpoint(profession_id: int, payload: ProfessionUpdateRequest) -> dict[str, object]:
    try:
        return await update_profession(
            profession_id, code=payload.code, name=payload.name, description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/professions/{profession_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить профессию")
async def delete_profession_endpoint(profession_id: int) -> MessageResponse:
    try:
        await delete_profession(profession_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Профессия id={profession_id} удалена")


@technology_router.get("/profession-rates", response_model=list[ProfessionRateResponse],
                       summary="Получить ставки труда (все или профессии)")
async def list_profession_rates_endpoint(
    profession_id: int | None = Query(default=None, gt=0),
) -> list[dict[str, object]]:
    return await list_profession_rates(profession_id)


@technology_router.put("/professions/{profession_id}/rates/{qualification_id}",
                       response_model=ProfessionRateResponse, dependencies=[Depends(require_admin)],
                       summary="Задать ставку труда (профессия, квалификация)")
async def set_profession_rate_endpoint(
    profession_id: int, qualification_id: int, payload: ProfessionRateSetRequest,
) -> dict[str, object]:
    try:
        return await set_profession_rate(profession_id, qualification_id, payload.hourly_rate)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/professions/{profession_id}/rates/{qualification_id}",
                          response_model=MessageResponse, dependencies=[Depends(require_admin)],
                          summary="Удалить ставку труда")
async def delete_profession_rate_endpoint(profession_id: int, qualification_id: int) -> MessageResponse:
    try:
        await delete_profession_rate(profession_id, qualification_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message="Ставка труда удалена")


# --- Справочники: классы операций ---

@technology_router.get("/operation-classes", response_model=list[OperationClassResponse],
                       summary="Получить классы технологических операций")
async def list_operation_classes_endpoint() -> list[dict[str, object]]:
    return await list_operation_classes()


@technology_router.post("/operation-classes", response_model=OperationClassResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Создать класс операции")
async def create_operation_class_endpoint(payload: OperationClassCreateRequest) -> dict[str, object]:
    try:
        return await create_operation_class(
            code=payload.code, name=payload.name,
            description=payload.description, parent_id=payload.parent_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/operation-classes/{operation_class_id}", response_model=OperationClassResponse,
                       summary="Получить класс операции")
async def get_operation_class_endpoint(operation_class_id: int) -> dict[str, object]:
    try:
        return await get_operation_class(operation_class_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/operation-classes/{operation_class_id}", response_model=OperationClassResponse,
                         dependencies=[Depends(require_admin)], summary="Изменить класс операции")
async def update_operation_class_endpoint(
    operation_class_id: int, payload: OperationClassUpdateRequest,
) -> dict[str, object]:
    try:
        return await update_operation_class(
            operation_class_id, code=payload.code, name=payload.name,
            description=payload.description, parent_id=payload.parent_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/operation-classes/{operation_class_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить класс операции")
async def delete_operation_class_endpoint(operation_class_id: int) -> MessageResponse:
    try:
        await delete_operation_class(operation_class_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Класс операции id={operation_class_id} удалён")


# --- Маршрут изделия: операции ---

@technology_router.get("/products/{product_id}/operations", response_model=list[RouteOperationResponse],
                       summary="Получить маршрут изделия (операции и закупные позиции)")
async def list_route_operations_endpoint(product_id: int) -> list[dict[str, object]]:
    try:
        await get_product(product_id)
        return await list_route_operations(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/products/{product_id}/operations", response_model=RouteOperationResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Добавить операцию в маршрут изделия")
async def create_route_operation_endpoint(
    product_id: int, payload: RouteOperationCreateRequest,
) -> dict[str, object]:
    try:
        return await create_route_operation(product_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/route-operations/{operation_id}", response_model=RouteOperationResponse,
                       summary="Получить операцию маршрута")
async def get_route_operation_endpoint(operation_id: int) -> dict[str, object]:
    try:
        return await get_route_operation(operation_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/route-operations/{operation_id}", response_model=RouteOperationResponse,
                         dependencies=[Depends(require_admin)], summary="Изменить операцию маршрута")
async def update_route_operation_endpoint(
    operation_id: int, payload: RouteOperationUpdateRequest,
) -> dict[str, object]:
    try:
        return await update_route_operation(operation_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/route-operations/{operation_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить операцию маршрута")
async def delete_route_operation_endpoint(operation_id: int) -> MessageResponse:
    try:
        await delete_route_operation(operation_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Операция маршрута id={operation_id} удалена")


# --- Маршрут изделия: входные ресурсы ---

@technology_router.get("/route-operations/{operation_id}/inputs",
                       response_model=list[OperationInputResponse],
                       summary="Получить входные ресурсы операции")
async def list_operation_inputs_endpoint(operation_id: int) -> list[dict[str, object]]:
    try:
        return await list_operation_inputs(operation_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/route-operations/{operation_id}/inputs",
                        response_model=OperationInputResponse, status_code=status.HTTP_201_CREATED,
                        dependencies=[Depends(require_admin)],
                        summary="Добавить входной ресурс операции")
async def create_operation_input_endpoint(
    operation_id: int, payload: OperationInputCreateRequest,
) -> dict[str, object]:
    try:
        return await create_operation_input(
            operation_id, payload.in_operation_id,
            quantity=payload.quantity, for_quantity=payload.for_quantity, unit_id=payload.unit_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/operation-inputs/{input_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить входной ресурс операции")
async def delete_operation_input_endpoint(input_id: int) -> MessageResponse:
    try:
        await delete_operation_input(input_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Входной ресурс id={input_id} удалён")


# --- Маршрут изделия: инструмент и оснастка ---

@technology_router.get("/route-operations/{operation_id}/resources",
                       response_model=list[OperationResourceResponse],
                       summary="Получить инструмент и оснастку операции")
async def list_operation_resources_endpoint(operation_id: int) -> list[dict[str, object]]:
    try:
        return await list_operation_resources(operation_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/route-operations/{operation_id}/resources",
                        response_model=OperationResourceResponse, status_code=status.HTTP_201_CREATED,
                        dependencies=[Depends(require_admin)],
                        summary="Добавить инструмент или оснастку операции")
async def create_operation_resource_endpoint(
    operation_id: int, payload: OperationResourceCreateRequest,
) -> dict[str, object]:
    try:
        return await create_operation_resource(
            operation_id, product_id=payload.product_id, quantity=payload.quantity, note=payload.note,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/operation-resources/{resource_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)],
                          summary="Удалить инструмент или оснастку операции")
async def delete_operation_resource_endpoint(resource_id: int) -> MessageResponse:
    try:
        await delete_operation_resource(resource_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Ресурс операции id={resource_id} удалён")


# --- Расчёты (публичные) ---

@technology_router.get("/products/{product_id}/technology/route",
                       response_model=TechnologyRouteResponse,
                       summary="FIND_TM: маршрут изделия на всю глубину вложенности состава")
async def find_technology_route_endpoint(
    product_id: int,
    version_id: int | None = Query(default=None, gt=0),
    production_quantity: NumericValue = Query(
        default=Decimal("1"), gt=0, max_digits=18, decimal_places=6, allow_inf_nan=False,
    ),
) -> dict[str, object]:
    try:
        return await find_technology_route(
            product_id, production_quantity=production_quantity, version_id=version_id,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/route-operations/{operation_id}/materials",
                       response_model=OperationMaterialsResponse,
                       summary="MR_Q: нормы материалов операции на заданное количество выпуска")
async def operation_materials_endpoint(
    operation_id: int,
    production_quantity: NumericValue = Query(
        default=Decimal("1"), gt=0, max_digits=18, decimal_places=6, allow_inf_nan=False,
    ),
) -> dict[str, object]:
    try:
        return await operation_materials(operation_id, production_quantity=production_quantity)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/products/{product_id}/technology/materials",
                        response_model=ProductMaterialsResponse,
                        summary="SUM_MR: сводные нормы материалов на изделие")
async def summarize_materials_endpoint(
    product_id: int, payload: TechnologyCalculationRequest,
) -> dict[str, object]:
    try:
        return await summarize_materials(product_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/products/{product_id}/technology/labor",
                        response_model=ProductLaborResponse,
                        summary="TR_TO: потребность в трудовых ресурсах на изделие")
async def summarize_labor_endpoint(
    product_id: int, payload: TechnologyCalculationRequest,
) -> dict[str, object]:
    try:
        return await summarize_labor(product_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/products/{product_id}/technology/costing",
                        response_model=ProductCostingResponse,
                        summary="Калькуляция себестоимости: материалы и труд")
async def calculate_cost_endpoint(
    product_id: int, payload: TechnologyCalculationRequest,
) -> dict[str, object]:
    try:
        return await calculate_cost(product_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


# --- Типовые техпроцессы ---

@technology_router.get("/typical-processes", response_model=list[TypicalProcessResponse],
                       summary="Получить список типовых техпроцессов")
async def list_typical_processes_endpoint() -> list[dict[str, object]]:
    return await list_typical_processes()


@technology_router.post("/typical-processes", response_model=TypicalProcessResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Создать типовой техпроцесс")
async def create_typical_process_endpoint(payload: TypicalProcessCreateRequest) -> dict[str, object]:
    try:
        return await create_typical_process(code=payload.code, name=payload.name, description=payload.description)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.get("/typical-processes/{typical_process_id}", response_model=TypicalProcessResponse,
                       summary="Получить типовой техпроцесс")
async def get_typical_process_endpoint(typical_process_id: int) -> dict[str, object]:
    try:
        return await get_typical_process(typical_process_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/typical-processes/{typical_process_id}", response_model=TypicalProcessResponse,
                         dependencies=[Depends(require_admin)], summary="Изменить типовой техпроцесс")
async def update_typical_process_endpoint(
    typical_process_id: int, payload: TypicalProcessUpdateRequest,
) -> dict[str, object]:
    try:
        return await update_typical_process(
            typical_process_id, code=payload.code, name=payload.name, description=payload.description,
        )
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/typical-processes/{typical_process_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)], summary="Удалить типовой техпроцесс")
async def delete_typical_process_endpoint(typical_process_id: int) -> MessageResponse:
    try:
        await delete_typical_process(typical_process_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Типовой техпроцесс id={typical_process_id} удалён")


@technology_router.get("/typical-processes/{typical_process_id}/operations",
                       response_model=list[TypicalProcessOperationResponse],
                       summary="Получить операции типового техпроцесса")
async def list_typical_process_operations_endpoint(typical_process_id: int) -> list[dict[str, object]]:
    try:
        return await list_typical_process_operations(typical_process_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/typical-processes/{typical_process_id}/operations",
                        response_model=TypicalProcessOperationResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Добавить операцию типового техпроцесса")
async def create_typical_process_operation_endpoint(
    typical_process_id: int, payload: TypicalProcessOperationCreateRequest,
) -> dict[str, object]:
    try:
        return await create_typical_process_operation(typical_process_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/typical-process-operations/{operation_id}",
                         response_model=TypicalProcessOperationResponse,
                         dependencies=[Depends(require_admin)],
                         summary="Изменить операцию типового техпроцесса")
async def update_typical_process_operation_endpoint(
    operation_id: int, payload: TypicalProcessOperationUpdateRequest,
) -> dict[str, object]:
    try:
        return await update_typical_process_operation(operation_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/typical-process-operations/{operation_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)],
                          summary="Удалить операцию типового техпроцесса")
async def delete_typical_process_operation_endpoint(operation_id: int) -> MessageResponse:
    try:
        await delete_typical_process_operation(operation_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Операция типового техпроцесса id={operation_id} удалена")


@technology_router.get("/typical-process-operations/{operation_id}/resources",
                       response_model=list[TypicalProcessResourceResponse],
                       summary="Получить ресурсы операции типового техпроцесса")
async def list_typical_process_resources_endpoint(operation_id: int) -> list[dict[str, object]]:
    try:
        return await list_typical_process_resources(operation_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.post("/typical-process-operations/{operation_id}/resources",
                        response_model=TypicalProcessResourceResponse,
                        status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)],
                        summary="Добавить ресурс операции типового техпроцесса")
async def create_typical_process_resource_endpoint(
    operation_id: int, payload: TypicalProcessResourceCreateRequest,
) -> dict[str, object]:
    try:
        return await create_typical_process_resource(operation_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.patch("/typical-process-resources/{resource_id}",
                         response_model=TypicalProcessResourceResponse,
                         dependencies=[Depends(require_admin)],
                         summary="Изменить ресурс операции типового техпроцесса")
async def update_typical_process_resource_endpoint(
    resource_id: int, payload: TypicalProcessResourceUpdateRequest,
) -> dict[str, object]:
    try:
        return await update_typical_process_resource(resource_id, **payload.model_dump())
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/typical-process-resources/{resource_id}", response_model=MessageResponse,
                          dependencies=[Depends(require_admin)],
                          summary="Удалить ресурс операции типового техпроцесса")
async def delete_typical_process_resource_endpoint(resource_id: int) -> MessageResponse:
    try:
        await delete_typical_process_resource(resource_id)
    except TreeError as exc:
        _raise_tree_error(exc)
    return MessageResponse(message=f"Ресурс типового техпроцесса id={resource_id} удалён")


@technology_router.post("/products/{product_id}/typical-process", response_model=ProductResponse,
                        dependencies=[Depends(require_admin)],
                        summary="Назначить изделию типовой техпроцесс")
async def assign_typical_process_endpoint(
    product_id: int, payload: ProductTypicalProcessRequest,
) -> dict[str, object]:
    try:
        return await assign_typical_process(product_id, payload.typical_process_id)
    except TreeError as exc:
        _raise_tree_error(exc)


@technology_router.delete("/products/{product_id}/typical-process", response_model=ProductResponse,
                          dependencies=[Depends(require_admin)],
                          summary="Убрать у изделия типовой техпроцесс")
async def remove_typical_process_endpoint(product_id: int) -> dict[str, object]:
    try:
        return await remove_typical_process(product_id)
    except TreeError as exc:
        _raise_tree_error(exc)
