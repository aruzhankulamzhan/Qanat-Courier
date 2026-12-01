
from pydantic import BaseModel, Field, ConfigDict


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=100)
    password: str = Field(min_length=6, max_length=64)


class UserLogin(BaseModel):
    email: str
    password: str


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class ServiceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str
    price: int = Field(gt=0)
    category_id: int


class ServiceRead(ServiceCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class CartCreate(BaseModel):
    service_id: int
    quantity: int = Field(default=1, ge=1, le=100)


class OrderCreate(BaseModel):
    sender: str = Field(min_length=2)
    receiver: str = Field(min_length=2)
    phone: str = Field(min_length=10, max_length=20)
    from_address: str = Field(min_length=5)
    to_address: str = Field(min_length=5)


class StatusUpdate(BaseModel):
    status: str
    location: str = Field(min_length=2)
