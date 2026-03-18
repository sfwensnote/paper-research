# 教育概念研究可视化服务

一个简洁的 Web 服务，用于可视化展示教育概念研究的结果，包括工具调用的完整 trace 和最终研究报告。

## 功能特性

- 📊 **研究结果列表**：展示所有历史研究结果，包含统计信息
- 🔍 **工具调用 Trace**：时间轴形式展示完整的工具调用过程
- 📄 **研究报告**：Markdown 格式的研究报告，支持语法高亮
- 📋 **原始数据**：查看完整的 JSON 格式原始数据

## 快速开始

### 1. 安装依赖

```bash
cd /home/huhanglei/workspace/标识性概念/PaperResearch/web_service
pip install -r requirements.txt
```

### 2. 启动服务

```bash
python app.py
```

服务将在 `http://localhost:5000` 启动。

### 3. 访问网页

在浏览器中打开：
- 首页（研究结果列表）：`http://localhost:5000`
- 查看具体研究：`http://localhost:5000/view/<research_id>`

## 目录结构

```
web_service/
├── app.py              # Flask 应用主文件
├── templates/          # HTML 模板
│   ├── index.html     # 首页（研究列表）
│   └── view.html      # 详情页（Trace + 报告）
├── static/             # 静态资源（预留）
│   ├── css/
│   └── js/
├── requirements.txt    # Python 依赖
└── README.md          # 本文档
```

## API 接口

### 获取研究结果列表

```
GET /api/research_list
```

返回所有研究结果的列表，包含基本统计信息。

### 获取研究详情

```
GET /api/research/<research_id>
```

返回特定研究的完整数据，包括：
- `trace`: 完整的工具调用 trace（JSON）
- `report_md`: Markdown 格式的研究报告
- `report_html`: HTML 格式的研究报告

## 数据来源

研究结果数据来自于：
```
/home/huhanglei/workspace/标识性概念/PaperResearch/education_research/research_output/
```

包含：
- `research_trace_*.json` - 完整的研究 trace 数据
- `research_report_*.md` - Markdown 格式的研究报告

## 使用说明

1. **运行研究脚本**：首先运行 `education_research/research_education.py` 生成研究结果
2. **启动 Web 服务**：运行 `python app.py` 启动可视化服务
3. **浏览结果**：在浏览器中查看研究结果和 trace

## 自定义配置

如果需要修改研究输出目录，可以在 `app.py` 中修改 `RESEARCH_OUTPUT_DIR` 变量：

```python
RESEARCH_OUTPUT_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "education_research",
    "research_output"
)
```

## 技术栈

- **后端**: Flask 3.0
- **前端**: 原生 HTML/CSS/JavaScript
- **Markdown 渲染**: Python markdown 库
- **数据存储**: JSON 文件

## 注意事项

- 确保 `research_output` 目录存在且包含研究结果
- 首次运行前请先执行研究脚本生成数据
- 服务默认运行在 `0.0.0.0:5000`，可通过局域网访问

## 常见问题

### Q: 页面显示"暂无研究结果"？

A: 请先运行 `education_research/research_education.py` 生成研究结果。

### Q: 如何修改端口？

A: 在 `app.py` 的最后一行修改：
```python
app.run(debug=True, host='0.0.0.0', port=5000)  # 修改 port 参数
```

### Q: Markdown 渲染样式不正确？

A: 确保已安装 `markdown` 库，并检查 `view.html` 中的 CSS 样式。

## 开发计划

- [ ] 添加搜索和筛选功能
- [ ] 支持导出报告为 PDF
- [ ] 添加研究对比功能
- [ ] 支持在线编辑和重新运行研究

## 许可证

本项目仅供学习和研究使用。
