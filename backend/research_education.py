#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
教育概念研究脚本
===================================
结合论文、政策数据，解释什么是在中国背景下的"办好人民满意的教育"
使用 ES 检索工具和 Wiki 工具进行多轮对话研究
"""

import json
import asyncio
import os
import time
import functools
import warnings

# 过滤第三方库的弃用警告
warnings.filterwarnings("ignore", message="module .sre_parse. is deprecated")
warnings.filterwarnings("ignore", message="module .sre_constants. is deprecated")
from typing import List, Dict, Any
from concurrent.futures import ThreadPoolExecutor
from openai import AsyncOpenAI, APITimeoutError, APIError
from datetime import datetime
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)
import logging

# Import API Manager
from api_manager import APIManager, TokenLimitError

# Import tools
# 已将utils复制到backend目录，无需添加父目录路径
from utils.es_tools import (
    SearchPapers,
    SearchPolicies,
    GetPaperContent,
    GetPolicyContent,
)
# Wiki 工具暂时注释
# from utils.wiki_tools import WikipediaSearch, WikisourceSearch, WikinewsSearch

# from utils.web_tools import Search, Visit, VisitWithSummary  # Web 工具暂时注释，等 API 配置好后再启用

# Import tool configurations
from tools_config import BASIC_TOOLS  # , WEB_TOOLS, ALL_TOOLS  # Web 工具暂时注释

# Import prompts
from prompts import get_research_prompt, get_system_prompt

# ==================== Logging 配置 ====================
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ==================== 全局配置变量（由外部设置）====================
# 这些变量将在main.py中根据config.yaml进行设置
API_MANAGER = None  # API管理器实例
API_TIMEOUT = 300.0
TOOL_TIMEOUT = 180.0
RESEARCH_VERSION = "v2.0"

# 研究主题配置（由API请求传入）
RESEARCH_CONCEPT = ""  # 由API传入
RESEARCH_CONTEXT = "中国背景下"  # 默认值，可由API传入覆盖

# Prompts（在设置RESEARCH_CONCEPT和RESEARCH_CONTEXT后生成）
RESEARCH_PROMPT = ""
SYSTEM_PROMPT = get_system_prompt()


class EducationResearcher:
    """教育概念研究类"""

    def __init__(self, max_iterations: int = 30, output_dir: str = "research_output", progress_callback=None, max_context_tokens: int = 250000):
        # 初始化工具
        self.papers_tool = SearchPapers()
        self.policies_tool = SearchPolicies()
        self.get_paper_content_tool = GetPaperContent()
        self.get_policy_content_tool = GetPolicyContent()

        # Wiki 工具暂时注释
        # self.wikipedia_tool = WikipediaSearch()
        # self.wikisource_tool = WikisourceSearch()
        # self.wikinews_tool = WikinewsSearch()

        # 使用全局API管理器
        if API_MANAGER is None:
            raise ValueError("API_MANAGER not initialized. Please set it in main.py")
        self.api_manager = API_MANAGER

        self.executor = ThreadPoolExecutor(
            max_workers=10, thread_name_prefix="ToolExecutor"
        )
        self.max_iterations = max_iterations
        self.max_context_tokens = max_context_tokens  # 最大上下文token数
        self.progress_callback = progress_callback  # 进度回调函数

        # 将 output_dir 转换为绝对路径
        if not os.path.isabs(output_dir):
            # 如果是相对路径，则相对于当前脚本所在目录
            script_dir = os.path.dirname(os.path.abspath(__file__))
            self.output_dir = os.path.join(script_dir, output_dir)
        else:
            self.output_dir = output_dir

        # 创建输出目录
        os.makedirs(self.output_dir, exist_ok=True)

        # 使用基础工具（ES + Wiki）
        self.available_tools = BASIC_TOOLS

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, max=10),
        retry=retry_if_exception_type((APITimeoutError, APIError, ConnectionError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def call_llm_with_retry(self, messages: List[Dict], tools: List[Dict]) -> Any:
        """带重试机制的 LLM API 调用（使用API管理器）"""
        endpoint_info = self.api_manager.get_current_endpoint_info()
        logger.info(f"Calling LLM API via '{endpoint_info['name']}' (timeout={API_TIMEOUT}s)...")

        # 使用API管理器调用，自动处理故障转移
        response = await self.api_manager.call_api(messages, tools)
        return response

    def estimate_tokens(self, messages: List[Dict]) -> int:
        """
        估算消息列表的token数量
        使用简单的字符数估算：中文约1.5字符/token，英文约4字符/token
        这是一个粗略估算，实际token数可能有偏差
        """
        total_chars = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total_chars += len(content)
            # 工具调用也计入
            if "tool_calls" in msg:
                total_chars += len(str(msg["tool_calls"]))

        # 粗略估算：平均2字符/token（考虑中英文混合）
        estimated_tokens = total_chars // 2
        return estimated_tokens

    async def execute_tool_async(self, tool_name: str, args: Dict) -> str:
        """异步执行工具调用（带超时控制）"""
        try:
            loop = asyncio.get_event_loop()

            # 根据工具类型选择执行器
            if tool_name == "search_papers":
                tool_coro = loop.run_in_executor(
                    self.executor, functools.partial(self.papers_tool.call, args)
                )
            elif tool_name == "search_policies":
                tool_coro = loop.run_in_executor(
                    self.executor, functools.partial(self.policies_tool.call, args)
                )
            elif tool_name == "get_paper_content":
                tool_coro = loop.run_in_executor(
                    self.executor,
                    functools.partial(self.get_paper_content_tool.call, args),
                )
            elif tool_name == "get_policy_content":
                tool_coro = loop.run_in_executor(
                    self.executor,
                    functools.partial(self.get_policy_content_tool.call, args),
                )
            # Wiki 工具暂时注释
            # elif tool_name == "wikipedia_search":
            #     tool_coro = loop.run_in_executor(
            #         self.executor, functools.partial(self.wikipedia_tool.call, args)
            #     )
            # elif tool_name == "wikisource_search":
            #     tool_coro = loop.run_in_executor(
            #         self.executor, functools.partial(self.wikisource_tool.call, args)
            #     )
            # elif tool_name == "wikinews_search":
            #     tool_coro = loop.run_in_executor(
            #         self.executor, functools.partial(self.wikinews_tool.call, args)
            #     )
            else:
                return f"Unknown tool: {tool_name}"

            # 添加超时控制
            result = await asyncio.wait_for(tool_coro, timeout=TOOL_TIMEOUT)
            return result

        except asyncio.TimeoutError:
            error_msg = f"Tool '{tool_name}' execution timeout after {TOOL_TIMEOUT}s"
            logger.error(error_msg)
            return f"Tool execution failed: {error_msg}"
        except Exception as e:
            error_msg = f"Tool '{tool_name}' execution failed: {str(e)}"
            logger.error(error_msg)
            return f"Tool execution failed: {str(e)}"

    async def conduct_research(self) -> Dict[str, Any]:
        """执行研究流程"""
        endpoint_info = self.api_manager.get_current_endpoint_info()
        print(f"\n{'='*80}")
        print("🚀 开始教育概念研究")
        print(f"{'='*80}")
        print(f'📝 研究主题: 在{RESEARCH_CONTEXT}的"{RESEARCH_CONCEPT}"')
        print(f"🔧 API Endpoint: {endpoint_info['name']} ({endpoint_info['api_base']})")
        print(f"🤖 Model: {endpoint_info['model_name']}")
        print(f"⚙️  Max Iterations: {self.max_iterations}")
        print(f"📁 Output Directory: {self.output_dir}")
        print(f"{'='*80}\n")

        # 初始化对话
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": RESEARCH_PROMPT},
        ]

        # 研究记录（完整 trace）
        endpoint_info = self.api_manager.get_current_endpoint_info()
        research_record = {
            "topic": RESEARCH_CONCEPT,
            "context": RESEARCH_CONTEXT,
            "version": RESEARCH_VERSION,
            "start_time": time.time(),
            "model": endpoint_info['model_name'],
            "api_base": endpoint_info['api_base'],
            "conversation": [],
            "tool_calls": [],
            "final_report": "",
            "metadata": {},
        }

        # 添加初始消息到记录
        research_record["conversation"].extend(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": RESEARCH_PROMPT},
            ]
        )

        iteration = 0
        consecutive_token_errors = 0  # 连续token超限计数器
        while iteration < self.max_iterations:
            iteration += 1
            print(f"\n📍 Iteration {iteration}/{self.max_iterations}")

            # 检查上下文长度
            estimated_tokens = self.estimate_tokens(messages)
            print(f"📊 Estimated context tokens: {estimated_tokens:,}/{self.max_context_tokens:,}")

            if estimated_tokens > self.max_context_tokens:
                print(f"⚠️  上下文长度超过限制 ({estimated_tokens:,} > {self.max_context_tokens:,})，强制生成最终报告")
                # 添加明确的指令，要求模型基于现有内容生成最终报告
                messages.append({
                    "role": "user",
                    "content": "上下文长度已接近限制，请立即基于你已经收集的所有信息，生成最终的研究报告。不要再调用任何工具，直接输出完整的报告内容。"
                })
                tools_to_use = []
            elif iteration >= self.max_iterations - 1:
                tools_to_use = []
                print("⚠️  倒数第二轮：强制模型基于现有内容生成最终报告，不再调用工具")

                # 添加明确的指令，要求模型生成最终报告
                messages.append({
                    "role": "user",
                    "content": "现在请基于你已经收集的所有信息，生成最终的研究报告。不要再调用任何工具，直接输出完整的报告内容。"
                })
            else:
                tools_to_use = self.available_tools

            try:
                # 在倒数第二轮开始，不提供工具，并指示模型生成最终报告

                # 调用 LLM（带重试机制）
                response = await self.call_llm_with_retry(
                    messages=messages, tools=tools_to_use
                )

                # API调用成功，重置连续token超限计数器
                consecutive_token_errors = 0

                message = response.choices[0].message
                assistant_content = message.content or ""
                raw_tool_calls = message.tool_calls or []

                # 显示助手回复（截断显示）
                if assistant_content:
                    display_content = (
                        assistant_content[:200] + "..."
                        if len(assistant_content) > 200
                        else assistant_content
                    )
                    print(f"💬 Assistant: {display_content}")

                # 序列化工具调用
                serialized_tool_calls = []
                for call in raw_tool_calls:
                    serialized_tool_calls.append(
                        {
                            "id": getattr(call, "id", ""),
                            "type": "function",
                            "function": {
                                "name": getattr(call.function, "name", ""),
                                "arguments": getattr(call.function, "arguments", "{}"),
                            },
                        }
                    )

                # 构建 assistant message
                assistant_message = {
                    "role": "assistant",
                    "content": assistant_content,
                }
                if serialized_tool_calls:
                    assistant_message["tool_calls"] = serialized_tool_calls

                messages.append(assistant_message)

                # 记录到研究记录
                trace_message = {
                    "role": "assistant",
                    "iteration": iteration,
                    "content": assistant_content,
                    "timestamp": time.time(),
                }

                if raw_tool_calls:
                    trace_message["tool_calls"] = []
                    for call in raw_tool_calls:
                        trace_message["tool_calls"].append(
                            {
                                "id": getattr(call, "id", ""),
                                "name": getattr(call.function, "name", ""),
                                "arguments": getattr(call.function, "arguments", "{}"),
                            }
                        )

                research_record["conversation"].append(trace_message)

                # 处理工具调用
                if raw_tool_calls:
                    print(f"🔧 Executing {len(raw_tool_calls)} tool(s)...")

                    for tool_call in raw_tool_calls:
                        tool_name = tool_call.function.name
                        raw_args = tool_call.function.arguments or "{}"

                        try:
                            args = json.loads(raw_args)
                        except json.JSONDecodeError:
                            print(f"   ⚠️  Failed to parse arguments for {tool_name}")
                            continue

                        print(
                            f"   → {tool_name}({json.dumps(args, ensure_ascii=False)[:100]}...)"
                        )

                        tool_record = {
                            "iteration": iteration,
                            "tool_name": tool_name,
                            "arguments": args,
                            "timestamp": time.time(),
                        }

                        # 执行工具
                        result_content = await self.execute_tool_async(tool_name, args)

                        tool_record["result"] = result_content
                        tool_record["result_length"] = len(result_content)
                        research_record["tool_calls"].append(tool_record)

                        print(f"   ✓ Result length: {len(result_content)} chars")

                        # 添加工具响应到消息
                        messages.append(
                            {
                                "tool_call_id": tool_call.id,
                                "role": "tool",
                                "content": result_content,
                            }
                        )

                        # 添加到记录
                        research_record["conversation"].append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "tool_name": tool_name,
                                "arguments": args,
                                "content": result_content,
                                "timestamp": time.time(),
                            }
                        )

                        # 调用进度回调（每次工具调用后）
                        if self.progress_callback:
                            try:
                                await self.progress_callback(research_record, iteration)
                            except Exception as e:
                                logger.warning(f"Progress callback failed: {e}")

                else:
                    # 没有更多工具调用，获取最终报告
                    research_record["final_report"] = assistant_content
                    print(f"\n✅ 研究完成！")
                    break

            except APITimeoutError as e:
                error_msg = f"API Timeout after {API_TIMEOUT}s: {str(e)}"
                logger.error(error_msg)
                print(f"❌ {error_msg}")
                research_record["error"] = error_msg
                research_record["error_type"] = "timeout"
                break
            except TokenLimitError as e:
                # Token 超限错误的智能处理
                logger.warning(f"Token limit exceeded at iteration {iteration}: {str(e)[:200]}")
                print(f"⚠️  Token 超限！当前轮次: {iteration}")

                consecutive_token_errors += 1

                # 如果连续3次token超限，说明无法继续，直接退出
                if consecutive_token_errors >= 3:
                    print(f"   ❌ 连续{consecutive_token_errors}次token超限，无法继续研究")
                    research_record["error"] = f"连续{consecutive_token_errors}次token超限"
                    research_record["error_type"] = "token_limit_loop"
                    break

                if iteration < 15:
                    # < 15轮：删除最后一轮的工具调用和响应，重试
                    print(f"   策略：删除最后一轮的工具调用和响应，继续研究")

                    # 找到最后一个 assistant 消息（包含工具调用）
                    last_assistant_idx = -1
                    for i in range(len(messages) - 1, -1, -1):
                        if messages[i]["role"] == "assistant":
                            last_assistant_idx = i
                            break

                    if last_assistant_idx > 0:
                        # 计算删除的消息数量
                        removed_count = len(messages) - last_assistant_idx

                        # 删除最后一个 assistant 消息及其后的所有 tool 消息
                        messages = messages[:last_assistant_idx]
                        logger.info(f"Removed {removed_count} messages from index {last_assistant_idx}, new length: {len(messages)}")
                        print(f"   已删除 {removed_count} 条消息（包括 function call 和 tool responses）")

                        # 继续循环，不增加 iteration
                        iteration -= 1
                        continue
                    else:
                        # 如果找不到可删除的消息，直接退出
                        print(f"   无法删除消息，研究终止")
                        research_record["error"] = "Token超限且无法删除消息"
                        research_record["error_type"] = "token_limit"
                        break
                else:
                    # >= 15轮：删除最后一轮的工具调用和响应，禁用工具，强制生成报告
                    print(f"   策略：删除最后一轮的工具调用和响应，禁用工具，强制生成报告")

                    # 找到最后一个 assistant 消息（包含工具调用）
                    last_assistant_idx = -1
                    for i in range(len(messages) - 1, -1, -1):
                        if messages[i]["role"] == "assistant":
                            last_assistant_idx = i
                            break

                    if last_assistant_idx > 0:
                        # 删除最后一个 assistant 消息及其后的所有 tool 消息
                        removed_count = len(messages) - last_assistant_idx
                        messages = messages[:last_assistant_idx]
                        logger.info(f"Removed {removed_count} messages, new length: {len(messages)}")
                        print(f"   已删除 {removed_count} 条消息")

                        # 设置iteration为倒数第二轮，这样循环开始时会自动禁用工具
                        iteration = self.max_iterations - 2
                        continue
                    else:
                        # 如果找不到可删除的消息，直接退出
                        print(f"   无法删除消息，研究终止")
                        research_record["error"] = "Token超限且无法删除消息"
                        research_record["error_type"] = "token_limit"
                        break
            except APIError as e:
                error_msg = f"API Error: {str(e)}"
                logger.error(error_msg)
                print(f"❌ {error_msg}")
                research_record["error"] = error_msg
                research_record["error_type"] = "api_error"
                break
            except Exception as e:
                error_msg = f"Unexpected error: {str(e)}"
                logger.error(error_msg, exc_info=True)
                print(f"❌ {error_msg}")
                research_record["error"] = error_msg
                research_record["error_type"] = "unknown"
                break

        # 完成元数据
        research_record["metadata"]["end_time"] = time.time()
        research_record["metadata"]["elapsed_time"] = (
            research_record["metadata"]["end_time"] - research_record["start_time"]
        )
        research_record["metadata"]["total_iterations"] = iteration
        research_record["metadata"]["total_tool_calls"] = len(
            research_record["tool_calls"]
        )

        # 通知APIManager研究任务已完成（用于定期回退到高优先级端点）
        self.api_manager.on_research_task_completed()

        return research_record

    def save_results(self, research_record: Dict[str, Any]):
        """保存研究结果为 JSON 和 Markdown 两种格式"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 清理函数：移除模型生成的markdown代码块标记
        def clean_markdown_fences(text: str) -> str:
            """移除```markdown开头和```结尾"""
            if not text:
                return text
            # 移除开头的```markdown
            if text.startswith("```markdown"):
                text = text[len("```markdown") :].lstrip("\n")
            elif text.startswith("```"):
                text = text[3:].lstrip("\n")
            # 移除结尾的```
            if text.endswith("```"):
                text = text[:-3].rstrip("\n")
            return text

        # 1. 保存完整 trace 为 JSON 文件
        json_path = os.path.join(self.output_dir, f"research_trace_{timestamp}.json")

        # 清理 final_report 中的 markdown 标记
        if "final_report" in research_record:
            research_record["final_report"] = clean_markdown_fences(
                research_record["final_report"]
            )

        # 清理 conversation 中所有 assistant 消息的 content
        for msg in research_record.get("conversation", []):
            if msg.get("role") == "assistant" and msg.get("content"):
                msg["content"] = clean_markdown_fences(msg["content"])

        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(research_record, f, ensure_ascii=False, indent=2)

        print(f"💾 Complete trace saved to: {json_path}")

        # 2. 保存最终报告为 Markdown 文件
        md_path = os.path.join(self.output_dir, f"research_report_{timestamp}.md")
        final_report = clean_markdown_fences(
            research_record.get("final_report", "暂无研究结果")
        )

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(final_report)

        print(f"💾 Final report saved to: {md_path}")

        # 3. 保存所有 thinking 内容为单独的 Markdown 文件
        thinking_path = os.path.join(
            self.output_dir, f"research_thinking_{timestamp}.md"
        )
        thinking_content_list = []

        for msg in research_record.get("conversation", []):
            if msg.get("role") == "assistant" and msg.get("reasoning_content"):
                iteration = msg.get("iteration", "?")
                reasoning = msg.get("reasoning_content", "")
                thinking_content_list.append(
                    f"## Iteration {iteration}\n\n{reasoning}\n\n"
                )

        if thinking_content_list:
            with open(thinking_path, "w", encoding="utf-8") as f:
                f.write(f"# Thinking 过程记录\n\n")
                f.write(f"研究主题: {research_record.get('topic', '')}\n\n")
                f.write(f"研究背景: {research_record.get('context', '')}\n\n")
                f.write(f"{'='*80}\n\n")
                f.write("\n".join(thinking_content_list))

            print(f"💾 Thinking process saved to: {thinking_path}")
            return json_path, md_path, thinking_path
        else:
            print(f"ℹ️  No thinking content found (non-thinking model or no reasoning)")
            return json_path, md_path, None

    def __del__(self):
        """清理资源"""
        if hasattr(self, "executor") and self.executor:
            self.executor.shutdown(wait=False)


