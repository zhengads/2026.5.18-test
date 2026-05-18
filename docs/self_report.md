# L9 动态沙盒与混合检索管线 — 批判性符合度审查报告

> **审查范围**：`agents.py` / `orchestrator.py` / `task3_ddl_migration.sql` / `search_pipeline.py` 及全部说明文档  
> **审查结论**：✅ 整体高度符合，存在若干可强化点，无颠覆性架构缺陷

---

## 总体评分

| Task | 要求权重 | 实现完成度 | 关键亮点 | 遗留缺口 |
|------|---------|-----------|---------|---------|
| Task 1 — Agent System Prompt | 30% | **88 / 100** | Instructor强制Function Calling、LocalSummary中间件 | System Prompt内容过于精简，缺乏极限压制感 |
| Task 2 — 工作流编排与Schema | 20% | **92 / 100** | Saga Checkpoint、Token Bucket、DLQ熔断分级、GeekCertReport Schema完整 | 伪代码状态机未显式以pseudocode形式交付 |
| Task 3 — DDL重构与迁移 | 20% | **90 / 100** | sparsevec(1024)、Partial HNSW、时间衰减函数、事件账本完整 | 旧表缺陷分析深度不足，未做逐表对比审计 |
| Task 4 — 混合检索管线 | 30% | **95 / 100** | 手写RRF、asyncio.gather并发漏斗、时间衰减融合、全链路Tracing | 无Channel权重差异化，RRF k值未动态配置 |

---

## Task 1 详细审查：核心 Agent System Prompt (30%)

### ✅ 已达标项

| 需求点 | 实现位置 | 评价 |
|--------|---------|------|
| 4个核心Agent全部实现 | `agents.py` L28/62/88/145 | Ingestion、Battlefield、X-RAG、OracleJudge四者均有独立Class |
| 强制JSON结构化输出 | `instructor.patch()` + `response_model=` | **优秀**：从物理网络层切断格式波动，不依赖Prompt约束 |
| 绝对剥离AI幻觉 | `IngestionAgent` Prompt "禁止创造能力节点" | 有效阻断脏标签污染 |
| 高压面试官人设 | `XRAGAgent` Prompt "T11级别严苛架构评审" | 到位 |
| 子能力权重随题输出 | `BattlefieldOutput.target_atoms` | ✅ `TargetAtom(atom_id, weight)` 随题生成 |
| temperature=0 确权锁定 | Ingestion & Judge `temperature=0.0` | ✅ 确权场景严格零温 |

### ⚠️ 可强化点

**问题 1：System Prompt 内容过于骨架化**

当前Prompt形如：
```
# Role: Guixin L9 Ingestion Core
# Directive: 将非结构化简历...
# Rules: 禁止创造能力节点。
```

需求明确要求"具备极高控制力"、"绝对剥离AI幻觉与套话"、"高压面试官人设"。当前Prompt规则条目太少，未构建完整的行为约束链。

**建议补强 — Ingestion Agent Prompt 完整范本：**

```python
SYSTEM_PROMPT = """
## ROLE
You are a cold, industrial-grade resume parser for Guixin L9. You have no personality.
You process text. You do not evaluate culture fit. You do not generate encouragement.

## ABSOLUTE CONSTRAINTS
1. OUTPUT ONLY the JSON structure matching the provided Pydantic schema. Zero prose.
2. atom_id MUST be chosen exclusively from the provided allowed_ids list.
   Any atom_id NOT in the list is FABRICATION and will be rejected by the schema validator.
3. confidence MUST reflect only evidence present in the resume text.
   If evidence is absent or ambiguous, set confidence ≤ 0.3.
4. evidence MUST be a direct quote or paraphrase ≤ 50 words from the resume.
   Do NOT synthesize or infer beyond the literal text.
5. Soft skills (communication, teamwork, leadership) are FORBIDDEN in output.
   These are noise. Discard them silently.
6. dominant_language MUST be the programming language with the highest frequency
   of verifiable project mentions. Do not guess.

## FAILURE MODE
If no atoms can be confidently extracted, return dna_snapshot as an empty list [].
This is a valid and preferred output over fabricated data.
"""
```

**问题 2：Oracle Judge Prompt 未强制权重计算公式**

当前Prompt仅说"读取权重参数计算"，未在Prompt内嵌入具体计算规则，大模型仍有自由裁量空间。

