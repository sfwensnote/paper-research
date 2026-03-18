#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置文件监控模块
监控config.yaml的变化，自动重新加载API配置
"""

import os
import time
import yaml
import logging
import threading
from typing import Callable, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class ConfigWatcher:
    """配置文件监控器"""

    def __init__(self, config_path: str, callback: Callable, check_interval: int = 5):
        """
        初始化配置监控器

        Args:
            config_path: 配置文件路径
            callback: 配置变化时的回调函数
            check_interval: 检查间隔（秒）
        """
        self.config_path = Path(config_path)
        self.callback = callback
        self.check_interval = check_interval
        self.last_mtime: Optional[float] = None
        self.last_config: Optional[dict] = None
        self.running = False
        self.thread: Optional[threading.Thread] = None

        # 初始化时读取配置
        self._load_config()

    def _load_config(self) -> dict:
        """加载配置文件"""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
                self.last_config = config
                return config
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            return {}

    def _get_file_mtime(self) -> Optional[float]:
        """获取文件修改时间"""
        try:
            return self.config_path.stat().st_mtime
        except Exception as e:
            logger.error(f"Failed to get file mtime: {e}")
            return None

    def _check_config_change(self):
        """检查配置是否变化"""
        current_mtime = self._get_file_mtime()
        if current_mtime is None:
            return

        # 首次运行，记录修改时间
        if self.last_mtime is None:
            self.last_mtime = current_mtime
            return

        # 检查文件是否被修改
        if current_mtime > self.last_mtime:
            logger.info(f"Config file changed, reloading...")
            self.last_mtime = current_mtime

            # 重新加载配置
            new_config = self._load_config()

            # 检查API配置是否变化
            if self._is_api_config_changed(new_config):
                logger.info("API configuration changed, triggering callback...")
                try:
                    self.callback(new_config)
                except Exception as e:
                    logger.error(f"Callback execution failed: {e}", exc_info=True)

    def _is_api_config_changed(self, new_config: dict) -> bool:
        """检查API配置是否变化"""
        if self.last_config is None:
            return True

        # API端点配置在 research.api_endpoints 下
        old_api_endpoints = self.last_config.get("research", {}).get("api_endpoints", [])
        new_api_endpoints = new_config.get("research", {}).get("api_endpoints", [])

        # 比较API端点配置
        return old_api_endpoints != new_api_endpoints

    def _watch_loop(self):
        """监控循环"""
        logger.info(f"Config watcher started, checking every {self.check_interval}s")
        while self.running:
            try:
                self._check_config_change()
            except Exception as e:
                logger.error(f"Error in watch loop: {e}", exc_info=True)

            time.sleep(self.check_interval)

        logger.info("Config watcher stopped")

    def start(self):
        """启动监控"""
        if self.running:
            logger.warning("Config watcher is already running")
            return

        self.running = True
        self.thread = threading.Thread(target=self._watch_loop, daemon=True)
        self.thread.start()
        logger.info("Config watcher thread started")

    def stop(self):
        """停止监控"""
        if not self.running:
            return

        self.running = False
        if self.thread:
            self.thread.join(timeout=self.check_interval + 1)
        logger.info("Config watcher stopped")


# 全局配置监控器实例
_config_watcher: Optional[ConfigWatcher] = None


def start_config_watcher(config_path: str, callback: Callable, check_interval: int = 5):
    """启动配置监控器"""
    global _config_watcher

    if _config_watcher is not None:
        logger.warning("Config watcher already exists, stopping old one...")
        _config_watcher.stop()

    _config_watcher = ConfigWatcher(config_path, callback, check_interval)
    _config_watcher.start()
    return _config_watcher


def stop_config_watcher():
    """停止配置监控器"""
    global _config_watcher

    if _config_watcher is not None:
        _config_watcher.stop()
        _config_watcher = None
