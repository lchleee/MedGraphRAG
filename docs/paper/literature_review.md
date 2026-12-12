# 医学人工智能文献综述（第二阶段成果）

> 检索日期：2026-12-12
> 检索范围：ACL Anthology、NeurIPS/ICLR/EMNLP 论文集、Nature / Nature Medicine、PubMed / MEDLINE、ACM Digital Library、MDPI、arXiv
> 时间窗：以近五年为主（2021–2025），保留 3 篇奠基性文献（RAG 2020、UMLS 2004、Hallucination 综述 2023）
> 筛选原则：优先正式发表；预印本单独标注；每篇均核对题名、作者、年份、出处与 DOI（无法核实 DOI 的条目只给出出处，不编造）
> 与本文的关系：本文指《医学知识图谱增强的问答与风险评估系统》（MedGraphRAG）

## 一、文献清单

| 编号 | 文献名称 | 作者 | 年份 | 发表来源 | DOI/链接 | 研究方法 | 主要发现 | 与本文的关联 |
|---|---|---|---|---|---|---|---|---|
| L1 | Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks | Lewis P, Perez E, Piktus A, et al. | 2020 | NeurIPS 2020: 9459-9474 | 10.48550/arXiv.2005.11401（arXiv 版） | 稠密检索+生成器联合建模 | 外部检索可显著改善知识密集型任务的事实性，生成内容可指向检索文档 | 本文普通 RAG 基线的方法来源 |
| L2 | Retrieval-Augmented Generation for Large Language Models: A Survey | Gao Y, Xiong Y, Bi Y, et al. | 2023 | arXiv:2312.10997（**预印本**） | 10.48550/arXiv.2312.10997 | 综述 | RAG 可拆为检索、增强、生成三阶段，检索质量与评估方法是主要瓶颈 | 第 2.1 节框架与"检索质量决定上限"的依据 |
| L3 | RAGAs: Automated Evaluation of Retrieval Augmented Generation | Es S, James J, Espinosa-Anke L, Schockaert S | 2024 | EACL 2024 Demo: 150-158 | 10.18653/v1/2024.eacl-demo.16 | 无参考自动评估 | 可用模型自动判断忠实度、答案相关性与上下文精确度 | 本文忠实度指标的思路来源（本文改用规则核对） |
| L4 | Enabling Large Language Models to Generate Text with Citations | Gao T, Yen H, Yu J, Chen D | 2023 | EMNLP 2023: 6465-6488 | 10.18653/v1/2023.emnlp-main.398 | 基准构建+自动评估 | 带引用生成可被自动评估，但既有模型引用准确率有限 | 本文"逐句标注+编号核对"的直接参照 |
| L5 | Benchmarking Retrieval-Augmented Generation for Medicine | Xiong G, Jin Q, Lu Z, Zhang A | 2024 | ACL Findings 2024: 6233-6251 | 10.18653/v1/2024.findings-acl.372 | 基准评测（7663 题、5 数据集） | 语料与检索器的组合显著影响医学 RAG 效果 | 本文检索参数、基线设定的依据；也是"评测只看准确率"的例证 |
| L6 | MedCPT: Contrastive Pre-trained Transformers with large-scale PubMed search logs for zero-shot biomedical information retrieval | Jin Q, Kim W, Chen Q, et al. | 2023 | Bioinformatics, 39(11): btad651 | 10.1093/bioinformatics/btad651 | 对比学习检索器 | 领域专用检索器优于通用检索器 | 本文嵌入模型选型的对照背景 |
| L7 | Large language models encode clinical knowledge | Singhal K, Azizi S, Tu T, et al. | 2023 | Nature, 620(7972): 172-180 | 10.1038/s41586-023-06291-2 | 模型+多轴人工评价 | 模型具备临床知识，但事实性与推理仍与专家有差距；提出多维度人工评价框架 | 本文评价维度（忠实度、幻觉、拒答）与"不宣称临床能力"的依据 |
| L8 | Toward expert-level medical question answering with large language models | Singhal K, Tu T, Gottweis J, et al. | 2025 | Nature Medicine, 31(3): 943-950 | 10.1038/s41591-024-03423-7 | Med-PaLM 2，基准+人工评分 | 在多项医学基准上接近专家水平，但错误仍存在 | 说明"高分不等于安全"，支撑本文的安全边界设计 |
| L9 | Large language models in medicine | Thirunavukarasu A J, Ting D S J, Elangovan K, et al. | 2023 | Nature Medicine, 29(8): 1930-1940 | 10.1038/s41591-023-02448-8 | 综述 | 临床部署受幻觉、可解释性、监管与责任边界限制 | 第 1.1 节"为什么必须做证据约束"的引证 |
| L10 | Survey of Hallucination in Natural Language Generation | Ji Z, Lee N, Frieske R, et al. | 2023 | ACM Computing Surveys, 55(12): 1-38 | 10.1145/3571730 | 综述 | 幻觉有系统分类，缓解依赖外部知识约束与评估方法 | 本文幻觉定义与判定口径 |
| L11 | What Disease Does This Patient Have? A Large-Scale Open Domain Question Answering Dataset from Medical Exams | Jin D, Pan E, Oufattole N, et al. | 2021 | Applied Sciences, 11(14): 6421 | 10.3390/app11146421 | 数据集构建 | 开放域医学问答难度高，最佳方法远未饱和 | 说明医学 QA 评测基准的来源；本文自建中文题库的背景 |
| L12 | MedMCQA: A Large-scale Multi-Subject Multi-Choice Dataset for Medical domain Question Answering | Pal A, Umapathi L K, Sankarasubbu M | 2022 | CHIL 2022（PMLR 174） | 10.48550/arXiv.2203.14371（arXiv 版） | 数据集构建 | 多学科医学选择题基准，覆盖面广 | 同上，用于说明"公共基准以选择题为主，自由问答评测少" |
| L13 | Knowledge Graphs | Hogan A, Blomqvist E, Cochez M, et al. | 2021 | ACM Computing Surveys, 54(4): 71 | 10.1145/3447772 | 综述 | 给出知识图谱的形式化定义、查询与推理范式 | 第 2.2 节属性图建模的理论依据 |
| L14 | The Unified Medical Language System (UMLS): integrating biomedical terminology | Bodenreider O | 2004 | Nucleic Acids Research, 32(Database issue): D267-D270 | 10.1093/nar/gkh061 | 术语系统 | UMLS 整合多套生物医学术语体系，是术语标准化的基础设施 | 本文图谱未对齐 UMLS，属可声明的局限 |
| L15 | 医学知识图谱构建技术及发展现状研究 | 黄贺瑄, 王晓燕, 顾正位, 等 | 2023 | 计算机工程与应用, 59(13): 33-48 | 中文核心期刊（CNKI 可查） | 综述 | 中文医学图谱构建分抽取、表示、融合、推理四环节，术语标准化与标注语料是主要障碍 | 第 3.3 节构建流程与"知识规模有限"的依据 |
| L16 | Advancements in Complex Knowledge Graph Question Answering: A Survey | Song Y, 等 | 2023 | Electronics, 12(21): 4395 | 10.3390/electronics12214395 | 综述 | 复杂 KGQA 依赖多跳与约束推理，单跳邻居检索不足以覆盖 | 本文跨实体题型的背景；也说明本文只用"邻居事实"是简化 |
| L17 | From Local to Global: A Graph RAG Approach to Query-Focused Summarization | Edge D, Trinh H, Cheng N, et al. | 2024 | arXiv:2404.16130（**预印本**） | 10.48550/arXiv.2404.16130 | 图索引+社区摘要 | 图结构能改善面向整库的全局性问题 | 第 2.2/4.3 节图检索思路来源 |
| L18 | Medical Graph RAG: Evidence-based Medical Large Language Model via Graph Retrieval-Augmented Generation | Wu J, Zhu J, Qi Y, et al. | 2025 | **ACL 2025: 28443-28467** | 10.18653/v1/2025.acl-long.1381 | 医学图谱+分层图索引+私有数据 | 图检索可提升医学回答的证据性与安全性 | **与本文同名、最相近的工作**，必须区分；已由预印本升级为正式论文 |
| L19 | Think-on-Graph: Deep and Responsible Reasoning of Large Language Model on Knowledge Graph | Sun J, Xu C, Tang L, et al. | 2024 | ICLR 2024 | 出处：ICLR 2024（OpenReview） | KG 上的迭代式搜索推理 | 无需训练即可提升多跳推理与可解释性，但依赖高质量图谱与多次查询 | 图谱用于推理的替代路线；本文只用一次邻居查询，成本更低但推理更浅 |
| L20 | LightRAG: Simple and Fast Retrieval-Augmented Generation | Guo Z, Xia L, Yu Y, et al. | 2024 | arXiv:2410.05779（**预印本**） | 10.48550/arXiv.2410.05779 | 双层图索引+增量更新 | 降低 GraphRAG 的构建与查询成本 | GraphRAG 工程化的后续，说明"成本"是该路线的主要问题 |
| L21 | RAG in Health Care: A Novel Framework for Improving Communication and Decision-Making by Addressing LLM Limitations | 佚名（NEJM AI 编辑部文章） | 2024 | NEJM AI, 2025;2(1) | 10.1056/AIra2400380 | 框架综述 | RAG 可缓解大模型的知识时效与幻觉，但需治理与责任界定 | 说明医学 RAG 的应用背景与治理要求 |

