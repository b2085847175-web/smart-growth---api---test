"""`/chat/answer` 执行入口：daily / regression / all。

- daily：日常执行，整个 `data/answer/daily` 目录。
- regression：回归执行，回归专项和基础冒烟数据都在这里。
- all：全量，覆盖 data/answer 下所有 dev 环境数据，需要时手动跑。
- 列表里既可以写单个 YAML 路径，也可以写目录（目录会展开成下面全部 YAML，按文件名排序）。
"""

from typing import Dict, List

# 日常执行数据：整个 daily 目录，目录下所有 YAML 都会执行，新增文件不用再回来改这里。
# 注意：目录里声明了 console / prod 环境的文件也会一起跑（suite 的 target_env 优先于 --env）：
#   daily_context_follow_up_cases.yaml、received_goods_image_context.yaml、
#   shop_347_formal_usage_steps.yaml。
DAILY_FILES: List[str] = [
    "data/answer/daily/online_feedback_kgpgo_jd_storage_bag.yaml",
]

# 回归执行数据；和日常完全分开。
REGRESSION_FILES: List[str] = [
    "data/answer/regression/multiturn_cases.yaml",
    "data/answer/regression/official_quality_points_cases.yaml",
    "data/answer/regression/scene_multiturn_cases.yaml",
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

# 对外暴露三个入口。
ANSWER_ENTRIES: Dict[str, List[str]] = {
    "daily": DAILY_FILES,
    "regression": REGRESSION_FILES,
    "all": ALL_FILES,
}

DAILY_ENTRY = "daily"
REGRESSION_ENTRY = "regression"
ALL_ENTRY = "all"
