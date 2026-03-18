#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQLite数据库操作模块
用于前端展示的数据存储
"""

import logging
import json
import os
from typing import Optional, List, Dict
from datetime import datetime
import sqlite3
from contextlib import contextmanager

logger = logging.getLogger(__name__)

class SQLiteDB:
    """SQLite数据库操作类"""
    
    def __init__(self, db_path: str = "./web_data.db"):
        """初始化数据库连接"""
        self.db_path = db_path
        self._create_tables()
    
    def _create_tables(self):
        """创建必要的表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 创建任务表
            cursor.execute("""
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
            """)
            
            # 创建用户反馈表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS feedbacks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES tasks(session_id)
                )
            """)
            
            conn.commit()
            cursor.close()
    
    @contextmanager
    def get_connection(self):
        """获取数据库连接（上下文管理器）"""
        conn = sqlite3.connect(self.db_path)
        # 设置返回字典格式
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database transaction failed: {e}")
            raise
        finally:
            conn.close()
    
    def save_task(self, session_id: str, concept: str, context: str = "", user_id: str = ""):
        """保存任务"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO tasks 
                (session_id, concept, context, user_id, status, progress)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (session_id, concept, context, user_id, 'pending', 0))
    
    def update_task_status(self, session_id: str, status: str, progress: int = None, report_json: str = None):
        """更新任务状态"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 先检查记录是否存在
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE session_id = ?", (session_id,))
            count = cursor.fetchone()[0]
            
            if count == 0:
                # 如果记录不存在，先插入一个
                cursor.execute("""
                    INSERT INTO tasks (session_id, concept, status) VALUES (?, 'Unknown Concept', ?)
                """, (session_id, status))
            
            # 构建动态SQL
            if progress is not None and report_json is not None:
                if status == 'completed':
                    sql = """UPDATE tasks 
                             SET status=?, progress=?, report_json=?, completed_at=CURRENT_TIMESTAMP 
                             WHERE session_id=?"""
                    cursor.execute(sql, [status, progress, report_json, session_id])
                else:
                    sql = "UPDATE tasks SET status=?, progress=?, report_json=? WHERE session_id=?"
                    cursor.execute(sql, [status, progress, report_json, session_id])
            elif progress is not None:
                sql = "UPDATE tasks SET status=?, progress=? WHERE session_id=?"
                cursor.execute(sql, [status, progress, session_id])
            elif report_json is not None:
                if status == 'completed':
                    sql = """UPDATE tasks 
                             SET status=?, report_json=?, completed_at=CURRENT_TIMESTAMP 
                             WHERE session_id=?"""
                    cursor.execute(sql, [status, report_json, session_id])
                else:
                    sql = "UPDATE tasks SET status=?, report_json=? WHERE session_id=?"
                    cursor.execute(sql, [status, report_json, session_id])
            else:
                if status == 'completed':
                    sql = "UPDATE tasks SET status=?, completed_at=CURRENT_TIMESTAMP WHERE session_id=?"
                    cursor.execute(sql, [status, session_id])
                else:
                    sql = "UPDATE tasks SET status=? WHERE session_id=?"
                    cursor.execute(sql, [status, session_id])