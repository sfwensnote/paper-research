#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
教育概念研究可视化 Web 服务
提供研究结果的可视化展示，包括工具调用 trace 和最终报告
"""

from flask import Flask, render_template, jsonify, request
import json
import os
import re
import glob
import sqlite3
from datetime import datetime
from typing import List, Dict, Any
import markdown
import yaml
import requests

# 导入SQLite数据库操作
from utils_db_fixed import SQLiteDB

app = Flask(__name__)

# 初始化SQLite数据库
db = SQLiteDB("./web_service_data.db")

app = Flask(__name__)

# 加载配置文件
def load_config():
    """加载 YAML 配置文件"""
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"警告: 配置文件 {config_path} 不存在，使用默认配置")
        return {
            "server": {"host": "0.0.0.0", "port": 15000, "debug": True},
            "paths": {"research_output_dir": "../education_research/research_output"},
            "markdown": {"extensions": ["tables", "fenced_code", "codehilite"]},
        }
    except Exception as e:
        print(f"错误: 读取配置文件失败 - {e}")
        raise

# 加载配置
CONFIG = load_config()

# 配置研究输出目录
# 如果是相对路径，则相对于 web_service 目录
research_output_path = CONFIG["paths"]["research_output_dir"]
if not os.path.isabs(research_output_path):
    RESEARCH_OUTPUT_DIR = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        research_output_path,
    )
else:
    RESEARCH_OUTPUT_DIR = research_output_path

# Markdown 扩展配置
MARKDOWN_EXTENSIONS = CONFIG["markdown"]["extensions"]


def backend_session() -> requests.Session:
    """创建不读取系统代理环境变量的 HTTP 会话"""
    session = requests.Session()
    session.trust_env = False
    return session


@app.route("/api/system_health")
def system_health_proxy():
    """代理后端系统健康检查"""
    backend_url = "http://127.0.0.1:18000"
    try:
        response = backend_session().get(f"{backend_url}/api/system/health", timeout=6)
        try:
            return jsonify(response.json()), response.status_code
        except ValueError:
            return jsonify({
                "backend": "error",
                "detail": "后端健康接口返回非JSON",
                "raw_text": response.text[:500],
            }), 502
    except Exception as e:
        return jsonify({
            "backend": "error",
            "detail": f"后端健康检查失败: {str(e)}",
            "es": {"connected": False, "error": "backend_unreachable"},
        }), 502


def get_research_files() -> List[Dict[str, Any]]:
    """
    获取所有研究结果文件

    Returns:
        研究文件列表，每个元素包含 json_path, md_path, timestamp 等信息
    """
    json_files = glob.glob(os.path.join(RESEARCH_OUTPUT_DIR, "research_trace_*.json"))

    research_files = []
    for json_path in sorted(json_files, reverse=True):  # 按时间倒序排列
        # 提取时间戳
        filename = os.path.basename(json_path)
        timestamp_str = filename.replace("research_trace_", "").replace(".json", "")

        # 对应的 markdown 文件
        md_path = json_path.replace("research_trace_", "research_report_").replace(
            ".json", ".md"
        )

        # 读取 JSON 文件获取基本信息
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            research_files.append(
                {
                    "id": timestamp_str,
                    "json_path": json_path,
                    "md_path": md_path if os.path.exists(md_path) else None,
                    "timestamp": timestamp_str,
                    "concept": data.get("topic", "未知概念"),
                    "context": data.get("context", "未知背景"),
                    "model": data.get("model", "未知模型"),
                    "version": data.get("version", "未知版本"),
                    "total_iterations": data.get("metadata", {}).get(
                        "total_iterations", 0
                    ),
                    "total_tool_calls": data.get("metadata", {}).get(
                        "total_tool_calls", 0
                    ),
                    "elapsed_time": data.get("metadata", {}).get("elapsed_time", 0),
                }
            )
        except Exception as e:
            print(f"Error reading {json_path}: {e}")
            continue

    return research_files


def format_timestamp(timestamp_str: str) -> str:
    """
    格式化时间戳为可读格式

    Args:
        timestamp_str: 时间戳字符串（格式：YYYYMMDD_HHMMSS）

    Returns:
        格式化后的时间字符串
    """
    try:
        dt = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
        return dt.strftime("%Y年%m月%d日 %H:%M:%S")
    except:
        return timestamp_str


@app.route("/")
def index():
    """首页：显示所有研究结果列表"""
    research_files = get_research_files()
    return render_template("index.html", research_files=research_files)


@app.route("/dashboard")
def dashboard():
    """研究监控仪表盘"""
    return render_template("dashboard.html")


@app.route("/api/simple_tasks")
def get_simple_tasks():
    """获取简单任务列表（使用本地SQLite）"""
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT session_id, concept, context, status, progress,
                       created_at, completed_at, report_json
                FROM tasks 
                ORDER BY created_at DESC
                LIMIT 50
            """)
            rows = cursor.fetchall()
            
            tasks = []
            for row in rows:
                tasks.append(dict(row))
                
                # 解析report_json计算统计信息
                total_iterations = 0
                total_tool_calls = 0
                elapsed_time = 0
                
                if row['report_json']:
                    try:
                        report = json.loads(row['report_json'])
                        total_iterations = len(report.get('conversation', [])) // 2
                        total_tool_calls = len(report.get('tool_calls', []))
                        start_time = report.get('start_time', 0)
                        end_time = report.get('end_time', start_time)
                        elapsed_time = end_time - start_time if end_time > start_time else 0
                    except:
                        pass
                
                row['total_iterations'] = total_iterations
                row['total_tool_calls'] = total_tool_calls
                row['elapsed_time'] = elapsed_time
                row['elapsed_time_formatted'] = f"{elapsed_time:.1f}s"

        return jsonify(tasks)
    except Exception as e:
        print(f"获取任务列表失败: {e}")
        return jsonify([])