> 说明：L11 的 DOI 已于 2026-12-12 二次核实（10.3390/app11146421）；L2、L17、L20 为预印本，按规范不计入正式文献篇数。

## 二、分方向综述

### 1. 医学大语言模型研究进展

医学大模型的能力在近三年被反复测量。Med-PaLM 在多项医学问答基准上超过此前方法，并在事实性、理解、推理、潜在危害等维度建立了人工评价框架（L7）；Med-PaLM 2 进一步在 MedQA 等基准上接近专家水平（L8）。但两项工作都报告了残留错误，Thirunavukarasu 等的综述也指出，临床部署的障碍集中在幻觉、可解释性与责任边界（L9），幻觉本身有其系统分类与成因（L10）。

评测方法同步演进：公开基准以选择题为主（L11、L12），便于横向比较，但选择题的形式掩盖了"回答是否可核查"这一维度——模型可以答对选项而说不出依据。这正是本文把评价重心放在"依据"而非"选项"的原因。

### 2. 医学 RAG 研究进展

RAG 由 Lewis 等提出，用外部索引补足参数化知识的时效与来源问题（L1）；综述工作把 RAG 拆为检索、增强、生成三阶段，并指出检索质量与评估方法是主要瓶颈（L2）。医学领域的关键证据来自 MIRAGE：同一批问题上，语料与检索器的组合会显著改变效果（L5），说明"医学 RAG 好不好"很大程度取决于检索端，而不是生成端。

