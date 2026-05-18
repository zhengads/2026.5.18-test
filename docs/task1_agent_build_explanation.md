# Task 1: 核心 Agent 构建与设计逻辑解析

本文件详细阐述了 `agents.py` 中代码编写的具体流程、设计取舍，以及它如何与《归心 L9 出题与 B 端混合检索重构》方案形成完美的逻辑闭环。

---

## 一、 Agent 构建流程与代码逻辑解释

### 1. Ingestion Agent (数据解析清洗器)
*   **重构方案比对**：方案要求“将候选人简历通过 role_schemas 过滤，生成 Candidate_DNA.json”。
*   **代码逻辑说明**：
    *   通过 `Pydantic` 设计了强类型的 `ExtractedAtom` Schema。
    *   **关键注释解析**：在 Schema 中要求输出 `atom_id` 与 `confidence`。由于过去大模型极易“捏造”标签，代码级强制声明必须映射到提供的 `role_schemas ID` 列表中，这从根本上阻断了脏标签污染底层数据库的可能，满足亚太区工程规范中的“输入边界严控”原则。
*   **Prompt 纪律**：注入了“没有感情的工业级数据解析提取器”人设，直接斩断所有软素质分析，只认硬骨头。

### 2. Battlefield Agent (沙盒捏造系统)
*   **重构方案比对**：方案要求“凭空捏造私有框架，废掉模型预训练背题能力”且需求中明确“出题能包含题目和题目相关子能力权重”。
*   **代码逻辑说明**：
    *   引入 `TargetAtom` Schema，强制输出出题结果时必须附带 `atom_id` 和对应的 `weight` (0.0-1.0)。
    *   **为什么这么设计**：这是从“静态八股文”向“事件账本模型”跨越的关键。题目不再是一个孤立的分数，而是一个分布矩阵。比如一道高并发题被大模型精确切分为“并发控制占60%权重”和“锁机制占40%权重”。

### 3. X-RAG Agent (动态高压对抗仪)
*   **重构方案比对**：方案要求“在核心逻辑脆弱点强制注入异常，生成弹窗追问”。
*   **代码逻辑说明**：
    *   构建了 `XRAGAction` 控制平面，这并非一个传统的 LLM 聊天接口，而是一个“决策触发器”。它的输出结果（`inject_exception: bool` 和 `severity_level`）将直接对接系统的 WebSocket 网关层。
    *   **人设与纪律设计**：在 Prompt 中植入了 `T11 级别严苛架构评审委员` 人设，并在 Rule2 明确禁止大模型常用废话（如“很好”、“接下来”等礼貌冗余词）。保持压迫感是测出候选人真实水平的唯一法则。

### 4. Oracle Judge Agent (最终确权判官)
*   **重构方案比对**：方案要求输出三位一体的数据包：Vector(1024维打分), JSONB(BM25验证硬技能) 和 JSONB(Reranker弹药)。需求明确“根据每道题和每道题的关联子能力权重进行综合评分并且把最终数据输入1024维度表格”。
*   **代码逻辑说明**：
    *   在 `OracleJudgeOutput` 中严格复刻了三位一体结构：`vector_updates`、`verified_skills`、`reranker_payload`。
    *   在 Prompt 强制执行**客观加权公式**。强制 Judge Agent 不允许给出“整体印象分”，而是必须读取 Battlefield 阶段注入的 `weight` 进行加权结算。
    *   `reranker_payload` 字段通过 Pydantic Field 的 description 做了 150 词上限阻断。**编写原因**：这一段字段后续将被直接拉取送往极其吃算力的 Cross-Encoder 模型。如果不强约束长度，大模型生成的长篇废话将直接拖死 1.5 秒延迟红线的搜索管线。

---

## 二、 工业级落地防御机制 (Implemented Defense Mechanisms)

在对大模型不可靠性保持极度辩证的过程中，我们在 `agents.py` 中直接将以下两大“容灾方案”落地转化为了核心防御代码，彻底切断了潜在的生产级故障：

1.  **引入 Instructor 库切断输出格式波动风险：**
    *   **风险痛点**：即使在 Prompt 中三令五申“严格输出 JSON”，大模型仍可能在极少数情况下包裹多余的 Markdown 标记或混入解释性废话。
    *   **落地代码实现**：我们在 `agents.py` 头部通过 `instructor.patch(AsyncOpenAI(...))` 包装了客户端，并在所有 Agent 的 `run()` 或 `evaluate()` 调用中强制传入了 `response_model=...` 参数。这意味着在底层物理网络通信中，Instructor 会将我们的 Pydantic Schema 转换为严格的 OpenAI Function Calling 规范。大模型不遵循结构化输出的可能性被从物理层面上彻底清零。

2.  **引入 LocalSummaryAgent 避免“法官腐败”与中间遗忘症：**
    *   **风险痛点**：如果让 Oracle Judge 根据长达几十分钟、数万 Tokens 的 WebSocket 对话原片日志计算分数，必然会导致上下文溢出和“中间遗忘现象(Lost in the Middle)”，引发最终的 1024 维打分严重偏颇。
    *   **落地代码实现**：我们将判卷阶段切分为两层架构。在代码中显式新增了一个中间件代理 `LocalSummaryAgent`。它负责每 5 分钟对沙盒日志进行一次短周期压缩（调用速度更快的低成本模型）。最终的 `OracleJudgeAgent` 不再阅读原片，只阅读高度结构化的 `LocalSummaryOutput` 数组大纲进行打分，极大提升了打分的抗干扰能力。
