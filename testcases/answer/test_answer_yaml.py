"""Config-driven /chat/answer test entrypoint (regression + unit tests).

One file replaces the previous per-purpose wrapper files. Each named "entry"
maps to data YAML files in ``data/answer``. The active entry is selected with
the ``ANSWER_ENTRY`` environment variable (default: regression).

Entries are centrally registered in ``config/answer_entries.py``.
"""

import datetime
import os
import re
from pathlib import Path
from typing import Any, Dict, List

import pytest

from api_object.chat_api import ChatAPI
from common import answer_runner as runner
from config.answer_entries import ANSWER_ENTRIES, ENTRY_SUITE_DEFAULTS, REGRESSION_ENTRY


def _selected_entry() -> str:
    entry = os.getenv("ANSWER_ENTRY", REGRESSION_ENTRY).strip().lower()
    if entry not in ANSWER_ENTRIES:
        raise ValueError(
            f"unknown ANSWER_ENTRY={entry!r}; available={sorted(ANSWER_ENTRIES)}"
        )
    return entry


def _answer_entry_items() -> List[Any]:
    """Load pytest params for the selected entry."""
    entry = _selected_entry()
    original = runner.ANSWER_DATA_FILES
    original_defaults = runner.ANSWER_SUITE_DEFAULTS
    runner.ANSWER_DATA_FILES = ANSWER_ENTRIES[entry]
    runner.ANSWER_SUITE_DEFAULTS = ENTRY_SUITE_DEFAULTS[entry]
    try:
        return runner._answer_items()
    finally:
        runner.ANSWER_DATA_FILES = original
        runner.ANSWER_SUITE_DEFAULTS = original_defaults


def _run_answer_item(answer_item: Dict[str, Any]) -> None:
    if answer_item["kind"] == "parallel_suite":
        runner._run_parallel_suite(answer_item["suite"])
        return
    suite = answer_item["suite"]
    case_data = answer_item["case"]
    if suite["mode"] == "stability":
        runner._run_stability_case(suite, case_data)
        return
    runner._run_case_with_client(suite, case_data)


@pytest.mark.parametrize("answer_item", _answer_entry_items())
def test_answer_yaml(answer_item: Dict[str, Any]) -> None:
    """Unified /chat/answer entrypoint driven by ANSWER_ENTRY env var."""
    _run_answer_item(answer_item)


# ---------------------------------------------------------------------------
# Unit tests for ChatAPI and answer assertion logic (no network required)
# ---------------------------------------------------------------------------
from common.answer_runner import (
    _assert_quality_record,
    _assert_scene_hit,
    _effective_runtime,
    _load_suite_cases,
    _resolve_case_files,
    _run_answer_case,
    _scene_hit_required,
)
from common.case_order import fill_last_order_create_time
from config.project_env import resolve_suite_target_env


class _Response:
    status_code = 200

    @staticmethod
    def json() -> Dict[str, Any]:
        return {"code": 200, "data": {}}


class _RecordingClient:
    def __init__(self) -> None:
        self.payload: Dict[str, Any] = {}

    def post(self, endpoint: str, json: Dict[str, Any]) -> _Response:
        self.payload = json
        return _Response()


class _RejectedChatAPI:
    @staticmethod
    def chat_answer(**kwargs: Any) -> Dict[str, Any]:
        return {
            "status_code": 422,
            "data": {"detail": "invalid request"},
        }


def _chat_kwargs(**overrides: Any) -> Dict[str, Any]:
    """新契约要求显式传店铺、平台和用户身份字段。"""
    kwargs: Dict[str, Any] = {
        "account": "account",
        "platform": "tmall",
        "shop_id": "585",
        "shop_name": "shop_585",
        "username": "tmall_user",
        "dnick": "tmall_user",
        "uid": "tmall_user",
        "messages": [],
    }
    kwargs.update(overrides)
    return kwargs


