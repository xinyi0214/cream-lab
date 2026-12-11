"""商品图片。图片文件放在 backend/data/uploads，映射放在 backend/data/images.json。

为什么不直接写进 menu.json：menu.json 是商品定义，服务启动整份解析，
格式错一个字全店起不来。换图是运营动作，一天可能改五张、传错了要回滚，
把它做成重写配置文件等于每换一张图都在赌整个菜单没事。

两处存储各管各的：
- menu.json 说「这道菜是什么」，改它要重启或清缓存
- images.json 说「这道菜现在用哪张图」，改它是日常动作，随时可回滚

图片一律转成 webp 再存。手机直出照片五六兆，压完通常几十 KB，
门店网络差的时候菜单加载快慢全看这一步。
"""

import json
import time
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
MAP_PATH = DATA_DIR / "images.json"

# 只收这三种。前端 accept 拦一道，服务端再按真实内容判一次，扩展名不算数
ALLOWED_SUFFIX = ("JPEG", "PNG", "WEBP")

# 打开图片时 PIL 会按面积拒绝超大图，这里再收紧一点，防止解压炸弹
MAX_PIXELS = 40_000_000


def ensure_dir() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _read() -> dict[str, str]:
    if not MAP_PATH.exists():
        return {}
    try:
        data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        # 映射文件坏了不该拖垮整个店，当作没传过图，菜单继续用线稿
        return {}
    return data if isinstance(data, dict) else {}


def _write(data: dict[str, str]) -> None:
    MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAP_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def image_url(item_id: str) -> str | None:
    """这个商品现在用哪张图。没传过返回 None，前端会退回线稿。"""
    return _read().get(item_id)


def uploaded_count() -> int:
    return len(_read())


def save(item_id: str, raw: bytes, max_side: int = 1000) -> str:
    """存一张图并更新映射，返回可直接放进 <img src> 的路径。

    文件名由服务端生成，不采用上传时的名字，一是防路径穿越，
    二是带时间戳能让浏览器缓存自动失效，换完图不用手动刷新。
    """
    ensure_dir()
    stamp = int(time.time() * 1000)
    target = UPLOAD_DIR / f"{item_id}-{stamp}.webp"

    try:
        with Image.open(BytesIO(raw)) as source:
            if source.format not in ALLOWED_SUFFIX:
                raise ValueError("只收 JPG、PNG、WebP")
            if source.width * source.height > MAX_PIXELS:
                raise ValueError("这张图太大了，换一张小点的")
            source.load()
            picture = source.convert("RGB")
    except UnidentifiedImageError as exc:
        raise ValueError("这不是一张能读的图片") from exc

    picture.thumbnail((max_side, max_side), Image.LANCZOS)
    picture.save(target, "WEBP", quality=82, method=4)

    old = _read()
    previous = old.get(item_id)
    old[item_id] = f"/uploads/{target.name}"
    _write(old)

    # 换图之后旧文件就没用了，留着只会越堆越多
    if previous:
        _remove_file(previous)
    return old[item_id]


def clear(item_id: str) -> bool:
    """撤掉这个商品的图，退回线稿。没传过返回 False。"""
    data = _read()
    previous = data.pop(item_id, None)
    if previous is None:
        return False
    _write(data)
    _remove_file(previous)
    return True


def _remove_file(url: str) -> None:
    name = url.rsplit("/", 1)[-1]
    if not name or "/" in name or ".." in name:
        return
    path = UPLOAD_DIR / name
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # 删不掉不影响换图成功，留个垃圾文件比报错好
        pass
