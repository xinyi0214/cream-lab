"""统一响应结构。约定见 PROJECT_RULES.md 第 5.3 节。

code: 0 成功，1001 参数错误，1002 商品不存在，1003 规格非法，
      2001 模型调用失败，3001 订单为空
"""

from typing import Any

CODE_OK = 0
CODE_PARAM = 1001
CODE_ITEM_NOT_FOUND = 1002
CODE_SPEC_INVALID = 1003
CODE_MODEL_FAILED = 2001
CODE_ORDER_EMPTY = 3001


def ok(data: Any = None, message: str = "") -> dict[str, Any]:
    return {"code": CODE_OK, "data": {} if data is None else data, "message": message}


def fail(code: int, message: str, data: Any = None) -> dict[str, Any]:
    return {"code": code, "data": {} if data is None else data, "message": message}
