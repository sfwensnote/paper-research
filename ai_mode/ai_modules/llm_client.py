#!/usr/bin/env python3
"""
LLM客户端模块
支持主模型和备用模型自动切换
"""
import logging
import asyncio
import time
from typing import List, Dict, Optional
from openai import OpenAI, AsyncOpenAI

from config import AI_CONFIG

logger = logging.getLogger(__name__)


class LLMClient:
    """LLM客户端,提供统一的OpenAI-compatible接口，支持主备模型切换"""

    def __init__(self):
        """初始化LLM客户端（主模型和2个备用模型）- 同步和异步版本"""
        # 同步客户端 - 主模型 (gpt-4.1)
        self.primary_client = OpenAI(
            base_url=AI_CONFIG['primary']['base_url'],
            api_key=AI_CONFIG['primary']['api_key']
        )
        self.primary_model = AI_CONFIG['primary']['model']

        # 同步客户端 - 备用模型1 (Qwen3-235B)
        self.fallback1_client = OpenAI(
            base_url=AI_CONFIG['fallback1']['base_url'],
            api_key=AI_CONFIG['fallback1']['api_key']
        )
        self.fallback1_model = AI_CONFIG['fallback1']['model']

        # 同步客户端 - 备用模型2 (gpt-5.2)
        self.fallback2_client = OpenAI(
            base_url=AI_CONFIG['fallback2']['base_url'],
            api_key=AI_CONFIG['fallback2']['api_key']
        )
        self.fallback2_model = AI_CONFIG['fallback2']['model']

        # 异步客户端（用于流式输出）- 主模型
        self.async_primary_client = AsyncOpenAI(
            base_url=AI_CONFIG['primary']['base_url'],
            api_key=AI_CONFIG['primary']['api_key']
        )

        # 异步客户端 - 备用模型1
        self.async_fallback1_client = AsyncOpenAI(
            base_url=AI_CONFIG['fallback1']['base_url'],
            api_key=AI_CONFIG['fallback1']['api_key']
        )

        # 异步客户端 - 备用模型2
        self.async_fallback2_client = AsyncOpenAI(
            base_url=AI_CONFIG['fallback2']['base_url'],
            api_key=AI_CONFIG['fallback2']['api_key']
        )

        # 当前使用的客户端（默认主模型）
        self.client = self.primary_client

        # 状态跟踪：记录主模型最后失败时间
        self.primary_last_failure_time = 0.0

        logger.info(
            f"LLM客户端初始化成功 - "
            f"主模型: {self.primary_model}, "
            f"备用1: {self.fallback1_model}, "
            f"备用2: {self.fallback2_model}"
        )

    def _should_use_primary(self) -> bool:
        """判断是否应该使用主模型（检查冷却期）"""
        if self.primary_last_failure_time == 0:
            return True

        cooldown_duration = AI_CONFIG.get("cooldown_duration", 300)
        elapsed = time.time() - self.primary_last_failure_time

        if elapsed >= cooldown_duration:
            # 冷却期结束，重置状态
            self.primary_last_failure_time = 0.0
            logger.info("主模型冷却期结束，恢复使用")
            return True

        logger.info(f"主模型在冷却期（剩余 {cooldown_duration - elapsed:.0f} 秒），使用备用模型")
        return False

    def chat_completion(
        self,
        messages: List[Dict],
        model: str = None,
        stream: bool = False,
        temperature: float = None,
        max_tokens: int = None,
        tools: Optional[List] = None,
        use_fallback: bool = False,
        **kwargs
    ):
        """
        调用LLM进行对话补全，支持3模型自动切换、重试和冷却机制

        调度逻辑：
        1. 主模型 (gpt-4.1) 失败 → 备用1 (Qwen3-235B)
        2. 备用1失败 → 备用2 (gpt-5.2)
        3. 备用2失败 → 强制回主模型（即使在冷却期）
        4. 主模型成功 → 冷却立即停止

        Args:
            messages: 对话消息列表
            model: 模型名称（如果不指定，使用配置的模型）
            stream: 是否流式输出
            temperature: 温度参数
            max_tokens: 最大token数
            tools: 工具定义列表
            use_fallback: 是否直接使用备用模型
            **kwargs: 其他参数

        Returns:
            - 如果提供了tools参数：返回完整的响应对象（包含choices、tool_calls等）
            - 如果没有tools参数：返回响应内容字符串（为了兼容现有AI模块）
            - 如果stream=True：返回流式生成器
        """
        max_retries = AI_CONFIG.get("max_retries", 3)
        retry_delay = AI_CONFIG.get("retry_delay", 1.0)

        # 定义模型调度顺序
        models_sequence = [
            ("primary", self.primary_client, self.primary_model, "主模型"),
            ("fallback1", self.fallback1_client, self.fallback1_model, "备用1"),
            ("fallback2", self.fallback2_client, self.fallback2_model, "备用2"),
        ]

        # 检查主模型是否在冷却期
        if not use_fallback and not self._should_use_primary():
            logger.info("主模型在冷却期，跳过主模型，从备用1开始")
            models_sequence = models_sequence[1:]  # 跳过主模型

        # 记录所有失败信息
        all_errors = {}

        # 按顺序尝试每个模型
        for model_idx, (model_key, client, selected_model, endpoint_name) in enumerate(models_sequence):
            last_error = None

            # 对当前模型进行重试
            for attempt in range(max_retries):
                try:
                    # 构建请求参数
                    request_params = {
                        "model": model or selected_model,
                        "messages": messages,
                        "stream": stream,
                        "temperature": temperature or AI_CONFIG['temperature'],
                        "max_tokens": max_tokens or AI_CONFIG['max_tokens'],
                        **kwargs
                    }

                    # 只在提供tools时添加
                    if tools is not None:
                        request_params["tools"] = tools

                    response = client.chat.completions.create(**request_params)

                    # 成功！重置主模型失败时间
                    if model_key == "primary":
                        self.primary_last_failure_time = 0.0
                        logger.info(f"{endpoint_name}调用成功")
                    else:
                        logger.info(f"{endpoint_name}调用成功")

                    if stream:
                        return response
                    else:
                        # 如果提供了tools参数，返回完整响应对象
                        # 否则返回字符串内容（保持向后兼容）
                        if tools is not None:
                            return response
                        else:
                            return response.choices[0].message.content

                except Exception as e:
                    last_error = e
                    logger.warning(f"{endpoint_name}调用失败 (尝试 {attempt + 1}/{max_retries}): {e}")

                    # 如果不是最后一次尝试，等待后重试
                    if attempt < max_retries - 1:
                        time.sleep(retry_delay)
                        continue
                    else:
                        # 当前模型所有重试都失败
                        all_errors[endpoint_name] = str(last_error)
                        break

            # 当前模型失败，记录并尝试下一个
            if last_error:
                if model_key == "primary":
                    # 主模型失败，记录失败时间
                    self.primary_last_failure_time = time.time()
                    logger.warning(f"{endpoint_name}重试 {max_retries} 次后失败，切换到下一个模型")
                else:
                    logger.warning(f"{endpoint_name}重试 {max_retries} 次后失败，切换到下一个模型")

                # 如果不是最后一个模型，继续尝试下一个
                if model_idx < len(models_sequence) - 1:
                    continue

        # 所有备用模型都失败，强制回主模型重试（即使在冷却期）
        if "主模型" not in all_errors:
            logger.warning("所有备用模型失败，强制回主模型重试")
            self.primary_last_failure_time = 0.0  # 重置冷却

            for attempt in range(max_retries):
                try:
                    request_params = {
                        "model": model or self.primary_model,
                        "messages": messages,
                        "stream": stream,
                        "temperature": temperature or AI_CONFIG['temperature'],
                        "max_tokens": max_tokens or AI_CONFIG['max_tokens'],
                        **kwargs
                    }

                    if tools is not None:
                        request_params["tools"] = tools

                    response = self.primary_client.chat.completions.create(**request_params)

                    # 成功！
                    logger.info("主模型强制重试成功")
                    if stream:
                        return response
                    else:
                        if tools is not None:
                            return response
                        else:
                            return response.choices[0].message.content

                except Exception as e:
                    logger.warning(f"主模型强制重试失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                    if attempt < max_retries - 1:
                        time.sleep(retry_delay)
                    else:
                        all_errors["主模型(强制重试)"] = str(e)

        # 所有模型都失败，返回友好错误
        error_msg = "所有模型均不可用:\n" + "\n".join([f"- {k}: {v}" for k, v in all_errors.items()])
        logger.error(error_msg)
        raise Exception(error_msg)


    async def chat_completion_async(
        self,
        messages: List[Dict],
        model: str = None,
        stream: bool = False,
        temperature: float = None,
        max_tokens: int = None,
        tools: Optional[List] = None,
        use_fallback: bool = False,
        **kwargs
    ):
        """
        异步版本的 chat_completion（仅用于非流式调用）
        
        使用 asyncio.to_thread 将同步调用放到线程池中执行
        """
        if stream:
            raise ValueError("流式调用请使用 chat_completion_stream_async 方法")
        
        return await asyncio.to_thread(
            self.chat_completion,
            messages=messages,
            model=model,
            stream=False,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            use_fallback=use_fallback,
            **kwargs
        )
    
    async def chat_completion_stream_async(
        self,
        messages: List[Dict],
        model: str = None,
        temperature: float = None,
        max_tokens: int = None,
        use_fallback: bool = False,
        **kwargs
    ):
        """
        异步流式调用（真正的原生异步，不阻塞事件循环）

        使用 AsyncOpenAI 客户端，支持原生 async for
        支持3模型调度、冷却机制和流式切换时记录已输出内容

        调度逻辑：
        1. 主模型 (gpt-4.1) 失败 → 备用1 (Qwen3-235B)
        2. 备用1失败 → 备用2 (gpt-5.2)
        3. 备用2失败 → 强制回主模型（即使在冷却期）

        Yields:
            每个 chunk 的 delta.content（如果存在）
        """
        # 定义模型调度顺序
        models_sequence = [
            ("primary", self.async_primary_client, model or self.primary_model, "主模型"),
            ("fallback1", self.async_fallback1_client, model or self.fallback1_model, "备用1"),
            ("fallback2", self.async_fallback2_client, model or self.fallback2_model, "备用2"),
        ]

        # 检查主模型是否在冷却期
        if not use_fallback and not self._should_use_primary():
            logger.info("主模型在冷却期，跳过主模型，从备用1开始流式调用")
            models_sequence = models_sequence[1:]  # 跳过主模型

        # 记录所有失败信息
        all_errors = {}
        # 记录已输出的内容
        accumulated_content = []

        # 按顺序尝试每个模型
        for model_idx, (model_key, client, selected_model, endpoint_name) in enumerate(models_sequence):
            try:
                # 构建请求参数
                request_params = {
                    "model": selected_model,
                    "messages": messages,
                    "stream": True,
                }

                if temperature is not None:
                    request_params["temperature"] = temperature
                if max_tokens is not None:
                    request_params["max_tokens"] = max_tokens

                request_params.update(kwargs)

                # 调用异步流式接口
                stream = await client.chat.completions.create(**request_params)

                # 原生 async for - 不阻塞事件循环!
                async for chunk in stream:
                    if chunk.choices and len(chunk.choices) > 0:
                        delta = chunk.choices[0].delta
                        if hasattr(delta, 'content') and delta.content:
                            content = delta.content
                            accumulated_content.append(content)
                            yield content

                # 流式成功完成，重置主模型失败时间
                if model_key == "primary":
                    self.primary_last_failure_time = 0.0
                    logger.info(f"{endpoint_name}流式调用成功")
                else:
                    logger.info(f"{endpoint_name}流式调用成功")

                # 成功返回，不再尝试其他模型
                return

            except Exception as e:
                logger.error(f"{endpoint_name}异步流式调用失败: {e}")
                all_errors[endpoint_name] = str(e)

                # 记录主模型失败时间
                if model_key == "primary":
                    self.primary_last_failure_time = time.time()

                # 如果已有输出内容，先发送分隔标记
                if accumulated_content:
                    logger.info(f"{endpoint_name}中断（已输出 {len(''.join(accumulated_content))} 字符），切换到下一个模型")
                    yield f"\n\n[{endpoint_name}中断，切换到下一个模型]\n\n"
                else:
                    logger.warning(f"{endpoint_name}失败，切换到下一个模型")

                # 如果不是最后一个模型，继续尝试下一个
                if model_idx < len(models_sequence) - 1:
                    continue

        # 所有备用模型都失败，强制回主模型重试（即使在冷却期）
        if "主模型" not in all_errors:
            logger.warning("所有备用模型流式调用失败，强制回主模型重试")
            self.primary_last_failure_time = 0.0  # 重置冷却

            if accumulated_content:
                yield "\n\n[强制切换回主模型]\n\n"

            try:
                request_params = {
                    "model": model or self.primary_model,
                    "messages": messages,
                    "stream": True,
                }

                if temperature is not None:
                    request_params["temperature"] = temperature
                if max_tokens is not None:
                    request_params["max_tokens"] = max_tokens

                request_params.update(kwargs)

                stream = await self.async_primary_client.chat.completions.create(**request_params)

                async for chunk in stream:
                    if chunk.choices and len(chunk.choices) > 0:
                        delta = chunk.choices[0].delta
                        if hasattr(delta, 'content') and delta.content:
                            yield delta.content

                logger.info("主模型强制重试流式调用成功")
                return

            except Exception as e:
                logger.error(f"主模型强制重试流式调用失败: {e}")
                all_errors["主模型(强制重试)"] = str(e)

        # 所有模型都失败，返回友好错误
        error_msg = "\n\n[错误] 所有模型均不可用:\n" + "\n".join([f"- {k}: {v}" for k, v in all_errors.items()]) + "\n"
        yield error_msg

