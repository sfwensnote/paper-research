"""
Elasticsearch 检索工具集
包括论文检索和政策检索功能
"""
import logging
import os
import warnings
import yaml
from typing import Union, Dict, List, Optional, Set

from elasticsearch import Elasticsearch
from qwen_agent.tools.base import BaseTool, register_tool

# 忽略 SSL 警告
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

logger = logging.getLogger(__name__)

# 加载配置文件
def load_es_config():
    """从config.yaml加载ES配置"""
    # 查找配置文件路径（向上查找到项目根目录）
    current_dir = os.path.dirname(os.path.abspath(__file__))
    parent_dir = os.path.dirname(current_dir)  # 回到backend目录
    config_path = os.path.join(parent_dir, "config.yaml")

    if not os.path.exists(config_path):
        logger.warning(f"Config file not found at {config_path}, using default values")
        return {
            "host": "127.0.0.1",
            "port": 9200,
            "user": "elastic",
            "password": "XXXX",
            "use_ssl": False,
            "verify_certs": False,
            "index_papers": "papers_clean",
            "index_policies": "policies_clean",
        }

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return config.get("elasticsearch", {})

# 加载ES配置
ES_CONFIG_DATA = load_es_config()

# 从配置中提取ES连接参数
ES_HOST = ES_CONFIG_DATA.get("host", "127.0.0.1")
ES_PORT = ES_CONFIG_DATA.get("port", 9200)
ES_USER = ES_CONFIG_DATA.get("user", "elastic")
ES_PASSWORD = ES_CONFIG_DATA.get("password", "XXXX")
ES_USE_SSL = ES_CONFIG_DATA.get("use_ssl", False)
ES_VERIFY_CERTS = ES_CONFIG_DATA.get("verify_certs", False)

# 索引名称
ES_INDEX_PAPERS = ES_CONFIG_DATA.get("index_papers", "papers_clean")
ES_INDEX_POLICIES = ES_CONFIG_DATA.get("index_policies", "policies_clean")

# ES 连接配置
ES_CONFIG = {
    "hosts": [{"host": ES_HOST, "port": ES_PORT, "scheme": "https" if ES_USE_SSL else "http"}],
    "basic_auth": (ES_USER, ES_PASSWORD),
    "verify_certs": ES_VERIFY_CERTS,
    "ssl_show_warn": False,
}


def get_es_client() -> Elasticsearch:
    """获取 ES 客户端"""
    return Elasticsearch(**ES_CONFIG)


