# data 目录说明

测试数据由现有 testcase 读取。入口映射在 `config/answer_entries.py`，不会自动执行整个 data 目录。

## 目录与用途

| 目录 | 用途 |
|---|---|
| `answer/daily/` | 日常专项、线上反馈和历史截图用例 |
| `answer/regression/` | 回归专项，包括店铺78的225条质检上下文 |
| `answer/smoke/` | 基础链路和随机账号冒烟 |
| `answer/core/` | 历史基础数据，只加入 all |
| `answer/kb_scene_categories/` | KB 场景数据；all 只登记 all_categories，避免重复执行8个分类分片 |
| `scene/` | 场景语料、未命中分析及历史结果，保留原目录 |
| `kb/scenes/` | KB 场景导出快照，供已有生成脚本使用 |
| `quality_inspection/` | 质检列表接口的 YAML 参数，由原有独立 testcase 读取 |
| `scheduled/` | 已有定时数据包和说明，保留为历史数据，不进入默认入口 |

## 当前执行入口

以下是数据用例数量，不含 test_answer_yaml.py 内的离线单元测试。

| 入口 | 文件数 | 数据用例数 | 环境 |
|---|---:|---:|---|
| daily | 1 | 5 | dev |
| multi_scene | 1 | 15 | dev |
| regression | 9 | 763 | dev |
| console | 2 | 4 | console，需显式选择 |
| all | 28 | 3668 | dev |

data 共64个文件，其中60个 YAML。answer 下48个 YAML 共保存5101条用例，包含分类分片、
历史快照及重复来源，不能将磁盘条数直接当作 all 的执行条数。
历史日期质检快照沿用同一个 suite 名，没有同时登记到执行入口；
线上反馈单文件已在合集中覆盖，也不重复登记。

## 店铺78的225条用例

文件为 `answer/regression/shop_78_custom_quality_points_context_cases.yaml`。
每条保留5轮原始对话作为 `context_messages`，追加1个 `turns[].question`，不填写期望。
目标为 dev、店铺78、天猫，不依赖 Excel、重复 JSON 或生成脚本。
已登记 regression 和 all，直接使用现有 testcase：

```powershell
$env:ANSWER_ENTRY = "regression"
$env:ANSWER_SUITES = "shop_78_custom_quality_points_context"
.\.venv\Scripts\python.exe -m pytest testcases/answer/test_answer_yaml.py::test_answer_yaml -q
```

只检查能否加载时，在命令后加 `--collect-only`。
本次进行了格式校验、收集校验和52个离线单元测试，没有执行真实业务接口测试。
