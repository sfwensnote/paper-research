#!/usr/bin/env python3
"""
AI分析API路由 - 统一框架
每个模块提供两种接口：
1. lite - 轻量流式版（SSE格式，实时输出）
2. deep - 深度轮询版（多阶段处理，轮询获取状态）
"""
import logging
import uuid
import asyncio
from typing import Dict, Any
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from models import AIAnalysisRequest, AIAnalysisResponse
from ai_modules.ai_summary import AISummaryService
from ai_modules.ai_overview import AIOverviewService
from ai_modules.ai_writing import AIWritingService

logger = logging.getLogger(__name__)

router = APIRouter()
ai_summary_service = AISummaryService()
ai_overview_service = AIOverviewService()
ai_writing_service = AIWritingService()

# 全局任务存储（生产环境建议使用 Redis）
task_store: Dict[str, Dict[str, Any]] = {}


# ==========================================
# 模块1: AI摘要 (Summary)
# ==========================================

@router.post("/summary-lite")
async def ai_summary_lite(request: AIAnalysisRequest):
    """
    AI摘要 - 轻量流式版 (SSE 格式)

    特点：
    - 单次 LLM 调用
    - SSE 流式输出
    - 快速生成

    响应格式：
    data: {"choices": [{"delta": {"content": "文本"}}]}
    data: [DONE]
    """
    try:
        if len(request.items) > 20:
            raise HTTPException(status_code=400, detail="最多只能选择20篇文献")
        if len(request.items) == 0:
            raise HTTPException(status_code=400, detail="请至少选择1篇文献")

        # 自动为没有 id 的 item 生成 id
        for i, item in enumerate(request.items):
            if not item.id:
                item.id = str(i)

        async def sse_stream_generator():
            async for sse_chunk in ai_summary_service.summarize_items_lite_stream(
                items=request.items,
                keyword=request.keyword,
                custom_requirement=request.custom_requirement
            ):
                yield sse_chunk

        return StreamingResponse(
            sse_stream_generator(),
            media_type="text/event-stream"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"轻量摘要生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/summary-deep", response_model=AIAnalysisResponse)
async def ai_summary_deep(request: AIAnalysisRequest):
    """
    AI摘要 - 深度轮询版

    特点：
    - 多阶段处理（单篇摘要 → 综合分析）
    - 轮询获取进度
    - 更高质量

    返回 task_id，前端通过 GET /summary-deep/status/{task_id} 轮询获取进度
    """
    try:
        if len(request.items) > 20:
            raise HTTPException(status_code=400, detail="最多只能选择20篇文献")
        if len(request.items) == 0:
            raise HTTPException(status_code=400, detail="请至少选择1篇文献")

        # 自动为没有 id 的 item 生成 id
        for i, item in enumerate(request.items):
            if not item.id:
                item.id = str(i)

        task_id = str(uuid.uuid4())

        task_store[task_id] = {
            "content": "",
            "consumed_length": 0,
            "final_content": None,
            "final_consumed": False,
            "is_complete": False,
            "error": None
        }

        asyncio.create_task(
            generate_summary_deep_task(
                task_id=task_id,
                items=request.items,
                keyword=request.keyword,
                custom_requirement=request.custom_requirement
            )
        )

        return AIAnalysisResponse(
            success=True,
            data={"task_id": task_id}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"深度摘要任务创建失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/summary-deep/status/{task_id}")
async def get_summary_deep_status(task_id: str):
    """
    获取深度摘要生成状态（轮询接口）

    返回格式：
    {
        "has_section": bool,       # 是否有新内容段
        "new_section": str|null,   # 未消费的内容（差量）
        "has_final": bool,         # 是否有终稿
        "final_content": str|null, # 终稿内容
        "is_complete": bool,       # 任务是否完成
        "error": str|null          # 错误信息
    }
    """
    if task_id not in task_store:
        return {
            "has_section": False,
            "new_section": None,
            "has_final": False,
            "final_content": None,
            "is_complete": True,
            "error": "任务不存在"
        }

    task = task_store[task_id]

    # 检查是否有错误
    if task["error"]:
        return {
            "has_section": False,
            "new_section": None,
            "has_final": False,
            "final_content": None,
            "is_complete": True,
            "error": task["error"]
        }

    # 获取未消费的内容（差量）
    full_content = task["content"]
    consumed = task["consumed_length"]
    new_section = full_content[consumed:]
    has_section = len(new_section) > 0

    # 更新已消费长度
    if has_section:
        task["consumed_length"] = len(full_content)

    # 检查终稿
    has_final = task["final_content"] is not None and not task["final_consumed"]
    final_content = None
    if has_final:
        final_content = task["final_content"]
        task["final_consumed"] = True

    return {
        "has_section": has_section,
        "new_section": new_section if has_section else None,
        "has_final": has_final,
        "final_content": final_content,
        "is_complete": task["is_complete"],
        "error": None
    }


# ==========================================
# 模块2: AI综述 (Overview)
# ==========================================

