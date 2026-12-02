from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import DBAPIError

from src.api import api_router
from src.api.errors import database_error_handler
from src.db.engine import close_engine
from src.db.migrations import check_database_ready

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await check_database_ready()
        yield
    finally:
        await close_engine()


app = FastAPI(title="МиСПрИС API", lifespan=lifespan)
app.add_exception_handler(DBAPIError, database_error_handler)
app.include_router(api_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def web_app() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/products/{product_id}", include_in_schema=False)
async def product_page(product_id: int) -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
