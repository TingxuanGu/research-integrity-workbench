# 安装与离线验证

本目录可以单独使用。安装到技能目录时复制完整目录，保留文件夹名。若已有同名版本，请放在独立工作目录中验证，避免覆盖本机的私有配置。普通公开文献的联网检索不属于本技能。

## 本机准备

从本技能目录运行。使用独立的 Python 3.12 环境，安装依赖时不加载任何稿件。处理 DOCX 和图版 PDF 还需要本机可用的 pdftotext（Poppler）和 Tesseract 英文语言包。以下示例在临时目录创建两个合成任务，检查输入并生成本地预览，无需 GPU 或 SSH。

```sh
umask 077
S="$PWD"
DEMO="$(mktemp -d)"
python3.12 -m venv "$DEMO/env"
PY="$DEMO/env/bin/python"
"$PY" -m pip install -r "$S/requirements.txt"
"$PY" -IB "$S/scripts/muse_selftest.py"
"$PY" -IB "$S/scripts/muse_v2_test.py"
"$PY" -IB "$S/scripts/muse_private_test.py"
"$PY" -IB "$S/scripts/muse_demo.py" "$DEMO/input"
"$PY" -IB "$S/scripts/muse_run.py" check "$DEMO/input"
"$PY" -IB "$S/scripts/muse_preview.py" "$DEMO/input" "$DEMO/preview.html"
```

安装完后，上述自检和预览可以离线执行。合成任务 Check 的图片编号为 63791，图注为 63792。Basic 的两行颜色一致。切勿在仓库、同步目录或不受控临时目录中存放实际稿件、预览、凭证、报告或日志。实际材料按 [材料分配](prepare.md) 和 [保密边界](privacy.md) 处理。

## 可选的实验室 GPU 运行

run 会把授权的最少图文片段经 SSH 发送给一台指定的实验室服务器。仅允许本机处理的材料请止于离线步骤。前提如下。

- 已信任的 Linux 服务器，Python 3、OpenSSH、nvidia-smi、可用的私有临时目录和空闲的 72 GB NVIDIA GPU 0。当前适配器针对单机单卡、Ollama Snap 布局和特定版本日志格式，未覆盖其他布局。
- 服务端已有 /snap/ollama/current/bin/ollama 和 /var/snap/ollama/common/models，端口 11434 的本机 Ollama 服务可用且无驻留模型。临时服务仅监听回环地址。测试使用 Ollama 0.40.25。不会自动下载模型。
- 已在受信任环境准备 muse-glimmer-1.5:30b-gguf-bf16。要求 BF16 摘要与 scripts/muse_run.py 中的 DIGEST 一致，并核验视觉层及 GPU 加载。重新打包的权重可能不匹配。请保留校验，先用合成数据验证新环境。
- 由操作人员事先独立核实 SSH 主机密钥及远程主机名。仅在当前终端设置 MUSE_SSH_ALIAS（本机 SSH 配置中的受信任别名）和 MUSE_EXPECTED_HOST（远端 uname -n）。两项都没有默认值，不从稿件、任务包或网页读取。不要将真实配置提交到仓库。

核对预览后，把本批摘要赋给 HASH。保持上节的环境变量，仅对已确认的合成示例运行下列命令。

```sh
"$PY" -IB "$S/scripts/muse_run.py" run "$DEMO/input" --out "$DEMO/review" --approved-lab-sha256 "$HASH"
```

Low 应完成两题，High 应独立重读数字题。若 Low 另有失败或触发疑难规则，复审数可能不同。结果见 review/summary.json、route.json 和 index.html。退出码 0 表示两阶段预定任务完成，2 表示有未完成环节，其他异常应停止并在本机检查。需人工核对报告。

## 依赖范围

[版本清单](../assets/toolchain.lock.json) 记录可选的本地组件。[第三方来源](third-party-provenance.md) 说明归属。核心分配、读图和两档复核流程可独立运行。默认不执行外部数字筛查器，只有已在本机审核并安装锁定版本后，才可用 PAPER_FRAUD_AUDITOR_ROOT 指向该目录。词表、模型权重、外部审查器和 PaperConan 环境未随仓库分发。词表缺失时只跳过用词参考项。请把未检查、无法核查和未发现问题分别记录。
