"""
把顾客给的吉伊卡哇图抠成透明底，作为店里的小奶油。

只做一件事：从四周把连通的白色判掉，角色本色不动。
关键是白色阈值必须收到 0.99：这张图右耳与头之间有道淡线（亮度约 0.95），
阈值放宽到 0.96 时会被当成背景，填充就从那道缝钻进脸里，
整张脸变成透明的。收到接近纯白，那道线才算实线。
"""

import sys
from collections import deque
from pathlib import Path

from PIL import Image

SRC = Path(r"D:\QQFiles\OPLUSDRAG_com.xingin.xhs_NoteXYImageView_2026-12-(1).png")
OUT = Path(r"D:\智能点餐\frontend\src\assets\mascot.png")

SIZE = 640
WHITE = 0.99   # 见模块开头说明，不能放宽


def luma(rgb):
    r, g, b = rgb[:3]
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def main():
    im = Image.open(SRC).convert("RGB")
    w, h = im.size
    px = im.load()

    bg = bytearray(w * h)
    q = deque()
    for x in range(w):
        q.append((x, 0))
        q.append((x, h - 1))
    for y in range(h):
        q.append((0, y))
        q.append((w - 1, y))

    while q:
        x, y = q.popleft()
        if x < 0 or y < 0 or x >= w or y >= h:
            continue
        i = y * w + x
        if bg[i]:
            continue
        r, g, b = px[x, y]
        if luma((r, g, b)) < WHITE or max(r, g, b) - min(r, g, b) > 26:
            continue
        bg[i] = 1
        q.append((x + 1, y))
        q.append((x - 1, y))
        q.append((x, y + 1))
        q.append((x, y - 1))

    print(f"白底占比 {sum(bg) / len(bg) * 100:.1f}%")
    if bg[int(h * 0.42) * w + w // 2]:
        raise SystemExit("填充钻进角色内部了，别继续")

    out = Image.new("RGBA", (w, h))
    op = out.load()
    for y in range(h):
        for x in range(w):
            i = y * w + x
            r, g, b = px[x, y]
            if bg[i]:
                op[x, y] = (0, 0, 0, 0)
                continue
            # 紧贴透明区的一圈按亮度给半透明，消掉白牙
            edge = False
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and bg[ny * w + nx]:
                    edge = True
                    break
            if edge:
                l = luma((r, g, b))
                a = int(round(255 * max(0.0, min(1.0, (0.995 - l) / 0.18))))
                op[x, y] = (r, g, b, a)
            else:
                op[x, y] = (r, g, b, 255)

    bbox = out.getbbox()
    out = out.crop(bbox)
    bw, bh = out.size
    tw = round(bw * SIZE / bh)
    out = out.resize((tw, SIZE), Image.LANCZOS)
    print("内容框", bbox, "-> 输出", out.size)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # 线稿加少量平涂，96 色足够，体积从 188KB 降到 30KB 出头
    out.quantize(colors=96, method=Image.FASTOCTREE).save(OUT, optimize=True)
    print("已写出", OUT, round(OUT.stat().st_size / 1024), "KB")


if __name__ == "__main__":
    sys.exit(main())
