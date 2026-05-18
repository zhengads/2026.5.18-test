"""
Guixin L9 Dynamic Sandbox & Hybrid Search - Full Workflow Demo Runner
一键运行全链路 Mock 演示脚本：包含 Agent 状态机调度、Saga 断线恢复、令牌桶限流聚合以及 FastAPI 混合检索。
"""
import asyncio
import json
import logging
from src.orchestrator import L9CombatOrchestrator, L9State, GeekCertificationReport
from src.search_pipeline import SearchRequest, hybrid_search


# 配置精美的控制台日志输出
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("L9_Demo_Runner")

async def run_agent_workflow_demo():
    print("\n" + "="*80)
    print(" STAGE 1: 运行核心 Agent 动态沙盒工作流调度与限流演示".center(80))
    print("="*80)
    
    candidate_id = "test-candidate-99"
    resume = "Candidate: Alex. Dominant Language: Go. Heavy usage of Redis distributed locks."
    allowed_ids = [42, 142, 201]

    logger.info(f"初始化候选人 {candidate_id} 的动态沙盒管线编排器...")
    orchestrator = L9CombatOrchestrator(
        candidate_id=candidate_id,
        resume_text=resume,
        role_schema_ids=allowed_ids
    )

    logger.info("启动执行管线 (INIT -> PROVISIONING -> COMBAT_ACTIVE)...")
    report = await orchestrator.execute_pipeline()
    
    if report:
        print("\n" + "-"*80)
        print(" 交付前端的防伪极客认证报告 (GeekCertificationReport Schema)".center(80))
        print("-"*80)
        print(json.dumps(report.dict(), indent=2, ensure_ascii=False))
        print("-"*80)
    else:
        logger.error("沙盒管线执行异常，未正常出证！")

async def run_saga_resume_demo():
    print("\n" + "="*80)
    print(" STAGE 2: 模拟 Pod 被意外强杀后利用 Redis Saga 检查点无缝恢复".center(80))
    print("="*80)
    
    candidate_id = "test-candidate-99"
    logger.info(f"正在尝试从 Redis 数据库检索候选人 {candidate_id} 的 Saga Checkpoint 状态...")
    resumed_orchestrator = await L9CombatOrchestrator.resume_from_checkpoint(candidate_id)
    
    if resumed_orchestrator:
        logger.info(f"成功恢复上下文！断点状态: {resumed_orchestrator.state.value}")
        logger.info(f"已恢复 DNA 提取快照: {resumed_orchestrator.dna}")
        logger.info(f"已恢复沙盒出题残卷: {resumed_orchestrator.blueprint}")
        logger.info(f"已恢复战役对抗历史日志总数: {len(resumed_orchestrator.combat_logs)} 条")
        for log in resumed_orchestrator.combat_logs:
            print(f"  +- {log}")
    else:
        logger.error("未找到对应 Saga Checkpoint 记录！")

async def run_hybrid_search_demo():
    print("\n" + "="*80)
    print(" STAGE 3: FastAPI 异步并发检索路由管线与 RRF 算法演示".center(80))
    print("="*80)
    
    # 模拟 B 端发来的检索请求：搜索自然语言 query 并限定含有 Golang 和 Redis 硬核技能
    search_req = SearchRequest(
        query="分布式并发控制资深后端",
        required_skills=["Golang", "Redis"],
        top_k=3,
        l1_limit=100,
        l2_limit=20
    )
    
    logger.info("发起混合检索请求...")
    logger.info(f"检索关键词: '{search_req.query}' | 硬技能硬约束: {search_req.required_skills}")
    
    # 并发并发漏斗召回 (L1 -> L2/L3/Text)
    search_response = await hybrid_search(search_req)
    
    print("\n" + "-"*80)
    print(" B 端混合搜索核心响应数据 (含 RRF 最终得分与多路 Trace 溯源)".center(80))
    print("-"*80)
    print(f"检索响应总耗时: {search_response.latency_ms} 毫秒")
    print(f"参与评分候选人基底总数: {search_response.total_candidates_evaluated} 人")
    
    for idx, candidate in enumerate(search_response.results, start=1):
        print(f"\n[Top {idx}] 候选人:")
        print(f"  +- 唯一 ID: {candidate.candidate_id}")
        print(f"  +- 基础资料: {candidate.profile_data}")
        print(f"  +- RRF (融合时间半衰期) 最终综合得分: {candidate.final_rrf_score}")
        print(f"  +- 多路通道召回名次追踪 (Tracing):")
        print(f"      +- L1 32维粗排召回名次  : {candidate.recall_traces.get('L1_rank') or '未命中'}")
        print(f"      +- L2 128维中排召回名次 : {candidate.recall_traces.get('L2_rank') or '未命中'}")
        print(f"      +- L3 1024维精排召回名次: {candidate.recall_traces.get('L3_rank') or '未命中'}")
        print(f"      +- Text GIN文本召回名次 : {candidate.recall_traces.get('Text_rank') or '未命中'}")
    print("-"*80)

async def main():
    print("="*80)
    print("Guixin L9 Dynamic Sandbox & Hybrid Search - Full Demo".center(80))
    print("="*80)
    
    await run_agent_workflow_demo()
    await run_saga_resume_demo()
    await run_hybrid_search_demo()
    
    print("\n" + "="*80)
    print(" 整合演示运行完成！项目已具备顶尖 GitHub Showcase 上传标准！ ".center(80))
    print("="*80)

if __name__ == "__main__":
    asyncio.run(main())