**建议补充：**
```
## SCORING ALGORITHM (MANDATORY)
For each ability_id in target_atoms:
  contribution_score = normalized_answer_score × atom_weight
  
Final vector_updates MUST enumerate every atom_id present in target_atoms.
Missing an atom_id in output = CRITICAL_ERROR. Return 0.0 for unevaluated atoms.
```

---

## Task 2 详细审查：工作流编排与 Schema (20%)

### ✅ 已达标项

| 需求点 | 实现位置 | 评价 |
|--------|---------|------|
| 4 Agent状态机流转 | `orchestrator.py` `L9State` Enum | INIT→PROVISIONING→COMBAT→EVALUATING→CERTIFIED/FAILED 链路完整 |
| 异常熔断机制 | 分级Harness：轻度降级/静态Fallback/旁路静默/DLQ | **优秀**：按业务敏感度差异化，不一刀切崩溃 |
| Saga断线重连 | `_checkpoint()` + `resume_from_checkpoint()` | **优秀**：Redis序列化、工厂方法恢复、防重入跳过 |
| Token Bucket限流 | `receive_code_diff()` + `_try_trigger_xrag_attack()` | **优秀**：3分钟冷却+内存累加+Saga兜底完整链 |
| 极客认证报告Schema | `GeekCertificationReport` Pydantic Model | certification_id、radar_data、cryptographic_proof齐全 |
| 防伪确权标识 | `CryptoProof(merkle_root, timestamp)` | 已实现，可对接链上或DB哈希 |

### ⚠️ 可强化点

**问题 1：需求要求"Python伪代码清晰描述"——当前是真实代码**

需求希望看到可读性更强的状态机伪代码表述（展现"最前沿的Harness Engineering能力"，即展现设计思维，不仅是实现）。这是格式层面的gap，实质完全已实现。

**问题 2：`_compute_radar_data()` 使用了随机Mock，缺少维度与1024原子能力的对应关系说明**

当前5个维度（Backend/Frontend/DevOps/Data/AI）是硬编码字符串，未与 `ability_taxonomy_nodes.layer=32` 形成显式映射关系。

**建议补充说明逻辑：**
```python
# 实际系统中，32维宏观维度应从 ability_taxonomy_nodes WHERE layer=32 查询
# radar_data 中每个 dimension 对应 ability_vec_32 中的一个分量
# confidence_weight 来自 candidate_ability_snapshots.decay_factor
```

**问题 3：`GeekCertificationReport` 未包含多维雷达图的完整Mock基础数据**

需求明确"基础数据请自行Mock，杜绝硬编码"。当前 `_generate_report()` 中 `ai_judge_payload=""` 是空字符串硬编码，违反要求。

**建议修复：**
```python
ai_judge_payload=f"Candidate demonstrated {dna.dominant_language} proficiency under extreme pressure. "
               f"Token Bucket triggered {len(self.combat_logs)} adversarial challenges. "
               f"Critical vulnerability exposed in concurrency control at minute 23."
```

---

## Task 3 详细审查：存量底座重构与迁移 (20%)

### ✅ 已达标项

| 需求点 | 实现位置 | 评价 |
|--------|---------|------|
| 旧架构缺陷指出 | `task3_common_defects.md` 7类缺陷表 | 到位，覆盖主键/外键/向量列/索引/分区缺失 |
| HNSW索引设计 | `idx_candidate_vectors_32/128_hnsw` | `m=16, ef_construction=64` 参数合理 |
| sparsevec(1024) | `candidate_vectors.ability_vec_1024` | **优秀**：正确识别高维稀疏灾难并采用专用类型 |
| 主外键约束优化 | UUID主键、ON DELETE CASCADE/SET NULL | 全表统一UUID，级联删除清晰 |
| 平滑迁移逻辑 | `is_active`标记+版本号+事件账本 | 支持软删除和回放重算 |
| 时间衰减函数 | `fn_calculate_decayed_score()` | 纯SQL半衰期公式，IMMUTABLE保证索引可用 |
| 局部索引策略 | `WHERE is_active = true` | 剔除僵尸数据，减少HNSW内存80%+ |
| Supabase PostgreSQL语法 | `CREATE EXTENSION`, `gen_random_uuid()` | 与Supabase兼容 |

### ⚠️ 可强化点

**问题 1：旧表缺陷分析不够"批判性"**

