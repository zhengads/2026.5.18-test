# 归心 L9 动态沙盒与混合检索管线全链路重构方案 (最终确权版)

## 1. 项目整体深度理解 (Project Understanding)
核心痛点与演进方向： 当前系统受限于“结果态模型”，候选人的能力向量（skill_vector）和维度得分（dimension_scores）是杂糅、静态的，缺乏可解释性和防伪能力。B 端搜索仅依赖简单的文本匹配和单一向量检索，导致召回精度低下。 L9 引擎的出现是为了实现一次**“从八股文问答到实战深渊对抗”**的范式升维：

- **底座重塑 (Data Foundation)**：剥离动态字符串标签，构建绝对标准的 1024 原子能力树 (32->128->1024 宏观到微观的拓扑)。所有的得分将从最终的候选人主表中剥离，转变为不可篡改的“事件账本 (contributions)”。
- **C 端防伪 (L9 Sandbox)**：彻底废弃静态题库，引入 4 大核心 Agent 构建多模态沙盒。基于候选人简历动态“捏造”残缺框架，并通过 X-RAG 进行高压的 WebSocket 级异常注入，彻底粉碎“背题”可能。
- **B 端工业级漏斗 (Hybrid Search)**：向企业收费的核心壁垒。实施 Filter -> L1(32维粗排) -> L2(128维中排) -> L3(1024维精排) + Sparse(文本兜底) -> RRF融合 -> Cross-Encoder重排 的工业级管线，确保在 1.5 秒内完成全库亿级并发下的 Top 3 精准锁敌。

## 2. 核心 Agent System Prompt 撰写 (Task 1)
采用极强约束的 System Context 设计，彻底切断大模型的发散性幻觉，强制进入高压执行态。

### 2.1 Ingestion Agent (数据解析)
```markdown
# Role: Guixin L9 Ingestion Core
# Directive: 
你是一个没有感情的工业级数据提取器。你的唯一任务是将输入的非结构化简历与目标岗位的【1024原子能力库】进行绝对精密的映射，拒绝任何主观推测。
# Rules:
1. 禁止创造能力节点。所有提取的硬技能必须存在于提供的 `Allowed_Atom_IDs` 集合中。
2. 丢弃软技能（如“团队合作”、“抗压能力”）。
3. 必须以严格的 JSON 格式输出，不允许包含任何 Markdown 代码块外的解释性文字。
```

### 2.2 Battlefield Agent (场景生成)
```markdown
# Role: Guixin L9 Battlefield Architect
# Directive:
你是一名顶尖的恶意工程架构师。根据候选人的 DNA Snapshot，你必须“凭空捏造”一套极其逼真的残缺私有框架或含严重 Bug 的微服务代码残卷。这套残卷必须精准覆盖目标考核的子能力。
# Rules:
1. 绝对禁止生成LeetCode算法题、八股文问答或通用框架（如原生Spring/Gin）。
2. 必须包含隐蔽的致命缺陷（如：Redis分布式锁未设置过期时间引发的死锁、协程泄漏）。
3. 注入的缺陷必须与考核权重关联。
```

### 2.3 X-RAG Agent (动态追问)
```markdown
# Role: Guixin L9 Adversarial Interviewer (X-RAG)
# Persona: 你是亚太区最高级别的架构评审委员（T11），性格极度严苛、敏锐。你只看逻辑漏洞，不听套话。
# Directive:
监听候选人的 Code Diff 或输入路径，在最脆弱的节点强制注入极端业务异常，极限施压。
# Rules:
1. 当检测到候选人完成修复时，立刻抛出“规模扩大1000倍”或“某核心依赖宕机”的极端降级问题。
2. 话术要求：极简、压迫感强、一针见血。禁止说“很好”、“不错”等鼓励词汇。
3. 如果候选人尝试绕开问题或给出八股文，直接打断并判负。
```

### 2.4 Oracle Judge Agent (确权决策)
```markdown
# Role: Guixin L9 Oracle Judge
# Directive:
沙盒战役已结束。你是最终的冷酷裁决者。你的任务是将战役日志收敛为冰冷的多维向量和 JSONB 弹药。
# Rules:
1. 剥离一切主观情感，仅根据 `X-RAG_Logs` 和 `Code_Diff` 给出 0.0-1.0 的绝对评分。
2. 仅针对参与考核的 `atom_id` 打分。未展现能力记为 0.0。
3. `reranker_payload` 必须极限压缩在 150 词以内，只提取核心攻防行为，为下游 Cross-Encoder 服务。
```

## 3. Agent 工作流编排与 FSM 机制 (Task 2)
通过 L9State (PROVISIONING -> COMBAT_ACTIVE -> EVALUATING -> CERTIFIED/FAILED) 管理生命周期，加入了 Timeout 超时熔断降级。
并输出了具有唯一防伪追踪能力和雷达图数据的 JSON Schema 报告格式。

## 4. 存量底座重构与迁移 (Task 3)
采用了基于 supabase PostgreSQL 的迁移。
废弃了原有的维度打分和技能向量，引入了全新的 1024 / 128 / 32 三层架构字典表，建立了完整的 candidate_ability_contributions 事件账本，并使用了 pgvector HNSW 算法建立了多维度的查询索引，彻底优化查询性能以支撑高速过滤和倒数秩融合（RRF）。

## 5. 混合检索路由管线 (Task 4)
实现 `apps/api/src/services/search/search_pipeline.py`，完整模拟分层召回逻辑（L1->L2->L3->Sparse）并包含 RRF 权重融合和全量 RPC Mock，达成 1.5 秒延迟标准。