# ==================== 论文检索工具 ====================
@register_tool("search_papers", allow_overwrite=True)
class SearchPapers(BaseTool):
    name = "search_papers"
    description = "Search academic papers in Elasticsearch. Returns relevant papers with title, abstract, author, and other metadata."
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords",
            },
            "size": {
                "type": "integer",
                "description": "Number of results to return (default: 10, max: 50)",
                "default": 10,
            },
            "sort_by": {
                "type": "string",
                "description": "Sort method: relevance, year_desc, year_asc, citation_desc (default: relevance)",
                "default": "relevance",
            },
        },
        "required": ["query"],
    }

    def __init__(self, cfg: Optional[dict] = None):
        super().__init__(cfg)
        self.es_client = None
        self._available_fields: Optional[Set[str]] = None

    def _connect(self):
        """连接到 Elasticsearch"""
        if self.es_client is None:
            try:
                self.es_client = get_es_client()
                # 测试连接
                self.es_client.info()
                mapping = self.es_client.indices.get_mapping(index=ES_INDEX_PAPERS)
                properties = mapping.get(ES_INDEX_PAPERS, {}).get("mappings", {}).get("properties", {})
                self._available_fields = set(properties.keys())
            except Exception as e:
                logger.error(f"ES connection failed: {e}")
                raise

    def _first_available_field(self, candidates: List[str]) -> Optional[str]:
        """从候选字段中返回首个在索引中可用的字段"""
        if not self._available_fields:
            return None
        for field in candidates:
            if field in self._available_fields:
                return field
        return None

    def _build_query(self, query: str, size: int, sort_by: str) -> Dict:
        """构建查询体"""
        search_fields = [
            "title^3",        # 标题权重3
            "abstract^2",     # 摘要权重2
            "keyword^2",      # 关键词权重2
            "md_content",     # 全文内容（markdown）
            "author",         # 作者
            "category",       # 分类
        ]

        query_body = {
            "query": {
                "bool": {
                    "should": [
                        # 策略1: 精确短语匹配（权重最高）
                        {
                            "multi_match": {
                                "query": query,
                                "fields": search_fields,
                                "type": "phrase",
                                "boost": 3.0,
                            }
                        },
                        # 策略2: 所有分词都要匹配（保底策略）
                        {
                            "multi_match": {
                                "query": query,
                                "fields": search_fields,
                                "type": "best_fields",
                                "operator": "and",
                                "boost": 1.0,
                            }
                        }
                    ],
                    "minimum_should_match": 1,
                }
            },
            "size": min(size, 50),  # 限制最大返回数量
        }

        # 构建排序（根据索引中真实存在的字段降级）
        time_sort_field = self._first_available_field(
            ["publish_date", "year", "updated_at", "created_at", "synced_at", "cite_update_time"]
        )

        if sort_by == "year_desc":
            if time_sort_field:
                query_body["sort"] = [
                    {time_sort_field: {"order": "desc", "missing": "_last"}},
                    "_score",
                ]
            else:
                query_body["sort"] = ["_score"]
        elif sort_by == "year_asc":
            if time_sort_field:
                query_body["sort"] = [
                    {time_sort_field: {"order": "asc", "missing": "_last"}},
                    "_score",
                ]
            else:
                query_body["sort"] = ["_score"]
        elif sort_by == "citation_desc":
            query_body["sort"] = [
                {"citation": {"order": "desc", "missing": "_last"}},
            ]
            if time_sort_field:
                query_body["sort"].append(
                    {time_sort_field: {"order": "desc", "missing": "_last"}}
                )
        else:  # relevance
            query_body["sort"] = ["_score"]
            if time_sort_field:
                query_body["sort"].append(
                    {time_sort_field: {"order": "desc", "missing": "_last"}}
                )

        return query_body

    def _format_results(self, es_result: Dict) -> str:
        """格式化检索结果"""
        hits = es_result.get("hits", {}).get("hits", [])
        total = es_result.get("hits", {}).get("total", {}).get("value", 0)

        if not hits:
            return "No papers found matching your query."

        results = [f"Found {total} papers (showing top {len(hits)}):\n"]

        for idx, hit in enumerate(hits, 1):
            source = hit["_source"]
            score = hit.get("_score", 0)

            title = source.get("title", "N/A")
            author = source.get("author", "N/A")
            year = source.get("year", "N/A")
            category = source.get("category", "N/A")
            abstract = source.get("abstract", "")
            citation = source.get("citation", 0)
            downloads = source.get("downloads", 0)

            # 截断摘要
            if abstract and len(abstract) > 300:
                abstract = abstract[:300] + "..."

            result_item = (
                f"\n{idx}. **{title}**\n"
                f"   Authors: {author}\n"
                f"   Year: {year} | Category: {category} | Citations: {citation} | Downloads: {downloads}\n"
                f"   Relevance Score: {score:.2f}\n"
            )

            if abstract:
                result_item += f"   Abstract: {abstract}\n"

            results.append(result_item)

        return "".join(results)

    def _get_suggestions(self, query: str) -> str:
        """获取搜索建议（最多3条）"""
        try:
            suggest_body = {
                "suggest": {
                    "paper_suggestion": {
                        "text": query,
                        "term": {
                            "field": "title",
                            "size": 3,
                            "suggest_mode": "popular"
                        }
                    }
                }
            }

            result = self.es_client.search(
                index=ES_INDEX_PAPERS,
                body=suggest_body
            )

            suggestions = result.get("suggest", {}).get("paper_suggestion", [])
            if not suggestions or not suggestions[0].get("options"):
                return ""

            suggest_texts = []
            for suggestion in suggestions[:1]:  # 只取第一个词的建议
                for option in suggestion.get("options", [])[:3]:  # 最多3条建议
                    suggest_texts.append(option.get("text", ""))

            if suggest_texts:
                return f"\n💡 Did you mean: {', '.join(suggest_texts[:3])}"

            return ""

        except Exception as e:
            logger.debug(f"Failed to get suggestions: {e}")
            return ""

    def call(self, params: Union[str, dict], **kwargs) -> str:
        try:
            query = params.get("query")
            size = params.get("size", 10)
            sort_by = params.get("sort_by", "relevance")
        except:
            return "[SearchPapers] Invalid request format: need 'query'"

        try:
            # 连接 ES
            self._connect()

            # 构建查询
            query_body = self._build_query(query, size, sort_by)

            # 执行检索
            result = self.es_client.search(
                index=ES_INDEX_PAPERS,
                body=query_body
            )

            # 格式化结果
            formatted_result = self._format_results(result)

            # 添加搜索建议（仅在结果较少时）
            if result.get("hits", {}).get("total", {}).get("value", 0) < 5:
                suggest_result = self._get_suggestions(query)
                if suggest_result:
                    formatted_result += f"\n{suggest_result}"

            return formatted_result

        except Exception as e:
            logger.error(f"Paper search failed: {e}")
            return f"[SearchPapers] Error: {str(e)}"


