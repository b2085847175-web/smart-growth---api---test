r"""把场景用例 YAML 反向导出成 KB 场景 JSON（和 smart_chat_dev.kb_scene*.json 同结构）。

注意：这是"生成一个新文件"，不会改动任何已有 JSON。

输出结构（与 smart_chat_dev.kb_scene.json 一致）：
    [
      {"_id": {"$oid": "..."}, "key": "SHIPPING_INSURANCE", "name": "运费险服务",
       "description": "...", "example": ["问法1", "问法2"]}
    ]

- `--id-source` 传原始 JSON 时，会把对应场景的 `_id` 一起带上；不传则省略 `_id`。
- 问法字段名用 `--question-field` 指定（example / corpus），默认 example。

用法：
    .\.venv\Scripts\python.exe scripts\export_kb_scene_json_from_cases.py
    .\.venv\Scripts\python.exe scripts\export_kb_scene_json_from_cases.py `
        --source data/scene/kb_scene_miss_cases.yaml --output data/scene/kb_scene_miss_cases.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _read_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _read_json(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError(f"scene json must be a list: {path}")
    return [item for item in data if isinstance(item, dict)]


def _id_by_key(id_source: Path) -> Dict[str, Any]:
    mapping: Dict[str, Any] = {}
    for item in _read_json(id_source):
        key = str(item.get("key") or "").strip()
        if key and item.get("_id") is not None:
            mapping[key] = item["_id"]
    return mapping


def build_scenes(cases: List[Dict[str, Any]], id_map: Dict[str, Any]) -> List[Dict[str, Any]]:
    scenes: List[Dict[str, Any]] = []
    index_by_key: Dict[str, int] = {}
    for case in cases:
        key = str(case.get("scene_key") or "").strip()
        name = str(case.get("scene_name") or "").strip()
        question = str(case.get("question_example") or "").strip()
        if not key or not name or not question:
            continue
        if key not in index_by_key:
            # 字段顺序对齐原始 KB 导出文件：_id -> key -> name -> description -> 问法。
            scene: Dict[str, Any] = {}
            if key in id_map:
                scene["_id"] = id_map[key]
            scene["key"] = key
            scene["name"] = name
            scene["description"] = str(case.get("scene_description") or "").strip()
            scene["_questions"] = []
            scenes.append(scene)
            index_by_key[key] = len(scenes) - 1
        scenes[index_by_key[key]]["_questions"].append(question)
    return scenes


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export scene cases YAML back into a KB scene JSON file."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT / "data" / "scene" / "kb_scene_example_cases.yaml",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "scene" / "kb_scene_example_cases.json",
    )
    parser.add_argument("--question-field", default="example")
    parser.add_argument(
        "--id-source",
        type=Path,
        default=None,
        help="可选：原始 KB JSON，用于按 key 回填 _id。",
    )
    args = parser.parse_args()

    raw = _read_yaml(args.source)
    cases = [case for case in (raw.get("cases") or []) if isinstance(case, dict)]
    id_map = _id_by_key(args.id_source) if args.id_source else {}

    scenes = build_scenes(cases, id_map)
    if not scenes:
        raise SystemExit(f"no scene generated, check cases in {args.source}")

    field = args.question_field
    payload: List[Dict[str, Any]] = []
    for scene in scenes:
        questions = scene.pop("_questions")
        payload.append({**scene, field: questions})

    output_path = args.output.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")

    total_questions = sum(len(scene[field]) for scene in payload)
    with_id = sum(1 for scene in payload if "_id" in scene)
    print(
        f"GENERATED path={output_path} scenes={len(payload)} questions={total_questions} "
        f"field={field} scenes_with_id={with_id}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
