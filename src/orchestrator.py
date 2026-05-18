"""
Guixin L9 Dynamic Sandbox - Harness Engineering Orchestrator
负责四大 Agent 的生命周期调度、状态机流转与全局异常熔断。
极简业务范式：引入 Redis Saga Checkpoint 与 Token Bucket 限流机制。
"""
import time
import json
import asyncio
import logging
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("L9_Orchestrator")

# Mock Redis Client (代表线上 aioredis 实例)
class MockRedis:
    def __init__(self):
        self.store = {}
    async def set(self, key: str, value: str):
        self.store[key] = value
    async def get(self, key: str) -> Optional[str]:
        return self.store.get(key)

redis_client = MockRedis()

# ==========================================
# 1. 核心状态机与防御性配置
# ==========================================
class L9State(Enum):
    INIT = "INIT"
    PROVISIONING = "PROVISIONING"   # 提取DNA与生成沙盒
    COMBAT_ACTIVE = "COMBAT_ACTIVE" # WebSocket X-RAG 对抗中
    EVALUATING = "EVALUATING"       # 法官打分
    CERTIFIED = "CERTIFIED"         # 成功出证
    FAILED = "FAILED"               # 致命熔断

class L9Config:
    INGESTION_TIMEOUT = 10.0      
    BATTLEFIELD_TIMEOUT = 25.0    
    XRAG_TIMEOUT = 5.0            
    JUDGE_TIMEOUT = 30.0          
    XRAG_TOKEN_INTERVAL_SEC = 180.0  # [新增] 令牌桶产生周期：每3分钟允许1次 X-RAG 攻击

# ==========================================
# 2. 最终交付报告 Schema
# ==========================================
class RadarDimension(BaseModel):
    dimension: str = Field(..., description="宏观能力维度名称")
    score: float = Field(..., description="该维度绝对得分 0-1")
    confidence_weight: float = Field(..., description="考察置信度，考得深置信度高")

class CombatSummary(BaseModel):
    duration_minutes: float = Field(..., description="沙盒战役持续耗时")
    stress_level: str = Field(..., description="高压对抗评级")
    ai_judge_payload: str = Field(..., description="150词内核弹级战役总结摘要")

class CryptoProof(BaseModel):
    merkle_root: str = Field(..., description="链上或 DB 中的哈希证明根")
    timestamp: str = Field(..., description="不可篡改的出证时间")

class GeekCertificationReport(BaseModel):
    certification_id: str = Field(..., description="唯一出证防伪编号")
    candidate_id: str
    combat_summary: CombatSummary
    radar_data: List[RadarDimension]
    cryptographic_proof: CryptoProof