@app.route("/api/research_detail/<session_id>")
def get_research_detail_api(session_id: str):
    """
    API：获取特定研究的详细信息（用于可视化）
    
    Args:
        session_id: 研究的时间戳 ID
    """
    import json
    import os
    import glob
    
    # 从后端获取详细数据
    import requests
    backend_url = "http://127.0.0.1:18000"
    
    try:
        response = backend_session().get(
            f"{backend_url}/api/research/status/{session_id}",
            params={"include_trace": "true"},
            timeout=8,
        )
        if response.status_code == 200:
            data = response.json()
            if data.get("report"):
                # 返回完整的 research trace 数据
                # 优先读取本地原始 JSON 文件（包含最完整字段）
                json_paths = glob.glob(
                    os.path.join(
                        os.path.dirname(__file__),
                        f"../education_research/research_output/research_trace_{session_id}.json",
                    )
                )
                
                if json_paths:
                    # 如果找到了原始文件，优先使用原始文件
                    try:
                        with open(json_paths[0], 'r', encoding='utf-8') as f:
                            original_trace = json.load(f)
                        return jsonify(original_trace)
                    except:
                        # 如果读取失败，就返回过滤后的数据
                        pass
                
                return jsonify(data.get("report", {}))
        
        # 如果后端状态获取失败但有响应，使用响应数据
        data = response.json()
        return jsonify(data.get("report", {}))
        
    except Exception as e:
        print(f"获取研究详情失败: {e}")
        
        # 降级到本地文件方式
        research_files = get_research_files()
        for item in research_files:
            if item["id"] == session_id:
                json_path = item["json_path"]
                
                try:
                    with open(json_path, "r", encoding="utf-8") as f:
                        trace_data = json.load(f)
                    
                    return jsonify(trace_data)
                except Exception as e2:
                    print(f"读取本地文件失败: {e2}")
        
        return jsonify({"error": "研究结果不存在"}), 404


