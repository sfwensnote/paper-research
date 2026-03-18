# Education Research Backend Service

教育概念研究后端服务 - 基于FastAPI的API服务，用于提交研究请求、查询报告状态和提交用户评价。

## 功能特性

- **研究请求提交**：输入概念和用户ID，后台自动执行研究任务
- **报告缓存机制**：相同概念的多个查询共享第一次生成的报告
- **进度查询**：实时查询报告生成进度和状态
- **用户评价**：支持用户对报告进行评价反馈
- **完整数据追踪**：记录用户查询、浏览、评价等行为数据

## 项目结构

```
backend/
├── main.py                    # FastAPI主应用
├── database.py                # 数据库操作模块
├── config.yaml                # 配置文件
├── research_education.py      # 研究脚本（从education_research复制）
├── prompts.py                 # Prompts配置（从education_research复制）
├── requirements.txt           # Python依赖
└── README.md                  # 本文档
```

## 数据库设计

### 表结构

1. **concepts** - 概念表（用于缓存）
2. **sessions** - 会话表（研究任务）
3. **session_users** - 会话用户关联表
4. **user_queries** - 用户查询记录
5. **user_views** - 用户浏览记录
6. **user_feedback** - 用户评价表

支持自动建表，迁移到新环境时会自动创建所有必要的表。

**注意**：本服务不维护用户表，user_id仅作为字段记录，用于追踪用户行为。

## 安装和配置

### 1. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

### 2. 配置MySQL数据库

编辑 `config.yaml` 文件，修改数据库连接信息：

```yaml
database:
  host: localhost
  port: 3306
  user: root
  password: your_password_here  # 修改为你的数据库密码
  database: education_research
  charset: utf8mb4
```

### 3. 配置研究参数

在 `config.yaml` 中配置研究相关参数：

```yaml
research:
  max_iterations: 35
  output_dir: ./research_output
  api_key: your_api_key_here      # 修改为你的API Key
  api_base: https://xiaoai.plus/v1
  model_name: gpt-5
  api_timeout: 300.0
  tool_timeout: 180.0
  max_retries: 5
  retry_wait_min: 1
  retry_wait_max: 10
```

### 4. 启动服务

```bash
python main.py
```

或使用uvicorn直接启动：

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

服务将在 `http://localhost:8000` 启动。

## API接口文档

### 1. 提交研究请求

**POST** `/api/research/submit`

提交一个新的概念研究请求。如果相同概念已有研究任务，将复用现有结果。

**请求体**：
```json
{
  "concept": "教育振兴行动计划",
  "user_id": "user123",
  "context": "中国背景下"  // 可选，默认"中国背景下"
}
```

**响应**：
```json
{
  "session_id": "uuid-string",
  "concept": "教育振兴行动计划",
  "context": "中国背景下",
  "status": "pending",  // 或 "existing"（复用现有任务）
  "message": "研究任务已创建，正在后台执行"
}
```

### 2. 查询报告状态

**GET** `/api/research/status/{session_id}?user_id=xxx`

查询研究任务的状态和结果。

**路径参数**：
- `session_id`: 会话ID（从提交接口获得）

**查询参数**：
- `user_id`: 用户ID（可选，用于记录浏览行为）

**响应**：
```json
{
  "session_id": "uuid-string",
  "concept": "教育振兴行动计划",
  "context": "中国背景下",
  "status": "completed",  // pending, processing, completed, failed
  "progress": 15,  // 已完成工具调用轮数
  "report": {
    // 过滤后的research_trace格式JSON（已移除敏感信息）
    "topic": "教育振兴行动计划",
    "context": "中国背景下",
    "version": "v2.0",
    "start_time": 1767062978.967807,
    "conversation": [
      // 从第3条开始的对话历史（已移除system和user的初始消息）
      {
        "role": "assistant",
        "iteration": 1,
        "content": "",
        "timestamp": 1767062992.6238456,
        "tool_calls": [...]
      },
      {
        "role": "tool",
        "tool_call_id": "...",
        "tool_name": "search_papers",
        "arguments": {...},
        "content": "...",
        "timestamp": 1767062992.824511
      }
      // ...更多assistant和tool的对话
    ],
    "tool_calls": [
      // 所有工具调用的汇总记录
      {
        "iteration": 1,
        "tool_name": "search_papers",
        "arguments": {...},
        "result": "...",
        "result_length": 12345,
        "timestamp": 1767062992.824511
      }
      // ...更多工具调用
    ],
    "final_report": "# Markdown格式的最终报告..."
  },
  "error_message": null,
  "created_at": "2025-12-30T10:00:00",
  "completed_at": "2025-12-30T10:15:00"
}
```

