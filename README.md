# AI 客服 answer 接口自动化

这个仓库使用 `pytest` 测试 `/chat/answer`、商品和属性接口。核心原则：

`Python 负责统一执行逻辑，config 负责入口/分类映射，data 负责具体用例数据。`

核心链路：

`登录 -> 调用 /chat/answer -> 可选查询质检 -> 匹配质检记录 -> 断言回复 / 知识 / 动作 / 匹配度 / 稳定性`

## 目录结构

```text
project_root/
├── api_object/                  # 接口对象
├── common/
│   ├── answer_runner.py         # answer 用例执行引擎
│   ├── allure_reporter.py       # Allure 元信息与附件（未装 allure 时自动降级）
│   ├── case_order.py
│   ├── case_product.py
│   ├── http_client.py
│   └── paths.py
├── config/
│   ├── answer_entries.py        # answer 只保留 daily / regression 两个入口
│   ├── context_runtime.py
│   ├── env.yaml
│   ├── project_env.py
│   └── settings.py
├── data/
│   ├── answer/
│   │   ├── core/                # 历史基础数据；默认不再执行
│   │   ├── daily/               # 日常高频验证数据
│   │   ├── regression/          # 回归补充场景
│   │   ├── smoke/               # 归 regression 执行的冒烟数据
│   │   └── kb_scene_categories/ # KB 场景生成数据
│   ├── ai_quality_inspection/   # AI 质检记录快照（records/）
│   ├── kb/scenes/               # KB 场景导出数据
│   ├── quality_inspection/      # 客服质检列表接口用例参数
└── scheduled/                 # 历史定时数据；默认不再执行
├── scripts/                     # 数据生成、导出、导入和迁移工具
├── testcases/
│   ├── answer/
│   │   ├── test_answer_yaml.py  # 回归入口 + answer 单元测试
│   │   └── test_daily_usage.py  # 日常执行入口
│   ├── product/
│   │   └── test_product.py
│   └── quality_inspection/
│       ├── test_quality_inspection_list.py       # 质检列表接口调通用例
│       └── test_ai_quality_inspection_list.py    # AI 质检洞察列表接口调通用例
├── run_tests.py
└── requirements.txt
```

## 安装与运行

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 日常执行

```powershell
$env:ANSWER_ENTRY = "daily"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_daily_usage.py" -v
```

### 回归执行

```powershell
$env:ANSWER_ENTRY = "regression"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_answer_yaml.py" -v
```

### 只做收集校验

```powershell
$env:ANSWER_ENTRY = "regression"
.\.venv\Scripts\python.exe run_tests.py --pattern "test_answer_yaml.py" --collect-only -q
```

### 只执行部分 suite

```powershell
$env:ANSWER_SUITES = "main_flow,context,multiturn"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_answer_yaml.py" -v
```

### 生成 Allure 报告

执行时加 `--allure`，跑完自动把结果生成 HTML 报告：

```powershell
$env:ANSWER_ENTRY = "all"
$env:ANSWER_SUITES = "usage_instruction_scene"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_answer_yaml.py" -n 4 --allure
# 报告：outputs/allure-report，查看：allure open "outputs\allure-report"
```

- 原始结果写 `outputs/allure-results`（每次运行前清空），HTML 报告写 `outputs/allure-report`，
  两个目录都是生成物、不进版本库，可用 `--allure-dir` / `--allure-report-dir` 改。
- 没装 allure 命令行时只写原始结果，并打印手动生成报告的命令。
- 报告里每个用例按 suite 分组，标题是用例名，参数带 `target_env` / `username` / 轮数；
  每一轮都挂了附件：**提问**、**AI 回复**、**命中场景**、**质检记录**（level / categories /
  stats / details / actions / final_reply）。命中场景为空时，该附件就是断言失败的直接证据。
- pytest 参数 `answer_item` 在报告里只显示 `suite::用例` 短标识，不会把整份数据写进报告。

### 客服质检列表接口（调通）