# ==========================================
# 3. 核心流转管线 (Harness Orchestration, Saga & Token Bucket)
# ==========================================
class L9CombatOrchestrator:
    """
    高度容灾的沙盒管线编排器。
    引入了 Saga 状态持久化与 Token Bucket WebSocket 限流防刷。
    """
    def __init__(self, candidate_id: str, resume_text: str = "", role_schema_ids: List[int] = None):
        self.candidate_id = candidate_id
        self.resume_text = resume_text
        self.role_schema_ids = role_schema_ids or []
        
        self.state = L9State.INIT
        self.dna = None
        self.blueprint = None
        self.combat_logs = []
        self.cert_report = None
        
        # [新增] Token Bucket 状态字段
        self.pending_diffs: List[str] = []
        self.last_xrag_attack_time: float = 0.0
        
    @classmethod
    async def resume_from_checkpoint(cls, candidate_id: str) -> Optional['L9CombatOrchestrator']:
        """Saga 断线重连"""
        data_str = await redis_client.get(f"l9_saga_state:{candidate_id}")
        if not data_str:
            return None
            
        data = json.loads(data_str)
        instance = cls(candidate_id=candidate_id)
        instance.state = L9State(data["state"])
        instance.dna = data.get("dna")
        instance.blueprint = data.get("blueprint")
        instance.combat_logs = data.get("combat_logs", [])
        
        # 恢复限流器状态
        instance.pending_diffs = data.get("pending_diffs", [])
        instance.last_xrag_attack_time = data.get("last_xrag_attack_time", 0.0)
        
        logger.info(f"[{candidate_id}] Successfully resumed from state: {instance.state.value}")
        return instance

    async def _checkpoint(self):
        """将当前状态与限流器缓存原子化推入 Redis，确保持久化"""
        state_data = {
            "state": self.state.value,
            "dna": self.dna,
            "blueprint": self.blueprint,
            "combat_logs": self.combat_logs,
            "pending_diffs": self.pending_diffs,
            "last_xrag_attack_time": self.last_xrag_attack_time
        }
        await redis_client.set(f"l9_saga_state:{self.candidate_id}", json.dumps(state_data))

    async def execute_pipeline(self) -> Optional[GeekCertificationReport]:
        """全链路调度执行的主函数"""
        try:
            if self.state == L9State.INIT:
                self.state = L9State.PROVISIONING
                await self._checkpoint()
                
            if self.state == L9State.PROVISIONING:
                try:
                    await asyncio.sleep(0.1) # Mock
                    self.dna = {"dominant_language": "Golang", "atoms": []} 
                except asyncio.TimeoutError:
                    self.dna = {"dominant_language": "Unknown", "atoms": []}

                try:
                    await asyncio.sleep(0.2) # Mock
                    self.blueprint = {"framework_name": "Dynamic-Rpc-Mock", "target_atoms": [{"atom_id": 42, "weight": 1.0}]}
                except Exception as e:
                    self.blueprint = self._get_static_fallback_blueprint()

                self.state = L9State.COMBAT_ACTIVE
                self.last_xrag_attack_time = time.time() # 初始化攻击计时器
                await self._checkpoint() 
            
            if self.state == L9State.COMBAT_ACTIVE:
                # 【模拟真实 WebSocket 交互】候选人发生了 3 次高频保存
                logger.info(f"[{self.candidate_id}] Candidate started coding...")
                await self.receive_code_diff("Mock Diff 1: import os")
                await self.receive_code_diff("Mock Diff 2: def init_redis_lock():")
                
                # 强行拨快时钟，模拟 3 分钟流逝，满足了发牌条件
                self.last_xrag_attack_time -= (L9Config.XRAG_TOKEN_INTERVAL_SEC + 10)
                
                # 第 3 次保存，由于满足了时钟条件，将合并 1,2,3 的代码一起去召唤大模型
                await self.receive_code_diff("Mock Diff 3:     pass # forgot to set TTL")
                
                self.state = L9State.EVALUATING
                await self._checkpoint() 
            
            if self.state == L9State.EVALUATING:
                try:
                    await asyncio.sleep(0.3) # Mock
                    judge_result = {"vector_updates": [], "reranker_payload": "mock summary"}
                except Exception as e:
                    self.state = L9State.FAILED
                    await self._checkpoint()
                    self._send_to_dlq(self.combat_logs)
                    return None

                self.state = L9State.CERTIFIED
                await self._checkpoint()
                self.cert_report = self._generate_report(judge_result)
                return self.cert_report

        except Exception as global_e:
            self.state = L9State.FAILED
            await self._checkpoint()
            return None

    # ==========================================
    # 4. Token Bucket 防刷核心逻辑 (由 WebSocket 接收网关触发)
    # ==========================================
    async def receive_code_diff(self, code_diff: str):
        """
        WebSocket 接收到候选人的 Ctrl+S 动作。
        必须执行：内存极速收集 -> Redis 防丢兜底 -> 定时批量送审。
        """
        # 1. 内存极速累加 (无感知耗时)
        self.pending_diffs.append(code_diff)
        
        # 2. Saga 保底 (防止 OOM 丢失这些刚写的半成品 Diff)
        await self._checkpoint()
        
        # 3. 尝试申请大模型令牌
        await self._try_trigger_xrag_attack()
        
    async def _try_trigger_xrag_attack(self):
        """判断是否满足攻击条件 (冷却时间是否结束)"""
        now = time.time()
        time_since_last_attack = now - self.last_xrag_attack_time
        
        # 冷却完毕，且有新的代码输入
        if time_since_last_attack >= L9Config.XRAG_TOKEN_INTERVAL_SEC and self.pending_diffs:
            # 聚合所有历史碎片为一个完整的逻辑块
            merged_diffs = "\n".join(self.pending_diffs)
            
            # [发起攻击]：此时这块代码大概率具备完整的业务语义，值得花费 Token 送给大模型审视
            # xrag_action = await XRAGAgent.decide_action(merged_diffs, ...)
            self.combat_logs.append(f"X-RAG trigger. Evaluated {len(self.pending_diffs)} diff pieces.")
            
            # 清空缓存池，重置冷却时钟，并落盘
            self.pending_diffs.clear()
            self.last_xrag_attack_time = now
            await self._checkpoint()
            
        else:
            # 令牌不足 (冷却中)，拦截攻击，Diff 仍在 pending_diffs 中积攒
            pass

    def _get_static_fallback_blueprint(self) -> Dict[str, Any]:
        return {"framework_name": "Static-Redis-Lock-V1", "target_atoms": [{"atom_id": 142, "weight": 1.0}]}

    def _send_to_dlq(self, logs: List[str]):
        pass
        
    def _generate_report(self, judge_result) -> GeekCertificationReport:
        return GeekCertificationReport(
            certification_id="l9-cert-8f7a-4b2c",
            candidate_id=self.candidate_id,
            combat_summary=CombatSummary(duration_minutes=45.0, stress_level="EXTREME", ai_judge_payload=""),
            radar_data=self._compute_radar_data(),
            cryptographic_proof=CryptoProof(merkle_root="0xabc123", timestamp="2026-05-18T12:00:00Z")
        )

    def _compute_radar_data(self) -> List[RadarDimension]:
        """Generate mock radar dimension data for the certification report.
        In a real system this would aggregate scores from `candidate_ability_snapshots`
        and apply decay factors. Here we return a static list of dimensions with
        random scores and confidence weights to demonstrate the feature.
        """
        import random
        dimensions = ["Backend", "Frontend", "DevOps", "Data", "AI"]
        radar_list = []
        for dim in dimensions:
            score = round(random.uniform(0.4, 1.0), 3)
            confidence = round(random.uniform(0.7, 1.0), 3)
            radar_list.append(RadarDimension(dimension=dim, score=score, confidence_weight=confidence))
        return radar_list

if __name__ == "__main__":
    print("=== Geek Certification Report JSON Schema ===")
    print(GeekCertificationReport.schema_json(indent=2))
