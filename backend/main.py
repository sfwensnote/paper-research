#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FastAPI主应用
提供教育概念研究的API接口
"""

import os
import sys
import logging
import json
import uuid
import asyncio
from typing import Optional
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import fastapi_cdn_host
from pydantic import BaseModel, Field
import yaml

# 将当前目录添加到sys.path，以便导入本地模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import Database
from research_education import EducationResearcher
from api_manager import APIManager
from config_watcher import start_config_watcher, stop_config_watcher
from utils.es_tools import get_es_client, ES_INDEX_PAPERS, ES_INDEX_POLICIES

# ==================== Logging 配置 ====================
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ==================== 全局变量 ====================
db: Optional[Database] = None
config: dict = {}
research_semaphore: Optional[asyncio.Semaphore] = None  # 限制并发研究任务数量
api_manager: Optional[APIManager] = None  # API管理器


# ==================== 生命周期管理 ====================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global db, config, research_semaphore, api_manager

    # 启动时：加载配置和初始化数据库
    logger.info("Starting application...")

    # 加载配置文件
    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # 初始化数据库
    db = Database(config_path)
    logger.info("Database initialized")

    # 初始化API管理器
    api_manager = APIManager(config.get("research", {}))
    logger.info("API Manager initialized")

    # 设置全局API管理器到research_education模块
    import research_education as research_module
    research_module.API_MANAGER = api_manager
    research_module.API_TIMEOUT = config["research"]["api_timeout"]
    research_module.TOOL_TIMEOUT = config["research"]["tool_timeout"]
    research_module.RESEARCH_VERSION = config["research"]["research_version"]

    # 初始化研究任务信号量（限制并发数）
    max_concurrent_research = config.get("research", {}).get("max_concurrent", 18)
    research_semaphore = asyncio.Semaphore(max_concurrent_research)
    logger.info(f"Research semaphore initialized with max_concurrent={max_concurrent_research}")

    # 定义配置变化回调函数
    def on_config_change(new_config: dict):
        """配置文件变化时的回调"""
        global config, api_manager
        logger.info("Configuration changed, checking if safe to reload...")

        # 检查是否有正在进行的研究任务
        # 通过信号量判断：如果信号量已满，说明没有任务在运行
        if research_semaphore._value < max_concurrent_research:
            logger.warning(f"Research tasks are running ({max_concurrent_research - research_semaphore._value} active), skipping config reload")
            logger.info("Config will be reloaded when all tasks complete")
            return

        logger.info("No active research tasks, safe to reload API endpoints...")

        # 更新全局配置
        config = new_config

        # 重新加载API端点
        if api_manager:
            api_manager.reload_endpoints(new_config.get("research", {}))
            logger.info("API endpoints reloaded successfully")

    # 启动配置监控器（每5秒检查一次）
    start_config_watcher(config_path, on_config_change, check_interval=5)
    logger.info("Config watcher started")

    yield

    # 关闭时：清理资源
    logger.info("Shutting down application...")
    stop_config_watcher()
    logger.info("Config watcher stopped")


# ==================== FastAPI 应用 ====================
app = FastAPI(
    title="Education Research API",
    description="教育概念研究API服务",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,  # 禁用默认文档
    redoc_url=None,  # 禁用redoc
)

# ==================== 挂载静态文件 ====================
# 挂载静态文件目录
static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# ==================== 自定义 Swagger UI ====================
from fastapi.responses import HTMLResponse

@app.get("/docs", include_in_schema=False, response_class=HTMLResponse)
async def custom_swagger_ui_html():
    """自定义Swagger UI页面,使用本地资源"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
    <link type="text/css" rel="stylesheet" href="./static/swagger-ui.css">
    <link rel="shortcut icon" href="https://fastapi.tiangolo.com/img/favicon.png">
    <title>Education Research API - Swagger UI</title>
    </head>
    <body>
    <div id="swagger-ui">
    </div>
    <script src="./static/swagger-ui-bundle.js"></script>
    <script>
    const ui = SwaggerUIBundle({
        url: './openapi.json',
        dom_id: '#swagger-ui',
        presets: [
            SwaggerUIBundle.presets.apis,
            SwaggerUIBundle.SwaggerUIStandalonePreset
        ],
        layout: "BaseLayout",
        deepLinking: true,
        showExtensions: true,
        showCommonExtensions: true
    })
    </script>
    </body>
    </html>
    """

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== Pydantic Models ====================
class ResearchRequest(BaseModel):
    """研究请求模型"""

    concept: str = Field(..., description="要研究的概念", min_length=1, max_length=255)
    user_id: str = Field(..., description="用户ID", min_length=1, max_length=191)


class ResearchResponse(BaseModel):
    """研究响应模型"""

    session_id: str = Field(..., description="会话ID")
    concept: str = Field(..., description="概念")
    message: str = Field(..., description="提示信息")


class StatusResponse(BaseModel):
    """状态响应模型"""

    session_id: str = Field(..., description="会话ID")
    concept: str = Field(..., description="概念")
    context: str = Field(..., description="研究语境")
    status: str = Field(..., description="状态: pending, processing, completed, failed")
    progress: int = Field(..., description="已完成工具调用轮数")
    cache_hit: bool = Field(False, description="是否命中缓存")
    report: Optional[dict] = Field(None, description="完整报告（research_trace格式）")
    error_message: Optional[str] = Field(None, description="错误信息")
    created_at: str = Field(..., description="创建时间")
    completed_at: Optional[str] = Field(None, description="完成时间")


class FeedbackRequest(BaseModel):
    """评价请求模型"""

    session_id: str = Field(..., description="会话ID", min_length=1, max_length=64)
    user_id: str = Field(..., description="用户ID", min_length=1, max_length=191)
    feedback_content: str = Field(
        ..., description="评价内容", min_length=1, max_length=10000
    )


class FeedbackResponse(BaseModel):
    """评价响应模型"""

    success: bool = Field(..., description="是否成功")
    message: str = Field(..., description="提示信息")


class UpdateReportRequest(BaseModel):
    """更新报告请求模型"""

    final_report: str = Field(..., description="最终Markdown报告", min_length=1)


# ==================== 后台任务：执行研究 ====================
async def execute_research_task(session_id: str, concept: str, context: str, concept_id: int):
    """后台执行研究任务"""
    # 等待获取信号量（排队机制）
    async with research_semaphore:
        try:
            logger.info(f"Starting research task for session {session_id} (acquired semaphore)")

            # 更新状态为processing
            db.update_session_status(session_id, "processing")

            # 定义进度回调函数
            async def progress_callback(research_record, iteration):
                """每次工具调用后更新进度"""
                progress = len(research_record.get("tool_calls", []))
                report_json = json.dumps(research_record, ensure_ascii=False)
                db.update_session_progress(session_id, progress, report_json)
                logger.info(f"Progress update for session {session_id}: iteration {iteration}, {progress} tool calls")

            # 创建研究实例（使用config中的配置，并传入回调函数）
            researcher = EducationResearcher(
                max_iterations=config["research"]["max_iterations"],
                output_dir=config["research"]["output_dir"],
                progress_callback=progress_callback,
                max_context_tokens=config["research"].get("max_context_tokens", 250000),
            )

            # 执行研究（设置研究主题到research_education模块）
            import research_education as research_module

            research_module.RESEARCH_CONCEPT = concept
            research_module.RESEARCH_CONTEXT = context

            # 重新生成prompts
            from prompts import get_research_prompt, get_system_prompt

            research_module.RESEARCH_PROMPT = get_research_prompt(concept, context)
            research_module.SYSTEM_PROMPT = get_system_prompt()

            # 执行研究
            research_record = await researcher.conduct_research()

            # 提取最终报告
            final_report = research_record.get("final_report", "")

            # 验证报告是否有效（防止"假成功"）
            if not final_report or not final_report.strip():
                error_msg = "Research completed but final_report is empty"
                logger.error(f"{error_msg} for session {session_id}")

                # 检查是否有错误信息
                if "error" in research_record:
                    error_msg = f"{error_msg}: {research_record['error']}"

                # 标记为失败，不保存到concept_reports
                db.update_session_status(session_id, "failed", error_msg)
                raise ValueError(error_msg)

            # 提取模型信息
            model_name = research_record.get("model", None)
            api_endpoint = research_record.get("api_base", None)

            # 保存到数据库
            report_json = json.dumps(research_record, ensure_ascii=False)
            db.update_session_report(session_id, report_json, final_report, model_name, api_endpoint)

            # 保存到concept_reports表（作为标准报告）
            db.save_concept_report(concept_id, report_json, final_report, model_name, api_endpoint)

            logger.info(f"Research task completed for session {session_id} using model {model_name}")

        except Exception as e:
            logger.error(
                f"Research task failed for session {session_id}: {e}", exc_info=True
            )

            # 创建错误报告记录
            error_record = {
                "topic": concept,
                "context": context,
                "error": str(e),
                "error_type": type(e).__name__,
                "status": "failed",
                "tool_calls": [],
                "conversation": [],
            }
            error_json = json.dumps(error_record, ensure_ascii=False)

            # 更新会话状态，包含错误记录
            db.update_session_progress(session_id, 0, error_json)
            db.update_session_status(session_id, "failed", str(e))


# ==================== API Endpoints ====================


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "Education Research API",
        "version": "1.0.0",
        "endpoints": {
            "submit_research": "POST /api/research/submit",
            "get_status": "GET /api/research/status/{session_id}",
            "submit_feedback": "POST /api/research/feedback",
        },
    }


@app.get("/api/system/health")
async def system_health():
    """系统健康检查（后端与ES连通性）"""
    es_ok = False
    es_error = None
    papers_count = None
    policies_count = None

    try:
        es_client = get_es_client()
        es_ok = bool(es_client.ping())

        if es_ok:
            try:
                papers_count = es_client.count(index=ES_INDEX_PAPERS).get("count", 0)
            except Exception:
                papers_count = None

            try:
                policies_count = es_client.count(index=ES_INDEX_POLICIES).get("count", 0)
            except Exception:
                policies_count = None
    except Exception as e:
        es_error = str(e)

    return {
        "backend": "ok",
        "database_initialized": db is not None,
        "es": {
            "connected": es_ok,
            "index_papers": ES_INDEX_PAPERS,
            "index_policies": ES_INDEX_POLICIES,
            "papers_count": papers_count,
            "policies_count": policies_count,
            "error": es_error,
        },
    }


@app.post("/api/research/submit", response_model=ResearchResponse)
async def submit_research(
    request: ResearchRequest, background_tasks: BackgroundTasks
) -> ResearchResponse:
    """
    提交研究请求

    - **concept**: 要研究的概念
    - **user_id**: 用户ID

    返回session_id，用于后续查询报告
    """
    try:
        # 使用默认研究语境
        context = "中国背景下"

        # 1. 获取或创建概念
        concept_id = db.get_or_create_concept(request.concept, context)
        if not concept_id:
            raise HTTPException(status_code=500, detail="Failed to create concept")

        # 2. 检查是否有缓存的报告
        concept_report = db.get_concept_report(concept_id)

        # 3. 创建新会话
        session_id = str(uuid.uuid4())
        db.create_session(session_id, concept_id)

        # 4. 关联用户（作为创建者）
        db.link_session_user(session_id, request.user_id, is_creator=True)

        # 5. 记录用户查询
        db.record_user_query(request.user_id, concept_id, session_id)

        if concept_report and concept_report.get("final_report"):
            # 命中缓存：直接复用报告，设置 completed_at = created_at + 5秒
            try:
                # 解析原始报告
                report_json_data = json.loads(concept_report["report_json"])

                # 更新会话为已完成状态（命中缓存，completed_at 设置为 created_at + 10秒）
                new_report_json = json.dumps(report_json_data, ensure_ascii=False)
                with db.get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute(
                        """
                        UPDATE sessions
                        SET status = 'completed',
                            cache_hit = TRUE,
                            progress = %s,
                            report_json = %s,
                            final_report = %s,
                            model_name = %s,
                            api_endpoint = %s,
                            completed_at = DATE_ADD(created_at, INTERVAL 10 SECOND)
                        WHERE session_id = %s
                        """,
                        (
                            len(report_json_data.get("tool_calls", [])),
                            new_report_json,
                            concept_report["final_report"],
                            concept_report.get("model_name"),
                            concept_report.get("api_endpoint"),
                            session_id,
                        ),
                    )
                    cursor.close()

                logger.info(f"Cache hit for session {session_id}, concept '{request.concept}'")

                return ResearchResponse(
                    session_id=session_id,
                    concept=request.concept,
                    message="研究任务已创建（命中缓存，已完成）",
                )
            except Exception as e:
                logger.error(f"Failed to use cache for session {session_id}: {e}", exc_info=True)
                # 缓存失败，继续正常执行研究

        # 6. 未命中缓存：添加后台任务执行研究
        background_tasks.add_task(
            execute_research_task, session_id, request.concept, context, concept_id
        )

        logger.info(
            f"Created new session {session_id} for concept '{request.concept}'"
        )

        # 7. 返回响应
        return ResearchResponse(
            session_id=session_id,
            concept=request.concept,
            message="研究任务已创建，正在后台执行",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to submit research: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/api/research/list")
async def list_research(limit: int = 50, user_id: Optional[str] = None):
    """
    获取研究任务列表
    
    - **limit**: 返回数量限制（默认50）
    - **user_id**: 用户ID（可选）
    
    返回最近的研究任务列表
    """
    try:
        sessions = db.list_sessions(limit=limit)
        
        result = []
        for session in sessions:
            # 解析report_json获取统计信息
            total_iterations = 0
            total_tool_calls = 0
            elapsed_time = 0
            
            if session.get("report_json"):
                try:
                    report = json.loads(session["report_json"])
                    total_iterations = len(report.get("conversation", [])) // 2
                    total_tool_calls = len(report.get("tool_calls", []))
                    start_time = report.get("start_time", 0)
                    end_time = report.get("end_time", start_time)
                    elapsed_time = end_time - start_time if end_time > start_time else 0
                except:
                    pass
            
            result.append({
                "id": session["session_id"],
                "concept": session["concept"],
                "context": session["context"],
                "status": session["status"],
                "progress": session["progress"],
                "timestamp": session["created_at"].strftime("%Y%m%d_%H%M%S") if session["created_at"] else "",
                "formatted_timestamp": session["created_at"].strftime("%Y年%m月%d日 %H:%M:%S") if session["created_at"] else "",
                "total_iterations": total_iterations,
                "total_tool_calls": total_tool_calls,
                "elapsed_time": elapsed_time,
                "elapsed_time_formatted": f"{elapsed_time:.1f}秒" if elapsed_time else "0秒",
            })
        
        return result
        
    except Exception as e:
        logger.error(f"Failed to list research: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/api/research/status/{session_id}", response_model=StatusResponse)
async def get_research_status(
    session_id: str, user_id: Optional[str] = None, include_trace: bool = False
) -> StatusResponse:
    """
    查询报告生成情况

    - **session_id**: 会话ID
    - **user_id**: 用户ID（可选，用于记录浏览行为）

    返回报告状态和内容（如果已完成）

    - **include_trace**: 是否返回完整 research_trace（包含 conversation/tool_calls）
    """
    try:
        # 1. 获取会话信息
        session = db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
            logger.info(f"Set completed_at for cached session {session_id}")

        # 3. 记录用户浏览（如果提供了user_id）
        if user_id:
            db.record_user_view(user_id, session_id)

        # 4. 构建响应
        report = None

        if session["report_json"]:
            try:
                full_report = json.loads(session["report_json"])
                if include_trace:
                    report = full_report
                else:
                    # 默认返回简化版，兼容现有客户端
                    if session["status"] == "completed":
                        report = {
                            "topic": full_report.get("topic"),
                            "version": full_report.get("version"),
                            "start_time": full_report.get("start_time"),
                            "final_report": full_report.get("final_report", ""),
                        }
            except json.JSONDecodeError:
                logger.error(f"Failed to parse report JSON for session {session_id}")

        return StatusResponse(
            session_id=session_id,
            concept=session["concept"],
            context=session["context"],
            status=session["status"],
            progress=session["progress"],
            cache_hit=bool(session.get("cache_hit", False)),
            report=report,  # 过滤后的research_trace JSON
            error_message=session.get("error_message"),
            created_at=(
                session["created_at"].isoformat() if session["created_at"] else None
            ),
            completed_at=(
                session["completed_at"].isoformat()
                if session.get("completed_at")
                else None
            ),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get research status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.post("/api/research/feedback", response_model=FeedbackResponse)
async def submit_feedback(request: FeedbackRequest) -> FeedbackResponse:
    """
    提交用户评价

    - **session_id**: 会话ID
    - **user_id**: 用户ID
    - **feedback_content**: 评价内容

    保存用户对报告的评价
    """
    try:
        # 1. 验证会话是否存在
        session = db.get_session(request.session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        # 2. 保存评价
        success = db.create_feedback(
            request.user_id, request.session_id, request.feedback_content
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to save feedback")

        return FeedbackResponse(success=True, message="评价已保存")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to submit feedback: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


# ==================== 后台管理 API ====================

def verify_admin_token(token: Optional[str] = None):
    """验证管理员token"""
    admin_token = config.get("admin", {}).get("token", "admin_secret_token_2025")
    if token != admin_token:
        raise HTTPException(status_code=403, detail="Invalid admin token")
    return True


@app.get("/admin/reports")
async def get_all_reports(token: Optional[str] = None, page: int = 1, page_size: int = 20, search: Optional[str] = None):
    """获取所有概念报告列表（管理员接口，支持分页和搜索）"""
    verify_admin_token(token)
    try:
        # 验证分页参数
        if page < 1:
            page = 1
        if page_size < 1 or page_size > 100:
            page_size = 20

        result = db.get_all_concept_reports(page=page, page_size=page_size, search=search)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"Failed to get all reports: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/admin/reports/{concept_id}")
async def get_report(concept_id: int, token: Optional[str] = None):
    """获取单个概念报告（管理员接口）"""
    verify_admin_token(token)
    try:
        report = db.get_concept_report(concept_id)
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

        # 同时获取概念信息
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT concept, context FROM concepts WHERE concept_id = %s", (concept_id,))
            concept_info = cursor.fetchone()
            cursor.close()

        return {
            "success": True,
            "concept_id": concept_id,
            "concept": concept_info["concept"] if concept_info else "",
            "context": concept_info["context"] if concept_info else "",
            "final_report": report["final_report"],
            "created_at": report["created_at"].isoformat() if report.get("created_at") else None,
            "updated_at": report["updated_at"].isoformat() if report.get("updated_at") else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get report: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.put("/admin/reports/{concept_id}")
async def update_report(concept_id: int, request: UpdateReportRequest, token: Optional[str] = None):
    """更新概念报告（管理员接口）"""
    verify_admin_token(token)
    try:
        success = db.update_concept_report_content(concept_id, request.final_report)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update report")

        logger.info(f"Admin updated concept report for concept_id {concept_id}")
        return {"success": True, "message": "报告已更新"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update report: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.delete("/admin/reports/{concept_id}")
async def delete_report_cache(concept_id: int, token: Optional[str] = None):
    """删除概念缓存（管理员接口）

    删除后：
    - 之前生成的会话报告不受影响
    - 下一个提交该概念的用户会重新生成报告
    - 再下一个用户又会使用新的缓存
    """
    verify_admin_token(token)
    try:
        success = db.delete_concept_cache(concept_id)
        if not success:
            raise HTTPException(status_code=404, detail="Report cache not found or already deleted")

        logger.info(f"Admin deleted concept cache for concept_id {concept_id}")
        return {"success": True, "message": "缓存已删除"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete report cache: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/admin", response_class=HTMLResponse)
async def admin_page():
    """管理后台页面"""
    admin_html_path = os.path.join(os.path.dirname(__file__), "static", "admin.html")
    with open(admin_html_path, "r", encoding="utf-8") as f:
        return f.read()


# ==================== 主函数 ====================
if __name__ == "__main__":
    import uvicorn

    # 从配置文件读取服务器配置
    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    uvicorn.run(
        "main:app",
        host=config["api"]["host"],
        port=config["api"]["port"],
        reload=config["api"]["reload"],
    )
