"""订单存储。用标准库 sqlite3，不引 ORM。

两条设计取舍写在这里，免得以后有人"优化"掉：

一，订单存商品快照，不存菜单引用。订单是历史事实，菜单是当前配置。
三个月后菜改价了、下架了，那天的订单不能跟着变。

二，单号由服务端生成，不用自增主键。单号要能当场给顾客看，
格式是 CY 加八位日期加四位当日流水，等宽所以按字典序排就是时间序。
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.schemas import CartLine, Order, OrderLine

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "orders.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_no   TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    dining     TEXT NOT NULL,
    remark     TEXT NOT NULL DEFAULT '',
    item_count INTEGER NOT NULL,
    total      REAL NOT NULL,
    items      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders (created_at);
"""

NO_PREFIX = "CY"


class OrderError(Exception):
    """下单失败。message 是给顾客看的话，不夹技术细节。"""


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def _next_no(conn: sqlite3.Connection, now: datetime) -> str:
    """当日流水加一。撞号靠主键唯一约束兜，上层重试。"""
    prefix = NO_PREFIX + now.strftime("%Y%m%d")
    row = conn.execute(
        "SELECT order_no FROM orders WHERE order_no LIKE ? ORDER BY order_no DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    seq = int(row["order_no"][len(prefix) :]) + 1 if row else 1
    return f"{prefix}{seq:04d}"


def _eta(count: int) -> int:
    """出餐时长。现做现卖，一件按三分钟估，最少五分钟，最多四十分钟。

    按件数算而不是按订单创建时间算，同一张单任何时候查都是同一个数，
    顾客看到的承诺不会变。
    """
    return max(5, min(40, count * 3))


def _row_to_order(row: sqlite3.Row) -> Order:
    return Order(
        order_no=row["order_no"],
        created_at=row["created_at"],
        dining=row["dining"],
        remark=row["remark"],
        count=row["item_count"],
        total=row["total"],
        items=[OrderLine(**item) for item in json.loads(row["items"])],
        eta_minutes=_eta(row["item_count"]),
    )


def create(
    lines: list[CartLine],
    dining: str,
    remark: str = "",
    now: datetime | None = None,
) -> Order:
    """按购物车快照建单。金额只认传进来的 line_total，不重新算，避免第二处算价。"""
    if not lines:
        raise OrderError("购物车是空的，先挑点东西吧。")

    stamp = now or datetime.now()
    items = [OrderLine(**line.model_dump(exclude={"key"})).model_dump() for line in lines]
    payload = json.dumps(items, ensure_ascii=False)
    count = sum(line.qty for line in lines)
    total = round(sum(line.line_total for line in lines), 2)
    created_at = stamp.isoformat(timespec="seconds")

    for _ in range(3):
        conn = _connect()
        try:
            with conn:
                order_no = _next_no(conn, stamp)
                conn.execute(
                    "INSERT INTO orders (order_no, created_at, dining, remark, item_count, total, items)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (order_no, created_at, dining, remark, count, total, payload),
                )
                row = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
            return _row_to_order(row)
        except sqlite3.IntegrityError:
            # 同一秒两单撞到同一个流水，重算一次就好，单机门店几乎碰不到
            continue
        finally:
            conn.close()

    raise OrderError("单号分配出了点岔子，请再点一次结账。")


def get(order_no: str) -> Order | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM orders WHERE order_no = ?", (order_no,)).fetchone()
        return _row_to_order(row) if row else None
    finally:
        conn.close()
