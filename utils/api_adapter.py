#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM API适配器
提供统一的接口来调用OpenAI和Anthropic两种不同的API
"""

import json
import logging
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class BaseLLMAdapter(ABC):
    """LLM API适配器基类"""

    def __init__(
        self,
        api_key: str,
        api_base: str,
        model_name: str,
        timeout: float = 300.0,
        max_retries: int = 3,
    ):
        """
        初始化适配器

        Args:
            api_key: API密钥
            api_base: API基础URL
            model_name: 模型名称
            timeout: 超时时间（秒）
            max_retries: 最大重试次数
        """
        self.api_key = api_key
        self.api_base = api_base
        self.model_name = model_name
        self.timeout = timeout
        self.max_retries = max_retries
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    async def call_llm(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        调用LLM API（统一接口）

        Args:
            messages: 对话消息列表（统一格式）
            tools: 工具定义列表（统一格式：Anthropic扁平格式）
            system_prompt: 系统提示词
            temperature: 温度参数
            **kwargs: 其他参数（如thinking配置）

        Returns:
            统一的响应格式：
            {
                "text_content": str,           # 文本回复
                "thinking_content": str,       # 思考内容（如果有）
                "tool_calls": [                # 工具调用
                    {
                        "id": str,
                        "name": str,
                        "arguments": dict
                    }
                ],
                "stop_reason": str,            # 停止原因
                "assistant_message": Any       # 原始助手消息（用于下次调用）
            }
        """
        pass

    @abstractmethod
    def format_tool_result(
        self, tool_call_id: str, tool_name: str, result_content: str
    ) -> Dict[str, Any]:
        """
        格式化工具调用结果为API期望的格式

        Args:
            tool_call_id: 工具调用ID
            tool_name: 工具名称
            result_content: 工具执行结果

        Returns:
            适配后的消息格式（可直接添加到messages）
        """
        pass

    @abstractmethod
    def _convert_tools_format(
        self, unified_tools: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        将统一格式的工具定义转换为特定API格式

        Args:
            unified_tools: 统一格式的工具定义（Anthropic扁平格式）

        Returns:
            API特定格式的工具定义
        """
        pass


class OpenAIAdapter(BaseLLMAdapter):
    """OpenAI API适配器"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.api_base,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        self.logger.info(
            f"OpenAI adapter initialized: model={self.model_name}, base={self.api_base}"
        )

    async def call_llm(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        **kwargs,
    ) -> Dict[str, Any]:
        """调用OpenAI API"""
        # 构建OpenAI格式的messages
        api_messages = []

        # OpenAI: system作为第一条消息
        if system_prompt:
            api_messages.append({"role": "system", "content": system_prompt})

        # 添加其他消息
        api_messages.extend(messages)

        # 转换工具格式
        api_tools = self._convert_tools_format(tools) if tools else None

        # 调用API
        self.logger.debug(
            f"Calling OpenAI API: {len(api_messages)} messages, {len(tools) if tools else 0} tools"
        )

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=api_messages,
            tools=api_tools,
            tool_choice="auto" if api_tools else None,
            temperature=temperature,
            timeout=self.timeout,
        )

        # 解析响应
        message = response.choices[0].message
        finish_reason = response.choices[0].finish_reason

        # 统一格式
        result = {
            "text_content": message.content or "",
            "thinking_content": "",  # OpenAI无thinking
            "tool_calls": [],
            "stop_reason": finish_reason,
            "assistant_message": {"role": "assistant", "content": message.content},
        }

        # 处理工具调用
        if message.tool_calls:
            result["tool_calls"] = []
            tool_calls_for_message = []

            for call in message.tool_calls:
                result["tool_calls"].append(
                    {
                        "id": call.id,
                        "name": call.function.name,
                        "arguments": json.loads(call.function.arguments),
                    }
                )
                tool_calls_for_message.append(
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                )

            # 更新assistant_message以包含工具调用
            result["assistant_message"]["tool_calls"] = tool_calls_for_message

        self.logger.debug(
            f"OpenAI response: {len(result['text_content'])} chars, {len(result['tool_calls'])} tool calls"
        )

        return result

    def format_tool_result(
        self, tool_call_id: str, tool_name: str, result_content: str
    ) -> Dict[str, Any]:
        """格式化工具结果为OpenAI格式"""
        return {
            "tool_call_id": tool_call_id,
            "role": "tool",
            "name": tool_name,
            "content": result_content,
        }

    def _convert_tools_format(
        self, unified_tools: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """将统一格式转换为OpenAI格式"""
        # 统一格式（Anthropic扁平格式）-> OpenAI格式
        api_tools = []
        for tool in unified_tools:
            api_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool["description"],
                        "parameters": tool["input_schema"],
                    },
                }
            )
        return api_tools


