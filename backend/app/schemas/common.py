"""全接口共用：分页包装、统一错误体、金额定点字符串序列化。"""
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, Field, field_serializer

T = TypeVar("T")


class Paginated(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class ErrorBody(BaseModel):
    code: str
    message: str
    detail: dict | None = None


class MoneyMixin(BaseModel):
    """金额字段统一：存储 Decimal，JSON 输出定点两位小数字符串（D170）。"""

    @field_serializer("amount", "balance", "initial_balance", check_fields=False)
    def _money_to_str(self, value, _info):
        if value is None:
            return None
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        return f"{Decimal(str(value)):.2f}"


class PageParams(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


def q(limit: int = 20, offset: int = 0) -> tuple[int, int]:
    """供路由直接用的分页参数（FastAPI Query 默认）。"""
    return max(1, min(limit, 100)), max(0, offset)
