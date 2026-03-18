#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
工具配置文件
包含所有可用工具的定义
"""

# ==================== ES 工具定义 ====================

# 论文检索工具
SEARCH_PAPERS_TOOL = {
    "type": "function",
    "function": {
        "name": "search_papers",
        "description": "Search academic papers in Elasticsearch. Returns relevant papers with title, abstract, author, and other metadata.",
        "parameters": {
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
}

# 政策检索工具
SEARCH_POLICIES_TOOL = {
    "type": "function",
    "function": {
        "name": "search_policies",
        "description": "Search government policies in Elasticsearch. Returns relevant policies with title, content summary, and metadata.",
        "parameters": {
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
}

# 获取论文完整内容工具
GET_PAPER_CONTENT_TOOL = {
    "type": "function",
    "function": {
        "name": "get_paper_content",
        "description": "Get the full content of a specific paper by its exact title. Use this after search_papers to get complete paper text for detailed analysis.",
        "parameters": {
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
}

# 获取政策完整内容工具
GET_POLICY_CONTENT_TOOL = {
    "type": "function",
    "function": {
        "name": "get_policy_content",
        "description": "Get the full content of a specific policy by its exact title. Use this after search_policies to get complete policy text for detailed analysis.",
        "parameters": {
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
}

# ==================== Wiki 工具定义（暂时注释）====================

# # Wikipedia 搜索工具
# WIKIPEDIA_SEARCH_TOOL = {
#     "type": "function",
#     "function": {
#         "name": "wikipedia_search",
#         "description": "Search Wikipedia for keywords and return top results with title, snippet, and page info.",
#         "parameters": {
#             "type": "object",
#             "properties": {
#                 "keyword": {
#                     "type": "string",
#                     "description": "Search keyword for Wikipedia"
#                 },
#                 "limit": {
#                     "type": "integer",
#                     "description": "Number of results to return (default: 10)",
#                     "default": 10
#                 },
#                 "lang": {
#                     "type": "string",
#                     "description": "Language code (default: 'zh' for Chinese, can use 'en' for English)",
#                     "default": "zh"
#                 }
#             },
#             "required": ["keyword"]
#         }
#     }
# }

# # Wikisource 搜索工具
# WIKISOURCE_SEARCH_TOOL = {
#     "type": "function",
#     "function": {
#         "name": "wikisource_search",
#         "description": "Search Wikisource for keywords and return top results with title and snippet.",
#         "parameters": {
#             "type": "object",
#             "properties": {
#                 "keyword": {
#                     "type": "string",
#                     "description": "Search keyword for Wikisource"
#                 },
#                 "limit": {
#                     "type": "integer",
#                     "description": "Number of results to return (default: 10)",
#                     "default": 10
#                 },
#                 "lang": {
#                     "type": "string",
#                     "description": "Language code (default: 'zh' for Chinese, can use 'en' for English)",
#                     "default": "zh"
#                 }
#             },
#             "required": ["keyword"]
#         }
#     }
# }

# # Wikinews 搜索工具
# WIKINEWS_SEARCH_TOOL = {
#     "type": "function",
#     "function": {
#         "name": "wikinews_search",
#         "description": "Search Wikinews for keywords and return top results with title and snippet.",
#         "parameters": {
#             "type": "object",
#             "properties": {
#                 "keyword": {
#                     "type": "string",
#                     "description": "Search keyword for Wikinews"
#                 },
#                 "limit": {
#                     "type": "integer",
#                     "description": "Number of results to return (default: 10)",
#                     "default": 10
#                 },
#                 "lang": {
#                     "type": "string",
#                     "description": "Language code (default: 'zh' for Chinese, can use 'en' for English)",
#                     "default": "zh"
#                 }
#             },
#             "required": ["keyword"]
#         }
#     }
# }


# ==================== 工具列表 ====================

# 基础工具（仅ES，Wiki工具已注释）
BASIC_TOOLS = [
    SEARCH_PAPERS_TOOL,
    SEARCH_POLICIES_TOOL,
    GET_PAPER_CONTENT_TOOL,
    GET_POLICY_CONTENT_TOOL,
    # Wiki工具暂时注释
    # WIKIPEDIA_SEARCH_TOOL,
    # WIKISOURCE_SEARCH_TOOL,
    # WIKINEWS_SEARCH_TOOL,
]
