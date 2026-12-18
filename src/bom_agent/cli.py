"""命令行入口：python -m bom_agent.cli analyze <工程目录|BOM.csv> [--out 报告.md]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .dataset import load_dataset
from .eco import generate_eco
from .eprj3 import load_bom


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bom-agent", description="断供替代与降本改版 Agent")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("analyze", help="分析 .eprj3 工程或 CSV BOM，生成 ECO 报告")
    p.add_argument("path", help=".eprj3 工程目录 / .esch2 文件 / BOM.csv")
    p.add_argument("--out", default="", help="报告输出路径（默认打印到 stdout）")
    p.add_argument("--dataset", default="", help="自定义数据集快照路径")
    args = parser.parse_args(argv)

    bom = load_bom(args.path)
    ds = load_dataset(args.dataset or None)
    report = generate_eco(bom, ds, project_name=Path(args.path).name)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"ECO 报告已写入 {args.out}（BOM {len(bom)} 行）")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
