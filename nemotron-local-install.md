# Nemotron 3.5 Decision 本地安装（台式机 WSL2 + llama.cpp）

> 状态（2026-12-20）：以下步骤在 Stone 台式机（RTX 5070 Ti 16GB，Windows + WSL2 Ubuntu，
> NVIDIA 驱动 610.88）上实测全程走通，冒烟测试通过（见第 4 步实测结果）。
> 选型决定见 `BRIEF.md` 第 11 节。

## 结论先行

- 服务形态：WSL2 里 `llama-server` 原生提供 `POST /v1/systemone`，绑 `127.0.0.1:8099`，
  接口形状与 Strands Decider 一致。`BRIEF.md` 第 11 节 Todo 第 2 步原写的「自写一层
  HTTP 包装」不需要了。
- 权重：社区 GGUF 转换 `dbirks/NVIDIA-Nemotron-3.5-Decision-8B-GGUF` 的 Q8_0
  （9.03GB）。选这份因为它写清了源 revision、转换用的 llama.cpp build，带
  `SHA256SUMS`，并实测 Q8_0 在 2,000 个决策上与 BF16 同答案率 99.25%。
  概率要进阈值判断，来源可核验优先。官方 checkpoint 只有 BF16（约 17GB，
  16GB 显存放不下）与 NVFP4（约 7.1GB，需 Docker + vLLM/SGLang），GGUF 是社区转换，
  不是官方发布，这个口径要记住。
- 量化档位：Q8_0 是 16GB 显存里能放下的最接近 BF16 的版本。决策模型输出的是概率，
  量化噪声直接进校准，显存够就别省。
- 上下文：`--ctx-size/--batch-size/--ubatch-size` 都给 8192。双向 attention 要求整个
  prompt（state + questions）装进一个 ubatch；每小时 state 远不到 8k token，
  16384 只白占显存（桌面本身已占约 1.2GB）。state 变长再往上调。

## 步骤（实测版，含踩过的坑）

### 0. 确认 WSL2 与 GPU（PowerShell → WSL）

```powershell
wsl -l -v        # 预期：Ubuntu，VERSION 2
wsl
```

```bash
nvidia-smi       # 预期：看到 RTX 5070 Ti；看不到就更新 Windows 侧驱动，
                 # 不要在 WSL 里装 Linux 驱动
cd ~             # 坑 1：必须切到 Linux home，不要在 /mnt/c 里 clone/编译（慢很多）
```

### 1. 依赖 + CUDA toolkit

```bash
sudo apt update && sudo apt install -y build-essential cmake git libcurl4-openssl-dev libssl-dev
wget https://developer.download.nvidia.com/compute/cuda/repos/wsl-ubuntu/x86_64/cuda-keyring_1.1-1_all.deb
sudo dpkg -i cuda-keyring_1.1-1_all.deb
sudo apt update && sudo apt install -y cuda-toolkit-12-8
export PATH=/usr/local/cuda/bin:$PATH
echo 'export PATH=/usr/local/cuda/bin:$PATH' >> ~/.bashrc
nvcc --version   # 预期：release 12.8
```

- `libssl-dev` 必须一开始就装（坑 2）：缺了它 llama.cpp 会关掉 HTTPS 支持，
  `-hf` 下载直接报 `HTTPS is not supported`。事后补装再增量重编能修（实测修好），
  但 CMake 缓存可能仍记着没找到 OpenSSL，那时要删 `build` 全量重编，或走下面兜底。
- CUDA toolkit 走 NVIDIA 官方 wsl-ubuntu 源：Blackwell（sm_120）需要 CUDA 12.8+，
  Ubuntu 自带版本太旧。toolkit 下载约 3–4GB。
- `nvcc` 不在 PATH 是默认状态（坑 3）：不 export，CMake 报
  `No CMAKE_CUDA_COMPILER could be found`。

### 2. 编译 llama.cpp

```bash
git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120
cmake --build build -j 4
./build/bin/llama-server --version
```

- `120` 是 Blackwell 消费卡架构号。
- 并行度给 `-j 4`（坑 4）：`-j` 全核并行编 CUDA 模板会爆内存被系统杀
  （`cc1plus: Killed`，WSL2 默认只给一半主机内存）。被杀后降并行度续编即可，
  已编好的不丢；还杀就 `-j 2`。
- 版本要求 build ≥ b13263（`/v1/systemone` 支持）；实测 build 13537
  （version 1.2.0-dev，commit 3e09b6332）。

### 3. 启动服务（首次自动下载约 9GB 模型）

```bash
./build/bin/llama-server -hf dbirks/NVIDIA-Nemotron-3.5-Decision-8B-GGUF:Q8_0 \
  -ngl 999 --ctx-size 8192 --parallel 1 \
  --batch-size 8192 --ubatch-size 8192 \
  --host 127.0.0.1 --port 8099
```

预期：下载 GGUF → 加载模型 → 日志显示 listening 在 `127.0.0.1:8099`。
这个终端被服务占着，不要关。Windows 侧经 WSL2 localhost 转发也能访问 8099。

兜底（HTTPS 仍不可用时）：本地文件加载不受 HTTPS 影响，手动下载 + 验校验和 + `-m` 启动：

```bash
mkdir -p ~/models && cd ~/models
wget -c https://huggingface.co/dbirks/NVIDIA-Nemotron-3.5-Decision-8B-GGUF/resolve/main/NVIDIA-Nemotron-3.5-Decision-8B-Q8_0.gguf
wget https://huggingface.co/dbirks/NVIDIA-Nemotron-3.5-Decision-8B-GGUF/resolve/main/SHA256SUMS
grep Q8_0 SHA256SUMS | sha256sum -c -    # 预期：OK
cd ~/llama.cpp
./build/bin/llama-server -m ~/models/NVIDIA-Nemotron-3.5-Decision-8B-Q8_0.gguf \
  -ngl 999 --ctx-size 8192 --parallel 1 \
  --batch-size 8192 --ubatch-size 8192 \
  --host 127.0.0.1 --port 8099
```

### 4. 冒烟测试（另开一个 WSL 终端）

```bash
curl -s http://127.0.0.1:8099/v1/systemone \
  -H "Content-Type: application/json" \
  -d '{
    "state": "QQQ closed at 677.90, 1.34% below its 200-day moving average. RSI(14) is 48. Volume was average.",
    "questions": {
      "direction": {
        "type": "choice",
        "instructions": "What is the most likely direction of QQQ over the next trading hour?",
        "criteria": {
          "up": "price rises",
          "down": "price falls",
          "flat": "price stays roughly unchanged"
        }
      }
    }
  }' | python3 -m json.tool
```

预期：返回 `answers.direction.probabilities`（up/down/flat 三个概率，和为 1）、
`confidence` 与 `usage`。问题类型共三种：`choice`（多选项概率）、`noul`
（是/否，返回 P(true)）、`score`（有序等级概率）。

实测结果（2026-12-20 00:04 EST）：`choice: flat`，probabilities
up 0.0268 / down 0.0023 / flat 0.9709（和为 1），confidence 0.956，
input_tokens 192。单次调用只证明接口通；flat 给到 97% 说明 criteria 里
「roughly unchanged」的带宽定义会显著影响概率，校准质量以回测实测为准。

## 还没做的

- Strands Decider 2B 基线：WSL 里 venv + `pip install strands-decider`，
  绑 8100 避开 8099，同题并行对照。
- 服务常驻化（开机自启 / 崩溃重启）未定；现在是手动前台启动。