检索端本身也有专门研究：MedCPT 用 PubMed 点击日志做对比学习，零样本检索优于通用模型（L6）。评估端则出现两类路线：一类用模型自动判断忠实度等指标（RAGAS，L3），一类要求生成带引用的文本并自动核对引用（ALCE，L4）。后者与本文最接近——但 ALCE 面向通用开放域，未涉及医学知识图谱与结构化事实。

### 3. 医学知识图谱研究进展

知识图谱的形式化定义、查询与推理范式已较成熟（L13）；医学领域的术语基础设施以 UMLS 为代表（L14）。中文医学图谱的构建流程被概括为抽取、表示、融合、推理四环节，主要障碍是术语标准化程度不高、标注语料缺乏（L15）。问答侧的进展集中在复杂 KGQA：多跳、约束与聚合类问题需要专门的推理策略，单跳邻居检索并不够用（L16）。

这对本文构成一个必须承认的限制：本文只做"实体邻居 + 意图过滤"的单跳事实注入，跨实体题的正确率依靠图谱关系的稠密程度，而非推理算法。

### 4. GraphRAG 及其在医学问答中的应用

GraphRAG 的原始动机是"全局性问题"：先把文档抽成实体关系图，再对社区生成摘要（L17）。后续工作主要解决成本问题——LightRAG 用双层图索引与增量更新降低构建开销（L20）；另一条路线不预建摘要，而是让模型在图上做迭代式搜索推理（ToG，L19），可解释性更好但查询次数多。

医学场景的代表工作是 Wu 等的 MedGraphRAG：用医学图谱构建分层索引，面向私有医疗数据生成"有证据"的回答（L18）。该工作 2025 年正式发表于 ACL，其标题已改为"Evidence-based Medical Large Language Model"，说明"证据性"已成为该路线的核心主张。

### 5. 当前研究存在的不足（逐条给出依据）