def test_chat_answer_requires_millisecond_message_timestamps() -> None:
    client = _RecordingClient()
    api = ChatAPI(client=client)

    api.chat_answer(
        **_chat_kwargs(
            messages=[
                {"role": "user", "content": "millis", "created_at": 1793326753423},
                {"role": "user", "content": "missing"},
            ]
        )
    )

    timestamps = [message["created_at"] for message in client.payload["messages"]]
    assert timestamps[0] == 1793326753423
    assert all(isinstance(timestamp, int) for timestamp in timestamps)
    # 缺省按当前毫秒时间补齐
    assert timestamps[1] >= 1_000_000_000_000

    # 秒级时间戳不再兼容，直接拒绝
    with pytest.raises(ValueError, match="millisecond"):
        api.chat_answer(
            **_chat_kwargs(
                messages=[{"role": "user", "content": "seconds", "created_at": 1793326753}]
            )
        )


def test_chat_answer_sends_identity_fields_as_given() -> None:
    client = _RecordingClient()
    api = ChatAPI(client=client)

    api.chat_answer(**_chat_kwargs(dnick="nick_a", uid="uid_a"))

    assert client.payload["username"] == "tmall_user"
    assert client.payload["dnick"] == "nick_a"
    assert client.payload["uid"] == "uid_a"


def test_chat_answer_requires_explicit_identity_fields() -> None:
    api = ChatAPI(client=_RecordingClient())

    with pytest.raises(TypeError):
        api.chat_answer(account="account", messages=[])


def test_context_relative_times_are_resolved_against_now(monkeypatch: Any) -> None:
    fixed_now = 1_800_000_000.0
    monkeypatch.setattr(runner.time, "time", lambda: fixed_now)

    normalized = runner._normalize_context_messages(
        [
            {"role": "user", "content": "old", "created_at": "-24h"},
            {"role": "assistant", "content": "mid", "created_at": "-90m"},
            {"role": "user", "content": "now", "created_at": "now"},
        ],
        "relative_time_case",
    )
    prepared = runner._prepare_context_messages(normalized)

    assert [message["created_at"] for message in prepared] == [
        int((fixed_now - 24 * 3600) * 1000),
        int((fixed_now - 90 * 60) * 1000),
        int(fixed_now * 1000),
    ]


def test_context_invalid_relative_time_is_rejected() -> None:
    with pytest.raises(ValueError, match="relative time"):
        runner._normalize_context_messages(
            [{"role": "user", "content": "bad", "created_at": "-48hours-ago"}],
            "invalid_relative_case",
        )


def test_context_numeric_seconds_timestamp_is_rejected() -> None:
    with pytest.raises(ValueError, match="millisecond"):
        runner._normalize_context_messages(
            [{"role": "user", "content": "old", "created_at": 1793326753}],
            "seconds_timestamp_case",
        )


def test_context_absolute_datetime_is_parsed_as_utc8() -> None:
    normalized = runner._normalize_context_messages(
        [{"role": "user", "content": "old", "created_at": "2026-10-20 10:00"}],
        "absolute_time_case",
    )
    prepared = runner._prepare_context_messages(normalized)

    expected = int(
        datetime.datetime(
            2026, 10, 20, 10, 0,
            tzinfo=datetime.timezone(datetime.timedelta(hours=8)),
        ).timestamp() * 1000
    )
    assert prepared[0]["created_at"] == expected


def test_forward_transfer_message_is_available_for_history() -> None:
    """forward 没有 sendMessage，但 transfer_msg 应能作为 AI 回复写回多轮上下文。"""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "forward",
                    "payload": {"scene": "售前", "transfer_msg": "好的，给您转接高级客服"},
                }
            ]
        }
    }

    messages = ChatAPI.extract_transfer_messages(response, response_received_at=123.5)

    assert messages == [
        {"role": "assistant", "content": "好的，给您转接高级客服", "created_at": 123500}
    ]


def test_forward_only_response_is_an_effective_response() -> None:
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "forward",
                    "payload": {"scene": "瀹㈣瘔"},
                }
            ]
        }
    }

    assert ChatAPI.extract_assistant_messages(response) == []
    assert ChatAPI.extract_action_types(response) == ["forward"]
    assert ChatAPI.has_effective_response(response)


