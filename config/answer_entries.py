"""`/chat/answer` 执行入口：仅 daily（意图 5 + 幻觉 5 + 冒烟 9 = 19 条）。

- daily：唯一入口。旧的 multi_scene / regression / console / all 入口已随用例删除而移除，
  历史命令里写的 ANSWER_ENTRY=regression 等仍可运行，统一映射到 daily 的 19 条。
- 列表项支持三种写法：单个 YAML 路径 / 目录 / dict {"path": ..., "case_names": "<正则>"}。
- suite 的 target_env 优先于命令行的 --env。
"""

from typing import Any, Dict, List

# 保留用例（19 条）：
# - 意图识别 5 条：region_usability_misintent 4 条（r01/r09/r15/r16）+ shipping_origin 1 条
# - 幻觉/承诺 5 条：promise_commitment 3 条（p01/p06/p17）+ online_feedback 2 条
# - 基础冒烟 9 条：basic_reply_smoke 全文件
# 注意：suite 的 target_env 优先于命令行的 --env。
DAILY_FILES: List[str] = [
    "data/answer/daily/region_usability_misintent_cases.yaml",
    "data/answer/daily/ai_core_intent_shipping_origin_cases.yaml",
    "data/answer/daily/promise_commitment_context_cases.yaml",
    "data/answer/daily/online_feedback_cases.yaml",
    "data/answer/smoke/basic_reply_smoke_cases.yaml",
]

# 每个入口的 suite 默认覆盖项（YAML 的 suite 段里写了则以 YAML 为准）。
# 只做"接口调通"级别的回归：只要 /chat/answer 返回成功就算通过，
# 不因为"命中场景为空"判失败；显式写了 expect.scene 的用例仍然照常断言。
ENTRY_SUITE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "daily": {"require_scene_hit": False},
    "multi_scene": {"require_scene_hit": False},
    "regression": {"require_scene_hit": False},
    "console": {"require_scene_hit": False},
    "all": {"require_scene_hit": False},
}

# 历史入口统一映射到保留的 19 条，避免旧命令（ANSWER_ENTRY=regression/all）在删除后直接报错。
ANSWER_ENTRIES: Dict[str, List[Any]] = {
    "daily": DAILY_FILES,
    "multi_scene": DAILY_FILES,
    "regression": DAILY_FILES,
    "console": DAILY_FILES,
    "all": DAILY_FILES,
}

DAILY_ENTRY = "daily"
REGRESSION_ENTRY = "regression"
ALL_ENTRY = "all"
