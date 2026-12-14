"""评测结果归档。把单条调试的 json 从 results 根目录挪进 debug 子目录。

为什么需要：评测脚本每跑一次写一个 json，全量一次 80 条，单条调试一次 1 条。
调试时一条能反复跑七八次，文件全堆在根目录，真正的全量结果就被淹了。
根目录只该放能当证据引用的整跑，单条留痕放 debug 下，按文件名还能认出是哪条。

判定看内容不看名字：用例数不到 10 条的算调试。分层单跑是 17 到 21 条，
老版本两层跑是 45 条，都在 10 以上，仍留在根目录。

用法（backend 目录下）：
    python -m scripts.archive_results            # 只看会怎么动，不落盘
    python -m scripts.archive_results --apply    # 真挪
    python -m scripts.archive_results --min-cases 10 --apply
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
DEBUG = RESULTS / "debug"


def _case_count(path: Path) -> int:
    """用例条数。读不出来返回 -1，这种文件不动，留给人看。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return -1
    cases = data.get("cases")
    return len(cases) if isinstance(cases, list) else -1


def scan(min_cases: int) -> tuple[list[tuple[Path, int, int]], list[tuple[Path, str]]]:
    """返回 (要挪的, 跳过的)。每项带用例数与字节数，方便先看清单再决定。"""
    move: list[tuple[Path, int, int]] = []
    skip: list[tuple[Path, str]] = []
    for path in sorted(RESULTS.glob("*.json")):
        count = _case_count(path)
        if count < 0:
            skip.append((path, "读不出 cases"))
        elif count >= min_cases:
            skip.append((path, f"{count} 条，属于整跑"))
        else:
            move.append((path, count, path.stat().st_size))
    return move, skip


def main() -> int:
    parser = argparse.ArgumentParser(description="把单条调试的评测结果挪进 debug 子目录")
    parser.add_argument("--apply", action="store_true", help="真挪，不加只打印计划")
    parser.add_argument("--min-cases", type=int, default=10, help="少于多少条算调试，默认 10")
    args = parser.parse_args()

    if not RESULTS.is_dir():
        print(f"没有结果目录：{RESULTS}")
        return 1

    move, skip = scan(args.min_cases)
    if not move:
        print(f"根目录没有需要归档的文件，{len(skip)} 个整跑留在原处。")
        return 0

    print(f"{'文件':<34}{'用例':>5}{'大小':>9}  去向")
    for path, count, size in move:
        target = DEBUG / path.name
        flag = "" if not target.exists() else "  （同名已存在，跳过）"
        print(f"{path.name:<34}{count:>5}{size / 1024:>8.1f}K  debug/{path.name}{flag}")

    whole = sum(size for _, _, size in move)
    print(f"\n{len(move)} 个调试文件，共 {whole / 1024:.1f}K；"
          f"根目录另有 {len(skip)} 个整跑不动。")

    if not args.apply:
        print("这是预演。加 --apply 才真挪。")
        return 0

    DEBUG.mkdir(parents=True, exist_ok=True)
    moved = 0
    for path, _count, _size in move:
        target = DEBUG / path.name
        if target.exists():
            continue
        shutil.move(str(path), str(target))
        moved += 1
    print(f"已挪 {moved} 个到 {DEBUG.relative_to(HERE.parent)}。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