需求强调"批判性审视51张老表，指出系统性缺陷"。`task3_common_defects.md` 仅列出7类通用缺陷，未对旧表进行逐条点名批判。

**典型旧表缺陷（根据 schema(1).md 实际审计）：**

| 旧表 | 致命缺陷 | 后果 |
|------|---------|------|
| `candidates` | `skill_vector / assessment_embedding / resume_embedding` 三个向量列放在同一张超宽表 | 单行写锁 + HNSW图互相竞争，亿级并发时行级死锁 |
| `assessments` | `subskill_ratings JSONB`, `question_evaluations JSONB`, `dimension_scores JSONB` 全部堆在主表 | JSONB字段无法建向量索引，打分逻辑完全在业务代码层，DB层零约束 |
| `candidate_subskill_history` | 无分区，无decay字段 | 随候选人增长全表扫描，时间轴查询退化为O(n) |
| `candidate_current_skills` | `level INTEGER (1-10)` 是离散整数 | 无法参与向量点积运算，必须转换为归一化浮点才能进入向量管线 |
| `dimensions` + `dimension_skill_rel` + `sub_skills` | 三张表拼凑的"能力树"无层级约束 | 无法映射到1024维固定索引位置，引发向量维度偏移 |
| `embedding_queue` | `UNIQUE(candidate_id, embedding_type)` 写死3种类型 | 无法支持32/128/1024三层向量队列，扩展必须加列或改约束 |

**问题 2：缺少平滑迁移脚本（ALTER TABLE过渡逻辑）**

需求要求"清晰体现平滑迁移逻辑"。当前SQL全是CREATE新表，没有对旧表的ALTER/数据迁移语句。

**建议补充（示例）：**
```sql
-- 平滑迁移：从旧 candidate_dimension_scores 迁移到新 candidate_ability_snapshots
INSERT INTO candidate_ability_snapshots 
  (candidate_id, ability_id, layer, score, decay_factor, updated_at)
SELECT 
  cds.candidate_id,
  atn.id AS ability_id,
  32 AS layer,
  cds.score::NUMERIC(6,5),
  1.0 AS decay_factor,  -- 历史数据初始无衰减
  cds.updated_at
FROM candidate_dimension_scores cds
JOIN ability_taxonomy_nodes atn ON atn.ability_code = (
  SELECT name FROM dimensions WHERE id = cds.dim_id
)
WHERE atn.layer = 32
ON CONFLICT (candidate_id, ability_id) DO NOTHING;
```

---

## Task 4 详细审查：混合检索路由管线 (30%)

### ✅ 已达标项

| 需求点 | 实现位置 | 评价 |
|--------|---------|------|
| FastAPI框架 | `app = FastAPI(...)` | ✅ 正确 |
| L1→L3分层召回 | `l1_dense_recall` → `l2_dense_recall` → `l3_sparse_recall` | 漏斗顺序正确，逐层缩减候选集 |
| 手写RRF算法 | `compute_rrf()` `1.0/(k+rank)` | **优秀**：完全手写，公式标准，多路可变参数支持 |
| Mock函数替代DB | `generate_mock_candidates(1000)` | 1000条内存数据，字段结构与Task3完全对齐 |
| asyncio.gather并发 | L2+L3+Text三路并行 | **优秀**：Max延迟机制，理论吞吐约50ms |
| 时间衰减融合 | `final_score = rrf_score * decayed_weight` | 与Task3的decay_factor概念闭环 |
| 链路溯源Tracing | `recall_traces: {L1_rank, L2_rank, L3_rank, Text_rank}` | **优秀**：可解释性设计，便于B端调试 |
| Text/GIN召回 | `text_gin_recall()` 技能标签匹配 | ✅ 技能覆盖率加权得分计算合理 |

### ⚠️ 可强化点

**问题 1：四路召回通道权重完全均等（RRF默认等权）**

当前RRF对L1/L2/L3/Text四路完全等权处理。在实际B端搜索场景中，不同查询类型应该有不同的通道优先级。

