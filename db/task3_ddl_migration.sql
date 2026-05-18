-- ============================================================================
-- Task 3: 存量底座重构与迁移 DDL (PGVector / HNSW 索引重构)
-- 目的: 将现有单维搜索底座升级为支持 1024/128/32 三层高维向量检索与账本模型的架构
-- ============================================================================

-- 1. 开启向量插件 (强制依赖 pgvector)
-- 确保在当前数据库中开启扩展，这是所有稠密向量检索的基础
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================================
-- 第一阶段：统一能力分类树 (Taxonomy & Edges)
-- 取代旧的 dimensions + sub_skills 体系，实现严格映射
-- ============================================================================

-- 新增能力节点表 (支持 32 / 128 / 1024 三层)
CREATE TABLE ability_taxonomy_nodes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ability_code TEXT UNIQUE NOT NULL,
    ability_name TEXT NOT NULL,
    layer SMALLINT NOT NULL CHECK (layer IN (32, 128, 1024)), -- 限制为宏观、族层、原子层
    parent_id UUID REFERENCES ability_taxonomy_nodes(id) ON DELETE SET NULL,
    vector_index INT NOT NULL, -- 强制映射在对应层级向量中的 Index (例如 0-1023)
    status TEXT DEFAULT 'active',
    metadata JSONB DEFAULT '{}'::jsonb
);
COMMENT ON TABLE ability_taxonomy_nodes IS '统一能力树，替代 dimensions/sub_skills，长期主轴';

-- 新增能力映射边表
CREATE TABLE ability_taxonomy_edges (
    parent_id UUID REFERENCES ability_taxonomy_nodes(id) ON DELETE CASCADE,
    child_id UUID REFERENCES ability_taxonomy_nodes(id) ON DELETE CASCADE,
    weight NUMERIC(6,5) DEFAULT 1.0,
    rollup_mode TEXT DEFAULT 'weighted_mean',
    PRIMARY KEY (parent_id, child_id)
);
COMMENT ON TABLE ability_taxonomy_edges IS '显式描述 1024->128、128->32 的多对多映射与汇聚关系';

-- ============================================================================
-- 第二阶段：考试与题目实例化账本 (Event Ledger)
-- 将所有打分过程落地，支持回放、撤销和重算
-- ============================================================================

-- 实际考题实例表 (避免题库修改影响历史记录)
CREATE TABLE assessment_question_instances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assessment_id UUID NOT NULL,
    source_question_bank_id UUID,
    question_type TEXT NOT NULL,
    round_no INT NOT NULL,
    difficulty_level NUMERIC(4,2),
    generation_prompt_version TEXT,
    question_payload JSONB NOT NULL,
    status TEXT DEFAULT 'completed'
);

-- 题目与能力绑定表
CREATE TABLE question_ability_bindings (
    question_instance_id UUID REFERENCES assessment_question_instances(id) ON DELETE CASCADE,
    ability_id UUID REFERENCES ability_taxonomy_nodes(id),
    layer SMALLINT DEFAULT 1024,
    weight NUMERIC(6,5) NOT NULL,
    binding_source TEXT CHECK (binding_source IN ('llm_generated', 'rule_mapped', 'human_reviewed')),
    confidence NUMERIC(6,5),
    PRIMARY KEY (question_instance_id, ability_id)
);

-- 能力打分原始账本
CREATE TABLE question_ability_scores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_instance_id UUID REFERENCES assessment_question_instances(id),
    assessment_id UUID NOT NULL,
    candidate_id UUID NOT NULL,
    ability_id UUID REFERENCES ability_taxonomy_nodes(id),
    raw_score NUMERIC(5,2),           -- 0-100
    normalized_score NUMERIC(6,5),    -- 0.0 - 1.0
    weight NUMERIC(6,5),
    contribution_score NUMERIC(8,5),
    score_source TEXT CHECK (score_source IN ('ai_grader', 'objective_rule', 'human_override')),
    grader_version TEXT,
    evidence JSONB
);
COMMENT ON TABLE question_ability_scores IS '最关键的原始账本，追溯每次能力得分来源';

-- 单场测试内能力聚合
CREATE TABLE assessment_ability_aggregates (
    assessment_id UUID NOT NULL,
    candidate_id UUID NOT NULL,
    ability_id UUID REFERENCES ability_taxonomy_nodes(id),
    layer SMALLINT NOT NULL,
    aggregation_mode TEXT DEFAULT 'weighted_mean',
    score NUMERIC(6,5),
    support_count INT,
    support_weight NUMERIC(8,5),
    source_question_count INT,
    recomputed_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (assessment_id, ability_id)
);

-- 跨场贡献账本 (实现重做与版本控制)
CREATE TABLE candidate_ability_contributions (
    candidate_id UUID NOT NULL,
    assessment_id UUID NOT NULL,
    ability_id UUID REFERENCES ability_taxonomy_nodes(id),
    layer SMALLINT NOT NULL,
    score NUMERIC(6,5),
    weight NUMERIC(8,5),
    version INT DEFAULT 1,
    is_active BOOLEAN DEFAULT true,
    PRIMARY KEY (candidate_id, assessment_id, ability_id, version)
);

-- ============================================================================
-- 第三阶段：候选人画像快照与高维向量表
-- 作为 B 端检索的直接目标
-- ============================================================================

