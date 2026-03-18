#!/usr/bin/env python3
"""
AI写作功能
生成学术写作素材,包括引言、文献综述、研究启示
"""
import asyncio
import json
import logging
from typing import List

from .llm_client import LLMClient

logger = logging.getLogger(__name__)


class AIWritingService:
    """AI写作服务"""

    def __init__(self):
        """初始化AI写作服务"""
        self.llm_client = LLMClient()

    async def generate_writing_lite_stream(
        self,
        items: List,
        keyword: str,
        custom_requirement: str = None
    ):
        """
        轻量流式版写作素材生成 (SSE 格式)

        特点:
        - 每篇文献截断前 10000 字
        - 单次 LLM 调用
        - SSE 流式输出
        - 生成三段式写作素材（引言、文献综述、研究启示）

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

        logger.info(f"[Writing-Lite] 开始生成 {len(items)} 篇文献的写作素材(流式)...")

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
你是一名资深的教育学学术写作专家。你的任务是基于提供的文献素材（教育政策/学术论文），为用户生成高水准、可直接用于学术论文的写作素材。

# Input Data
- **研究主题**: {keyword}
- **用户特定要求**: {requirement_text if requirement_text else "无特定要求"}
- **文献内容**:
{items_text}

# Task Execution Logic
1. **优先级判定**：
   - **若用户有特定要求**：请直接响应其需求，灵活组织内容结构。无需拘泥于下方预设的三个标题，但须保持同等的学术深度和写作规范。
   - **若用户无特定要求**：请作为默认方案，严格按照以下三个部分生成素材。

---

# Default Framework (当无特定要求时参考)

## 1. 引言（500-800字）
- **逻辑路径**：从宏观背景（政策导向/时代需求）过渡到具体问题，论证研究的必要性。
- **写作重心**：构建“政策-理论-实践”的张力，精准提出核心研究问题。

## 2. 研究意义（200-300字）
- **价值挖掘**：总结现有研究/政策的贡献 [文献n]，并敏锐识别其在理论完善、技术应用或政策落地中的缺口（Gap）。
- **定位**：明确本素材如何通过新的视角或证据链来弥补上述不足。

## 3. 研究启示（300-500字）
- **多维转化**：将文献发现转化为对教育治理（政策维度）或教学创新（学术维度）的具体路径建议。
- **前瞻预测**：指出该领域未来的学术演进方向或政策调整趋势。

---

# Style & Constraints
1. **学术质感**：使用严谨的学术转承词（如“有鉴于此”、“进而言之”、“基于上述逻辑”），确保语段连贯，消除 AI 痕迹。
2. **强制引用**：所有关键观点、政策指标、实验数据必须在文中标注来源，格式为 [文献n]。
3. **高密度输出**：严禁废话，保持客观中立的第三人称叙述。
4. **Markdown 格式**：内容以标准学术段落呈现，方便用户直接复制。
5. **不要在输出中添加"参考文献"部分，参考文献会由系统自动添加**。
6. **字数约束**：总字数控制在 2000 字以内。"""

            # 3. 立即在后台发起 LLM 请求（不等待）
            async def create_stream():
                return await self.llm_client.async_primary_client.chat.completions.create(
                    model=self.llm_client.primary_model,
                    messages=[
                        {"role": "system", "content": "你是一个专业的学术写作助手，擅长生成高质量的学术写作素材。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.7,
                    max_tokens=4000,
                    stream=True
                )

            stream_task = asyncio.create_task(create_stream())

            # 4. 同时模拟流式返回标题（立即开始，提升用户体验）
            title = f"# 「{keyword}」 - 基于{len(items)}篇文献的AI写作素材（简版）\n\n-----\n\n"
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

            # 7. 添加文献列表
            ref_text = "\n\n---\n\n## 参考文献\n\n"
            for i, item in enumerate(items, 1):
                ref_text += f"{i}. **{item.title}**"
                if item.author:
                    ref_text += f" - {item.author}"
                if item.year:
                    ref_text += f" ({item.year})"
                ref_text += "\n"

            ref_text += f"\n*本写作素材基于{len(items)}篇文献生成，请根据实际需要调整和完善*\n"

            sse_data = {"choices": [{"delta": {"content": ref_text}}]}
            yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'

            # 7. 发送结束标记
            yield 'data: [DONE]\n\n'

        except Exception as e:
            logger.error(f"[Writing-Lite] 轻量写作生成失败: {e}", exc_info=True)
            error_msg = f"\n\n❌ 写作素材生成失败: {str(e)}\n"
            sse_data = {"choices": [{"delta": {"content": error_msg}}]}
            yield f'data: {json.dumps(sse_data, ensure_ascii=False)}\n\n'
            yield 'data: [DONE]\n\n'

    # async def generate_writing_deep_with_polling(
    #     self,
    #     items: List,
    #     keyword: str,
    #     custom_requirement: str = None,
    #     task_id: str = None,
    #     task_store: dict = None
    # ) -> str:
    #     """
    #     深度轮询版写作素材生成
    #
    #     特点:
    #     - 分段生成（引言 → 文献综述 → 研究启示）
    #     - 每段独立调用LLM
    #     - 更高质量
    #
    #     Args:
    #         items: 文献列表
    #         keyword: 用户查询
    #         custom_requirement: 自定义需求
    #         task_id: 任务ID
    #         task_store: 任务存储
    #
    #     Returns:
    #         完整的写作素材
    #     """
    #     if not items:
    #         return "❌ 未提供有效的文献信息"
    #
    #     logger.info(f"[Writing-Deep] 开始生成 {len(items)} 篇文献的深度写作素材...")
    #
    #     try:
    #         # 格式化文献（完整内容）
    #         items_text = "\n\n".join([
    #             self._format_item_full(item, i+1)
    #             for i, item in enumerate(items)
    #         ])
    #
    #         requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""
    #
    #         # 初始化输出
    #         title = f"# 「{keyword}」 - 基于{len(items)}篇文献的AI写作素材（深度版）\n\n---\n\n"
    #         task_store[task_id]["content"] = title
    #
    #         # 阶段1: 生成引言段落
    #         logger.info("[Writing-Deep] 阶段1: 生成引言段落...")
    #         intro_prompt = f"""你是一个专业的学术写作助手。请基于以下文献,生成学术论文的引言段落。
    #
    # 用户查询：{keyword}{requirement_text}
    #
    # 文献内容：
    # {items_text}
    #
    # 请生成引言段落（150-200字）:
    # - 研究背景和意义
    # - 问题的提出
    # - 研究的必要性
    # - 语言规范,逻辑清晰
    #
    # 要求：
    # - 可直接用于学术论文
    # - 保持客观和学术性
    # - 使用Markdown格式"""
    #
    #         intro = await self.llm_client.chat_completion_async(
    #             messages=[
    #                 {"role": "system", "content": "你是一个专业的学术写作助手。"},
    #                 {"role": "user", "content": intro_prompt}
    #             ],
    #             temperature=0.7,
    #             max_tokens=800
    #         )
    #
    #         task_store[task_id]["content"] += f"## 1. 引言段落\n\n{intro}\n\n"
    #
    #         # 阶段2: 生成文献综述段落
    #         logger.info("[Writing-Deep] 阶段2: 生成文献综述段落...")
    #         review_prompt = f"""你是一个专业的学术写作助手。请基于以下文献,生成学术论文的文献综述段落。
    #
    # 用户查询：{keyword}{requirement_text}
    #
    # 文献内容：
    # {items_text}
    #
    # 请生成文献综述段落（300-400字）:
    # - 相关研究回顾
    # - 现有研究的贡献和不足
    # - 本研究的切入点
    # - 适当引用文献编号（如 [文献1]）
    #
    # 要求：
    # - 可直接用于学术论文
    # - 保持客观和学术性
    # - 使用Markdown格式"""
    #
    #         review = await self.llm_client.chat_completion_async(
    #             messages=[
    #                 {"role": "system", "content": "你是一个专业的学术写作助手。"},
    #                 {"role": "user", "content": review_prompt}
    #             ],
    #             temperature=0.7,
    #             max_tokens=1200
    #         )
    #
    #         task_store[task_id]["content"] += f"## 2. 文献综述段落\n\n{review}\n\n"
    #
    #         # 阶段3: 生成研究启示段落
    #         logger.info("[Writing-Deep] 阶段3: 生成研究启示段落...")
    #         insight_prompt = f"""你是一个专业的学术写作助手。请基于以下文献,生成学术论文的研究启示段落。
    #
    # 用户查询：{keyword}{requirement_text}
    #
    # 文献内容：
    # {items_text}
    #
    # 请生成研究启示段落（150-200字）:
    # - 基于文献的研究启示
    # - 对实践的指导意义
    # - 未来研究方向
    #
    # 要求：
    # - 可直接用于学术论文
    # - 保持客观和学术性
    # - 使用Markdown格式"""
    #
    #         insight = await self.llm_client.chat_completion_async(
    #             messages=[
    #                 {"role": "system", "content": "你是一个专业的学术写作助手。"},
    #                 {"role": "user", "content": insight_prompt}
    #             ],
    #             temperature=0.7,
    #             max_tokens=800
    #         )
    #
    #         task_store[task_id]["content"] += f"## 3. 研究启示段落\n\n{insight}\n\n"
    #
    #         # 添加文献列表
    #         ref_text = "---\n\n## 参考文献\n\n"
    #         for i, item in enumerate(items, 1):
    #             ref_text += f"{i}. **{item.title}**"
    #             if item.author:
    #                 ref_text += f" - {item.author}"
    #             if item.year:
    #                 ref_text += f" ({item.year})"
    #             ref_text += "\n"
    #
    #         ref_text += f"\n*本写作素材基于{len(items)}篇文献生成,请根据实际需要调整和完善*\n"
    #
    #         task_store[task_id]["content"] += ref_text
    #
    #         logger.info("[Writing-Deep] 深度写作素材生成完成")
    #         return task_store[task_id]["content"]
    #
    #     except Exception as e:
    #         logger.error(f"[Writing-Deep] 深度写作生成失败: {e}", exc_info=True)
    #         raise

    async def generate_writing_deep_v2(
        self,
        items: List,
        keyword: str,
        custom_requirement: str = None,
        task_id: str = None,
        task_store: dict = None
    ) -> str:
        """
        深度轮询版写作素材生成 V2（两阶段并行架构）

        特点:
        - 阶段1: 并行提取每篇文献的写作素材
        - 阶段2: 汇总生成综合写作材料
        - 支持有序推送和增量返回
        - 文献来源可追溯

        Args:
            items: 文献列表
            keyword: 用户查询
            custom_requirement: 自定义需求
            task_id: 任务ID
            task_store: 任务存储

        Returns:
            完整的写作素材
        """
        if not items:
            task_store[task_id]["error"] = "未提供有效的文献信息"
            task_store[task_id]["is_complete"] = True
            return

        total = len(items)
        logger.info(f"[Writing-Deep-V2] 开始生成 {total} 篇文献的深度写作素材...")

        # 初始化任务状态
        task_store[task_id].update({
            "content": f"# 「{keyword}」- 基于{total}篇文献的AI写作素材（深度版）\n\n---\n\n## 各文献写作素材\n",
            "consumed_length": 0,
            "results": {},  # 缓冲区: {index: materials_text}
            "next_to_push": 1,  # 下一个应推送的序号
            "lock": asyncio.Lock(),
            "total_count": total,
            "current_stage": "individual",
            "is_complete": False,
            "error": None
        })

        # 定义单个文献的处理协程
        async def extract_and_push(item, index):
            """单个文献的处理协程（缓冲区 + 有序推送）"""
            try:
                # 1. 检查 content 是否为空
                if not item.content or item.content.strip() == "":
                    logger.warning(f"文献{index} ({item.title}) 的 content 字段为空")
                    materials = f"**文献{index}**：[该文献内容缺失，无法提取素材]"
                else:
                    # 2. 提取单篇素材
                    materials = await self._extract_writing_materials_from_single_item(
                        item, keyword, custom_requirement, index
                    )

                # 3. 进入临界区（有序推送）
                task = task_store[task_id]
                async with task["lock"]:
                    # 存入缓冲区
                    task["results"][index] = materials
                    logger.info(f"📝 文献{index} 素材提取完成，存入缓冲区")

                    # 尝试有序推送（可能推送多个）
                    while task["next_to_push"] in task["results"]:
                        current_index = task["next_to_push"]
                        current_materials = task["results"][current_index]

                        # 追加到 content（增量累加）
                        task["content"] += f"\n\n{current_materials}\n\n---\n"

                        logger.info(f"✅ 推送文献{current_index}/{total}")
                        task["next_to_push"] += 1

            except Exception as e:
                logger.error(f"文献{index} 素材提取失败: {e}")
                # 存储错误占位符
                task = task_store[task_id]
                async with task["lock"]:
                    task["results"][index] = f"**文献{index}**：素材提取失败 ({str(e)})"
                    # 记录第一个错误（用于调试）
                    if not task.get("first_error"):
                        task["first_error"] = f"文献{index}失败: {str(e)}"

        # 并发执行所有单篇提取（带 Semaphore 限流）
        MAX_CONCURRENCY = 10
        semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

        async def limited_extract(item, index):
            async with semaphore:
                await extract_and_push(item, index)

        tasks = [limited_extract(item, i+1) for i, item in enumerate(items)]
        await asyncio.gather(*tasks)

        logger.info("🎉 所有单篇素材提取完成，开始生成综合写作材料...")

        # 检查是否有单篇素材提取失败
        task = task_store[task_id]
        if task.get("first_error"):
            logger.warning(f"部分文献素材提取失败: {task['first_error']}")

        # ===== 阶段2: 综合生成 =====
        task_store[task_id]["current_stage"] = "synthesis"

        try:
            # 收集所有素材
            all_materials = "\n\n".join([
                task_store[task_id]["results"][i]
                for i in range(1, total + 1)
            ])

            # 生成综合写作材料
            synthesis = await self._synthesize_writing_materials(
                all_materials, keyword, custom_requirement, total
            )

            # 添加参考文献列表
            ref_text = "---\n\n## 参考文献\n\n"
            for i, item in enumerate(items, 1):
                ref_text += f"{i}. **{item.title}**"
                if item.author:
                    ref_text += f" - {item.author}"
                if item.year:
                    ref_text += f" ({item.year})"
                ref_text += "\n"

            ref_text += f"\n*本写作素材基于{total}篇文献生成，请根据实际需要调整和完善*\n"

            # 将最终结果设置到 final_content（不再覆盖 content）
            final_result = f"# 「{keyword}」- 基于{total}篇文献的AI写作素材（深度版）\n\n---\n\n## 综合写作材料\n\n{synthesis}\n\n{ref_text}"
            task_store[task_id]["final_content"] = final_result
            task_store[task_id]["is_complete"] = True

            logger.info("[Writing-Deep-V2] 深度写作素材生成完成")
            return final_result

        except Exception as e:
            logger.error(f"[Writing-Deep-V2] 综合写作材料生成失败: {e}", exc_info=True)
            task_store[task_id]["error"] = f"综合生成失败: {str(e)}"
            task_store[task_id]["is_complete"] = True
            raise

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

    def _format_item_full(self, item, index: int) -> str:
        """格式化单个文献 (深度版,使用完整内容)"""
        title = item.title if hasattr(item, 'title') else '未知标题'
        content = item.content if hasattr(item, 'content') else ''
        author = item.author if hasattr(item, 'author') else ''
        year = item.year if hasattr(item, 'year') else ''

        formatted = f"**文献{index}: {title}**\n"
        if author:
            formatted += f"作者: {author}\n"
        if year:
            formatted += f"年份: {year}\n"
        formatted += f"\n内容:\n{content}"

        return formatted

    async def _extract_writing_materials_from_single_item(
        self,
        item,
        keyword: str,
        custom_requirement: str,
        index: int
    ) -> str:
        """
        从单篇文献中提取三类写作素材

        Args:
            item: Pydantic模型对象（包含title, content等）
            keyword: 用户查询
            custom_requirement: 自定义需求
            index: 文献序号

        Returns:
            单篇文献的写作素材文本
        """
        # 检查 content 是否为空
        if not item.content or item.content.strip() == "":
            logger.warning(f"文献{index} ({item.title}) 的 content 字段为空")
            return f"**文献{index}**：[该文献内容缺失，无法提取素材]"

        requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""

        # 格式化文献文本
        item_text = f"""标题：{item.title}
{'作者：' + item.author if item.author else ''}
{'年份：' + item.year if item.year else ''}

内容：
{item.content}"""

        prompt = f"""你是一个专业的学术写作助手。请从以下文献中提取可用于学术论文写作的原始素材。

用户查询：{keyword}{requirement_text}

文献内容：
{item_text}

请按以下格式提取写作素材：

### 引言素材
- 提取可用于引言的内容：研究背景、问题陈述、研究必要性
- 保持原文的关键信息和数据

### 文献综述素材
- 提取可用于文献综述的内容：研究方法、核心发现、理论框架、实验设计
- 注意提取具体的研究结论和数据

### 研究启示素材
- 提取可用于研究启示的内容：实践意义、政策建议、未来研究方向
- 关注对实践的指导价值

要求：
- 提取的素材应保持原文的准确性
- 每类素材2-4个要点
- 使用Markdown格式
- 不要添加评论，只提取原文信息"""

        messages = [
            {"role": "system", "content": "你是一个专业的学术写作助手。"},
            {"role": "user", "content": prompt}
        ]

        try:
            materials = await self.llm_client.chat_completion_async(
                messages=messages,
                temperature=0.3,
                max_tokens=1200
            )
            return f"**文献{index}**：\n\n{materials}"
        except Exception as e:
            logger.error(f"文献{index} 素材提取失败: {e}")
            return f"**文献{index}**：素材提取失败 ({str(e)})"

    async def _synthesize_writing_materials(
        self,
        all_materials: str,
        keyword: str,
        custom_requirement: str,
        total_count: int
    ) -> str:
        """
        汇总所有单篇素材，生成综合写作材料

        Args:
            all_materials: 所有单篇素材的拼接文本
            keyword: 用户查询
            custom_requirement: 自定义需求
            total_count: 文献总数

        Returns:
            综合写作材料
        """
        requirement_text = f"\n自定义需求：{custom_requirement}" if custom_requirement else ""

        prompt = f"""# Role
你是一名资深的教育学学术写作专家。你的任务是基于提供的文献素材（教育政策/学术论文），为用户生成高水准、可直接用于学术论文的写作素材。

# Input Data
- **研究主题**: {keyword}
- **用户特定要求**: {requirement_text if requirement_text else "无特定要求"}
- **各文献的写作素材**:
{all_materials}

# Task Execution Logic
1. **优先级判定**：
   - **若用户有特定要求**：请直接响应其需求，灵活组织内容结构。无需拘泥于下方预设的三个标题，但须保持同等的学术深度和写作规范。
   - **若用户无特定要求**：请作为默认方案，严格按照以下三个部分生成素材。

---

# Default Framework (当无特定要求时参考)

## 1. 引言（500-800字）
- **逻辑路径**：从宏观背景（政策导向/时代需求）过渡到具体问题，论证研究的必要性。
- **写作重心**：构建"政策-理论-实践"的张力，精准提出核心研究问题。

## 2. 研究意义（200-300字）
- **价值挖掘**：总结现有研究/政策的贡献 [文献n]，并敏锐识别其在理论完善、技术应用或政策落地中的缺口（Gap）。
- **定位**：明确本素材如何通过新的视角或证据链来弥补上述不足。

## 3. 研究启示（300-500字）
- **多维转化**：将文献发现转化为对教育治理（政策维度）或教学创新（学术维度）的具体路径建议。
- **前瞻预测**：指出该领域未来的学术演进方向或政策调整趋势。

---

# Style Requirements
1. **学术语气**：保持客观、中立，严禁使用感性词汇。
2. **零冗余**：拒绝废话（如"文献显示"、"本文认为"等），直接陈述事实。
3. **结构化呈现**：使用 Markdown 的加粗、分级标题和列表提升信息传递效率。
4. **强制引用**：每个核心结论后必须紧跟引用标签，如 [文献1, 文献3]。
5. **不要在输出中添加"参考文献"部分，参考文献会由系统自动添加**"""

        messages = [
            {"role": "system", "content": "你是一个专业的学术写作助手。"},
            {"role": "user", "content": prompt}
        ]

        try:
            synthesis = await self.llm_client.chat_completion_async(
                messages=messages,
                temperature=0.7,
                max_tokens=2000
            )
            return synthesis
        except Exception as e:
            logger.error(f"综合写作材料生成失败: {e}")
            raise
