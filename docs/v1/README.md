# DMT 1.0 归档（2026-12-20 封存）

## 1.0 是什么

决策模型方向预测实验：本地小模型（Nemotron 3.5 Decision 主力、
Decider 2B 基线）每小时筛查 QQQ/TQQQ/SQQQ 涨跌概率，云端五家
决策模型（Gemini Decision 2 / Liquid d1.3-ultra / Perplexity
Decider v1.3 / Jev 1.16 / Microsoft-Decision-1.1）只作脱敏 A/B
筛选；先离线回测，再接 moomoo OpenD 模拟盘。

## 结论

2026-12-20 三道题实测（每题 1,000 条脱敏 state，总花费约 $0.17）：

- **方向无信号**：1 小时与日线两个时距，七个模型全部打不过
  climatology（永远报历史频率的无信息基线）。
- **幅度仅榜首有信号**：1 小时四档幅度题只有 Gemini 打过波动
  持续性规则（Brier 0.7148 vs vol-rule 0.7304）；且 vol + volume
  两特征逻辑回归（0.7108）基本打平 Gemini——幅度信号一条简单
  规则就能捕获，不需要决策模型。
- 本地两臂三道题均无增量，Nemotron 校准最差（ECE 0.310–0.334）。

终局判读：**决策模型对 QQQ 小时/日线交易无增量价值。** 细节见
`openrouter-ab-results.md` 总览与各节。

## 为什么封存

证据已齐且干净：继续 fine-tune 本地模型，靶子只是一个两特征
逻辑回归，打平了也没用。Stone 2026-12-20 决定封存 1.0，转向
DMT 2.0（气候自适应日内交易，见仓库根目录
`regime-adaptive-intraday-design.md`）。Chronos 时序模型测试
备好未跑（`scripts/chronos_daily.py`），时序模型一族记为未测，
不冒充已排除。

## 复测靶子（下一代决策模型出现时）

复测机器保留在原地、未归档：`data/ab-states-v0.jsonl`、
`data/ab-states-daily-v0.jsonl`（冻结 state 集）与
`scripts/openrouter_ab.py`（A/B runner，`score` 零网络复现）。
新模型过关线写死：

- 方向打过 climatology（1h Brier < 0.6338，日线 < 0.6171）；
- 幅度打过两特征基线（Brier < ~0.71）。

## 本目录文件

| 文件 | 内容 |
|---|---|
| `BRIEF.md` | 1.0 简报：目标、形态、架构、模型选型（§11） |
| `BACKTEST-PLAN.md` | 1.0 离线回测计划与验收标准（§5） |
| `openrouter-ab-plan.md` | 脱敏 A/B 方案（预注册判读标准） |
| `openrouter-ab-results.md` | 三道题结果总览 + 各节细节 |
| `nemotron-local-install.md` | Nemotron 台式机安装实测步骤 |
| `decider-local-install.md` | Decider 2B 台式机安装实测步骤 |

1.0 架构图在 `diagrams/architecture.png`（SVG 源与 build 脚本在 `diagrams/src/`）。
