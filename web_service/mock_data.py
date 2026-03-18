#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模拟数据生成器
用于在前端演示时提供模拟的研究进程数据
"""

import json
import time
import random
from datetime import datetime
import os

# 示例数据
EXAMPLE_CONCEPTS = [
    "教育振兴行动计划",
    "素质教育改革",
    "数字化教学转型",
    "创新人才培养",
    "高等教育国际化",
    "职业教育发展",
    "基础教育均衡发展",
    "在线教育模式"
]

EXAMPLE_CONTEXTS = [
    "中国背景下",
    "全球视角下",
    "现代化建设进程中",
    "高质量发展要求下",
    "国际比较视角下"
]

def generate_sample_report(concept, context, session_id):
    """生成示例报告"""
    report = {
        "topic": concept,
        "context": context,
        "model": "gpt-4.1",
        "version": "v2.0",
        "start_time": time.time(),
        "final_report": f"""# {concept}研究报告\n\n{concept}是教育领域的重要概念。""",
        "conversation": [],
        "tool_calls": [],
        "end_time": time.time(),
        "metadata": {
            "total_iterations": 5,
            "total_tool_calls": 10,
            "elapsed_time": 120.5
        }
    }
    
    # 添加一些虚拟的工具调用
    for i in range(random.randint(3, 8)):
        report["tool_calls"].append({
            "iteration": i+1,
            "tool_name": random.choice(["search_papers", "search_wikipedia", "analyze_policy"]),
            "arguments": {"query": f"search {concept} related documents"},
            "result": f"Found {random.randint(5, 15)} documents related to {concept}",
            "result_length": random.randint(1000, 5000),
            "timestamp": time.time() + i
        })
    
    report["end_time"] = time.time()
    
    return report

def simulate_research_process(concept, context, user_id, db_instance):
    """模拟研究进程"""
    # 生成一个session ID
    session_id = f"demo_{int(time.time())}_{random.randint(1000, 9999)}"
    
    # 保存初始任务
    db_instance.save_task(session_id, concept, context, user_id)
    
    # 模拟研究过程
    for progress in range(0, 101, 10):  # 从0到100%，每10%更新一次
        # 更新状态
        report = generate_sample_report(concept, context, session_id)
        db_instance.update_task_status(session_id, "processing", progress, json.dumps(report))
        
        # 随机等待
        time.sleep(1)
        
        if progress >= 90:  # 达到90%后标记为完成
            report = generate_sample_report(concept, context, session_id)
            db_instance.update_task_status(session_id, "completed", 100, json.dumps(report))
            break
    
    return session_id

if __name__ == "__main__":
    print("模拟数据生成器")