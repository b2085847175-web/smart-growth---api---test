"""`/chat/answer` 执行入口：daily / multi_scene / regression / console / all。

- daily：日常执行，只运行 DAILY_FILES 登记的文件。
- multi_scene：双场景单句验证，只收集场景命中、不做断言。
- regression：回归执行，回归专项和基础冒烟数据都在这里。
- console：线上专用，只放明确要打生产的数据，不进入日常和全量。
- all：全量，覆盖 data/answer 下所有 dev 环境数据，需要时手动跑。
- 列表里既可以写单个 YAML 路径，也可以写目录（目录会展开成下面全部 YAML，按文件名排序）。
- data/ 下的用例默认使用 dev 环境；console 数据单独登记在 CONSOLE_FILES。
"""

from typing import Any, Dict, List

# 日常执行数据：当前跑 online_feedback_cases（5 条线上反馈复现）。
# 新的日常用例请放到 data/answer/daily/ 并在这里登记；所有数据默认 dev。
# 注意：suite 的 target_env 优先于命令行的 --env。
DAILY_FILES: List[str] = [
    "data/answer/daily/online_feedback_cases.yaml",
]

# 双场景单句验证：15 条一句话问法，只验证单轮能否同时命中多个 KB 场景，
# 不做断言（接口成功即可）。用 ANSWER_ENTRY=multi_scene 单独执行。
MULTI_SCENE_FILES: List[str] = [
    "data/answer/daily/multi_scene_single_question_cases.yaml",
]

# 回归执行数据；和日常完全分开，只执行下面登记的专项。
#
# scene_multiturn 是全量数据里最大的一份（936 条 = 127 个场景 × 2~16 种问法），
# 回归只取每个场景的前 2 种问法（254 条），全量仍然在 all 入口跑。
# 入口项支持 dict 写法：{"path": ..., "case_names": "<正则>"}，
# 正则匹配 YAML 里的原始 case name，匹配不到任何用例会在加载阶段直接报错。
REGRESSION_FILES: List[Any] = [
    "data/answer/regression/multiturn_cases.yaml",
    "data/answer/regression/transfer_after_sales_cases.yaml",
    "data/answer/regression/user_type_enterprise_cases.yaml",
    "data/answer/regression/official_quality_points_cases.yaml",
    "data/answer/regression/shop_78_custom_quality_points_context_cases.yaml",
    {"path": "data/answer/regression/scene_multiturn_cases.yaml", "case_names": r"^scene_\d+_0[12]$"},
    "data/answer/regression/usage_instruction_scene_cases.yaml",
    "data/answer/smoke/basic_reply_smoke_cases.yaml",
    "data/answer/smoke/random_account_cases.yaml",
]

# 线上（console）专用入口：只放明确要打生产的数据，不进入 daily / regression / all。
CONSOLE_FILES: List[Any] = [
    "data/answer/regression/user_type_enterprise_console_cases.yaml",
    "data/answer/regression/context_history_48h_console_cases.yaml",
]

# 全量入口：覆盖 data/answer 下所有 dev 环境数据。
#
# 口径：
# - kb_scene_categories 只注册 all_categories.yaml，避免重复执行 8 个分类分片。
# - console / prod 数据和历史分析、定时任务数据不加入 all。
# - online_feedback_cases 已覆盖的单文件保留为历史数据，不重复登记。
# - core 历史基础数据仍然只从 all 入口执行。
ALL_FILES: List[str] = [
    # daily：日常高频验证、线上反馈复现、现象复现
    "data/answer/daily/ai_quality_tag_review_context_cases.yaml",
    "data/answer/daily/ai_quality_tag_address_context_cases.yaml",
    "data/answer/daily/ai_quality_tag_answer_mismatch_context_cases.yaml",
    "data/answer/daily/ai_core_intent_qc_context_76.yaml",
    "data/answer/daily/ai_core_intent_shipping_origin_cases.yaml",
    "data/answer/daily/region_usability_misintent_cases.yaml",
    "data/answer/daily/region_usability_phrase_expansion_cases.yaml",
    "data/answer/daily/yusu_20260907_qc_context_cases.yaml",
    "data/answer/daily/yusu_20261025_patch_sticking_context_cases.yaml",
    "data/answer/daily/online_feedback_cases.yaml",
    "data/answer/daily/promise_commitment_context_cases.yaml",
    "data/answer/daily/order_memo_cases.yaml",
    "data/answer/daily/context_history_48h_cases.yaml",
    "data/answer/daily/repeat_inquiry_phrases_cases.yaml",
    "data/answer/daily/repeat_question_reply_cases.yaml",
    "data/answer/daily/review_cashback_repeat_cases.yaml",
    "data/answer/daily/multi_scene_single_question_cases.yaml",
    "data/answer/daily/daily_product_link_comparison.yaml",
    "data/answer/daily/remark_8piece_set_cases.yaml",
    # KB 场景分类（超集，只加这一个文件）
    "data/answer/kb_scene_categories/all_categories.yaml",
    # 回归专项
    "data/answer/regression/multiturn_cases.yaml",
    "data/answer/regression/transfer_after_sales_cases.yaml",
    "data/answer/regression/user_type_enterprise_cases.yaml",
    "data/answer/regression/scene_multiturn_cases.yaml",
    "data/answer/regression/official_quality_points_cases.yaml",
    "data/answer/regression/shop_78_custom_quality_points_context_cases.yaml",
    "data/answer/regression/usage_instruction_scene_cases.yaml",
    # 基础冒烟
    "data/answer/smoke/basic_reply_smoke_cases.yaml",
    "data/answer/smoke/random_account_cases.yaml",
    # 历史数据：只进 all 入口，不参与 regression
    "data/answer/core/shop_585_merged_cases.yaml",
    "data/answer/core/screenshot_history_cases.yaml",
]

# 每个入口的 suite 默认覆盖项（YAML 的 suite 段里写了则以 YAML 为准）。
#
# 日常 / 回归只做"接口调通"级别的回归：只要 /chat/answer 返回成功就算通过，
# 不因为"命中场景为空"判失败；显式写了 expect.scene 的用例仍然照常断言。
# all 入口保留场景断言，作为发现场景问题的退路（全量数据 + 完整断言）。
ENTRY_SUITE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "daily": {"require_scene_hit": False},
    "regression": {"require_scene_hit": False},
    "console": {"require_scene_hit": False},
    "multi_scene": {"require_scene_hit": False},
    "all": {},
}

# 对外暴露五个入口。
ANSWER_ENTRIES: Dict[str, List[Any]] = {
    "daily": DAILY_FILES,
    "multi_scene": MULTI_SCENE_FILES,
    "regression": REGRESSION_FILES,
    "console": CONSOLE_FILES,
    "all": ALL_FILES,
}

DAILY_ENTRY = "daily"
REGRESSION_ENTRY = "regression"
ALL_ENTRY = "all"
