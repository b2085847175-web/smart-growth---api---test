r"""把上一轮场景用例里"没命中"的用例导出成一个独立 YAML，方便单独复跑。

数据来源是 pytest 的 lastfailed 缓存（`.pytest_cache/v/cache/lastfailed`），
里面存的是失败用例的 node id；脚本用 runner 自己的 param id 规则反查回原始用例，
所以不依赖对 id 文本的猜测解析。

用法：
    .\.venv\Scripts\python.exe scripts\export_scene_miss_cases.py
    .\.venv\Scripts\python.exe scripts\export_scene_miss_cases.py `
        --output data/scene/kb_scene_miss_cases.yaml --suite-name kb_scene_miss
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import answer_runner as runner  # noqa: E402

DEFAULT_SOURCES = [
    "data/scene/kb_scene_corpus_cases.yaml",
    "data/scene/kb_scene_example_cases.yaml",
]


def _read_yaml(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _write_yaml(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        yaml.safe_dump(payload, file, allow_unicode=True, sort_keys=False)


def _failed_param_ids(cache_path: Path) -> Set[str]:
    if not cache_path.exists():
        raise SystemExit(f"lastfailed cache not found: {cache_path}")
    with cache_path.open("r", encoding="utf-8") as file:
        raw = json.load(file)
    ids: Set[str] = set()
    for node_id in raw:
        if "[" in node_id and node_id.endswith("]"):
            ids.add(node_id.split("[", 1)[1][:-1])
    return ids


def _collect_misses(source: Path, failed_ids: Set[str]) -> List[Dict[str, Any]]:
    suite_data = _read_yaml(source)
    suite_options = runner._normalize_suite_options(source, suite_data.get("suite") or {})
    suite_name = suite_options["suite_name"]
    mode = suite_options["mode"]

    misses: List[Dict[str, Any]] = []
    for index, case in enumerate(suite_data.get("cases") or [], start=1):
        if not isinstance(case, dict):
            continue
        raw_name = str(case.get("name", "")).strip() or f"case_{index}"
        # 与 runner._load_suite_cases 一致：case name 会带上 YAML 文件名前缀。
        full_case_name = f"{source.stem}::{raw_name}"
        param_id = runner._case_param_id(suite_name, full_case_name, index, mode)
        if param_id not in failed_ids:
            continue
        case_copy = dict(case)
        case_copy["source_case"] = f"{source.name}::{raw_name}"
        misses.append(case_copy)
    return misses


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Export failed scene cases into one YAML.")
    parser.add_argument(
        "--cache",
        type=Path,
        default=ROOT / ".pytest_cache" / "v" / "cache" / "lastfailed",
    )
    parser.add_argument("--source", type=Path, nargs="*", default=None)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "scene" / "kb_scene_miss_cases.yaml",
    )
    parser.add_argument("--suite-name", default="kb_scene_miss")
    args = parser.parse_args()

    failed_ids = _failed_param_ids(args.cache)
    sources = [Path(item) for item in (args.source or DEFAULT_SOURCES)]

    all_misses: List[Dict[str, Any]] = []
    for source in sources:
        misses = _collect_misses(source, failed_ids)
        all_misses.extend(misses)
        print(f"SOURCE {source} misses={len(misses)}")

    if not all_misses:
        raise SystemExit(f"no failed case matched, check cache: {args.cache}")

    output_path = args.output.resolve()
    _write_yaml(output_path, _suite_payload(args.suite_name, all_misses))

    scenes = len({case.get("scene_name") for case in all_misses})
    print(
        f"GENERATED path={output_path} cases={len(all_misses)} scenes={scenes} "
        f"failed_ids_in_cache={len(failed_ids)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
