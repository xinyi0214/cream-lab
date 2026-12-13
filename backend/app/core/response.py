"""统一响应结构。约定见 PROJECT_RULES.md 第 5.3 节。

code: 0 成功，1001 参数错误，1002 商品不存在，1003 规格非法，
      2001 模型调用失败，3001 订单为空，3002 库存不足，
      4001 换图入口未开启，4002 口令不对，4003 图片不合规
"""

from typing import Any

CODE_OK = 0
CODE_PARAM = 1001
CODE_ITEM_NOT_FOUND = 1002
CODE_SPEC_INVALID = 1003
CODE_MODEL_FAILED = 2001
CODE_ORDER_EMPTY = 3001
CODE_NO_STOCK = 3002
CODE_ADMIN_DISABLED = 4001
CODE_ADMIN_AUTH = 4002
CODE_UPLOAD_INVALID = 4003
CODE_DUPLICATE_ID = 4004
CODE_COMBO_BROKEN = 4005
CODE_REVIEW_NOT_FOUND = 4006
CODE_REVIEW_INVALID = 4007


def ok(data: Any = None, message: str = "") -> dict[str, Any]:
    return {"code": CODE_OK, "data": {} if data is None else data, "message": message}


def fail(code: int, message: str, data: Any = None) -> dict[str, Any]:
    return {"code": code, "data": {} if data is None else data, "message": message}
