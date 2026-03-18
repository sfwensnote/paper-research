#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
填充示例数据到数据库
"""

import time
import random
import json
from datetime import datetime
from mock_data import generate_sample_report
from utils_db_fixed import SQLiteDB

# 示例数据
EXAMPLE_CONCEPTS = [
    "教育振兴行动计划", 
    "素质教育改革",
    "数字化教学转型",
    "创新人才培养",
    "高等教育国际化"
]

def populate_demo_data():
    """填充演示数据"""
    print("开始填充演示数据...")
    
    db = SQLiteDB()
    
    for i in range(5):
        concept = EXAMPLE_CONCEPTS[i]
        context = "中国背景下"
        user_id = f"demo_user_{i+1}"
        session_id = f"demo_{int(time.time())}_{i+1234}"
        
        # 保存任务
        db.save_task(session_id, concept, context, user_id)
        
        # 生成报告
        report = generate_sample_report(concept, context, session_id)
        
        # 更新状态为完成
        db.update_task_status(session_id, "completed", 100, json.dumps(report))
        
        print(f"  已添加: {concept}")
    
    print("演示数据填充完成！")

if __name__ == "__main__":
    populate_demo_data()