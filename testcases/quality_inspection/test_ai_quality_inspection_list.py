"""AI 质检洞察列表接口（POST /api/ai-quality-inspection/list）调通用例。

用例数据在 ``data/quality_inspection/ai_insight_list_cases.yaml``，每个 case
一组请求参数（参数名按接口原样写）。这里只验证接口调得通：HTTP 200 + 业务
code 200，返回的 total / 前几条记录直接打到日志里供人工确认。

执行：

    .\\.venv\\Scripts\\python.exe run_tests.py --pattern "test_ai_quality_inspection_list.py" -s
"""

from typing import Any, Dict, List, Tuple

import pytest
import yaml

from api_object.ai_quality_inspection_api import AIQualityInspectionAPI
from api_object.auth_api import AuthAPI
from common.http_client import create_http_client
from common.paths import project_root
from config.context_runtime import load_context_runtime
from config.project_env import resolve_suite_target_env

_DATA_FILE = project_root() / "data" / "quality_inspection" / "ai_insight_list_cases.yaml"

_PARAM_KEYS = {"shop_ids", "page", "page_size", "start_time", "end_time"}

_RUNTIME_CACHE: Dict[str, Dict[str, Any]] = {}
_TOKEN_CACHE: Dict[str, str] = {}


def _safe_print(message: str) -> None:
    """控制台是 GBK 时，直接 print 中文会抛 UnicodeEncodeError。"""
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("gbk", errors="backslashreplace").decode("gbk"))


def _case_params(raw_params: Dict[str, Any], case_name: str) -> Dict[str, Any]:
    unknown = sorted(set(raw_params or {}) - _PARAM_KEYS)
    if unknown:
        raise ValueError(f"[{case_name}] unsupported param(s): {unknown}; supported: {sorted(_PARAM_KEYS)}")
    return dict(raw_params or {})


def _cases() -> List[Any]:
    with open(_DATA_FILE, "r", encoding="utf-8") as file:
        suite_data = yaml.safe_load(file) or {}

    target_env = resolve_suite_target_env(suite_data)
    params: List[Any] = []
    for index, case in enumerate(suite_data.get("cases") or [], start=1):
        case_name = str(case.get("name", "")).strip() or f"case_{index}"
        raw_params = dict(case.get("params") or {})
        params.append(
            pytest.param(
                {
                    "name": case_name,
                    "target_env": target_env,
                    "raw_params": raw_params,
                    "kwargs": _case_params(raw_params, case_name),
                },
                id=f"{index:03d}_{case_name}",
            )
        )
    return params


def _runtime_for(target_env: str) -> Dict[str, Any]:
    if target_env not in _RUNTIME_CACHE:
        _RUNTIME_CACHE[target_env] = load_context_runtime(target_env)
    return _RUNTIME_CACHE[target_env]


def _client_and_api(case: Dict[str, Any]) -> Tuple[Any, AIQualityInspectionAPI]:
    runtime = _runtime_for(case["target_env"])
    client = create_http_client(base_url=runtime["api_base_url"], default_headers=runtime["headers"])

    env_name = runtime["target_env"]
    if env_name not in _TOKEN_CACHE:
        auth_client = AuthAPI(client=client)
        login_response = auth_client.login(runtime["login_account"], runtime["login_password"])
        token = login_response.get("access_token")
        assert token, f"login succeeded but accessToken was empty | data: {login_response.get('data')}"
        _TOKEN_CACHE[env_name] = token

    client.set_header("Authorization", f"Bearer {_TOKEN_CACHE[env_name]}")
    return client, AIQualityInspectionAPI(client=client)


@pytest.mark.parametrize("case", _cases())
def test_ai_quality_inspection_list_is_reachable(case: Dict[str, Any]) -> None:
    client, api = _client_and_api(case)
    try:
        result = api.get_insight_list(**case["kwargs"])
    finally:
        client.close()

    _safe_print(
        f"AI_INSIGHT_LIST_CASE name={case['name']} target_env={case['target_env']} "
        f"params={result['payload']} status={result['status_code']} code={result['code']} "
        f"total={result['total']} page={result['page']} records={len(result['records'])}"
    )
    for record in result["records"][:3]:
        user = record.get("user") or {}
        _safe_print(
            f"  - request_id={record.get('request_id')} username={user.get('username')} "
            f"shop_id={record.get('shop_id')} has_issues={record.get('has_issues')} "
            f"insight_types={record.get('insight_types')} summary={record.get('summary')}"
        )

    assert result["status_code"] == 200, (
        f"[{case['name']}] HTTP status mismatch | actual: {result['status_code']} | body: {result['data']}"
    )
    assert result["code"] == 200, (
        f"[{case['name']}] business code mismatch | actual: {result['code']} | msg: {result['message']} | body: {result['data']}"
    )
