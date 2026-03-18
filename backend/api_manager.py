#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
API故障转移管理器
支持多个API端点，自动切换失败的端点
"""
import time
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from openai import AsyncOpenAI, APIError

logger = logging.getLogger(__name__)


class TokenLimitError(Exception):
    """Token 超限错误"""
    pass


@dataclass
class APIEndpoint:
    """API端点配置"""
    name: str
    api_key: str
    api_base: str
    model_name: str
    priority: int

    # 运行时状态
    failure_count: int = 0
    last_failure_time: float = 0
    is_available: bool = True


class APIManager:
    """API管理器，支持故障转移"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化API管理器

        Args:
            config: research配置字典
        """
        self.api_timeout = config.get("api_timeout", 300.0)

        # 故障转移配置
        failover_config = config.get("failover", {})
        self.failover_enabled = failover_config.get("enabled", True)
        self.fatal_status_codes = set(failover_config.get("fatal_status_codes", [401, 403, 429]))
        self.max_failures_before_switch = failover_config.get("max_failures_before_switch", 2)
        self.cooldown_seconds = failover_config.get("cooldown_seconds", 300)

        # 加载API端点
        self.endpoints: List[APIEndpoint] = []
        endpoints_config = config.get("api_endpoints", [])

        if not endpoints_config:
            # 兼容旧配置格式
            logger.warning("Using legacy API configuration format")
            self.endpoints.append(APIEndpoint(
                name="default",
                api_key=config.get("api_key", ""),
                api_base=config.get("api_base", ""),
                model_name=config.get("model_name", "gpt-5"),
                priority=1
            ))
        else:
            for ep_config in endpoints_config:
                self.endpoints.append(APIEndpoint(
                    name=ep_config["name"],
                    api_key=ep_config["api_key"],
                    api_base=ep_config["api_base"],
                    model_name=ep_config["model_name"],
                    priority=ep_config.get("priority", 999)
                ))

        # 按优先级排序
        self.endpoints.sort(key=lambda x: x.priority)

        # 当前使用的端点索引
        self.current_endpoint_index = 0

        # Research任务完成计数器（用于定期回退到高优先级端点）
        self.research_task_counter = 0
        self.reset_threshold = 10  # 每10个research任务后尝试回退

        # 客户端缓存
        self._clients: Dict[str, AsyncOpenAI] = {}

        logger.info(f"Initialized API Manager with {len(self.endpoints)} endpoints")
        for ep in self.endpoints:
            logger.info(f"  - {ep.name}: {ep.api_base} (priority: {ep.priority})")

    def _get_client(self, endpoint: APIEndpoint) -> AsyncOpenAI:
        """获取或创建API客户端"""
        if endpoint.name not in self._clients:
            self._clients[endpoint.name] = AsyncOpenAI(
                api_key=endpoint.api_key,
                base_url=endpoint.api_base,
                timeout=self.api_timeout,
                max_retries=3,
            )
        return self._clients[endpoint.name]

    def _check_cooldown(self, endpoint: APIEndpoint) -> bool:
        """检查端点是否在冷却期"""
        if endpoint.last_failure_time == 0:
            return True

        elapsed = time.time() - endpoint.last_failure_time
        if elapsed >= self.cooldown_seconds:
            # 冷却期结束，重置状态
            endpoint.failure_count = 0
            endpoint.is_available = True
            logger.info(f"Endpoint '{endpoint.name}' cooldown completed, marking as available")
            return True

        return False

    def _get_available_endpoint(self) -> Optional[APIEndpoint]:
        """获取可用的API端点"""
        # 首先尝试当前端点
        current_ep = self.endpoints[self.current_endpoint_index]
        if current_ep.is_available or self._check_cooldown(current_ep):
            return current_ep

        # 如果当前端点不可用，尝试其他端点
        for i, ep in enumerate(self.endpoints):
            if i == self.current_endpoint_index:
                continue

            if ep.is_available or self._check_cooldown(ep):
                logger.info(f"Switching to endpoint '{ep.name}' (index: {i})")
                self.current_endpoint_index = i
                return ep

        # 所有端点都不可用，返回优先级最高的端点（强制重试）
        logger.warning("All endpoints unavailable, forcing retry with primary endpoint")
        return self.endpoints[0]

    def _is_fatal_error(self, error: Exception) -> bool:
        """判断是否是致命错误（需要切换端点）"""
        if not isinstance(error, APIError):
            return False

        # 检查状态码
        if hasattr(error, 'status_code') and error.status_code in self.fatal_status_codes:
            return True

        # 检查错误消息中的关键词
        error_msg = str(error).lower()
        fatal_keywords = ['quota', 'insufficient', 'rate limit', 'forbidden']
        return any(keyword in error_msg for keyword in fatal_keywords)

    def _mark_failure(self, endpoint: APIEndpoint, error: Exception):
        """标记端点失败"""
        endpoint.failure_count += 1
        endpoint.last_failure_time = time.time()

        is_fatal = self._is_fatal_error(error)

        logger.warning(
            f"Endpoint '{endpoint.name}' failed (count: {endpoint.failure_count}, "
            f"fatal: {is_fatal}): {str(error)[:200]}"
        )

        # 如果是致命错误或失败次数过多，标记为不可用
        if is_fatal or endpoint.failure_count >= self.max_failures_before_switch:
            endpoint.is_available = False
            logger.error(
                f"Endpoint '{endpoint.name}' marked as unavailable "
                f"(cooldown: {self.cooldown_seconds}s)"
            )

    def _mark_success(self, endpoint: APIEndpoint):
        """标记端点成功"""
        if endpoint.failure_count > 0:
            logger.info(f"Endpoint '{endpoint.name}' recovered, resetting failure count")
        endpoint.failure_count = 0
        endpoint.is_available = True

    def on_research_task_completed(self):
        """
        当一个research任务完成时调用此方法
        每10个任务后，尝试回退到最高优先级的可用端点
        """
        self.research_task_counter += 1
        logger.info(f"Research任务完成计数: {self.research_task_counter}/{self.reset_threshold}")

        if self.research_task_counter >= self.reset_threshold:
            self._try_reset_to_highest_priority()
            self.research_task_counter = 0

    def _try_reset_to_highest_priority(self):
        """尝试回退到最高优先级的可用端点"""
        # 检查所有端点的冷却期
        for endpoint in self.endpoints:
            self._check_cooldown(endpoint)

        # 找到最高优先级的可用端点
        for i, endpoint in enumerate(self.endpoints):
            if endpoint.is_available:
                if i < self.current_endpoint_index:
                    # 找到了更高优先级的可用端点
                    old_endpoint = self.endpoints[self.current_endpoint_index].name
                    self.current_endpoint_index = i
                    logger.info(f"回退到更高优先级端点: {old_endpoint} -> {endpoint.name} (priority: {endpoint.priority})")
                    return
                else:
                    # 当前端点已经是最高优先级的可用端点
                    logger.info(f"当前端点 {endpoint.name} 已经是最高优先级的可用端点")
                    return

    async def call_api(self, messages: List[Dict], tools: Optional[List[Dict]] = None) -> Any:
        """
        调用API，支持故障转移

        Args:
            messages: 消息列表
            tools: 工具列表

        Returns:
            API响应

        Raises:
            Exception: 所有端点都失败时抛出异常
        """
        if not self.failover_enabled:
            # 故障转移未启用，使用第一个端点
            endpoint = self.endpoints[0]
            client = self._get_client(endpoint)

            api_params = {
                "model": endpoint.model_name,
                "messages": messages,
                "temperature": 0.3,
                "timeout": self.api_timeout,
            }

            if tools and len(tools) > 0:
                api_params["tools"] = tools
                api_params["tool_choice"] = "auto"

            return await client.chat.completions.create(**api_params)

        # 故障转移启用，尝试所有可用端点
        last_error = None
        attempts = 0
        max_attempts = len(self.endpoints) * 2  # 最多尝试所有端点2轮

        while attempts < max_attempts:
            attempts += 1
            endpoint = self._get_available_endpoint()

            if endpoint is None:
                logger.error("No available endpoints")
                break

            try:
                logger.info(f"Calling API via endpoint '{endpoint.name}' (attempt {attempts})")
                client = self._get_client(endpoint)

                api_params = {
                    "model": endpoint.model_name,
                    "messages": messages,
                    "temperature": 0.3,
                    "timeout": self.api_timeout,
                }

                if tools and len(tools) > 0:
                    api_params["tools"] = tools
                    api_params["tool_choice"] = "auto"

                response = await client.chat.completions.create(**api_params)

                # 成功，标记端点恢复
                self._mark_success(endpoint)
                return response

            except Exception as e:
                last_error = e

                # 检查是否是 token 超限错误
                if isinstance(e, APIError) and hasattr(e, 'status_code') and e.status_code == 400:
                    error_msg = str(e).lower()
                    if 'token' in error_msg and ('exceed' in error_msg or 'limit' in error_msg):
                        logger.warning(f"Token limit error detected: {str(e)[:200]}")
                        # 抛出自定义的 TokenLimitError，让上层处理
                        raise TokenLimitError(str(e)) from e

                self._mark_failure(endpoint, e)

                # 如果不是致命错误且失败次数未达到阈值，继续使用当前端点重试
                if not self._is_fatal_error(e) and endpoint.failure_count < self.max_failures_before_switch:
                    logger.info(f"Non-fatal error, retrying with same endpoint")
                    continue

                # 否则切换到下一个端点
                logger.info(f"Switching to next endpoint due to error")
                continue

        # 所有端点都失败
        error_msg = f"All API endpoints failed after {attempts} attempts"
        if last_error:
            error_msg += f": {str(last_error)}"
        logger.error(error_msg)
        raise Exception(error_msg)

    def get_current_endpoint_info(self) -> Dict[str, Any]:
        """获取当前端点信息"""
        endpoint = self.endpoints[self.current_endpoint_index]
        return {
            "name": endpoint.name,
            "api_base": endpoint.api_base,
            "model_name": endpoint.model_name,
            "is_available": endpoint.is_available,
            "failure_count": endpoint.failure_count,
        }

    def reload_endpoints(self, config: Dict[str, Any]):
        """
        重新加载API端点配置（热加载）

        Args:
            config: 新的research配置字典
        """
        logger.info("Reloading API endpoints configuration...")

        # 保存旧的端点状态
        old_endpoints_state = {
            ep.name: {
                "failure_count": ep.failure_count,
                "last_failure_time": ep.last_failure_time,
                "is_available": ep.is_available,
            }
            for ep in self.endpoints
        }

        # 加载新的端点配置
        new_endpoints: List[APIEndpoint] = []
        endpoints_config = config.get("api_endpoints", [])

        if not endpoints_config:
            logger.warning("No api_endpoints in new config, keeping old configuration")
            return

        for ep_config in endpoints_config:
            endpoint = APIEndpoint(
                name=ep_config["name"],
                api_key=ep_config["api_key"],
                api_base=ep_config["api_base"],
                model_name=ep_config["model_name"],
                priority=ep_config.get("priority", 999)
            )

            # 如果端点已存在，恢复其状态
            if endpoint.name in old_endpoints_state:
                old_state = old_endpoints_state[endpoint.name]
                endpoint.failure_count = old_state["failure_count"]
                endpoint.last_failure_time = old_state["last_failure_time"]
                endpoint.is_available = old_state["is_available"]
                logger.info(f"Restored state for endpoint '{endpoint.name}'")

            new_endpoints.append(endpoint)

        # 按优先级排序
        new_endpoints.sort(key=lambda x: x.priority)

        # 更新端点列表
        self.endpoints = new_endpoints

        # 清除客户端缓存（强制重新创建）
        self._clients.clear()

        # 重置当前端点索引和任务计数器
        self.current_endpoint_index = 0
        self.research_task_counter = 0

        logger.info(f"Reloaded {len(self.endpoints)} API endpoints:")
        for ep in self.endpoints:
            logger.info(f"  - {ep.name}: {ep.api_base} (priority: {ep.priority}, model: {ep.model_name})")