async def main():
    """主函数"""
    print(f"\n{'='*80}")
    print("🎓 教育概念研究脚本")
    print(f'📚 研究主题: 在{RESEARCH_CONTEXT}的"{RESEARCH_CONCEPT}"')
    print(f"{'='*80}\n")

    # 创建研究实例
    researcher = EducationResearcher(max_iterations=35, output_dir="research_output")

    # 执行研究
    research_record = await researcher.conduct_research()

    # 保存结果
    save_results = researcher.save_results(research_record)
    json_path = save_results[0]
    md_path = save_results[1]
    thinking_path = save_results[2] if len(save_results) > 2 else None

    # 打印摘要
    print(f"\n{'='*80}")
    print("🎉 研究完成！")
    print(f"{'='*80}")
    print(f"📊 统计信息:")
    print(
        f"   总迭代次数: {research_record.get('metadata', {}).get('total_iterations', 0)}"
    )
    print(
        f"   工具调用次数: {research_record.get('metadata', {}).get('total_tool_calls', 0)}"
    )
    print(
        f"   耗时: {research_record.get('metadata', {}).get('elapsed_time', 0):.1f} 秒"
    )
    print(f"\n💾 输出文件:")
    print(f"   完整 Trace (JSON): {json_path}")
    print(f"   最终报告 (Markdown): {md_path}")
    if thinking_path:
        print(f"   思考过程 (Markdown): {thinking_path}")
    print(f"{'='*80}\n")


if __name__ == "__main__":
    asyncio.run(main())
