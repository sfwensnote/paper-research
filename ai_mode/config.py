#!/usr/bin/env python3
"""
配置管理模块
"""
import os
from pathlib import Path

# ==================== AI配置 ====================
AI_CONFIG = {
    # 主模型配置 (优先级1)
    "primary": {
        "base_url": os.getenv("PRIMARY_BASE_URL", ""),
        "api_key": os.getenv("PRIMARY_API_KEY", "sk-"),
        "model": "gpt-4.1",
    },
    # 通用参数
    "temperature": 0.7,
    "max_tokens": 1024 * 10,

    # 重试配置
    "max_retries": 3,  # 单个端点最大重试次数
    "retry_delay": 1.0,  # 重试延迟（秒）

    # 冷却配置
    "cooldown_duration": 300,  # 主模型失败后冷却时长（秒，5分钟）
}