def test_invalid_forward_is_not_effective() -> None:
    """Forward without scene in payload should not be effective."""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "forward",
                    "payload": {},
                }
            ]
        }
    }

    assert not ChatAPI.has_effective_response(response)


@pytest.mark.parametrize("scene", ["", "   ", "\t\n"])
def test_forward_with_whitespace_scene_is_not_effective(scene: str) -> None:
    """Forward with only whitespace scene should not be effective."""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "forward",
                    "payload": {"scene": scene},
                }
            ]
        }
    }

    assert not ChatAPI.has_effective_response(response)


def test_send_message_without_content_is_not_effective() -> None:
    """sendMessage without actual content should not be effective."""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "sendMessage",
                    "payload": {},
                }
            ]
        }
    }

    assert not ChatAPI.has_effective_response(response)


@pytest.mark.parametrize("content", ["", "   ", "\t\n"])
def test_send_message_with_whitespace_only_is_not_effective(content: str) -> None:
    """sendMessage with only whitespace should not be effective."""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "sendMessage",
                    "payload": {
                        "contentType": "text",
                        "content": content,
                    },
                }
            ]
        }
    }

    assert not ChatAPI.has_effective_response(response)


@pytest.mark.parametrize("payload", [None, "invalid", []])
def test_non_mapping_action_payload_is_not_effective(payload: Any) -> None:
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "sendMessage",
                    "payload": payload,
                }
            ]
        }
    }

    assert ChatAPI.extract_ai_reply(response) is None
    assert ChatAPI.extract_assistant_messages(response) == []
    assert not ChatAPI.has_effective_response(response)


def test_unknown_action_is_not_effective() -> None:
    """Unknown action types should not be considered effective."""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "unknownActionType",
                    "payload": {"content": "unexpected"},
                }
            ]
        }
    }

    assert not ChatAPI.has_effective_response(response)


def test_send_message_with_content_is_effective() -> None:
    """sendMessage with text content is effective even if not in assistant_messages."""
    response = {
        "data": {
            "ai_actions": [
                {
                    "actionType": "sendMessage",
                    "payload": {
                        "contentType": "text",
                        "content": "浣犲ソ",
                    },
                }
            ]
        }
    }

    assert ChatAPI.has_effective_response(response)


def _quality_record(final_reply: Any = None) -> Dict[str, Any]:
    return {
        "final_reply": final_reply,
        "level": None,
        "categories": [],
        "stats_map": {},
        "details_map": {},
        "action_types": [],
        "forward_scenes": [],
    }


def _chat_response(action_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "data": {
            "ai_actions": [
                {
                    "actionType": action_type,
                    "payload": payload,
                }
            ]
        }
    }


def test_empty_replies_are_allowed_for_forward_response() -> None:
    _assert_quality_record(
        "forward-only",
        {},
        _quality_record(),
        "",
        True,
        _chat_response("forward", {"scene": "瀹㈣瘔"}),
    )


def test_empty_replies_are_rejected_without_forward_response() -> None:
    with pytest.raises(AssertionError, match="response is not a forward action"):
        _assert_quality_record(
            "empty-send-message",
            {},
            _quality_record(),
            "",
            True,
            _chat_response("sendMessage", {"contentType": "text", "content": ""}),
        )


def test_one_empty_reply_is_rejected() -> None:
    with pytest.raises(AssertionError, match="chat reply and quality final_reply mismatch"):
        _assert_quality_record(
            "reply-mismatch",
            {},
            _quality_record(),
            "chat reply",
            True,
            _chat_response("sendMessage", {"contentType": "text", "content": "chat reply"}),
        )


def _scene_record(scenes: Any) -> Dict[str, Any]:
    record = _quality_record()
    record["stats_map"] = {"scene_knowledge": list(scenes)}
    return record


def test_scene_hit_fails_when_scene_knowledge_is_empty() -> None:
    with pytest.raises(AssertionError, match="命中场景为空"):
        _assert_scene_hit("no-scene", 1, _scene_record([]))


def test_scene_hit_passes_when_scene_knowledge_is_present() -> None:
    _assert_scene_hit("has-scene", 1, _scene_record(["使用说明"]))


