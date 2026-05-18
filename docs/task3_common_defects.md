# 常见缺陷汇总（旧表）

| 缺陷类别 | 典型表现 | 影响 | 解决思路 |
|----------|----------|------|----------|
| 主键缺失或非 UUID | `id SERIAL`、`INTEGER` | 难以全局唯一标识，迁移到分布式系统时冲突风险 | 使用 `uuid NOT NULL DEFAULT gen_random_uuid()` 并设为 `PRIMARY KEY` |
| 外键缺失 | 多表之间仅靠业务代码关联 | 数据完整性无法在 DB 层保证，导致孤立记录 | 为关联列添加 `REFERENCES other_table(id) ON DELETE CASCADE/SET NULL` |
| 缺少时间戳 | 表中没有 `created_at`/`updated_at` | 无法进行基于时间的分区、审计或衰减计算 | 添加 `created_at TIMESTAMPTZ DEFAULT now()`, `updated_at TIMESTAMPTZ` |
| 缺少活跃标记 | 删除记录直接 `DELETE` | 并发场景下易产生 “脏读” 与索引膨胀 | 增加 `is_active BOOLEAN DEFAULT true`，在查询中加入 `WHERE is_active = true` |
| 向量列缺失或使用仅 `float[]` | 只能做稠密向量，无法利用 pgvector 的 HNSW | 检索效率低，难以支持 1024 维稀疏向量 | 替换为 `vector(32)`, `vector(128)`, `sparsevec(1024)` 并创建对应 HNSW 索引 |
| 索引不适配查询模式 | 仅 B‑tree 索引在全文检索、向量相似度查询时失效 | 查询慢、CPU 占用高 | 为向量列使用 `USING hnsw (col vector_cosine_ops)`；为 JSONB/tag 列使用 `GIN` |
| 未分区的大表 | `candidate_vectors`, `search_sessions` 等数十万‑上百万行 | 并发写入时锁竞争、查询全表扫描 | 使用 `PARTITION BY RANGE (created_at)` 或 `HASH (candidate_id)` |

---
**注**：以上缺陷在 `schema(1).md` 中的 51 张旧表中普遍存在，后续已在 `task3_schema_review_report.md` 中给出对应的改进 DDL 示例。