`GET /api/quality-inspection/list` 的参数写在 `data/quality_inspection/list_cases.yaml`，
一条 case 一组参数（参数名跟接口一致：`page` / `pageSize` / `level` / `startTime` /
`endTime` / `shop_ids`），时间戳是 UTC+8 的秒级 epoch，换日期要更新。

```powershell
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_quality_inspection_list.py" -s
```

只验证调得通（HTTP 200 + 业务 code 200），不做业务断言；日志里会打出 `total` 和前 3 条
记录的 username / level / categories。新增参数只支持上面 6 个，写别的会在收集阶段直接报错。

### AI 质检洞察列表接口（调通）

`POST /api/ai-quality-inspection/list` 的参数写在 `data/quality_inspection/ai_insight_list_cases.yaml`，
一条 case 一组参数（参数名跟接口一致：`shop_ids` / `page` / `page_size` / `start_time` /
`end_time`），时间戳是 UTC+8 的秒级 epoch。

```powershell
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_ai_quality_inspection_list.py" -s
```

只验证调得通（HTTP 200 + 业务 code 200）；日志里会打出 `total` 和前 3 条记录的
request_id / username / has_issues / insight_types / summary。

### 重复跑 N 次（看稳定性）

装了 `pytest-repeat`，加 `--count=N` 即可把选中的用例重复跑 N 次，每次都是独立
test item（Allure 里就是 N 条，各自带提问/回复/命中场景附件）：

```powershell
$env:ANSWER_ENTRY = "daily"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_daily_usage.py" --count=20 -s
```

看命中分布：`grep -h "ANSWER_QUALITY_SCENE" 输出日志 | sed 's/.*scenes=//' | sort | uniq -c`。

另一条路是 suite 的 `mode: stability` + `repeat: N` + `min_pass_rate`，跑一次给出命中率汇总，
但 Allure 里只算一条用例。两者二选一，别叠着用。

### AI 质检聊天记录 → 上下文用例

按「AI 质检有问题的记录 → 对应用户 → 完整聊天记录」拉数据，再生成 `/chat/answer` 的上下文用例：

```powershell
# 1. 导出质检有问题用户的聊天记录（自动翻页取全量）
.\.venv\Scripts\python.exe scripts\ai_quality\export_chat_records.py

# 2. 用真实聊天记录生成 / 重写日常用例 YAML
.\.venv\Scripts\python.exe scripts\ai_quality\generate_context_cases.py
```

- 质检结果走 `POST /api/ai-quality-inspection/list`（`has_issues=true`），聊天记录走
  `GET /api/users/{user_id}/messages`；鉴权优先用 `.env` 里的
  `AI_QUALITY_ACCESS_TOKEN_CONSOLE`，没配 token 时回退到
  `LOGIN_ACCOUNT_CONSOLE` / `LOGIN_PASSWORD_CONSOLE` 登录。
  这支 token 只有质检脚本读，`/chat/answer` 不读它。
- 常用参数：`--env`、`--shop-ids`、`--start-time` / `--end-time`、`--limit`（调试）、
  `--output-dir`、`--print-records`；详细说明见 `scripts/ai_quality/README.md`。
- 中间快照默认落在 `outputs/ai_quality_chat/`（生成物，不进版本库），随时重跑即可重建。
- 生成脚本输出到 `data/answer/daily/ai_quality_tag_review_context_cases.yaml`（全量重写），
  从既有 YAML 继承人工复核结论 `tag_review`，由 daily 入口执行；用例 `assertions: true`，
  只断言质检命中场景非空（`stats.scene_knowledge`），不判回复内容。

## answer 入口

入口映射统一维护在 `config/answer_entries.py`，共三个入口：

| entry | 数据范围 | 收集到的用例数 | 说明 |
|---|---|---:|---|
| `daily` | 当前只指向京东收纳包那条文件 | 1 | 1 条数据用例，无单测 |
| `regression` | regression + smoke，`scene_multiturn` 只取核心问法 | 557 | 520 条 + 37 个单测 |
| `all` | `data/answer` 下全部 dev 数据 | 3026 | 2989 条 + 37 个单测 |

