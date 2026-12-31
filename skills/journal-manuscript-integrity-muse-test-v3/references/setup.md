# 安装与离线验证

本目录可以单独使用。安装到技能目录时复制完整目录，保留文件夹名。若已有同名版本，请放在独立工作目录中验证，避免覆盖本机的私有配置。普通公开文献的联网检索不属于本技能。

## 本机准备

从本技能目录运行。使用支持 POSIX 权限的 macOS 或 Linux，准备 Python 3.12、venv、Poppler 的 pdftotext、Tesseract 和英文语言包。推荐为中文标签加装 chi_sim。安装时不加载稿件。按系统选择安装方式。

- macOS（Homebrew）可用 `brew install python@3.12 poppler tesseract`，多语言数据可用 `brew install tesseract-lang`。
- Ubuntu 24.04 可用 `sudo apt install python3.12-venv poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim`。其他系统先确认 Python 3.12 及其 venv 可用。

下列命令仅处理合成数据。诊断程序检查依赖和语言包。集成测试会从头生成中英文 DOCX、图版 PDF 和带数字的图片，检查材料提取、版本核对、OCR、权限、复审分配和模拟服务器配置。无需 GPU、SSH 或模型。任一步失败先解决报错。

```sh
umask 077
S="$PWD"
DEMO="$(mktemp -d)"
python3.12 -m venv "$DEMO/env"
PY="$DEMO/env/bin/python"
"$PY" -m pip install -r "$S/requirements.txt"
"$PY" -m pip check
"$PY" -IB "$S/scripts/muse_doctor.py"
"$PY" -IB "$S/scripts/muse_selftest.py"
"$PY" -IB "$S/scripts/muse_v2_test.py"
"$PY" -IB "$S/scripts/muse_private_test.py"
"$PY" -IB "$S/scripts/muse_integration_test.py"
"$PY" -IB "$S/scripts/muse_demo.py" "$DEMO/input"
"$PY" -IB "$S/scripts/muse_run.py" check "$DEMO/input"
"$PY" -IB "$S/scripts/muse_preview.py" "$DEMO/input" "$DEMO/preview.html"
```

已有 uv 的用户也可以用 `uv pip install --python "$PY" -r "$S/requirements.txt"` 安装到同一类新环境。下载失败或校验不符时停止，重新获取受信任的安装包，保留完整性验证。维护者可在仓库根目录使用 `"$PY" -B -m unittest discover -s tests -v`。若仅安装公开检索工具，技能测试可能显示跳过。

安装完后，上述自检和预览可以离线执行。合成任务 Check 的图片编号为 63791，图注为 63792。Basic 的两行颜色一致。切勿在仓库、同步目录或不受控临时目录中存放实际稿件、预览、凭证、报告或日志。实际材料按 [材料分配](prepare.md) 和 [保密边界](privacy.md) 处理。

## 可选的实验室 GPU 运行

run 会把授权的最少图文片段经 SSH 发送给一台指定的实验室服务器。仅允许本机处理的材料请止于离线步骤。前提如下。

- 受信任的 Linux 服务器需有 Python 3、OpenSSH、nvidia-smi、可写的 /dev/shm 和一张空闲的 NVIDIA GPU。显存下限为 nvidia-smi 报告的 70 GiB。空闲检查要求已用显存低于 500 MiB，启动温度低于 53°C。更大显存可以进入检查，能否工作还取决于驱动、模型及日志兼容性。
- 临时服务只绑定回环地址。若端口 11434 上有常驻 Ollama，要求无驻留模型。允许仅安装本地可执行文件和模型。请先用合成数据验证版本。此前实测组合为 72 GB 单卡、Ollama Snap 0.40.25。80、96 GiB 和其他安装路径仅测试过模拟配置。
- 适配器仍校验 BF16 摘要、3 个 16,384 上下文槽、53/53 和 6/6 层加载以及视觉后端。通过 UUID 只向临时服务暴露选中的卡，因此进程内仍检查 CUDA0。Ollama 版本变更可能改变日志格式。验证失败会停止，不自动下载或切换权重。
- 已在受信任环境准备 muse-glimmer-1.5:30b-gguf-bf16。要求 BF16 摘要与 scripts/muse_run.py 中的 DIGEST 一致，并核验视觉层及 GPU 加载。重新打包的权重可能不匹配。请保留校验，先用合成数据验证新环境。
- 由操作人员事先独立核实 SSH 主机密钥及远程主机名。仅在当前终端设置 MUSE_SSH_ALIAS（本机 SSH 配置中的受信任别名）和 MUSE_EXPECTED_HOST（远端 uname -n）。两项都没有默认值，不从稿件、任务包或网页读取。不要将真实配置提交到仓库。

请在本机受控终端设置上述两项必填环境变量。下列三项可选设置同样只在本地终端配置。

| 环境变量 | 默认值 | 作用 |
| --- | --- | --- |
| MUSE_GPU_INDEX | 0 | 服务器上 nvidia-smi 显示的物理卡序号 |
| MUSE_OLLAMA_BIN | /snap/ollama/current/bin/ollama | 可信 Ollama 可执行文件的绝对路径 |
| MUSE_MODELS_DIR | /var/snap/ollama/common/models | 服务端可读的模型目录绝对路径 |

授权连接该主机后，先运行 `"$PY" -IB "$S/scripts/muse_doctor.py" --server`。此步骤只检查服务器条件，不读稿件、不启动模型。请勿把诊断通过当成已完成推理验证。

打开本机的 preview.html，核对每个片段、授权范围和图片内容后，把页面显示的本批 SHA-256 赋给 HASH。仅在完成这些核对后才可加上人工确认参数。保持上节的环境变量，仅对已确认的合成示例运行下列命令。

```sh
"$PY" -IB "$S/scripts/muse_run.py" run "$DEMO/input" --out "$DEMO/review" --approved-lab-sha256 "$HASH" --reviewed-deidentified
```

Low 应完成两题，High 应独立重读数字题。若 Low 另有失败或触发疑难规则，复审数可能不同。结果见 review/summary.json、route.json 和 index.html。退出码 0 表示两阶段预定任务完成，2 表示有未完成环节，其他异常应停止并在本机检查。需人工核对报告。

## 依赖范围

[版本清单](../assets/toolchain.lock.json) 记录可选的本地组件。[第三方来源](third-party-provenance.md) 说明归属。核心分配、读图和两档复核流程可独立运行。默认不执行外部数字筛查器，只有已在本机审核并安装锁定版本后，才可用 PAPER_FRAUD_AUDITOR_ROOT 指向该目录。词表、模型权重、外部审查器和 PaperConan 环境未随仓库分发。词表缺失时只跳过用词参考项。请把未检查、无法核查和未发现问题分别记录。