@pytest.mark.parametrize("scenes", [[], ["  ", ""], ["\t\n"]])
def test_scene_hit_ignores_blank_scene_names(scenes: Any) -> None:
    with pytest.raises(AssertionError, match="命中场景为空"):
        _assert_scene_hit("blank-scene", 1, _scene_record(scenes))


def test_scene_hit_is_required_by_default() -> None:
    assert _scene_hit_required({"require_scene_hit": True}, {}, {})


@pytest.mark.parametrize("override", ["suite", "case", "turn"])
def test_scene_hit_can_be_disabled(override: str) -> None:
    suite = {"require_scene_hit": override != "suite"}
    case = {"require_scene_hit": False} if override == "case" else {}
    expected = {"require_scene_hit": False} if override == "turn" else {}

    assert not _scene_hit_required(suite, case, expected)


def test_turn_messages_are_kept_for_multi_message_rounds() -> None:
    """turn 里的 messages 用于一轮中先发多条用户消息（如 2 张图片）再发提问。"""
    case = {
        "name": "multi_message_round",
        "turns": [
            {
                "question": "好评返现",
                "messages": [
                    {"role": "user", "content": "[图片消息]"},
                    {"role": "user", "content": "[图片消息]"},
                ],
            }
        ],
    }

    turns = runner._normalize_turns(case, "multi_message_round")

    assert turns[0]["question"] == "好评返现"
    assert [message["content"] for message in turns[0]["messages"]] == ["[图片消息]", "[图片消息]"]


_FILTER_SUITE = """suite:
  name: filter_demo
cases:
  - name: keep_01
    turns:
      - question: a
  - name: drop_01
    turns:
      - question: b
  - name: keep_02
    turns:
      - question: c
"""


def _write_filter_suite(tmp_path: Path) -> Path:
    data_file = tmp_path / "filter_cases.yaml"
    data_file.write_text(_FILTER_SUITE, encoding="utf-8")
    return data_file


def test_case_names_filter_keeps_only_matching_cases(tmp_path: Path) -> None:
    suite = _load_suite_cases(_write_filter_suite(tmp_path), re.compile(r"^keep_"))

    assert [case["name"] for case in suite["cases"]] == ["filter_cases::keep_01", "filter_cases::keep_02"]
    assert suite["case_pattern"] == "^keep_"


def test_case_names_filter_without_match_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="case_names 没匹配到任何用例"):
        _load_suite_cases(_write_filter_suite(tmp_path), re.compile(r"^nope_"))


def test_entry_suite_defaults_can_disable_scene_hit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """入口默认项能关掉场景断言（回归入口用），YAML 里显式写了则以 YAML 为准。"""
    data_file = _write_filter_suite(tmp_path)

    monkeypatch.setattr(runner, "ANSWER_SUITE_DEFAULTS", {"require_scene_hit": False})
    assert runner._load_suite_cases(data_file)["require_scene_hit"] is False

    data_file.write_text(_FILTER_SUITE.replace("cases:", "  require_scene_hit: true\ncases:"), encoding="utf-8")
    assert runner._load_suite_cases(data_file)["require_scene_hit"] is True


def test_entry_suite_defaults_reject_unknown_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "ANSWER_SUITE_DEFAULTS", {"require_scenehit": False})

    with pytest.raises(ValueError, match="unsupported entry suite default"):
        runner._load_suite_cases(_write_filter_suite(tmp_path))


def test_resolve_case_files_accepts_dict_entry() -> None:
    resolved = _resolve_case_files(
        [{"path": "data/answer/daily/region_usability_misintent_cases.yaml", "case_names": r"^r01_"}]
    )

    assert len(resolved) == 1
    path, pattern = resolved[0]
    assert path.name == "region_usability_misintent_cases.yaml"
    assert pattern is not None and pattern.pattern == "^r01_"


