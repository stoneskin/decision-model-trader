# DMT 2.0 — 气候自适应日内交易工具

不同市场气候用不同策略、不同参数；AI 做气候判定与策略调度，
不做方向预测。5–15 分钟 K 线，QQQ/TQQQ，验收看最大回撤。

> English summary: DMT 2.0 is a regime-adaptive intraday trading
> tool for QQQ/TQQQ on 5–15 minute bars. Rule-based features classify
> the market regime (trend / range / high-vol); AI dispatches
> strategies and parameters per regime and reviews the day after the
> close. It does not predict direction — DMT 1.0 tested that with
> seven decision models and found no signal (see `docs/v1/`).
> Judged by max drawdown, not win rate. Small real money, learning
> by doing; local models first, cloud never in the live loop.

> 状态（2026-12-21）：设计已定版（`regime-adaptive-intraday-design.md`），
> 第一阶段回测骨架已 merge（`dmt2/` 包，9 个单测）。诚实数字：
> 60 天回测调度版 -0.02% / 最大回撤 -3.72%，**尚未打过 orb-only**
> 的 +1.91% / -3.69%——调度层增量还没证明，下一步是判定特征
> 工程调优。未接 OpenD 实盘，未下单。

## 为什么是这个分工

DMT 1.0 实测封存（2026-12-20，见 `docs/v1/`）：决策模型方向
预测无信号（七模型、1h/日线全打不过 climatology），幅度信号被
两特征逻辑回归打平。但「现在是什么气候」可判定（10:30 效率比
判日型 AUC 0.761），且策略表现按气候互补（ORB 趋势日强、
均值回归震荡日强）。2.0 把 AI 放在可判定的那一层：调度与复盘。

## 目标与边界

- **目标**：实盘小钱，边跑边学。
- **频率与标的**：5–15 分钟 K 线，QQQ/TQQQ；TQQQ 不隔夜，尾盘强平。
- **验收主指标**：最大回撤（及恢复时间），不是胜率。调度层的
  价值 = 少在错误气候里亏钱。
- **资金与熔断**：实验资金 $2,500；单日 -2% 停手，单周 -5%
  停一周复盘，累计 -15% 实验停下重新评估。熔断线内自动执行，
  超线停手等人工确认。
- **独立实验仓位**，不进 IRA/Schwab 波段纪律。
- **本地模型优先**：判定/调度/复盘跑台式机 WSL，OpenD 留笔记本
  经 Tailscale 连；云端模型不进实盘回路。先 SIMULATE 跑通管道
  （每单显式传 `SIMULATE`），再实盘小钱。

## 五层架构

![DMT 2.0 架构图](diagrams/architecture.png)

1. **数据层**：OpenD 5 分钟线（QQQ/TQQQ），特征实时计算——
   效率比、realized vol 分位、VWAP 偏离、EMA 排列、时段。
2. **判定层**：规则特征判气候（趋势 / 震荡 / 高波动），10:30
   首次判定，切换带滞回防横跳。模型判定留作第二阶段对照。
3. **调度层（AI）**：选策略（ORB / VWAP 均值回归 / EMA 趋势
   对照，三家全上）、选参数组、定仓位系数；气候切换时处理旧仓位。
4. **风控层（硬规则，AI 无权放宽）**：单日熔断、单笔风险上限、
   高波动降仓、尾盘强平。
5. **执行与复盘**：moomoo OpenD 下单；日志全记录，盘后 AI 读
   日志归因（判定对不对、哪种气候在亏钱），参数建议进回测
   验证通过才生效。

## 当前状态与下一步

- 第一阶段回测骨架已 merge：`dmt2/`（data / features / regime /
  strategies / backtest），Yahoo QQQ 5m 60 天数据，成本 0.02%
  起算敏感性到 0.05%，对照组含单一策略全气候 / 买入持有 / 不交易。
- 60 天诚实数字（成本 0.02%/往返，买入持有 -8.85%）：调度版
  80 笔 -0.02% / 回撤 -3.72%；orb-only 34 笔 +1.91% / -3.69%；
  meanrev-only -5.69%；ema-only -5.10%。调度版尚未打过
  orb-only，60 天单一样本、参数未调，不证明 edge。
- 下一步：判定特征工程调优（调度版打过 orb-only 是验收线）；
  台式机→笔记本 OpenD 链路验证；OpenD 长历史 5 分钟线替换
  Yahoo 60 天数据。

## 文件

| 文件 | 内容 |
|---|---|
| `regime-adaptive-intraday-design.md` | DMT 2.0 设计定版：已定参数、气候定义、架构、验收、开放问题定版记录 |
| `dmt2/` | 第一阶段回测骨架（特征/判定/策略/回测 + 单测） |
| `diagrams/architecture.png` | 五层架构图（源：`diagrams/src/architecture.svg`，构建脚本 `diagrams/src/build_architecture.py`） |
| `docs/v1/` | DMT 1.0 归档：简报、回测计划、A/B 方案与结果、本地模型安装记录 |
| `data/ab-states*.jsonl`、`scripts/openrouter_ab.py` | 1.0 复测机器（冻结 state 集 + A/B runner），留在原地不归档 |
