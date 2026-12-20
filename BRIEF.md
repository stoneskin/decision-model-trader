# BRIEF.md — 决策模型交易（DMT）实验简报

版本：2026-11-23 v1（初稿，待 Stone 审）。已定内容不复议；文末三处默认项待 Stone 确认。

## 1. 目标

验证 Jev 这类小模型在 1 小时频率上预测 QQQ、TQQQ、SQQQ 涨跌概率，
能不能赚钱、动作是不是比日线纪律多且有效。

## 2. 形态

- 新 project，全新套路，不受现行实盘纪律约束，实盘纪律不动。
- agent + 小模型跑在 Stone 台式机上，不是我（Muse）这边的定时任务。
- 实验，不做实盘；模拟盘走 moomoo OpenD，每单显式传 `SIMULATE`。

## 3. 标的

QQQ、TQQQ、SQQQ。

## 4. 架构：轻管线

本地小模型每小时筛查，输出涨跌概率；低置信度升级 OpenRouter 大模型复核；
Jev 可作小模型层候选或对照组；thinktank 不进热循环，只作离线审计
（每日收盘后复核管线决策）与疑难升级。

拓扑（2026-11-23 定）：本地模型服务跑在台式机上（WSL2，HTTP 服务），DMT 代码经本地地址（127.0.0.1:8099）调用模型。OpenD 配了 RSA（OpenD.xml 里 rsa_private_key），DMT 代码须带密钥加密连接（SysConfig.enable_proto_encrypt + set_init_rsa_file），密钥路径按机器配、不进库。

```
1h K 线 → 特征 → 本地小模型 P(涨) → 置信度低 → OpenRouter 大模型复核
→ 信号 → 仓位 → 回测 / 纸交易（SIMULATE）
```

## 5. 两步走

1. **离线回测**：历史 1 小时 K 线，测概率校准 + 阈值策略 vs buy-and-hold QQQ。
   不碰 OpenD、不下单。详见 `BACKTEST-PLAN.md`。
2. **接 OpenD 模拟盘**：回测通过后再接，每单显式传 `SIMULATE`。

## 6. 实验期与考核（默认，待确认，见第 8 节第 ② 项）

- 回测先行，模拟盘跑 4 周。
- 考核三条：概率校准（Brier / log loss）、阈值策略对 buy-and-hold QQQ 的超额收益、
  动作数和胜率。
- 模拟盘仓位：每次信号满仓一只标的（固定名义本金，收益按百分比计；不引入格子制，2026-11-23 清理决定）。

## 7. 本地模型候选核验（2026-11-23 检索）

首选候选：**Strands Decider 2B**（AWS Strands Labs，2026-10-01 发布，Apache-2.0）。

核实到的事实（来源：官方 README 与官方文档站 strandsagents.dev，另有二手写作为佐证）：

- 结构：Qwen3.5-2B torso（共 1.9B 参数），去掉语言模型头，换成约 1M 参数的
  pointer head + rank-16 LoRA；回答三类问题：noul（P(true)）、choice、score。
- 权重与代码：权重在 Hugging Face（`StrandsAgents/strands-decider-2B-qwen3.5-v1-2610`），
  代码在 GitHub（`strands-labs/strands-decider`），`pip install strands-decider`，
  可跑成本地 HTTP 服务（`POST /v1/systemone`）。
- 体积：checkpoint（adapter + head + tokenizer）约 88 MB；base 权重首次运行时从
  Hugging Face 另行下载，约 4.5 GB（二手来源）；Ollama MLX 构建 BF16 约 3.8 GB、
  NVFP4 约 1.3 GB（二手来源）。
- 显存结论：1.9B 参数 BF16 权重约 3.8 GB，加上 4K 上下文的 KV 缓存与开销，
  **16GB 显存绰绰有余**（12GB 也够用）。同系列 Gemma 4 E4B 约 20 GB 显存占用，
  16GB 也装不下；E2B 约 9 GB（BF16），16GB 够，须在台式机实测。
