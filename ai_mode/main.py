#!/usr/bin/env python3
"""
FastAPI主应用入口
"""
import os
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 创建FastAPI应用
app = FastAPI(
    title="AI学术辅助平台",
    description="提供AI摘要、AI综述、AI写作三大核心功能",
    version="1.0.0"
)

# 配置CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 开发环境允许所有源
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
import router
app.include_router(router.router, prefix="/api/ai", tags=["AI分析"])


@app.on_event("startup")
async def startup():
    """应用启动事件"""
    logger.info("应用启动成功")


@app.on_event("shutdown")
async def shutdown():
    """应用关闭事件"""
    logger.info("应用关闭")


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "AI学术辅助平台 API",
        "version": "1.0.0",
        "endpoints": {
            "docs": "/docs",
            "ai": "/api/ai"
        }
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    # 从环境变量读取端口,默认28765(稳定版)
    port = int(os.getenv("PORT", "28765"))
    uvicorn.run(app, host="0.0.0.0", port=port, reload=False)
