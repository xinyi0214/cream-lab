"""评价。与订单共用 orders.db，凭订单号写入。

三条设计写在这里，免得以后有人"优化"掉：

一，评价挂在订单号加商品上，不挂用户。没有账号体系，order_no 本身就是
买过的凭证。唯一约束 (order_no, item_id) 保证同一单里某样商品只能评一次，
不需要在前端记"我评过没"。

二，评价图单独存 uploads/reviews，和商品图库分开。顾客随手拍的照片光线、
角度、背景都参差，混进商品详情的主图轮播会把展示效果直接拉垮。

三，好评榜先算后筛，条数不够的不进榜。一条五星就能把平均分顶到 5.0，
榜单看着漂亮但没有参考价值，门槛定在 MIN_RANK_COUNT 条。
"""

import json
import sqlite3
from datetime import datetime

from app.schemas import Review

# 每张评价最多三张图。评价图是佐证不是商品展示，选多了顾客就不评了。
MAX_IMAGES = 3

# 上好评榜的最低评价条数。
MIN_RANK_COUNT = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no   TEXT NOT NULL,
    item_id    TEXT NOT NULL,
    rating     INTEGER NOT NULL,
    content    TEXT NOT NULL DEFAULT '',
    images     TEXT NOT NULL DEFAULT '[]',
    reply      TEXT NOT NULL DEFAULT '',
    replied_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (order_no, item_id)
);
CREATE INDEX IF NOT EXISTS idx_reviews_item ON reviews (item_id, created_at DESC);
"""


class ReviewError(Exception):
    """评价写不进去。message 是给顾客看的话，不夹技术细节。"""


def _connect() -> sqlite3.Connection:
    # 从 orders 模块读路径，测试改 orders.DB_PATH 时这里跟着变
    from app.services import orders

    orders.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(orders.DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def _row_to_review(row: sqlite3.Row) -> Review:
    return Review(
        id=row["id"],
        order_no=row["order_no"],
        item_id=row["item_id"],
        rating=row["rating"],
        content=row["content"],
        images=json.loads(row["images"] or "[]"),
        reply=row["reply"],
        replied_at=row["replied_at"],
        created_at=row["created_at"],
    )


def create(order_no: str, item_id: str, rating: int, content: str = "") -> Review:
    """写一条评价。订单不存在、商品不在这一单里、或者已经评过，都拦下。"""
    from app.services import orders

    order = orders.get(order_no)
    if order is None:
        raise ReviewError("这个单号没查到，是不是抄错了")

    bought = {line.item_id for line in order.items}
    if item_id not in bought:
        raise ReviewError("这一单里没有点到这样东西")

    conn = _connect()
    try:
        with conn:
            try:
                cursor = conn.execute(
                    "INSERT INTO reviews (order_no, item_id, rating, content, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        order_no,
                        item_id,
                        rating,
                        content,
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                # 唯一约束撞了，说明这一单这样东西已经评过
                raise ReviewError("这一单里这样东西已经评过了") from exc
            row = conn.execute(
                "SELECT * FROM reviews WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return _row_to_review(row)
    finally:
        conn.close()


def get(review_id: int) -> Review | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
        return _row_to_review(row) if row else None
    finally:
        conn.close()


def add_image(review_id: int, url: str) -> Review:
    """给评价挂一张图。超过上限直接拒，不悄悄丢掉。"""
    conn = _connect()
    try:
        with conn:
            row = conn.execute(
                "SELECT images FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
            if row is None:
                raise ReviewError("这条评价不在了")
            images = json.loads(row["images"] or "[]")
            if len(images) >= MAX_IMAGES:
                raise ReviewError(f"一条评价最多 {MAX_IMAGES} 张图")
            images.append(url)
            conn.execute(
                "UPDATE reviews SET images = ? WHERE id = ?",
                (json.dumps(images, ensure_ascii=False), review_id),
            )
            fresh = conn.execute(
                "SELECT * FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
        return _row_to_review(fresh)
    finally:
        conn.close()


def list_for_item(item_id: str) -> list[Review]:
    """某个商品的评价，新的在前。顾客看的详情页用它。"""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM reviews WHERE item_id = ? ORDER BY created_at DESC, id DESC",
            (item_id,),
        )
        return [_row_to_review(row) for row in rows]
    finally:
        conn.close()


def stats() -> dict[str, dict]:
    """每个商品的评价条数与平均分，一次查全，榜单和详情页共用。

    平均分留一位小数。没有评价的商品不出现在结果里，调用方按缺省处理。
    """
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT item_id, COUNT(*) AS count, AVG(rating) AS avg"
            " FROM reviews GROUP BY item_id"
        )
        return {
            row["item_id"]: {
                "count": row["count"],
                "avg": round(row["avg"], 1),
            }
            for row in rows
        }
    finally:
        conn.close()


def reply(review_id: int, text: str) -> Review:
    """管理员回复。传空串表示撤掉回复，replied_at 一并清掉。"""
    conn = _connect()
    try:
        with conn:
            row = conn.execute(
                "SELECT 1 FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
            if row is None:
                raise ReviewError("这条评价不在了")
            conn.execute(
                "UPDATE reviews SET reply = ?, replied_at = ? WHERE id = ?",
                (
                    text,
                    datetime.now().isoformat(timespec="seconds") if text else "",
                    review_id,
                ),
            )
            fresh = conn.execute(
                "SELECT * FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
        return _row_to_review(fresh)
    finally:
        conn.close()


def remove(review_id: int) -> list[str]:
    """删一条评价，返回它用过的图片，交给调用方把文件清掉。"""
    conn = _connect()
    try:
        with conn:
            row = conn.execute(
                "SELECT images FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
            if row is None:
                raise ReviewError("这条评价不在了")
            conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        return json.loads(row["images"] or "[]")
    finally:
        conn.close()


def all_reviews(item_id: str | None = None) -> list[Review]:
    """后台看全部评价，可按商品筛。新的在前。"""
    conn = _connect()
    try:
        if item_id:
            rows = conn.execute(
                "SELECT * FROM reviews WHERE item_id = ? ORDER BY created_at DESC, id DESC",
                (item_id,),
            )
        else:
            rows = conn.execute(
                "SELECT * FROM reviews ORDER BY created_at DESC, id DESC"
            )
        return [_row_to_review(row) for row in rows]
    finally:
        conn.close()


def reviewed_items(order_no: str) -> set[str]:
    """这一单里已经评过的商品。下单成功页据此把评过的标成已评。"""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT item_id FROM reviews WHERE order_no = ?", (order_no,)
        )
        return {row["item_id"] for row in rows}
    finally:
        conn.close()