class AnthropicAdapter(BaseLLMAdapter):
    """Anthropic API适配器"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from anthropic import AsyncAnthropic

        self.client = AsyncAnthropic(
            api_key=self.api_key,
            base_url=self.api_base,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        self.logger.info(
            f"Anthropic adapter initialized: model={self.model_name}, base={self.api_base}"
        )

    async def call_llm(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        **kwargs,
    ) -> Dict[str, Any]:
        """调用Anthropic API"""
        # Anthropic: system单独传递，不在messages中

        # 获取可选参数
        max_tokens = kwargs.get("max_tokens", 16384)
        thinking_config = kwargs.get("thinking", None)

        # 如果启用thinking模式，temperature必须为1.0
        if thinking_config:
            temperature = 1.0

        # 转换工具格式（Anthropic直接使用扁平格式，不需要转换）
        api_tools = tools if tools else None

        # 调用API
        self.logger.debug(
            f"Calling Anthropic API: {len(messages)} messages, {len(tools) if tools else 0} tools, thinking={thinking_config is not None}"
        )

        call_kwargs = {
            "model": self.model_name,
            "max_tokens": max_tokens,
            "system": system_prompt or "",
            "messages": messages,
            "temperature": temperature,
            "timeout": self.timeout,
        }

        if api_tools:
            call_kwargs["tools"] = api_tools

        if thinking_config:
            call_kwargs["thinking"] = thinking_config

        response = await self.client.messages.create(**call_kwargs)

        # 解析响应
        content_blocks = response.content
        stop_reason = response.stop_reason

        text_content = ""
        thinking_content = ""
        tool_calls = []

        for block in content_blocks:
            if block.type == "text":
                text_content = block.text
            elif block.type == "thinking":
                thinking_content = block.thinking
            elif block.type == "tool_use":
                tool_calls.append(
                    {"id": block.id, "name": block.name, "arguments": block.input}
                )

        # 构建assistant_message（保持原始格式用于下次调用）
        assistant_message = {"role": "assistant", "content": content_blocks}

        self.logger.debug(
            f"Anthropic response: {len(text_content)} chars, {len(thinking_content)} thinking chars, {len(tool_calls)} tool calls"
        )

        return {
            "text_content": text_content,
            "thinking_content": thinking_content,
            "tool_calls": tool_calls,
            "stop_reason": stop_reason,
            "assistant_message": assistant_message,
        }

    def format_tool_result(
        self, tool_call_id: str, tool_name: str, result_content: str
    ) -> Dict[str, Any]:
        """格式化工具结果为Anthropic格式"""
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": tool_call_id,
                    "content": result_content,
                }
            ],
        }

    def _convert_tools_format(
        self, unified_tools: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Anthropic使用扁平格式，直接返回"""
        return unified_tools


def create_adapter(
    provider: str,
    api_key: str,
    api_base: str,
    model_name: str,
    timeout: float = 300.0,
    max_retries: int = 3,
) -> BaseLLMAdapter:
    """
    创建LLM适配器

    Args:
        provider: 'openai' 或 'anthropic'
        api_key: API密钥
        api_base: API基础URL
        model_name: 模型名称
        timeout: 超时时间
        max_retries: 最大重试次数

    Returns:
        适配器实例

    Raises:
        ValueError: 不支持的provider
    """
    provider = provider.lower().strip()

    if provider == "openai":
        return OpenAIAdapter(api_key, api_base, model_name, timeout, max_retries)
    elif provider == "anthropic":
        return AnthropicAdapter(api_key, api_base, model_name, timeout, max_retries)
    else:
        raise ValueError(
            f"Unsupported provider: {provider}. Must be 'openai' or 'anthropic'"
        )


# ==================== 测试代码 ====================
if __name__ == "__main__":
    import asyncio

    async def test_adapters():
        """测试适配器"""
        # 测试配置
        test_config = {
            "openai": {
                "api_key": "sk-test",
                "api_base": "https://api.openai.com/v1",
                "model": "gpt-4",
            },
            "anthropic": {
                "api_key": "sk-ant-test",
                "api_base": "https://api.anthropic.com",
                "model": "claude-3-sonnet-20240229",
            },
        }

        # 测试工具定义（统一格式）
        test_tools = [
            {
                "name": "get_weather",
                "description": "Get weather information",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "location": {"type": "string", "description": "City name"}
                    },
                    "required": ["location"],
                },
            }
        ]

        # 测试消息
        test_messages = [{"role": "user", "content": "What's the weather in Beijing?"}]

        for provider_name, config in test_config.items():
            print(f"\n=== Testing {provider_name} adapter ===")
            try:
                adapter = create_adapter(
                    provider=provider_name,
                    api_key=config["api_key"],
                    api_base=config["api_base"],
                    model_name=config["model"],
                )
                print(f"✓ Adapter created: {adapter.__class__.__name__}")

                # 测试工具格式转换
                converted_tools = adapter._convert_tools_format(test_tools)
                print(f"✓ Tools converted: {len(converted_tools)} tools")
                print(f"  Sample: {json.dumps(converted_tools[0], indent=2)}")

                # 测试工具结果格式化
                tool_result = adapter.format_tool_result(
                    "test_id", "get_weather", "Temperature: 25°C"
                )
                print(f"✓ Tool result formatted: {json.dumps(tool_result, indent=2)}")

            except Exception as e:
                print(f"✗ Error: {e}")

    asyncio.run(test_adapters())