def test_target_env_falls_back_to_dev_not_dotenv_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """YAML 没写 target_env 时兜底 dev，不受 .env 里 ENV=console 的影响。"""
    monkeypatch.setenv("ENV", "console")
    monkeypatch.delenv("RUN_TARGET_ENV", raising=False)

    assert resolve_suite_target_env({"name": "no-target-env"}) == "dev"


def test_target_env_uses_command_line_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """run_tests.py --env 指定的环境（RUN_TARGET_ENV）仍然生效。"""
    monkeypatch.setenv("ENV", "console")
    monkeypatch.setenv("RUN_TARGET_ENV", "console")

    assert resolve_suite_target_env({"name": "no-target-env"}) == "console"


def test_target_env_from_yaml_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUN_TARGET_ENV", "console")

    assert resolve_suite_target_env({"target_env": "dev"}) == "dev"


def test_prod_target_env_is_normalized_to_console() -> None:
    assert resolve_suite_target_env({"target_env": "prod"}) == "console"


def test_order_create_time_is_filled_with_send_time_when_missing() -> None:
    order_info = {"status": "待收货"}

    filled = fill_last_order_create_time(order_info, 1791443073.9)

    assert filled == {"status": "待收货", "create_time": 1791443073}
    # 不改动入参，多轮用例每轮各取一次当时的时间戳
    assert order_info == {"status": "待收货"}


def test_order_create_time_from_yaml_wins() -> None:
    order_info = {"status": "待收货", "create_time": 111}

    assert fill_last_order_create_time(order_info, 1791443073) == {
        "status": "待收货",
        "create_time": 111,
    }


def test_order_create_time_fill_keeps_empty_input() -> None:
    assert fill_last_order_create_time(None, 1791443073) is None


def test_shop_override_prefers_case_over_suite() -> None:
    runtime = {
        "target_env": "dev",
        "shop_id": "585",
        "shop_name": "shop_585",
        "platform": "tmall",
    }

    effective = _effective_runtime(runtime, {"shop_id": "917"}, {"shop_id": "926"})

    assert effective["shop_id"] == "926"
    assert effective["shop_name"] == "shop_926"
    # 只有店铺不同，平台等其余配置沿用运行期
    assert effective["platform"] == "tmall"
    # 不改动运行期 runtime
    assert runtime["shop_id"] == "585"


def test_shop_override_falls_back_to_suite() -> None:
    runtime = {"target_env": "dev", "shop_id": "585", "shop_name": "shop_585"}

    effective = _effective_runtime(runtime, {"shop_id": "917"}, {})

    assert effective["shop_id"] == "917"
    assert effective["shop_name"] == "shop_917"


def test_shop_override_accepts_numeric_shop_id() -> None:
    runtime = {"target_env": "dev", "shop_id": "585", "shop_name": "shop_585"}

    effective = _effective_runtime(runtime, {}, {"shop_id": 917})

    assert effective["shop_id"] == "917"
    assert effective["shop_name"] == "shop_917"


@pytest.mark.parametrize(
    "case_shop,suite_shop",
    [(None, None), ("", ""), ("", "585"), ("585", "")],
)
def test_shop_override_returns_runtime_when_not_configured(
    case_shop: Any, suite_shop: Any
) -> None:
    runtime = {"target_env": "dev", "shop_id": "585", "shop_name": "shop_585"}

    assert _effective_runtime(runtime, {"shop_id": suite_shop}, {"shop_id": case_shop}) is runtime


def test_transport_error_fails_when_business_assertions_are_disabled() -> None:
    suite = {
        "suite_name": "unit",
        "mode": "sequential",
        "quality": False,
        "assertions": False,
        "match_score": False,
        "final_reply_equals_chat": False,
        "turn_interval_seconds": 0,
    }
    case = {"name": "rejected", "turns": [{"question": "hello"}]}
    runtime = {
        "chat_account": "account",
        "platform": "tmall",
        "shop_id": "585",
        "shop_name": "shop_585",
        "is_test": True,
    }

    with pytest.raises(AssertionError, match="response status mismatch"):
        _run_answer_case(
            {
                "chat_api": _RejectedChatAPI(),
                "quality_inspection_api": object(),
                "runtime": runtime,
            },
            suite,
            case,
        )
