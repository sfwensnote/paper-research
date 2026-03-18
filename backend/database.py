#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库操作模块
提供MySQL数据库的连接、表创建和CRUD操作
"""

import logging
import json
from typing import Optional, List, Dict
from datetime import datetime
import pymysql
from pymysql import MySQLError
from contextlib import contextmanager
import yaml

logger = logging.getLogger(__name__)


class Database:
    """数据库操作类"""

    def __init__(self, config_path: str = "config.yaml"):
        """初始化数据库连接"""
        # 加载配置
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        self.db_config = config["database"]
        self.connection_pool = None
        self._init_connection()
        self._create_tables()

    def _init_connection(self):
        """初始化数据库连接"""
        try:
            # 测试连接
            connection = pymysql.connect(
                host=self.db_config["host"],
                port=self.db_config["port"],
                user=self.db_config["user"],
                password=self.db_config["password"],
                charset=self.db_config["charset"],
                autocommit=True,
                ssl_disabled=True
            )
            cursor = connection.cursor()

            # 创建数据库（如果不存在）
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS {self.db_config['database']} "
                f"CHARACTER SET {self.db_config['charset']} "
                f"COLLATE {self.db_config['charset']}_unicode_ci"
            )
            cursor.close()
            connection.close()

            logger.info(
                f"Database '{self.db_config['database']}' initialized successfully"
            )

        except MySQLError as e:
            logger.error(f"Failed to initialize database: {e}")
            raise

    @contextmanager
    def get_connection(self):
        """获取数据库连接（上下文管理器）"""
        connection = pymysql.connect(
            host=self.db_config["host"],
            port=self.db_config["port"],
            user=self.db_config["user"],
            password=self.db_config["password"],
            database=self.db_config["database"],
            charset=self.db_config["charset"],
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
            ssl_disabled=True
        )
        try:
            # Set timezone to Asia/Shanghai for this connection
            cursor = connection.cursor()
            cursor.execute("SET time_zone = '+08:00'")  # 使用UTC偏移量而不是时区名称
            cursor.close()

            yield connection
            connection.commit()
        except Exception as e:
            connection.rollback()
            logger.error(f"Database transaction failed: {e}")
            raise
        finally:
            connection.close()

    def _create_tables(self):
        """创建所有需要的表（支持迁移到新环境自动建表）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # 1. 概念表（用于缓存相同concept）
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS concepts (
                    concept_id INT AUTO_INCREMENT PRIMARY KEY COMMENT '概念ID',
                    concept VARCHAR(255) NOT NULL COMMENT '概念名称',
                    context VARCHAR(191) NOT NULL DEFAULT '中国背景下' COMMENT '研究语境',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                    UNIQUE KEY uk_concept_context (concept, context),
                    INDEX idx_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='概念表'
            """
            )

            # 2. 概念报告表（存储唯一概念的标准报告，用于统一修改）
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS concept_reports (
                    concept_id INT PRIMARY KEY COMMENT '概念ID',
                    report_json LONGTEXT COMMENT '完整报告JSON',
                    final_report LONGTEXT COMMENT '最终Markdown报告',
                    model_name VARCHAR(100) COMMENT '生成模型名称',
                    api_endpoint VARCHAR(100) COMMENT 'API端点名称',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
                    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id),
                    INDEX idx_updated_at (updated_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='概念报告表'
            """
            )

            # 3. 会话表（研究任务）
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id VARCHAR(64) PRIMARY KEY COMMENT '会话ID',
                    concept_id INT NOT NULL COMMENT '概念ID',
                    status ENUM('pending', 'processing', 'completed', 'failed') NOT NULL DEFAULT 'pending' COMMENT '状态',
                    progress INT NOT NULL DEFAULT 0 COMMENT '进度（已完成工具调用轮数）',
                    report_json LONGTEXT COMMENT '完整报告JSON',
                    final_report LONGTEXT COMMENT '最终Markdown报告',
                    model_name VARCHAR(100) COMMENT '生成模型名称',
                    api_endpoint VARCHAR(100) COMMENT 'API端点名称',
                    error_message TEXT COMMENT '错误信息',
                    cache_hit BOOLEAN NOT NULL DEFAULT FALSE COMMENT '是否命中缓存',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                    started_at DATETIME COMMENT '开始时间',
                    completed_at DATETIME COMMENT '完成时间',
                    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id),
                    INDEX idx_concept_id (concept_id),
                    INDEX idx_status (status),
                    INDEX idx_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='会话表'
            """
            )

            # 4. 会话用户关联表（实现缓存机制）
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS session_users (
                    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '自增ID',
                    session_id VARCHAR(64) NOT NULL COMMENT '会话ID',
                    user_id VARCHAR(191) NOT NULL COMMENT '用户ID',
                    is_creator BOOLEAN NOT NULL DEFAULT FALSE COMMENT '是否是创建者',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '关联时间',
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id),
                    UNIQUE KEY uk_session_user (session_id, user_id),
                    INDEX idx_user_id (user_id),
                    INDEX idx_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='会话用户关联表'
            """
            )

            # 5. 用户查询记录表
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_queries (
                    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '自增ID',
                    user_id VARCHAR(191) NOT NULL COMMENT '用户ID',
                    concept_id INT NOT NULL COMMENT '概念ID',
                    session_id VARCHAR(64) NOT NULL COMMENT '会话ID',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '查询时间',
                    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id),
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id),
                    INDEX idx_user_id (user_id),
                    INDEX idx_concept_id (concept_id),
                    INDEX idx_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户查询记录表'
            """
            )

            # 6. 用户浏览记录表
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_views (
                    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '自增ID',
                    user_id VARCHAR(191) NOT NULL COMMENT '用户ID',
                    session_id VARCHAR(64) NOT NULL COMMENT '会话ID',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '浏览时间',
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id),
                    INDEX idx_user_id (user_id),
                    INDEX idx_session_id (session_id),
                    INDEX idx_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户浏览记录表'
            """
            )

            # 7. 用户评价表
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_feedback (
                    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '自增ID',
                    user_id VARCHAR(191) NOT NULL COMMENT '用户ID',
                    session_id VARCHAR(64) NOT NULL COMMENT '会话ID',
                    feedback_content TEXT NOT NULL COMMENT '评价内容',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id),
                    INDEX idx_user_id (user_id),
                    INDEX idx_session_id (session_id),
                    INDEX idx_created_at (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户评价表'
            """
            )

            cursor.close()
            logger.info("All database tables created/verified successfully")

    # ==================== Concept Operations ====================

    def get_or_create_concept(self, concept: str, context: str) -> Optional[int]:
        """获取或创建概念，返回concept_id"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                # 先尝试获取
                cursor.execute(
                    """
                    SELECT concept_id FROM concepts WHERE concept = %s AND context = %s
                """,
                    (concept, context),
                )
                result = cursor.fetchone()

                if result:
                    cursor.close()
                    return result["concept_id"]

                # 不存在则创建
                cursor.execute(
                    """
                    INSERT INTO concepts (concept, context) VALUES (%s, %s)
                """,
                    (concept, context),
                )
                concept_id = cursor.lastrowid
                cursor.close()
                return concept_id

        except MySQLError as e:
            logger.error(f"Failed to get or create concept: {e}")
            return None

    # ==================== Session Operations ====================

    def get_existing_session(self, concept_id: int) -> Optional[str]:
        """获取某个概念的现有会话（用于缓存机制）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT session_id FROM sessions
                    WHERE concept_id = %s
                    AND status IN ('pending', 'processing', 'completed')
                    ORDER BY created_at ASC
                    LIMIT 1
                """,
                    (concept_id,),
                )
                result = cursor.fetchone()
                cursor.close()
                return result["session_id"] if result else None
        except MySQLError as e:
            logger.error(f"Failed to get existing session: {e}")
            return None

    def create_session(self, session_id: str, concept_id: int) -> bool:
        """创建新会话"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO sessions (session_id, concept_id, status, progress)
                    VALUES (%s, %s, 'pending', 0)
                """,
                    (session_id, concept_id),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to create session: {e}")
            return False

    def get_session(self, session_id: str) -> Optional[Dict]:
        """获取会话信息"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT s.*, c.concept, c.context
                    FROM sessions s
                    JOIN concepts c ON s.concept_id = c.concept_id
                    WHERE s.session_id = %s
                """,
                    (session_id,),
                )
                result = cursor.fetchone()
                cursor.close()
                return result
        except MySQLError as e:
            logger.error(f"Failed to get session: {e}")
            return None

    def list_sessions(self, limit: int = 50) -> List[Dict]:
        """获取会话列表（按时间倒序）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT s.session_id, s.status, s.progress, s.created_at, 
                           s.completed_at, s.report_json, c.concept, c.context
                    FROM sessions s
                    JOIN concepts c ON s.concept_id = c.concept_id
                    ORDER BY s.created_at DESC
                    LIMIT %s
                """,
                    (limit,),
                )
                results = cursor.fetchall()
                cursor.close()
                return results
        except MySQLError as e:
            logger.error(f"Failed to list sessions: {e}")
            return []

    def update_session_status(
        self, session_id: str, status: str, error_message: Optional[str] = None
    ) -> bool:
        """更新会话状态"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                # 根据状态设置时间字段
                if status == "processing":
                    cursor.execute(
                        """
                        UPDATE sessions
                        SET status = %s, started_at = %s, error_message = %s
                        WHERE session_id = %s
                    """,
                        (status, datetime.now(), error_message, session_id),
                    )
                elif status in ("completed", "failed"):
                    cursor.execute(
                        """
                        UPDATE sessions
                        SET status = %s, completed_at = %s, error_message = %s
                        WHERE session_id = %s
                    """,
                        (status, datetime.now(), error_message, session_id),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE sessions
                        SET status = %s, error_message = %s
                        WHERE session_id = %s
                    """,
                        (status, error_message, session_id),
                    )

                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to update session status: {e}")
            return False

    def update_session_progress(
        self, session_id: str, progress: int, report_json: Optional[str] = None
    ) -> bool:
        """更新会话进度"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE sessions
                    SET progress = %s, report_json = %s
                    WHERE session_id = %s
                """,
                    (progress, report_json, session_id),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to update session progress: {e}")
            return False

    def update_session_report(
        self, session_id: str, report_json: str, final_report: str, model_name: str = None, api_endpoint: str = None
    ) -> bool:
        """更新会话报告"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE sessions
                    SET report_json = %s, final_report = %s, model_name = %s, api_endpoint = %s,
                        status = 'completed', completed_at = %s
                    WHERE session_id = %s
                """,
                    (report_json, final_report, model_name, api_endpoint, datetime.now(), session_id),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to update session report: {e}")
            return False

    # ==================== Session User Operations ====================

    def link_session_user(
        self, session_id: str, user_id: str, is_creator: bool = False
    ) -> bool:
        """关联会话和用户"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT IGNORE INTO session_users (session_id, user_id, is_creator)
                    VALUES (%s, %s, %s)
                """,
                    (session_id, user_id, is_creator),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to link session and user: {e}")
            return False

    def get_session_creator(self, session_id: str) -> Optional[str]:
        """获取会话的创建者"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT user_id FROM session_users
                    WHERE session_id = %s AND is_creator = TRUE
                    LIMIT 1
                """,
                    (session_id,),
                )
                result = cursor.fetchone()
                cursor.close()
                return result["user_id"] if result else None
        except MySQLError as e:
            logger.error(f"Failed to get session creator: {e}")
            return None

    # ==================== User Query Operations ====================

    def record_user_query(
        self, user_id: str, concept_id: int, session_id: str
    ) -> bool:
        """记录用户查询"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO user_queries (user_id, concept_id, session_id)
                    VALUES (%s, %s, %s)
                """,
                    (user_id, concept_id, session_id),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to record user query: {e}")
            return False

    # ==================== User View Operations ====================

    def record_user_view(self, user_id: str, session_id: str) -> bool:
        """记录用户浏览"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO user_views (user_id, session_id)
                    VALUES (%s, %s)
                """,
                    (user_id, session_id),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to record user view: {e}")
            return False

    # ==================== User Feedback Operations ====================

    def create_feedback(
        self, user_id: str, session_id: str, feedback_content: str
    ) -> bool:
        """创建用户评价"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO user_feedback (user_id, session_id, feedback_content)
                    VALUES (%s, %s, %s)
                """,
                    (user_id, session_id, feedback_content),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to create feedback: {e}")
            return False

    def get_session_feedback(self, session_id: str) -> List[Dict]:
        """获取某个会话的所有评价"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM user_feedback
                    WHERE session_id = %s
                    ORDER BY created_at DESC
                """,
                    (session_id,),
                )
                results = cursor.fetchall()
                cursor.close()
                return results
        except MySQLError as e:
            logger.error(f"Failed to get session feedback: {e}")
            return []

    def get_user_feedback(self, user_id: str) -> List[Dict]:
        """获取某个用户的所有评价"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM user_feedback
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                """,
                    (user_id,),
                )
                results = cursor.fetchall()
                cursor.close()
                return results
        except MySQLError as e:
            logger.error(f"Failed to get user feedback: {e}")
            return []

    # ==================== Concept Report Operations ====================

    def get_concept_report(self, concept_id: int) -> Optional[Dict]:
        """获取概念报告"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM concept_reports WHERE concept_id = %s
                """,
                    (concept_id,),
                )
                result = cursor.fetchone()
                cursor.close()
                return result
        except MySQLError as e:
            logger.error(f"Failed to get concept report: {e}")
            return None

    def save_concept_report(
        self, concept_id: int, report_json: str, final_report: str, model_name: str = None, api_endpoint: str = None
    ) -> bool:
        """保存或更新概念报告"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO concept_reports (concept_id, report_json, final_report, model_name, api_endpoint)
                    VALUES (%s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        report_json = VALUES(report_json),
                        final_report = VALUES(final_report),
                        model_name = VALUES(model_name),
                        api_endpoint = VALUES(api_endpoint),
                        updated_at = CURRENT_TIMESTAMP
                """,
                    (concept_id, report_json, final_report, model_name, api_endpoint),
                )
                cursor.close()
                return True
        except MySQLError as e:
            logger.error(f"Failed to save concept report: {e}")
            return False

    def get_all_concept_reports(self, page: int = 1, page_size: int = 20, search: str = None) -> Dict:
        """获取所有概念报告（用于管理页面，支持分页和搜索）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                # 构建查询条件
                where_clause = ""
                params = []
                if search:
                    where_clause = "WHERE c.concept LIKE %s"
                    params.append(f"%{search}%")

                # 获取总数
                cursor.execute(
                    f"""
                    SELECT COUNT(*) as total
                    FROM concept_reports cr
                    JOIN concepts c ON cr.concept_id = c.concept_id
                    {where_clause}
                """,
                    tuple(params)
                )
                total_result = cursor.fetchone()
                total = total_result["total"] if total_result else 0

                # 计算偏移量
                offset = (page - 1) * page_size

                # 获取分页数据
                cursor.execute(
                    f"""
                    SELECT cr.*, c.concept, c.context
                    FROM concept_reports cr
                    JOIN concepts c ON cr.concept_id = c.concept_id
                    {where_clause}
                    ORDER BY cr.updated_at DESC
                    LIMIT %s OFFSET %s
                """,
                    tuple(params + [page_size, offset]),
                )
                results = cursor.fetchall()
                cursor.close()

                return {
                    "reports": results,
                    "total": total,
                    "page": page,
                    "page_size": page_size,
                    "total_pages": (total + page_size - 1) // page_size
                }
        except MySQLError as e:
            logger.error(f"Failed to get all concept reports: {e}")
            return {"reports": [], "total": 0, "page": 1, "page_size": page_size, "total_pages": 0}

    def update_concept_report_content(
        self, concept_id: int, final_report: str
    ) -> bool:
        """更新概念报告内容（同时更新 final_report 和 report_json）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                # 1. 先获取当前的 report_json
                cursor.execute(
                    "SELECT report_json FROM concept_reports WHERE concept_id = %s",
                    (concept_id,)
                )
                result = cursor.fetchone()

                if not result or not result.get('report_json'):
                    logger.error(f"No report_json found for concept_id {concept_id}")
                    cursor.close()
                    return False

                # 2. 解析并更新 report_json 中的 final_report
                report_data = json.loads(result['report_json'])
                report_data['final_report'] = final_report
                updated_report_json = json.dumps(report_data, ensure_ascii=False)

                # 3. 同时更新 final_report 和 report_json
                cursor.execute(
                    """
                    UPDATE concept_reports
                    SET final_report = %s,
                        report_json = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE concept_id = %s
                """,
                    (final_report, updated_report_json, concept_id),
                )
                cursor.close()
                logger.info(f"Updated concept report content for concept_id {concept_id}")
                return True
        except MySQLError as e:
            logger.error(f"Failed to update concept report content: {e}")
            return False
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse report_json: {e}")
            return False

    def sync_concept_report_to_sessions(self, concept_id: int) -> bool:
        """将概念报告同步到所有相关会话"""
        try:
            # 获取概念报告
            concept_report = self.get_concept_report(concept_id)
            if not concept_report:
                return False

            with self.get_connection() as conn:
                cursor = conn.cursor()
                # 更新所有该概念的已完成会话
                cursor.execute(
                    """
                    UPDATE sessions
                    SET final_report = %s
                    WHERE concept_id = %s AND status = 'completed'
                """,
                    (concept_report["final_report"], concept_id),
                )
                cursor.close()
                logger.info(
                    f"Synced concept report to sessions for concept_id {concept_id}"
                )
                return True
        except MySQLError as e:
            logger.error(f"Failed to sync concept report to sessions: {e}")
            return False

    def delete_concept_cache(self, concept_id: int) -> bool:
        """删除概念缓存（删除concept_reports，保留concepts和sessions）

        删除后：
        - 之前生成的会话报告不受影响（sessions表保留）
        - 下一个提交该概念的用户会重新生成报告
        - 再下一个用户又会使用新的缓存
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # 只删除concept_reports表中的记录
                cursor.execute(
                    """
                    DELETE FROM concept_reports WHERE concept_id = %s
                """,
                    (concept_id,),
                )
                affected_rows = cursor.rowcount
                cursor.close()
                logger.info(f"Deleted concept cache for concept_id={concept_id}, affected_rows={affected_rows}")
                return affected_rows > 0
        except MySQLError as e:
            logger.error(f"Failed to delete concept cache: {e}")
            return False