# ==================== 政策检索工具 ====================
@register_tool("search_policies", allow_overwrite=True)
class SearchPolicies(BaseTool):
    name = "search_policies"
    description = "Search government policies in Elasticsearch. Returns relevant policies with title, content summary, and metadata."
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords",
            },
            "size": {
                "type": "integer",
                "description": "Number of results to return (default: 10, max: 50)",
                "default": 10,
            },
        },
        "required": ["query"],
    }

    def __init__(self, cfg: Optional[dict] = None):
        super().__init__(cfg)
        self.es_client = None
        self._available_fields: Optional[Set[str]] = None

    def _connect(self):
        """连接到 Elasticsearch"""
        if self.es_client is None:
            try:
                self.es_client = get_es_client()
                # 测试连接
                self.es_client.info()
                mapping = self.es_client.indices.get_mapping(index=ES_INDEX_POLICIES)
                properties = mapping.get(ES_INDEX_POLICIES, {}).get("mappings", {}).get("properties", {})
                self._available_fields = set(properties.keys())
            except Exception as e:
                logger.error(f"ES connection failed: {e}")
                raise

    def _first_available_field(self, candidates: List[str]) -> Optional[str]:
        """从候选字段中返回首个在索引中可用的字段"""
        if not self._available_fields:
            return None
        for field in candidates:
            if field in self._available_fields:
                return field
        return None

    def _build_query(self, query: str, size: int) -> Dict:
        """构建查询体"""
        search_fields = [
            "title^3",            # 标题权重3
            "content^2",          # 内容权重2
            "content_summary^2",  # 摘要内容权重2
            "keyword^2",          # 关键词
            "issuing_agency",     # 发文机关
        ]

        # 政策类型优先级权重（中央 > 中办国办 > 教育部与其他部委联合 > 教育部 > 其他）
        policy_type_boost = {
            "中央": 5.0,
            "中办国办": 4.0,
            "教育部与其他部委联合": 3.0,
            "教育部": 2.0,
            "其他": 1.0,
        }

        query_body = {
            "query": {
                "bool": {
                    "should": [
                        # 策略1: 精确短语匹配（权重最高）
                        {
                            "multi_match": {
                                "query": query,
                                "fields": search_fields,
                                "type": "phrase",
                                "boost": 3.0,
                            }
                        },
                        # 策略2: 所有分词都要匹配（保底策略）
                        {
                            "multi_match": {
                                "query": query,
                                "fields": search_fields,
                                "type": "best_fields",
                                "operator": "and",
                                "boost": 1.0,
                            }
                        }
                    ],
                    "minimum_should_match": 1,
                }
            },
            "size": min(size, 50),
            "sort": ["_score"],
        }

        time_sort_field = self._first_available_field(
            ["time", "publish_time", "origin_time", "update_time", "updated_at", "created_at", "synced_at"]
        )
        if time_sort_field:
            query_body["sort"].append(
                {time_sort_field: {"order": "desc", "missing": "_last"}}
            )

        # 添加政策类型加权的function_score
        query_body = {
            "query": {
                "function_score": {
                    "query": query_body["query"],
                    "functions": [
                        {
                            "filter": {"term": {"policy_type": policy_type}},
                            "weight": boost
                        }
                        for policy_type, boost in policy_type_boost.items()
                    ],
                    "score_mode": "multiply",
                    "boost_mode": "multiply"
                }
            },
            "size": query_body["size"],
            "sort": query_body["sort"]
        }

        return query_body

    def _format_results(self, es_result: Dict) -> str:
        """格式化检索结果"""
        hits = es_result.get("hits", {}).get("hits", [])
        total = es_result.get("hits", {}).get("total", {}).get("value", 0)

        if not hits:
            return "No policies found matching your query."

        results = [f"Found {total} policies (showing top {len(hits)}):\n"]

        for idx, hit in enumerate(hits, 1):
            source = hit["_source"]
            score = hit.get("_score", 0)

            title = source.get("title", "N/A")
            issuing_agency = source.get("issuing_agency", "N/A")
            publish_time = (
                source.get("time")
                or source.get("publish_time")
                or source.get("origin_time")
                or source.get("create_time")
                or "N/A"
            )
            policy_type = source.get("policy_type", "N/A")
            document_number = source.get("document_number", "")
            content = source.get("content_summary") or source.get("content", "")

            # 截断内容
            if content and len(content) > 300:
                content = content[:300] + "..."

            result_item = (
                f"\n{idx}. **{title}**\n"
                f"   Issuing Agency: {issuing_agency}\n"
                f"   Publish Time: {publish_time} | Type: {policy_type}\n"
            )

            if document_number:
                result_item += f"   Document Number: {document_number}\n"

            result_item += f"   Relevance Score: {score:.2f}\n"

            if content:
                result_item += f"   Content: {content}\n"

            results.append(result_item)

        return "".join(results)

    def _get_suggestions(self, query: str) -> str:
        """获取搜索建议（最多3条）"""
        try:
            suggest_body = {
                "suggest": {
                    "policy_suggestion": {
                        "text": query,
                        "term": {
                            "field": "title",
                            "size": 3,
                            "suggest_mode": "popular"
                        }
                    }
                }
            }

            result = self.es_client.search(
                index=ES_INDEX_POLICIES,
                body=suggest_body
            )

            suggestions = result.get("suggest", {}).get("policy_suggestion", [])
            if not suggestions or not suggestions[0].get("options"):
                return ""

            suggest_texts = []
            for suggestion in suggestions[:1]:  # 只取第一个词的建议
                for option in suggestion.get("options", [])[:3]:  # 最多3条建议
                    suggest_texts.append(option.get("text", ""))

            if suggest_texts:
                return f"\n💡 Did you mean: {', '.join(suggest_texts[:3])}"

            return ""

        except Exception as e:
            logger.debug(f"Failed to get suggestions: {e}")
            return ""

    def call(self, params: Union[str, dict], **kwargs) -> str:
        try:
            query = params.get("query")
            size = params.get("size", 10)
        except:
            return "[SearchPolicies] Invalid request format: need 'query'"

        try:
            # 连接 ES
            self._connect()

            # 构建查询
            query_body = self._build_query(query, size)

            # 执行检索
            result = self.es_client.search(
                index=ES_INDEX_POLICIES,
                body=query_body
            )

            # 格式化结果
            formatted_result = self._format_results(result)

            # 添加搜索建议（仅在结果较少时）
            if result.get("hits", {}).get("total", {}).get("value", 0) < 5:
                suggest_result = self._get_suggestions(query)
                if suggest_result:
                    formatted_result += f"\n{suggest_result}"

            return formatted_result

        except Exception as e:
            logger.error(f"Policy search failed: {e}")
            return f"[SearchPolicies] Error: {str(e)}"