**过滤说明**：
- ✅ 保留：topic, context, version, start_time, conversation（从第3条开始）, tool_calls, final_report
- ❌ 过滤：model, api_base, metadata, conversation的前2条（system和user初始消息）
- 💾 数据库保存完整trace，API返回时过滤敏感信息

### 3. 提交用户评价

**POST** `/api/research/feedback`

提交用户对报告的评价。

**请求体**：
```json
{
  "session_id": "uuid-string",
  "user_id": "user123",
  "feedback_content": "报告内容详实，分析深入，非常有帮助！"
}
```

**响应**：
```json
{
  "success": true,
  "message": "评价已保存"
}
```

## 使用示例

### Python示例

```python
import requests

# 1. 提交研究请求
response = requests.post(
    "http://localhost:8000/api/research/submit",
    json={
        "concept": "教育振兴行动计划",
        "user_id": "user123",
        "context": "中国背景下"
    }
)
result = response.json()
session_id = result["session_id"]
print(f"Session ID: {session_id}")

# 2. 查询报告状态
import time
while True:
    response = requests.get(
        f"http://localhost:8000/api/research/status/{session_id}",
        params={"user_id": "user123"}
    )
    status = response.json()
    print(f"Status: {status['status']}, Progress: {status['progress']}")

    if status["status"] in ["completed", "failed"]:
        break

    time.sleep(5)  # 每5秒查询一次

# 3. 提交评价
if status["status"] == "completed":
    response = requests.post(
        "http://localhost:8000/api/research/feedback",
        json={
            "session_id": session_id,
            "user_id": "user123",
            "feedback_content": "报告质量很高，非常有帮助！"
        }
    )
    print(response.json())
```

### cURL示例

```bash
# 1. 提交研究请求
curl -X POST http://localhost:8000/api/research/submit \
  -H "Content-Type: application/json" \
  -d '{
    "concept": "教育振兴行动计划",
    "user_id": "user123",
    "context": "中国背景下"
  }'

# 2. 查询报告状态
curl http://localhost:8000/api/research/status/{session_id}?user_id=user123

# 3. 提交评价
curl -X POST http://localhost:8000/api/research/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "user_id": "user123",
    "feedback_content": "报告质量很高！"
  }'
```

## API文档

启动服务后，可以访问以下地址查看自动生成的API文档：

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## 注意事项

1. **独立服务**：本backend是独立服务，不依赖其他文件夹，所有必要的代码都已复制到backend目录
2. **数据库初始化**：首次启动时会自动创建所有必要的表
3. **API密钥配置**：请确保在 `config.yaml` 中正确配置OpenAI API密钥
4. **缓存机制**：相同concept的多次查询会自动复用第一次生成的报告，节省资源
5. **后台任务**：研究任务在后台异步执行，不会阻塞API响应
6. **工具依赖**：确保系统中已安装必要的检索工具（ES、Wiki等），否则研究任务可能失败

## 数据追踪

系统会自动记录以下数据：

- **用户查询记录**：谁（user_id）、什么时候、查了什么概念
- **用户浏览记录**：谁（user_id）、什么时候、查看了哪个报告
- **用户评价记录**：谁（user_id）、什么时候、对哪个报告、做了什么评价
- **会话关联**：每个会话与哪些用户相关联，谁是创建者

**注意**：本服务不维护独立的用户表，user_id仅作为追踪标识。

## 故障排查

### 数据库连接失败

检查 `config.yaml` 中的数据库配置是否正确，确保MySQL服务已启动。

### 研究任务失败

查看日志输出，检查API配置是否正确，以及工具（ES、Wiki等）是否正常工作。

### 端口被占用

修改 `config.yaml` 中的 `api.port` 配置，使用其他端口。

## 开发和维护

- 日志级别可在 `config.yaml` 中的 `logging.level` 配置
- 生产环境建议设置 `api.debug: false` 和 `api.reload: false`
- CORS配置在 `main.py` 中，生产环境应限制具体域名

## License

本项目仅用于内部研究使用。