- 延迟：厂商称 RTX 3090 上中位数约 115 ms/问（厂商数据，未独立验证）。
- 上下文窗口：4,096 tokens——每小时输入的状态必须装得进 4K。
- 校准：官方 README 称，未见过的短分类任务上，置信度 ≥0.9 的回答约 95% 正确
  （厂商数据，市场数据上的校准一律以本实验回测实测为准）。
- **Windows 部署注意**：官方推理文档说，服务跑在 Linux 或 Windows 下的 WSL2
  （带 NVIDIA GPU），WSL 内的服务可从 Windows 经 127.0.0.1:8099 访问。
  台式机上部署时须按这条走，不是原生 Windows 服务。
- 未核实：权重未下载、未在台式机上实际跑过；以上“够用”结论是按参数量与
  公开体积数字算的，台式机实测为准。

对照组：Jev（TypeSafe，OpenRouter `typesafe/jev-1.14`，decisions 端点）可作
小模型层候选或对照组；传统分类器（LightGBM 二分类）作基线，见 `BACKTEST-PLAN.md`。

## 8. 待 Stone 确认的默认项

以下按默认写进简报，Stone 没纠正就按默认执行；纠正一条改一条。③ 显卡已于 2026-11-23 确认，剩下两处待确认。

### ① OpenD 在哪台机器上，agent 从哪连（默认）

OpenD 在常开机的笔记本上（Tailscale 上那台 MSI），台式机是另一台；
agent 装台式机上、经 Tailscale 连笔记本的 11111。
（2026-11-23 确认：台式机上跑探针，127.0.0.1:11111 拒绝连接，OpenD 确不在台式机上；DMT 经 Tailscale 连笔记本 11111，OpenD 远程连接待验。另：OpenD.xml 里 ip 是 0.0.0.0，全网卡监听，远程连得通；但 OpenD 配了 RSA，远程连也须带密钥加密。）

### ② 实验期与考核（默认）

回测先行，模拟盘跑 4 周；考核看校准、相对 buy-and-hold QQQ 的超额、
动作数和胜率；模拟盘仓位每次信号满仓一只标的（固定名义本金，不引入格子制）。

### ③ 显卡型号（已确认 2026-11-23）

RTX 5070 Ti 16GB。之前记录的 RTX 5070 12GB 是错的，已更正。

## 9. 调研结论（2026-11-23）

没有现成开源项目能直接用（qlib 也没有这个功能：无 LLM/小决策模型、
无小时模式、无实盘循环、无 moomoo 执行），所以自建轻管线；
qlib 只适合做离线回测底座改造，TradingAgents 只适合做离线陪审团。

## 10. 护栏

- 不碰实盘；将来任何涉及下单的代码必须硬编码 `SIMULATE`。
- 不建定时任务；不动现行实盘纪律。

## 11. 决策模型选型决定（2026-12-17）

### 背景

Ethan 恩宇 2026-12-17 的帖子引发复核：Google Gemini Decision 2 与 NVIDIA
Nemotron 3.5 Decision 于 2026-12-15 同日发布，均为决策专用模型（输入状态 +
问题 + 候选选项，直接返回概率，不生成文字）；OpenRouter 已有专门的
Decisions API（`POST /api/v1/decisions`），目录里有数十个 decision 条目，
概率分布原样返回，与本地 `/v1/systemone` 形状基本一致。本节决定取代
第 7 节「Strands Decider 2B 为首选候选」的口径；第 7 节核验事实保留，
Decider 2B 降为同题基线。

### 决定

- **本地主力：Nemotron 3.5 Decision**（NVIDIA，开源权重，8.49B，128K 上下文，
  每题最多 256 选项，Decision Index 约 66）。NVFP4 版约 7.1GB，RTX 5070 Ti
  16GB 可跑（BF16 约 17GB 放不下，不用）；已有社区 GGUF。替代 Decider 2B
  成为 A 臂首选，本地部署、数据不出机器。
- **本地基线：Strands Decider 2B** 保留作同题对照基线，证明换模型换得值；
  OpenRouter 无其托管版，只能本地跑。