# ==================== 获取论文完整内容工具 ====================
@register_tool("get_paper_content", allow_overwrite=True)
class GetPaperContent(BaseTool):
    name = "get_paper_content"
    description = "Get the full content of a specific paper by its exact title. Use this after search_papers to get complete paper text."
    parameters = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Exact title of the paper",
            },
        },
        "required": ["title"],
    }

    def __init__(self, cfg: Optional[dict] = None):
        super().__init__(cfg)
        self.es_client = None

    def _connect(self):
        """连接到 Elasticsearch"""
        if self.es_client is None:
            try:
                self.es_client = get_es_client()
                # 测试连接
                self.es_client.info()
            except Exception as e:
                logger.error(f"ES connection failed: {e}")
                raise

    def call(self, params: Union[str, dict], **kwargs) -> str:
        try:
            title = params.get("title")
        except:
            return "[GetPaperContent] Invalid request format: need 'title'"

        if not title:
            return "[GetPaperContent] Error: title cannot be empty"

        try:
            # 连接 ES
            self._connect()

            # 策略1: 精确短语匹配
            query_body = {
                "query": {
                    "match_phrase": {
                        "title": title
                    }
                },
                "size": 1,
            }

            result = self.es_client.search(
                index=ES_INDEX_PAPERS,
                body=query_body
            )
            hits = result.get("hits", {}).get("hits", [])

            # 策略2: 如果失败，尝试标准化标题（中英文括号互换）
            if not hits:
                title_variants = [
                    title.replace("(", "（").replace(")", "）"),  # 英文括号 -> 中文括号
                    title.replace("（", "(").replace("）", ")"),  # 中文括号 -> 英文括号
                ]

                for variant_title in title_variants:
                    if variant_title == title:  # 跳过相同的标题
                        continue

                    query_body["query"]["match_phrase"]["title"] = variant_title
                    result = self.es_client.search(
                        index=ES_INDEX_PAPERS,
                        body=query_body
                    )
                    hits = result.get("hits", {}).get("hits", [])
                    if hits:
                        logger.info(f"Found paper with normalized title: '{variant_title}'")
                        break

            # 策略3: 如果还是失败，使用模糊匹配（所有词都要匹配）
            if not hits:
                query_body = {
                    "query": {
                        "match": {
                            "title": {
                                "query": title,
                                "operator": "and"
                            }
                        }
                    },
                    "size": 1,
                }

                result = self.es_client.search(
                    index=ES_INDEX_PAPERS,
                    body=query_body
                )
                hits = result.get("hits", {}).get("hits", [])

                if hits:
                    logger.info(f"Found paper with fuzzy match, score: {hits[0].get('_score', 0)}")

            # 策略4: 使用 multi_match + fuzziness 做进一步召回
            if not hits:
                query_body = {
                    "query": {
                        "multi_match": {
                            "query": title,
                            "fields": ["title^3", "keyword^2", "abstract"],
                            "type": "best_fields",
                            "fuzziness": "AUTO"
                        }
                    },
                    "size": 1,
                }
                result = self.es_client.search(
                    index=ES_INDEX_PAPERS,
                    body=query_body
                )
                hits = result.get("hits", {}).get("hits", [])

                if hits:
                    logger.info(
                        f"Found paper with multi_match fallback, score: {hits[0].get('_score', 0)}"
                    )

            if not hits:
                return f"[GetPaperContent] No paper found with title: '{title}'"

            source = hits[0]["_source"]

            # 获取完整内容
            title_text = source.get("title", "N/A")
            author = source.get("author", "N/A")
            year = source.get("year", "N/A")
            category = source.get("category", "N/A")
            abstract = source.get("abstract", "")
            full_text = source.get("md_content") or source.get("full_text", "")
            citation = source.get("citation", 0)
            keyword = source.get("keyword", "")

            # 格式化输出
            content = f"# {title_text}\n\n"
            content += f"**Authors:** {author}\n\n"
            content += f"**Year:** {year} | **Category:** {category} | **Citations:** {citation}\n\n"

            if keyword:
                content += f"**Keywords:** {keyword}\n\n"

            if abstract:
                content += f"## Abstract\n\n{abstract}\n\n"

            if full_text:
                content += f"## Full Content\n\n{full_text}\n"
            else:
                content += "## Full Content\n\n[Full content not available]\n"

            return content

        except Exception as e:
            logger.error(f"Get paper content failed: {e}")
            return f"[GetPaperContent] Error: {str(e)}"


