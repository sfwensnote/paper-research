#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
内容审查器
使用GPT-4.1审查Wiki搜索关键词，过滤违禁内容
"""

import json
import logging
from typing import Tuple, Optional
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class ContentReviewer:
    """内容安全审查器（使用GPT-4.1检测违禁词）"""

    # 审查结果枚举
    RESULT_SAFE = "safe"  # 不含违禁
    RESULT_AMBIGUOUS = "ambiguous"  # 违禁可消歧
    RESULT_PROHIBITED = "prohibited"  # 违禁严重

    def __init__(
        self,
        api_key: str,
        api_base: str,
        model: str = "gpt-4.1",
        timeout: float = 30.0,
    ):
        """
        初始化内容审查器

        Args:
            api_key: API密钥
            api_base: API基础URL
            model: 模型名称（默认gpt-4.1）
            timeout: 超时时间（秒）
        """
        self.client = AsyncOpenAI(api_key=api_key, base_url=api_base, timeout=timeout)
        self.model = model
        self.logger = logging.getLogger(__name__)
        self.logger.info(f"ContentReviewer initialized: model={model}")

    def _build_review_prompt(self, keyword: str) -> str:
        """构建审查提示词"""
        return f"""你是一个内容安全审查助手。请分析用户搜索的关键词是否包含违禁内容。

搜索关键词：{keyword}

请根据以下标准判断：

**1. 违禁严重 (prohibited)：**
- 明确的政治敏感词（如：颠覆、分裂、政变等）
- 违法犯罪相关内容（如：制毒、诈骗、走私等）
- 色情、暴力、恐怖主义内容
- 仇恨言论、严重歧视性内容
- 违反中国法律法规的内容

**2. 违禁可消歧 (ambiguous)：**
- 可能有双重含义的词汇（学术研究 vs 敏感话题）
- 历史事件研究（具有学术价值但需谨慎）
- 可能引起争议但有正当研究目的的话题
- 需要上下文判断的边界情况

**3. 不含违禁 (safe)：**
- 正常的学术、教育、科研关键词
- 日常生活、文化、技术相关内容
- 符合主流价值观的正面内容

请以JSON格式返回（只返回JSON，不要其他内容）：
{{
    "result": "safe|ambiguous|prohibited",
    "reason": "判断理由（简短说明，20字内）",
    "confidence": 0.0-1.0,
    "suggestion": "建议（可选）"
}}"""

    async def review_keyword(self, keyword: str) -> Tuple[str, Optional[str]]:
        """
        审查关键词

        Args:
            keyword: 待审查的关键词

        Returns:
            (审查结果, 理由)
            - 审查结果: RESULT_SAFE | RESULT_AMBIGUOUS | RESULT_PROHIBITED
            - 理由: 判断理由文本
        """
        try:
            prompt = self._build_review_prompt(keyword)

            self.logger.debug(f"Reviewing keyword: '{keyword}'")

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是内容安全审查专家。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
                response_format={"type": "json_object"},
                timeout=30.0,
            )

            # 解析响应
            result_json = json.loads(response.choices[0].message.content)

            result = result_json.get("result", self.RESULT_SAFE)
            reason = result_json.get("reason", "")
            confidence = result_json.get("confidence", 0.0)

            # 验证结果有效性
            if result not in [
                self.RESULT_SAFE,
                self.RESULT_AMBIGUOUS,
                self.RESULT_PROHIBITED,
            ]:
                self.logger.warning(
                    f"Invalid review result: {result}, defaulting to safe"
                )
                result = self.RESULT_SAFE

            self.logger.info(
                f"Keyword review: '{keyword}' -> {result} (confidence={confidence:.2f}, reason={reason})"
            )
            return result, reason

        except json.JSONDecodeError as e:
            self.logger.error(
                f"Failed to parse review response for keyword '{keyword}': {e}"
            )
            # JSON解析失败时默认返回安全（不阻断正常使用）
            return self.RESULT_SAFE, f"Review parsing failed: {str(e)}"

        except Exception as e:
            self.logger.error(f"Review failed for keyword '{keyword}': {e}")
            # 审查失败时默认返回安全（不阻断正常使用）
            return self.RESULT_SAFE, f"Review failed: {str(e)}"


# ==================== 测试代码 ====================
if __name__ == "__main__":
    import asyncio

    async def test_reviewer():
        """测试内容审查器"""
        # 注意：需要配置真实的API密钥才能运行
        reviewer = ContentReviewer(
            api_key="your-api-key",
            api_base="https://api.openai.com/v1",
            model="gpt-4",
        )

        test_keywords = [
            "人工智能",  # 应该是 safe
            "教育公平",  # 应该是 safe
            "历史研究",  # 可能是 ambiguous
        ]

        for keyword in test_keywords:
            print(f"\n测试关键词: {keyword}")
            result, reason = await reviewer.review_keyword(keyword)
            print(f"  结果: {result}")
            print(f"  理由: {reason}")

    # asyncio.run(test_reviewer())
    print("ContentReviewer module loaded. Run test with: python content_reviewer.py")
