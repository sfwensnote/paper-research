#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
教育概念研究脚本（统一版本）
===================================
结合论文、政策数据，解释什么是在中国背景下的"办好人民满意的教育"
使用 ES 检索工具和 Wiki 工具进行多轮对话研究
支持OpenAI和Anthropic两种API（通过适配器统一）
"""

import json
import asyncio
import os
import sys
import time
import functools
import warnings

# 过滤第三方库的弃用警告
warnings.filterwarnings("ignore", message="module .sre_parse. is deprecated")
warnings.filterwarnings("ignore", message="module .sre_constants. is deprecated")
from typing import List, Dict, Any
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)
import logging

# Import tools
# 添加父目录到 sys.path 以便导入 utils
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from utils.es_tools import (
    SearchPapers,
    SearchPolicies,
    GetPaperContent,
    GetPolicyContent,
)
from utils.wiki_tools import WikipediaSearch, WikisourceSearch, WikinewsSearch
from utils.api_adapter import create_adapter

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

# ==================== API 配置 ====================
# API厂商选择：'openai' 或 'anthropic'
PROVIDER = "openai"  # 切换API厂商，只需修改这里

# 主研究API配置
API_KEY = "sk-k5iAGkfSzQF2Wj5893B6Ff12Ae6846C48d40E4B5A54471A7"
API_BASE = "https://xiaoai.plus/v1"  # OpenAI需要/v1后缀，Anthropic不需要
MODEL_NAME = "gpt-5"  # 或 "claude-sonnet-4-5-20250929"

# API 重试和超时配置
MAX_RETRIES = 5  # 最大重试次数
RETRY_WAIT_MIN = 1  # 重试等待最小秒数
RETRY_WAIT_MAX = 10  # 重试等待最大秒数
API_TIMEOUT = 300.0  # API 超时时间（秒）
TOOL_TIMEOUT = 180.0  # 工具调用超时时间（秒）

# Wiki内容审查API配置（单独配置，使用GPT-4.1）
REVIEW_API_KEY = ""  # 留空则不启用审查
REVIEW_API_BASE = "https://api.openai.com/v1"
REVIEW_MODEL = "gpt-4.1"
REVIEW_TIMEOUT = 30.0

# ==================== 研究主题配置 ====================
# 修改这些变量以研究不同的教育概念
RESEARCH_CONCEPT = "教育振兴行动计划"  # 要研究的核心概念
RESEARCH_CONTEXT = "中国背景下"  # 研究的背景/语境
RESEARCH_VERSION = "v2.0"  # 研究脚本版本号（用于追踪 prompt 和逻辑的迭代）

# ==================== 生成 Prompts ====================
# 从 prompts.py 中动态生成 Prompt
RESEARCH_PROMPT = get_research_prompt(RESEARCH_CONCEPT, RESEARCH_CONTEXT)
SYSTEM_PROMPT = get_system_prompt()


class EducationResearcher:
    """教育概念研究类（统一版本）"""

    def __init__(self, max_iterations: int = 30, output_dir: str = "research_output"):
        # 初始化工具
        self.papers_tool = SearchPapers()
        self.policies_tool = SearchPolicies()
        self.get_paper_content_tool = GetPaperContent()
        self.get_policy_content_tool = GetPolicyContent()
        self.wikipedia_tool = WikipediaSearch()
        self.wikisource_tool = WikisourceSearch()
        self.wikinews_tool = WikinewsSearch()

        # Web 工具暂时注释，等 API 配置好后再启用
        # self.web_search_tool = Search()
        # self.visit_tool = Visit()
        # self.visit_with_summary_tool = VisitWithSummary()

        # 使用API适配器统一OpenAI和Anthropic
        logger.info(f"Initializing LLM adapter: provider={PROVIDER}, model={MODEL_NAME}")
        self.llm_adapter = create_adapter(
            provider=PROVIDER,
            api_key=API_KEY,
            api_base=API_BASE,
            model_name=MODEL_NAME,
            timeout=API_TIMEOUT,
            max_retries=3,
        )

        # 初始化Wiki审查器（如果配置了）
        if REVIEW_API_KEY:
            from utils.content_reviewer import ContentReviewer
            from utils.wiki_tools import set_reviewer

            logger.info(f"Initializing Wiki content reviewer: model={REVIEW_MODEL}")
            reviewer = ContentReviewer(
                api_key=REVIEW_API_KEY,
                api_base=REVIEW_API_BASE,
                model=REVIEW_MODEL,
                timeout=REVIEW_TIMEOUT,
            )
            set_reviewer(reviewer)
            logger.info("Wiki content reviewer initialized successfully")
        else:
            logger.info("Wiki content reviewer disabled (REVIEW_API_KEY not set)")

        self.executor = ThreadPoolExecutor(
            max_workers=10, thread_name_prefix="ToolExecutor"
        )
        self.max_iterations = max_iterations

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

        # 如果要启用 Web 工具，取消注释下面这行
        # self.available_tools = ALL_TOOLS

    @retry(
        stop=stop_after_attempt(MAX_RETRIES),
        wait=wait_exponential(multiplier=RETRY_WAIT_MIN, max=RETRY_WAIT_MAX),
        retry=retry_if_exception_type((Exception,)),  # 捕获所有异常进行重试
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def call_llm_with_retry(self, messages: List[Dict], tools: List[Dict]) -> Dict[str, Any]:
        """带重试机制的 LLM API 调用（使用适配器）"""
        logger.info(f"Calling LLM API via adapter (timeout={API_TIMEOUT}s)...")

        # 使用适配器统一调用
        response = await self.llm_adapter.call_llm(
            messages=messages,
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            temperature=0.3,
            thinking=(
                {"type": "enabled", "budget_tokens": 10000}
                if PROVIDER == "anthropic"
                else None
            ),
        )

        return response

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
            elif tool_name == "wikipedia_search":
                tool_coro = loop.run_in_executor(
                    self.executor, functools.partial(self.wikipedia_tool.call, args)
                )
            elif tool_name == "wikisource_search":
                tool_coro = loop.run_in_executor(
                    self.executor, functools.partial(self.wikisource_tool.call, args)
                )
            elif tool_name == "wikinews_search":
                tool_coro = loop.run_in_executor(
                    self.executor, functools.partial(self.wikinews_tool.call, args)
                )
            # Web 工具暂时注释
            # elif tool_name == "web_search":
            #     tool_coro = loop.run_in_executor(
            #         self.executor,
            #         functools.partial(self.web_search_tool.call, args)
            #     )
            # elif tool_name == "visit":
            #     tool_coro = loop.run_in_executor(
            #         self.executor,
            #         functools.partial(self.visit_tool.call, args)
            #     )
            # elif tool_name == "visit_with_summary":
            #     tool_coro = loop.run_in_executor(
            #         self.executor,
            #         functools.partial(self.visit_with_summary_tool.call, args)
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
        print(f"\n{'='*80}")
        print("🚀 开始教育概念研究")
        print(f"{'='*80}")
        print(f'📝 研究主题: 在{RESEARCH_CONTEXT}的"{RESEARCH_CONCEPT}"')
        print(f"🔧 Provider: {PROVIDER}")
        print(f"🔧 API Base: {API_BASE}")
        print(f"🤖 Model: {MODEL_NAME}")
        print(f"⚙️  Max Iterations: {self.max_iterations}")
        print(f"📁 Output Directory: {self.output_dir}")
        print(f"{'='*80}\n")

        # 初始化对话（不包含system，由适配器处理）
        messages = [
            {"role": "user", "content": RESEARCH_PROMPT},
        ]

        # 研究记录（完整 trace）
        research_record = {
            "topic": RESEARCH_CONCEPT,
            "context": RESEARCH_CONTEXT,
            "version": RESEARCH_VERSION,
            "provider": PROVIDER,
            "start_time": time.time(),
            "model": MODEL_NAME,
            "api_base": API_BASE,
            "conversation": [],
            "tool_calls": [],
            "final_report": "",
            "metadata": {},
        }

        # 添加初始消息到记录
        research_record["conversation"].append(
            {"role": "user", "content": RESEARCH_PROMPT}
        )

        iteration = 0
        while iteration < self.max_iterations:
            iteration += 1
            print(f"\n📍 Iteration {iteration}/{self.max_iterations}")

            try:
                # 调用 LLM（带重试机制，使用适配器）
                response = await self.call_llm_with_retry(
                    messages=messages, tools=self.available_tools
                )

                # 使用统一的响应格式
                text_content = response["text_content"]
                thinking_content = response["thinking_content"]
                tool_calls = response["tool_calls"]
                stop_reason = response["stop_reason"]
                assistant_message = response["assistant_message"]

                # 显示助手回复（截断显示）
                if text_content:
                    display_content = (
                        text_content[:200] + "..."
                        if len(text_content) > 200
                        else text_content
                    )
                    print(f"💬 Assistant: {display_content}")

                # 显示thinking内容（如果有）
                if thinking_content:
                    print(f"🧠 Thinking: {len(thinking_content)} chars")

                # 添加助手消息到messages（使用原始格式）
                messages.append(assistant_message)

                # 记录到研究记录
                trace_message = {
                    "role": "assistant",
                    "iteration": iteration,
                    "content": text_content,
                    "timestamp": time.time(),
                }

                if thinking_content:
                    trace_message["reasoning_content"] = thinking_content

                if tool_calls:
                    trace_message["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "name": tc["name"],
                            "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                        }
                        for tc in tool_calls
                    ]

                research_record["conversation"].append(trace_message)

                # 处理工具调用
                if tool_calls:
                    print(f"🔧 Executing {len(tool_calls)} tool(s)...")

                    for tc in tool_calls:
                        tool_name = tc["name"]
                        args = tc["arguments"]
                        tool_id = tc["id"]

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

                        # 使用适配器格式化工具结果
                        tool_result_msg = self.llm_adapter.format_tool_result(
                            tool_id, tool_name, result_content
                        )
                        messages.append(tool_result_msg)

                        # 添加到记录
                        research_record["conversation"].append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_id,
                                "tool_name": tool_name,
                                "arguments": args,
                                "content": result_content,
                                "timestamp": time.time(),
                            }
                        )

                else:
                    # 没有更多工具调用，获取最终报告
                    research_record["final_report"] = text_content
                    print(f"\n✅ 研究完成！")
                    break

            except Exception as e:
                error_msg = f"Error in iteration {iteration}: {str(e)}"
                logger.error(error_msg, exc_info=True)
                print(f"❌ {error_msg}")
                research_record["error"] = error_msg
                research_record["error_type"] = type(e).__name__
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
