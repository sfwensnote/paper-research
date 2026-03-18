#!/usr/bin/env python3
"""
AI综述功能
从研究现状、主要观点、研究方法、未来趋势等角度进行综述
"""
import json
import asyncio
import logging
import re
from typing import List

logger = logging.getLogger(__name__)

from .llm_client import LLMClient
from .overview_models import PaperSummary, ReviewOutline, WorkflowState
from .overview_prompts import STAGE1_SUMMARY_PROMPT, STAGE2_OUTLINE_PROMPT, STAGE3_WRITING_PROMPT, STAGE4_CRITIC_PROMPT

logger = logging.getLogger(__name__)


def clean_json_response(response: str) -> str:
    """清理 LLM 返回的 JSON 字符串"""
    if not response:
        return ""
    # 去除 ```json 和 ``` 标记
    cleaned = re.sub(r'^```json\s*', '', response, flags=re.MULTILINE)
    cleaned = re.sub(r'```\s*$', '', cleaned, flags=re.MULTILINE)
    return cleaned.strip()


class AIOverviewService:
    """AI综述服务"""

    def __init__(self):
        """初始化AI综述服务"""
        self.llm_client = LLMClient()

    def _build_reference_section(self, items: List) -> str:
        """构建参考文献列表（统一格式：有序列表）"""
        if not items:
            return ""

        ref_text = "## 参考文献\n\n"
        for i, item in enumerate(items, 1):
            title = getattr(item, 'title', '未知标题')
            author = getattr(item, 'author', None)
            year = getattr(item, 'year', None)

            ref_text += f"{i}. **{title}**"
            if author:
                ref_text += f" - {author}"
            if year:
                ref_text += f" ({year})"
            ref_text += "\n"

        return ref_text

    # ==========================================
    # 接口1: 基础同步版 (/overview)
    # ==========================================
    async def generate_overview_basic(self, items: List, keyword: str = "", custom_requirement: str = None) -> str:
        """
        基础同步版综述生成（前端传入内容）
        
        特点：
        - 不截断内容
        - 一次性 LLM 调用
        - 同步返回完整结果
        
        Args:
            items: 文献列表（包含 title, content, author, year）
            keyword: 关键词
            custom_requirement: 自定义需求
            
        Returns:
            完整 Markdown 综述
        """
        if not items:
            return "❌ 未找到有效的文献信息"

        logger.info(f"[Basic] 开始生成 {len(items)} 篇文献的基础综述...")

        # 格式化所有文献
        items_text = "\n\n".join([
            self._format_item_basic(item, i+1)
            for i, item in enumerate(items)
        ])

        # 构建 prompt
        requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""
        
        prompt = f"""你是一个专业的学术综述助手。请基于以下文献，从多个角度进行综述。

用户查询：{keyword}{requirement_text}

文献内容：
{items_text}

请从以下角度对这些文献进行综述:

1. **研究背景与现状**（150-200字）
   - 该领域的研究背景
   - 当前研究现状和热点

2. **主要观点与理论**（200-300字）
   - 各文献的核心观点
   - 理论框架和概念体系
   - 观点之间的异同

3. **研究方法与数据**（100-150字）
   - 主要采用的研究方法
   - 数据来源和分析方式

4. **未来趋势与展望**（100-150字）
   - 研究的发展趋势
   - 存在的问题和挑战
   - 未来研究方向

要求：
- 保持客观和学术性
- 重点回答用户的查询问题
- 使用Markdown格式
- 适当引用文献编号（文献1、文献2...）
- **不要在输出中添加"参考文献"部分，参考文献会由系统自动添加**"""

        try:
            overview = await self.llm_client.chat_completion_async(
                messages=[
                    {"role": "system", "content": "你是一个专业的学术综述助手，擅长从多角度分析文献。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.6,
                max_tokens=1500
            )

            # 构建最终输出
            title = f"「{keyword}」 - {len(items)}篇文献的AI综述"
            output = f"# {title}\n\n---\n\n{overview}\n\n---\n\n"

            # 添加参考文献
            reference_section = self._build_reference_section(items)
            if reference_section:
                output += f"{reference_section}\n\n"

            output += f"*本综述基于{len(items)}篇文献生成*\n"

            return output
        except Exception as e:
            logger.error(f"[Basic] 综述生成失败: {e}")
            return f"❌ 综述生成失败: {str(e)}"

    def _format_item_basic(self, item, index: int) -> str:
        """格式化单个文献（基础版，不截断）"""
        title = getattr(item, 'title', '未知标题')
        content = getattr(item, 'content', '')
        author = getattr(item, 'author', '未知作者')
        year = getattr(item, 'year', '未知年份')
        
        formatted = f"### 文献{index}\n"
        formatted += f"**标题**: {title}\n"
        formatted += f"**作者**: {author}\n"
        formatted += f"**年份**: {year}\n"
        formatted += f"**内容**: {content}\n"
        
        return formatted

    # ==========================================
    # 接口2: 轻量流式版 (/overview-lite)
    # ==========================================
    async def generate_overview_lite_stream(self, items: List, keyword: str = "", custom_requirement: str = None):
        """
        轻量流式版综述生成 - 简单直接的实现
        
        特点：
        - 每篇文献截断前 10000 字
        - 单次 LLM 流式调用
        - 使用 AsyncOpenAI 原生流式输出
        - max_tokens=2000
        
        Args:
            items: 文献列表
            keyword: 关键词
            custom_requirement: 自定义需求
            
        Yields:
            流式文本块（逐 token 返回）
        """
        if not items:
            yield "❌ 未找到有效的文献信息\n"
            return

        logger.info(f"[Lite] 开始生成 {len(items)} 篇文献的轻量综述（流式）...")

        # 1. 计算动态截取限制并格式化文献
        max_length = self._calculate_content_limits(items)
        items_text = "\n\n".join([
            self._format_item_lite(item, i+1, max_length)
            for i, item in enumerate(items)
        ])

        # 2. 构建 prompt
        requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""
        
        prompt = f"""你是一个资深的学术综述助手，擅长从多篇文献中提取关键洞察、识别研究范式并进行批判性综合。

【任务目标】
请基于提供的文献内容，针对用户查询“{keyword}”撰写一份逻辑严密、学术性强的综述报告。

【输入信息】
- 用户具体要求：{requirement_text}
- 文献列表（可能含有教育论文与政策）：
{items_text}

【撰写指南】
请严格按照以下结构撰写，并根据输入数据的类型（论文/政策）动态调整侧重点。（总字数控制在2000字以内，输出限制4000 tokens）：

## 1. 研究背景与历程
- **演进逻辑**：若包含政策，梳理治理思路的变迁；若包含论文，梳理理论范式的演进。
- **驱动力分析**：分析技术进步（如AI赋能）与制度需求（如政策红利）如何共同塑造了当前的领域格局。
- **定位焦点**：明确当前领域在学术前沿或国家战略中的坐标，并提炼当前的核心热点（Hotspots）。

 ## 2. 研究热点与核心问题
- **热点聚焦**：按研究对象/场景归纳高频议题与核心问题域。
- **概念与证据**：对核心概念定义、指标口径与证据类型（相关/因果）做对比。
- **共识与争议**：提炼一致结论与主要分歧（路径、伦理、评价标准）

## 3. 研究局限与趋势分析
- **深层局限挖掘**：论文侧重分析理论普适性与技术瓶颈；政策侧重分析执行难度与覆盖盲区（委婉）。
- **未来向度预测**：基于现有演化轨迹，预判未来 3-5 年的突破点。强调“技术迭代”与“政策完善”的潜在方向。

【要求】
1. **强制引用**：所有关键陈述必须准确标注文献来源，格式如 [文献1]、[文献2, 文献4]。
2. **客观性**：使用中立的学术措辞（如“学者普遍认为”、“证据表明”、“存在分歧”等）。
3. **高信息密度**：删除冗余的修饰词，直接输出干货。
4. **Markdown 格式**：使用加粗或列表增强可读性。
5. **不要在输出中添加"参考文献"部分，参考文献会由系统自动添加**
"""

        try:
            # 3. 立即在后台发起 LLM 请求（不等待）
            async def create_stream():
                return await self.llm_client.chat_completion_stream_async(
                    messages=[
                        {"role": "system", "content": "你是一个专业的学术综述助手，擅长生成简洁的综述报告。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.6,
                    max_tokens=4000,
                    stream=True
                )

            stream_task = asyncio.create_task(create_stream())

            # 4. 同时模拟流式返回标题（立即开始，提升用户体验）
            title = f"# 「{keyword}」 - {len(items)}篇文献的AI综述（简版）\n\n-----\n\n"
            chunk_size = 1  # 每次输出3个字符
            for i in range(0, len(title), chunk_size):
                chunk = title[i:i+chunk_size]
                sse_data = {"choices": [{"delta": {"content": chunk}}]}
                yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'
                await asyncio.sleep(0.12)  # 120ms 延迟，预计2-4秒完成

            # 5. 等待 LLM 请求完成，获取 stream
            stream = await stream_task

            # 6. 逐块 yield LLM 的真实流式返回
            async for chunk in stream:
                # 安全检查: 某些 chunk 可能没有 choices
                if chunk.choices and len(chunk.choices) > 0:
                    delta = chunk.choices[0].delta
                    if delta.content:
                        # 转换为 SSE 格式
                        sse_data = {
                            "choices": [{
                                "delta": {
                                    "content": delta.content
                                }
                            }]
                        }
                        yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'
            
            # 6. 添加参考文献 (SSE 格式)
            reference_section = self._build_reference_section(items)
            if reference_section:
                ref_text = f"\n\n---\n\n{reference_section}"
                sse_data = {
                    "choices": [{
                        "delta": {
                            "content": ref_text
                        }
                    }]
                }
                yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'
            
            # 7. 发送结束标记
            yield 'data: [DONE]\n\n'
            
        except Exception as e:
            logger.error(f"[Lite] 轻量综述生成失败: {e}", exc_info=True)
            error_msg = f"\n\n❌ 综述生成失败: {str(e)}\n"
            sse_data = {
                "choices": [{
                    "delta": {
                        "content": error_msg
                    }
                }]
            }
            yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'
            yield 'data: [DONE]\n\n'

    def _calculate_content_limits(self, items: List) -> int:
        """
        计算每篇文献的内容长度限制

        规则:
        - 总长度限制: 60000 字符
        - 如果总长度 < 60000: 返回 None (不限制)
        - 如果总长度 >= 60000: 返回 60000/篇数
        """
        total_length = sum(len(getattr(item, 'content', '')) for item in items)

        if total_length <= 60000:
            return None  # 不需要截取

        return 60000 // len(items)

    def _format_item_lite(self, item, index: int, max_length: int = None) -> str:
        """格式化单个文献（轻量版，动态截取）"""
        title = getattr(item, 'title', '未知标题')
        content = getattr(item, 'content', '')
        author = getattr(item, 'author', '未知作者')
        year = getattr(item, 'year', '未知年份')

        # 动态截取
        if max_length and len(content) > max_length:
            content = content[:max_length] + "..."

        formatted = f"### 文献{index}\n"
        formatted += f"**标题**: {title}\n"
        formatted += f"**作者**: {author}\n"
        formatted += f"**年份**: {year}\n"
        formatted += f"**内容**: {content}\n"

        return formatted


    async def generate_overview_with_workflow_stream(self, items: List):
        """
        [SSE Stream Version] 基于多阶段工作流生成综述，使用SSE流式返回
        
        Yields:
            dict: SSE事件，格式为 {"event": "stage"|"section"|"final"|"error", "data": {...}}
        """
        import json
        
        try:
            # 初始化状态
            state = WorkflowState()

            # 建立 ID 映射：原始数据库ID -> 显示编号 (1, 2, 3, ...)
            id_to_display = {item.id: str(i+1) for i, item in enumerate(items)}
            display_to_original = {str(i+1): item.id for i, item in enumerate(items)}
            logger.info(f"ID Mapping: {id_to_display}")

            # ==========================================
            # Stage 1: 文献理解 (Parallel Summary)
            # ==========================================
            logger.info(">>> Stage 1: Generating Summaries...")
            
            # 发送 Stage 1 开始消息
            yield {
                "event": "stage",
                "data": json.dumps({
                    "stage": 1,
                    "stage_name": "文献理解",
                    "message": "正在总结文献中..."
                }, ensure_ascii=False)
            }
            
            # 使用 Semaphore 限制最大并发数为 10
            MAX_CONCURRENCY = 10
            semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

            async def limited_generate_summary(item):
                async with semaphore:
                    return await self._generate_single_summary(item, id_to_display)

            summary_tasks = []
            for item in items:
                summary_tasks.append(limited_generate_summary(item))
            
            # 并发执行（无间隔）
            results = await asyncio.gather(*summary_tasks)
            state.summaries = [r for r in results if r is not None]

            if not state.summaries:
                yield {
                    "event": "error",
                    "data": json.dumps({
                        "stage": 1,
                        "message": "无法生成有效的文献摘要，请检查输入。"
                    }, ensure_ascii=False)
                }
                return

            # 发送每篇文献的总结
            logger.info(f">>> Stage 1 完成: 生成了 {len(state.summaries)} 篇文献总结")
            for summary in state.summaries:
                yield {
                    "event": "summary",
                    "data": json.dumps({
                        "paper_id": summary.paper_id,
                        "title": summary.title,
                        "author": summary.author,
                        "year": summary.year,
                        "summary": summary.summary
                    }, ensure_ascii=False)
                }

            # ==========================================
            # Stage 2: 大纲规划 (Global Planning)
            # ==========================================
            logger.info(">>> Stage 2: Planning Outline...")
            
            # 发送 Stage 2 开始消息
            yield {
                "event": "stage",
                "data": json.dumps({
                    "stage": 2,
                    "stage_name": "规划大纲",
                    "message": "正在规划综述结构..."
                }, ensure_ascii=False)
            }
            
            state.outline = await self._generate_outline(state.summaries)
            
            if not state.outline:
                yield {
                    "event": "error",
                    "data": json.dumps({
                        "stage": 2,
                        "message": "大纲生成失败。"
                    }, ensure_ascii=False)
                }
                return
            
            total_sections = len(state.outline.sections)
            logger.info(f"    Outline generated with {total_sections} sections")

            # ==========================================
            # Stage 3: 迭代写作 (Iterative Writing)
            # ==========================================
            logger.info(">>> Stage 3: Iterative Writing...")
            
            full_content = []

            # 使用原始ID建立内容映射，但在写作时使用显示编号
            paper_content_map_original = {item.id: item.content for item in items}
            paper_content_map = {display_id: paper_content_map_original[orig_id]
                                for display_id, orig_id in display_to_original.items()}
            
            for section_idx, section in enumerate(state.outline.sections):
                current_section_num = section_idx + 1
                logger.info(f"    Processing Section {section.section_id}: {section.title}")
                
                # 发送当前章节开始写作的消息
                yield {
                    "event": "stage",
                    "data": json.dumps({
                        "stage": 3,
                        "stage_name": "撰写综述",
                        "message": f"正在生成综述第{current_section_num}章...",
                        "current_section": current_section_num,
                        "total_sections": total_sections
                    }, ensure_ascii=False)
                }
                
                # 3.1 准备上下文
                previous_text = "\n".join(state.completed_sections[-2:])
                
                # 3.2 提取本章所需文献全文
                section_papers_content = ""
                for pid in section.paper_ids:
                    content = paper_content_map.get(pid, "")
                    if content:
                        section_papers_content += f"\n【文献{pid}】\n{content}\n"
                
                # 3.3 生成本章初稿
                draft = await self._write_section(
                    section=section,
                    outline=state.outline,
                    previous_context=previous_text,
                    papers_content=section_papers_content
                )
                
                state.completed_sections.append(draft)
                full_content.append(f"## {section.title}\n\n{draft}")
                
                # 发送章节完成消息
                yield {
                    "event": "section",
                    "data": json.dumps({
                        "index": section_idx,
                        "title": section.title,
                        "content": f"## {section.title}\n\n{draft}",
                        "current": current_section_num,
                        "total": total_sections
                    }, ensure_ascii=False)
                }

            # 最终合并（初稿）
            draft_markdown = f"# {state.outline.title}\n\n" + "\n\n".join(full_content)
            
            # ==========================================
            # Stage 4: 批判性审查与优化 (Critic & Refinement)
            # ==========================================
            logger.info(">>> Stage 4: Critic & Refinement...")
            
            # 发送 Stage 4 开始消息
            yield {
                "event": "stage",
                "data": json.dumps({
                    "stage": 4,
                    "stage_name": "全文润色",
                    "message": "正在进行全文润色...",
                    "status": "refining"
                }, ensure_ascii=False)
            }
            
            final_markdown = await self._critic_and_refine(draft_markdown, len(items))
            
            if not final_markdown:
                logger.warning("Critic stage failed, using draft version")
                final_markdown = draft_markdown

            reference_section = self._build_reference_section(items)
            if reference_section:
                final_markdown = f"{final_markdown}\n\n{reference_section}"
            
            # 发送最终结果
            yield {
                "event": "final",
                "data": json.dumps({
                    "content": final_markdown,
                    "metadata": {
                        "total_papers": len(items),
                        "total_sections": total_sections
                    }
                }, ensure_ascii=False)
            }
            
        except Exception as e:
            logger.error(f"Overview generation failed: {e}", exc_info=True)
            yield {
                "event": "error",
                "data": json.dumps({
                    "message": f"综述生成失败: {str(e)}"
                }, ensure_ascii=False)
            }


    async def _call_llm_with_json_retry(self, messages: List[dict], max_retries: int = 2) -> str:
        """
        调用 LLM 获取 JSON，带 Re-ask 重试机制
        如果解析失败，会将错误信息和原始响应发回 LLM 尝试修复
        """
        current_messages = messages.copy()
        
        for attempt in range(max_retries + 1):
            response = None
            try:
                response = await self.llm_client.chat_completion_async(
                    messages=current_messages,
                    response_format={"type": "json_object"}
                )
            except Exception as e:
                logger.warning(f"LLM API call failed (Attempt {attempt+1}): {e}")
                if attempt < max_retries:
                    continue # Network/API error, just retry
                return None

            # API Call Success, validate JSON
            try:
                # Check 1: 基础清洗
                cleaned = clean_json_response(response)
                if not cleaned:
                    raise ValueError("Empty response after cleaning")
                
                # Check 2: 尝试解析
                json.loads(cleaned)
                
                # 解析成功，返回清洗后的 JSON 字符串
                return cleaned
                
            except Exception as e:
                logger.warning(f"JSON Parse/Validation failed (Attempt {attempt+1}/{max_retries+1}): {e}")
                
                if attempt < max_retries:
                    # 构造 Re-ask 消息
                    current_messages.append({"role": "assistant", "content": response})
                    error_msg = f"Output is not valid JSON. Error: {str(e)}. Please fix the JSON format and return ONLY the JSON."
                    current_messages.append({"role": "user", "content": error_msg})
                else:
                    # 最后一次也没成功
                    logger.error(f"Failed to get valid JSON after {max_retries} retries.")
                    # 记录最后一次的原始响应以便调试
                    logger.error(f"Final failed response: {response}")
                    return None
        return None

    async def _generate_single_summary(self, item, id_to_display: dict) -> PaperSummary:
        """Stage 1: 单篇摘要生成"""
        try:
            prompt = STAGE1_SUMMARY_PROMPT.format(
                title=item.title,
                author_info=f"Author: {item.author}" if hasattr(item, 'author') else "",
                year_info=f"Year: {item.year}" if hasattr(item, 'year') else "",
                content=item.content # [Updated] 不截断
            )
            
            messages = [
                {"role": "system", "content": "Output JSON only."},
                {"role": "user", "content": prompt}
            ]
            
            # 使用带 Re-ask 的重试机制
            cleaned_response = await self._call_llm_with_json_retry(messages)
            
            if not cleaned_response:
                raise ValueError("Failed to get valid JSON from LLM after retries")
            
            data = json.loads(cleaned_response)
            # [Updated] 使用显示编号而不是原始数据库ID
            display_id = id_to_display.get(item.id, str(item.id))
            data["paper_id"] = display_id
            if "title" not in data: 
                data["title"] = item.title
                
            return PaperSummary(**data)
        except Exception as e:
            logger.error(f"Summary failed for {item.id}: {e}")
            return None

    async def _generate_outline(self, summaries: List[PaperSummary]) -> ReviewOutline:
        """Stage 2: 生成大纲"""
        try:
            # 构造精简版 input
            processed_summaries = []
            for s in summaries:
                processed_summaries.append({
                    "id": s.paper_id,
                    "title": s.title,
                    "research_problem": s.research_problem,
                    "methodology": s.methodology,
                    "key_findings": s.key_findings
                })
            
            input_json = json.dumps(processed_summaries, ensure_ascii=False)
            logger.info(f"Stage 2 Input: Sending {len(processed_summaries)} summaries to LLM for outline generation.")
            
            prompt = STAGE2_OUTLINE_PROMPT.format(summaries_json=input_json)
            
            messages = [
                {"role": "system", "content": "Output JSON only."},
                {"role": "user", "content": prompt}
            ]
            
            # 使用带 Re-ask 的重试机制
            cleaned_response = await self._call_llm_with_json_retry(messages)

            if not cleaned_response:
                logger.error("Failed to get valid JSON for outline after retries")
                return None
            
            logger.info(f"Stage 2 Raw Response (First 500 chars): {cleaned_response[:500]}...")
            
            try:
                outline_data = json.loads(cleaned_response)
                # 打印完整数据结构以便调试
                logger.info(f"Stage 2 Parsed Data: {json.dumps(outline_data, ensure_ascii=False)}")
                return ReviewOutline(**outline_data)
            except Exception as validation_err:
                logger.error(f"Stage 2 Pydantic/Data Validation Error: {validation_err}")
                logger.error(f"Full problematic JSON: {cleaned_response}")
                return None
        except Exception as e:
            logger.error(f"Outline generation failed: {e}")
            return None

    async def _write_section(self, section, outline, previous_context, papers_content) -> str:
        """Stage 3: 撰写单章"""
        try:
            # 构造大纲结构的字符串视图
            outline_str = "\n".join([f"- {s.title}" for s in outline.sections])
            
            prompt = STAGE3_WRITING_PROMPT.format(
                section_title=section.title,
                total_title=outline.title,
                outline_structure=outline_str,
                key_points=", ".join(section.key_points),
                writing_guide=section.writing_guide,
                previous_context=previous_context if previous_context else "（这是第一章，无前文）",
                section_papers_content=papers_content
            )
            
            return await self.llm_client.chat_completion_async(
                messages=[
                    {"role": "system", "content": "你是一个严谨的学术助手。"},
                    {"role": "user", "content": prompt}
                ]
            )
        except Exception as e:
            logger.error(f"Writing section {section.title} failed: {e}")
            return f"[章节 {section.title} 生成失败]"

    async def _critic_and_refine(self, draft_content: str, total_papers: int) -> str:
        """Stage 4: 批判性审查与优化"""
        try:
            # 构建文献范围说明
            paper_range = "、".join([f"文献{i+1}" for i in range(total_papers)])
            
            # 在 prompt 中明确文献范围
            prompt_with_context = f"""【可用文献范围】
本综述只涉及{paper_range}（共{total_papers}篇），其他编号均为无效引用。

{STAGE4_CRITIC_PROMPT.format(draft_content=draft_content)}"""
            
            refined = await self.llm_client.chat_completion_async(
                messages=[
                    {"role": "system", "content": "你是一个严谨的学术审稿人，专注于格式规范和引用准确性。"},
                    {"role": "user", "content": prompt_with_context}
                ],
                temperature=0.3  # 降低温度确保输出稳定
            )
            
            return refined
        except Exception as e:
            logger.error(f"Critic and refinement failed: {e}")
            return None

    async def generate_overview_with_polling(
        self, 
        items: List, 
        keyword: str, 
        custom_requirement: str,
        task_id: str,
        task_store: dict
    ):
        """
        轮询方式生成综述，逐章节写入 task_store
        
        Args:
            items: 文献列表
            keyword: 关键词（未使用，保留接口兼容）
            custom_requirement: 自定义需求（未使用，保留接口兼容）
            task_id: 任务ID
            task_store: 全局任务存储
        """
        try:
            total = len(items)

            # 初始化任务状态（和 summary/writing 一致）
            task_store[task_id].update({
                "content": f"# 「{keyword}」- 基于{total}篇文献的AI综述（深度版）\n\n---\n\n## 各文献总结\n",
                "consumed_length": 0,
                "results": {},  # 缓冲区: {index: summary_text}
                "next_to_push": 1,  # 下一个应推送的序号
                "lock": asyncio.Lock(),
                "total_count": total,
                "current_stage": "individual",
                "error": None
            })

            # 初始化状态
            state = WorkflowState()

            # 建立 ID 映射
            id_to_display = {item.id: str(i+1) for i, item in enumerate(items)}
            display_to_original = {str(i+1): item.id for i, item in enumerate(items)}
            logger.info(f"[Task {task_id}] ID Mapping: {id_to_display}")

            # ==========================================
            # Stage 1: 文献理解 (Parallel Summary) + 有序推送
            # ==========================================
            logger.info(f"[Task {task_id}] Stage 1: Generating Summaries...")

            MAX_CONCURRENCY = 10
            semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

            async def limited_generate_and_push(item, index):
                async with semaphore:
                    summary_obj = await self._generate_single_summary(item, id_to_display)
                    if summary_obj:
                        # 进入临界区（有序推送）
                        task = task_store[task_id]
                        async with task["lock"]:
                            # 存入缓冲区
                            task["results"][index] = summary_obj
                            logger.info(f"📝 文献{index} 总结完成，存入缓冲区")

                            # 尝试有序推送（可能推送多个）
                            while task["next_to_push"] in task["results"]:
                                current_index = task["next_to_push"]
                                current_summary = task["results"][current_index]

                                # 格式化并追加到 content
                                formatted = f"\n\n**文献{current_index}：{current_summary.title}**\n\n"
                                formatted += f"**研究问题：** {current_summary.research_problem}\n\n"
                                formatted += f"**方法：** {current_summary.methodology}\n\n"
                                formatted += f"**主要发现：** {current_summary.key_findings}\n\n"
                                formatted += f"**创新点：** {current_summary.innovations}\n\n"
                                formatted += f"**局限性：** {current_summary.limitations}\n\n---\n"
                                task["content"] += formatted

                                logger.info(f"✅ 推送文献{current_index}/{total}")
                                task["next_to_push"] += 1

                    return summary_obj

            summary_tasks = [limited_generate_and_push(item, i+1) for i, item in enumerate(items)]
            results = await asyncio.gather(*summary_tasks)  # 并发执行（无间隔）
            state.summaries = [r for r in results if r is not None]

            if not state.summaries:
                raise Exception("无法生成有效的文献摘要")

            logger.info("🎉 所有文献总结完成，开始生成综述...")

            # ==========================================
            # Stage 2: 大纲规划 (Global Planning)
            # ==========================================
            logger.info(f"[Task {task_id}] Stage 2: Planning Outline...")
            task_store[task_id]["current_stage"] = "planning"
            state.outline = await self._generate_outline(state.summaries)

            if not state.outline:
                raise Exception("大纲生成失败")

            # 推送大纲到 content
            outline_text = "\n\n## 综述大纲\n\n"
            outline_text += f"**标题：** {state.outline.title}\n\n"
            for idx, section in enumerate(state.outline.sections, 1):
                outline_text += f"{idx}. {section.title}\n"
            outline_text += "\n---\n"
            task_store[task_id]["content"] += outline_text
            logger.info(f"[Task {task_id}] Outline pushed to content")

            # ==========================================
            # Stage 3: 迭代写作（逐章推送）
            # ==========================================
            logger.info(f"[Task {task_id}] Stage 3: Iterative Writing...")
            task_store[task_id]["current_stage"] = "writing"

            paper_content_map_original = {item.id: item.content for item in items}
            paper_content_map = {
                display_id: paper_content_map_original[orig_id]
                for display_id, orig_id in display_to_original.items()
            }

            section_contents = []
            for idx, section in enumerate(state.outline.sections):
                logger.info(f"[Task {task_id}] Writing section {idx+1}/{len(state.outline.sections)}: {section.title}")

                # 提取本章所需文献全文
                section_papers_content = ""
                for pid in section.paper_ids:
                    content = paper_content_map.get(pid, "")
                    if content:
                        section_papers_content += f"\n【文献{pid}】\n{content}\n"

                # 生成章节内容
                previous_context = "\n\n".join(section_contents[-2:]) if section_contents else None
                section_text = await self._write_section(
                    section=section,
                    outline=state.outline,
                    previous_context=previous_context,
                    papers_content=section_papers_content
                )

                section_contents.append(section_text)

                # 推送章节内容到 content
                task_store[task_id]["content"] += f"\n\n{section_text}\n\n"
                logger.info(f"[Task {task_id}] Section {idx+1} completed and pushed")

            # ==========================================
            # Stage 4: 批判性审查与优化
            # ==========================================
            logger.info(f"[Task {task_id}] Stage 4: Critic & Refinement...")
            task_store[task_id]["current_stage"] = "final"

            draft_markdown = "\n\n".join(section_contents)
            final_markdown = await self._critic_and_refine(draft_markdown, len(items))

            if not final_markdown:
                logger.warning(f"[Task {task_id}] Critic failed, using draft")
                final_markdown = draft_markdown

            reference_section = self._build_reference_section(items)
            if reference_section:
                final_markdown = f"{final_markdown}\n\n{reference_section}"

            # 将最终综述设置到 final_content（和 summary/writing 一致）
            final_result = f"# 「{keyword}」- 基于{total}篇文献的AI综述（深度版）\n\n---\n\n{final_markdown}"
            task_store[task_id]["final_content"] = final_result
            task_store[task_id]["is_complete"] = True

            logger.info(f"[Task {task_id}] Overview generation completed")
            return final_result

        except Exception as e:
            logger.error(f"[Task {task_id}] Overview generation failed: {e}", exc_info=True)
            raise

