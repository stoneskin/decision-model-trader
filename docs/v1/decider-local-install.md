# Strands Decider 2B 本地安装（台式机 WSL2，同题基线）

> 状态（2026-12-20）：以下步骤在 Stone 台式机（RTX 5070 Ti 16GB，Windows + WSL2 Ubuntu）
> 上实测走通，冒烟测试通过，并完成与 Nemotron 的第一道同题对照（见文末）。
> 选型决定见 `BRIEF.md` 第 11 节；Nemotron 主力安装见 `nemotron-local-install.md`。

## 结论先行

- 服务形态：WSL2 里 `strands-decider serve` 提供 `POST /v1/systemone`，绑
  `127.0.0.1:8100`，接口形状与 Nemotron 的 llama-server 一致（state + questions
  → 每选项概率 + confidence），回测管线两臂共用同一调用形状，只换端口。
- checkpoint：`StrandsAgents/strands-decider-2B-qwen3.5-v1-2610`（Qwen3.5-2B-Base
  躯干 + pointer head，Apache-2.0）。更新的 v2 Gemma 版已存在，基线仍用已定的
  v1 checkpoint，不中途换基线。
- 启动必须带 `--no-batching`，两条理由：① batching 只帮并发请求，回测是逐题
  同题对照，用不上；官方实测 batched 与 unbatched 在 1,895 题上同答案率
  99.58%，差异都在 near-tie，基线要可复现，别让 batching 在临界题上翻答案。
  ② v1 CUDA 启动时会做 batch-tune profiling，逐档试到 OOM 为止；Nemotron
  常驻占约 9GB 时这个探测更容易出事。`--no-batching` 两个问题一起避开。
  `/health` 里 `batching: null` 即生效标志。
- 显存：Decider BF16 约 3.8GB。Nemotron（约 9GB）+ 桌面（约 1.2GB）+
  Decider 同驻 16GB 很紧；回测两臂按批跑同一批题，不需要同时常驻，
  OOM 就先停一个再起另一个。

## 步骤（实测版，含踩过的坑）

### 0. 系统包（两个坑都在这一步）

```bash
sudo apt install -y python3.12-venv python3-dev
```

- 缺 `python3.12-venv`（ensurepip）：`python3 -m venv` 直接失败，报错会提示
  装这个包。失败后留下的半成品 venv 目录要删掉重建。
- 缺 `python3-dev`（`Python.h`）：Triton 编译 kernel 时报
  `fatal error: Python.h: No such file or directory`，flash-linear-attention
  回退 CPU——能跑但慢，基线速度失真。装上后重启服务即恢复。

### 1. venv + 安装

```bash
cd ~
python3 --version    # 预期 ≥3.11（实测 3.12.3）
rm -rf ~/decider-venv   # 若第 0 步前建过半成品
python3 -m venv ~/decider-venv
source ~/decider-venv/bin/activate
pip install "strands-decider[cuda]"
```

`[cuda]` 是官方给 NVIDIA GPU / WSL2 的 extra，会带 torch + CUDA 依赖
（实测装出 strands-decider 0.5.0、torch 2.16.0、transformers 5.27.1）。
注意：重启 PC / 新开 WSL 后 venv 不会自动激活，`strands-decider: command not
found` 就是没 `source ~/decider-venv/bin/activate`。

### 2. 启动（首次下载权重约 4.5GB）

```bash
strands-decider serve StrandsAgents/strands-decider-2B-qwen3.5-v1-2610 \
  --device cuda --port 8100 --no-batching
```

预期：下载完加载权重，日志显示 `serving ... on http://127.0.0.1:8100 (cuda)`。
几条 warning 无害：`causal_conv1d` 回退 PyTorch 参考实现（正确但慢一点，
不影响概率）、transformers 的 `past_key_values` FutureWarning、Triton 的
`TRITON_DEFAULT_FP_FUSION` 提示。

坑：HF 下载器不吃 Ctrl+C，下载中按了没反应。要停就另开终端
`pkill -f strands-decider`；权重有 HF 缓存，重启续下/直接加载，不重下。

### 3. 健康检查 + 冒烟（另开终端）

```bash
curl -s http://127.0.0.1:8100/health; echo
```

预期关键字段：`status: ok`、`device: cuda`、`batching: null`、
`max_length: 4096`。服务刚起、权重还在加载时打请求会拿到空响应，
等日志出现 serving 后再打。

## 第一道同题对照（2026-12-20）

与 Nemotron 冒烟同一道题（state 一字不差，只换端口）：QQQ 收 677.90、
低于 MA200 1.34%、RSI 48，问下一小时方向（up / down / flat）。

| | flat | up | down | confidence | input_tokens | latency |
|---|---|---|---|---|---|---|
| Nemotron 3.5（8099） | 0.9709 | 0.0268 | 0.0023 | 0.956 | 192 | — |
| Decider 2B（8100） | 0.4306 | 0.1500 | 0.4195 | 0.146 | 119 | 168ms |

两边都选 flat，分布天差地别：Nemotron 几乎把概率全压在 flat 上，Decider
是 flat/down 近乎平局、up 也有 15%。结论两条，进回测前写死：

1. 原始概率跨模型不可直接比。同一套仓位映射阈值喂给两个模型行为完全不同，
   校准（Brier / ECE、温度缩放）必须各做各的，阈值在各自验证集上定。
2. input_tokens 119 vs 192：模板/tokenizer 不同。state 构造与 criteria
   定义冻结时要把两边的实际 prompt 形状算进去（Nemotron 那边已观察到
   flat 带宽定义强烈影响概率，见 `nemotron-local-install.md`）。

## 未做

- 服务是手动前台启动，无开机自启/崩溃重启（与 Nemotron 同，待定）。
- 接 paper 沙箱未做；下一步按 `BACKTEST-PLAN.md` 建回测管线，
  两臂同题同批跑。
