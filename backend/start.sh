#!/bin/bash

# 启动脚本 - Education Research API

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 配置
APP_NAME="education_research_api"
PYTHON_SCRIPT="main.py"
PID_FILE="$SCRIPT_DIR/${APP_NAME}.pid"
LOG_DIR="$SCRIPT_DIR/logs"

# 创建日志目录
mkdir -p "$LOG_DIR"

# 生成日志文件名（以时间命名）
LOG_FILE="$LOG_DIR/$(date +%Y%m%d_%H%M%S).log"

# 检查是否已经在运行
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p "$PID" > /dev/null 2>&1; then
        echo "错误: 服务已经在运行 (PID: $PID)"
        exit 1
    else
        echo "警告: 发现过期的 PID 文件，正在清理..."
        rm -f "$PID_FILE"
    fi
fi

# 检查 Python 脚本是否存在
if [ ! -f "$PYTHON_SCRIPT" ]; then
    echo "错误: 找不到 $PYTHON_SCRIPT"
    exit 1
fi

# 启动服务
echo "正在启动 $APP_NAME..."
echo "日志文件: $LOG_FILE"

# 使用 nohup 在后台运行，并将输出重定向到日志文件
nohup python3 "$PYTHON_SCRIPT" > "$LOG_FILE" 2>&1 &

# 保存 PID
echo $! > "$PID_FILE"

# 等待一下，检查是否启动成功
sleep 2

if ps -p $(cat "$PID_FILE") > /dev/null 2>&1; then
    echo "✓ 服务启动成功!"
    echo "  PID: $(cat $PID_FILE)"
    echo "  日志: $LOG_FILE"
    echo ""
    echo "查看日志: tail -f $LOG_FILE"
    echo "停止服务: ./stop.sh"
else
    echo "✗ 服务启动失败，请查看日志: $LOG_FILE"
    rm -f "$PID_FILE"
    exit 1
fi
