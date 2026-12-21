# OpenRouter 脱敏 A/B 方案（云端五家质量天花板筛选）

> 状态（2026-12-20）：方案草案，待 Stone 审。模型 slug 与价格为 2026-12-20
> 核验值，正式跑之前用目录接口再核一遍（见第 5 节）。选型决定见 `BRIEF.md`
> 第 11 节 Todo 第 1 步；验收口径见 `BACKTEST-PLAN.md` 第 5 节，本方案不改变它。

## 目的与边界

- 目的：同一批脱敏 state、同一道题，云端五家 + 本地双模型同题打分，
  看概率校准（Brier / ECE）与方向命中，量出「闭源天花板离本地主力多远」。
- 边界（`BRIEF.md` 第 11 节已定，不重议）：云端只作筛选参照，**不进管线**；
  只喂公开行情衍生的脱敏 state，**绝不带真实持仓、成本、策略参数**；
  闭源胜者再好也不换主力，只作质量天花板。筛选结果不改变回测过关线。
- 它能回答的决策问题只有一个：如果云端天花板也贴着 climatology（无信息基线），
  说明「下一小时方向」本身接近不可预测，该改的是预测时距/问题定义，
  不是换模型；如果天花板明显高于本地，差距就是 fine-tune 与 state 设计的
  努力空间。

## 1. 参测模型（2026-12-20 核验）

接口统一 `POST https://openrouter.ai/api/v1/decisions`，请求体
`{model, state, questions}`，只按 input token 计费、output 免费，
共享 state 一次计费与问题数无关。目录共 57 个 decision 模型
（`GET /api/v1/models?output_modalities=decisions`）。

| 模型 | slug | 价格（/1M input） | 上下文 | 备注 |
|---|---|---|---|---|
| Gemini Decision 2 | `google/gemini-decision-2` | $0.10 | 262K | Decision Index 79，当前榜首 |
| Liquid d1.3-ultra | `liquid/d1.3-ultra` | $0.042 | 65K | Index 约 76 |
| Perplexity Decider v1.3 | `perplexity/pplx-decider-v1.3:free` | 免费 | 262K | Index 约 70；免费档数据留存口径见第 6 节 |
| Jev | `typesafe/jev-1.16` | $0.021（促销至 12-31） | 262K | 1.14 为 $0.042、Index 66.2；1.16 未上榜，促销价先跑 |
| Microsoft-Decision-1.1 | `microsoft/microsoft-decision-1.1` | $0.042 | 32K | Index 68；slug 另有 `microsoft/decision-1.1` 的说法，跑前以目录为准 |
| Nemotron 3.5（本地主力，参照行） | 本地 8099 | 免费 | 8K（本地配置） | 同题对照，不走云端 |
| Decider 2B（本地基线，参照行） | 本地 8100 | 免费 | 4K | 同题对照，不走云端 |

不参测：云端 Nemotron（`nvidia/nemotron-3.5-decision-8b`，$0.042）与本地
同权重，测了只多一个量化对照点；其 `:free` 档记录使用数据，禁用。

## 2. State 集（脱敏 + 冻结模板）

- 来源：`data/yfinance_1h_2y.csv` 的 QQQ 1 小时 K 线（公开行情）。
  抽样 1,000 根：最近 6 个月约 860 根全取 + 再往前补齐到 1,000，
  保证与回测数据同源。样本量由统计效力定不由成本定（见第 4 节成本）。
- 标签：下一小时收盘收益。**flat 带宽写死进 criteria**（2026-12-20 同题
  对照的教训：带宽定义强烈移动概率，Nemotron 把 97% 压在未定义的
  「roughly unchanged」上）：up = 收益 > +0.05%，down = 收益 < −0.05%，
  flat = 两者之间。0.05% 是草案值，Stone 可改，改完冻结。
- 脱敏：state 只含相对特征，不含日期、不含绝对价格、不含账户信息。
  模板 v0（与回测管线共用同一份冻结模板，A/B 先行定义、回测继承，
  避免两处各冻一份）：

