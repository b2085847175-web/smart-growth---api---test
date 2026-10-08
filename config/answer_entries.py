"""`/chat/answer` 执行入口：daily / regression / all。

- daily：日常执行，整个 `data/answer/daily` 目录。
- regression：回归执行，回归专项和基础冒烟数据都在这里。
- all：全量，覆盖 data/answer 下所有 dev 环境数据，需要时手动跑。
- 列表里既可以写单个 YAML 路径，也可以写目录（目录会展开成下面全部 YAML，按文件名排序）。
"""

from typing import Any, Dict, List

# 日常执行数据：当前只执行上次跑出来"没命中"的场景用例
# （E:\code\new-test-api - 副本\data\scene\kb_scene_miss_cases.yaml，118 条）。
# 想跑全量场景数据时，把下面换成 "data/scene"（目录写法会展开目录下全部 YAML：
#   kb_scene_corpus_cases.yaml 276 条 + kb_scene_example_cases.yaml 1356 条 + 本文件），
# 或者直接写具体文件路径。注意：suite 的 target_env 优先于命令行的 --env。
DAILY_FILES: List[str] = [
    "data/scene/kb_scene_example_cases.yaml",
]

# 回归执行数据；和日常完全分开。规模控制在 500 多条核心用例，方便每天跑完。
#
# scene_multiturn 是全量数据里最大的一份（936 条 = 127 个场景 × 2~16 种问法），
# 回归只取每个场景的前 2 种问法（254 条），全量仍然在 all 入口跑。
# 入口项支持 dict 写法：{"path": ..., "case_names": "<正则>"}，
# 正则匹配 YAML 里的原始 case name，匹配不到任何用例会在加载阶段直接报错。
REGRESSION_FILES: List[Any] = [
    "data/answer/regression/multiturn_cases.yaml",
    "data/answer/regression/official_quality_points_cases.yaml",
    {"path": "data/answer/regression/scene_multiturn_cases.yaml", "case_names": r"^scene_\d+_0[12]$"},
    "data/answer/regression/usage_instruction_scene_cases.yaml",
    "data/answer/smoke/basic_reply_smoke_cases.yaml",
    "data/answer/smoke/random_account_cases.yaml",
]

# 全量入口：每天定时回归跑 data/answer 下所有 dev 环境数据（2916 条用例）。
#
# 三条口径：
# - kb_scene_categories 只注册 all_categories.yaml。它是 product_info / chat /
#   after_sales / promotion / logistics / purchase / special_message / pre_sales
#   这 8 个分类文件的完整超集（1369 条逐条比对过），一起注册会让同一批用例跑两遍。
# - target_env 为 console / prod 的文件不在定时任务范围内，这里不注册：
#   daily_context_follow_up_cases.yaml、received_goods_image_context.yaml、
#   shop_347_formal_usage_steps.yaml。
# - data/scheduled/ 也不在范围内（README 已声明废弃）。core/ 虽然 README 写了
#   "不再作为基础包强制执行"，但属于"所有 data 下的数据"，仍然计入。
ALL_FILES: List[str] = [
    # daily：日常高频验证与线上反馈复现
    "data/answer/daily/ai_quality_tag_review_context_cases.yaml",
    "data/answer/daily/ai_core_intent_qc_context_76.yaml",
    "data/answer/daily/ai_core_intent_shipping_origin_cases.yaml",
    "data/answer/daily/yusu_20260907_qc_context_cases.yaml",
    "data/answer/daily/daily_product_link_comparison.yaml",
    "data/answer/daily/online_feedback_shop585_blackhead_recommendation.yaml",
    "data/answer/daily/online_feedback_cleaning_spray_no_foam.yaml",
    "data/answer/daily/remark_8piece_set_cases.yaml",
    "data/answer/daily/online_feedback_remark_8piece_set.yaml",
    # KB 场景分类（超集，只加这一个文件）
    "data/answer/kb_scene_categories/all_categories.yaml",
    # 回归专项
    "data/answer/regression/multiturn_cases.yaml",
    "data/answer/regression/scene_multiturn_cases.yaml",
    "data/answer/regression/official_quality_points_cases.yaml",
    "data/answer/regression/usage_instruction_scene_cases.yaml",
    # 基础冒烟
    "data/answer/smoke/basic_reply_smoke_cases.yaml",
    "data/answer/smoke/random_account_cases.yaml",
    # 历史基础数据（README 标了不再强制执行，但按"全部数据"口径仍然纳入）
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
    "all": {},
}

# 对外暴露三个入口。
ANSWER_ENTRIES: Dict[str, List[Any]] = {
    "daily": DAILY_FILES,
    "regression": REGRESSION_FILES,
    "all": ALL_FILES,
}

DAILY_ENTRY = "daily"
REGRESSION_ENTRY = "regression"
ALL_ENTRY = "all"