（收集数 = 数据用例 + `test_answer_yaml.py` 里那 37 个不发请求的单元测试；daily 入口跑的是
`test_daily_usage.py`，里面没有单测）

入口列表的一项支持三种写法：

- 单个 YAML 路径：整个文件都跑；
- 目录：展开成目录下全部 YAML，按文件名排序执行，新增数据文件不用再回来改入口列表；
- dict `{"path": ..., "case_names": "<正则>"}`：只跑正则匹配到的用例。
  回归入口用它把 `scene_multiturn` 从 936 条（127 个场景 × 2~16 种问法）砍到
  254 条（每个场景前 2 种问法），全量仍在 `all` 入口跑。
  正则匹配的是 YAML 里的原始 `case.name`，匹配不到任何用例会在加载阶段直接报错。

注意 `daily` 目录里有 3 个文件声明了非 dev 环境，它们按自己的 `target_env` 跑
（suite 的 `target_env` 优先于 `--env`）：`daily_context_follow_up_cases.yaml`、
`received_goods_image_context.yaml`（console）、`shop_347_formal_usage_steps.yaml`（prod，归一成 console）。

### 命中场景断言（require_scene_hit）

所有 `quality: true` + `assertions: true` 的用例，调用完 `/chat/answer` 查到质检记录后，
都会断言 **命中场景非空**：`stats.scene_knowledge`（含 `details["场景知识库"]` 回填）里
至少要有一个场景名，为空就失败，报错信息为 `<用例> turn N 命中场景为空`。

- suite 开关：`require_scene_hit`，默认 `true`；写成 `false` 表示这个 suite 不查场景。
- **入口默认**（`config/answer_entries.py` 的 `ENTRY_SUITE_DEFAULTS`）：
  `daily` / `regression` 设为 `{"require_scene_hit": false}`，也就是这两个入口
  **只做"接口调通"级别的回归**——`/chat/answer` 返回成功（HTTP 200 + code 200）就算通过，
  不因为命中场景为空判失败；`all` 入口保持开启当作退路。YAML 的 `suite` 段里显式写了
  `require_scene_hit` 则以 YAML 为准。
- 单条豁免：在 case 顶层或某一轮 `expect` 下写 `require_scene_hit: false`。
  适用于"本来就不该命中店铺场景"的用例（例如问的是质检点规则本身）。
- 每次查到质检记录都会打一行 `ANSWER_QUALITY_SCENE ... scenes=[...]`，便于确认到底命中了什么。

这是**非空断言**，不校验具体场景名；要校验指定场景，仍用 `expect.scene`。
入口默认关掉 `require_scene_hit` 不影响 `expect.scene`：显式写了期望场景的用例
（`usage_instruction_scene`、`kb_scene_categories`、两条线上反馈复现）照旧断言。

### official_quality_points 的历史

`data/answer/regression/official_quality_points_cases.yaml` 原先每条断言 `expect.scene`
命中同名二级质检点，实测 80 条 **100% 失败**（`stats.scene_knowledge missing expected scene`），
因为这些期望由「官方质检点最终版.xlsx」自动生成、没做过有效性验证，所以那批 expect 已移除。

现在这个文件按统一的非空口径判定，不再校验具体场景名。注意它同时被 `regression` 和
`all` 两个入口引用。

### all 的两条口径

- `kb_scene_categories/` 只注册 `all_categories.yaml`，它是其余 8 个分类文件的完整超集，
  一起注册会让同一批用例跑两遍。
- 声明 `target_env` 为 console / prod 的文件不在范围内，`data/scheduled/` 也不在。

切换入口：

```powershell
$env:ANSWER_ENTRY = "regression"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_answer_yaml.py" -v
```

### 本地跑全量

2989 条串行要 8 小时以上，必须开并行：

