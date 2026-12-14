"""商品图片与评价图。图片文件放在 backend/data/uploads，映射放在 backend/data/images.json。

为什么不直接写进 menu.json：menu.json 是商品定义，服务启动整份解析，
格式错一个字全店起不来。换图是运营动作，一天可能改五张、传错了要回滚，
把它做成重写配置文件等于每换一张图都在赌整个菜单没事。

两处存储各管各的：
- menu.json 说「这道菜是什么」，改它要重启或清缓存
- images.json 说「这道菜现在用哪几张图」，改它是日常动作，随时可回滚

多图之后 images.json 的值是数组，第一张就是主图。老映射的值是单个字符串，
读的时候归一成数组，不用手工迁移，50 个商品已有的实拍图不会丢。

评价图单独放 uploads/reviews，不进 images.json。顾客随手拍的照片和门店
精修的图混在一个画廊里，商品的展示效果就废了。

图片一律转成 webp 再存。手机直出照片五六兆，压完通常几十 KB，
门店网络差的时候菜单加载快慢全看这一步。
"""

import contextlib
import json
import time
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
REVIEW_DIR = UPLOAD_DIR / "reviews"
MAP_PATH = DATA_DIR / "images.json"

# 只收这三种。前端 accept 拦一道，服务端再按真实内容判一次，扩展名不算数
ALLOWED_SUFFIX = ("JPEG", "PNG", "WEBP")

# 打开图片时 PIL 会按面积拒绝超大图，这里再收紧一点，防止解压炸弹
MAX_PIXELS = 40_000_000

# 每个商品最多五张。够展示外观、截面、包装、搭配，再多详情页加载就拖了。
MAX_IMAGE_COUNT = 5


def ensure_dir() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _read() -> dict[str, list[str]]:
    """读映射，统一归一成 {item_id: [url, ...]}。"""
    if not MAP_PATH.exists():
        return {}
    try:
        data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        # 映射文件坏了不该拖垮整个店，当作没传过图，菜单继续用线稿
        return {}
    if not isinstance(data, dict):
        return {}

    result: dict[str, list[str]] = {}
    for key, value in data.items():
        if isinstance(value, str) and value:
            # 单图时代存的是字符串，直接当成长度为 1 的数组
            result[key] = [value]
        elif isinstance(value, list):
            urls = [url for url in value if isinstance(url, str) and url]
            if urls:
                result[key] = urls
    return result


def _write(data: dict[str, list[str]]) -> None:
    MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAP_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def images_of(item_id: str) -> list[str]:
    """这个商品现在的全部图片，第一张是主图。没传过返回空数组。"""
    return _read().get(item_id, [])


def image_url(item_id: str) -> str | None:
    """这个商品的主图。没传过返回 None，前端会退回线稿。"""
    urls = images_of(item_id)
    return urls[0] if urls else None


def uploaded_count() -> int:
    """所有商品加起来的图片张数。后台状态栏显示用。"""
    return sum(len(urls) for urls in _read().values())


def _encode(raw: bytes, max_side: int, quality: int) -> Image.Image:
    """校验并解码，返回统一转成 RGB 的图。格式不对就抛 ValueError。"""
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
    return picture


def save(item_id: str, raw: bytes, max_side: int = 1000) -> str:
    """给商品追加一张图，返回可直接放进 <img src> 的路径。

    多图之后这里是追加不是替换。要替换某一张，先删再传。
    文件名由服务端生成，不采用上传时的名字，一是防路径穿越，
    二是带时间戳能让浏览器缓存自动失效，换完图不用手动刷新。
    """
    ensure_dir()
    stamp = int(time.time() * 1000)
    target = UPLOAD_DIR / f"{item_id}-{stamp}.webp"
    picture = _encode(raw, max_side, 82)
    picture.save(target, "WEBP", quality=82, method=4)

    data = _read()
    current = data.get(item_id, [])
    if len(current) >= MAX_IMAGE_COUNT:
        # 超上限时把刚存的文件删掉，不留垃圾
        target.unlink(missing_ok=True)
        raise ValueError(f"每个商品最多 {MAX_IMAGE_COUNT} 张图")
    current.append(f"/uploads/{target.name}")
    data[item_id] = current
    _write(data)
    return data[item_id][-1]


def remove_image(item_id: str, url: str) -> bool:
    """删掉指定这一张。删完一张不剩就整个键去掉。返回是否删到了。"""
    data = _read()
    current = data.get(item_id, [])
    if url not in current:
        return False
    current = [item for item in current if item != url]
    if current:
        data[item_id] = current
    else:
        data.pop(item_id, None)
    _write(data)
    _remove_file(url)
    return True


def set_primary(item_id: str, url: str) -> bool:
    """把某张图挪到第一位当主图。返回是否找到了这张图。"""
    data = _read()
    current = data.get(item_id, [])
    if url not in current:
        return False
    current = [url] + [item for item in current if item != url]
    data[item_id] = current
    _write(data)
    return True


def clear(item_id: str) -> bool:
    """撤掉这个商品的图，退回线稿。没传过返回 False。"""
    data = _read()
    previous = data.pop(item_id, None)
    if not previous:
        return False
    _write(data)
    for url in previous:
        _remove_file(url)
    return True


def _remove_file(url: str) -> None:
    name = url.rsplit("/", 1)[-1]
    if not name or "/" in name or ".." in name:
        return
    # 评价图在 reviews 子目录，商品图在 uploads 根目录，按前缀分
    parent = REVIEW_DIR if url.startswith("/uploads/reviews/") else UPLOAD_DIR
    path = parent / name
    # 删不掉不影响换图成功，留个垃圾文件比报错好
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)


# ---------- 评价图 ----------

REVIEW_MAX_SIDE = 1200


def save_review_image(review_id: int, raw: bytes, max_side: int = REVIEW_MAX_SIDE) -> str:
    """存一张评价图，返回可直接放进 <img src> 的路径。

    文件名带评价 id，删评价时能对得上；带时间戳则同一秒传两张也不会撞名。
    存在 uploads/reviews 下面，静态目录已经覆盖，不用另外挂载。
    """
    ensure_dir()
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    name = f"r{review_id}-{stamp}.webp"
    target = REVIEW_DIR / name
    picture = _encode(raw, max_side, 80)
    picture.save(target, "WEBP", quality=80, method=4)
    return f"/uploads/reviews/{name}"


def remove_review_images(urls: list[str]) -> None:
    """删评价时把它用过的图一并清掉。删不掉不影响评价删除成功。"""
    for url in urls:
        _remove_file(url)