@router.post("/overview-lite")
async def ai_overview_lite(request: AIAnalysisRequest):
    """
    AI综述 - 轻量流式版 (SSE 格式)

    特点：
    - 每篇文献截断前 5000 字
    - 单次 LLM 调用
    - SSE 流式输出
    - max_tokens=2000

    响应格式：
    data: {"choices": [{"delta": {"content": "文本"}}]}
    data: [DONE]
    """
    try:
        if len(request.items) > 20:
            raise HTTPException(status_code=400, detail="最多只能选择20篇文献")
        if len(request.items) == 0:
            raise HTTPException(status_code=400, detail="请至少选择1篇文献")

        # 自动为没有 id 的 item 生成 id
        for i, item in enumerate(request.items):
            if not item.id:
                item.id = str(i)

        async def sse_stream_generator():
            async for sse_chunk in ai_overview_service.generate_overview_lite_stream(
                items=request.items,
                keyword=request.keyword,
                custom_requirement=request.custom_requirement
            ):
                yield sse_chunk

        return StreamingResponse(
            sse_stream_generator(),
            media_type="text/event-stream"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"轻量综述生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/overview-deep", response_model=AIAnalysisResponse)
async def ai_overview_deep(request: AIAnalysisRequest):
    """
    AI综述 - 深度轮询版

    特点：
    - 4阶段工作流（Summary → Outline → Writing → Critic）
    - 逐章节生成
    - 轮询获取进度
    - 最高质量

    返回 task_id，前端通过 GET /overview-deep/status/{task_id} 轮询获取进度
    """
    try:
        if len(request.items) > 20:
            raise HTTPException(status_code=400, detail="最多只能选择20篇文献")
        if len(request.items) == 0:
            raise HTTPException(status_code=400, detail="请至少选择1篇文献")

        # 自动为没有 id 的 item 生成 id
        for i, item in enumerate(request.items):
            if not item.id:
                item.id = str(i)

        task_id = str(uuid.uuid4())

        task_store[task_id] = {
            "content": "",
            "consumed_length": 0,
            "final_content": None,
            "final_consumed": False,
            "is_complete": False,
            "error": None
        }

        asyncio.create_task(
            generate_overview_deep_task(
                task_id=task_id,
                items=request.items,
                keyword=request.keyword,
                custom_requirement=request.custom_requirement
            )
        )

        return AIAnalysisResponse(
            success=True,
            data={"task_id": task_id}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"深度综述任务创建失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/overview-deep/status/{task_id}")
async def get_overview_deep_status(task_id: str):
    """
    获取深度综述生成状态（轮询接口）

    返回格式：
    {
        "has_section": bool,       # 是否有新内容段（增量更新）
        "new_section": str|null,   # 未消费的内容（差量）
        "has_final": bool,         # 是否有终稿
        "final_content": str|null, # 终稿内容
        "is_complete": bool,       # 任务是否完成
        "error": str|null          # 错误信息
    }
    """
    if task_id not in task_store:
        return {
            "has_section": False,
            "new_section": None,
            "has_final": False,
            "final_content": None,
            "is_complete": True,
            "error": "任务不存在"
        }

    task = task_store[task_id]

    # 检查是否有错误
    if task["error"]:
        return {
            "has_section": False,
            "new_section": None,
            "has_final": False,
            "final_content": None,
            "is_complete": True,
            "error": task["error"]
        }

    # 获取未消费的内容（差量）
    full_content = task["content"]
    consumed = task["consumed_length"]
    new_section = full_content[consumed:]
    has_section = len(new_section) > 0

    # 更新已消费长度
    if has_section:
        task["consumed_length"] = len(full_content)

    # 检查终稿
    has_final = task["final_content"] is not None and not task["final_consumed"]
    final_content = None
    if has_final:
        final_content = task["final_content"]
        task["final_consumed"] = True

    return {
        "has_section": has_section,
        "new_section": new_section if has_section else None,
        "has_final": has_final,
        "final_content": final_content,
        "is_complete": task["is_complete"],
        "error": None
    }


# ==========================================
# 模块3: AI写作 (Writing)
# ==========================================

@router.post("/writing-lite")
async def ai_writing_lite(request: AIAnalysisRequest):
    """
    AI写作 - 轻量流式版 (SSE 格式)

    特点：
    - 单次 LLM 调用
    - SSE 流式输出
    - 快速生成三段式写作素材

    响应格式：
    data: {"choices": [{"delta": {"content": "文本"}}]}
    data: [DONE]
    """
    try:
        if len(request.items) > 20:
            raise HTTPException(status_code=400, detail="最多只能选择20篇文献")
        if len(request.items) == 0:
            raise HTTPException(status_code=400, detail="请至少选择1篇文献")

        # 自动为没有 id 的 item 生成 id
        for i, item in enumerate(request.items):
            if not item.id:
                item.id = str(i)

        async def sse_stream_generator():
            async for sse_chunk in ai_writing_service.generate_writing_lite_stream(
                items=request.items,
                keyword=request.keyword,
                custom_requirement=request.custom_requirement
            ):
                yield sse_chunk

        return StreamingResponse(
            sse_stream_generator(),
            media_type="text/event-stream"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"轻量写作生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/writing-deep", response_model=AIAnalysisResponse)
