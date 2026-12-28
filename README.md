# Research Integrity Workbench | 科研诚信审查工作台

[English](README.en.md) · [开发路线图 / Roadmap](docs/ROADMAP.md)

科研论文投稿前自查、发表后证据复核与公开数据溯源的本地优先工作台。目标是形成可追溯、可复现、可积累的跨论文数据匹配能力。检测结果供人工核实，不是科研不端或作者意图的自动判定。

## 当前状态（2026-12-28）

**本仓库的首个公开版本是可运行的公开数据清单工具及工作台架构、路线图。** 已在本地完成的三个 Codex Skill 与其运行环境尚未整体发布。下面清楚区分公开代码、内部验收与未来计划。

| 模块 | 已实现内容 | 公开仓库状态 |
|---|---|---|
| 公开数据检索 | 用 DOI / PMCID 获取 Europe PMC 元数据、PMC AWS 版本化文件对象、BioStudies 文件清单 | ✅ 本仓库可运行 |
| 投稿前自查 | 稿件、方法、图注、样本数、引用与源数据一致性；问题台账与修订复核 | 🧪 本地实现，尚未整体发布 |
| 发表后自查 | 按范围批量审查、图像重复与局部匹配、WB 泳道、跨篇图像比对、完整源文件 SHA-256、统计与有限随机数检查 | 🧪 本地实现，尚未整体发布 |
| 编辑审查 | 原始研究/综述分流、引用与主张核对、图像出处、数字异常、证据台账 | 🧪 本地实现，尚未整体发布 |
| 跨论文原始矩阵匹配 | 局部复制、固定平移/缩放、少量改动、错位、转置；独立来源复算 | 📋 计划整合 NoFake，尚未部署或验收 |
| 持久化指纹数据库 | 公开文件语料、原格映射、候选索引、新数据增量检索 | 📋 计划，尚无全量索引 |

本地发表后审查引擎在增加公开数据入口后，通过了 **44/44 项内置合成回归断言**。这不是对医疗数据的真实世界检出率、误报率或临床有效性评测，也不是本仓库发布的测试套件计数。

## 公开数据清单工具

仅需要 Python 3.10+ 标准库、互联网连接和新建的输出路径。无需 API 密钥或账户。

```bash
mkdir -p results
python3 -B scripts/public_inventory.py '10.1038/s41467-026-68371-x' --out results/inventory.json
```

支持多个明确公开的 DOI / PMCID，每次最多 20 个。工具只检索元数据和文件清单：来源、版本、文件大小、公开下载地址、许可线索、可能的表格或矩阵文件及未覆盖项。不会下载任何附件、上传数据、执行论文附件、比较矩阵或自动对外发布结论。退出码 2 表示结果已写出但有检索缺口，或参数不合规；检查输出和实际错误。

真实接口验证：一个明确的开放获取论文 DOI 在 PMC AWS 与 BioStudies 分别返回 5 个 Excel 候选；这可能是同一批文件的镜像，不能计为十份独立数据。实际文件内容未下载或检查。不要把文件名、ETag、数据登记号或清单命中当成独立测量或原始数据相同的证据。

离线单元测试（不访问网络）：

```bash
python3 -B -m unittest discover -s tests -v
```

## 规划中的数据流

```text
论文 DOI / PMCID → 公开文件发现 → 按许可及预算取得原件
   → 本地论文-数据台账 (版本、来源、SHA-256、实验单位)
   → [规划中] 矩阵局部指纹索引、候选检索
   → [规划中] 跨论文原格逐项复算
   → 报告覆盖范围、解释、未查项 → 人工复核
```

原始数据、运行日志与实际调查结果保留在受控本地工作区。公开和私有语料分开。已披露复用、共享对照、同源派生、单位换算和模拟数据可解释数值关系；重合不等于不端。定量筛查须报告实际搜索范围、缺失以及多重搜索带来的偶合风险。

## 数据资源和上游项目

- [PMC Open Access Dataset on AWS](https://registry.opendata.aws/ncbi-pmc/)、[NCBI Cloud Service](https://pmc.ncbi.nlm.nih.gov/tools/cloud/)（按文章和文件许可使用）
- [Europe PMC REST API](https://europepmc.org/RestfulWebService)、[EMBL-EBI BioStudies](https://www.ebi.ac.uk/biostudies/EuropePMC/help)
- [NoFake](https://github.com/LagouSage/NoFake)：规划中的数值核查适配器，原项目 MIT 代码及其第三方许可独立保留。本仓尚未复制或集成其程序。
- 现有本地审查曾采用外部 PaperConan、Research Integrity Auditor、Nature Skills、开放图像取证组件、R 统计包及 [Metascience Observatory RNG detector](https://github.com/The-Metascience-Observatory/metascience-observatory-rng-detector) 的组件。尚未把这些组件或运行器打包；后续发布须保留各原始许可、版本和归属说明。

仓库首次发布只包含独立编写的公开检索程序、合成测试、架构与路线图，不包含第三方源码、真实研究数据、凭据或内部审查结果。项目代码的开源许可尚待维护者确定；外部数据和第三方组件的许可独立适用。
