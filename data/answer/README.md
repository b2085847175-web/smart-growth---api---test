# data/answer 数据目录说明

这个目录只存放 `/chat/answer` 的测试数据。入口映射统一在
`config/answer_entries.py` 中维护，提供 `daily`、`multi_scene`、`regression`、`console` 和 `all`
五个入口；YAML 文件本身继续维护 `suite` 与 `cases`。只执行入口明确登记的文件。

## 目录约定

| 目录 | 执行归属 | 什么时候加文件 |
|---|---|---|
| `daily/` | daily | 日常高频验证、线上反馈复现、上下文补充场景 |
| `regression/` | regression | 大批量多轮、场景、质检点、使用说明回归 |
| `smoke/` | regression | 基础链路检查、随机账号冒烟 |
| `kb_scene_categories/` | 脚本生成数据 | 一般由脚本生成，不建议手工改 |

`core/` 和 `data/scheduled/` 已经不再作为基础包强制执行。

入口列表（`config/answer_entries.py`）支持 `{"path": ..., "case_names": "<正则>"}` 写法，
让某个入口只跑文件里的核心用例（回归入口就用它把 `scene_multiturn` 从 936 条砍到 254 条），
文件本身不用拆。正则匹配的是 YAML 里的原始 `case.name`。

## 新增用例

1. 先选择目录：
   - 日常要跑：放 `daily/`，并保持日常默认只启用 1-2 个文件
   - 回归要跑：放 `regression/`
   - 基础冒烟：放 `smoke/`
2. 新建一个主题明确的 YAML，例如 `regression/product_price_cases.yaml`。
3. 文件头部声明一个唯一的 suite：
   ```yaml
   suite:
     name: product_price_cases
     mode: sequential
     quality: true
     assertions: true
     match_score: false
     final_reply_equals_chat: true
     turn_interval_seconds: 1
   target_env: dev

   cases:
     - name: product_price_single_turn
       turns:
         - question: "这个商品现在多少钱"
           expect:
             reply_contains:
               - "价格"
   ```
4. 把文件路径加入 `config/answer_entries.py`：
   - 日常数据：加入 `DAILY_FILES`
   - 回归数据：加入 `REGRESSION_FILES`
5. 执行收集校验：
   ```powershell
   $env:ANSWER_ENTRY = "regression"
   .\.venv\Scripts\python.exe -m pytest testcases\answer\test_answer_yaml.py --collect-only -q
   ```

## 用户连续消息怎么写

用户连续发送多条消息时，把前面的消息按顺序写入 `context_messages`：

```yaml
cases:
  - name: order_and_image_context_follow_up
    context_messages:
      - role: "user"
        content: "[承诺评价返现]"
        media_type: "text"
        media_url: ""
      - role: "user"
        content: "[图片消息]"
        media_type: "image"
        media_url: "https://chat-img.pddugc.com/chat-pic-mall-user-v1/2026-09-10/7b788296-8e89-4a8d-b1a4-71bc5c0e797f.jpeg"
    turns:
      - question: "帮我查一下这个订单"
```

普通上下文默认不写 `created_at`。`/chat/answer` 的每条消息都要带时间戳，
固定值会随日期推移变成旧会话。验证时间窗口时可写 `-48h`、`-90m`、`now`，
也支持按 UTC+8 解析的绝对时间（例如 `2026-10-20 10:00`）。
不写时 runner 会自动按当前时间填充（`common/answer_runner.py:_prepare_context_messages`）。

YAML 里也可以写秒级时间戳；发请求时 `api_object/chat_api.py` 会把每条消息的
`created_at` 统一转成毫秒时间戳（已经是毫秒的保持原值）。`last_order_time` 仍是秒级。

一轮先发送多张图片或多条消息时，使用 `turns[].messages`；runner 在该轮问题之前追加这些消息。
转接动作的 `transfer_msg` 会作为客服回复加入后续上下文。

suite 或 case 可以用 `shop_id`、`platform` 指定店铺和平台，case 优先于 suite。
没有配置的值沿用运行期；店铺展示名可以通过 `.env` 的
`CHAT_SHOP_<店铺ID>_<环境>=<店铺名>,<平台>` 注册表提供。
`user_type`、`company_id` 同样支持 suite/case 配置，并传递给接口。
`last_order_info` 缺少 `create_time` 时，runner 使用该轮发送时间补齐。

## 店铺78质检上下文

`regression/shop_78_custom_quality_points_context_cases.yaml` 包含225条用例，
每条保留5轮原始买家/客服对话作为 `context_messages`，另有1个承接上下文的问题。
不填写期望回复或预期标签，不依赖外部表格或生成脚本。
使用现有 `testcases/answer/test_answer_yaml.py`，设置
`ANSWER_SUITES=shop_78_custom_quality_points_context` 即可单独筛选；目标为 dev、店铺78、天猫。

## 断言口径：命中场景非空

`quality: true` + `assertions: true` 的 suite，每轮调用完 `/chat/answer` 都会断言
**质检命中场景非空**（`stats.scene_knowledge`，含 `details["场景知识库"]` 回填）。
命中为空时报 `<用例> turn N 命中场景为空`，日志里对应的行是
`ANSWER_QUALITY_SCENE ... scenes=[...]`。

- 整个 suite 不要这条断言：`require_scene_hit: false`。
- 整个入口不要这条断言：`config/answer_entries.py` 的 `ENTRY_SUITE_DEFAULTS`
  （daily / regression 已默认关掉，只看接口是否成功；`all` 保持开启）。
- 单条用例确实不该命中场景（例如问的是质检点规则本身）：在 case 顶层写
  `require_scene_hit: false`，只想放过某一轮就写在那一轮的 `expect` 下。
- 这条只判"有没有命中"，要判"命中哪个场景"仍用 `expect.scene`。

## 建议命名

- 文件名使用英文小写 + 下划线。
- 一个文件聚合同一业务主题，不要一个 case 建一个文件。
- suite name 和文件名保持一致，方便日志和质检记录排查。
- 需要复现的问题文件名加来源，例如 `online_feedback_*`、`daily_*`。
