#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
工具配置文件（统一版本）
采用Anthropic扁平格式作为统一标准
"""

# ==================== ES 工具定义 ====================

# 论文检索工具
SEARCH_PAPERS_TOOL = {
    "name": "search_papers",
    "description": "Search academic papers in Elasticsearch. Returns relevant papers with title, abstract, author, and other metadata.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords for academic papers"
            },
            "size": {
                "type": "integer",
                "description": "Number of results to return (default: 10, max: 50)",
                "default": 10
            },
            "sort_by": {
                "type": "string",
                "description": "Sort method: relevance, year_desc, year_asc, citation_desc (default: relevance)",
                "default": "relevance"
            }
        },
        "required": ["query"]
    }
}

# 政策检索工具
SEARCH_POLICIES_TOOL = {
    "name": "search_policies",
    "description": "Search government policies in Elasticsearch. Returns relevant policies with title, content summary, and metadata.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords for government policies"
            },
            "size": {
                "type": "integer",
                "description": "Number of results to return (default: 10, max: 50)",
                "default": 10
            }
        },
        "required": ["query"]
    }
}

# 获取论文完整内容工具
GET_PAPER_CONTENT_TOOL = {
    "name": "get_paper_content",
    "description": "Get the full content of a specific paper by its exact title. Use this after search_papers to get complete paper text for detailed analysis.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Exact title of the paper to retrieve"
            }
        },
        "required": ["title"]
    }
}

# 获取政策完整内容工具
GET_POLICY_CONTENT_TOOL = {
    "name": "get_policy_content",
    "description": "Get the full content of a specific policy by its exact title. Use this after search_policies to get complete policy text for detailed analysis.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Exact title of the policy to retrieve"
            }
        },
        "required": ["title"]
    }
}

# ==================== Wiki 工具定义 ====================

# Wikipedia 搜索工具
WIKIPEDIA_SEARCH_TOOL = {
    "name": "wikipedia_search",
    "description": "Search Wikipedia for keywords and return top results with title, snippet, and page info.",
    "input_schema": {
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "Search keyword for Wikipedia"
            },
            "limit": {
                "type": "integer",
                "description": "Number of results to return (default: 10)",
                "default": 10
            },
            "lang": {
                "type": "string",
                "description": "Language code (default: 'zh' for Chinese, can use 'en' for English)",
                "default": "zh"
            }
        },
        "required": ["keyword"]
    }
}

# Wikisource 搜索工具
WIKISOURCE_SEARCH_TOOL = {
    "name": "wikisource_search",
    "description": "Search Wikisource for keywords and return top results with title and snippet.",
    "input_schema": {
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "Search keyword for Wikisource"
            },
            "limit": {
                "type": "integer",
                "description": "Number of results to return (default: 10)",
                "default": 10
            },
            "lang": {
                "type": "string",
                "description": "Language code (default: 'zh' for Chinese, can use 'en' for English)",
                "default": "zh"
            }
        },
        "required": ["keyword"]
    }
}

# Wikinews 搜索工具
WIKINEWS_SEARCH_TOOL = {
    "name": "wikinews_search",
    "description": "Search Wikinews for keywords and return top results with title and snippet.",
    "input_schema": {
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "Search keyword for Wikinews"
            },
            "limit": {
                "type": "integer",
                "description": "Number of results to return (default: 10)",
                "default": 10
            },
            "lang": {
                "type": "string",
                "description": "Language code (default: 'zh' for Chinese, can use 'en' for English)",
                "default": "zh"
            }
        },
        "required": ["keyword"]
    }
}

# ==================== Web 工具定义 ====================

# Web 搜索工具
WEB_SEARCH_TOOL = {
    "name": "web_search",
    "description": "Performs batched web searches: supply an array 'query'; the tool retrieves the top 10 results for each query in one call.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Array of query strings. Include multiple complementary search queries in a single call."
            }
        },
        "required": ["query"]
    }
}

# 网页访问工具
VISIT_TOOL = {
    "name": "visit",
    "description": "Visit webpage(s) and return markdown content. Supports single URL or multiple URLs.",
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {
                "type": ["string", "array"],
                "items": {"type": "string"},
                "description": "Single URL or array of URLs to visit"
            }
        },
        "required": ["url"]
    }
}

# 带摘要的网页访问工具
VISIT_WITH_SUMMARY_TOOL = {
    "name": "visit_with_summary",
    "description": "Visit webpage(s) and return summarized content based on the goal. Uses LLM to extract relevant information.",
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {
                "type": ["string", "array"],
                "items": {"type": "string"},
                "description": "Single URL or array of URLs to visit"
            },
            "goal": {
                "type": "string",
                "description": "The goal/purpose of visiting the webpage(s)"
            },
            "language": {
                "type": "string",
                "description": "Language for summary: 'en' or 'zh' (default: 'en')",
                "default": "en"
            }
        },
        "required": ["url", "goal"]
    }
}

# ==================== 工具列表 ====================

# 基础工具（ES + Wiki）
BASIC_TOOLS = [
    SEARCH_PAPERS_TOOL,
    SEARCH_POLICIES_TOOL,
    GET_PAPER_CONTENT_TOOL,
    GET_POLICY_CONTENT_TOOL,
    WIKIPEDIA_SEARCH_TOOL,
    WIKISOURCE_SEARCH_TOOL,
    WIKINEWS_SEARCH_TOOL,
]

# Web 工具（需要 API Key）
WEB_TOOLS = [
    WEB_SEARCH_TOOL,
    VISIT_TOOL,
    VISIT_WITH_SUMMARY_TOOL,
]

# 所有工具
ALL_TOOLS = BASIC_TOOLS + WEB_TOOLS
