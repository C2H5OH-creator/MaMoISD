from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    status: str = Field(default="ok", examples=["ok"])
    message: str


class DatabaseInfoResponse(BaseModel):
    status: str
    database: str
    host: str
    port: str
    root_category_id: int
    categories_count: int
    products_count: int
    specifications_count: int
