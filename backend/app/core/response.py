from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    success: bool
    message: str = ""
    data: Optional[T] = None
    errors: Optional[Any] = None


def ok(data: Any = None, message: str = "OK") -> dict[str, Any]:
    return {"success": True, "message": message, "data": data, "errors": None}


def fail(message: str, errors: Any = None, data: Any = None) -> dict[str, Any]:
    return {"success": False, "message": message, "data": data, "errors": errors}