```text
A broad US equity index ETF, hourly bars. Last close vs 12h EMA: {x:+.2f}%;
vs 50h EMA: {x:+.2f}%. Returns: 1h {x:+.2f}%, 6h {x:+.2f}%, 24h {x:+.2f}%.
RSI(14) {x:.0f}. Realized volatility (24h, hourly σ) {x:.2f}%.
Volume vs 24h average: {x:.2f}x. Distance from 200-day average: {x:+.2f}%.
```

- 问题一字不差全模型共用（choice 三选一）：

```json
{"direction": {"type": "choice",
  "instructions": "What is the most likely direction of this ETF over the next trading hour?",
  "criteria": {
    "up": "next-hour close rises more than 0.05%",
    "down": "next-hour close falls more than 0.05%",
    "flat": "next-hour close moves at most 0.05% either way"}}}
```

## 3. 评分（跑之前写死）

- 主指标：多分类 Brier score（越低越好），与 climatology 基线
  （训练期 up/down/flat 频率）同表对照——打不过 climatology 的模型
  等于没信息。
- 次指标：log loss；方向命中率（argmax = 标签；另报去掉 flat 标签
  样本后的 up/down 命中）；ECE（P(up) 二值化后 10 箱校准误差）+
  校准曲线数据。
- 附带记录：每模型实际花费（响应 `usage.cost`）、中位延迟、
  refusal / 缺 probabilities 的次数（个别 provider 会省略概率字段，
  缺了按失败计数不按 0 分）。
- 产出：一张对照表（7 行 × 上述指标）+ 一段结论（天花板在哪、
  本地离天花板多远、是否触发「改问题定义」的讨论）。结论进
  `BRIEF.md` 第 11 节 Todo 第 1 步的完成记录。

## 4. 成本估算

每 state 约 250 input token，1,000 题 = 25 万 token/模型：
Gemini $0.025，其余付费三家各约 $0.005–0.011，Perplexity 免费。
**总成本约 $0.05 量级**，远低于 BRIEF 原估的 $0.84（一万次 × 2k token）。
重试与失败预留一倍，仍在 $0.10 以内。跑之前 Stone 点头即可，不设预算闸。

## 5. 执行方式

- 脚本 `scripts/openrouter_ab.py`（待写）：读 CSV → 生成 state 集
  （种子固定、可复现）→ 逐模型调用 → 原始响应逐条落盘 JSONL 缓存
  （断点续跑、重跑不重复花钱）→ 评分出表。本地两臂走 8099/8100
  同一脚本同一 state 集。
- 跑前核验：`GET /api/v1/models?output_modalities=decisions` 对一遍
  五个 slug 与价格，目录变了先改本文档再跑。
- 隐私设置：请求带 `provider: {data_collection: "deny"}`（支持的
  provider 生效）；state 本身已脱敏，这是第二道。
- API key：从环境变量 `OPENROUTER_API_KEY` 读，绝不进 repo。
  在哪台机器跑（台式机 WSL 与本地两臂同机最顺）由 Stone 定。

验收（Given/When/Then）：
- Given 冻结的 1,000 条 state 与标签文件，When 脚本跑完，
  Then 7 个模型各有 1,000 条缓存响应（或明确的失败计数），
  对照表含 Brier / log loss / 命中率 / ECE / 实际花费，
  且 climatology 行在表内。
- Given 同一缓存，When 重跑评分，Then 数字逐位一致（零网络复现）。

## 6. 风险与待定

- Perplexity `:free` 档留存口径已核实（2026-12-20）：五家当日均在
  OpenRouter ZDR 端点清单内（含 Perplexity 免费档）；脚本请求带
  `zdr: true` + `data_collection: "deny"`，端点掉出清单时失败可见。
  免费档限额 20 请求/分钟、日 50（累计购买 $10 credits 后日 1,000），
  本次 1,000 题未被卡。Stone 已按草案默认放行。
- Jev 1.16 促销价到 2026-12-31，Index 未上榜；用 1.16（便宜、新）
  还是 1.14（有榜单分）**待 Stone 定**，草案默认 1.16。
- flat 带宽 0.05% 是草案值；带宽越宽 flat 标签越多、命中率越好看、
  Brier 口径越变。**待 Stone 定**，定完与 state 模板一起冻结。
- 模型版本漂移：云端 slug 背后权重可能更新，结论只对跑的那一天成立，
  报告里写明日期与 slug，不外推。