```powershell
$env:ANSWER_ENTRY = "all"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_answer_yaml.py" -n 8 -v
```

只做收集校验（不发请求）：

```powershell
$env:ANSWER_ENTRY = "all"
.\.venv\Scripts\python.exe run_tests.py --pattern "test_answer_yaml.py" --collect-only -q
```

## 新增 answer 用例

详细规则见 `data/answer/README.md`。简要流程：

1. 按用途把 YAML 放到 `daily/` 或 `regression/`。
2. 在 YAML 中定义唯一 `suite.name` 和具体 `cases`。
3. 把文件路径注册到 `config/answer_entries.py` 对应的数据列表。
4. 先执行 `--collect-only` 确认用例能被发现。

YAML 推荐写法：

```yaml
target_env: "dev"

cases:
  - name: "product_recommend_then_promotion"
    context_messages:
      - role: "user"
        content: "https://item.taobao.com/item.htm?id=764834167209"
    turns:
      - question: "推荐一款洗发水"
      - question: "这个适合油头吗"
      - question: "有活动吗"
        expect:
          quality:
            stats_contains:
              scene_knowledge:
                - "活动与促销规则"
```

`turns` 只有一条就是单轮，多条就是多轮；`context_messages` 会先注入历史上下文。用户连续发送两条消息时，在 `context_messages` 中按顺序写多条 user 消息。

## 执行策略

suite 策略写在 YAML 文件头部：

| mode | 说明 |
|---|---|
| `sequential` | 每条 case 单独执行 |
| `parallel` | 一个 suite 内的 case 按 `workers` 并发 |
| `stability` | 同一 case 按 `repeat` 重复执行，按 `min_pass_rate` 判断 |

常用开关：

- `quality: true` 查询并校验质检记录。
- `assertions: true` 启用回复/知识/动作断言。
- `require_scene_hit: true`（默认开）要求质检命中场景非空，见上文「命中场景断言」。
- `match_score: true` 校验匹配度。
- `final_reply_equals_chat: true` 校验最终回复与 chat 返回一致。
- `turn_interval_seconds` 控制 turn 间隔。
- `run_interval_seconds` 控制 case 间隔。

## 环境规则

环境解析顺序（`config/project_env.py:resolve_suite_target_env`）：

1. data YAML 顶部的 `target_env`（最高优先级）。
2. `run_tests.py --env <env>` 显式指定的环境（脚本写进 `RUN_TARGET_ENV`）。
3. 兜底 **dev**。

- **`.env` 里的 `ENV` 不再参与兜底**：本地 `.env` 是 `ENV=console`，一旦新写的 YAML
  忘了声明 `target_env`，就会静默打到正式环境。所以兜底固定 dev，要跑 console / prod
  必须显式写 `target_env`，或在命令行用 `--env console`。
- `prod` 会被归一成 `console`。
- 店铺、账号、密码统一放在 `.env`，推荐使用 `*_DEV` / `*_CONSOLE` 后缀。
- **`.env` 不入库**（已加进 `.gitignore`）。里面是真实密码和 console 的 access token，
  仓库又是公开的。新环境照 `.env.example` 建一份本地的即可。
- 默认 HTTP 客户端（`config/settings.py`）同样按上面的规则选环境，不受 `.env` 的 `ENV` 影响。

没有 `.env` 时部分配置仍可用：`AI_BASE_URL_DEV`、`CHAT_PLATFORM` 这类在
`config/env.yaml` 里都有默认值。但**登录账号密码必须由 `.env` 或环境变量提供**，
缺了会在 `load_context_runtime` 里直接抛 `ValueError`。

### 本地跑全量

2916 条串行要几小时，用 `pytest-xdist` 并行（`requirements.txt` 里已包含）：

```powershell
$env:ANSWER_ENTRY = "all"
.\.venv\Scripts\python.exe run_tests.py --env dev --pattern "test_answer_yaml.py" -n 4 -v
```

实测参考：4 并发跑 199 条约 12 分钟。

