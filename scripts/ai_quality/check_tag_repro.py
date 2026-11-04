"""核对「标签复现用例」在 AI 质检洞察列表里的实际标签。

背景：``/chat/answer`` 的质检记录（/api/quality-inspection/user-detail）是实时的，
但会话洞察标签（tags[].names / tags[].session_names）由异步任务生成，通常当天看不到。
本脚本按日期 + 店铺把洞察列表拉全量，按 username 前缀筛出复现用例，再按用例顺序
（两个 YAML 串行执行）核对目标标签是否出现。

用法：

    # 先跑用例（见两个 YAML 头部说明），等洞察列表出数据后再执行
    .\\.venv\\Scripts\\python.exe scripts\\ai_quality\\check_tag_repro.py --date 2026-11-02

    # 同一天跑过多次时，用 --since/--until 圈定本轮时间窗（UTC+8）
    ... --date 2026-11-02 --since "2026-11-02 14:00:00" --until "2026-11-02 14:10:00"

输出：``outputs/tag_repro_insight_report.txt``，包含每条用例的实际标签与命中/误标结论。
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from api_object.ai_quality_inspection_api import AIQualityInspectionAPI  # noqa: E402
from api_object.auth_api import AuthAPI  # noqa: E402
from common.http_client import create_http_client  # noqa: E402
from config.context_runtime import load_context_runtime  # noqa: E402

TZ = timezone(timedelta(hours=8))
OUTPUT = ROOT / "outputs" / "tag_repro_insight_report.txt"

SUITES = [
    (
        "address",
        ROOT / "data/answer/daily/ai_quality_tag_address_context_cases.yaml",
        "咨询或修改收货地址、配送地点",
        "session_names",
    ),
    (
        "mismatch",
        ROOT / "data/answer/daily/ai_quality_tag_answer_mismatch_context_cases.yaml",
        "答非所问",
        "names",
    ),
]

ALLOWED_USERNAME_PREFIX = "ans_ai_quality_tag_"


def _day_window(date_text: str) -> tuple[int, int]:
    day = datetime.strptime(date_text, "%Y-%m-%d").replace(tzinfo=TZ)
    return int(day.timestamp()), int((day + timedelta(days=1)).timestamp()) - 1


def _case_names(path: Path) -> List[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [str(case["name"]) for case in data.get("cases") or []]


def _fetch_insights(client, shop_id: str, start: int, end: int) -> List[Dict[str, Any]]:
    api = AIQualityInspectionAPI(client=client)
    records: List[Dict[str, Any]] = []
    page = 1
    while True:
        result = api.get_insight_list(
            shop_ids=shop_id,
            start_time=start,
            end_time=end,
            page=page,
            page_size=100,
        )
        batch = result["records"]
        if not batch:
            break
        records.extend(batch)
        if len(records) >= int(result["total"] or 0):
            break
        page += 1
    return records


def _flatten_tag_values(record: Dict[str, Any], key: str) -> List[str]:
    values: List[str] = []
    for tag in record.get("tags") or []:
        for value in tag.get(key) or []:
            value = str(value).strip()
            if value and value not in values:
                values.append(value)
    return values


def _chat_time(record: Dict[str, Any]) -> float:
    """洞察记录的 start_time/end_time 是查询窗口，不是会话时间；用 chat_time 排运行顺序。"""
    value = record.get("chat_time")
    if value is not None:
        return float(value)
    username = str((record.get("user") or {}).get("dnick") or "")
    match = re.search(r"_(\d{13})_", username)
    return float(match.group(1)) / 1000 if match else 0.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="运行日期，UTC+8，例如 2026-11-02")
    parser.add_argument("--since", help="可选：窗口起点，UTC+8，例如 2026-11-02 14:00:00")
    parser.add_argument("--until", help="可选：窗口终点，UTC+8，例如 2026-11-02 14:10:00")
    parser.add_argument("--shop-id", default="585")
    parser.add_argument("--env", default="dev")
    args = parser.parse_args()

    start, end = _day_window(args.date)
    if args.since:
        start = int(datetime.strptime(args.since, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ).timestamp())
    if args.until:
        end = int(datetime.strptime(args.until, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ).timestamp())
    runtime = load_context_runtime(args.env)
    client = create_http_client(base_url=runtime["api_base_url"], default_headers=runtime["headers"])
    try:
        login = AuthAPI(client=client).login(runtime["login_account"], runtime["login_password"])
        client.set_header("Authorization", f"Bearer {login['access_token']}")
        records = _fetch_insights(client, args.shop_id, start, end)
    finally:
        client.close()

    selected = [
        record
        for record in records
        if str((record.get("user") or {}).get("dnick", "")).startswith(ALLOWED_USERNAME_PREFIX)
    ]
    selected.sort(key=_chat_time)

    expected_cases: List[tuple[str, str, str, str]] = []
    for suite_name, path, target_tag, tag_key in SUITES:
        for case_name in _case_names(path):
            expected_cases.append((suite_name, case_name, target_tag, tag_key))

    lines = [
        f"date={args.date} shop_id={args.shop_id} insight_records={len(records)} "
        f"repro_records={len(selected)} expected_cases={len(expected_cases)}",
    ]
    if len(selected) != len(expected_cases):
        lines.append(
            "警告：复现记录数与用例数不一致（洞察任务可能还没跑完，或当天有其他同前缀数据），"
            "按 start_time 顺序仍然逐条比对，请人工复核对应关系。"
        )

    summary: Dict[str, List[int]] = {}
    for index, (suite_name, case_name, target_tag, tag_key) in enumerate(expected_cases):
        record = selected[index] if index < len(selected) else None
        actual_tags = _flatten_tag_values(record or {}, tag_key)
        expected_hit = "_hit_" in case_name
        actual_hit = target_tag in actual_tags
        ok = actual_hit == expected_hit
        bucket = summary.setdefault(suite_name, [0, 0])
        bucket[0] += 1
        bucket[1] += 1 if ok else 0
        lines.append(
            f"{index + 1:02d} [{suite_name}] expected={'hit' if expected_hit else 'exclude'} "
            f"actual={'hit' if actual_hit else 'exclude'} result={'OK' if ok else 'MISMATCH'} "
            f"case={case_name} tags={actual_tags}"
            + ("" if record else " record=NOT_FOUND")
        )

    lines.append("")
    for suite_name, (total, passed) in summary.items():
        lines.append(f"[{suite_name}] matched={passed}/{total}")

    OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"records={len(records)} selected={len(selected)} out={OUTPUT}")


if __name__ == "__main__":
    main()
