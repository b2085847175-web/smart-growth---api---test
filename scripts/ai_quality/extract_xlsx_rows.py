"""从人工整理的质检问题 xlsx 里抽出每行数据与嵌入的质检后台截图。

用途：给 ``fetch_cases_by_nickname.py`` 提供输入 —— 每行的买家昵称 + 问题描述，
用于回线上质检系统里定位到具体记录。

用 stdlib（``zipfile`` + ``xml.etree.ElementTree``）解析 xlsx，不引入 openpyxl：
``requirements.txt`` 里 openpyxl/pandas 是注释状态，说明这条链路不想背这个依赖。
xlsx 本质是 zip，表在 ``xl/worksheets/sheet1.xml``，字符串在 ``xl/sharedStrings.xml``。

截图：WPS 的 ``=DISPIMG("ID_xxx",1)`` 单元格只是个引用，真正的图片在
``xl/media/`` 下，靠 ``xl/cellimages.xml``（ID -> rId）加
``xl/_rels/cellimages.xml.rels``（rId -> media 路径）两步映射才能对上。

输出：
- ``outputs/ai_quality_xlsx/rows.json``      每行结构化数据 + 截图相对路径
- ``outputs/ai_quality_xlsx/<日期>/row<行号>.png``  导出的截图

示例：

    .\\.venv\\Scripts\\python.exe scripts\\ai_quality\\extract_xlsx_rows.py
    .\\.venv\\Scripts\\python.exe scripts\\ai_quality\\extract_xlsx_rows.py --print-rows
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_SOURCES: List[Dict[str, str]] = [
    {"path": r"E:\智言客服\智言客服ai质检\9月14号.xlsx", "date": "2026-09-14"},
    {"path": r"E:\智言客服\智言客服ai质检\9月16号羽素AI质检问题.xlsx", "date": "2026-09-16"},
]
DEFAULT_OUTPUT_DIR = ROOT / "outputs" / "ai_quality_xlsx"

# 列位置：A 公司 / B 店铺 / C 平台 / D 用户ID(买家昵称) / E 问题类型 / F 问题描述
# G 图片 / I 修改意见 / J 是否处理
COLUMNS: Dict[str, str] = {
    "company": "A",
    "shop": "B",
    "platform": "C",
    "nickname": "D",
    "issue_type": "E",
    "issue_desc": "F",
    "screenshot": "G",
    "suggestion": "I",
}

DISPIMG_PATTERN = re.compile(r'DISPIMG\(\s*"([^"]+)"')


def _local(tag: str) -> str:
    """去掉 XML 命名空间，只留标签名。"""
    return tag.split("}")[-1]


def _shared_strings(archive: zipfile.ZipFile) -> List[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    values: List[str] = []
    for node in root:
        values.append("".join(t.text or "" for t in node.iter() if _local(t.tag) == "t"))
    return values


def _cell_text(cell: ET.Element, shared: List[str]) -> Optional[str]:
    """取单元格的文本值，兼容共享字符串与内联字符串。"""
    cell_type = cell.get("t")
    for child in cell:
        name = _local(child.tag)
        if name == "v":
            value = child.text
            if cell_type == "s" and value is not None:
                try:
                    return shared[int(value)]
                except (ValueError, IndexError):
                    return value
            return value
        if name == "is":
            return "".join(t.text or "" for t in child.iter() if _local(t.tag) == "t")
    return None


def _row_cells(row: ET.Element, shared: List[str]) -> Dict[str, str]:
    """把一行转成 {列字母: 文本}，空值不收录。"""
    cells: Dict[str, str] = {}
    for cell in row:
        if _local(cell.tag) != "c":
            continue
        ref = cell.get("r") or ""
        column = "".join(ch for ch in ref if ch.isalpha())
        value = _cell_text(cell, shared)
        if value is not None and str(value).strip():
            cells[column] = str(value).strip()
    return cells


def _dispimg_id(value: Optional[str]) -> Optional[str]:
    """从 ``=DISPIMG("ID_xxx",1)`` 里取出那个 ID。"""
    if not value:
        return None
    match = DISPIMG_PATTERN.search(value)
    return match.group(1) if match else None


def _cell_image_targets(archive: zipfile.ZipFile) -> Dict[str, str]:
    """``xl/cellimages.xml`` + rels -> {DISPIMG ID: zip 内的 media 路径}。"""
    if "xl/cellimages.xml" not in archive.namelist():
        return {}

    relationships: Dict[str, str] = {}
    rels_name = "xl/_rels/cellimages.xml.rels"
    if rels_name in archive.namelist():
        rels_root = ET.fromstring(archive.read(rels_name))
        for rel in rels_root:
            rel_id = rel.get("Id")
            target = rel.get("Target")
            if rel_id and target:
                relationships[rel_id] = target

    targets: Dict[str, str] = {}
    root = ET.fromstring(archive.read("xl/cellimages.xml"))
    for pic in root.iter():
        if _local(pic.tag) != "pic":
            continue
        image_name: Optional[str] = None
        embed_id: Optional[str] = None
        for node in pic.iter():
            node_tag = _local(node.tag)
            if node_tag == "cNvPr" and node.get("name"):
                image_name = node.get("name")
            if node_tag == "blip":
                for key, value in node.attrib.items():
                    if _local(key) == "embed":
                        embed_id = value
        if not image_name or not embed_id:
            continue
        target = relationships.get(embed_id)
        if not target:
            continue
        # rels 里的相对路径形如 media/image9.png，落在 xl/ 下；也可能写成 ../media/x
        normalized = target.replace("\\", "/")
        while normalized.startswith("../"):
            normalized = normalized[3:]
        targets[image_name] = normalized if normalized.startswith("xl/") else f"xl/{normalized}"
    return targets


def extract_workbook(path: Path, date_tag: str, output_dir: Path) -> List[Dict[str, Any]]:
    """抽出一个 xlsx 的全部数据行，并把截图导出到 output_dir/date_tag/。"""
    if not path.exists():
        raise FileNotFoundError(f"找不到源文件: {path}")

    image_dir = output_dir / date_tag
    image_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(path) as archive:
        shared = _shared_strings(archive)
        image_targets = _cell_image_targets(archive)
        sheet_names = sorted(
            name for name in archive.namelist() if name.startswith("xl/worksheets/sheet")
        )
        if not sheet_names:
            raise ValueError(f"{path} 里没有工作表")
        sheet_root = ET.fromstring(archive.read(sheet_names[0]))

        rows: List[Dict[str, Any]] = []
        for row in sheet_root.iter():
            if _local(row.tag) != "row":
                continue
            row_number = int(row.get("r") or 0)
            if row_number <= 1:  # 第 1 行是表头
                continue
            cells = _row_cells(row, shared)
            if not any(cells.get(col) for col in ("D", "E", "F")):
                # 昵称/问题类型/问题描述全空，视为空行
                continue

            record: Dict[str, Any] = {
                "source_file": path.name,
                "source_date": date_tag,
                "excel_row": row_number,
            }
            for key, column in COLUMNS.items():
                if key == "screenshot":
                    continue
                record[key] = cells.get(column, "")

            dispimg_id = _dispimg_id(cells.get(COLUMNS["screenshot"]))
            record["dispimg_id"] = dispimg_id or ""
            record["screenshot"] = ""
            if dispimg_id:
                target = image_targets.get(dispimg_id)
                if target and target in archive.namelist():
                    suffix = Path(target).suffix or ".png"
                    image_path = image_dir / f"row{row_number}{suffix}"
                    image_path.write_bytes(archive.read(target))
                    record["screenshot"] = str(image_path.relative_to(output_dir)).replace("\\", "/")
            rows.append(record)

    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="抽出质检问题 xlsx 的行数据与截图。")
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="输出目录，默认 outputs/ai_quality_xlsx",
    )
    parser.add_argument("--print-rows", action="store_true", help="打印抽出的每一行")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    all_rows: List[Dict[str, Any]] = []
    for source in DEFAULT_SOURCES:
        rows = extract_workbook(Path(source["path"]), source["date"], output_dir)
        with_shot = sum(1 for r in rows if r["screenshot"])
        nicknamed = sum(1 for r in rows if r["nickname"])
        print(
            f"{source['date']}  {Path(source['path']).name}: "
            f"{len(rows)} 行，其中有昵称 {nicknamed} 行，导出截图 {with_shot} 张"
        )
        all_rows.extend(rows)

    rows_path = output_dir / "rows.json"
    rows_path.write_text(
        json.dumps(
            {"sources": DEFAULT_SOURCES, "row_count": len(all_rows), "rows": all_rows},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n合计 {len(all_rows)} 行 -> {rows_path}")

    if args.print_rows:
        print()
        for row in all_rows:
            print(
                f"  [{row['source_date']} 行{row['excel_row']}] "
                f"昵称={row['nickname'] or '(空)'} | {row['issue_desc'][:48]}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
