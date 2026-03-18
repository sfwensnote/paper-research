# 教育概念研究项目

## 项目简介

本项目用于研究"在中国背景下的办好人民满意的教育"这一教育概念，通过结合学术论文、政府政策和百科资料，进行系统性的多轮对话研究。

## 项目结构

```
PaperResearch/
├── utils/                        # 工具库（共享）
│   ├── es_tools.py              # Elasticsearch 检索工具（论文、政策）
│   ├── wiki_tools.py            # Wiki 工具（Wikipedia、Wikisource、Wikinews）
│   └── web_tools.py             # Web 工具（Search、Visit）- 需要配置 API
└── education_research/           # 教育概念研究项目
    ├── research_education.py    # 主研究脚本
    ├── tools_config.py          # 工具配置文件
    ├── README.md                # 本文档
    └── research_output/          # 研究结果输出目录
        ├── research_trace_*.json      # 完整对话 trace
        └── research_report_*.md       # 最终研究报告
```

## 配置说明

### 1. API 配置

在 `research_education.py` 中修改以下配置（第 33-35 行）：

```python
API_KEY = "your-api-key"           # 替换为实际的 API Key
API_BASE = "your-api-base-url"     # 替换为实际的 API Base URL
MODEL_NAME = "your-model-name"     # 替换为实际的模型名称
```

### 2. 研究主题配置

要研究不同的教育概念，修改 `research_education.py` 中的以下变量（第 39-40 行）：

```python
RESEARCH_CONCEPT = "办好人民满意的教育"  # 要研究的核心概念
RESEARCH_CONTEXT = "中国背景下"          # 研究的背景/语境
```

例如，要研究"教育公平"：
```python
RESEARCH_CONCEPT = "教育公平"
RESEARCH_CONTEXT = "新时代中国"
```

脚本会自动根据这些变量生成相应的研究提示词。

### 3. 工具配置

#### 已启用的工具：
- ✅ **search_papers** - 搜索学术论文（ES）
- ✅ **search_policies** - 搜索政府政策（ES）
- ✅ **wikipedia_search** - 搜索维基百科
- ✅ **wikisource_search** - 搜索维基文库
- ✅ **wikinews_search** - 搜索维基新闻

#### 待启用的工具（需要配置 API）：
- ⏸️ **web_search** - Web 搜索（需要 Serper API Key）
- ⏸️ **visit** - 访问网页
- ⏸️ **visit_with_summary** - 访问网页并生成摘要

要启用 Web 工具，请：
1. 在 `utils/web_tools.py` 中配置 `SERPER_KEY_ID` 环境变量
2. 在 `research_education.py` 中取消注释 Web 工具相关代码：
   ```python
   # 取消注释这些行：
   from utils.web_tools import Search, Visit, VisitWithSummary
   self.web_search_tool = Search()
   self.visit_tool = Visit()
   self.visit_with_summary_tool = VisitWithSummary()
   # 以及相应的工具执行代码
   ```
3. 在 `tools_config.py` 中使用 `ALL_TOOLS` 替代 `BASIC_TOOLS`

## 使用方法

### 运行研究脚本

```bash
cd /home/huhanglei/workspace/标识性概念/PaperResearch/education_research
python research_education.py
```

### 输出文件

脚本运行后会在 `research_output/` 目录下生成两个文件：

1. **完整 Trace (JSON)**：`research_trace_YYYYMMDD_HHMMSS.json`
   - 包含完整的对话历史
   - 包含所有工具调用记录
   - 包含元数据和统计信息

2. **最终报告 (Markdown)**：`research_report_YYYYMMDD_HHMMSS.md`
   - 仅包含最终的研究报告内容
   - 格式化的 Markdown 文档
   - 可直接阅读或转换为其他格式

## 研究提示词

脚本中内置的研究提示词要求：

1. **历史溯源**：梳理"人民满意的教育"概念的演变过程
2. **政策分析**：分析相关教育政策文件，提炼核心要点
3. **学术视角**：参考学术论文，总结学术界的理解
4. **实践维度**：探讨实践中的具体体现和评价标准
5. **引用规范**：所有论据必须注明来源

## 自定义研究

### 快速切换研究主题

只需修改两个变量（第 39-40 行）：
```python
RESEARCH_CONCEPT = "你要研究的概念"
RESEARCH_CONTEXT = "研究的背景/语境"
```

### 高级自定义

如需更细致的控制，可以修改：

1. **研究要求**：修改 `RESEARCH_PROMPT`（第 43-63 行）中的具体要求
2. **系统提示词**：修改 `SYSTEM_PROMPT`（第 66-87 行）调整研究策略
3. **工具选择**：在 `__init__` 方法中调整可用工具列表

## 注意事项

1. **工具依赖**：
   - ES 工具需要 Elasticsearch 服务可访问
   - Wiki 工具需要网络代理（如在 `wiki_tools.py` 中配置）
   - Web 工具需要 Serper API Key

2. **资源消耗**：
   - 每次研究最多进行 30 轮迭代（可在初始化时修改）
   - 工具调用会消耗时间和 API 配额
   - 建议根据实际需求调整 `max_iterations` 参数

3. **错误处理**：
   - 脚本会自动重试失败的工具调用
   - 如遇到错误，会在 trace JSON 中记录错误信息
   - 可通过日志查看详细的执行过程

## 扩展开发

### 添加新工具

1. 在 `utils/` 目录下创建新的工具文件
2. 在 `tools_config.py` 中定义工具 schema
3. 在 `research_education.py` 中：
   - 导入工具类
   - 在 `__init__` 中初始化
   - 在 `execute_tool_async` 中添加调用逻辑
   - 将工具添加到 `available_tools` 列表

### 修改研究流程

可在 `conduct_research()` 方法中自定义：
- 对话策略
- 工具选择逻辑
- 结果处理方式
- 停止条件

## 维护说明

- **工具配置维护**：所有工具定义集中在 `tools_config.py`，便于统一管理
- **版本控制**：建议使用 git 追踪配置变化
- **日志记录**：可通过 Python logging 模块添加详细日志

## 联系方式

如有问题或建议，请联系项目维护者。
