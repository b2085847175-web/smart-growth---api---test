"""按买家昵称，把人工整理的质检问题清单对应到线上质检记录，并抓回聊天记录。

背景：``extract_xlsx_rows.py`` 从 xlsx 抽出的每行只有买家昵称（有些还带脱敏），
没有可用 ID。而质检列表接口 ``/api/ai-quality-inspection/list`` 只支持
``shop_ids`` + 时间窗 + ``has_issues``，**不支持按 ID/昵称过滤**，所以只能：

1. 按店铺 + 时间窗把当天的有问题的记录全量拉下来；
2. 在客户端用 ``record["user"]["dnick"]`` 与 xlsx 里的昵称做精确匹配。

昵称就是质检后台显示的那个字符串（含 ``超******3`` 这种脱敏形式），实测与
``user.dnick`` 逐字符一致，所以精确匹配可行。

两阶段，中间留人工确认：

- ``--stage match``（默认）：只拉记录 + 匹配，输出 ``match_report.json`` 并打印，
  **不抓聊天记录**。昵称匹配是这条链路最脆弱的一环，先看报告再决定。
- ``--stage fetch``：在匹配结果基础上调 ``/api/users/{id}/messages`` 抓会话，
  输出 ``matched.json``，供 ``generate_cases_from_matches.py`` 生成 YAML。

示例：

    .\\.venv\\Scripts\\python.exe scripts\\ai_quality\\fetch_cases_by_nickname.py
    .\\.venv\\Scripts\\python.exe scripts\\ai_quality\\fetch_cases_by_nickname.py --stage fetch
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api_object.user_messages_api import UserMessagesAPI  # noqa: E402
from scripts.ai_quality.export_chat_records import (  # noqa: E402
    _build_entry,
    access_token_for,
    build_client,
    list_quality_records,
    resolve_runtime,
)

DEFAULT_ROWS = ROOT / "outputs" / "ai_quality_xlsx" / "rows.json"
DEFAULT_OUTPUT_DIR = ROOT / "outputs" / "ai_quality_xlsx"

# 羽素在 console 的 5 个店
YUSU_SHOP_IDS = "917,926,927,928,941"

# 每份源清单对应的查询时间窗（秒级，本地时区）。
#
# 9/14 那份的会话就在 9/14 当天（截图里的搜索框是 2026-09-14 起）。
# 9/16 那份虽然文件名叫 9/16，但 9 张截图里的会话时间全是 2026/9/15，
# 所以窗口开成 9/15 00:00 - 9/16 23:59 两头都兜住。
SOURCE_WINDOWS: Dict[str, List[Tuple[int, int]]] = {
    "2026-09-14": [(1789315200, 1789401599)],
    "2026-09-16": [(1789401600, 1789574399)],
}


def load_rows(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("rows") or []
    for row in rows:
        # 9/14 的昵称来自 xlsx D 列；9/16 的 D 列是空的，由人工读截图补在 nickname_ocr。
        row["match_key"] = row.get("nickname") or row.get("nickname_ocr") or ""
    return rows


def pull_records(client, source_date: str) -> List[Dict[str, Any]]:
    """按该源清单的时间窗把有问题的质检记录全量拉下来。"""
    collected: List[Dict[str, Any]] = []
    seen: set = set()
    for start_time, end_time in SOURCE_WINDOWS.get(source_date, []):
        result = list_quality_records(
            client,
            shop_ids=YUSU_SHOP_IDS,
            start_time=start_time,
            end_time=end_time,
            has_issues=True,
        )
        print(
            f"  [{source_date}] 窗口 {start_time}-{end_time}: "
            f"code={result['code']} total={result['total']} 拉到 {len(result['records'])} 条"
        )
        if result["code"] != 200:
            print(f"       服务端返回异常: {result['message']}")
        for record in result["records"]:
            record_id = str(record.get("_id") or "")
            if record_id and record_id in seen:
                continue
            if record_id:
                seen.add(record_id)
            collected.append(record)
    return collected


def nickname_of(record: Dict[str, Any]) -> str:
    return str((record.get("user") or {}).get("dnick") or "").strip()


def match_rows(
    rows: List[Dict[str, Any]], records_by_source: Dict[str, List[Dict[str, Any]]]
) -> List[Dict[str, Any]]:
    """给每行找出候选记录。精确匹配优先，被截断的昵称退化成前缀匹配。"""
    results: List[Dict[str, Any]] = []
    for row in rows:
        source_date = row["source_date"]
        key = row["match_key"]
        pool = records_by_source.get(source_date, [])

        exact = [r for r in pool if nickname_of(r) == key] if key else []
        prefix = []
        if not exact and key and row.get("nickname_truncated"):
            prefix = [r for r in pool if nickname_of(r).startswith(key)]

        candidates = exact or prefix
        results.append(
            {
                "source_date": source_date,
                "excel_row": row["excel_row"],
                "match_key": key,
                "match_mode": "exact" if exact else ("prefix" if prefix else "none"),
                "issue_desc": row.get("issue_desc", ""),
                "suggestion": row.get("suggestion", ""),
                "screenshot": row.get("screenshot", ""),
                "candidate_count": len(candidates),
                "candidates": [summarize_record(r) for r in candidates],
            }
        )
    return results


def summarize_record(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "record_id": record.get("_id"),
        "request_id": record.get("request_id"),
        "shop_id": record.get("shop_id"),
        "shop_name": record.get("shop_name"),
        "chat_time": record.get("chat_time"),
        "start_time": record.get("start_time"),
        "end_time": record.get("end_time"),
        "nickname": nickname_of(record),
        "user_id": (record.get("user") or {}).get("id"),
        "worker": (record.get("worker") or {}).get("account"),
        "issue_summary": record.get("summary"),
    }


def print_report(matches: List[Dict[str, Any]]) -> None:
    hit = [m for m in matches if m["candidate_count"]]
    multi = [m for m in hit if m["candidate_count"] > 1]
    print()
    print("=" * 78)
    print(f"匹配结果：{len(hit)}/{len(matches)} 行命中，其中 {len(multi)} 行一对多")
    print("=" * 78)
    for m in matches:
        marker = "OK  " if m["candidate_count"] == 1 else ("多  " if m["candidate_count"] else "MISS")
        print(
            f"{marker} [{m['source_date']} 行{m['excel_row']:>2}] {m['match_key'] or '(空)'}"
            f"  ({m['match_mode']}, {m['candidate_count']} 条)"
        )
        for c in m["candidates"]:
            print(
                f"        {c['shop_id']} {c['shop_name']} | {c['user_id']} | "
                f"chat_time={c['chat_time']} | {c['record_id']}"
            )
        if not m["candidate_count"]:
            print(f"        问题描述: {m['issue_desc'][:56]}")


def main() -> int:
    parser = argparse.ArgumentParser(description="按昵称匹配质检记录并抓聊天记录。")
    parser.add_argument("--rows", default=str(DEFAULT_ROWS), help="extract_xlsx_rows.py 产出的 rows.json")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--env", default="console", help="质检数据在正式环境，默认 console")
    parser.add_argument(
        "--stage",
        choices=["match", "fetch"],
        default="match",
        help="match=只匹配出报告；fetch=继续抓聊天记录",
    )
    args = parser.parse_args()

    rows = load_rows(Path(args.rows))
    print(f"读入 {len(rows)} 行清单")

    runtime = resolve_runtime(args.env)
    token = access_token_for(runtime)
    client = build_client(runtime, token)
    print(f"质检环境: {runtime['target_env']} {runtime['base_url']}")

    source_dates = sorted({row["source_date"] for row in rows})
    records_by_source: Dict[str, List[Dict[str, Any]]] = {}
    print("\n拉取质检记录:")
    for source_date in source_dates:
        records_by_source[source_date] = pull_records(client, source_date)
        nicknames = {nickname_of(r) for r in records_by_source[source_date] if nickname_of(r)}
        print(f"        -> 去重后 {len(nicknames)} 个不同昵称")

    matches = match_rows(rows, records_by_source)
    print_report(matches)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "match_report.json"
    report_path.write_text(
        json.dumps({"matches": matches}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n匹配报告 -> {report_path}")

    if args.stage == "match":
        print("\n（--stage match 到此为止，确认无误后加 --stage fetch 继续抓聊天记录）")
        return 0

    # ---- fetch ----
    messages_api = UserMessagesAPI(client=client)
    matched_records: List[Dict[str, Any]] = []
    seen_ids: set = set()
    for m in matches:
        if m["candidate_count"] != 1:
            continue
        record = None
        for candidate in records_by_source[m["source_date"]]:
            if str(candidate.get("_id")) == str(m["candidates"][0]["record_id"]):
                record = candidate
                break
        if record is None:
            continue
        record_id = str(record.get("_id"))
        if record_id in seen_ids:
            continue
        seen_ids.add(record_id)
        entry = _build_entry(record, messages_api)
        entry["source_date"] = m["source_date"]
        entry["excel_row"] = m["excel_row"]
        entry["xlsx_issue_desc"] = m["issue_desc"]
        entry["xlsx_suggestion"] = m["suggestion"]
        matched_records.append(entry)
        status = entry["transcript_status"]
        print(
            f"  抓取 {record_id} | {len(entry['transcript'])} 条消息 | "
            f"status={status.get('status_code')} {status.get('message') or ''}"
        )

    matched_path = output_dir / "matched.json"
    matched_path.write_text(
        json.dumps(
            {
                "env": runtime["target_env"],
                "base_url": runtime["base_url"],
                "shop_ids": YUSU_SHOP_IDS,
                "record_count": len(matched_records),
                "records": matched_records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n抓到 {len(matched_records)} 条会话 -> {matched_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
