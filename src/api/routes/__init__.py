from fastapi import APIRouter

from src.api.routes.orders import orders_router
from src.api.routes.technology import technology_router
from src.api.routes.bom import bom_router
from src.api.routes.configuration import configuration_router
from src.api.routes.categories import categories_router
from src.api.routes.category_parameters import category_parameters_router
from src.api.routes.enumerations import enumerations_router
from src.api.routes.measurement_units import measurement_units_router
from src.api.routes.parameters import parameters_router
from src.api.routes.product_parameters import product_parameters_router
from src.api.routes.product_search import product_search_router
from src.api.routes.products import products_router
from src.api.routes.service import service_router

router = APIRouter(prefix="/database")

router.include_router(service_router)
router.include_router(measurement_units_router)
router.include_router(parameters_router)
router.include_router(category_parameters_router)
router.include_router(product_parameters_router)
router.include_router(product_search_router)
router.include_router(categories_router)
router.include_router(products_router)
router.include_router(enumerations_router)

router.include_router(bom_router)

router.include_router(configuration_router)

router.include_router(orders_router)

router.include_router(technology_router)
