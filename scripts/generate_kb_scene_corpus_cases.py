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


def _read_json(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError(f"scene json must be a list, got {type(data).__name__}: {path}")
    return [item for item in data if isinstance(item, dict)]


def _write_yaml(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        yaml.safe_dump(payload, file, allow_unicode=True, sort_keys=False)


def _suite_payload(suite_name: str, cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "suite": {
            "name": suite_name,
            "mode": "sequential",
            "quality": True,
            "match_score": False,
            "final_reply_equals_chat": False,
            "turn_interval_seconds": 1,
            "quality_retries": 10,
            "quality_retry_interval_seconds": 2,
            "assertions": True,
        },
        "target_env": "dev",
        "cases": cases,
    }


def _build_case(
    scene: Dict[str, Any],
    *,
    scene_index: int,
    question_index: int,
    question: str,
) -> Dict[str, Any]:
    scene_key = str(scene.get("key") or "UNKNOWN").strip() or "UNKNOWN"
    scene_name = str(scene.get("name") or "").strip()
    return {
        "name": f"{scene_key}_{scene_index:03d}_{question_index:02d}",
        "scene_key": scene_key,
        "scene_name": scene_name,
        "scene_description": str(scene.get("description") or "").strip(),
        "question_example": question,
        "turns": [
            {
                "question": question,
                "expect": {
                    "scene": scene_name,
                },
            }
        ],
    }


def build_cases(
    scenes: List[Dict[str, Any]],
    *,
    question_field: str = "corpus",
) -> List[Dict[str, Any]]:
    cases: List[Dict[str, Any]] = []
    for scene_index, scene in enumerate(scenes, start=1):
        scene_name = str(scene.get("name") or "").strip()
        # 问法数组为空的场景不产出用例；name 为空时也无法断言场景，一并跳过。
        if not scene_name:
            continue
        questions = [
            str(item).strip()
            for item in (scene.get(question_field) or [])
            if str(item).strip()
        ]
        if not questions:
            continue
        for question_index, question in enumerate(questions, start=1):
            cases.append(
                _build_case(
                    scene,
                    scene_index=scene_index,
                    question_index=question_index,
                    question=question,
                )
            )
    return cases


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate /chat/answer scene assertion YAML from KB scene corpus json."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT / "smart_chat_dev.kb_scene.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "scene" / "kb_scene_corpus_cases.yaml",
    )
    parser.add_argument("--suite-name", default="kb_scene_corpus")
    parser.add_argument(
        "--question-field",
        default="corpus",
        help="源文件里存放问法的字段名，例如 corpus 或 example。",
    )
    args = parser.parse_args()

    scenes = _read_json(args.source)
    cases = build_cases(scenes, question_field=args.question_field)
    if not cases:
        raise SystemExit(
            f"no case generated, check field {args.question_field!r} in {args.source}"
        )

    output_path = args.output.resolve()
    _write_yaml(output_path, _suite_payload(args.suite_name, cases))

    scene_total = len(scenes)
    scene_with_corpus = len({case["scene_key"] for case in cases})
    print(
        f"GENERATED path={output_path} field={args.question_field} scenes={scene_total} "
        f"scenes_with_questions={scene_with_corpus} cases={len(cases)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
