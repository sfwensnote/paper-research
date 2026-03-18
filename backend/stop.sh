#!/bin/bash

# 停止脚本 - Education Research API

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 配置
APP_NAME="education_research_api"
PID_FILE="$SCRIPT_DIR/${APP_NAME}.pid"

# 检查 PID 文件是否存在
if [ ! -f "$PID_FILE" ]; then
    echo "错误: 找不到 PID 文件，服务可能未运行"
    exit 1
fi

# 读取 PID
PID=$(cat "$PID_FILE")

# 检查进程是否存在
if ! ps -p "$PID" > /dev/null 2>&1; then
    echo "警告: 进程 $PID 不存在，清理 PID 文件"
    rm -f "$PID_FILE"
    exit 1
fi

# 停止服务
echo "正在停止 $APP_NAME (PID: $PID)..."

# 发送 SIGTERM 信号
kill "$PID"

# 等待进程结束（最多等待10秒）
for i in {1..10}; do
    if ! ps -p "$PID" > /dev/null 2>&1; then
        echo "✓ 服务已停止"
        rm -f "$PID_FILE"
        exit 0
    fi
    sleep 1
done

# 如果还没停止，强制杀死
echo "警告: 进程未响应 SIGTERM，使用 SIGKILL 强制停止..."
kill -9 "$PID"
sleep 1

if ! ps -p "$PID" > /dev/null 2>&1; then
    echo "✓ 服务已强制停止"
    rm -f "$PID_FILE"
    exit 0
else
    echo "✗ 无法停止服务"
    exit 1
fi
