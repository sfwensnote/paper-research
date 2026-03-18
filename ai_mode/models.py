#!/usr/bin/env python3
"""
Pydantic模型定义
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


# ==================== AI分析相关模型 ====================

class AIAnalysisItem(BaseModel):
    """AI分析项目模型"""
    title: str = Field(..., description="标题")
    content: str = Field(..., description="文献内容(摘要或全文)")
    author: Optional[str] = Field(default=None, description="作者")
    year: Optional[str] = Field(default=None, description="年份")
    id: Optional[str] = Field(default=None, description="文献ID（可选，后端自动生成）")


class AIAnalysisRequest(BaseModel):
    """AI分析请求模型"""
    items: List[AIAnalysisItem] = Field(..., max_length=20, description="文献列表(最多20个,包含完整内容)")
    keyword: str = Field(..., description="检索关键词或主题")
    custom_requirement: Optional[str] = Field(default=None, description="自定义需求")


class AIAnalysisResponse(BaseModel):
    """AI分析响应模型"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    message: Optional[str] = None
