import asyncio
import math
import random
import uuid
import time
from typing import List, Dict, Any, Tuple
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(
    title="Guixin L9 B-End Hybrid Search Routing Pipeline",
    description="Asynchronous production-grade implementation of L1-L3 layered recall and RRF algorithm.",
    version="1.1.0"
)

# ------------------------------------------------------------------------
# 1. Models & Schemas
# ------------------------------------------------------------------------

class SearchRequest(BaseModel):
    query: str = Field(..., description="B端用户的自然语言搜索词")
    required_skills: List[str] = Field(default_factory=list, description="必须包含的硬技能标签(对应Text/GIN索引)")
    top_k: int = Field(10, description="最终返回的候选人数量")
    l1_limit: int = Field(500, description="L1(32维)粗排截断数量")
    l2_limit: int = Field(100, description="L2(128维)中排截断数量")

class CandidateResult(BaseModel):
    candidate_id: str
    final_rrf_score: float
    recall_traces: Dict[str, Any] = Field(description="记录候选人是从哪些链路召回的，以及各链路的原始Rank")
    profile_data: Dict[str, Any]

class SearchResponse(BaseModel):
    latency_ms: float
    total_candidates_evaluated: int
    results: List[CandidateResult]

# ------------------------------------------------------------------------
# 2. Mock Data Engine (模拟存量底座与 pgvector/sparsevec)
# ------------------------------------------------------------------------

def generate_mock_candidates(num: int = 1000) -> List[Dict]:
    candidates = []
    skills_pool = ["Golang", "Python", "Java", "Redis", "Kafka", "K8s", "Docker", "MySQL", "PostgreSQL", "React"]
    for _ in range(num):
        candidate = {
            "candidate_id": str(uuid.uuid4()),
            "profile_data": {
                "name": f"Candidate_{random.randint(1000, 9999)}",
                "verified_skills": random.sample(skills_pool, k=random.randint(2, 6)),
                # 模拟 Task 3 中的 Time-Decay (时间衰减) 处理后的权重
                "base_decayed_weight": round(random.uniform(0.6, 1.0), 2)
            },
            "vec_32_score_mock": random.random(),
            "vec_128_score_mock": random.random(),
            "vec_1024_sparse_score_mock": random.random() * random.choice([0, 1]),
            "text_score_mock": random.random()
        }
        candidates.append(candidate)
    return candidates

# 全局内存数据
MOCK_DB = generate_mock_candidates(1000)

# ------------------------------------------------------------------------
# 3. Asynchronous Recall Engines (异步并发召回引擎)
# ------------------------------------------------------------------------

async def l1_dense_recall(query: str, limit: int) -> List[Tuple[str, float]]:
    """
    L1 粗排 (异步模拟): 基于 32 维稠密 HNSW 索引查询。
    模拟数据库 I/O 开销与高性能索引耗时。
    """
    # 模拟 HNSW 索引的超高性能响应时间 (8ms - 15ms)
    await asyncio.sleep(random.uniform(0.008, 0.015))
    sorted_candidates = sorted(MOCK_DB, key=lambda x: x["vec_32_score_mock"], reverse=True)
    return [(c["candidate_id"], c["vec_32_score_mock"]) for c in sorted_candidates[:limit]]

async def l2_dense_recall(candidate_ids: List[str], limit: int) -> List[Tuple[str, float]]:
    """
    L2 中排 (异步模拟): 对 L1 的子集执行更精确的 128 维稠密向量计算。
    """
    # 模拟 128维 向量索引计算及查询 I/O 延迟 (20ms - 40ms)
    await asyncio.sleep(random.uniform(0.020, 0.040))
    subset = [c for c in MOCK_DB if c["candidate_id"] in candidate_ids]
    sorted_subset = sorted(subset, key=lambda x: x["vec_128_score_mock"], reverse=True)
    return [(c["candidate_id"], c["vec_128_score_mock"]) for c in sorted_subset[:limit]]

async def l3_sparse_recall(candidate_ids: List[str]) -> List[Tuple[str, float]]:
    """
    L3 精排 (异步模拟): 基于 1024 维稀疏能力特征检索 (对应 pgvector sparsevec)。
    """
    # 模拟稀疏向量精准命中的计算开销 (15ms - 35ms)
    await asyncio.sleep(random.uniform(0.015, 0.035))
    subset = [c for c in MOCK_DB if c["candidate_id"] in candidate_ids]
    hit_subset = [c for c in subset if c["vec_1024_sparse_score_mock"] > 0]
    sorted_subset = sorted(hit_subset, key=lambda x: x["vec_1024_sparse_score_mock"], reverse=True)
    return [(c["candidate_id"], c["vec_1024_sparse_score_mock"]) for c in sorted_subset]

