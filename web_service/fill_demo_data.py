import sqlite3
from datetime import datetime
import json

# 创建数据库并初始化
conn = sqlite3.connect('./web_service_data.db')
cursor = conn.cursor()

# 创建任务表
cursor.execute('''
    CREATE TABLE IF NOT EXISTS tasks (
        session_id TEXT PRIMARY KEY,
        concept TEXT NOT NULL,
        context TEXT,
        user_id TEXT,
        status TEXT DEFAULT 'pending',
        progress INTEGER DEFAULT 0,
        report_json TEXT,
        error_message TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        completed_at TIMESTAMP
    )
''')

# 插入一些演示数据
demo_data = [
    ('demo_1699876543_1001', '教育振兴行动计划', '中国背景下', 'user_001'),
    ('demo_1699876544_1002', '素质教育改革', '现代教育体系', 'user_002'),
    ('demo_1699876545_1003', '数字化教学转型', '信息技术融合', 'user_003'),
]

for session_id, concept, context, user_id in demo_data:
    cursor.execute("""
        INSERT OR REPLACE INTO tasks 
        (session_id, concept, context, user_id, status, progress) 
        VALUES (?, ?, ?, ?, 'completed', 100)
    """, (session_id, concept, context, user_id))

conn.commit()
conn.close()

print("演示数据已填充到数据库中")