@app.route("/api/research_list")
def get_research_list():
    """API：获取研究结果列表（从后端服务获取，如果不可用则从本地SQLite获取）"""
    try:
        # 首先尝试后端API
        backend_url = "http://127.0.0.1:18000"
        response = backend_session().get(f"{backend_url}/api/research/list", timeout=5)
        
        if response.status_code == 200:
            return jsonify(response.json())
    except Exception as e:
        print(f"后端API不可用: {e}")
        
    # 如果后端API不可用，从本地SQLite数据库获取数据
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT session_id, concept, context, status, progress,
                       created_at, completed_at
                FROM tasks 
                ORDER BY created_at DESC
                LIMIT 50
            """)
            rows = cursor.fetchall()
            
            tasks = []
            for row in rows:
                task_data = dict(row)
                # 转换时间格式
                created_str = row['created_at']
                try:
                    created_at = datetime.strptime(created_str, '%Y-%m-%d %H:%M:%S.%f')
                except ValueError:
                    created_at = datetime.strptime(created_str, '%Y-%m-%d %H:%M:%S')
                task_data['timestamp'] = created_at.strftime('%Y%m%d_%H%M%S')
                task_data['formatted_timestamp'] = created_at.strftime('%Y年%m月%d日 %H:%M:%S')
                task_data['total_iterations'] = 0  # 默认值
                task_data['total_tool_calls'] = 0  # 默认值
                task_data['elapsed_time'] = 0.0
                task_data['elapsed_time_formatted'] = "0秒"
                
                tasks.append(task_data)
                
        return jsonify(tasks)
    except Exception as e:
        print(f"从本地获取数据失败: {e}")
        return jsonify([])


@app.route("/api/research_submit", methods=["POST"])
def submit_research_api():
    """代理提交研究请求到后端"""
    backend_url = "http://127.0.0.1:18000"
    payload = request.get_json(silent=True) or {}

    concept = payload.get("concept", "")
    user_id = payload.get("user_id", "anonymous")

    try:
        response = backend_session().post(
            f"{backend_url}/api/research/submit",
            json={"concept": concept, "user_id": user_id},
            timeout=10,
        )
        try:
            return jsonify(response.json()), response.status_code
        except ValueError:
            return jsonify({
                "detail": f"后端返回非JSON响应 (status={response.status_code})",
                "raw_text": response.text[:500],
            }), 502
    except Exception as e:
        return jsonify({"detail": f"提交研究失败: {str(e)}"}), 502


@app.route("/api/research_status/<session_id>")
def research_status_api(session_id: str):
    """代理查询研究状态到后端（默认包含完整trace）"""
    backend_url = "http://127.0.0.1:18000"
    user_id = request.args.get("user_id", "anonymous")
    include_trace = request.args.get("include_trace", "true")

    try:
        response = backend_session().get(
            f"{backend_url}/api/research/status/{session_id}",
            params={"user_id": user_id, "include_trace": include_trace},
            timeout=12,
        )
        try:
            return jsonify(response.json()), response.status_code
        except ValueError:
            return jsonify({
                "detail": f"后端状态接口返回非JSON响应 (status={response.status_code})",
                "raw_text": response.text[:500],
            }), 502
    except Exception as e:
        return jsonify({"detail": f"查询状态失败: {str(e)}"}), 502


@app.route("/api/research/<research_id>")
def get_research_detail(research_id: str):
    """
    API：获取特定研究的详细信息

    Args:
        research_id: 研究的时间戳 ID

    Returns:
        包含完整 trace 和报告的 JSON
    """
    json_path = os.path.join(RESEARCH_OUTPUT_DIR, f"research_trace_{research_id}.json")
    md_path = os.path.join(RESEARCH_OUTPUT_DIR, f"research_report_{research_id}.md")

    if not os.path.exists(json_path):
        return jsonify({"error": "研究结果不存在"}), 404

    # 读取 JSON trace
    with open(json_path, "r", encoding="utf-8") as f:
        trace_data = json.load(f)

    # 读取 Markdown 报告
    report_md = ""
    report_html = ""
    if os.path.exists(md_path):
        with open(md_path, "r", encoding="utf-8") as f:
            report_md = f.read()

        # 预处理：修复紧凑列表（在列表前自动添加空行）
        report_md_fixed = re.sub(r'([^\n])\n([-*+]|\d+\.)\s', r'\1\n\n\2 ', report_md)

        # 转换 Markdown 为 HTML
        report_html = markdown.markdown(
            report_md_fixed, extensions=MARKDOWN_EXTENSIONS
        )

    return jsonify(
        {
            "trace": trace_data,
            "report_md": report_md,
            "report_html": report_html,
            "formatted_timestamp": format_timestamp(research_id),
        }
    )


@app.route("/view/<research_id>")
def view_research(research_id: str):
    """查看特定研究的详细页面"""
    json_path = os.path.join(RESEARCH_OUTPUT_DIR, f"research_trace_{research_id}.json")

    if not os.path.exists(json_path):
        return "研究结果不存在", 404

    # 读取基本信息
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return render_template(
        "view.html",
        research_id=research_id,
        concept=data.get("topic", "未知概念"),
        context=data.get("context", "未知背景"),
        formatted_timestamp=format_timestamp(research_id),
    )


if __name__ == "__main__":
    print(f"研究输出目录: {RESEARCH_OUTPUT_DIR}")
    print(f"启动 Web 服务...")
    print(f"配置: {CONFIG['server']}")
    app.run(
        debug=CONFIG["server"]["debug"],
        host=CONFIG["server"]["host"],
        port=CONFIG["server"]["port"],
    )