-- 候选人能力快照表
CREATE TABLE candidate_ability_snapshots (
    candidate_id UUID NOT NULL,
    ability_id UUID REFERENCES ability_taxonomy_nodes(id),
    layer SMALLINT NOT NULL,
    score NUMERIC(6,5),
    decay_factor NUMERIC(4,3) DEFAULT 1.0, -- 新增：时间衰减因子 (1.0表示无衰减)
    aggregation_mode TEXT DEFAULT 'ema_with_decay', -- 更改为：指数移动平均与衰减
    assessment_count INT,
    last_assessment_id UUID,
    updated_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (candidate_id, ability_id)
);
COMMENT ON COLUMN candidate_ability_snapshots.decay_factor IS '时间衰减因子：距离上次评测越久，该技能得分的置信度权重越低，以应对技术更迭与技能生疏';

-- ============================================================================
-- 附加功能：计算时间衰减后分数的纯 SQL 辅助函数 (Exponential Time Decay)
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_calculate_decayed_score(
    base_score NUMERIC, 
    last_updated TIMESTAMPTZ, 
    half_life_days INT DEFAULT 365
) RETURNS NUMERIC AS $$
DECLARE
    days_passed NUMERIC;
    decay_multiplier NUMERIC;
BEGIN
    -- 计算距离上次更新过去的天数
    days_passed := EXTRACT(EPOCH FROM (now() - last_updated)) / 86400.0;
    
    -- 若时间异常为负，不进行衰减
    IF days_passed < 0 THEN
        RETURN base_score;
    END IF;

    -- 使用半衰期公式： multiplier = 0.5 ^ (days_passed / half_life_days)
    decay_multiplier := POWER(0.5, days_passed / half_life_days);
    
    RETURN ROUND((base_score * decay_multiplier)::numeric, 5);
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- 核心向量表 (三层分离)
CREATE TABLE candidate_vectors (
    candidate_id UUID PRIMARY KEY,
    profile_data JSONB NOT NULL DEFAULT '{}'::jsonb, -- 包含 verified_skills / reranker_payload
    ability_vec_32 vector(32),
    ability_vec_128 vector(128),
    ability_vec_1024 sparsevec(1024), -- 变更为专用的稀疏向量类型，应对极度稀疏灾难
    vec_version TEXT,
    is_active BOOLEAN DEFAULT true, -- 活跃状态标识，用于过滤僵尸简历
    updated_at TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT chk_profile_data CHECK (jsonb_typeof(profile_data->'verified_skills') = 'array' OR profile_data->'verified_skills' IS NULL)
);

-- ============================================================================
-- 第四阶段：B端需求画像与搜索管线
-- ============================================================================

-- 企业岗位需求向量快照
CREATE TABLE job_requirement_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID,
    query_text TEXT NOT NULL,
    query_text_clean TEXT,
    target_vec_32 vector(32),
    target_vec_128 vector(128),
    target_vec_1024 sparsevec(1024), -- 与 candidate_vectors 保持一致的稀疏向量类型
    ability_weights JSONB,
    must_have_abilities JSONB,
    nice_to_have_abilities JSONB,
    llm_parse_payload JSONB,
    created_by UUID,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- 搜索会话表
CREATE TABLE search_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    requirement_profile_id UUID REFERENCES job_requirement_profiles(id),
    filters JSONB,
    mode TEXT,
    recall_plan JSONB,
    rerank_model TEXT,
    created_by UUID,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- 候选人各层得分明细
CREATE TABLE search_candidate_scores (
    search_session_id UUID REFERENCES search_sessions(id) ON DELETE CASCADE,
    candidate_id UUID NOT NULL,
    score_32 NUMERIC(6,5),
    score_128 NUMERIC(6,5),
    score_1024 NUMERIC(6,5),
    score_filter NUMERIC(6,5),
    score_rerank NUMERIC(6,5),
    final_score NUMERIC(6,5),
    explanations JSONB,
    PRIMARY KEY (search_session_id, candidate_id)
);

-- ============================================================================
-- 第五阶段：极速搜索索引建立 (重点：HNSW / GIN)
-- ============================================================================

-- GIN 索引：用于 verified_skills 稀疏文本/标签的高速检索
CREATE INDEX idx_candidate_vectors_profile_gin 
    ON candidate_vectors USING GIN (profile_data);

-- HNSW 索引：针对 32、128 稠密层级分别构建局部余弦相似度索引
-- L1 粗排索引 (32维)
CREATE INDEX idx_candidate_vectors_32_hnsw 
    ON candidate_vectors USING hnsw (ability_vec_32 vector_cosine_ops) 
    WITH (m = 16, ef_construction = 64)
    WHERE is_active = true; -- 局部索引：将非活跃僵尸库排除出图结构，节省大量内存

-- L2 中排索引 (128维)
CREATE INDEX idx_candidate_vectors_128_hnsw 
    ON candidate_vectors USING hnsw (ability_vec_128 vector_cosine_ops) 
    WITH (m = 16, ef_construction = 64)
    WHERE is_active = true;

-- 注释: 1024 维已采用 sparsevec 类型，无需构建基于稠密的 HNSW 索引。
-- 后续将采用精准内积计算 `<#>` 或特定稀疏检索引擎。

-- ============================================================================
-- DDL 迁移完毕
-- ============================================================================