# ==================== 获取政策完整内容工具 ====================
@register_tool("get_policy_content", allow_overwrite=True)
class GetPolicyContent(BaseTool):
    name = "get_policy_content"
    description = "Get the full content of a specific policy by its exact title. Use this after search_policies to get complete policy text."
    parameters = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Exact title of the policy",
            },
        },
        "required": ["title"],
    }

    def __init__(self, cfg: Optional[dict] = None):
        super().__init__(cfg)
        self.es_client = None

    def _connect(self):
        """连接到 Elasticsearch"""
        if self.es_client is None:
            try:
                self.es_client = get_es_client()
                # 测试连接
                self.es_client.info()
            except Exception as e:
                logger.error(f"ES connection failed: {e}")
                raise

    def call(self, params: Union[str, dict], **kwargs) -> str:
        try:
            title = params.get("title")
        except:
            return "[GetPolicyContent] Invalid request format: need 'title'"

        if not title:
            return "[GetPolicyContent] Error: title cannot be empty"

        try:
            # 连接 ES
            self._connect()

            # 策略1: 精确短语匹配
            query_body = {
                "query": {
                    "match_phrase": {
                        "title": title
                    }
                },
                "size": 1,
            }

            result = self.es_client.search(
                index=ES_INDEX_POLICIES,
                body=query_body
            )
            hits = result.get("hits", {}).get("hits", [])

            # 策略2: 如果失败，尝试标准化标题（中英文括号互换）
            if not hits:
                title_variants = [
                    title.replace("(", "（").replace(")", "）"),  # 英文括号 -> 中文括号
                    title.replace("（", "(").replace("）", ")"),  # 中文括号 -> 英文括号
                ]

                for variant_title in title_variants:
                    if variant_title == title:  # 跳过相同的标题
                        continue

                    query_body["query"]["match_phrase"]["title"] = variant_title
                    result = self.es_client.search(
                        index=ES_INDEX_POLICIES,
                        body=query_body
                    )
                    hits = result.get("hits", {}).get("hits", [])
                    if hits:
                        logger.info(f"Found policy with normalized title: '{variant_title}'")
                        break

            # 策略3: 如果还是失败，使用模糊匹配（所有词都要匹配）
            if not hits:
                query_body = {
                    "query": {
                        "match": {
                            "title": {
                                "query": title,
                                "operator": "and"
                            }
                        }
                    },
                    "size": 1,
                }

                result = self.es_client.search(
                    index=ES_INDEX_POLICIES,
                    body=query_body
                )
                hits = result.get("hits", {}).get("hits", [])

                if hits:
                    logger.info(f"Found policy with fuzzy match, score: {hits[0].get('_score', 0)}")

            # 策略4: 使用 multi_match + fuzziness 做进一步召回
            if not hits:
                query_body = {
                    "query": {
                        "multi_match": {
                            "query": title,
                            "fields": ["title^3", "keyword^2", "content_summary", "content"],
                            "type": "best_fields",
                            "fuzziness": "AUTO"
                        }
                    },
                    "size": 1,
                }

                result = self.es_client.search(
                    index=ES_INDEX_POLICIES,
                    body=query_body
                )
                hits = result.get("hits", {}).get("hits", [])

                if hits:
                    logger.info(
                        f"Found policy with multi_match fallback, score: {hits[0].get('_score', 0)}"
                    )

            if not hits:
                return f"[GetPolicyContent] No policy found with title: '{title}'"

            source = hits[0]["_source"]

            # 获取完整内容
            title_text = source.get("title", "N/A")
            issuing_agency = source.get("issuing_agency", "N/A")
            publish_time = (
                source.get("time")
                or source.get("publish_time")
                or source.get("origin_time")
                or source.get("create_time")
                or "N/A"
            )
            policy_type = source.get("policy_type", "N/A")
            document_number = source.get("document_number", "")
            content = source.get("content", "")

            # 格式化输出
            output = f"# {title_text}\n\n"
            output += f"**Issuing Agency:** {issuing_agency}\n\n"
            output += f"**Publish Time:** {publish_time} | **Type:** {policy_type}\n\n"

            if document_number:
                output += f"**Document Number:** {document_number}\n\n"

            if content:
                output += f"## Full Content\n\n{content}\n"
            else:
                output += "## Full Content\n\n[Full content not available]\n"

            return output

        except Exception as e:
            logger.error(f"Get policy content failed: {e}")
            return f"[GetPolicyContent] Error: {str(e)}"


# ==================== 测试代码 ====================
if __name__ == "__main__":
    # 测试论文检索
    print("=== 测试论文检索 ===")
    paper_tool = SearchPapers()
    result = paper_tool.call({"query": "人工智能", "size": 3})
    print(result)

    print("\n=== 测试政策检索 ===")
    policy_tool = SearchPolicies()
    result = policy_tool.call({"query": "教育政策", "size": 3})
    print(result)
