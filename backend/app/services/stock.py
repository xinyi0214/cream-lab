"""库存。与订单共用 orders.db，让扣减和建单落在同一个事务里。

三处设计写在这里，免得以后有人"优化"掉：

一，库存按规格算，但不枚举所有组合。表里每个商品有一行 spec_key 为空的默认库存，
管理员需要单独控制某个规格时才加一行具体指纹。扣减时先找具体行，没有就回退默认行。
这样上架时只填一个数就能卖，不用把甜度乘加料乘杯型的组合全填一遍。

二，套餐不单独占库存。购物车行的规格指纹里带 combo_id，但库存 key 不带，
套餐展开出来的成员和单点的同一规格共用一池库存，不会出现两份账本。

三，menu.json 里的 stock 只是种子。服务启动和首次扣减时补默认行，
之后以表为准。管理员改的是表，改菜单文件不会把已经卖掉的库存加回来。
"""

import sqlite3

from app.schemas import CartLine


# 扣不上库存时抛这个。message 是给顾客看的话，不带技术细节。
class StockError(Exception):
    """库存不足或没有库存记录。"""


def spec_fingerprint(spec: dict[str, list[str]]) -> str:
    """规格指纹。键排序、值排序，和购物车规格部分用同一套规则。"""
    return '|'.join(f"{key}:{'+'.join(sorted(spec[key]))}" for key in sorted(spec))


def _connect() -> sqlite3.Connection:
    # 从 orders 模块读路径，测试改 orders.DB_PATH 时这里跟着变
    from app.services import orders

    # 目录可能还不存在：新克隆的仓库里 data/ 是空的，只有订单写过才会建。
    # 菜单接口会先读库存，缺这一行整张菜单就 500，orders 与 reviews 都有这句
    orders.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(orders.DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    ensure_table(conn)
    seed(conn)
    conn.commit()
    return conn


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS stock ("
        " item_id TEXT NOT NULL,"
        " spec_key TEXT NOT NULL DEFAULT '',"
        " qty INTEGER NOT NULL,"
        " PRIMARY KEY (item_id, spec_key))"
    )


def seed(conn: sqlite3.Connection) -> None:
    """用菜单里的 stock 给缺默认行的商品补种。已有行不动，所以后台改过的数字不会被覆盖。"""
    from app.services import menu as menu_service

    for item in menu_service.get_menu().items:
        conn.execute(
            "INSERT OR IGNORE INTO stock (item_id, spec_key, qty) VALUES (?, '', ?)",
            (item.id, item.stock),
        )


def bootstrap() -> None:
    """独立补种入口，给启动脚本或手动维护用。"""
    conn = _connect()
    try:
        with conn:
            seed(conn)
    finally:
        conn.close()


def _seed_default(conn: sqlite3.Connection, item_id: str) -> None:
    """首次扣减时发现没有默认行，按菜单种子补一行。"""
    from app.services import menu as menu_service

    row = conn.execute(
        "SELECT 1 FROM stock WHERE item_id = ? AND spec_key = ''", (item_id,)
    ).fetchone()
    if row is not None:
        return
    item = menu_service.get_item(item_id)
    if item is not None:
        conn.execute(
            "INSERT INTO stock (item_id, spec_key, qty) VALUES (?, '', ?)",
            (item_id, item.stock),
        )


def deduct(conn: sqlite3.Connection, lines: list[CartLine]) -> None:
    """在传入的连接上扣库存，不自己提交，由调用方把建单和扣减包在一个事务里。

    同一商品的多行会逐行重读库存，所以两行加起来超量时第二行会被拦下。
    """
    ensure_table(conn)
    for line in lines:
        _seed_default(conn, line.item_id)
        fp = spec_fingerprint(line.spec)
        row = conn.execute(
            "SELECT qty FROM stock WHERE item_id = ? AND spec_key = ?",
            (line.item_id, fp),
        ).fetchone()
        matched = fp
        if row is None:
            row = conn.execute(
                "SELECT qty FROM stock WHERE item_id = ? AND spec_key = ''",
                (line.item_id,),
            ).fetchone()
            matched = ''
        if row is None:
            raise StockError(f"{line.name}暂时没有库存记录，请稍后再试")
        if row["qty"] < line.qty:
            raise StockError(f"{line.name}只剩 {row['qty']} 份了")
        conn.execute(
            "UPDATE stock SET qty = qty - ? WHERE item_id = ? AND spec_key = ?",
            (line.qty, line.item_id, matched),
        )


def snapshot_for(items: list[str]) -> dict[str, dict[str, int]]:
    """批量读一批商品的库存，按 item_id 归成 {item_id: {spec_key: qty}}。

    菜单接口用它一次查出全部库存，避免每件商品开一次连接。
    只返回表里实际存在的行，没配具体规格的商品只有默认行（spec_key 为空串）。
    """
    if not items:
        return {}
    conn = _connect()
    try:
        placeholders = ",".join("?" for _ in items)
        rows = conn.execute(
            f"SELECT item_id, spec_key, qty FROM stock WHERE item_id IN ({placeholders})",
            items,
        )
        result: dict[str, dict[str, int]] = {}
        for row in rows:
            result.setdefault(row["item_id"], {})[row["spec_key"]] = row["qty"]
        return result
    finally:
        conn.close()


def snapshot() -> list[dict]:
    """全部库存行，后台展示用。spec_key 为空是默认行。"""
    conn = _connect()
    try:
        return [
            {"item_id": row["item_id"], "spec_key": row["spec_key"], "qty": row["qty"]}
            for row in conn.execute(
                "SELECT item_id, spec_key, qty FROM stock ORDER BY item_id, spec_key"
            )
        ]
    finally:
        conn.close()


def get(item_id: str, spec_key: str = "") -> int | None:
    """读某一格的库存。没有这一格返回 None，让调用方自己决定要不要回退默认行。"""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT qty FROM stock WHERE item_id = ? AND spec_key = ?",
            (item_id, spec_key),
        ).fetchone()
        return row["qty"] if row else None
    finally:
        conn.close()


def set_qty(item_id: str, spec_key: str, qty: int) -> None:
    """后台改库存。qty 允许为 0，表示卖完。负数在接口层就拒掉。"""
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO stock (item_id, spec_key, qty) VALUES (?, ?, ?) "
                "ON CONFLICT(item_id, spec_key) DO UPDATE SET qty = excluded.qty",
                (item_id, spec_key, qty),
            )
    finally:
        conn.close()