async def ai_writing_deep(request: AIAnalysisRequest):
    """
    AI写作 - 深度轮询版

    特点：
    - 分段生成（引言 → 文献综述 → 研究启示）
    - 轮询获取进度
    - 更高质量

    返回 task_id，前端通过 GET /writing-deep/status/{task_id} 轮询获取进度
    """
    try:
        if len(request.items) > 20:
            raise HTTPException(status_code=400, detail="最多只能选择20篇文献")
        if len(request.items) == 0:
            raise HTTPException(status_code=400, detail="请至少选择1篇文献")

        # 自动为没有 id 的 item 生成 id
        for i, item in enumerate(request.items):
            if not item.id:
                item.id = str(i)

        task_id = str(uuid.uuid4())

        task_store[task_id] = {
            "content": "",
            "consumed_length": 0,
            "final_content": None,
            "final_consumed": False,
            "is_complete": False,
            "error": None
        }

        asyncio.create_task(
            generate_writing_deep_task(
                task_id=task_id,
                items=request.items,
                keyword=request.keyword,
                custom_requirement=request.custom_requirement
            )
        )

        return AIAnalysisResponse(
            success=True,
            data={"task_id": task_id}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"深度写作任务创建失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/writing-deep/status/{task_id}")
async def get_writing_deep_status(task_id: str):
    """
    获取深度写作生成状态（轮询接口）

    返回格式：
    {
        "has_section": bool,       # 是否有新内容段
        "new_section": str|null,   # 未消费的内容（差量）
        "has_final": bool,         # 是否有终稿
        "final_content": str|null, # 终稿内容
        "is_complete": bool,       # 任务是否完成
        "error": str|null          # 错误信息
    }
    """
    if task_id not in task_store:
        return {
            "has_section": False,
            "new_section": None,
            "has_final": False,
            "final_content": None,
            "is_complete": True,
            "error": "任务不存在"
        }

    task = task_store[task_id]

    # 检查是否有错误
    if task["error"]:
        return {
            "has_section": False,
            "new_section": None,
            "has_final": False,
            "final_content": None,
            "is_complete": True,
            "error": task["error"]
        }

    # 获取未消费的内容（差量）
    full_content = task["content"]
    consumed = task["consumed_length"]
    new_section = full_content[consumed:]
    has_section = len(new_section) > 0

    # 更新已消费长度
    if has_section:
        task["consumed_length"] = len(full_content)

    # 检查终稿
    has_final = task["final_content"] is not None and not task["final_consumed"]
    final_content = None
    if has_final:
        final_content = task["final_content"]
        task["final_consumed"] = True

    return {
        "has_section": has_section,
        "new_section": new_section if has_section else None,
        "has_final": has_final,
        "final_content": final_content,
        "is_complete": task["is_complete"],
        "error": None
    }


# ==========================================
# 后台任务函数
# ==========================================

async def generate_summary_deep_task(
    task_id: str,
    items: list,
    keyword: str,
    custom_requirement: str = None
):
    """AI摘要深度版后台任务"""
    try:
        content = await ai_summary_service.summarize_items_with_polling(
            items=items,
            keyword=keyword,
            custom_requirement=custom_requirement,
            task_id=task_id,
            task_store=task_store
        )
        task_store[task_id]["final_content"] = content
        task_store[task_id]["is_complete"] = True
    except Exception as e:
        logger.error(f"深度摘要生成失败: {e}")
        task_store[task_id]["error"] = str(e)
        task_store[task_id]["is_complete"] = True


async def generate_overview_deep_task(
    task_id: str,
    items: list,
    keyword: str,
    custom_requirement: str = None
):
    """AI综述深度版后台任务"""
    try:
        content = await ai_overview_service.generate_overview_with_polling(
            items=items,
            keyword=keyword,
            custom_requirement=custom_requirement,
            task_id=task_id,
            task_store=task_store
        )
        task_store[task_id]["final_content"] = content
        task_store[task_id]["is_complete"] = True
    except Exception as e:
        logger.error(f"深度综述生成失败: {e}")
        task_store[task_id]["error"] = str(e)
        task_store[task_id]["is_complete"] = True


async def generate_writing_deep_task(
    task_id: str,
    items: list,
    keyword: str,
    custom_requirement: str = None
):
    """AI写作深度版后台任务"""
    try:
        # 使用新的 V2 方法（两阶段并行架构）
        content = await ai_writing_service.generate_writing_deep_v2(
            items=items,
            keyword=keyword,
            custom_requirement=custom_requirement,
            task_id=task_id,
            task_store=task_store
        )
        # V2 方法已经在内部设置了 final_content 和 is_complete
        # 这里不需要额外设置
    except Exception as e:
        logger.error(f"深度写作生成失败: {e}")
        task_store[task_id]["error"] = str(e)
        task_store[task_id]["is_complete"] = True