- **云端对照（只筛选、不进管线）**：OpenRouter 上五家——Gemini Decision 2
  （Index 约 79，$0.10/1M 输入）、Liquid d1.3-ultra（Index 约 76）、
  Perplexity Decider v1.3（开源权重，Index 约 70）、Jev 1.14（Index 约 66）、
  Microsoft-Decision-1.1（底座 Gemma 4 26B MoE、激活约 4B，Index 68，
  $0.042/1M 输入；OpenRouter 版与 Microsoft Foundry 版是同一模型，
  对照实验用 OpenRouter 版即可，不必开 Azure 部署）。
  五家只用公开行情 + 脱敏/合成 state 做 A/B 筛选，不带真实持仓、成本与
  策略参数；闭源胜者只作质量天花板参照，不进实盘/模拟盘管线。
  注意：Nemotron 的 OpenRouter free 版明示记录使用数据，绝不喂真实交易状态。

### 理由

- 开源本地可 fine-tune：paper 沙箱积累的标注数据（state → 决策 → 结果）
  就是训练集，模型越用越贴本实验的纪律；Nemotron 有官方 NeMo AutoModel
  后训练配方。闭源云端只能靠 prompt 与阈值调，权重动不了。
- 隐私：本地主力使持仓/策略数据不出机器，与原设计一致；云端 state 出机器，
  与本地原则冲突，故只作脱敏筛选。
- 接口对齐：决策模型输入 state（文本/JSON）+ 问题 + 选项、输出每选项概率，
  与 buy/sell/hold + 置信度阈值天然对齐，可一题多问（方向、仓位档、
  是否升级人工）一次前向答完。
- 容量：8B 级比 2B 级上限高，上下文 128K 远超 Decider 2B 的 4K，
  状态构造不再受 4K 约束（仍以够用为准，不堆无关信息）。

### Todo（顺序）

1. **OpenRouter 脱敏 A/B**：云端五家同题跑公开行情 + 脱敏 state 状态集，
   看概率校准（Brier / ECE）与方向命中，不只看 Decision Index
   （通用分类榜，不是交易榜）。方案草案见 `openrouter-ab-plan.md`
   （2026-12-20 起草：1,000 条脱敏 state、flat 带宽写死进 criteria、
   本地双模型作参照行、总成本约 $0.05 量级）。云端五家已于 2026-12-20
   跑完（总花费 $0.052，零失败）：**全部打不过 climatology**（Brier
   基线 0.6338，Gemini 最好 0.6403），信号检查显示 P(up) 对实际涨跌
   无区分度——天花板贴基线，问题在预测时距/问题定义不在模型。
   结果与判读见 `openrouter-ab-results.md`。本地两臂同日补跑完：
   Decider Brier 0.7241、Nemotron 0.9053 全场最差（ECE 0.310，
   过度自信）；追加分析显示幅度有信号（1−P(flat) 与 |收益| 相关
   +0.20~+0.33）、方向没有，下一轮问题定义待 Stone 定。
2. **本地装 Nemotron**（2026-12-20 已装，冒烟通过）：WSL2 + llama.cpp
   （build 13537）原生 `/v1/systemone` 绑 127.0.0.1:8099，不需要自写 HTTP 包装；
   权重用社区 GGUF Q8_0（dbirks 转换，非官方 NVFP4）。实测步骤与坑见
   `nemotron-local-install.md`。Decider 2B 同题基线同日已装
   （`strands-decider serve --no-batching` 绑 127.0.0.1:8100，实测步骤与
   第一道同题对照见 `decider-local-install.md`）：两边都选 flat，Nemotron
   flat 97.1% vs Decider flat 43.1% / down 42.0%，原始概率跨模型不可直接比，
   校准各做各的。接 paper 沙箱未做。
3. **标注积累后 fine-tune**：用 paper 记录按 NeMo AutoModel 配方后训练，
   校准与阈值仍在验证集上定。

验收沿用 `BACKTEST-PLAN.md` 第 5 节，不因换模型改过关线；
两者在交易决策上的校准质量无公开数据，一律以本实验回测实测为准。
