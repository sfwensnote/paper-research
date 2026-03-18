# 快速启动指南

## 第一步：配置 API

编辑 `research_education.py`，修改第 33-35 行：

```python
API_KEY = "你的API_KEY"
API_BASE = "你的API地址"
MODEL_NAME = "模型名称"
```

## 第二步：设置研究主题（可选）

如果要研究其他概念，修改第 39-40 行：

```python
RESEARCH_CONCEPT = "你要研究的概念"  # 例如："教育公平"
RESEARCH_CONTEXT = "研究背景"        # 例如："新时代中国"
```

## 第三步：运行脚本

```bash
cd /home/huhanglei/workspace/标识性概念/PaperResearch/education_research
python research_education.py
```

## 输出文件

脚本会在 `research_output/` 目录下生成：

- `research_trace_时间戳.json` - 完整的对话记录和工具调用
- `research_report_时间戳.md` - 最终的研究报告

## 常见问题

### 启用 Web 工具

1. 设置环境变量：`export SERPER_KEY_ID="你的key"`
2. 在 `research_education.py` 中：
   - 取消注释第 26 行（导入 Web 工具）
   - 取消注释第 114-116 行（初始化工具）
   - 取消注释第 218-229 行（工具执行）
   - 修改第 111 行：`self.available_tools = ALL_TOOLS`

### 调整迭代次数

在 `main()` 函数中修改（第 391 行）：

```python
researcher = EducationResearcher(
    max_iterations=30,  # 改成你想要的数字
    output_dir="research_output"
)
```

### 查看详细日志

可以在脚本开头添加：

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## 更多信息

详见 [README.md](README.md)
