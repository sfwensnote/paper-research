from typing import List, Optional
from pydantic import BaseModel, Field

class PaperSummary(BaseModel):
    """
    单篇文献的结构化摘要
    """
    paper_id: Optional[str] = Field(None, description="原始文献ID")
    title: str = Field(..., description="文献标题")
    research_problem: str = Field(..., description="这篇文献主要解决什么研究问题？")
    methodology: str = Field(..., description="研究采用了什么核心方法？")
    key_findings: str = Field(..., description="研究的主要发现或结论是什么？")
    innovations: str = Field(..., description="研究的主要创新点在哪里？")
    limitations: str = Field(..., description="研究有什么局限性？")
    relevance: Optional[str] = Field(None, description="这篇文献与其他研究有什么潜在关联？")

class ReviewSection(BaseModel):
    """
    综述章节规划
    """
    section_id: int = Field(..., description="章节序号")
    title: str = Field(..., description="章节标题")
    key_points: List[str] = Field(..., description="本章节核心写作要点")
    paper_ids: List[str] = Field(..., description="本章节必须引用的文献ID列表")
    writing_guide: str = Field(..., description="给写作模型的具体指导建议，例如：'对比分析A和B方法的优劣'")

class ReviewOutline(BaseModel):
    """
    综述大纲
    """
    title: str = Field(..., description="综述文章的总标题")
    sections: List[ReviewSection] = Field(..., description="章节列表")

class WorkflowState(BaseModel):
    """
    工作流状态
    """
    current_stage: str = "summary"
    summaries: List[PaperSummary] = []
    outline: Optional[ReviewOutline] = None
    completed_sections: List[str] = [] # 存储每章生成的文本
    total_tokens: int = 0
