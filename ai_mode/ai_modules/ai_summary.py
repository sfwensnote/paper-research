#!/usr/bin/env python3
"""
AI摘要功能
并行生成多篇文献的单独摘要,然后汇总成综合摘要
"""
import asyncio
import json
import logging
from typing import List

from .llm_client import LLMClient

logger = logging.getLogger(__name__)


class AISummaryService:
    """AI摘要服务"""

    def __init__(self):
        """初始化AI摘要服务"""
        self.llm_client = LLMClient()

    async def summarize_items_with_content(
        self,
        items: List,
        keyword: str,
        custom_requirement: str = None
    ) -> str:
        """
        使用前端传入的完整内容进行摘要（新方法）

        Args:
            items: 文献列表（Pydantic模型，包含title, content等字段）
            keyword: 用户的原始查询
            custom_requirement: 自定义需求

        Returns:
            综合摘要文本(Markdown格式)
        """
        if not items:
            return "❌ 未提供有效的文献信息"

        logger.info(f"开始并行摘要 {len(items)} 篇文献（使用前端提供的内容）...")

        # [Updated] 使用 Semaphore 限制最大并发数为 10
        MAX_CONCURRENCY = 10
        semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

        async def limited_summarize(item, index):
            async with semaphore:
                return await self._summarize_single_from_item(item, keyword, custom_requirement, index)

        # 并行生成单篇摘要（受并发限制）
        tasks = [
            limited_summarize(item, i + 1)
            for i, item in enumerate(items)
        ]
        individual_summaries = await asyncio.gather(*tasks)

        # 汇总摘要
        logger.info("正在生成综合摘要...")
        combined = "\n\n".join(individual_summaries)
        final_summary = await self._final_summary_from_items(
            combined,
            keyword,
            len(items),
            custom_requirement,
            items
        )

        return final_summary

    async def _summarize_single_from_item(
        self,
        item,
        keyword: str,
        custom_requirement: str,
        index: int
    ) -> str:
        """
        使用item对象生成单篇摘要（复用原有prompt逻辑）

        Args:
            item: Pydantic模型对象（包含title, content等）
            keyword: 用户查询
            custom_requirement: 自定义需求
            index: 文献序号

        Returns:
            单篇摘要文本
        """
        # 检查 content 是否为空
        if not item.content or item.content.strip() == "":
            logger.warning(f"文献{index} ({item.title}) 的 content 字段为空")
            return f"**文献{index}**：[该文献内容缺失，无法生成摘要]"
        
        requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""

        # 格式化文献文本
        item_text = f"""标题：{item.title}
{'作者：' + item.author if item.author else ''}
{'年份：' + item.year if item.year else ''}

内容：
{item.content}"""

        # [Updated] 使用新的教育领域专用 Prompt
        prompt = f"""# Role
你是一名专注于教育领域的政策与学术的专家。你的任务是从给定的文档片段中提取与用户查询最相关的核心情报。

# Input
- 用户查询 (Keywords): {keyword}
- 侧重方向 (Focus): {requirement_text if requirement_text else "无特定要求"}
- 文献/文件内容:
{item_text}

# Task & Logic
请首先判断【文献/文件内容】的类型（是"学术研究"还是"政策文件"），然后根据类型提取关键信息。

1. **如果是一般学术论文**: 关注教学方法、实验设计、实证数据。
2. **如果是政策/行政文件**: 关注政策目标、具体实施举措、考核指标或时间节点。

# Output Format (Strict Markdown)
请严格按照以下格式输出摘要，不要包含任何开场白：

**1. 文献类型**: [学术研究 / 政策文件 / 其他]

**2. 核心主旨 (Core Thesis)**:
- [简练概括：这篇文章试图解决教育领域的什么痛点？或者是为了响应什么国家战略？]

**3. 关键举措与方法 (Key Measures/Methods)**:
- [若为论文：提取具体的教学模式、干预手段或研究方法]
- [若为政策：提取关键的"若干意见"、"实施办法"或具体的行政指令]
- [注意：必须筛选出与【{keyword}】高度相关的部分]

**4. 结果与目标 (Outcomes/Goals)**:
- [若为论文：列出量化的教学效果、显著性差异数据 (e.g., p<0.05, 提升了15%)]
- [若为政策：列出预期的建设目标、覆盖率指标或完成时间节点 (e.g., 到2025年实现...)]
"""

        messages = [
            {"role": "system", "content": "你是一名专注于教育领域的政策与学术情报分析师。"},
            {"role": "user", "content": prompt}
        ]

        try:
            summary = await self.llm_client.chat_completion_async(
                messages=messages,
                temperature=0.3,
                max_tokens=1000
            )
            return f"**文献{index}**：\n{summary}"
        except Exception as e:
            logger.error(f"文献{index}摘要失败 ({item.title}): {e}")
            return f"**文献{index}**：摘要生成失败"

    async def _final_summary_from_items(
        self,
        combined_summaries: str,
        keyword: str,
        count: int,
        custom_requirement: str,
        items: List
    ) -> str:
        """
        基于item对象生成最终综合摘要（复用原有prompt逻辑）
        """
        requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""

        # [Updated] 使用新的教育领域聚合 Prompt
        prompt = f"""# Role
你是一名资深的教育学专家。请综合多篇文献（包括论文，政策等资料）摘要，为用户生成一份贴合查询需求的深度综合摘要。

# Input Data
- 用户查询: {keyword}
- 自定义需求: {requirement_text if requirement_text else "无特定要求"}
- 文献摘要集合:
{combined_summaries}

# Core Instruction (关键指令)
请识别文献中的两类信息：
1. **政策/行政类**：关注顶层设计、实施目标、考核指标。
2. **学术/实证类**：关注具体教学模式、数据实证、一线反馈。

# Output Format (Strict Compliance)
请严格遵守以下三段输出结构，不要修改标题，其中：

1. **综合观点**：
   - 请构建连贯的叙事逻辑。
   - 若包含政策，先概括核心要求；若包含论文，紧接着综述研究现状或实证效果。
   - 确保直接回应用户的核心查询。

2. **关键发现**：
   - 筛选最具价值的信息点。
   - **政策侧**：提炼"硬性指标"或"实施举措"。
   - **学术侧**：提炼"成效数据"或"创新模式"。
   - **强制要求**：每个要点后必须标注来源（如 [文献1]）。

3. **文献间关系**：
   - 请根据文献类型进行动态分析：
     - **若混合**：分析学术研究是否支撑了政策目标，或揭示了政策落地的难点。
     - **若全为论文**：指出研究视角是趋同（共识）还是对立（争议），或方法上的互补性。
     - **若全为政策**：分析政策的演变趋势（新旧对比）或层级关系（中央指导 vs 地方细则）。

# Style Requirements
- 保持客观、中立、专业的学术语调。采用第三人称视角的说明文体。剔除所有主观修饰词（如"令人震惊的"、"完美的"、"非常重要的"）。
- 严禁废话，直接输出干货。拒绝说教， 不要输出类似"教育工作者应该重视..."的建议，除非这是原文明确提到的结论。
- 使用 Markdown 格式。
"""

        messages = [
            {"role": "system", "content": "你是一名资深的教育情报分析师,擅长综合分析多篇文献。"},
            {"role": "user", "content": prompt}
        ]

        try:
            final = await self.llm_client.chat_completion_async(
                messages=messages,
                temperature=0.5,
                max_tokens=2000
            )

            # 构建动态标题
            title = f"「{keyword}」 - {count}篇文献的AI综合摘要"

            # 构建最终输出（与原方法相同的格式）
            output = f"# {title}\n\n"
            output += f"---\n\n"
            output += f"{final}\n\n"
            output += f"---\n\n"
            output += f"## 文献列表\n\n"
            for i, item in enumerate(items, 1):
                output += f"{i}. **{item.title}**"
                if item.author:
                    output += f" - {item.author}"
                if item.year:
                    output += f" ({item.year})"
                output += "\n"
            output += f"\n## 各文献摘要\n\n"
            output += f"{combined_summaries}\n"

            return output
        except Exception as e:
            logger.error(f"综合摘要失败: {e}")
            # 降级：只返回单篇摘要
            title = f"「{keyword}」 - {count}篇文献的摘要"
            return f"# {title}\n\n{combined_summaries}"

    async def summarize_items_with_polling(
        self,
        items: List,
        keyword: str,
        task_id: str,
        custom_requirement: str = None,
        task_store: dict = None
    ) -> str:
        """
        带轮询的摘要生成 (有序推送 + 增量返回)
        
        Args:
            items: 文献列表（Pydantic模型）
            keyword: 用户查询
            task_id: 任务ID
            custom_requirement: 自定义需求
            task_store: 任务存储字典
        """
        if not items:
            task_store[task_id]["error"] = "未提供有效的文献信息"
            task_store[task_id]["is_complete"] = True
            return
        
        total = len(items)
        logger.info(f"开始并行摘要 {total} 篇文献 (task_id={task_id})...")
        
        # 初始化任务状态
        task_store[task_id].update({
            "content": f"# 「{keyword}」- {total}篇文献的AI综合摘要\n\n---\n\n## 各文献摘要\n",
            "consumed_length": 0,
            "results": {},  # 缓冲区: {index: summary_text}
            "next_to_push": 1,  # 下一个应推送的序号
            "lock": asyncio.Lock(),
            "total_count": total,
            "current_stage": "individual",
            "is_complete": False,
            "error": None
        })
        
        # 定义单个文献的处理协程
        async def summarize_and_push(item, index):
            """单个文献的处理协程 (缓冲区 + 有序推送)"""
            try:
                # 1. 检查 content 是否为空
                if not item.content or item.content.strip() == "":
                    logger.warning(f"文献{index} ({item.title}) 的 content 字段为空")
                    summary = "[该文献内容缺失，无法生成摘要]"
                else:
                    # 2. 生成单篇摘要
                    summary = await self._summarize_single_from_item(
                        item, keyword, custom_requirement, index
                    )
                
                # 3. 进入临界区 (有序推送)
                task = task_store[task_id]
                async with task["lock"]:
                    # 存入缓冲区
                    task["results"][index] = summary
                    logger.info(f"📝 文献{index} 完成,存入缓冲区")
                    
                    # 尝试有序推送 (可能推送多个)
                    while task["next_to_push"] in task["results"]:
                        current_index = task["next_to_push"]
                        current_summary = task["results"][current_index]
                        
                        # 追加到 content (增量累加)
                        task["content"] += f"\n\n{current_summary}"
                        
                        logger.info(f"✅ 推送文献{current_index}/{total}")
                        task["next_to_push"] += 1
            
            except Exception as e:
                logger.error(f"文献{index} 处理失败: {e}")
                # 存储错误占位符
                task = task_store[task_id]
                async with task["lock"]:
                    task["results"][index] = f"**文献{index}**：摘要生成失败 ({str(e)})"
                    # 记录第一个错误（用于调试）
                    if not task.get("first_error"):
                        task["first_error"] = f"文献{index}失败: {str(e)}"
        
        # 并发执行所有单篇摘要 (带 Semaphore 限流)
        MAX_CONCURRENCY = 10
        semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
        
        async def limited_summarize(item, index):
            async with semaphore:
                await summarize_and_push(item, index)
        
        tasks = [limited_summarize(item, i+1) for i, item in enumerate(items)]
        await asyncio.gather(*tasks)
        
        logger.info("🎉 所有单篇摘要完成,开始生成综合摘要...")
        
        # 检查是否有单篇摘要失败
        task = task_store[task_id]
        if task.get("first_error"):
            logger.warning(f"部分文献摘要失败: {task['first_error']}")
        
        # ===== 阶段2: 综合摘要 =====
        try:
            task = task_store[task_id]
            task["current_stage"] = "final"

            # 生成综合摘要
            combined_summaries = "\n\n".join([
                task["results"][i] for i in range(1, total + 1)
            ])

            final_summary = await self._final_summary_from_items(
                combined_summaries, keyword, total, custom_requirement, items
            )

            # 提取综合摘要的核心部分 (去掉标题和单篇摘要)
            # final_summary 格式: # 标题\n\n---\n\n综合观点...\n\n---\n\n## 文献列表\n...\n\n## 各文献摘要\n...
            # 我们只需要中间的"综合观点"和"文献列表"部分,不要"各文献摘要"(因为已经在开头推送了)
            parts = final_summary.split("---")
            final_content_text = ""

            if len(parts) >= 3:
                # parts[0]: 标题
                # parts[1]: 综合观点+关键发现+文献间关系
                # parts[2]: 文献列表+各文献摘要
                core_summary = parts[1].strip()

                # 从 parts[2] 中分离出"文献列表"和"各文献摘要"
                last_part = parts[2].strip()
                # 查找"## 各文献摘要"的位置
                summary_section_marker = "## 各文献摘要"
                if summary_section_marker in last_part:
                    # 只保留"## 文献列表"部分
                    reference_list = last_part.split(summary_section_marker)[0].strip()
                else:
                    # 降级: 保留全部
                    reference_list = last_part

                # 构建最终内容（包含标题）
                final_content_text = f"# 「{keyword}」- {total}篇文献的AI综合摘要\n\n---\n\n{core_summary}\n\n---\n\n{reference_list}"
            else:
                # 降级: 使用完整内容
                final_content_text = final_summary

            # 将最终结果设置到 final_content（不再追加到 content）
            task["final_content"] = final_content_text
            task["is_complete"] = True
            logger.info("✅ 综合摘要完成")

            return final_content_text

        except Exception as e:
            logger.error(f"综合摘要生成失败: {e}")
            task_store[task_id]["error"] = f"综合摘要生成失败: {str(e)}"
            task_store[task_id]["is_complete"] = True
            return None

    async def summarize_items_lite_stream(
        self,
        items: List,
        keyword: str,
        custom_requirement: str = None
    ):
        """
        轻量流式版摘要生成 (SSE 格式)

        特点:
        - 动态截取: 总长度限制60000字符，超过则每篇截取到60000/篇数
        - 直接生成综合摘要 (不生成单篇)
        - SSE 流式输出
        - max_tokens=2000

        Args:
            items: 文献列表 (Pydantic模型)
            keyword: 用户查询
            custom_requirement: 自定义需求

        Yields:
            SSE 格式的文本块
        """
        if not items:
            yield 'data: {"choices": [{"delta": {"content": "❌ 未提供有效的文献信息"}}]}\n\n'
            yield 'data: [DONE]\n\n'
            return
        
        logger.info(f"[Summary-Lite] 开始生成 {len(items)} 篇文献的轻量摘要(流式)...")

        try:
            # 1. 计算动态截取限制并格式化文献
            max_length = self._calculate_content_limits(items)
            items_text = "\n\n".join([
                self._format_item_lite(item, i+1, max_length)
                for i, item in enumerate(items)
            ])

            # 2. 构建 prompt
            requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""

            prompt = f"""# Role
你是一名资深的教育学专家。请基于提供的教育论文与政策，生成一份简洁的综合摘要。

# Input Data
- 用户查询: {keyword}
- 自定义需求: {requirement_text if requirement_text else "无特定要求"}
- 文献内容（节选） ：
{items_text}

# Core Instruction
在处理数据时，请根据文献属性执行分类解析：
1. **政策端**：重点识别顶层战略、制度设计、实施目标、评价考核标准及资源配置。
2. **学术端**：重点识别理论框架、核心方法、实证结论、数据趋势及学术争鸣。

# Output Format
请严格按照以下结构输出（字数控制在 2000 字以内，4000 tokens）：

## 1. 综合观点
- **连贯叙事**：根据输入文献，构建一条从“目标定位”到“实践现状”的完整叙事链条。
- **差异化侧重**：
    - 若包含政策：阐述其宏观导向与制度要求；
    - 若包含论文：凝练当前学术界的研究共识与主流范式。
- **需求响应**：直接回应用户查询的核心意图，综合评估该主题下的现状与突破点。

## 2. 关键发现
- **高价值信息提取**：按主题维度提取信息。
- **精细化提炼**：
    - **政策端**：提取具体的“硬性指标”或“关键行动计划” [文献n]。
    - **学术端**：提取具有代表性的“成效数据”、“创新模式”或“理论局限” [文献n]。
- **强制引用**：每个核心结论后必须紧跟引用标签，如 [文献1, 文献3]。

## 3. 文献间关系
根据数据构成，执行以下分析逻辑（标题不需要呈现）：
- **政学混合型**：分析“政策目标”与“学术研究”之间的匹配度。探讨学术研究是否为政策提供了实证支持，或政策是否指引或滞后于学术前沿。
- **纯学术型**：对比分析不同研究视角（如定性 vs 定量）的互补性，或指出不同流派间的核心分歧。
- **纯政策型**：梳理政策的演变轨迹（如从试点到推广），分析政策工具的更迭与治理逻辑的演向。

**重要**: 不要在输出中添加"参考文献"或"文献列表"部分，文献列表会由系统自动添加。

# Style Requirements
1. **学术语气**：保持客观、中立，严禁使用感性词汇。
2. **零冗余**：拒绝废话（如“文献显示”、“本文认为”等），直接陈述事实。
3. **结构化呈现**：使用 Markdown 的加粗、分级标题和列表提升信息传递效率。
4. **不要在输出中添加"参考文献"部分，参考文献会由系统自动添加**
"""

            # 3. 立即在后台发起 LLM 请求（不等待）
            async def create_stream():
                return await self.llm_client.async_primary_client.chat.completions.create(
                    model=self.llm_client.primary_model,
                    messages=[
                        {"role": "system", "content": "你是一名资深的教育学专家，擅长生成简洁的综合摘要。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.5,
                    max_tokens=4000,
                    stream=True
                )

            stream_task = asyncio.create_task(create_stream())

            # 4. 同时模拟流式返回标题（立即开始，提升用户体验）
            title = f"# 「{keyword}」 - {len(items)}篇文献的AI综合摘要（简版）\n\n-----\n\n"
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
                if chunk.choices and len(chunk.choices) > 0:
                    delta = chunk.choices[0].delta
                    if delta.content:
                        sse_data = {"choices": [{"delta": {"content": delta.content}}]}
                        yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'

            # 6. 添加文献列表
            ref_text = "\n\n---\n\n## 参考文献\n\n"
            for i, item in enumerate(items, 1):
                ref_text += f"{i}. **{item.title}**"
                if item.author:
                    ref_text += f" - {item.author}"
                if item.year:
                    ref_text += f" ({item.year})"
                ref_text += "\n"
            
            sse_data = {"choices": [{"delta": {"content": ref_text}}]}
            yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'
            
            # 7. 发送结束标记
            yield 'data: [DONE]\n\n'
            
        except Exception as e:
            logger.error(f"[Summary-Lite] 轻量摘要生成失败: {e}", exc_info=True)
            error_msg = f"\n\n❌ 摘要生成失败: {str(e)}\n"
            sse_data = {"choices": [{"delta": {"content": error_msg}}]}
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
        """格式化单个文献 (轻量版,动态截取)"""
        title = item.title if hasattr(item, 'title') else '未知标题'
        content = item.content if hasattr(item, 'content') else ''
        author = item.author if hasattr(item, 'author') else ''
        year = item.year if hasattr(item, 'year') else ''

        # 动态截取
        if max_length and len(content) > max_length:
            content = content[:max_length] + "..."

        formatted = f"**文献{index}: {title}**\n"
        if author:
            formatted += f"作者: {author}\n"
        if year:
            formatted += f"年份: {year}\n"
        formatted += f"\n内容:\n{content}"

        return formatted

