"""Allure 报告辅助：统一挂载用例元信息和质检附件。

没装 allure-pytest（或没通过 run_tests.py --allure 运行）时，这些函数全部降级为空操作，
pytest 执行不受任何影响。报告里每个用例会带上：suite / 用例名 / 环境 / 账号，
每一轮追加提问、AI 回复、命中场景和质检记录附件。
"""

from typing import Any, Dict, Iterable, List, Optional

try:  # pragma: no cover - 取决于环境是否安装 allure-pytest
    import allure
except ImportError:  # pragma: no cover
    allure = None


EPIC = "AI 客服问答"
FEATURE = "/chat/answer"


def enabled() -> bool:
    """allure-pytest 是否可用。"""
    return allure is not None


def _trim(text: Any, limit: int = 4000) -> str:
    value = str(text if text is not None else "")
    if len(value) <= limit:
        return value
    return f"{value[:limit]}... (已截断，共 {len(value)} 字)"


def case_metadata(
    suite_name: str,
    case_name: str,
    target_env: str,
    username: str,
    questions: Iterable[str],
) -> None:
    """挂载用例级元信息：报告里按 suite 分组，标题用用例名。"""
    if allure is None:
        return

    question_list: List[str] = [str(item) for item in questions]
    allure.dynamic.epic(EPIC)
    allure.dynamic.feature(suite_name)
    allure.dynamic.story(case_name)
    allure.dynamic.title(case_name)
    allure.dynamic.description("\n".join(question_list))
    allure.dynamic.parameter("target_env", target_env)
    allure.dynamic.parameter("username", username)
    allure.dynamic.parameter("turns", len(question_list))


def attach_question(turn_index: int, question: str) -> None:
    if allure is None:
        return
    allure.attach(_trim(question), name=f"第{turn_index}轮-提问", attachment_type=allure.attachment_type.TEXT)


def attach_reply(turn_index: int, chat_reply: str) -> None:
    if allure is None:
        return
    allure.attach(_trim(chat_reply), name=f"第{turn_index}轮-AI回复", attachment_type=allure.attachment_type.TEXT)


def attach_scene_hits(turn_index: int, scenes: List[str], required: bool) -> None:
    """挂载命中场景。为空且 require_scene_hit 开着时，这里就是断言失败的原因。"""
    if allure is None:
        return

    if scenes:
        content = "\n".join(scenes)
    else:
        content = "命中场景为空（stats.scene_knowledge 没有值）"
        if not required:
            content += "，本用例已通过 require_scene_hit: false 豁免"

    allure.attach(content, name=f"第{turn_index}轮-命中场景", attachment_type=allure.attachment_type.TEXT)


def attach_quality_record(turn_index: int, normalized_record: Dict[str, Any]) -> None:
    """挂载质检记录摘要（只取断言用得到的字段，避免报告过大）。"""
    if allure is None:
        return

    import json

    summary: Dict[str, Any] = {
        "level": normalized_record.get("level"),
        "categories": normalized_record.get("categories"),
        "命中场景": normalized_record.get("stats_map", {}).get("scene_knowledge", []),
        "stats": normalized_record.get("stats_map"),
        "details": normalized_record.get("details_map"),
        "action_types": normalized_record.get("action_types"),
        "forward_scenes": normalized_record.get("forward_scenes"),
        "final_reply": normalized_record.get("final_reply"),
    }
    allure.attach(
        json.dumps(summary, ensure_ascii=False, indent=2),
        name=f"第{turn_index}轮-质检记录",
        attachment_type=allure.attachment_type.JSON,
    )


def attach_failure_detail(name: str, detail: Optional[str]) -> None:
    if allure is None or not detail:
        return
    allure.attach(_trim(detail), name=name, attachment_type=allure.attachment_type.TEXT)