1. **引用粒度仍以文档或子图为单位。** ALCE 证明引用可以被自动评估，但其评估对象是通用语料下的段落引用（L4）；MIRAGE 关注的是端到端准确率，未评价"每一句是否有依据"（L5）。在医学图谱场景下，把结构化事实逐条编号并逐句核对的做法，检索到的文献中未见同类实现。
2. **拒答与安全边界缺少统一口径。** RAGAS 的指标覆盖忠实度与相关性（L3），但对"证据不足时应如何拒答"没有定义；Med-PaLM 系列用人工多轴评分，成本高且难以复现（L7、L8）。
3. **图谱与模型的职责边界少有讨论。** Wu 等仍以模型为生成与判断中心（L18）；ToG 把推理交给模型在图上搜索（L19）。分级、阈值这类需要可审计的判断该由谁做，现有文献讨论不多。
4. **中文医学图谱规模小、术语不统一。** 中文综述明确指出术语标准化与标注语料是主要障碍（L15），UMLS 这类基础设施又主要面向英文（L14）。
5. **评测多为单次运行、同源题库。** 公开基准（L11、L12）与本文自建题库都存在"题目与知识库同源"的风险，文献中少有对同一配置重复运行并报告波动的做法。

> 以上不足限定在本文检索到的文献范围内，不构成"研究空白"的断言；也不意味着本文已解决这些问题——本文只在一个课程规模的系统上给出了其中两点的工程实现。

### 6. 本文研究切入点

本文不提出新的检索或推理算法，而是把三个工程问题做实：

（1）**证据粒度**：把图谱事实与文本片段统一编号，要求模型逐句标注、由系统核对编号真实性，并对未标注句子按字面重合给出四档支持程度——对应第 5 点的不足 1。

（2）**职责边界**：分级、红旗与计分交给确定性规则引擎，模型只做抽取与措辞，并保留降级路径——对应不足 3。

（3）**共享底座**：问答与风险评估共用同一图谱、别名词典与匹配服务，避免知识组织重复建设——这是工程贡献，不是算法贡献。

同时明确本文不解决的：多跳推理（不足见 L16）、术语标准化（L14、L15）、临床有效性验证（L7、L8、L9）。

## 三、对论文的具体修改建议

| 位置 | 建议 | 依据 |
|---|---|---|
| 参考文献 [5] | **升级为 ACL 2025 正式版**：Wu J, Zhu J, Qi Y, et al. Medical Graph RAG: Evidence-based Medical Large Language Model via Graph Retrieval-Augmented Generation[C]//ACL 2025: 28443-28467. DOI 10.18653/v1/2025.acl-long.1381 | L18 |
| 1.2.2 | 同名区分需更新：对方已由预印本转为 ACL 正式论文，标题强调"Evidence-based"，且面向私有医疗数据；本文的差异应改为"逐句编号核对 + 规则/模型分离 + 课程规模中文图谱" | L18 |
| 1.2 各小节 | 补 2–3 处引用（L3/L4 在 RAG 评估段，L16 在跨实体段，L19 在图谱推理段） | L3、L4、L16、L19 |
| 5.8 局限 | 增加"未对齐 UMLS 等术语标准"（L14）与"单跳检索无法覆盖多跳推理"（L16）两条 | L14、L16 |
| 2.2 | 可补一句"图谱推理的更强形式是图上搜索（ToG），本文未采用" | L19 |

## 四、正式文献篇数变化

| 项目 | 修改前 | 修改后 |
|---|---|---|
| 正式文献（不含预印本） | 10 篇（卡线） | **11 篇**（L18 升级为 ACL 2025） |
| 预印本 | 2 篇 | 3 篇（Edge、LightRAG，另 RAG 综述若引用） |

## 五、未采用的条目（避免凑数）

- 多篇 2025 年医学 RAG 综述（检索到但无法确认完整出版信息）；
- HealthBench 相关论文（仅检索到二手引用，未确认原始页面）；
- 中文医学知识图谱应用论文若干（缺作者信息，未采用）；
- 与本文方法无直接关系的通用 RAG 改进（如 Self-RAG 已引，其余未展开）。


## 六、执行记录（2026-12-12）

- 按作者决定，参考文献 [5]（Wu 等）**保持 arXiv 预印本**，未升级为 ACL 2025 正式版；因此正式文献为 14 篇（16 篇中 2 篇预印本）。
- 已按"文中出现顺序"重编全部 16 条参考文献：首次出现顺序现为 1→16 严格递增，无未引用条目。
- 已插入 4 条新文献：RAGAS（[7]）、ALCE（[8]）、ToG（[10]）、KGQA 综述（[11]）。
- 已在 5.8 增补两条局限：未对齐 UMLS 术语体系；只做单跳邻居检索。
