"""
Guixin L9 Dynamic Sandbox - Core Agents Implementation
符合极简业务编码范式，引入 Instructor 库实现基于 Pydantic 的强制 Function Calling。
"""
import os
import instructor
from openai import AsyncOpenAI
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

# 初始化带有 Instructor 包装的 AsyncOpenAI 客户端
# 能够将所有 LLM 返回强制转化为结构化的 Pydantic Model，切断 JSON 格式波动的风险
client = instructor.patch(AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", "mock_key")))

# ============================================================================
# 1. Ingestion Agent (数据解析 - 简历降维)
# ============================================================================
class ExtractedAtom(BaseModel):
    atom_id: int = Field(..., description="必须严格从提供的 role_schemas ID 列表中提取的原子能力 ID")
    skill_name: str = Field(..., description="对应能力的规范名称")
    confidence: float = Field(..., description="0.0 到 1.0 的提取置信度")
    evidence: str = Field(..., description="提取该能力的原文依据证据，限制在50词内，绝不捏造")

class IngestionOutput(BaseModel):
    dna_snapshot: List[ExtractedAtom]
    dominant_language: str = Field(..., description="推断出的主力开发语言")

class IngestionAgent:
    SYSTEM_PROMPT = """
# Role: Guixin L9 Ingestion Core
# Directive: 将非结构化简历与方向映射为【1024原子能力库】ID集合。
# Rules: 禁止创造能力节点。抛弃软技能。严格按 JSON 输出。
"""
    @classmethod
    async def extract_dna(cls, resume_text: str, allowed_ids: List[int]) -> IngestionOutput:
        # 【落地逻辑 1：Instructor 强制结构化】
        # 传递 response_model 参数，底层会将 Schema 转为 OpenAI Function Calling 规范
        return await client.chat.completions.create(
            model="gpt-4-turbo",
            response_model=IngestionOutput,
            temperature=0.0, # 必须为 0，拒绝任何发散
            messages=[
                {"role": "system", "content": cls.SYSTEM_PROMPT},
                {"role": "user", "content": f"Allowed IDs: {allowed_ids}\nResume:\n{resume_text}"}
            ]
        )

# ============================================================================
# 2. Battlefield Agent (场景生成 - 反背题沙盒构建)
# ============================================================================
class TargetAtom(BaseModel):
    atom_id: int
    weight: float = Field(..., description="考核权重比例 (0.0 - 1.0)")

class BattlefieldOutput(BaseModel):
    framework_name: str
    vulnerability_type: str
    markdown_context: str
    code_snippet: Optional[str]
    target_atoms: List[TargetAtom]

class BattlefieldAgent:
    SYSTEM_PROMPT = """
# Role: Guixin L9 Battlefield Architect
# Directive: 凭空捏造极其逼真的残缺私有框架或含严重漏洞的业务代码。
# Rules: 绝对反背题。注入死锁等缺陷。明确包含原子能力权重。
"""
    @classmethod
    async def generate_sandbox(cls, dna_snapshot: str, role_blueprint: str) -> BattlefieldOutput:
        return await client.chat.completions.create(
            model="gpt-4-turbo",
            response_model=BattlefieldOutput,
            temperature=0.7, # 创造性捏造场景，需要一定温度
            messages=[
                {"role": "system", "content": cls.SYSTEM_PROMPT},
                {"role": "user", "content": f"Blueprint: {role_blueprint}\nDNA: {dna_snapshot}"}
            ]
        )

# ============================================================================
# 3. X-RAG Agent (动态高压对抗仪)
# ============================================================================
class XRAGAction(BaseModel):
    inject_exception: bool
    dialogue_prompt: str
    severity_level: str

class XRAGAgent:
    SYSTEM_PROMPT = """
# Role: Guixin L9 Adversarial Interviewer (X-RAG)
# Persona: 极度严苛的 T11 架构评审。只看漏洞，不听套话。话术极简压迫。
"""
    @classmethod
    async def decide_action(cls, code_diff: str, current_context: str) -> XRAGAction:
        return await client.chat.completions.create(
            model="gpt-4-turbo",
            response_model=XRAGAction,
            temperature=0.2,
            messages=[
                {"role": "system", "content": cls.SYSTEM_PROMPT},
                {"role": "user", "content": f"Context: {current_context}\nDiff: {code_diff}"}
            ]
        )

# ============================================================================
# 4. Middleware: Local Summary Agent (防法官腐败/中间遗忘症)
# ============================================================================
class LocalSummaryOutput(BaseModel):
    time_window: str = Field(..., description="例如: 0-5分钟")
    key_actions: List[str] = Field(..., description="候选人在该时间窗口内的核心技术动作")
    unresolved_issues: List[str] = Field(..., description="尚未解决或暴露的漏洞")

class LocalSummaryAgent:
    """
    【落地逻辑 2：Local Summary 中间件】
    由于 Oracle Judge 需要基于数十分钟的极长上下文打分，直接喂入极易导致 "Lost in the Middle"。
    该 Agent 负责每 5 分钟对沙盒日志进行一次极限压缩。
    """
    @classmethod
    async def compress_logs(cls, raw_logs: List[str], time_window: str) -> LocalSummaryOutput:
        log_text = "\n".join(raw_logs)
        return await client.chat.completions.create(
            model="gpt-3.5-turbo", # 摘要任务用廉价快速模型即可
            response_model=LocalSummaryOutput,
            temperature=0.1,
            messages=[
                {"role": "system", "content": "你负责对 L9 对抗日志进行 5 分钟周期的无损极简压缩。"},
                {"role": "user", "content": f"Window: {time_window}\nLogs:\n{log_text}"}
            ]
        )

# ============================================================================
# 5. Oracle Judge Agent (确权决策 - 向量降维)
# ============================================================================
class VectorUpdate(BaseModel):
    atom_id: int
    score: float
    rationale: str

class OracleJudgeOutput(BaseModel):
    vector_updates: List[VectorUpdate]
    verified_skills: List[str]
    reranker_payload: str = Field(..., description="150词以内压缩的核心战役摘要")

class OracleJudgeAgent:
    SYSTEM_PROMPT = """
# Role: Guixin L9 Oracle Judge
# Directive: 根据 Local Summaries 将战役收敛为 1024 维特征向量和 JSONB 弹药。
# Rules: 严禁主观幻觉，必须依靠传入的权重参数计算最终综合打分。
"""
    @classmethod
    async def evaluate(cls, local_summaries: List[LocalSummaryOutput], target_atoms: List[TargetAtom]) -> OracleJudgeOutput:
        # 【落地逻辑联动】：法官不再阅读万字原片，而是阅读经过中间件压缩后的剧本大纲
        summary_text = "\n".join([f"[{s.time_window}] Actions: {s.key_actions}, Unresolved: {s.unresolved_issues}" for s in local_summaries])
        weights_info = "\n".join([f"Atom {a.atom_id}: Weight {a.weight}" for a in target_atoms])
        
        return await client.chat.completions.create(
            model="gpt-4-turbo",
            response_model=OracleJudgeOutput,
            temperature=0.0,
            messages=[
                {"role": "system", "content": cls.SYSTEM_PROMPT},
                {"role": "user", "content": f"Weights:\n{weights_info}\n\nSummaries:\n{summary_text}"}
            ]
        )