async def text_gin_recall(candidate_ids: List[str], required_skills: List[str]) -> List[Tuple[str, float]]:
    """
    Text 召回 (异步模拟): 基于 JSONB 倒排 GIN 索引匹配硬技能标签。
    """
    # 模拟 GIN 文本全文倒排匹配延迟 (10ms - 25ms)
    await asyncio.sleep(random.uniform(0.010, 0.025))
    results = []
    subset = [c for c in MOCK_DB if c["candidate_id"] in candidate_ids]
    for c in subset:
        skills = c["profile_data"]["verified_skills"]
        if not required_skills:
            results.append((c["candidate_id"], c["text_score_mock"]))
            continue
        
        match_count = len(set(required_skills) & set(skills))
        if match_count > 0:
            score = c["text_score_mock"] * (match_count / len(required_skills))
            results.append((c["candidate_id"], score))
            
    return sorted(results, key=lambda x: x[1], reverse=True)

# ------------------------------------------------------------------------
# 4. Core Algorithm: RRF (Reciprocal Rank Fusion)
# ------------------------------------------------------------------------

def compute_rrf(*ranked_lists: List[Tuple[str, float]], k_constant: int = 60) -> Dict[str, float]:
    """
    倒数秩融合 (RRF) 权重合并算法。
    放弃绝对分值分布，基于多路名次的平滑倒数累加计算出最稳健的排序分。
    """
    rrf_scores = {}
    
    for channel_ranks in ranked_lists:
        for rank, (candidate_id, _) in enumerate(channel_ranks, start=1):
            if candidate_id not in rrf_scores:
                rrf_scores[candidate_id] = 0.0
            
            # RRF 核心名次倒数计算
            rrf_scores[candidate_id] += 1.0 / (k_constant + rank)
            
    return rrf_scores

# ------------------------------------------------------------------------
# 5. Full Search Pipeline Orchestration (异步并发漏斗编排)
# ------------------------------------------------------------------------

@app.post("/api/v1/search", response_model=SearchResponse)
async def hybrid_search(req: SearchRequest):
    start_time = time.time()
    
    # 【1】 L1 召回 (32维 HNSW): 瞬间圈定大方向最匹配的高优候选人集
    l1_results = await l1_dense_recall(req.query, limit=req.l1_limit)
    l1_candidates = [cid for cid, _ in l1_results]
    
    if not l1_candidates:
        return SearchResponse(latency_ms=0.0, total_candidates_evaluated=len(MOCK_DB), results=[])
    
    # 【2】 漏斗并行加速：启动 L2、L3 与 Text 三路独立的异步召回任务
    # 利用 asyncio.gather 并行执行，系统瓶颈仅取决于三个任务中最慢的一个 (Max 延迟机制)
    l2_task = l2_dense_recall(l1_candidates, limit=req.l2_limit)
    l3_task = l3_sparse_recall(l1_candidates)
    text_task = text_gin_recall(l1_candidates, req.required_skills)
    
    # 并发等待多路召回返回
    l2_results, l3_results, text_results = await asyncio.gather(
        l2_task, l3_task, text_task
    )
    
    # 【3】 RRF 算法合并：合并多路召回的各阶名次
    rrf_fused = compute_rrf(l1_results, l2_results, l3_results, text_results)
    
    # 【4】 融合时间衰减重排：结合 Task 3 中的能力时衰因子微调最终分值
    final_scoring = []
    candidate_dict = {c["candidate_id"]: c for c in MOCK_DB}
    
    for cid, rrf_score in rrf_fused.items():
        decayed_weight = candidate_dict[cid]["profile_data"]["base_decayed_weight"]
        final_score = rrf_score * decayed_weight
        final_scoring.append((cid, final_score))
        
    final_scoring = sorted(final_scoring, key=lambda x: x[1], reverse=True)[:req.top_k]
    
    # 组装溯源链路信息 (Tracing)
    response_items = []
    for cid, f_score in final_scoring:
        c_data = candidate_dict[cid]
        traces = {
            "L1_rank": next((i+1 for i, v in enumerate(l1_results) if v[0] == cid), None),
            "L2_rank": next((i+1 for i, v in enumerate(l2_results) if v[0] == cid), None),
            "L3_rank": next((i+1 for i, v in enumerate(l3_results) if v[0] == cid), None),
            "Text_rank": next((i+1 for i, v in enumerate(text_results) if v[0] == cid), None),
        }
        response_items.append(CandidateResult(
            candidate_id=cid,
            final_rrf_score=round(f_score, 4),
            recall_traces=traces,
            profile_data=c_data["profile_data"]
        ))
        
    latency = (time.time() - start_time) * 1000
    
    return SearchResponse(
        latency_ms=round(latency, 2),
        total_candidates_evaluated=len(MOCK_DB),
        results=response_items
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