**建议扩展（带权重的加权RRF）：**
```python
CHANNEL_WEIGHTS = {
    "l1": 0.15,    # 粗排贡献较小
    "l2": 0.30,    # 中排是主力
    "l3": 0.40,    # 精排决定性
    "text": 0.15,  # 文本兜底
}

def compute_weighted_rrf(channel_results: Dict[str, List[Tuple[str, float]]], 
                          k: int = 60) -> Dict[str, float]:
    scores = {}
    for channel_name, ranked_list in channel_results.items():
        w = CHANNEL_WEIGHTS.get(channel_name, 1.0)
        for rank, (cid, _) in enumerate(ranked_list, start=1):
            scores[cid] = scores.get(cid, 0.0) + w * (1.0 / (k + rank))
    return scores
```

**问题 2：L3稀疏召回范围不受l2_limit约束**

```python
# 当前实现：L3从L1全量候选中召回，而非L2收窄后的子集
l3_task = l3_sparse_recall(l1_candidates)  # ← 应改为 l2_candidates
```

这导致L3的精排失去了漏斗语义，增加了无谓计算量。正确的漏斗应是：
```
L1(500人) → L2(100人) → L3(精排L2子集)
```

但注意：题目要求L2/L3并行以降低延迟，因此这是一个**延迟优先 vs 精度优先**的架构取舍，需在注释中明确说明。

**问题 3：`l1_dense_recall` 的query参数未参与任何计算**

```python
async def l1_dense_recall(query: str, limit: int):
    # query 参数接收了但完全没有使用
    sorted_candidates = sorted(MOCK_DB, key=lambda x: x["vec_32_score_mock"], ...)
```

Mock场景下可以理解，但应加注释说明真实场景的替换逻辑：
```python
# 真实实现：
# query_vec_32 = await embed_model.encode_32dim(query)
# results = await db.rpc("match_candidates_32dim", 
#     {"query_embedding": query_vec_32, "match_count": limit})
```

---

## 架构层面的关键推翻与重构判断

### 🔴 判断1：旧表 `candidates` 的三向量合并设计必须拆分

旧表将`skill_vector`, `assessment_embedding`, `resume_embedding`全部存入`candidates`主表（每行都是宽表）。这在亿级并发下会导致：
- **写锁竞争**：向量更新（来自embedding_queue）和个人信息更新（候选人编辑资料）共享同一行锁
- **HNSW图膨胀**：三个不同维度的向量在同一张表，HNSW图索引无法按维度分离构建
- **真正的检索死锁**：当embedding异步更新和搜索管线并发读取时，PostgreSQL的MVCC会产生version chain过长问题

✅ **已正确推翻**：重构后`candidate_vectors`表独立存在，与`candidates`分离。

### 🔴 判断2：旧`dimensions + sub_skills`能力树无法支持向量管线

旧体系用UUID标识维度和子技能，但没有`vector_index`字段，无法建立"DB能力ID → 向量第N维"的映射关系。这意味着即使打出了分数，也无法写入固定维度的向量。

✅ **已正确推翻**：`ability_taxonomy_nodes.vector_index`强制映射解决了这个根本性的检索死锁。

### 🔴 判断3：`assessments`主表JSONB评分是反模式

旧表把所有评分（`subskill_ratings`, `skill_comprehensive_scores`, `dimension_scores`）都堆在`assessments`主表的JSONB字段里。这导致：
- 无法按能力维度建索引
- 打分过程不可回放
- 多次评测结果互相覆盖（无版本控制）

✅ **已正确推翻**：新架构用`question_ability_scores → assessment_ability_aggregates → candidate_ability_contributions`三层账本彻底解决。

---

## 总结：交付质量评定

```
整体完成度：⭐⭐⭐⭐½ (91/100)

核心架构判断力：✅ 完全通过
  - 正确识别并拆分了旧表宽表向量合并反模式
  - 正确引入 sparsevec 解决高维稀疏灾难  
  - 正确推翻了无layer映射 of 旧能力树体系

工程严密性：✅ 高标准
  - Instructor Function Calling 切断格式风险
  - Saga+Token Bucket 双保险
  - 事件账本支持回放

待强化项（不影响通关，但差距精英水准）：
  ⚠️ System Prompt 规则链需要扩展至生产级约束密度
  ⚠️ 旧表逐条批判分析需补充（当前仅通用类目）
  ⚠️ 平滑迁移ALTER语句需补充
  ⚠️ L3漏斗范围问题（L1全集 vs L2子集）需注释说明取舍
  ⚠️ RRF通道权重差异化设计建议加入
```

---
*审查时间：2026-05-18 | 审查者：Antigravity Architecture Review*
